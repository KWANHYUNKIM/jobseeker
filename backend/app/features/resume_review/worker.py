"""AI 점검 워커 — 대기열(app_review_job)에서 한 건씩 꺼내 로컬 모델에 묻고 결과를 적는다. 포트를 열지 않는다.

    python -m app.features.resume_review.worker          # 계속 돈다(Ctrl+C 로 꺼도 안전 — 빌린 시간이 지나면 다시 잡힌다)
    python -m app.features.resume_review.worker --once   # 한 건만 하고 끝

8771 요청 안에서는 모델을 부르지 않는다. 8771 은 줄만 넣고, 화면은 그 줄을 다시 읽는다(폴링).
- 잡기: `FOR UPDATE SKIP LOCKED` 한 문장 + 빌린 시간(lease). 두 워커가 같은 줄을 잡지 않는다.
- 모델 호출은 트랜잭션 밖. 마지막 쓰기는 `status='running' AND attempt=…` 일 때만 — 0줄이면 결과를 버린다
  (회원이 취소·삭제·탈퇴했거나 빌린 시간이 끝나 다른 워커가 가져간 것).
- 모델이 꺼져 있으면 잡지 않는다. 도는 중에 꺼지면 시도를 세지 않고 대기열로 돌려놓는다. 바깥 모델로 넘어가지 않는다.
- 본문은 다섯 칸만 읽는다. 파일을 쓰지 않는다(var/ 포함). 로그에는 번호·상태·걸린 시간·오류 종류만 찍는다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass

from app.core import config
from app.features.resume_review import checks, draft, exemplars, expert, llm, prompts
from app.features.resume_review import repository as repo
from app.features.resume_review.prompts import SECTIONS

MIN_SECTION_CHARS = 20      # 이보다 짧은 칸은 모델에 묻지 않는다(코드 점검만)
IDLE_SLEEP_S = 2.0
MODEL_DOWN_SLEEP_S = 15.0


class Lost(Exception):
    """이 일감이 더는 내 것이 아니다(취소·삭제·빌린 시간 끝)."""


@dataclass(frozen=True)
class Limits:
    chunk_chars: int = 3000
    max_calls: int = 8
    call_timeout_s: float = 150
    job_timeout_s: float = 600
    items_max: int = 12

    @classmethod
    def from_settings(cls) -> "Limits":
        s = config.settings
        return cls(s.review_chunk_chars, s.review_max_calls, s.review_call_timeout_s, s.review_timeout_s,
                   s.review_items_max)


def split(text: str, limit: int) -> list[tuple[int, str]]:
    """limit 자를 넘는 칸을 문단(빈 줄 → 줄바꿈) 경계에서 나눈다. (시작 자리, 조각) 목록."""
    parts: list[tuple[int, str]] = []
    start = 0
    while len(text) - start > limit:
        window = text[start:start + limit]
        cut = window.rfind("\n\n")
        if cut < limit // 2:
            cut = window.rfind("\n")
        cut = limit if cut < limit // 4 else cut + 1
        parts.append((start, text[start:start + cut]))
        start += cut
    parts.append((start, text[start:]))
    return parts


def plan(sections: dict[str, str], limits: Limits) -> tuple[list[tuple[str, int, str]], bool]:
    """모델에 보낼 조각들(칸, 시작 자리, 글)과 '호출 수 상한 때문에 다 못 본다'."""
    out: list[tuple[str, int, str]] = []
    for sec in ("career", "project", "intro", "skill", "edu"):       # 중요한 칸부터
        text = sections.get(sec) or ""
        if len(text.strip()) < MIN_SECTION_CHARS:
            continue
        out.extend((sec, off, part) for off, part in split(text, limits.chunk_chars) if part.strip())
    return out[:limits.max_calls], len(out) > limits.max_calls


def run_pipeline(sections: dict[str, str], client, *, narrowed: bool, limits: Limits, hmac_key: str,
                 role_group: str | None = None, career_bucket: str | None = None, on_step=None,  # noqa: ANN001
                 expert_notes: bool = expert.USE_IN_REVIEW) -> dict:
    """한 건의 점검 — 코드 점검 → 조각마다 모델 → 검증(G1~G6) → 줄 세우기. DB 를 모른다(정답셋 관문도 이걸 쓴다).

    돌려주는 것: status(done|failed) · error_code · items(걸러진 것 포함) · summary · tokens_in/out · latency_ms.
    llm.ModelDown 은 그대로 올린다(부르는 쪽이 대기열로 돌려놓는다).
    """
    t0 = time.monotonic()
    sections = {k: sections.get(k) or "" for k in SECTIONS}
    pv = prompts.prompt_ver(narrowed)
    safe = {k: checks.mask_pii(v) for k, v in sections.items()}
    facts = checks.resume_facts(sections)
    code_items = checks.t0_checks(sections)
    todo, capped = plan(safe, limits)
    summary = {"contains_instructions": checks.contains_instructions(sections), "step": "checks",
               "sections_total": len(todo), "sections_done": 0, "n_model": 0, "n_dropped_g1": 0,
               "n_downgraded": 0, "n_dropped_g5": 0, "n_dropped_g6": 0, "n_cut": 0, "n_t0": len(code_items),
               "n_invalid_chunks": 0, "n_timeouts": 0, "partial": False, "narrowed": narrowed,
               "exemplar_ids": [], "exemplar_ver": None, "style": checks.style_signals(sections)}

    def step(name: str) -> None:
        summary["step"] = name
        if on_step:
            on_step(dict(summary))

    step("checks")
    system, schema = prompts.system_prompt(narrowed), prompts.schema(narrowed)
    model_items: list[dict] = []
    ok = tokens_in = tokens_out = 0
    partial = capped
    step("reading")
    for sec, off, part in todo:
        left = limits.job_timeout_s - (time.monotonic() - t0)
        if left <= 5:
            partial = True
            summary["n_timeouts"] += 1
            break
        try:
            notes = expert.notes(part) if expert_notes else None      # 피드백 RAG(첨삭 영상 전문가 참고)
            reply = client.chat(system, prompts.user_message(sec, part, notes), schema,
                                timeout=min(limits.call_timeout_s, left))
        except llm.ModelTimeout:
            partial = True
            summary["n_timeouts"] += 1
            continue
        except llm.BadOutput:
            summary["n_invalid_chunks"] += 1
            summary["sections_done"] += 1
            step("reading")
            continue
        ok += 1
        tokens_in += reply.tokens_in
        tokens_out += reply.tokens_out
        found = checks.validate_findings(reply.findings, section=sec, text=part, facts=facts, narrowed=narrowed,
                                         offset=off, whole=sections[sec])
        for it in found:
            it["rank_model"] = len(model_items) + 1
            model_items.append(it)
        summary["sections_done"] += 1
        step("reading")
    step("verifying")
    summary["n_model"] = len(model_items)
    summary["n_dropped_g1"] = sum(i["drop_reason"] == "g1" for i in model_items)
    summary["n_dropped_g5"] = sum(i["drop_reason"] == "g5" for i in model_items)
    summary["n_dropped_g6"] = sum(i["drop_reason"] == "g6" for i in model_items)
    summary["n_downgraded"] = sum(bool(i["downgraded"]) for i in model_items)
    summary["partial"] = bool(partial and ok)

    status, error = "done", None
    if todo and not ok:
        status = "failed"
        error = "model_timeout" if summary["n_timeouts"] else "schema_invalid"
    elif model_items and all(i["drop_reason"] for i in model_items) and not code_items:
        status, error = "failed", "ungrounded"
    items = code_items + model_items if status == "done" else [i for i in model_items if i["drop_reason"]]
    if status == "done":
        checks.rank_and_cut(items, limits.items_max)
    else:
        for i in items:
            i["rank_shown"] = None
    summary["n_cut"] = sum(i["drop_reason"] == "cut" for i in items)
    resume_len = checks.total_chars(sections)
    for i in items:
        i["features_json"] = checks.features(i, sections=sections, resume_len=resume_len, role_group=role_group,
                                             career_bucket=career_bucket, prompt_ver=pv)
        i["suggestion_sha256"] = checks.keyed_hash(hmac_key, i["suggestion"]) if i["suggestion"] else None
    return {"status": status, "error_code": error, "items": items, "summary": summary, "tokens_in": tokens_in,
            "tokens_out": tokens_out, "latency_ms": int((time.monotonic() - t0) * 1000)}


def compose(quote: str, qa: list[dict], sections: dict[str, str], client, *, timeout: float,  # noqa: ANN001
            examples: list[str] | None = None) -> dict:
    """사실 확인 카드 하나 + 회원 답 → 한 문장(검증 C1~C9, 꼾밈말·비율·빠진 숫자·문법은 한 번 다시 묻는다). DB 를 모른다(composegate 도 이걸 쓴다).

    qa: [{q, a}] — 모델에는 원문과 이 문답만 간다. sections 는 C1·C2 의 기준(이력서에 있는 사실)으로만 쓴다.
    examples: 같이 보여 줄 예시 문장(exemplars.find) — 꼴만 참고하고, 베끼면 C10 으로 버린다.
    돌려주는 것: status(done|failed) · sentence(검증을 못 넘으면 None) · drop_reason · error_code · 토큰 · latency_ms.
    llm.ModelDown 은 그대로 올린다.
    """
    t0 = time.monotonic()
    out = {"status": "done", "sentence": None, "drop_reason": None, "dropped_text": None, "error_code": None,
           "tokens_in": 0, "tokens_out": 0, "redo": False}
    facts = checks.resume_facts(sections)
    answers = [x["a"] for x in qa]
    if checks.thin_answers(answers):                                 # 재료가 없는 답 — 모델을 부르지 않고 다시 묻는다
        out.update(drop_reason="c8_thin", latency_ms=int((time.monotonic() - t0) * 1000))
        return out
    redo = None
    for _ in range(2):                                              # 꼾밈말·비율 탈락은 지적을 붙여 한 번만 다시 묻는다
        try:
            reply = client.chat(prompts.COMPOSE_SYSTEM, prompts.compose_message(quote, qa, redo=redo, examples=examples),
                                prompts.COMPOSE_SCHEMA, timeout=timeout)
        except llm.ModelTimeout:
            out.update(status="failed", error_code="model_timeout", sentence=None, drop_reason=None, dropped_text=None)
            break
        except llm.BadOutput:
            out.update(status="failed", error_code="schema_invalid", sentence=None, drop_reason=None, dropped_text=None)
            break
        out["tokens_in"] += reply.tokens_in
        out["tokens_out"] += reply.tokens_out
        first = reply.findings[0] if reply.findings and isinstance(reply.findings[0], dict) else {}
        raw = first.get("sentence")
        out["sentence"], out["drop_reason"] = checks.validate_compose(raw, quote=quote, answers=answers, facts=facts,
                                                                        examples=examples)
        if out["drop_reason"] and isinstance(raw, str):              # 버린 문장은 프롬프트를 고치는 재료(회원에게는 안 나간다)
            out["dropped_text"] = raw[:checks.REWRITE_MAX]
        if out["drop_reason"] == "c6_puff" and out["redo"] and isinstance(raw, str):   # 두 번째도 부사 꼾밈말이면 덜어 낸다
            plain, why = checks.validate_compose(checks.strip_adverbs(raw), quote=quote, answers=answers, facts=facts,
                                                 examples=examples)
            if plain:
                out["sentence"], out["drop_reason"] = plain, None
        hint = (checks.puff_words(raw or "") if out["drop_reason"] == "c6_puff"
                else checks.answer_numbers(answers) if out["drop_reason"] == "c3_lost" else [])
        redo = None if not out["drop_reason"] or out["redo"] else prompts.compose_redo(out["drop_reason"], hint)
        if not redo:
            break
        out["redo"] = True
    if out["sentence"]:
        out["dropped_text"] = None
    out["latency_ms"] = int((time.monotonic() - t0) * 1000)
    return out


# ── 대기열 ───────────────────────────────────────────────

def _log(job: dict, status: str, **kw) -> None:                     # noqa: ANN003
    extra = " ".join(f"{k}={v}" for k, v in kw.items())
    print(f"[review-worker] job={job['id']} attempt={job['attempt']} status={status} {extra}".rstrip(), flush=True)


def process(conn, job: dict, client) -> str:                        # noqa: ANN001
    """잡은 일감 하나. 돌려주는 값은 로그·테스트용 상태 낱말."""
    s = config.settings
    jid, attempt, uid = job["id"], job["attempt"], job["user_id"]
    if uid not in s.review_allowed_ids:
        repo.cancel_claimed(conn, jid, attempt)
        _log(job, "cancelled", why="not_listed")
        return "cancelled"
    narrowed = job["prompt_ver"] == prompts.PROMPT_VER_NARROWED
    base = {"model": s.review_model, "model_digest": None, "latency_ms": None, "tokens_in": None,
            "tokens_out": None, "summary": {"narrowed": narrowed}}
    if job["prompt_ver"] not in (prompts.PROMPT_VER_FULL, prompts.PROMPT_VER_NARROWED):
        repo.finish(conn, jid, attempt, status="failed", error_code="expired", fields=base, items=[])
        _log(job, "failed", code="expired")
        return "failed"
    sections = repo.version_sections(conn, job["version_id"], uid)
    if sections is None:                                            # 이력서가 지워졌다 — 줄도 곧 사라진다
        _log(job, "gone")
        return "gone"
    sections = {k: sections[f"sec_{k}"] for k in SECTIONS}
    if checks.has_rrn(*sections.values()) or checks.total_chars(sections) < s.review_body_min:
        repo.finish(conn, jid, attempt, status="refused", error_code="refused_input", fields=base, items=[])
        _log(job, "refused", code="refused_input")
        return "refused"
    digest = client.digest()
    if not digest:                                                  # 모델이 없다 — 시도를 세지 않고 돌려놓는다
        repo.requeue(conn, jid, attempt, spend=False)
        repo.beat(conn, False)
        _log(job, "requeued", why="model_down")
        return "requeued"

    def on_step(summary: dict) -> None:
        if not repo.progress(conn, jid, attempt, summary):
            raise Lost()
        repo.beat(conn, True)

    try:
        out = run_pipeline(sections, client, narrowed=narrowed, limits=Limits.from_settings(),
                           hmac_key=s.review_hmac_key, role_group=job.get("role_group"),
                           career_bucket=job.get("career_bucket"), on_step=on_step)
    except llm.ModelDown:
        repo.requeue(conn, jid, attempt, spend=False)
        repo.beat(conn, False)
        _log(job, "requeued", why="model_down")
        return "requeued"
    except Lost:
        _log(job, "lost")
        return "lost"
    fields = {"model": s.review_model, "model_digest": digest, "latency_ms": out["latency_ms"],
              "tokens_in": out["tokens_in"], "tokens_out": out["tokens_out"], "summary": out["summary"]}
    if out["status"] == "failed" and out["error_code"] == "model_timeout" and attempt < s.review_max_attempts:
        repo.requeue(conn, jid, attempt, spend=True)                # 시간 초과는 한 번 더 해 본다
        _log(job, "requeued", why="model_timeout", ms=out["latency_ms"])
        return "requeued"
    wrote = repo.finish(conn, jid, attempt, status=out["status"], error_code=out["error_code"], fields=fields,
                        items=out["items"])
    if not wrote:
        _log(job, "lost")
        return "lost"
    _log(job, out["status"], code=out["error_code"] or "-", ms=out["latency_ms"], items=len(out["items"]),
         partial=out["summary"]["partial"])
    return out["status"]


def process_compose(conn, client) -> str | None:                    # noqa: ANN001
    """답변 기반 고쳐 쓰기 일감 하나. 없으면 None."""
    s = config.settings
    repo.fail_exhausted_compose(conn, s.review_max_attempts)
    row = repo.claim_compose(conn, s.review_lease_s, s.review_max_attempts)
    if not row:
        return None
    tag = f"[review-worker] compose={row['id']} attempt={row['attempt']}"
    if row["user_id"] not in s.review_allowed_ids or row["prompt_ver"] != prompts.COMPOSE_VER:
        repo.finish_compose(conn, row["id"], row["attempt"], {
            "status": "failed", "sentence": None, "drop_reason": None, "dropped_text": None, "error_code": None, "model": None,
            "model_digest": None, "tokens_in": None, "tokens_out": None, "latency_ms": None})
        print(f"{tag} status=failed why=not_listed_or_expired", flush=True)
        return "failed"
    sections = {k: row[f"sec_{k}"] for k in SECTIONS}
    shown = exemplars.find(conn, row["quote"], row["rubric_item"], row["role_group"]) if exemplars.USE_IN_COMPOSE else []
    try:
        out = compose(row["quote"], row["qa"], sections, client, timeout=s.review_call_timeout_s,
                      examples=[e["text"] for e in shown])
    except llm.ModelDown:
        repo.requeue_compose(conn, row["id"], row["attempt"])
        repo.beat(conn, False)
        print(f"{tag} status=requeued why=model_down", flush=True)
        return "requeued"
    wrote = repo.finish_compose(conn, row["id"], row["attempt"], {
        **{k: out[k] for k in ("status", "sentence", "drop_reason", "dropped_text", "error_code", "tokens_in",
                                "tokens_out", "latency_ms")},
        "model": s.review_model, "model_digest": client.digest(), "exemplar_ids": [e["id"] for e in shown] or None})
    if not wrote:                                                   # 빌린 시간이 끝나 다른 워커가 가져갔다
        print(f"{tag} status=lost", flush=True)
        return "lost"
    print(f"{tag} status={out['status']} code={out['drop_reason'] or out['error_code'] or '-'} "
          f"ms={out['latency_ms']}", flush=True)
    return out["status"]


def process_draft(conn, client) -> str | None:                      # noqa: ANN001
    """지원서 문항 답 초안 일감 하나(042). 없으면 None."""
    s = config.settings
    repo.fail_exhausted_draft(conn, s.review_max_attempts)
    row = repo.claim_draft(conn, s.review_lease_s, s.review_max_attempts)
    if not row:
        return None
    tag = f"[review-worker] draft={row['id']} attempt={row['attempt']}"
    empty = {"answer": None, "drop_reason": None, "model": None, "latency_ms": None}
    if row["user_id"] not in s.review_allowed_ids or row["prompt_ver"] != draft.DRAFT_VER:
        repo.finish_draft(conn, row["id"], row["attempt"], {**empty, "status": "failed", "error_code": None})
        print(f"{tag} status=failed why=not_listed_or_expired", flush=True)
        return "failed"
    sections = {k: row[f"sec_{k}"] or "" for k in SECTIONS}
    if not any(sections.values()):
        repo.finish_draft(conn, row["id"], row["attempt"], {**empty, "status": "failed", "error_code": "no_resume"})
        print(f"{tag} status=failed why=no_resume", flush=True)
        return "failed"
    try:
        out = draft.write(row["question"], row["limit_chars"] or draft.DEFAULT_LIMIT, row["posting"], sections, client,
                          timeout=s.review_call_timeout_s)
    except llm.ModelDown:
        repo.requeue_draft(conn, row["id"], row["attempt"])
        repo.beat(conn, False)
        print(f"{tag} status=requeued why=model_down", flush=True)
        return "requeued"
    status = "failed" if out["error_code"] else "done"
    wrote = repo.finish_draft(conn, row["id"], row["attempt"], {
        "status": status, "answer": out["answer"], "drop_reason": out["drop_reason"], "error_code": out["error_code"],
        "model": s.review_model, "latency_ms": out["latency_ms"]})
    if not wrote:
        print(f"{tag} status=lost", flush=True)
        return "lost"
    print(f"{tag} status={status} code={out['drop_reason'] or out['error_code'] or '-'} ms={out['latency_ms']}", flush=True)
    return status


def make_client() -> llm.Ollama:
    s = config.settings
    return llm.Ollama(s.ollama_url, s.review_model, timeout=s.review_call_timeout_s, num_ctx=s.review_num_ctx,
                      num_predict=s.review_num_predict)


def tick(conn, client) -> str | None:                               # noqa: ANN001
    """한 바퀴 — 모델 확인 → 생존 신호 → 일감 하나. 한 일이 없으면 None, 모델이 없으면 'model_down'."""
    s = config.settings
    model_ok = bool(client.digest())
    repo.beat(conn, model_ok)
    if not model_ok:
        return "model_down"
    did = process_compose(conn, client) or process_draft(conn, client)  # 짧은 일이라 긴 점검 뒤에 줄 세우지 않는다
    if did:
        return did
    repo.fail_exhausted(conn, s.review_max_attempts)
    job = repo.claim(conn, s.review_lease_s)
    if not job:
        return None
    return process(conn, job, client)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AI 점검 워커(포트 없음)")
    ap.add_argument("--once", action="store_true", help="일감 하나만 하고 끝낸다")
    args = ap.parse_args(argv)
    s = config.settings
    if s.review_provider != "ollama":
        print("[review-worker] REVIEW_PROVIDER 가 ollama 가 아니다 — 돌지 않는다", file=sys.stderr, flush=True)
        return 2
    if not s.review_key_ok:
        print("[review-worker] REVIEW_HMAC_KEY 가 없거나 32바이트보다 짧다 — 돌지 않는다", file=sys.stderr, flush=True)
        return 2
    if not s.review_allowed_ids:
        print("[review-worker] REVIEW_ALLOWED_USER_IDS 가 비어 있다 — 잡는 일감은 모두 취소된다", flush=True)
    from app.db.session import redacted_dsn
    conn = repo.worker_connect(s.dsn)
    print(f"[review-worker] db={redacted_dsn()} database={repo.current_database(conn)} model={s.review_model} "
          f"mode={s.review_mode}", flush=True)
    client = make_client()
    last_inbox = 0.0
    try:
        while True:
            try:
                if time.monotonic() - last_inbox >= exemplars.INBOX_EVERY_S:   # 예시 문장 모음 폴더
                    last_inbox = time.monotonic()
                    for r in exemplars.ingest_inbox(conn, client if client.digest() else None):
                        print(f"[review-worker] inbox {json.dumps(r, ensure_ascii=False)}", flush=True)
                did = tick(conn, client)
            except KeyboardInterrupt:
                raise
            except Exception as e:                                  # noqa: BLE001 — 종류만 찍는다(본문이 섞일 수 있다)
                print(f"[review-worker] error={type(e).__name__}", file=sys.stderr, flush=True)
                did = "error"
                if conn.closed or conn.broken:
                    conn = repo.worker_connect(s.dsn)
            if args.once:
                return 0
            time.sleep(MODEL_DOWN_SLEEP_S if did in ("model_down", "requeued", "error") else
                       IDLE_SLEEP_S if did is None else 0)
    except KeyboardInterrupt:
        print("[review-worker] 멈춤", flush=True)
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
