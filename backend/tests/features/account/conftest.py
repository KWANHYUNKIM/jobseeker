"""회원 테스트 준비 — 바깥 네트워크를 절대 부르지 않는다(HIBP·카카오·네이버·구글은 가짜로).

- 설정은 테스트마다 바꿔 끼운다(`config.settings` 를 dataclasses.replace 로). 간편로그인 셋을 가짜 키로 켜고,
  TestClient 의 연결 주소('testclient')를 신뢰 프록시로 둬서 X-Real-IP 로 방문자를 가른다.
- `acct` 클라이언트는 기본으로 Origin: AUTH_PUBLIC_ORIGIN 과 테스트마다 다른 X-Real-IP 를 붙인다
  (실패 제한 칸이 테스트끼리 섞이지 않게).
"""
from __future__ import annotations

import dataclasses
import random

import pytest

from app.core import config

ORIGIN = "http://localhost:5173"


@pytest.fixture(autouse=True)
def account_settings(monkeypatch):
    from app.features.account import oauth, passwords

    s = dataclasses.replace(
        config.settings,
        auth_public_origin=ORIGIN, auth_extra_origins=(), auth_cookie_secure_raw="0",
        auth_trusted_proxies=("127.0.0.1", "::1", "testclient"), auth_hibp=True,
        auth_kakao_client_id="kakao-test-id", auth_kakao_client_secret="kakao-test-secret",
        auth_kakao_admin_key="", auth_kakao_scopes="openid,profile_nickname", auth_kakao_pkce=True,
        auth_naver_client_id="naver-test-id", auth_naver_client_secret="naver-test-secret", auth_naver_oidc=True,
        auth_google_client_id="google-test-id", auth_google_client_secret="google-test-secret",
    )
    monkeypatch.setattr(config, "settings", s)

    def no_hibp(prefix: str) -> str:            # 기본: 유출 목록에 없음
        return ""

    def no_http(*a, **k):                        # noqa: ANN002, ANN003
        raise AssertionError("테스트에서 실제 제공자 HTTP 를 부르면 안 된다")

    monkeypatch.setattr(passwords, "_hibp_fetch", no_hibp)
    monkeypatch.setattr(oauth, "_http", no_http)
    return s


def new_ip() -> str:
    return f"10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"


@pytest.fixture
def make_client():
    from fastapi.testclient import TestClient
    from app.main import app

    made = []

    def _make(ip: str | None = None, **headers):
        c = TestClient(app, headers={"origin": ORIGIN, "x-real-ip": ip or new_ip(), **headers})
        made.append(c)
        return c

    yield _make
    for c in made:
        c.close()


@pytest.fixture
def acct(make_client):
    return make_client()
