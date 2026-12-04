"""비밀번호 해시·세션 토큰·PKCE — 표준 라이브러리만 쓴다(새 의존성 없음, spec_v1 D1·D2·§2.2·§4.1).

- 비밀번호: scrypt N=2^15, r=8, p=3, dklen=32, maxmem=64MiB. 형식 `scrypt$n$r$p$salt$dk`.
  저장값의 n·r·p 는 상한을 넘으면 믿지 않는다(DB 변조로 거대한 N → 메모리 DoS 방지).
  메모리·OpenSSL 오류는 False 로 삼키지 않고 그대로 올린다 — 예전엔 N 을 올리면 모든 로그인이
  조용히 실패했다(F7).
- 동시 해시는 2개까지(지금 값으로 약 64MiB). 넘는 요청은 기다린다.
- 세션: 쿠키에 무작위 토큰, DB 에는 그 sha256 만.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import sys
import threading
import unicodedata

SCRYPT = dict(n=2 ** 15, r=8, p=3, dklen=32)
MAXMEM = 64 * 1024 * 1024
# 저장값 상한 — 지금 값(2^15·8·3)의 한 단계 위까지만 믿는다. 변조된 해시 하나가 검증마다 쓸 수 있는 메모리는
# 128·r·n ≤ 128·16·2^16 = 128MiB, 동시 2개라 최대 약 256MiB(펜테스트 P1-P3).
_MAX_N, _MAX_R, _MAX_P = 2 ** 16, 16, 16
_SEM = threading.BoundedSemaphore(2)


def _scrypt(pw: bytes, salt: bytes, n: int, r: int, p: int, dklen: int) -> bytes:
    """scrypt 한 번. 테스트가 호출 횟수를 세려고 이 함수를 감싼다(시간 맞추기 확인, spec §12-9)."""
    with _SEM:
        return hashlib.scrypt(pw, salt=salt, n=n, r=r, p=p, dklen=dklen,
                              maxmem=max(MAXMEM, 128 * r * n * 2))


def _norm(password: str) -> bytes:
    return unicodedata.normalize("NFKC", password).encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    c = SCRYPT
    dk = _scrypt(_norm(password), salt, c["n"], c["r"], c["p"], c["dklen"])
    return f"scrypt${c['n']}${c['r']}${c['p']}${salt.hex()}${dk.hex()}"


def _parse(stored: str) -> tuple[int, int, int, bytes, str] | None:
    """형식이 맞으면 (n, r, p, salt, dk_hex). 틀리거나 상한을 넘으면 None."""
    if not isinstance(stored, str):
        return None
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return None
    _, n_s, r_s, p_s, salt_hex, dk_hex = parts
    if not (n_s.isdigit() and r_s.isdigit() and p_s.isdigit()):
        return None
    n, r, p = int(n_s), int(r_s), int(p_s)
    if len(salt_hex) != 32 or len(dk_hex) != 64:
        return None
    try:
        salt = bytes.fromhex(salt_hex)
        bytes.fromhex(dk_hex)
    except ValueError:
        return None
    if n < 2 or n & (n - 1) or r < 1 or p < 1:
        return None
    if n > _MAX_N or r > _MAX_R or p > _MAX_P:
        print("[account] 저장된 해시의 scrypt 매개변수가 상한을 넘어 검증하지 않음", file=sys.stderr, flush=True)
        return None
    return n, r, p, salt, dk_hex


def verify_password(password: str, stored: str) -> tuple[bool, bool]:
    """(맞나, 다시 해시해야 하나). 형식 오류만 (False, False) 이고, scrypt 자체의 오류는 올린다."""
    parsed = _parse(stored)
    if parsed is None:
        return False, False
    n, r, p, salt, dk_hex = parsed
    got = _scrypt(_norm(password), salt, n, r, p, len(dk_hex) // 2)
    ok = hmac.compare_digest(got.hex(), dk_hex)
    c = SCRYPT
    return ok, ok and (n, r, p, len(dk_hex) // 2) != (c["n"], c["r"], c["p"], c["dklen"])


# 사용자가 없거나 소셜 전용(pw_hash NULL)이어도 scrypt 를 한 번 돌려 응답 시간을 맞춘다(§2.4, F4).
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def burn(password: str) -> None:
    """더미 해시로 한 번 검증하고 결과는 버린다."""
    verify_password(password, DUMMY_HASH)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_sid() -> str:
    return secrets.token_hex(16)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def pkce_challenge(verifier: str) -> str:
    """RFC 7636 S256 — b64url(sha256(verifier)), 패딩 없음."""
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()


def key_hash(kind: str, value: str) -> str:
    """실패 제한 키 — 원문(이메일·IP)은 저장하지 않는다."""
    return hashlib.sha256(f"{kind}:{value}".encode()).hexdigest()


def email_hash(email: str) -> str:
    """이벤트용 — 모르는 이메일로 실패했을 때 원문 대신 남긴다(sha256 앞 16자)."""
    return hashlib.sha256(email.encode()).hexdigest()[:16]
