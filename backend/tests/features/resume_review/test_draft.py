"""자동 저장 초안(027) API — 문지기·남의 id·rev 충돌·판 저장이 지운다·주민등록번호·글을 되돌려 보내지 않음·CASCADE.

DB 테스트다(027 이 없으면 건너뛴다). 맨 아래 하나는 DB 없이 도는 정적 검사(워커가 초안 표를 읽지 않는다).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.features.resume_review.conftest import MARKER, body, save, sql

A = "/api/account"
FORM = {"v": 1, "career": [{"company": "가나다소프트", "lines": [f"- {MARKER} 결제 모듈을 만들었습니다."]}],
        "contact": {"name": "홍길동"}}


def _draft_table() -> bool:
    try:
        return bool(sql("SELECT to_regclass('app_resume_draft') IS NOT NULL AS ok")[0]["ok"])
    except Exception:                                               # noqa: BLE001
        return False


@pytest.fixture
def drafts(db):
    if not _draft_table():
        pytest.skip("027 표 없음 — db/migrations/027_resume_draft.sql 을 적용할 것")
    return db


def put(c, path: str, **kw):
    return c.put(A + path, json={"form": FORM, **kw})


def delete(c, path: str):
    return c.request("DELETE", A + path, json={})


@pytest.mark.db
def test_gate_and_foreign_ids(drafts, member):
    a, _, a_rid = member()
    b, _, _ = member()
    hidden, _, h_rid = member(listed=False)
    for path in ("/resume-drafts/new", f"/resumes/{h_rid}/draft"):        # 목록에 없는 회원은 전부 404
        assert hidden.get(A + path).status_code == 404
        assert put(hidden, path, rev=0).status_code == 404
        assert delete(hidden, path).status_code == 404
    assert put(a, f"/resumes/{a_rid}/draft", rev=0).status_code == 200
    for r in (b.get(f"{A}/resumes/{a_rid}/draft"), put(b, f"/resumes/{a_rid}/draft", rev=1),
              delete(b, f"/resumes/{a_rid}/draft")):                       # 남의 이력서 = 없는 이력서
        assert r.status_code == 404 and MARKER not in r.text
    assert a.get(f"{A}/resumes/{a_rid}/draft").json()["draft"]["form"] == FORM   # b 가 지우지 못했다
    assert b.get(A + "/resume-drafts/new").json() == {"draft": None}            # 새 이력서 초안은 회원마다 따로


@pytest.mark.db
def test_new_draft_rev_cycle(drafts, member):
    c, uid, _ = member()
    assert c.get(A + "/resume-drafts/new").json() == {"draft": None}
    r = put(c, "/resume-drafts/new", title="백엔드", rev=0)
    assert r.status_code == 200 and r.json()["draft"]["rev"] == 1 and "form" not in r.json()["draft"]
    assert MARKER not in r.text                                            # 쓰기 응답은 글을 되돌려 주지 않는다
    got = c.get(A + "/resume-drafts/new").json()["draft"]
    assert got["form"] == FORM and got["title"] == "백엔드" and got["base_seq"] is None and got["updated_at"]
    stale = put(c, "/resume-drafts/new", rev=0)                            # 다른 창이 먼저 썼다
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "conflict"
    assert stale.json()["detail"]["current_rev"] == 1 and MARKER not in stale.text
    assert put(c, "/resume-drafts/new", rev=1).json()["draft"]["rev"] == 2
    assert put(c, "/resume-drafts/new").json()["draft"]["rev"] == 3        # rev 없이 = 확인하지 않고 덮어쓴다
    assert delete(c, "/resume-drafts/new").json() == {"ok": True, "deleted": True}
    assert c.get(A + "/resume-drafts/new").json() == {"draft": None}
    gone = put(c, "/resume-drafts/new", rev=3)                             # 본 초안이 지워졌다 — 되살리지 않는다
    assert gone.status_code == 409 and gone.json()["detail"]["current_rev"] == 0
    assert sql("SELECT count(*) AS n FROM app_resume_draft WHERE user_id = %s", (uid,))[0]["n"] == 0


@pytest.mark.db
def test_saving_a_version_deletes_the_resume_draft(drafts, member):
    c, uid, rid = member()
    r = put(c, f"/resumes/{rid}/draft", rev=0, base_seq=0)
    assert r.status_code == 200 and r.json()["draft"]["base_seq"] == 0
    put(c, "/resume-drafts/new", rev=0)                                    # 새 이력서 초안은 그대로 남아야 한다
    save(c, rid)
    assert c.get(f"{A}/resumes/{rid}/draft").json() == {"draft": None}
    assert c.get(A + "/resume-drafts/new").json()["draft"] is not None
    put(c, f"/resumes/{rid}/draft", rev=0, base_seq=1)
    again = c.put(f"{A}/resumes/{rid}/body", json=body())                  # 같은 글(있던 판)이어도 초안은 끝났다
    assert again.status_code == 200 and again.json()["created"] is False
    assert c.get(f"{A}/resumes/{rid}/draft").json() == {"draft": None}


@pytest.mark.db
def test_rejects_without_echo(drafts, member, capsys):
    c, _, rid = member()
    rrn = c.put(f"{A}/resumes/{rid}/draft", json={"form": {"contact": {"x": f"{MARKER} 900101-1234567"}}, "rev": 0})
    assert rrn.status_code == 400 and rrn.json()["detail"]["code"] == "rrn"
    assert MARKER not in rrn.text and "900101" not in rrn.text
    big = c.put(f"{A}/resumes/{rid}/draft", json={"form": {"x": MARKER + "가" * 25000}, "rev": 0})
    assert big.status_code == 400 and big.json()["detail"]["code"] == "too_long" and MARKER not in big.text
    bad = c.put(f"{A}/resumes/{rid}/draft", json={"form": [MARKER], "rev": 0})
    assert bad.status_code == 400 and bad.json() == {"detail": {"code": "bad_request", "error": "요청 형식이 올바르지 않습니다"}}
    bad2 = c.put(A + "/resume-drafts/new", json={"form": {}, "title": MARKER * 20, "rev": 0})
    assert bad2.status_code == 400 and MARKER not in bad2.text
    nul = c.put(f"{A}/resumes/{rid}/draft", json={"form": {"x": "가\u0000나"}, "rev": 0})
    assert nul.status_code == 200                                          # NUL 은 지우고 저장한다(jsonb 가 못 담는다)
    assert c.get(f"{A}/resumes/{rid}/draft").json()["draft"]["form"] == {"x": "가나"}
    assert c.get(f"{A}/resumes/{rid}/draft").json()["draft"]["rev"] == 1
    out = capsys.readouterr()
    assert MARKER not in out.out + out.err and "900101" not in out.out + out.err


@pytest.mark.db
def test_writes_need_json_and_origin(drafts, member):
    c, _, rid = member()
    form = c.put(f"{A}/resumes/{rid}/draft", data={"form": MARKER})
    assert form.status_code == 403 and MARKER not in form.text
    from fastapi.testclient import TestClient
    from app.main import app
    bare = TestClient(app)
    bare.cookies.set("dg_session", c.cookies.get("dg_session"))
    assert bare.put(f"{A}/resumes/{rid}/draft", json={"form": FORM, "rev": 0}).status_code == 403
    assert bare.request("DELETE", A + "/resume-drafts/new", json={}).status_code == 403
    bare.close()


@pytest.mark.db
def test_resume_delete_and_withdrawal_cascade(drafts, member):
    c, uid, rid = member()
    put(c, f"/resumes/{rid}/draft", rev=0)
    put(c, "/resume-drafts/new", rev=0)
    assert c.request("DELETE", f"{A}/resumes/{rid}", json={}).status_code == 200
    assert sql("SELECT count(*) AS n FROM app_resume_draft WHERE user_id = %s AND resume_id IS NOT NULL", (uid,))[0]["n"] == 0
    from app.features.account import repository as account_repo
    account_repo.delete_user(uid)
    assert sql("SELECT count(*) AS n FROM app_resume_draft WHERE user_id = %s", (uid,))[0]["n"] == 0


def test_worker_and_prompts_never_read_drafts():
    """초안은 모델·워커로 가지 않는다 — 워커·프롬프트·모델 호출 코드에 초안 표 이름이 없다(DB 없이 도는 검사)."""
    root = Path(__file__).resolve().parents[3] / "app" / "features" / "resume_review"
    for name in ("worker.py", "prompts.py", "llm.py", "goldgate.py", "cleanup.py"):
        assert "app_resume_draft" not in (root / name).read_text(encoding="utf-8"), name
