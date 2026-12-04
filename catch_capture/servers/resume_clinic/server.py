"""이력서 첨삭 관리 화면(8774) — 사람 없이 도는 수집·판정이 잘 도는지, 왜 그렇게 정했는지 보는 곳.

머신러닝·데이터 분석 담당과 운영자가 본다. 캡션 원문·제외 항목·판정을 쓰는 곳이 있어서 **127.0.0.1 에만 붙는다.**
화면(static/)은 IT_Company 디자인 시안에서 고른 것을 그대로 쓴다.

  GET  /api/status                 지금 상태 한 문장 · 다섯 영역(areas) · 출처별 마지막 회차(+오류 글) · 멈춤 스위치 · 시험 관문 · 판 번호
  GET  /api/funnel?days=7          출처별 수집→규칙→판정→공개/제외/보류/그림자 + 날짜별 + 제외 사유 코드별 건수
  GET  /api/alerts                 바뀐 것 — 이번 주 vs 지난주(직군·주제·통과율), 수집 실패, 판 번호 바뀜
  GET  /api/audit/summary          이번 주 감사 진행(목표 30, 맞음·틀림)
  GET  /api/items?status=&source=&group=&q=&limit=
  GET  /api/item?id=               항목 + 결정 기록(왜 이렇게 했나) — edition:<연도>:<직군>:<키> 는 item=null + 기록
  GET  /api/distribution           직군·주제 분포(이번 주 vs 지난주) · 빈 직군
  GET  /api/edition?year=2026      연도판 + 지난해와의 차이
  GET  /api/audit/sample?n=30      주간 표본(공개·제외 상태를 숨긴 채)
  POST /api/audit                  {id, label: correct|wrong, reason}
  GET  /api/eval                   최근 시험 결과
  POST /api/hold                   {on: true|false}

    python -m servers.resume_clinic.server            # 127.0.0.1:8774
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent.parent))  # catch_capture 루트

import argparse
import json
import mimetypes
import random
from collections import Counter
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from resume_clinic import judge, store  # noqa: E402

DEFAULT_PORT = 8774
STATIC = _Path(__file__).resolve().parent / "static"
MAX_BODY = 8 * 1024
STATUSES = ("published", "rejected", "quarantined", "shadow", "removed")
SOURCES = ("youtube", "instagram")
STALE_H = 48                 # 제안값 — 마지막 성공이 이보다 오래면 '확인 필요'
DRIFT_MIN_N = 30             # 제안값 — 통과율 비교는 두 주 모두 새 항목이 이만큼 있을 때만
DRIFT_PP = 0.15              # 제안값 — 통과율이 15%p 넘게 움직이면 알림
AUDIT_TARGET = 30


def _runs(days: int) -> list[dict]:
    cut = (datetime.now(store.KST) - timedelta(days=days)).isoformat()
    return [r for r in store.read_jsonl(store.RUNS) if str(r.get("started", "")) >= cut]


def _kst(iso: str | None) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(iso))
        return d if d.tzinfo else d.replace(tzinfo=store.KST)
    except (TypeError, ValueError):
        return None


def _sources(runs: list[dict]) -> dict:
    src = {}
    for s in SOURCES:
        rs = [r for r in runs if r.get("source") == s]
        ok = [r for r in rs if r.get("ok")]
        errs = rs[-1].get("errors", [])[:5] if rs else []
        src[s] = {"last_run": rs[-1]["started"] if rs else None, "last_ok": ok[-1]["finished"] if ok else None,
                  "ok": bool(rs and rs[-1].get("ok")), "errors": errs, "error": (errs[0] if errs else None),
                  "runs": len(rs)}
    return src


def _week_rows(items: list[dict], key: str = "first_seen") -> tuple[list[dict], list[dict]]:
    now = datetime.now(store.KST)
    w1, w2 = now - timedelta(days=7), now - timedelta(days=14)
    this, last = [], []
    for i in items:
        d = _kst(i.get(key))
        if d and d >= w1:
            this.append(i)
        elif d and d >= w2:
            last.append(i)
    return this, last


def areas(items: dict, runs: list[dict], src: dict, ev: dict, alerts_: list[dict]) -> list[dict]:
    """다섯 영역 — 수집·걸러내기·게시 내용·이용·연도판. 모르면 'none'(데이터 없음), 정상으로 세지 않는다."""
    out = []
    cut = (datetime.now(store.KST) - timedelta(hours=STALE_H)).isoformat()
    if not runs:
        out.append({"key": "collect", "name": "수집", "state": "none", "note": "아직 수집 회차가 없어요"})
    else:
        bad = [s for s, v in src.items() if v["runs"] and (not v["last_ok"] or v["last_ok"] < cut)]
        never = [s for s, v in src.items() if not v["runs"]]
        name = {"youtube": "유튜브", "instagram": "인스타"}
        if bad:
            out.append({"key": "collect", "name": "수집", "state": "warn",
                        "note": f"{', '.join(name[b] for b in bad)} 마지막 성공이 {STALE_H}시간 넘음"})
        else:
            out.append({"key": "collect", "name": "수집", "state": "ok",
                        "note": f"{STALE_H}시간 안에 성공" + (f" · {', '.join(name[n] for n in never)} 회차 없음" if never else "")})
    recent = [r for r in runs if str(r.get("started", "")) >= (datetime.now(store.KST) - timedelta(days=14)).isoformat()]
    drift = [a for a in alerts_ if a["area"] == "걸러내기" and a["lvl"] == "warn"]
    q = sum(1 for v in items.values() if v.get("status") == "quarantined")
    if not recent:
        out.append({"key": "filter", "name": "걸러내기", "state": "none", "note": "최근 14일 회차 없음 — 통과율 계산 불가"})
    elif drift:
        out.append({"key": "filter", "name": "걸러내기", "state": "warn", "note": drift[0]["text"]})
    else:
        out.append({"key": "filter", "name": "걸러내기", "state": "ok", "note": f"통과율 큰 변화 없음 · 격리 {q}건"})
    pub = [v for v in items.values() if v.get("status") == "published"]
    gone = [a for a in alerts_ if a["area"] == "게시 내용"]
    if not pub:
        out.append({"key": "content", "name": "게시 내용", "state": "none", "note": "공개된 카드가 없어요"})
    elif gone:
        out.append({"key": "content", "name": "게시 내용", "state": "warn", "note": gone[0]["text"]})
    else:
        empty = [g for g in store.GROUPS if not any(g in (v.get("groups") or []) for v in pub)]
        out.append({"key": "content", "name": "게시 내용", "state": "ok",
                    "note": f"공개 {len(pub)}편" + (f" · 빈 직군 {len(empty)}곳" if empty else "")})
    out.append({"key": "usage", "name": "이용", "state": "none", "note": "클릭 기록이 아직 연결되지 않았어요 — 계산 불가"})
    ed = store.load_json(store.EDITIONS / f"{store.today().year}.json", {})
    if not ed:
        out.append({"key": "edition", "name": "연도판", "state": "none",
                    "note": f"{store.today().year}판이 아직 없어요 — 수집 회차 끝에 만들어져요"})
    else:
        n = sum(len(v) for v in ed.get("groups", {}).values())
        out.append({"key": "edition", "name": "연도판", "state": "ok",
                    "note": f"{ed.get('year')}판 {'동결됨' if ed.get('frozen') else '진행 중'} · 문장 {n}개"})
    return out


def status() -> dict:
    items = store.items()
    tot = Counter(v.get("status") for v in items.values())
    runs = store.read_jsonl(store.RUNS)
    src = _sources(runs)
    ev = store.load_json(store.EVAL / "latest.json", {})
    stale = [s for s, v in src.items() if v["runs"] and (not v["last_ok"] or v["last_ok"] < (datetime.now(store.KST) - timedelta(hours=STALE_H)).isoformat())]
    parts = []
    if store.held():
        parts.append("멈춤 스위치가 켜져 있어 새로 공개하지 않습니다")
    if not runs:
        parts.append("아직 수집 회차가 없습니다")
    if stale:
        parts.append(f"{', '.join(stale)} 수집이 {STALE_H}시간 넘게 성공하지 못했습니다")
    if tot.get("quarantined"):
        parts.append(f"보류 {tot['quarantined']}건이 주간 점검을 기다립니다")
    sentence = " · ".join(parts) or f"정상 — 모든 출처가 {STALE_H}시간 안에 돌았습니다"
    ar = areas(items, runs, src, ev, alerts())
    warn = sum(1 for a in ar if a["state"] in ("warn", "bad"))
    none = sum(1 for a in ar if a["state"] == "none")
    headline = f"{len(ar)}개 영역 중 {warn}곳 확인 필요 · {none}곳 데이터 없음" if warn or none else f"{len(ar)}개 영역 모두 정상"
    return {"sentence": sentence, "headline": headline, "areas": ar, "hold": store.held(),
            "hold_since": store.HOLD.read_text(encoding="utf-8").strip() if store.held() else None,
            "sources": src, "totals": {k: tot.get(k, 0) for k in STATUSES},
            "eval": {k: {"passed": v.get("passed"), "why": v.get("why"), "precision": v.get("precision")} for k, v in ev.get("sources", {}).items()},
            "eval_at": ev.get("at"), "window_from": store.window_from().isoformat(),
            "versions": {"model": ev.get("model") or judge.MODEL, "prompt_ver": ev.get("prompt_ver") or judge.PROMPT_VER,
                         "digest": ev.get("digest"), "code_prompt_ver": judge.PROMPT_VER},
            "now": store.now()}


def funnel(days: int) -> dict:
    keys = ("collected", "new", "rule_pass", "judged", "published", "rejected", "quarantined", "shadow")
    out = {}
    for s in ("youtube", "instagram"):
        rs = [r for r in _runs(days) if r.get("source") == s]
        tot = {k: sum(r.get(k, 0) for r in rs) for k in keys}
        by_day: dict[str, dict] = {}
        for r in rs:
            d = str(r.get("started", ""))[:10]
            row = by_day.setdefault(d, {k: 0 for k in keys})
            for k in keys:
                row[k] += r.get(k, 0)
        out[s] = {"total": tot, "series": [{"date": d, **v} for d, v in sorted(by_day.items())], "runs": len(rs)}
    cut = (datetime.now(store.KST) - timedelta(days=days)).isoformat()
    rej = [i for i in store.items().values() if i.get("status") == "rejected"]
    out["reject_codes"] = [{"code": c, "n": n} for c, n in Counter(i.get("reason_code") or "-" for i in rej).most_common()]
    out["reject_codes_days"] = [{"code": c, "n": n} for c, n in
                                Counter(i.get("reason_code") or "-" for i in rej if (i.get("decided_at") or "") >= cut).most_common()]
    out["days"] = days
    return out


def alerts() -> list[dict]:
    """바뀐 것 — 이번 주(7일) vs 지난주(8~14일). 기준값은 전부 제안값(4주 회차가 쌓이면 다시 정한다)."""
    out: list[dict] = []
    now = store.now()
    runs = store.read_jsonl(store.RUNS)
    src = _sources(runs)
    name = {"youtube": "유튜브", "instagram": "인스타그램"}
    for s, v in src.items():
        if v["runs"] and not v["ok"]:
            out.append({"lvl": "warn", "area": "수집", "text": f"{name[s]} 마지막 회차 실패" + (f" — {v['error'][:80]}" if v["error"] else ""),
                        "changed": [], "at": v["last_run"]})
    # 통과율(규칙 통과 / 새 항목) — 출처별, 두 주 모두 표본이 넉넉할 때만
    nw = datetime.now(store.KST)
    for s in SOURCES:
        def rate(lo, hi):
            rs = [r for r in runs if r.get("source") == s and lo <= str(r.get("started", "")) < hi]
            new = sum(r.get("new", 0) for r in rs)
            return (sum(r.get("rule_pass", 0) for r in rs) / new if new else None), new
        a, na = rate((nw - timedelta(days=7)).isoformat(), "9999")
        b, nb = rate((nw - timedelta(days=14)).isoformat(), (nw - timedelta(days=7)).isoformat())
        if a is None or b is None:
            continue
        if na < DRIFT_MIN_N or nb < DRIFT_MIN_N:
            out.append({"lvl": "info", "area": "걸러내기", "text": f"{name[s]} 규칙 통과율 비교 판단 보류 (표본 부족: {na}·{nb}건)",
                        "changed": [], "at": now})
        elif abs(a - b) > DRIFT_PP:
            out.append({"lvl": "warn", "area": "걸러내기", "text": f"{name[s]} 규칙 통과율 {b:.0%} → {a:.0%}",
                        "changed": [], "at": now})
    # 직군·주제 — 공개 카드, 지난주에 있었는데 이번 주 0
    pub = [i for i in store.items().values() if i.get("status") == "published"]
    this, last = _week_rows(pub)
    def cnt(rows, key):
        c = Counter()
        for r in rows:
            v = r.get(key) or []
            for x in (v if isinstance(v, list) else [v]):
                c[x] += 1
        return c
    for key, label, names in (("groups", "직군", [*store.GROUPS, store.COMMON]), ("topic", "주제", store.TOPICS)):
        ct, cl = cnt(this, key), cnt(last, key)
        for g in names:
            if cl.get(g) and not ct.get(g):
                out.append({"lvl": "warn", "area": "게시 내용", "text": f"{label} {g} 이번 주 0편 (지난주 {cl[g]}편)", "changed": [], "at": now})
    # 판 번호 — 시험 기록에서 모델·프롬프트가 바뀐 때
    hist = store.read_jsonl(store.EVAL / "history.jsonl")
    for prev, cur in zip(hist, hist[1:]):
        if (cur.get("at") or "") < (nw - timedelta(days=14)).isoformat():
            continue
        ch = [f"{k} {prev.get(k)} → {cur.get(k)}" for k in ("model", "prompt_ver", "digest") if prev.get(k) != cur.get(k)]
        if ch:
            out.append({"lvl": "info", "area": "걸러내기", "text": "판정 설정이 바뀌었어요 — 통과율 비교는 같은 판끼리만",
                        "changed": ch, "at": cur.get("at")})
    if store.held():
        out.insert(0, {"lvl": "warn", "area": "게시", "text": "멈춤 스위치(HOLD) 켜짐 — 새 카드는 보류로만 쌓임", "changed": [],
                       "at": store.HOLD.read_text(encoding="utf-8").strip()})
    return out


def audit_summary() -> dict:
    y, w, _ = store.today().isocalendar()
    rows = [r for r in store.read_jsonl(store.AUDIT) if (_kst(r.get("ts")) and _kst(r["ts"]).isocalendar()[:2] == (y, w))]
    last = {}
    for r in rows:
        last[r["id"]] = r                      # 같은 항목을 다시 판정하면 마지막 것
    c = Counter(r["label"] for r in last.values())
    done = len(last)
    return {"week": f"{y}-W{w:02d}", "seed": w, "target": AUDIT_TARGET, "done": done,
            "correct": c.get("correct", 0), "wrong": c.get("wrong", 0),
            "precision": (c.get("correct", 0) / done) if done >= AUDIT_TARGET else None,
            "labels": {k: {"label": v["label"], "reason": v.get("reason", "")} for k, v in last.items()}}


def list_items(q: dict) -> list[dict]:
    items = list(store.items().values())
    st, src, grp, text = (q.get(k, [None])[0] for k in ("status", "source", "group", "q"))
    lim = int(q.get("limit", ["200"])[0])
    if st:
        items = [i for i in items if i.get("status") == st]
    if src:
        items = [i for i in items if i.get("source") == src]
    if grp:
        items = [i for i in items if grp in (i.get("groups") or [])]
    if text:
        t = text.lower()
        items = [i for i in items if t in f"{i.get('title') or ''} {i.get('channel') or ''} {i['id']}".lower()]
    items.sort(key=lambda i: i.get("decided_at") or "", reverse=True)
    return [{k: v for k, v in i.items() if k not in ("caption", "description")} for i in items[:lim]]


def distribution() -> dict:
    items = [i for i in store.items().values() if i.get("status") == "published"]
    now = datetime.now(store.KST)
    w1 = (now - timedelta(days=7)).isoformat()
    w2 = (now - timedelta(days=14)).isoformat()
    def count(rows, key):
        c = Counter()
        for r in rows:
            vals = r.get(key) or []
            for v in (vals if isinstance(vals, list) else [vals]):
                c[v] += 1
        return c
    this = [i for i in items if (i.get("first_seen") or "") >= w1]
    last = [i for i in items if w2 <= (i.get("first_seen") or "") < w1]
    groups_all = count(items, "groups")
    return {"groups": {g: {"all": groups_all.get(g, 0), "this_week": count(this, "groups").get(g, 0), "last_week": count(last, "groups").get(g, 0)}
                       for g in [*store.GROUPS, store.COMMON]},
            "topics": {t: count(items, "topic").get(t, 0) for t in store.TOPICS},
            "topics_weeks": {t: {"this_week": count(this, "topic").get(t, 0), "last_week": count(last, "topic").get(t, 0)} for t in store.TOPICS},
            "total": {"all": len(items), "this_week": len(this), "last_week": len(last)},
            "empty_groups": [g for g in store.GROUPS if not groups_all.get(g)]}


def edition_view(year: int) -> dict:
    ed = store.load_json(store.EDITIONS / f"{year}.json", {})
    prev = store.load_json(store.EDITIONS / f"{year - 1}.json", {})
    diff = Counter(s.get("status") for ss in ed.get("groups", {}).values() for s in ss)
    return {**ed, "year": ed.get("year", year), "exists": bool(ed), "diff": dict(diff), "has_previous": bool(prev)}


def audit_sample(n: int) -> list[dict]:
    items = list(store.items().values())
    wk = store.today().isocalendar()[:2]
    # 지난 주들에 판정한 것만 뺀다 — 이번 주에 판정한 것은 표본에 그대로 남아 진행이 보인다
    labeled = {r["id"] for r in store.read_jsonl(store.AUDIT) if not (_kst(r.get("ts")) and _kst(r["ts"]).isocalendar()[:2] == wk)}
    pool = [i for i in items if i["id"] not in labeled and i.get("status") in ("published", "rejected", "quarantined", "shadow")]
    random.Random(store.today().isocalendar()[1]).shuffle(pool)       # 주마다 같은 표본(고정 시드)
    return [{"id": i["id"], "source": i["source"], "url": i.get("url"), "title": i.get("title"), "channel": i.get("channel"),
             "published_on": i.get("published_on"), "groups": i.get("groups"), "topic": i.get("topic"), "takeaway": i.get("takeaway")}
            for i in pool[:n]]


class Handler(BaseHTTPRequestHandler):
    server_version = "resume-clinic/1"

    def log_message(self, fmt, *args):  # noqa: D102
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/api/status":
                return self._json(status())
            if u.path == "/api/funnel":
                return self._json(funnel(int(q.get("days", ["7"])[0])))
            if u.path == "/api/alerts":
                return self._json(alerts())
            if u.path == "/api/audit/summary":
                return self._json(audit_summary())
            if u.path == "/api/items":
                return self._json(list_items(q))
            if u.path == "/api/item":
                iid = q.get("id", [""])[0]
                it = store.items().get(iid)
                if not it:
                    tr = store.traces_of(iid) if iid.startswith("edition:") else []
                    if tr:
                        return self._json({"item": None, "trace": tr})
                    return self._json({"error": "not found"}, 404)
                return self._json({"item": {k: v for k, v in it.items() if k != "caption"}, "trace": store.traces_of(iid)})
            if u.path == "/api/distribution":
                return self._json(distribution())
            if u.path == "/api/edition":
                return self._json(edition_view(int(q.get("year", [str(store.today().year)])[0])))
            if u.path == "/api/audit/sample":
                return self._json(audit_sample(min(60, int(q.get("n", ["30"])[0]))))
            if u.path == "/api/eval":
                ev = store.load_json(store.EVAL / "latest.json", {})
                return self._json({k: v for k, v in ev.items() if k != "rows"} | {"rows": ev.get("rows", [])[:300]})
        except Exception as e:  # noqa: BLE001
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)
        path = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        f = (STATIC / path).resolve()
        if not str(f).startswith(str(STATIC.resolve())) or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        self._send(200, f.read_bytes(), (mimetypes.guess_type(f.name)[0] or "application/octet-stream") + "; charset=utf-8")

    def do_POST(self):  # noqa: N802
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json({"error": "too large"}, 413)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "bad json"}, 400)
        if u.path == "/api/audit":
            if body.get("label") not in ("correct", "wrong") or body.get("id") not in store.items():
                return self._json({"error": "id and label(correct|wrong) required"}, 400)
            row = {"ts": store.now(), "id": body["id"], "label": body["label"], "reason": str(body.get("reason") or "")[:120],
                   "status_at_audit": store.items()[body["id"]].get("status")}
            store.append_jsonl(store.AUDIT, row)
            store.trace(body["id"], "audit", body["label"], [row["status_at_audit"] or "-"], row["reason"])
            return self._json({"ok": True})
        if u.path == "/api/hold":
            store.DIR.mkdir(parents=True, exist_ok=True)
            if body.get("on"):
                store.HOLD.write_text(store.now())
            else:
                store.HOLD.unlink(missing_ok=True)
            return self._json({"hold": store.held()})
        return self._json({"error": "not found"}, 404)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"resume-clinic console http://{a.host}:{a.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
