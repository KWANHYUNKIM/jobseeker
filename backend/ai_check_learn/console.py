"""AI 검사 학습 콘솔(8777) — 화면(console.html)과 JSON 세 개.

  GET  /              화면
  GET  /old           예전 표 화면(main.render)
  GET  /api/state     회차·모델·라벨·사례·통과율 상태
  GET  /api/samples   사람이 볼 줄(선생과 규칙/모델이 어긋난 줄 먼저). ?eval=1 이면 고정 시험 줄을 선생 답 없이(가려서)
  POST /api/label     사람 판정 {h, t} → human.jsonl (다음 회차부터 시험에 우선 반영)
  GET  /api/verdict   서류 판정 검증셋에서 사람 등급이 없는 쌍(지금 판정은 가린다)
  POST /api/verdict   사람 등급 {key, band} → verdict_human.jsonl
  POST /api/score     점수 계산기 {lines:[{sec, text, type, st, ok}], strict} → score.score 결과(설명용, 저장 안 함)
127.0.0.1 전용. POST 는 같은 출처(Origin/Host)와 JSON 만 받는다.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
import re
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from . import passrate, teacher, verdict_gold
from . import score as scoring
from .data import OUT, load_lines
from .model import TYPES, features, rule_type

HERE = Path(__file__).resolve().parent
_lines: dict | None = None
_lock = threading.Lock()


def lines() -> dict:
    global _lines
    with _lock:
        if _lines is None:
            _lines = load_lines()
        return _lines


def _jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out = []
    for ln in p.read_text("utf-8").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


_ROUND_LINE = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d ")
_ISSUE = re.compile(r"^(cycle failed|teacher skip|cases skip|Traceback|\w*Error\b)")


def log_issues(rounds: int = 3) -> list[str]:
    """loop.log 에서 최근 회차 몇 번 사이에 찍힌 실패·건너뜀 줄."""
    p = OUT / "loop.log"
    if not p.exists():
        return []
    lines = p.read_text("utf-8", errors="replace").splitlines()
    marks = [i for i, ln in enumerate(lines) if _ROUND_LINE.match(ln)]
    start = marks[-rounds] if len(marks) >= rounds else 0
    return [ln[:300] for ln in lines[start:] if _ISSUE.match(ln)][-10:]


COMPOSE_SQL = """
SELECT prompt_ver, count(*) AS n,
  count(*) FILTER (WHERE status = 'done' AND sentence IS NOT NULL) AS written,
  count(*) FILTER (WHERE status = 'done' AND sentence IS NULL) AS dropped,
  count(*) FILTER (WHERE status = 'failed') AS failed,
  count(*) FILTER (WHERE outcome = 'accepted') AS accepted,
  count(*) FILTER (WHERE outcome = 'edited') AS edited,
  count(*) FILTER (WHERE outcome = 'fallback') AS fallback,
  count(*) FILTER (WHERE outcome = 'rejected') AS rejected,
  jsonb_object_agg_strict(drop_reason, 1) AS reasons_seen
FROM app_review_compose GROUP BY prompt_ver ORDER BY prompt_ver
"""
REASONS_SQL = "SELECT prompt_ver, drop_reason, count(*) AS n FROM app_review_compose WHERE drop_reason IS NOT NULL GROUP BY 1, 2"


def compose_stats() -> dict:
    """답변 기반 고쳐 쓰기(035) — 판마다 통과·탈락 이유·회원이 고른 결과. 숫자만(글은 읽지 않는다).
    관문(composegate)의 마지막 기록도 같이 싣는다 — 지어낸 이력서로 잰 값이라 회원 숫자와 따로 본다."""
    out: dict = {"live": [], "gate": None}
    try:
        from app.db.session import fetch_all
        reasons: dict = {}
        for r in fetch_all(REASONS_SQL):
            reasons.setdefault(r["prompt_ver"], {})[r["drop_reason"]] = int(r["n"])
        out["live"] = [{**{k: v for k, v in r.items() if k != "reasons_seen"}, "reasons": reasons.get(r["prompt_ver"], {})}
                       for r in fetch_all(COMPOSE_SQL)]
    except Exception as e:                                             # noqa: BLE001 — 표가 없거나 DB 가 꺼져도 콘솔은 러야 한다
        out["error"] = type(e).__name__
    runs = sorted((OUT / "compose_runs").glob("*.json")) if (OUT / "compose_runs").exists() else []
    if runs:
        last = json.loads(runs[-1].read_text("utf-8"))
        out["gate"] = {"file": runs[-1].name, "prompt_ver": last.get("prompt_ver"), **last["metrics"]}
    return out


def _scored() -> dict:
    """지금 판의 점수 사진이 붙은 서류 결과 수. 못 읽으면 0 이 아니라 오류를 보인다."""
    try:
        return {"with_score": len(passrate.rows()), "score_ver": passrate.current_ver()}
    except Exception as e:                                             # noqa: BLE001 — 콘솔은 러야 하고, 실패는 화면에 남긴다
        return {"with_score": None, "score_error": type(e).__name__}


def state(port: int) -> dict:
    rounds = []
    if (OUT / "rounds").exists():
        for p in sorted((OUT / "rounds").glob("*.json")):
            r = json.loads(p.read_text("utf-8"))
            rounds.append({k: r.get(k) for k in ("when", "asked", "added", "labeled", "human", "train", "test", "dist", "f1_rule",
                                                 "f1_active", "f1_candidate", "promote", "reason", "cases", "per", "confusion",
                                                 "eval_human", "ground_truth", "gain_ci", "gain", "agreement", "teacher_gate")})
    act = json.loads((OUT / "active.json").read_text("utf-8")) if (OUT / "active.json").exists() else None
    st = json.loads((OUT / "strictness.json").read_text("utf-8")) if (OUT / "strictness.json").exists() else None
    nxt = json.loads((OUT / "next.json").read_text("utf-8")) if (OUT / "next.json").exists() else None
    human = _jsonl(OUT / "human.jsonl")
    today = dt.date.today().isoformat()
    from .learning import BATCH, MIN_TEST, SEED_FIRST, agreement, teacher_gate
    label_rows = 0
    if (OUT / "labels.jsonl").exists():
        with (OUT / "labels.jsonl").open(encoding="utf-8") as f:
            label_rows = sum(1 for _ in f)
    return {"now": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "running": (OUT / "cycle.lock").exists(),
            "next": nxt, "rounds": rounds, "active": act, "min_test": MIN_TEST, "corpus": len(lines()), "agreement": agreement(),
            "teacher_gate": teacher_gate(len({r["h"] for r in human if r.get("t") in TYPES})),
            "strictness": st, "compose": compose_stats(), "passrate": {**passrate.outcome_counts(), "min_n": passrate.MIN_N, "min_class": passrate.MIN_CLASS,
                                                                          **_scored()},
            "human": {"total": len({h["h"] for h in human}), "today": sum(h.get("at", "")[:10] == today for h in human)},
            "health": {"ollama": teacher.digest() is not None, "teacher_model": teacher.MODEL, "label_rows": label_rows,
                       "issues": log_issues()},
            "config": {"batch": BATCH, "seed_first": SEED_FIRST, "weights": scoring.WEIGHTS}}


def eval_samples(n: int = 20) -> list[dict]:
    """고정 시험 줄 가운데 아직 사람 판정이 없는 것 — 선생·규칙·모델 답은 싣지 않는다(보고 따라가지 않게).
    시험 정답이 사람 판정으로 바뀌어야 macro-F1 이 '선생 흉내'가 아니라 실제 정확도가 된다."""
    human = {h["h"] for h in _jsonl(OUT / "human.jsonl")}
    pool = [r for r in _jsonl(OUT / "evalset.jsonl") if r.get("src") == "teacher" and r["h"] not in human]
    random.Random(20261215).shuffle(pool)
    return [{"h": r["h"], "text": r["text"], "company": r.get("company"), "section": r.get("section"),
             "n": r.get("n"), "left": len(pool)} for r in pool[:n]]


def verdict_samples() -> list[dict]:
    """서류 판정 검증셋 가운데 사람 등급이 없는 쌍 — 지금 판정(model_band·이유)은 싣지 않는다(보고 따라가지 않게)."""
    done = {verdict_gold.key(r) for r in verdict_gold.labeled()}
    pool = [r for r in verdict_gold.rows() if verdict_gold.key(r) not in done]
    return [{"key": verdict_gold.key(r), "company": r["company"], "title": r["title"], "roles": r["roles"],
             "resume_summary": r["resume_summary"], "posting_summary": r["posting_summary"],
             "left": len(pool), "done": len(done), "need": verdict_gold.MIN_LABELED} for r in pool]


def samples(n: int = 20, *, uncertain: bool = False) -> list[dict]:
    L = lines()
    human = {h["h"] for h in _jsonl(OUT / "human.jsonl")}
    teach = {x["h"]: x["t"] for x in _jsonl(OUT / "labels.jsonl") if x.get("t") in TYPES}
    from .learning import active
    m = active()
    pool = []
    for h, t in teach.items():
        if h in human or h not in L:
            continue
        r = L[h]
        rule = rule_type(r["text"], r["tech"])
        pred, conf = (m.predict(features(r["text"], r["section"], r["tech"])) if m else (None, None))
        why = "규칙과 다름" if rule != t else ("모델과 다름" if pred and pred != t else "")
        pool.append({"h": h, "text": r["text"], "company": r["company"], "section": r["section"], "teacher": t,
                     "rule": rule, "model": pred, "conf": conf, "why": why, "n": r["n"]})
    if uncertain and m:
        pool.sort(key=lambda x: x["conf"])
    else:
        random.shuffle(pool)
        pool.sort(key=lambda x: (x["why"] == "", -(x["n"] or 0) if x["why"] else 0))
    return pool[:n]


def save_label(h: str, t: str) -> bool:
    if t not in TYPES or (h not in lines() and not any(r["h"] == h for r in _jsonl(OUT / "evalset.jsonl"))):
        return False
    with (OUT / "human.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"h": h, "t": t, "src": "human", "at": dt.datetime.now().isoformat(timespec="seconds")},
                           ensure_ascii=False) + "\n")
    return True


def export_human(n: int, *, fixed: bool = False) -> Path:
    if n <= 0:
        raise ValueError("줄 수는 양수여야 합니다")
    OUT.mkdir(parents=True, exist_ok=True)
    if fixed:
        human = {r["h"] for r in _jsonl(OUT / "human.jsonl")}
        pool = [r for r in _jsonl(OUT / "evalset.jsonl") if r["src"] == "teacher" and r["h"] not in human]
        if len(pool) < n:
            raise ValueError(f"검수 가능한 시험 줄이 {len(pool)}개입니다")
        rng = random.Random(20261215)
        rng.shuffle(pool)
        pool.sort(key=lambda r: r["t"] not in ("soft", "info"))
        path = OUT / "human_todo.csv"
        with path.open("x", encoding="utf-8-sig", newline="") as f, \
                (OUT / "human_todo_key.csv").open("x", encoding="utf-8-sig", newline="") as k:
            writer, key = csv.writer(f), csv.writer(k)               # 선생 라벨은 따로 — 사람이 보고 따라가지 않게
            writer.writerow(["h", "company", "section", "text", "t"])
            key.writerow(["h", "teacher"])
            for row in pool[:n]:
                section = "자격요건" if row["section"] == "req" else "우대"
                writer.writerow([row["h"], row["company"], section, row["text"], ""])
                key.writerow([row["h"], row["t"]])
        return path
    path = OUT / f"review-{dt.datetime.now():%Y%m%d-%H%M%S}.jsonl"
    with path.open("x", encoding="utf-8") as f:
        for row in samples(n, uncertain=True):
            f.write(json.dumps({**row, "t": ""}, ensure_ascii=False) + "\n")
    return path


def import_human(path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f)) if path.suffix.lower() == ".csv" else [json.loads(s) for s in f if s.strip()]
    fixed = {r["h"] for r in _jsonl(OUT / "evalset.jsonl")}
    for i, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or not isinstance(row.get("h"), str)
                or (row["h"] not in fixed and row["h"] not in lines()) or row.get("t") not in TYPES):
            raise ValueError(f"{i}번째 판정 오류: h(줄 해시), t(hard/soft/info)를 확인하세요")
    return sum(save_label(row["h"], row["t"]) for row in rows)


def score_demo(body: dict) -> dict:
    """계산기 줄을 score.score 가 받는 모양으로 바꿔 그대로 계산한다 — 화면이 점수 규칙을 따로 흉내 내지 않게."""
    rows = body.get("lines")
    if not isinstance(rows, list) or not 0 < len(rows) <= 30:
        raise ValueError("lines")
    lines, kinds = [], {}
    for i, r in enumerate(rows):
        text = f"{i}:{str(r.get('text', ''))[:200]}"
        if r.get("sec") == "cond":
            lines.append({"text": text, "codes": ["years_ok" if r.get("ok") else "years_short"]})
            continue
        if r.get("sec") not in ("req", "pref") or r.get("type") not in TYPES or r.get("st") not in ("strong", "word", "none"):
            raise ValueError("row")
        kinds[text] = r["type"]
        lines.append({"text": text, "kind": "required" if r["sec"] == "req" else "preferred",
                      "status": "missing" if r["st"] == "none" else "met",
                      "codes": {"strong": ["tech_match"], "word": ["req_line_match"], "none": []}[r["st"]]})
    strict = body.get("strict")
    strict = float(strict) if isinstance(strict, (int, float)) and 0 <= strict <= 1 else None
    return scoring.score(lines, kinds.__getitem__, strict)


def make_handler(port: int, old_page):                                # noqa: ANN001, ANN201
    hosts = (f"127.0.0.1:{port}", f"localhost:{port}")

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:                 # noqa: ANN001
            self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self) -> None:                                      # noqa: N802
            if self.headers.get("Host") not in hosts:
                return self.send_error(404)
            path = self.path.split("?")[0]
            if path == "/":
                return self._send(200, (HERE / "console.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/old":
                return self._send(200, old_page().encode("utf-8"), "text/html; charset=utf-8")
            if path == "/api/state":
                return self._json(state(port))
            if path == "/api/samples":
                return self._json(eval_samples() if "eval=1" in self.path else samples())
            if path == "/api/verdict":
                return self._json(verdict_samples())
            self.send_error(404)

        def do_POST(self) -> None:                                     # noqa: N802
            origin = self.headers.get("Origin")
            if (self.headers.get("Host") not in hosts or self.path not in ("/api/label", "/api/score", "/api/verdict")
                    or (origin and origin.split("//")[-1] not in hosts)
                    or not (self.headers.get("Content-Type") or "").startswith("application/json")):
                return self.send_error(403)
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 8000)
                body = json.loads(self.rfile.read(n))
                if self.path == "/api/score":
                    return self._json(score_demo(body))
                if self.path == "/api/verdict":
                    ok = verdict_gold.save(str(body.get("key", ""))[:200], str(body.get("band", "")))
                    return self._json({"ok": ok}, 200 if ok else 400)
                ok = save_label(str(body.get("h", ""))[:32], str(body.get("t", "")))
            except (ValueError, TypeError, AttributeError):
                ok = False
            self._json({"ok": ok}, 200 if ok else 400)

        def log_message(self, *a) -> None:                            # noqa: ANN002
            pass

    return Handler
