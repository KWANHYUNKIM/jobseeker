"""토큰 암호화 — INTEGRATION_KEY(Fernet). 원문 토큰은 DB 에 두지 않는다."""
from __future__ import annotations

import os

from cryptography.fernet import Fernet


def _f() -> Fernet:
    key = os.environ.get("INTEGRATION_KEY", "").strip()
    if not key:
        raise RuntimeError("INTEGRATION_KEY 없음")
    return Fernet(key.encode())


def seal(raw: str) -> str:
    return _f().encrypt(raw.encode()).decode()


def open_(enc: str) -> str:
    return _f().decrypt(enc.encode()).decode()
