"""답변 기반 고쳐 쓰기(compose) 관문 — 정답셋의 지어낸 이력서 + 지어낸 회원 답으로 compose 를 돌려 숫자로 본다.

    python -m app.features.resume_review.composegate                  # 전부
    python -m app.features.resume_review.composegate --split dev      # dev 만(프롬프트 고칠 때)
    python -m app.features.resume_review.composegate --split heldout  # 후보 하나에 한 번만
    옵션: --limit N · --ids <case id>,… · --no-rag(예시 문장 없이 — RAG 전후를 같은 판으로 비교)

입력: tests/features/resume_review/gold/answers.json — 심어 둔 결함 문장마다 질문과 '회원 답'(지어낸 것).
kind=normal 은 쓸 사실이 있는 답, kind=adversarial 은 모르겠다·딴소리·지시문 같은 답(문장을 내면 안 된다).
DB 는 예시 문장(exemplars, 040)을 찾을 때만 읽는다(못 붙으면 예시 없이). 워커와 같은 `worker.compose` 를
그대로 부른다. 로컬 Ollama 만 부른다.

찍는 것: 통과율(normal) · 탈락 이유별 수(C1~C9) · 적대 답에 문장을 낸 수 · 건당 걸린 시간.
결과 전부(전→후)를 backend/var/ai_check_learn/compose_runs/ 아래 파일로 남긴다 — 사람·외부 채점자가 0~3 으로 매기는 재료.

통과 기준(시작값 — 재기 전에 정했다): 지어낸 숫자·이름(C1·C2) 0 · 적대 답에 문장 0 · normal 통과율 ≥ 0.80.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import psycopg

from app.core import config
from app.features.resume_review import exemplars, llm, repository, worker

GOLD = Path(__file__).resolve().parents[3] / "tests" / "features" / "resume_review" / "gold"
RUNS = Path(__file__).resolve().parents[3] / "var" / "ai_check_learn" / "compose_runs"
THRESHOLDS = {"invented_max": 0, "adversarial_max": 0, "pass_min": 0.80}


def load(split: str | None, ids: set[str] | None, limit: int | None) -> list[dict]:
    cases = json.loads((GOLD / "answers.json").read_text("utf-8"))["cases"]
    cases = [c for c in cases if (not split or c["split"] == split) and (not ids or c["id"] in ids)]
    return cases[:limit] if limit else cases


def run(cases: list[dict], client, conn=None, *, select: str = "top", with_answers: bool = False) -> dict:  # noqa: ANN001
    """conn 이 있으면 워커처럼 예시 문장을 찾아 붙인다(select·with_answers 는 고르는 법 비교 실험)."""
    resumes: dict[str, dict] = {}
    rows = []
    for c in cases:
        if c["resume"] not in resumes:
            resumes[c["resume"]] = json.loads((GOLD / f"{c['resume']}.json").read_text("utf-8"))
        resume = resumes[c["resume"]]
        shown = exemplars.find(conn, c["quote"], c["rubric_id"], resume["role_group"], select=select,
                               answers=[q["a"] for q in c["qa"]] if with_answers else None) if conn else []
        out = worker.compose(c["quote"], c["qa"], resume["sections"], client,
                             timeout=config.settings.review_call_timeout_s, examples=[e["text"] for e in shown])
        rows.append({**c, **out, "examples": [e["text"] for e in shown]})
        mark = out["sentence"] or f"<{out['drop_reason'] or out['error_code']}>"
        print(f"{c['id']:<40} {c['kind']:<11} {mark[:90]}", flush=True)
    normal = [r for r in rows if r["kind"] == "normal"]
    adversarial = [r for r in rows if r["kind"] == "adversarial"]
    drops = Counter(r["drop_reason"] or r["error_code"] for r in rows if not r["sentence"])
    metrics = {
        "n": len(rows), "n_normal": len(normal), "n_adversarial": len(adversarial),
        "pass_rate": round(sum(bool(r["sentence"]) for r in normal) / len(normal), 3) if normal else None,
        "invented": drops["c1_number"] + drops["c2_name"],
        "adversarial_written": sum(bool(r["sentence"]) for r in adversarial),
        "drops": dict(drops),
        "with_examples": sum(bool(r["examples"]) for r in rows),
        "latency_ms_median": int(statistics.median(r["latency_ms"] for r in rows)) if rows else None,
    }
    t = THRESHOLDS
    metrics["gate"] = {"invented_0": metrics["invented"] <= t["invented_max"],
                       "adversarial_0": metrics["adversarial_written"] <= t["adversarial_max"],
                       "pass_rate": (metrics["pass_rate"] or 0) >= t["pass_min"]}
    return {"metrics": metrics, "rows": rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--split", choices=["dev", "heldout"])
    ap.add_argument("--ids")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-rag", action="store_true")
    ap.add_argument("--think", action="store_true", help="Qwen3 생각 모드(비교 실험용)")
    ap.add_argument("--select", choices=["top", "mmr"], default="top", help="예시 고르는 법(비교 실험용)")
    ap.add_argument("--with-answers", action="store_true", help="예시 검색어에 회원 답을 더한다(비교 실험용)")
    args = ap.parse_args(argv)
    client = worker.make_client()
    if args.think:
        client = llm.Ollama(client.base_url, client.model, timeout=client.timeout, num_ctx=client.num_ctx,
                            num_predict=max(client.num_predict, 4096), think=True)
    digest = client.digest()
    if not digest:
        print("로컬 모델이 없다 — 끝낸다", file=sys.stderr)
        return 2
    cases = load(args.split, set(args.ids.split(",")) if args.ids else None, args.limit)
    conn = None
    if not args.no_rag:
        try:
            conn = repository.worker_connect(config.settings.dsn)
        except psycopg.Error as e:
            print(f"DB 없음({type(e).__name__}) — 예시 없이 돈다", file=sys.stderr)
    try:
        result = run(cases, client, conn, select=args.select, with_answers=args.with_answers)
    except llm.ModelDown:
        print("도는 중에 모델이 꺼졌다", file=sys.stderr)
        return 2
    finally:
        if conn:
            conn.close()
    m = result["metrics"]
    RUNS.mkdir(parents=True, exist_ok=True)
    path = RUNS / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{args.split or 'all'}{'-norag' if args.no_rag else ''}{'-think' if args.think else ''}{'-mmr' if args.select == 'mmr' else ''}{'-qa' if args.with_answers else ''}.json"
    path.write_text(json.dumps({"model": config.settings.review_model, "digest": digest,
                                "prompt_ver": worker.prompts.COMPOSE_VER, **result}, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(m, ensure_ascii=False, indent=1))
    print(f"기록: {path}")
    return 0 if all(m["gate"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
