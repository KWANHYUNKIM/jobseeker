"""웹 푸시 — 우리 서버가 브라우저(휴대폰 크롬·홈 화면에 추가한 아이폰 사파리·PC)에 직접 알림을 보낸다. 비용 0.

외부 라이브러리 없이 표준 두 개만 구현한다(cryptography 만 쓴다):
  · RFC 8291 메시지 암호화(aes128gcm) — 내용은 구독한 브라우저만 풀 수 있다(푸시 회사도 못 본다).
  · RFC 8292 VAPID — 우리 서버가 보냈다는 서명(ES256 JWT).
VAPID 키는 우리가 만든다: 환경변수 WEBPUSH_VAPID_PRIVATE(32바이트 b64url)가 있으면 그것, 없으면 처음 쓸 때 만들어
`backend/var/webpush_vapid.pem` 에 둔다(커밋 안 함). 키를 바꾸면 기존 구독이 전부 무효가 된다.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

KEY_FILE = Path(__file__).resolve().parents[3] / "var" / "webpush_vapid.pem"


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _raw_pub(k: ec.EllipticCurvePublicKey) -> bytes:
    return k.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


_key: ec.EllipticCurvePrivateKey | None = None


def vapid_key() -> ec.EllipticCurvePrivateKey:
    global _key
    if _key:
        return _key
    env = os.environ.get("WEBPUSH_VAPID_PRIVATE", "").strip()
    if env:
        _key = ec.derive_private_key(int.from_bytes(unb64u(env), "big"), ec.SECP256R1())
    elif KEY_FILE.exists():
        _key = serialization.load_pem_private_key(KEY_FILE.read_bytes(), None)          # type: ignore[assignment]
    else:
        _key = ec.generate_private_key(ec.SECP256R1())
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_bytes(_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()))
    return _key                                                                          # type: ignore[return-value]


def public_key_b64() -> str:
    """브라우저 `applicationServerKey` 로 넘기는 값."""
    return b64u(_raw_pub(vapid_key().public_key()))


def _hkdf(salt: bytes, ikm: bytes, info: bytes, n: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)


def encrypt(payload: bytes, p256dh: str, auth: str, *, salt: bytes | None = None,
            eph: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """RFC 8291 — 레코드 하나(4096)짜리 aes128gcm 본문."""
    ua_pub_raw, auth_secret = unb64u(p256dh), unb64u(auth)
    ua_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub_raw)
    eph = eph or ec.generate_private_key(ec.SECP256R1())
    as_pub_raw = _raw_pub(eph.public_key())
    shared = eph.exchange(ec.ECDH(), ua_pub)
    ikm = _hkdf(auth_secret, shared, b"WebPush: info\x00" + ua_pub_raw + as_pub_raw, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + (4096).to_bytes(4, "big") + bytes([len(as_pub_raw)]) + as_pub_raw + body


def _subject() -> str:
    s = os.environ.get("WEBPUSH_SUBJECT", "").strip()
    if s:
        return s
    origin = os.environ.get("AUTH_PUBLIC_ORIGIN", "")
    return origin if origin.startswith("https://") else "mailto:webpush@localhost"


def vapid_header(endpoint: str) -> str:
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600,
                              "sub": _subject()}, separators=(",", ":")).encode())
    signing = f"{head}.{claims}".encode()
    r, s = decode_dss_signature(vapid_key().sign(signing, ec.ECDSA(hashes.SHA256())))
    jwt = f"{head}.{claims}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
    return f"vapid t={jwt}, k={public_key_b64()}"


def send(sub: dict, message: dict, ttl: int = 86400) -> int:
    """구독 하나에 보낸다. 돌려주는 값: HTTP 상태(201 성공, 404·410 = 구독 사라짐 → 지워야 한다, 0 = 연결 실패)."""
    data = encrypt(json.dumps(message, ensure_ascii=False).encode(), sub["p256dh"], sub["auth"])
    req = urllib.request.Request(sub["endpoint"], data=data, method="POST", headers={
        "Authorization": vapid_header(sub["endpoint"]),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(ttl),
        "Urgency": "normal",
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as r:                              # noqa: S310 — 브라우저가 준 푸시 주소
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:                                                                    # noqa: BLE001
        return 0
