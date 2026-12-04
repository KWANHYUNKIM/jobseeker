"""연동 관리 — 키 준비 판정·설정 정리(DB 없이), API 흐름(DB: 023 이 깔린 뒤)."""
from __future__ import annotations

import pytest

from app.features.integrations import catalog, service


def test_missing_keys_block_connect(monkeypatch):
    for k in ("AUTH_GOOGLE_CLIENT_ID", "AUTH_GOOGLE_CLIENT_SECRET", "INTEGRATION_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert not catalog.available("gmail")
    assert set(catalog.missing("gmail")) == {"AUTH_GOOGLE_CLIENT_ID", "AUTH_GOOGLE_CLIENT_SECRET", "INTEGRATION_KEY"}
    with pytest.raises(service.NotReady):
        service.connect_url(1, "gmail")


def test_unknown_provider_is_404():
    from app.core.exceptions import NotFound
    with pytest.raises(NotFound):
        service.set_active(1, "line", True)


def test_settings_keep_only_known_kinds():
    s = catalog.clean_settings("kakao_talk", {"notify": {"viewed": False, "deadline": True, "spam": True}, "x": 1})
    assert s["notify"] == {"viewed": False, "stage": True, "deadline": True, "imported": True, "new_alba": False}
    assert s["alba_filter"] == {"sido": [], "category": []}
    assert catalog.clean_settings("gmail", {"notify": {"viewed": False}}) == {}


def test_revoke_without_tokens_is_noop():
    assert service._revoke("gmail", None) is True                    # noqa: SLF001
    assert service._revoke("kakao_talk", {"access_token_enc": None, "refresh_token_enc": None}) is True  # noqa: SLF001


def test_seal_roundtrip(monkeypatch):
    from cryptography.fernet import Fernet
    from app.features.integrations import secret
    monkeypatch.setenv("INTEGRATION_KEY", Fernet.generate_key().decode())
    assert secret.open_(secret.seal("tok-123")) == "tok-123"
    assert "tok-123" not in secret.seal("tok-123")


def _decrypt(body: bytes, ua_priv, auth: bytes) -> bytes:
    """브라우저 쪽 풀기(RFC 8291) — 우리 암호화가 맞는지 대조한다."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    def h(salt, key, info, n):
        return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(key)

    salt, idlen = body[:16], body[20]
    as_pub_raw, ct = body[21:21 + idlen], body[21 + idlen:]
    ua_pub_raw = ua_priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = ua_priv.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub_raw))
    ikm = h(auth, shared, b"WebPush: info\x00" + ua_pub_raw + as_pub_raw, 32)
    pt = AESGCM(h(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(
        h(salt, ikm, b"Content-Encoding: nonce\x00", 12), ct, None)
    assert pt.endswith(b"\x02")
    return pt[:-1]


def test_webpush_encrypt_roundtrip():
    import os
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from app.features.integrations import webpush
    ua = ec.generate_private_key(ec.SECP256R1())
    auth = os.urandom(16)
    raw = ua.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    msg = '{"title":"면접 제안"}'.encode()
    body = webpush.encrypt(msg, webpush.b64u(raw), webpush.b64u(auth))
    assert _decrypt(body, ua, auth) == msg
    assert int.from_bytes(body[16:20], "big") == 4096


def test_vapid_header_verifies(monkeypatch, tmp_path):
    import json
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    from app.features.integrations import webpush
    monkeypatch.setattr(webpush, "KEY_FILE", tmp_path / "k.pem")
    monkeypatch.setattr(webpush, "_key", None)
    monkeypatch.delenv("WEBPUSH_VAPID_PRIVATE", raising=False)
    hdr = webpush.vapid_header("https://fcm.googleapis.com/fcm/send/abc")
    t, k = hdr[len("vapid t="):].split(", k=")
    head, claims, sig = t.split(".")
    assert json.loads(webpush.unb64u(claims))["aud"] == "https://fcm.googleapis.com"
    raw = webpush.unb64u(sig)
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), webpush.unb64u(k))
    pub.verify(encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
               f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))
    assert (tmp_path / "k.pem").exists()


def test_settings_new_alba_off_by_default_and_filter_cleaned():
    s = catalog.clean_settings("web_push", {"alba_filter": {"sido": ["서울", 3], "category": ["디자인"], "x": ["y"]}})
    assert s["notify"]["new_alba"] is False and s["notify"]["viewed"] is True
    assert s["alba_filter"] == {"sido": ["서울"], "category": ["디자인"]}


def test_alba_alert_pick_and_message():
    from datetime import datetime
    from app.features.integrations import alba_alert
    since = datetime.fromisoformat("2026-11-29T09:00:00+09:00")
    posts = [
        {"id": "a", "title": "엑셀 입력", "sido": "서울", "sigungu": "마포구", "category": "사무", "status": "open",
         "first_seen_at": "2026-11-29T10:00:00+09:00", "pay": {"text": "시급 12,000원"}},
        {"id": "b", "title": "옛 공고", "sido": "서울", "category": "사무", "status": "open", "first_seen_at": "2026-11-28T10:00:00+09:00"},
        {"id": "c", "title": "마감", "sido": "서울", "category": "사무", "status": "closed", "first_seen_at": "2026-11-29T11:00:00+09:00"},
        {"id": "d", "title": "부산 디자인", "sido": "부산", "category": "디자인", "status": "open", "first_seen_at": "2026-11-29T11:00:00+09:00"},
        {"id": "e", "title": "사본", "sido": "서울", "category": "사무", "status": "open", "dup_of": "a", "first_seen_at": "2026-11-29T11:00:00+09:00"},
    ]
    assert [p["id"] for p in alba_alert.pick(posts, since, {})] == ["d", "a"]
    assert [p["id"] for p in alba_alert.pick(posts, since, {"sido": ["서울"]})] == ["a"]
    m = alba_alert.message(alba_alert.pick(posts, since, {"sido": ["서울"]}))
    assert m == {"title": "새 컴퓨터 알바", "body": "엑셀 입력 · 서울 마포구 · 시급 12,000원", "url": "/alba?id=a"}
    assert alba_alert.message(posts[:1] * 5)["body"].endswith("외 2건")
