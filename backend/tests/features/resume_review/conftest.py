"""이력서 본문·AI 점검 테스트 준비 — 네트워크를 부르지 않는다(모델은 가짜, 호출을 적어 둔다).

- 회원 테스트의 준비(설정 바꿔 끼우기·Origin 붙은 클라이언트)를 그대로 가져다 쓴다.
- 점검 설정은 테스트마다 바꿔 끼운다: provider=ollama, 그때 만든 HMAC 키, 허용 목록은 `allow()` 로.
- DB 테스트는 026 표가 없으면 건너뛴다(마이그레이션은 사람이 적용한다). 대기열을 잡는 테스트는
  남의 일감이 줄 서 있는 DB 에서는 돌지 않는다(`clean_queue`) — 진짜 일감을 가짜 모델로 처리하면 안 된다.
"""
from __future__ import annotations

import dataclasses
import json
import secrets
import uuid

import pytest

from app.core import config
from app.features.resume_review import llm
from tests.features.account.conftest import ORIGIN, account_settings, acct, make_client, new_ip  # noqa: F401

GOOD_PW = "봄비 내리는 오후에 커피 두 잔"
MARKER = "ZXQ-마커-7731-본문"
CONTACT_MARKER = "연락처마커-5512"

CAREER = ("가나다소프트 백엔드 개발자 2021.03 ~ 2023.08\n"
          "- 주문 조회 API 의 응답 시간을 크게 개선했습니다.\n"
          "- 팀원들과 협업하여 정산 배치를 운영했습니다.\n"
          "- Java 와 Spring Boot 로 결제 모듈을 개발했고 하루 주문 12만 건을 처리했습니다.\n"
          "- 장애 대응 문서를 정리하고 온콜 교대 근무에 참여했습니다.\n")
PROJECT = ("사내 정산 시스템 재구축 (2022.01 ~ 2022.09, 4명)\n"
           "- 여러 가지 기술을 사용하여 다양한 기능을 구현했습니다.\n"
           "- Kafka 로 주문 이벤트를 받아 정산 원장을 만드는 소비자를 맡았습니다.\n"
           "- 배치 실행 시간을 40분에서 9분으로 줄였습니다.\n"
           f"- {MARKER} 문장은 테스트가 로그에서 찾는 표시입니다.\n")
SECTIONS = {"intro": "문제를 끝까지 파고드는 백엔드 개발자입니다. 책임감이 강하고 소통을 잘합니다.",
            "career": CAREER, "project": PROJECT, "skill": "Java, Spring Boot, Kafka, MySQL, Redis",
            "edu": "한국대학교 컴퓨터공학과 졸업 (2015.03 ~ 2021.02)"}
CONTACT = f"홍길동 / {CONTACT_MARKER} / gildong@example.test / 010-1234-5678"


def body(**over) -> dict:
    return {"sections": {**SECTIONS, **over.pop("sections", {})}, "contact": CONTACT, "source": "form", **over}


@pytest.fixture(autouse=True)
def review_settings(account_settings, monkeypatch):               # noqa: F811
    s = dataclasses.replace(config.settings, review_provider="ollama", review_hmac_key=secrets.token_hex(32),
                            review_mode="full", review_allowed_user_ids=(), review_daily_limit=3,
                            review_versions_max=20, review_timeout_s=600, review_call_timeout_s=150,
                            review_lease_s=660, review_max_attempts=2, review_body_min=300, review_body_max=20000)
    monkeypatch.setattr(config, "settings", s)
    return s


@pytest.fixture
def allow(monkeypatch):
    def _allow(*uids: int, **over):
        s = dataclasses.replace(config.settings, review_allowed_user_ids=tuple(str(u) for u in uids), **over)
        monkeypatch.setattr(config, "settings", s)
        return s
    return _allow


def _tables_ok() -> bool:
    try:
        from app.db.session import fetch_one
        return bool(fetch_one("SELECT to_regclass('app_review_job') IS NOT NULL "
                              "AND to_regclass('app_identity') IS NOT NULL AS ok")["ok"])
    except Exception:                                               # noqa: BLE001
        return False


def sql(q: str, params=()):
    from app.db.session import connect
    with connect() as conn, conn.cursor() as cur:
        cur.execute(q, params)
        return cur.fetchall() if cur.description else None


@pytest.fixture
def db():
    if not _tables_ok():
        pytest.skip("026 표 없음 — db/migrations/026_resume_review.sql 을 적용할 것")
    from app.db.session import connect
    made: list[int] = []
    yield made
    with connect() as conn:
        for uid in made:
            conn.execute("DELETE FROM app_auth_event WHERE user_id = %s", (uid,))
            conn.execute("DELETE FROM app_user WHERE id = %s", (uid,))


@pytest.fixture
def clean_queue(db):
    """대기열을 잡는 테스트 — 테스트가 만들지 않은 일감이 줄 서 있으면 건너뛴다."""
    if sql("SELECT 1 FROM app_review_job WHERE status IN ('queued', 'running') LIMIT 1"):
        pytest.skip("대기열에 다른 일감이 있다 — 진짜 일감을 가짜 모델로 처리하지 않는다")
    return db


@pytest.fixture
def member(make_client, db, allow):                               # noqa: F811
    """가입 + 이력서 하나 + 허용 목록에 올린 회원을 만드는 함수. (client, uid, rid)."""
    uids: list[int] = []

    def _make(listed: bool = True):
        c = make_client()
        r = c.post("/api/account/signup", json={"email": f"t-{uuid.uuid4().hex[:10]}@example.test", "name": "테스트",
                                                "password": GOOD_PW, "agree_privacy": True, "age14": True})
        assert r.status_code == 200, r.text
        uid = r.json()["user"]["id"]
        db.append(uid)
        rid = c.post("/api/account/resumes", json={"title": "백엔드 v1"}).json()["id"]
        if listed:
            uids.append(uid)
            allow(*uids)
        return c, uid, rid
    return _make


@pytest.fixture
def wconn(db):
    from app.features.resume_review import repository as repo
    conn = repo.worker_connect(config.settings.dsn)
    yield conn
    conn.close()


class FakeLLM:
    """모델 자리에 끼우는 가짜 — 받은 요청을 적어 두고 정해 둔 답을 준다."""

    def __init__(self, script=None, digest: str | None = "fakedigest01"):
        self.calls: list[dict] = []
        self.script = script
        self._digest = digest

    def digest(self) -> str | None:
        return self._digest

    def chat(self, system: str, user: str, schema: dict, timeout: float | None = None) -> llm.Reply:
        self.calls.append({"system": system, "user": user, "schema": schema, "timeout": timeout})
        payload = json.loads(user)
        out = self.script(payload["section"], payload["text"], len(self.calls)) if self.script else []
        if isinstance(out, Exception):
            raise out
        return llm.Reply(out, 100, 50, 5)


def finding(n: int, section: str, quote: str, rubric: str = "R-METRIC-01", action: str = "ask_fact",
            rewrite: str = "", problem: str = "얼마나인지 알 수 없어요.", needs_fact=("전과 후의 값은 얼마인가요?",)) -> dict:
    return {"n": n, "section": section, "rubric_id": rubric, "quote": quote, "problem": problem, "action": action,
            "rewrite": rewrite, "needs_fact": list(needs_fact)}


def ready(wconn) -> None:
    """워커가 살아 있고 모델이 떠 있다고 적는다."""
    from app.features.resume_review import repository as repo
    repo.beat(wconn, True)


def save(c, rid: int, **over) -> dict:
    r = c.put(f"/api/account/resumes/{rid}/body", json=body(**over))
    assert r.status_code == 200, r.text
    return r.json()["version"]


def ack(c) -> None:
    from app.features.resume_review.service import CONSENT_TEXT
    r = c.put("/api/account/consents/resume_notice", json={"version": CONSENT_TEXT["resume_notice"][0]})
    assert r.status_code == 200, r.text
