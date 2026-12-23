"""지어낸 이력서(결함을 심은 것) — 로컬 qwen3:14b 로 만든다. 정답셋과 같은 모양이고, 정답셋과 겹치면 버린다.

두 단계다: (1) 경력·프로젝트의 모든 '- ' 줄에 숫자가 있는 깨끗한 이력서를 받고 코드로 확인한다.
(2) 고른 줄만 결함 문장으로 바꿔 끼운다. 그래서 심은 결함 말고는 멀쩡한 줄만 남는다 — 학습 예제가
'진짜 결함을 못 본 척하는 답'을 배우지 않게 하려면 이 보장이 필요하다.

    python -m llm_train.gen_resumes 200            # var/llm_train/resumes.jsonl 에 이어 붙인다(학습용)
    python -m llm_train.gen_resumes 66 --eval      # eval_resumes.jsonl(평가 전용 — 학습에 쓰지 않는다)
"""
from __future__ import annotations

import json
import random
import re
import sys
import urllib.request
from pathlib import Path

from app.core import config
from app.features.resume_review import checks
from app.features.resume_review.goldgate import GOLD
from app.features.resume_review.prompts import MODEL_IDS, RUBRIC, SECTIONS

OUT = Path(__file__).resolve().parents[1] / "var" / "llm_train"
RESUMES = OUT / "resumes.jsonl"
EVAL_RESUMES = OUT / "eval_resumes.jsonl"
ROLES = ("백엔드", "프론트엔드", "AI/ML", "DevOps", "데이터", "모바일", "임베디드", "풀스택", "보안", "QA", "게임")
LEVELS = (("신입", "신입/무관"), ("주니어", "1~3년"), ("시니어", "5년 이상"))
GOLD_OVERLAP_MAX = 0.25

CLEAN_SYSTEM = (
    "너는 한국 개발자 이력서 예시를 만드는 사람이다. 실제 사람·회사가 아닌 지어낸 이력서를 JSON 으로 쓴다.\n"
    "칸은 intro(소개 2~3문장) · career(회사 · 직함 · 기간 머리줄과 '- ' 로 시작하는 줄 4~6개) · "
    "project(프로젝트 1~2개, 각각 머리줄과 '- ' 줄 3~5개) · skill(기술마다 쓴 곳·기간) · edu(학력 한두 줄).\n"
    "**모든 '- ' 줄은 잘 쓴 문장이다**: 본인이 직접 한 일, 쓴 기술, 그리고 전→후 값·건수·기간 같은 숫자가 반드시 들어간다.\n"
    "intro 도 두루뭉술한 말(열정·다양한·최선) 없이 경력과 대표 성과를 숫자로 말한다.\n"
    "이메일·전화번호·링크·주민등록번호는 쓰지 않는다. 회사 이름은 흔하지 않은 지어낸 이름을 쓴다."
)
CLEAN_SCHEMA = {
    "type": "object",
    "properties": {"sections": {"type": "object", "properties": {s: {"type": "string"} for s in SECTIONS},
                                "required": list(SECTIONS)}},
    "required": ["sections"],
}
DEGRADE_SYSTEM = (
    "너는 이력서 검토 연습용 예문을 만든다. 주어진 잘 쓴 이력서 한 줄을, 알려 준 결함 하나만 분명히 가진 한 줄로 다시 쓴다.\n"
    "같은 일에 대한 줄이어야 하고, '- ' 로 시작하며, 한 문장 15~80자. 줄바꿈을 넣지 않는다."
)
DEGRADE_SCHEMA = {"type": "object", "properties": {"line": {"type": "string"}}, "required": ["line"]}
DEFECT_HOW = {
    "R-METRIC-01": "결과(개선·단축·향상)를 말하지만 숫자·퍼센트·단위는 하나도 남기지 않고 '크게·대폭·눈에 띄게' 같은 말로 바꾼다. 숫자가 하나라도 있으면 틀린 답이다",
    "R-ROLE-01": "'팀원들과 함께 … 참여했다' 처럼 본인이 맡은 부분이 안 보이게 하고 숫자를 뺀다",
    "R-EVID-01": "'문제 해결 능력이 뛰어나다' 처럼 사례 없는 주장만 남기고 숫자를 뺀다",
    "R-STACK-01": "'- Spring, Kafka, Redis, Docker 를 사용했습니다' 처럼 기술 이름 여럿만 늘어놓고 무엇을 만들 때 어떻게 썼는지·숫자는 모두 뺀다",
    "R-VAGUE-01": "'다양한·여러·열심히' 같은 흐린 말로 바꾸고 숫자를 뺀다",
    "R-TYPO-01": "내용과 숫자는 그대로 두고 맞춤법·오타를 두세 군데 넣는다",
}
DEFECT_WEIGHTS = {"R-METRIC-01": 5, "R-VAGUE-01": 5, "R-ROLE-01": 4, "R-EVID-01": 4, "R-STACK-01": 2, "R-TYPO-01": 1}
_DIGIT = re.compile(r"\d")
_SENT_END = re.compile(r"(?<=[.!?])\s+")
INTRO_RATE = 0.5

def _grams(text: str, n: int = 5) -> set[str]:
    t = "".join(text.split())
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def gold_grams() -> list[set[str]]:
    docs = [json.loads(p.read_text("utf-8")) for p in sorted(GOLD.glob("g*.json"))]
    if EVAL_RESUMES.exists():
        docs += [json.loads(x) for x in EVAL_RESUMES.open(encoding="utf-8") if x.strip()]
    return [_grams("".join(d["sections"].values())) for d in docs]


def overlap(text: str, golds: list[set[str]]) -> float:
    g = _grams(text)
    return max((len(g & x) / max(1, len(g | x)) for x in golds), default=0.0)


def ask(system: str, schema: dict, user: str, seed: int) -> dict:
    s = config.settings
    body = {"model": s.review_model, "stream": False, "think": False, "format": schema,
            "options": {"temperature": 0.9, "top_p": 0.95, "seed": seed, "num_ctx": s.review_num_ctx,
                        "num_predict": 2500},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(f"{s.ollama_url}/api/chat", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(json.load(r)["message"]["content"])


def next_number(dst: Path) -> int:
    if not dst.exists():
        return 1
    return 1 + max((int(json.loads(x)["id"][1:]) for x in dst.open(encoding="utf-8") if x.strip()), default=0)


def bullets(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln.strip().startswith("- ")]


def clean_rejection(secs: dict, golds: list[set[str]]) -> str | None:
    if any(len((secs.get(k) or "").strip()) < 15 for k in SECTIONS):
        return "empty_section"
    if checks.has_rrn(*secs.values()) or any(checks.has_link_or_pii(v) for v in secs.values()):
        return "pii"
    lines = bullets(secs["career"]) + bullets(secs["project"])
    if len(lines) < 5:
        return "too_few_lines"
    if any(not _DIGIT.search(ln) for ln in lines):
        return "line_without_number"
    if overlap("".join(secs.values()), golds) > GOLD_OVERLAP_MAX:
        return "too_close_to_gold"
    return None


def sentences(text: str) -> list[str]:
    return [s for s in _SENT_END.split(text.strip()) if len(s) >= 15]


def degraded(rubric: str, line: str, seed: int, bullet: bool = True) -> str | None:
    form = "" if bullet else "\n이 줄은 소개 글의 한 문장이다. '- ' 를 붙이지 말고 마침표로 끝나는 한 문장으로 쓴다."
    new = ask(DEGRADE_SYSTEM, DEGRADE_SCHEMA, f"결함: {RUBRIC[rubric][1]} — {DEFECT_HOW[rubric]}\n줄: {line.strip()}{form}", seed)["line"]
    new = new.strip().splitlines()[0] if new.strip() else ""
    if new.startswith("- ") != bullet or not 10 <= len(new) <= 120 or new == line.strip():
        return None
    if rubric != "R-TYPO-01" and _DIGIT.search(new):
        return None
    return new


def main(n: int, for_eval: bool = False) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    golds = gold_grams()
    dst, prefix, seed_base = (EVAL_RESUMES, "e", 10_000_000) if for_eval else (RESUMES, "s", 0)
    have = sum(1 for _ in dst.open(encoding="utf-8")) if dst.exists() else 0
    rng = random.Random(seed_base + have + 1)
    ids, weights = list(DEFECT_WEIGHTS), list(DEFECT_WEIGHTS.values())
    made = tried = 0
    rejected: dict[str, int] = {}
    while made < n and tried < n * 3:
        tried += 1
        role = ROLES[(have + made) % len(ROLES)] if for_eval else rng.choice(ROLES)
        level, bucket = rng.choice(LEVELS)
        wanted = rng.choices(ids, weights, k=rng.randint(1, 3))
        seed = seed_base + (have + 1) * 1000 + tried
        try:
            secs = ask(CLEAN_SYSTEM, CLEAN_SCHEMA, f"직무: {role} · 연차: {level}", seed)["sections"]
            why = clean_rejection(secs, golds)
            if why:
                rejected[why] = rejected.get(why, 0) + 1
                continue
            pool = [(sec, ln, True) for sec in ("career", "project") for ln in bullets(secs[sec])]
            if rng.random() < INTRO_RATE:
                pool += [("intro", s, False) for s in sentences(secs["intro"])[:1]]
            rng.shuffle(pool)
            planted = []
            for rubric in wanted:
                for attempt in range(3):
                    if not pool:
                        break
                    sec, ln, bullet = pool.pop()
                    new = degraded(rubric, ln, seed + 10 * len(planted) + attempt + 1, bullet)
                    if new is None:
                        continue
                    indent = ln[: len(ln) - len(ln.lstrip())]
                    secs[sec] = secs[sec].replace(ln, indent + new, 1)
                    planted.append({"rubric_id": rubric, "section": sec, "quote": new, "layer": "model"})
                    break
        except Exception as e:                                       # noqa: BLE001 — 한 건 실패는 건너뛰고 센다
            rejected[type(e).__name__] = rejected.get(type(e).__name__, 0) + 1
            continue
        row = {"id": f"{prefix}{next_number(dst):05d}", "synthetic": True, "role_group": role, "level": level,
               "career_bucket": bucket, "sections": secs, "planted": planted}
        with dst.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        golds.append(_grams("".join(secs.values())))
        made += 1
        print(f"[gen] {made}/{n} {role} {level} {[p['rubric_id'] for p in planted]}", flush=True)
    print(f"[gen] made={made} tried={tried} rejected={rejected}", flush=True)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(int(args[0]) if args else 50, for_eval="--eval" in sys.argv)
