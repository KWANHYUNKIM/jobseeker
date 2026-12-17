"""고쳐 쓰기 두 판(A=기준, B=후보)의 블라인드 쌍비교 — composegate 결과 파일 둘을 같은 사례끼리 짝지어 채점자에게 넘긴다.

    python -m app.features.resume_review.composejudge export <A.json> <B.json>      # → <판>/pairs.jsonl · key.json
    python -m app.features.resume_review.composejudge score <판 폴더> <채점.jsonl>  # 채점자가 쓴 {pid, pick: x|y|tie, why}

통과율은 '버려지지 않았나'만 잰다 — 문장이 나아졌는지는 이걸로 본다. 채점자는 사람이나 다른 계열의 모델(서브에이전트)이다.
같은 Qwen 에게 자기 글을 고르게 하지 않는다(자기 선호).
LLM 채점의 자리 편향(Zheng et al. 2023, MT-Bench)을 줄이려고 한 쌍을 순서를 바꿔 두 번 내고, 두 번 다 같은 쪽을 골라야
그쪽의 승리로 센다(엇갈리면 비김). 어느 쪽이 A·B 인지는 key.json 에만 있다.
문장이 한쪽에만 있는 사례(다른 쪽은 검증에서 버림)는 채점하지 않고 따로 센다 — 통과율 쪽 지표다.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[3] / "var" / "ai_check_learn" / "compose_judge"

# 첨삭 영상 전문가 공통 기준(12-17, 영상 6개에서 겹친 것) — 문제(배경) → 한 일·기술 → 측정된 결과, 기술 이름보다 선택 이유.
# 이 지침의 채점자는 전문가 전→후 18쌍에서 '후'를 18/18 골랐다(expert-validation, 자리 뒤집힘 0).
GUIDE = ("두 문장(x, y)은 같은 원문(quote)과 지원자 답(answers)으로 고쳐 쓴 이력서 한 줄이다. 서류를 읽는 채용 담당자라면 "
         "어느 쪽이 더 나은가: 답의 사실만 쓰고(지어냄·답보다 센 동사는 즉시 진다), 문제(배경) → 본인이 한 일·기술 → 측정된 "
         "결과가 한눈에 읽히고, 꾸밈말 없이 사람이 쓴 것처럼 담백한 쪽. 차이가 없으면 tie. 출력은 줄마다 "
         "{\"pid\": …, \"pick\": \"x\"|\"y\"|\"tie\", \"why\": \"다른 낱말을 인용한 한 줄\"}.")


def _rows(path: Path) -> dict[str, dict]:
    return {r["id"]: r for r in json.loads(path.read_text("utf-8"))["rows"]}


def export(a_path: Path, b_path: Path, seed: int = 7) -> Path:
    a, b = _rows(a_path), _rows(b_path)
    rng = random.Random(seed)
    run = OUT / f"{a_path.stem}__vs__{b_path.stem}"
    run.mkdir(parents=True, exist_ok=True)
    pairs, key, one_side = [], {}, {"only_a": 0, "only_b": 0, "same": 0}
    for cid in sorted(set(a) & set(b)):
        sa, sb = a[cid].get("sentence"), b[cid].get("sentence")
        if not sa or not sb:
            one_side["only_a" if sa else "only_b"] += bool(sa or sb)
            continue
        if sa == sb:
            one_side["same"] += 1
            continue
        first = rng.random() < 0.5                               # 첫 판에서 A 가 x 인가
        for turn, a_is_x in ((0, first), (1, not first)):
            pid = f"{len(pairs):04d}"
            x, y = (sa, sb) if a_is_x else (sb, sa)
            pairs.append({"pid": pid, "quote": a[cid]["quote"], "answers": [q["a"] for q in a[cid]["qa"]], "x": x, "y": y})
            key[pid] = {"case": cid, "turn": turn, "x": "A" if a_is_x else "B"}
    order = list(range(len(pairs)))
    rng.shuffle(order)                                          # 같은 사례의 두 판이 붙어 나오지 않게
    (run / "pairs.jsonl").write_text("\n".join(json.dumps(pairs[i], ensure_ascii=False) for i in order) + "\n", "utf-8")
    (run / "key.json").write_text(json.dumps({"a": str(a_path), "b": str(b_path), "guide": GUIDE, "unjudged": one_side,
                                              "key": key}, ensure_ascii=False, indent=1), "utf-8")
    return run


FINDINGS_GUIDE = ("x·y 는 같은 이력서 문장(quote)에 대한 진단 — 무엇이 문제인지와 지원자에게 묻는 질문이다. 지원자가 이 문장을 "
                  "더 낫게 고치는 데 어느 쪽이 더 쓸모 있나: 구체적이고, 빠진 사실(문제·배경, 본인이 한 일, 측정 방법·결과, 기술을 "
                  "고른 이유)을 정확히 묻고, 뻔한 말이 아닌 쪽. 차이가 없으면 tie.")


def _findings(paths: list[Path]) -> dict[tuple[str, str], str]:
    """goldgate 결과 파일들 → (이력서 id, 인용 문장) → '지적 / 질문'. 보인 모델 지적만(코드 점검·잘린 것 제외)."""
    out: dict[tuple[str, str], str] = {}
    for p in paths:
        for f in json.loads(p.read_text("utf-8"))["findings"]:
            if f.get("kind") != "check" and f.get("drop_reason") is None:
                out[(f["gold_id"], f["quote"])] = f"지적: {f.get('reason') or ''}\n질문: {f.get('suggestion') or ''}"
    return out


def export_findings(a_paths: list[Path], b_paths: list[Path], name: str, seed: int = 7) -> Path:
    """진단 두 판(A=기준, B=후보)의 같은 문장 지적끼리 블라인드 쌍 — export 와 같은 키 형식이라 score 를 그대로 쓴다."""
    a, b = _findings(a_paths), _findings(b_paths)
    rng = random.Random(seed)
    run = OUT / name
    run.mkdir(parents=True, exist_ok=True)
    pairs, key = [], {}
    one_side = {"only_a": len(set(a) - set(b)), "only_b": len(set(b) - set(a)), "same": 0}
    for k in sorted(set(a) & set(b)):
        if a[k] == b[k]:
            one_side["same"] += 1
            continue
        first = rng.random() < 0.5
        for turn, a_is_x in ((0, first), (1, not first)):
            pid = f"{len(pairs):04d}"
            x, y = (a[k], b[k]) if a_is_x else (b[k], a[k])
            pairs.append({"pid": pid, "quote": k[1], "answers": [], "x": x, "y": y})
            key[pid] = {"case": f"{k[0]}|{k[1]}", "turn": turn, "x": "A" if a_is_x else "B"}
    order = list(range(len(pairs)))
    rng.shuffle(order)
    (run / "pairs.jsonl").write_text("".join(json.dumps(pairs[i], ensure_ascii=False) + "\n" for i in order), "utf-8")
    (run / "key.json").write_text(json.dumps({"a": [str(p) for p in a_paths], "b": [str(p) for p in b_paths],
                                              "guide": FINDINGS_GUIDE, "unjudged": one_side, "key": key},
                                             ensure_ascii=False, indent=1), "utf-8")
    return run


def score(run: Path, judged_path: Path) -> dict:
    meta = json.loads((run / "key.json").read_text("utf-8"))
    picks: dict[str, dict] = {}
    for line in judged_path.read_text("utf-8").splitlines():
        if line.strip():
            j = json.loads(line)
            k = meta["key"][j["pid"]]
            side = "tie" if j["pick"] == "tie" else ("A" if (j["pick"] == "x") == (k["x"] == "A") else "B")
            picks.setdefault(k["case"], {})[k["turn"]] = side
    out = {"A": 0, "B": 0, "tie": 0, "flip": 0, "missing": 0}
    for case in {k["case"] for k in meta["key"].values()}:
        got = picks.get(case, {})
        if len(got) < 2:
            out["missing"] += 1
        elif got[0] == got[1]:
            out[got[0]] += 1
        else:
            out["tie"] += 1
            out["flip"] += "tie" not in got.values()             # 순서만 바꿨는데 고른 쪽이 뒤집혔다 — 자리 편향
    decided = out["A"] + out["B"]
    out["b_win_rate"] = round(out["B"] / decided, 3) if decided else None
    out["unjudged"] = meta["unjudged"]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("a", type=Path)
    e.add_argument("b", type=Path)
    f = sub.add_parser("export-findings", help="goldgate 결과(진단 지적·질문) 두 판 비교")
    f.add_argument("--a", type=Path, nargs="+", required=True)
    f.add_argument("--b", type=Path, nargs="+", required=True)
    f.add_argument("--name", required=True)
    s = sub.add_parser("score")
    s.add_argument("run", type=Path)
    s.add_argument("judged", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "export":
        run = export(args.a, args.b)
        n = sum(1 for _ in (run / "pairs.jsonl").open(encoding="utf-8"))
        print(f"{n}쌍 → {run / 'pairs.jsonl'}\n채점 지침: {GUIDE}")
    elif args.cmd == "export-findings":
        run = export_findings(args.a, args.b, args.name)
        n = sum(1 for _ in (run / "pairs.jsonl").open(encoding="utf-8"))
        print(f"{n}쌍 → {run / 'pairs.jsonl'}\n채점 지침: {FINDINGS_GUIDE}")
    else:
        print(json.dumps(score(args.run, args.judged), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
