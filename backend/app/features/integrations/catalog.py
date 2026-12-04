"""연동 목록 — 무엇을 연결할 수 있고, 키가 준비됐는지.

키는 환경변수로만 받는다(이 모듈이 따로 읽는다 — 회원 기능의 config 를 건드리지 않으려고):
  · Gmail 지원 메일 가져오기 — AUTH_GOOGLE_CLIENT_ID / AUTH_GOOGLE_CLIENT_SECRET (간편로그인과 같은 Google 앱에
    gmail.readonly 범위를 더한다. 개인 테스트 모드면 심사 없이 쓸 수 있다)
  · 카카오톡 알림(나에게 보내기) — AUTH_KAKAO_CLIENT_ID / AUTH_KAKAO_CLIENT_SECRET + 동의 항목 'talk_message'
  · 토큰 암호화 — INTEGRATION_KEY (Fernet 키). 없으면 연결을 열지 않는다(원문 토큰을 저장하지 않으려고).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

PROVIDERS = ("web_push", "gmail", "kakao_talk")

# 카카오톡 알림 종류 — 기본은 전부 켜짐. 사용자가 종류별로 끈다.
NOTIFY_KINDS: dict[str, str] = {
    "viewed": "이력서 열람",
    "stage": "면접·합격 등 단계 변경",
    "deadline": "마감 임박(D-1)",
    "imported": "새 지원 기록 가져옴",
    "new_alba": "새 컴퓨터 알바(고른 지역·분야)",
}
# 기본 꺼짐인 종류 — 양이 많아서 스스로 켜야 온다.
OFF_BY_DEFAULT = {"new_alba"}


@dataclass(frozen=True)
class Item:
    provider: str
    name: str
    what: str               # 화면 한 줄 설명
    scope: str
    env: tuple[str, ...]    # 있어야 연결할 수 있는 환경변수


ITEMS: dict[str, Item] = {
    "web_push": Item("web_push", "휴대폰·PC 알림 (무료)",
                     "이 사이트가 직접 보내는 알림이에요. 카카오톡·문자 없이, 켠 기기(휴대폰 크롬, 홈 화면에 추가한 아이폰, PC)로 바로 와요.",
                     "push", ()),
    "gmail": Item("gmail", "Gmail 지원 메일 가져오기",
                  "사람인·원티드·잡코리아·알바몬·공모전이 보낸 지원·열람·합격 메일을 읽어 지원 기록을 채워요. 다른 사이트 비밀번호는 받지 않아요.",
                  "https://www.googleapis.com/auth/gmail.readonly",
                  ("AUTH_GOOGLE_CLIENT_ID", "AUTH_GOOGLE_CLIENT_SECRET", "INTEGRATION_KEY")),
    "kakao_talk": Item("kakao_talk", "카카오톡 알림",
                       "이력서 열람·면접 제안·단계 변경·마감 임박 소식을 내 카카오톡으로 보내요.",
                       "talk_message",
                       ("AUTH_KAKAO_CLIENT_ID", "AUTH_KAKAO_CLIENT_SECRET", "INTEGRATION_KEY")),
}


def missing(provider: str) -> list[str]:
    """연결하려면 아직 없는 환경변수(값은 돌려주지 않는다)."""
    return [k for k in ITEMS[provider].env if not os.environ.get(k, "").strip()]


def available(provider: str) -> bool:
    return not missing(provider)


def clean_settings(provider: str, raw: dict) -> dict:
    """화면이 보낸 설정에서 아는 키만 남긴다."""
    if provider not in ("kakao_talk", "web_push"):
        return {}
    notify = raw.get("notify") if isinstance(raw.get("notify"), dict) else {}
    out: dict = {"notify": {k: bool(notify.get(k, k not in OFF_BY_DEFAULT)) for k in NOTIFY_KINDS}}
    f = raw.get("alba_filter") if isinstance(raw.get("alba_filter"), dict) else {}
    out["alba_filter"] = {key: [str(x)[:20] for x in (f.get(key) or []) if isinstance(x, str)][:30]
                          for key in ("sido", "category")}
    return out


def default_settings(provider: str) -> dict:
    return clean_settings(provider, {})
