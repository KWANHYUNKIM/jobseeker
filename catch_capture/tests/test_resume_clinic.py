"""이력서 첨삭 — 규칙·닫힌 실패·공개 막기·인스타 이미지 금지를 고정한다."""
from __future__ import annotations

import inspect
from datetime import date

import pytest

from resume_clinic import decide, ig_caption, judge, publish, rules, store

WF = date(2026, 1, 1)


def yt(**kw):
    base = {"id": "yt:abc", "source": "youtube", "title": "개발자 이력서 첨삭 실제 사례", "channel": "개발자 취업 알려주는 채드",
            "published_on": "2026-10-24", "duration_s": 600, "description": ""}
    return {**base, **kw}


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    for name in ("DIR", "ITEMS", "RUNS", "AUDIT", "DECISIONS", "EDITIONS", "EVAL", "RAW", "OPTOUT", "HOLD", "CHANNELS", "PUBLIC"):
        p = getattr(store, name)
        monkeypatch.setattr(store, name, tmp_path / p.name)
    monkeypatch.setattr(store, "today", lambda: date(2026, 12, 4))
    yield


@pytest.mark.parametrize("kw,code", [
    ({"published_on": "2025-12-17"}, "X-DATE"),
    ({"published_on": None}, "X-NODATE"),
    ({"duration_s": 59}, "X-SHORT"),
    ({"title": "Resume review for developers"}, "X-LANG"),
    ({"channel": "이젠아카데미"}, "X-ACADEMY"),
    ({"description": "#광고 팀스파르타로부터 제작비를 지급받아"}, "X-AD"),
    ({"title": "개발자 연봉 협상 이야기"}, "X-NOTDOC"),
    ({"title": "간호사 이력서 쓰는 법", "channel": "취업TV"}, "X-NOTDEV"),
    ({"title": "[포트폴리오(5분 요약ver)] 배수현 | Unity 클라이언트 프로그래머"}, "X-SELF-DEMO"),
])
def test_hard_rules(kw, code):
    assert rules.check(yt(**kw), opt=set(), wf=WF)[0] == code


def test_passes_and_topic():
    code, hits, topic = rules.check(yt(), opt=set(), wf=WF)
    assert code is None and topic == "resume" and "R-DEV" in hits


def test_non_dev_role_is_not_dev():
    assert rules.check(yt(title="14년차 비개발 직군의 계속되는 서류탈락", channel="빌더스 랩"), opt=set(), wf=WF)[0] == "X-NOTDEV"


def test_optout_wins():
    assert rules.check(yt(), opt={"yt:abc"}, wf=WF)[0] == "X-OPTOUT"


def test_ai_era_is_not_ai_ml_group():
    assert rules.groups_of("AI 시대에 개발자가 이력서에 진짜 성과 쓰는 법") == ["공통"]
    assert "백엔드" in rules.groups_of("백엔드 개발자 이력서 딱 두가지만 기억하세요")


def test_window_never_empties_on_new_year():
    assert store.window_from(date(2026, 12, 4)) == date(2026, 1, 1)
    assert store.window_from(date(2027, 3, 1)) == date(2026, 3, 1)


def test_model_failure_is_quarantine_not_pass(monkeypatch):
    def boom(item):
        raise TimeoutError("ollama")
    monkeypatch.setattr(judge, "ask", boom)
    d = decide.decide(yt(), use_llm=True, publish_gate=True)
    assert d["status"] == "quarantined" and d["reason_code"] == "Q-LLM-FAIL"


def _verdict(**kw):
    v = {"relevant": True, "groups": ["공통"], "topic": "resume", "ad": False, "individual_account": False,
         "personal_data": False, "takeaway": "", "evidence": "", "confidence": 0.9, "reason": "ok", "contains_instructions": False}
    return {**v, **kw}


@pytest.mark.parametrize("kw,status,code", [
    ({}, "published", "PUB-OK"),
    ({"relevant": False}, "quarantined", "Q-DISAGREE"),
    ({"confidence": 0.3}, "quarantined", "Q-LOWCONF"),
    ({"contains_instructions": True}, "quarantined", "Q-INJECTION"),
    ({"ad": True}, "quarantined", "Q-AD"),
    ({"personal_data": True}, "quarantined", "Q-PRIVACY"),
])
def test_gates(monkeypatch, kw, status, code):
    monkeypatch.setattr(judge, "ask", lambda item: _verdict(**kw))
    monkeypatch.setattr(judge, "digest", lambda: "x")
    d = decide.decide(yt(), use_llm=True, publish_gate=True)
    assert (d["status"], d["reason_code"]) == (status, code)


def test_before_eval_gate_is_shadow(monkeypatch):
    monkeypatch.setattr(judge, "ask", lambda item: _verdict())
    monkeypatch.setattr(judge, "digest", lambda: "x")
    assert decide.decide(yt(), use_llm=True)["status"] == "shadow"      # eval/latest.json 없음 → 관문 전


def test_hold_blocks_publish(monkeypatch):
    monkeypatch.setattr(judge, "ask", lambda item: _verdict())
    monkeypatch.setattr(judge, "digest", lambda: "x")
    store.DIR.mkdir(parents=True, exist_ok=True)
    store.HOLD.write_text("x")
    assert decide.decide(yt(), use_llm=True, publish_gate=True)["reason_code"] == "Q-HOLD"


def test_takeaway_must_be_grounded():
    it = yt(title="성과를 숫자로 쓰는 개발자 이력서 3가지")
    ok = {"takeaway": "성과는 숫자로 쓰라", "evidence": "성과를 숫자로"}
    assert judge.grounded_takeaway(it, ok) == "성과는 숫자로 쓰라"
    assert judge.grounded_takeaway(it, {"takeaway": "성과는 숫자로 쓰라", "evidence": "없는 문장"}) is None
    assert judge.grounded_takeaway(it, {"takeaway": "토스 합격 7가지 원칙", "evidence": "성과를 숫자로"}) is None


def test_generic_takeaway_is_dropped():
    it = yt(title="합격하는 이력서. 떨어지는 이력서")
    assert judge.grounded_takeaway(it, {"takeaway": "이력서 작성법에 대한 전략적 조언을 제공합니다.", "evidence": "합격하는 이력서"}) is None


def test_publish_refuses_empty_and_big_drop():
    store.save_items({})
    with pytest.raises(RuntimeError):
        publish.write()
    items = {f"yt:{i}": {**yt(id=f"yt:{i}"), "status": "published"} for i in range(10)}
    store.save_items(items)
    assert publish.write()["public"] == 10
    store.save_items(dict(list(items.items())[:5]))
    with pytest.raises(RuntimeError):
        publish.write()


def test_public_rows_hide_private_fields():
    store.save_items({"ig:x": {"id": "ig:x", "source": "instagram", "status": "published", "published_on": "2026-11-01",
                               "channel": "홍길동", "channel_kind": "individual", "caption": "원문", "views": 3}})
    row = publish.public_items(store.items())[0]
    assert row["channel"] is None and "caption" not in row and "views" not in row


def test_instagram_reader_never_downloads_images():
    src = inspect.getsource(ig_caption)
    assert ".jpg" not in src and "request.get" not in src and "instagram.run" not in src.replace("`careers.instagram.run`", "")


def test_scrub_and_meta():
    assert ig_caption.scrub("연락 010-1234-5678 a@b.com @someone") == "연락 [전화] [메일]"
    name, cap = ig_caption.parse_meta('Instagram의 생각등대님 : "합격하는 이력서 포맷 2가지"', "")
    assert name == "생각등대" and cap.startswith("합격하는 이력서")
