"""이력서 첨삭 관리 화면(8774) API — 빈 상태가 정직한지, 감사·멈춤 쓰기가 맞는지, 드리프트 알림이 표본을 지키는지."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from urllib.parse import quote
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer

import pytest

from resume_clinic import store
from servers.resume_clinic import server


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    for name in ("DIR", "ITEMS", "RUNS", "AUDIT", "DECISIONS", "EDITIONS", "EVAL", "RAW", "OPTOUT", "HOLD", "CHANNELS", "PUBLIC"):
        p = getattr(store, name)
        monkeypatch.setattr(store, name, tmp_path / p.name)
    monkeypatch.setattr(store, "today", lambda: datetime.now(store.KST).date())
    yield


@pytest.fixture
def base():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(base, path):
    try:
        with urllib.request.urlopen(base + path) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def ago(**kw) -> str:
    return (datetime.now(store.KST) - timedelta(**kw)).isoformat(timespec="seconds")


def item(i, status="published", groups=("백엔드",), topic="resume", seen=None, code="PUB-OK"):
    return {"id": f"yt:{i}", "source": "youtube", "title": f"백엔드 이력서 {i}", "channel": "c", "published_on": "2026-11-01",
            "status": status, "groups": list(groups), "topic": topic, "reason_code": code, "reason": "r",
            "first_seen": seen or ago(days=1), "decided_at": seen or ago(days=1)}


def test_empty_store_is_honest(base):
    code, s = get(base, "/api/status")
    assert code == 200
    st = {a["key"]: a["state"] for a in s["areas"]}
    assert st == {"collect": "none", "filter": "none", "content": "none", "usage": "none", "edition": "none"}
    assert "데이터 없음" in s["headline"] and "아직 수집 회차가 없습니다" in s["sentence"]
    assert s["sources"]["youtube"]["last_run"] is None and s["hold"] is False
    assert get(base, "/api/items")[1] == []
    assert get(base, "/api/alerts")[1] == []
    ed = get(base, "/api/edition?year=2026")[1]
    assert ed["exists"] is False and ed["year"] == 2026
    f = get(base, "/api/funnel?days=7")[1]
    assert f["youtube"]["runs"] == 0 and f["reject_codes"] == []
    a = get(base, "/api/audit/summary")[1]
    assert a["done"] == 0 and a["target"] == 30 and a["precision"] is None
    assert get(base, "/api/eval")[1] == {"rows": []}


def test_source_error_text_and_reject_codes(base):
    store.append_jsonl(store.RUNS, {"source": "youtube", "started": ago(hours=2), "finished": ago(hours=2), "ok": True, "new": 3, "rule_pass": 2})
    store.append_jsonl(store.RUNS, {"source": "instagram", "started": ago(hours=1), "finished": ago(hours=1), "ok": False,
                                    "errors": ["challenge: 로그인 확인 화면"]})
    store.save_items({"yt:1": item(1), "yt:2": item(2, "rejected", code="X-SHORT"), "yt:3": item(3, "rejected", code="X-SHORT"),
                      "yt:4": item(4, "rejected", code="X-AD")})
    s = get(base, "/api/status")[1]
    assert s["sources"]["instagram"]["error"] == "challenge: 로그인 확인 화면"
    areas = {a["key"]: a for a in s["areas"]}
    assert areas["collect"]["state"] == "warn" and "인스타" in areas["collect"]["note"]
    assert areas["content"]["state"] == "ok"
    f = get(base, "/api/funnel?days=7")[1]
    assert f["reject_codes"][0] == {"code": "X-SHORT", "n": 2}
    al = get(base, "/api/alerts")[1]
    assert any(a["area"] == "수집" and "challenge" in a["text"] for a in al)


def test_group_drift_this_week_vs_last(base):
    store.save_items({"yt:1": item(1, groups=("게임",), seen=ago(days=10)), "yt:2": item(2, groups=("백엔드",), seen=ago(days=1))})
    al = get(base, "/api/alerts")[1]
    assert any("게임 이번 주 0편 (지난주 1편)" in a["text"] for a in al)
    s = get(base, "/api/status")[1]
    assert {a["key"]: a["state"] for a in s["areas"]}["content"] == "warn"
    d = get(base, "/api/distribution")[1]
    assert d["groups"]["게임"] == {"all": 1, "this_week": 0, "last_week": 1}
    assert d["total"] == {"all": 2, "this_week": 1, "last_week": 1}


def test_pass_rate_drift_needs_samples(base):
    store.append_jsonl(store.RUNS, {"source": "youtube", "started": ago(days=10), "finished": ago(days=10), "ok": True, "new": 10, "rule_pass": 9})
    store.append_jsonl(store.RUNS, {"source": "youtube", "started": ago(days=1), "finished": ago(days=1), "ok": True, "new": 10, "rule_pass": 1})
    al = get(base, "/api/alerts")[1]
    assert any("판단 보류 (표본 부족" in a["text"] for a in al) and not any(a["lvl"] == "warn" and "통과율" in a["text"] for a in al)
    store.append_jsonl(store.RUNS, {"source": "youtube", "started": ago(days=9), "finished": ago(days=9), "ok": True, "new": 40, "rule_pass": 36})
    store.append_jsonl(store.RUNS, {"source": "youtube", "started": ago(days=2), "finished": ago(days=2), "ok": True, "new": 40, "rule_pass": 4})
    al = get(base, "/api/alerts")[1]
    assert any(a["lvl"] == "warn" and "통과율 90% → 10%" in a["text"] for a in al)


def test_audit_post_and_summary(base):
    store.save_items({f"yt:{i}": item(i) for i in range(5)})
    sample = get(base, "/api/audit/sample?n=30")[1]
    assert len(sample) == 5 and all("status" not in r and "reason_code" not in r for r in sample)
    assert post(base, "/api/audit", {"id": "yt:0", "label": "maybe"})[0] == 400
    assert post(base, "/api/audit", {"id": "nope", "label": "correct"})[0] == 400
    assert post(base, "/api/audit", {"id": "yt:0", "label": "correct"}) == (200, {"ok": True})
    assert post(base, "/api/audit", {"id": "yt:1", "label": "wrong", "reason": "직군 틀림"})[0] == 200
    a = get(base, "/api/audit/summary")[1]
    assert (a["done"], a["correct"], a["wrong"]) == (2, 1, 1) and a["precision"] is None      # 30 미만 → 판단 보류
    assert a["labels"]["yt:1"] == {"label": "wrong", "reason": "직군 틀림"}
    assert len(get(base, "/api/audit/sample?n=30")[1]) == 5                                     # 이번 주 판정한 것도 표본에 남는다
    tr = get(base, "/api/item?id=yt:1")[1]["trace"]
    assert tr[-1]["step"] == "audit" and tr[-1]["result"] == "wrong"


def test_hold_roundtrip(base):
    assert post(base, "/api/hold", {"on": True}) == (200, {"hold": True})
    s = get(base, "/api/status")[1]
    assert s["hold"] is True and s["hold_since"] and "멈춤 스위치" in s["sentence"]
    assert get(base, "/api/alerts")[1][0]["area"] == "게시"
    assert post(base, "/api/hold", {"on": False}) == (200, {"hold": False})
    assert get(base, "/api/status")[1]["hold"] is False


def test_item_and_edition_trace(base):
    store.save_items({"yt:1": {**item(1), "caption": "원문"}})
    code, r = get(base, "/api/item?id=yt:1")
    assert code == 200 and "caption" not in r["item"]
    assert get(base, "/api/item?id=yt:zzz")[0] == 404
    store.trace("edition:2026:백엔드:impact-numbers", "edition", "add", ["t1"], "근거 둘 이상", year=2026)
    code, r = get(base, "/api/item?id=" + quote("edition:2026:백엔드:impact-numbers"))
    assert code == 200 and r["item"] is None and r["trace"][0]["result"] == "add"


def test_static_and_traversal(base):
    with urllib.request.urlopen(base + "/") as r:
        assert r.status == 200 and b"<html" in r.read().lower()
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(base + "/../server.py")
