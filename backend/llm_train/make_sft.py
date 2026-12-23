"""학습 예제 고르기 — 지어낸 이력서의 칸마다 운영 프롬프트로 여러 번 묻고, 검증을 통과한 가장 나은 답만 남긴다.

    python -m llm_train.make_sft                  # 1단계: resumes.jsonl → candidates.jsonl (첫 선생, 이미 한 이력서는 건너뛴다)
    python -m llm_train.make_sft --second         # 2단계: 두 번째 선생이 동의한 것만 → sft.jsonl

두 선생은 GPU 에 함께 올라가지 못한다 — 번갈아 부르면 부를 때마다 모델을 다시 올려 운영 워커까지 느려진다.
그래서 단계를 나눠 한 모델씩 몰아서 부른다.

심은 칸은 선생에게 정답 줄·번호를 알려 주고(hint) 설명·질문·고쳐 쓴 문장만 쓰게 한다 — 학습 입력엔 힌트가 없다.
심지 않은 경력·프로젝트 칸(모든 줄에 숫자가 있는 것을 코드가 확인했다)은 빈 답이 정답이다.
소개·기술·학력 칸은 그렇게 확인하지 않아 심은 결함이 없으면 쓰지 않는다.
남기는 조건(칸 하나): 운영 검증(G1~G6)에서 버려진 지적 0 · 그 칸에 심은 결함을 전부 같은 채점표 번호로 찾음 ·
심은 결함과 겹치지 않는 지적 0 · 고쳐 쓴 문장에 지어낸 숫자·이름 0. 심은 결함이 없는 칸은 빈 답이 정답이다.
두 번째 선생(SECOND, 다른 계열 모델)도 같은 칸을 따로 읽어 심은 줄을 전부 짚어야 한다 — 두 선생의 판정이 갈리면 버린다.
입력은 운영 워커와 같다(같은 조각 나누기 · 전문가 참고 · 시스템 프롬프트) — 학습한 것과 서비스가 보내는 것이 같아야 한다.
"""
from __future__ import annotations

import argparse
import json
import urllib.request
import zlib

from app.core import config
from app.features.resume_review import checks, expert, prompts, worker

from .gen_resumes import OUT, RESUMES

SECOND = "qwen2.5:14b"
NARROWED = config.settings.review_mode == "narrowed"
VERIFIED_CLEAN = ("career", "project")
# 블라인드 채점에서 이긴 질문의 낱말(12-24, 2판 채점 이유) — 빠진 숫자·전후·본인 몫·방법을 콕 집어 묻는다.
ASK_WORDS = ("몇", "전과", "전후", "이전", "수치", "측정", "본인", "맡은", "직접", "역할", "방법", "어떻게", "구체적으로")
SFT = OUT / "sft.jsonl"
CANDIDATES = OUT / "candidates.jsonl"
REJECTS = OUT / "sft_rejects.jsonl"


def sample(system: str, user: str, schema: dict, seed: int, model: str | None = None) -> list:
    s = config.settings
    body = {"model": model or s.review_model, "stream": False, "think": False, "format": schema,
            "options": {"temperature": 0.7, "top_p": 0.9, "seed": seed, "num_ctx": s.review_num_ctx,
                        "num_predict": s.review_num_predict},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(f"{s.ollama_url}/api/chat", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=s.review_call_timeout_s) as r:
        return json.loads(json.load(r)["message"]["content"]).get("findings") or []


def grade(raw: list, *, sec: str, part: str, off: int, whole: str, facts: dict, planted: list[dict]) -> dict:
    items = checks.validate_findings(raw, section=sec, text=part, facts=facts, narrowed=NARROWED, offset=off, whole=whole)
    shown = [i for i in items if i["drop_reason"] is None]
    spans = [(whole.find(p["quote"]), whole.find(p["quote"]) + len(p["quote"]), p["rubric_id"]) for p in planted]
    found = sum(1 for a, b, rid in spans
                if any(i["rubric_item"] == rid and i["span_start"] < b and a < i["span_end"] for i in shown))
    lines_found = sum(1 for a, b, _ in spans if any(i["span_start"] < b and a < i["span_end"] for i in shown))
    stray = sum(1 for i in shown if not any(i["span_start"] < b and a < i["span_end"] for a, b, _ in spans))
    made_up = sum(1 for i in shown if i["suggestion"] and checks.invented(i["suggestion"], facts))
    dropped = len(items) - len(shown)
    return {"found": found, "lines_found": lines_found, "need": len(spans), "stray": stray, "made_up": made_up, "dropped": dropped,
            "ok": found == len(spans) and stray == 0 and made_up == 0 and dropped == 0}


def specificity(raw: list) -> float:
    score = 0.0
    for f in raw:
        if isinstance(f, dict):
            asks = " ".join(f.get("needs_fact") or []) + " " + (f.get("problem") or "")
            score += sum(1 for w in ASK_WORDS if w in asks) - len(asks) / 200
    return score


def hint(planted: list[dict]) -> str:
    lines = "\n".join(f"- {p['rubric_id']}: {p['quote']}" for p in planted)
    return ("\n\n[이번 칸의 정답 — 학습 예제를 만들 때만 붙는다]\n아래 줄만, 적힌 채점표 번호로 지적한다. "
            "다른 줄은 지적하지 않는다. quote 는 줄을 글자 그대로 옮긴다.\n" + lines)


def clean_target(raw: list) -> dict:
    keep = [f for f in raw if isinstance(f, dict)]
    return {"findings": [{**f, "n": i + 1} for i, f in enumerate(keep)]}


def first_pass(samples: int) -> None:
    done = set()
    if CANDIDATES.exists():
        done = {json.loads(x)["meta"]["resume"] for x in CANDIDATES.open(encoding="utf-8") if x.strip()}
    system, schema = prompts.system_prompt(NARROWED), prompts.schema(NARROWED)
    limits = worker.Limits.from_settings()
    kept = tried = 0
    for line in RESUMES.open(encoding="utf-8"):
        doc = json.loads(line)
        if doc["id"] in done:
            continue
        secs = {k: doc["sections"].get(k) or "" for k in prompts.SECTIONS}
        safe = {k: checks.mask_pii(v) for k, v in secs.items()}
        facts = checks.resume_facts(secs)
        todo, _ = worker.plan(safe, limits)
        for sec, off, part in todo:
            planted = [p for p in doc["planted"] if p["section"] == sec and p["quote"] in part]
            if not planted and sec not in VERIFIED_CLEAN:
                continue
            notes = expert.notes(part) if expert.USE_IN_REVIEW else None
            user = prompts.user_message(sec, part, notes)
            best = ([], grade([], sec=sec, part=part, off=off, whole=secs[sec], facts=facts, planted=[])) if not planted else None
            for k in range(samples if planted else 0):
                tried += 1
                try:
                    raw = sample(system + hint(planted), user, schema,
                                 seed=zlib.crc32(f"{doc['id']}|{sec}|{off}|{k}".encode()))
                except Exception as e:                               # noqa: BLE001 — 한 번 실패는 다음 표본으로
                    print(f"[sft] {doc['id']} {sec} sample {k} failed: {type(e).__name__}", flush=True)
                    continue
                g = grade(raw, sec=sec, part=part, off=off, whole=secs[sec], facts=facts, planted=planted)
                if g["ok"]:
                    if best is None or specificity(raw) > specificity(best[0]):
                        best = (raw, g)
                    continue
                with REJECTS.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"resume": doc["id"], "section": sec, **g}, ensure_ascii=False) + "\n")
            if best is None:
                continue
            raw, g = best
            row = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user},
                                {"role": "assistant", "content": json.dumps(clean_target(raw), ensure_ascii=False)}],
                   "meta": {"resume": doc["id"], "section": sec, "off": off, "role_group": doc["role_group"],
                            "level": doc["level"], "planted": planted, **g}}
            with CANDIDATES.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            kept += 1
        print(f"[sft] {doc['id']} kept_total={kept} tried={tried}", flush=True)
    print(f"[sft] first pass done kept={kept} tried={tried}", flush=True)


def second_pass() -> None:
    docs = {d["id"]: d for d in (json.loads(x) for x in RESUMES.open(encoding="utf-8") if x.strip())}
    done = set()
    if SFT.exists():
        done = {(m["resume"], m["section"], m["off"]) for m in (json.loads(x)["meta"] for x in SFT.open(encoding="utf-8") if x.strip())}
    if REJECTS.exists():
        done |= {(r["resume"], r["section"], r["off"]) for r in (json.loads(x) for x in REJECTS.open(encoding="utf-8") if x.strip())
                 if r.get("second_disagrees") and "off" in r}
    schema = prompts.schema(NARROWED)
    agreed = disagreed = 0
    for line in CANDIDATES.open(encoding="utf-8"):
        row = json.loads(line)
        m = row["meta"]
        if (m["resume"], m["section"], m["off"]) in done:
            continue
        if m["planted"]:
            secs = {k: docs[m["resume"]]["sections"].get(k) or "" for k in prompts.SECTIONS}
            part = json.loads(row["messages"][1]["content"])["text"]
            try:
                other = sample(row["messages"][0]["content"], row["messages"][1]["content"], schema, seed=1, model=SECOND)
            except Exception as e:                                   # noqa: BLE001 — 판정을 못 받으면 동의한 것으로 치지 않는다
                print(f"[sft] {m['resume']} {m['section']} second failed: {type(e).__name__}", flush=True)
                continue
            g2 = grade(other, sec=m["section"], part=part, off=m["off"], whole=secs[m["section"]],
                       facts=checks.resume_facts(secs), planted=[{**p, "rubric_id": None} for p in m["planted"]])
            if g2["lines_found"] < len(m["planted"]):
                disagreed += 1
                with REJECTS.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"resume": m["resume"], "section": m["section"], "off": m["off"],
                                        "second_disagrees": True, **g2},
                                       ensure_ascii=False) + "\n")
                continue
            m["second_lines_found"] = g2["lines_found"]
        with SFT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        agreed += 1
    print(f"[sft] second pass agreed={agreed} disagreed={disagreed}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--second", action="store_true")
    a = ap.parse_args()
    second_pass() if a.second else first_pass(a.samples)
