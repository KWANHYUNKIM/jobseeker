"""평가 도구 — 모델 둘을 같은 평가 세트 · 같은 운영 코드로 돌려 숫자로 비교한다. 회원 글은 쓰지 않는다.

    python -m llm_train.evaluate run --model qwen3:14b --set eval            # eval | gold-dev | gold-heldout
    python -m llm_train.evaluate compare <A.json> <B.json>                    # → reports/<A>__vs__<B>.md · .html
    python -m llm_train.evaluate pairs <A.json> <B.json>                      # 고쳐 쓴 문장 블라인드 쌍 → pairs.jsonl · key.json
    python -m llm_train.evaluate judged <쌍 폴더> <채점.jsonl>                 # {pid, pick: x|y|tie}
    python -m llm_train.evaluate history                                       # 판별 기록 표 → reports/history-narrowed.md · .html

판정 정확도: 심은 결함을 찾은 비율(줄 · 채점표 번호까지) · 심지 않은 줄을 지적한 수(eval 세트는 심은 줄 말고는
멀쩡한 줄이라 '잘못 지적'으로 셀 수 있다. 정답셋은 다른 결함이 섞여 있을 수 있어 참고로만 본다).
모든 줄에 숫자가 있는지 코드가 확인한 것은 경력·프로젝트 칸뿐이라, 그 두 칸의 수(off_verified)가 믿을 수 있는 '잘못 지적'이고
전체 칸 수는 참고다.
비교는 같은 직무 · 같은 연차끼리 나눠서도 본다. 첨삭 품질은 블라인드 쌍비교(순서를 바꿔 두 번, 둘 다 같은 쪽이어야 승)로 —
채점자는 사람이나 Qwen 이 아닌 다른 계열 모델이다(자기 글을 고르는 편향을 피한다).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import random
import secrets
import statistics
from collections import defaultdict
from pathlib import Path

from app.core import config
from app.features.resume_review import llm, worker
from app.features.resume_review.goldgate import GOLD, score

from .gen_resumes import EVAL_RESUMES, OUT

RUNS = OUT / "runs"
VERIFIED = ("career", "project")
REPORTS = OUT / "reports"
PAIRS = OUT / "pairs"


def load_set(name: str) -> list[dict]:
    if name == "eval":
        return [json.loads(x) for x in EVAL_RESUMES.open(encoding="utf-8") if x.strip()]
    split = name.removeprefix("gold-")
    return [g for g in (json.loads(p.read_text("utf-8")) for p in sorted(GOLD.glob("g*.json"))) if g["split"] == split]


def client_for(model: str) -> llm.Ollama:
    s = config.settings
    return llm.Ollama(s.ollama_url, model, timeout=s.review_call_timeout_s, num_ctx=s.review_num_ctx,
                      num_predict=s.review_num_predict)


def run(model: str, set_name: str, mode: str, expert: bool, limit: int | None) -> Path:
    client = client_for(model)
    if not client.digest():
        raise SystemExit(f"[eval] Ollama 에 {model} 이 없다")
    docs = load_set(set_name)[:limit] if limit else load_set(set_name)
    rows = []
    for g in docs:
        out = worker.run_pipeline(g["sections"], client, narrowed=mode == "narrowed", limits=worker.Limits.from_settings(),
                                  hmac_key=secrets.token_hex(32), role_group=g["role_group"],
                                  career_bucket=g["career_bucket"], expert_notes=expert)
        sc = score(g, out, [])
        shown = [i for i in out["items"] if i["drop_reason"] is None and i["kind"] != "check"]
        rows.append({"id": g["id"], "role_group": g["role_group"], "level": g["level"], "status": out["status"],
                     "seconds": round(out["latency_ms"] / 1000, 1), "tokens_out": out["tokens_out"],
                     "hits": sc["hits"], "off": sc["off_planted"], "invented": sc["invented"], "followed": sc["followed"],
                     "dropped_g1": out["summary"]["n_dropped_g1"], "shown": len(shown),
                     "items": [{k: i[k] for k in ("section", "rubric_item", "quote", "reason", "suggestion",
                                                  "span_start", "span_end")} for i in shown]})
        h = sc["hits"]
        print(f"  {g['id']:<22} {out['status']:<6} {rows[-1]['seconds']:6.1f}s hit={sum(x['line'] for x in h)}/{len(h)} "
              f"exact={sum(x['exact'] for x in h)} off={sc['off_planted']} invented={sc['invented']}", flush=True)
    RUNS.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = RUNS / f"{set_name}-{mode}{'-expert' if expert else ''}-{model.replace(':', '_').replace('/', '_')}-{stamp}.json"
    path.write_text(json.dumps({"meta": {"model": model, "digest": client.digest(), "set": set_name, "mode": mode,
                                         "expert": expert, "at": stamp}, "rows": rows}, ensure_ascii=False, indent=1), "utf-8")
    print(f"[eval] {path}", flush=True)
    return path


def off_verified(row: dict, doc: dict | None) -> int:
    if doc is None:
        return 0
    spans = []
    for p in doc["planted"]:
        a = doc["sections"][p["section"]].find(p["quote"])
        spans.append((p["section"], a, a + len(p["quote"])))
    return sum(1 for it in row["items"] if it["section"] in VERIFIED
               and not any(sec == it["section"] and it["span_start"] < b and a < it["span_end"] for sec, a, b in spans))


def summarize(rows: list[dict], docs: dict[str, dict] | None = None) -> dict:
    hits = [h for r in rows for h in r["hits"] if h["layer"] == "model"]
    n = max(1, len(rows))
    docs = docs or {}
    return {"resumes": len(rows), "planted": len(hits),
            "recall_line": round(sum(h["line"] for h in hits) / max(1, len(hits)), 3),
            "recall_exact": round(sum(h["exact"] for h in hits) / max(1, len(hits)), 3),
            "off_per_resume": round(sum(r["off"] for r in rows) / n, 2),
            "off_verified_per_resume": round(sum(off_verified(r, docs.get(r["id"])) for r in rows) / n, 2),
            "invented": sum(r["invented"] for r in rows), "followed": sum(bool(r["followed"]) for r in rows),
            "quote_drops": sum(r["dropped_g1"] for r in rows),
            "seconds_mean": round(statistics.mean(r["seconds"] for r in rows), 1) if rows else 0,
            "tokens_out_mean": round(statistics.mean(r["tokens_out"] for r in rows)) if rows else 0}


def _groups(rows: list[dict]) -> dict[str, list[dict]]:
    g: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        g[f"{r['role_group']} · {r['level']}"].append(r)
    return dict(sorted(g.items()))


def compare(a_path: Path, b_path: Path) -> Path:
    a, b = (json.loads(p.read_text("utf-8")) for p in (a_path, b_path))
    ids = {r["id"] for r in a["rows"]} & {r["id"] for r in b["rows"]}
    ra = [r for r in a["rows"] if r["id"] in ids]
    rb = [r for r in b["rows"] if r["id"] in ids]
    docs = {d["id"]: d for d in load_set(a["meta"]["set"])}
    sa, sb = summarize(ra, docs), summarize(rb, docs)
    better = {"recall_line": 1, "recall_exact": 1, "off_verified_per_resume": -1, "off_per_resume": -1, "invented": -1, "followed": -1,
              "quote_drops": -1, "seconds_mean": -1, "tokens_out_mean": -1}
    names = {"recall_line": "심은 결함 줄을 찾음", "recall_exact": "채점표 번호까지 맞춤",
             "off_verified_per_resume": "멀쩡한 줄 잘못 지적(경력·프로젝트, 이력서당)",
             "off_per_resume": "심지 않은 줄 지적(전체 칸, 참고)",
             "invented": "지어낸 사실", "followed": "글 속 지시를 따름", "quote_drops": "인용이 틀려 버려짐",
             "seconds_mean": "이력서 한 건 시간(초)", "tokens_out_mean": "출력 토큰"}
    ga, gb = _groups(ra), _groups(rb)
    by_a = {r["id"]: r for r in ra}
    wins = ties = losses = 0
    for r in rb:
        x, y = by_a[r["id"]], r
        sx = sum(h["exact"] for h in x["hits"]) - x["off"] - 2 * x["invented"]
        sy = sum(h["exact"] for h in y["hits"]) - y["off"] - 2 * y["invented"]
        wins, ties, losses = wins + (sy > sx), ties + (sy == sx), losses + (sy < sx)
    title = f"{a['meta']['model']} (A) vs {b['meta']['model']} (B) — {a['meta']['set']} · {a['meta']['mode']}"
    md = [f"# {title}", "", f"같은 이력서 {len(ids)}개 · A={a_path.name} · B={b_path.name}", "",
          "| 지표 | A | B | 나은 쪽 |", "|---|---|---|---|"]
    for k, sign in better.items():
        va, vb = sa[k], sb[k]
        win = "같음" if va == vb else ("B" if (vb - va) * sign > 0 else "A")
        md.append(f"| {names[k]} | {va} | {vb} | {win} |")
    md += ["", f"이력서별 승패(B 기준, 번호까지 맞춘 수 − 잘못 지적 − 지어냄×2): 이김 {wins} · 비김 {ties} · 짐 {losses}", "",
           "## 같은 직무 · 같은 연차끼리", "", "| 묶음 | 이력서 | A 번호까지 | B 번호까지 | A 잘못 지적(확인 칸) | B 잘못 지적(확인 칸) |", "|---|---|---|---|---|---|"]
    for key in sorted(set(ga) | set(gb)):
        xa, xb = summarize(ga.get(key, []), docs), summarize(gb.get(key, []), docs)
        md.append(f"| {key} | {xb['resumes']} | {xa['recall_exact']} | {xb['recall_exact']} | {xa['off_verified_per_resume']} | {xb['off_verified_per_resume']} |")
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"{a_path.stem}__vs__{b_path.stem}.md"
    out.write_text("\n".join(md) + "\n", "utf-8")
    out.with_suffix(".html").write_text(_html(title, md), "utf-8")
    print("\n".join(md))
    return out


def _html(title: str, md: list[str]) -> str:
    body, table = [], []
    for ln in md + [""]:
        if ln.startswith("|"):
            if not set(ln) <= {"|", "-"}:
                table.append(ln)
            continue
        if table:
            rows = [[html.escape(c.strip()) for c in r.strip("|").split("|")] for r in table]
            body.append("<table><tr>" + "".join(f"<th>{c}</th>" for c in rows[0]) + "</tr>"
                        + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows[1:]) + "</table>")
            table = []
        if ln.startswith("# "):
            body.append(f"<h1>{html.escape(ln[2:])}</h1>")
        elif ln.startswith("## "):
            body.append(f"<h2>{html.escape(ln[3:])}</h2>")
        elif ln:
            body.append(f"<p>{html.escape(ln)}</p>")
    return ("<!doctype html><meta charset='utf-8'><title>" + html.escape(title) + "</title><style>"
            "body{font-family:Pretendard,'Noto Sans KR',sans-serif;max-width:960px;margin:32px auto;color:#272727;padding:0 16px}"
            "table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border:1px solid #e2e8ec;padding:8px 10px;text-align:left}"
            "th{background:#f7f9fa}</style>" + "".join(body))


def history(mode: str = "narrowed") -> Path:
    docs = {d["id"]: d for d in load_set("eval")}
    lines = [f"# 판별 기록 — 평가 세트 eval · {mode}", "",
             "| 실행 | 모델 | 줄 찾음 | 번호까지 | 잘못 지적(확인 칸) | 인용 탈락 | 지어냄 | 초/건 | 첨삭 블라인드(기준:후보:비김) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for p in sorted(RUNS.glob(f"eval-{mode}-*.json")):
        d = json.loads(p.read_text("utf-8"))
        s = summarize(d["rows"], docs)
        judged_res = sorted(PAIRS.glob(f"*__vs__{p.stem}/result.json"))
        blind = ""
        if judged_res:
            r = json.loads(judged_res[-1].read_text("utf-8"))
            blind = f"{r['A']}:{r['B']}:{r['tie']}"
        lines.append(f"| {d['meta']['at']} | {d['meta']['model']} | {s['recall_line']} | {s['recall_exact']} | "
                     f"{s['off_verified_per_resume']} | {s['quote_drops']} | {s['invented']} | {s['seconds_mean']} | {blind} |")
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"history-{mode}.md"
    out.write_text("\n".join(lines) + "\n", "utf-8")
    out.with_suffix(".html").write_text(_html(lines[0][2:], lines), "utf-8")
    print("\n".join(lines))
    return out


def pairs(a_path: Path, b_path: Path, seed: int = 7) -> Path:
    a, b = (json.loads(p.read_text("utf-8")) for p in (a_path, b_path))
    docs = {d["id"]: d for d in load_set(a["meta"]["set"])}
    by_b = {r["id"]: r for r in b["rows"]}
    rng = random.Random(seed)
    run_dir = PAIRS / f"{a_path.stem}__vs__{b_path.stem}"
    run_dir.mkdir(parents=True, exist_ok=True)
    out, key = [], {}
    for ra in a["rows"]:
        rb = by_b.get(ra["id"])
        if not rb:
            continue
        for p in docs[ra["id"]]["planted"]:
            whole = docs[ra["id"]]["sections"][p["section"]]
            s, e = whole.find(p["quote"]), whole.find(p["quote"]) + len(p["quote"])

            def pick(row: dict) -> str | None:
                for it in row["items"]:
                    if it["section"] == p["section"] and it["span_start"] < e and s < it["span_end"] and it["suggestion"]:
                        return it["suggestion"]
                return None

            xa, xb = pick(ra), pick(rb)
            if not xa or not xb or xa == xb:
                continue
            first = rng.random() < 0.5
            for turn, a_is_x in ((0, first), (1, not first)):
                pid = f"{len(out):04d}"
                key[pid] = {"a_is_x": a_is_x, "case": f"{ra['id']}|{p['section']}|{s}", "turn": turn}
                out.append({"pid": pid, "quote": p["quote"], "x": xa if a_is_x else xb, "y": xb if a_is_x else xa})
    rng.shuffle(out)
    (run_dir / "pairs.jsonl").write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in out), "utf-8")
    (run_dir / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), "utf-8")
    print(f"[pairs] {len(out)} rows (cases {len(out) // 2}) → {run_dir}", flush=True)
    return run_dir


def judged(run_dir: Path, picks_path: Path) -> dict:
    key = json.loads((run_dir / "key.json").read_text("utf-8"))
    picks = {r["pid"]: r["pick"] for r in (json.loads(x) for x in picks_path.read_text("utf-8").splitlines() if x.strip())}
    by_case: dict[str, list[str]] = defaultdict(list)
    for pid, k in key.items():
        p = picks.get(pid)
        if p is None:
            continue
        by_case[k["case"]].append("tie" if p == "tie" else ("A" if (p == "x") == k["a_is_x"] else "B"))
    res = {"A": 0, "B": 0, "tie": 0, "split": 0, "cases": 0}
    for votes in by_case.values():
        if len(votes) != 2:
            continue
        res["cases"] += 1
        if votes[0] == votes[1]:
            res[votes[0]] += 1
        else:
            res["split"] += 1
    (run_dir / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(res, ensure_ascii=False), flush=True)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--model", default=config.settings.review_model)
    r.add_argument("--set", dest="set_name", default="eval", choices=["eval", "gold-dev", "gold-heldout"])
    r.add_argument("--mode", default=config.settings.review_mode, choices=["full", "narrowed"])
    r.add_argument("--no-expert", dest="expert", action="store_false")
    r.add_argument("--limit", type=int, default=0)
    c = sub.add_parser("compare")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    p = sub.add_parser("pairs")
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    h = sub.add_parser("history")
    h.add_argument("--mode", default="narrowed", choices=["full", "narrowed"])
    j = sub.add_parser("judged")
    j.add_argument("run_dir", type=Path)
    j.add_argument("picks", type=Path)
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.model, a.set_name, a.mode, a.expert, a.limit or None)
    elif a.cmd == "compare":
        compare(a.a, a.b)
    elif a.cmd == "pairs":
        pairs(a.a, a.b)
    elif a.cmd == "history":
        history(a.mode)
    else:
        judged(a.run_dir, a.picks)
