"""내 이력서 본문·AI 점검의 규칙 — 저장(고치지 않는 판), 점검 요청(대기열), 상태 읽기, 반응, 동의.

모델은 여기서 부르지 않는다. 점검 요청은 줄 하나를 넣고 바로 돌아온다(202) — 모델은 워커가 부른다.
오류는 `{"detail": {"code", "error", …}}` 모양이다. 문구는 정해진 것만 쓰고 입력을 되돌려 보내지 않는다.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import sys
import time
import unicodedata

import psycopg
from fastapi import HTTPException

from app.core import config
from app.core.exceptions import NotFound
from app.features.mypage import service as mypage_service
from app.features.resume_review import aicheck, checks, draft, fileimport, prompts
from app.features.resume_review import repository as repo
from app.features.resume_review.prompts import SECTIONS
from app.features.resume_review.schemas import (AiCheckTextIn, AnswerDraftIn, BodyIn, ComposeIn, ComposeOutcomeIn, DraftIn,
                                                FileReadIn, ReactionIn)

ERROR_CODES = ("not_found", "bad_request", "too_long", "empty", "contact_too_long", "rrn", "conflict",
               "version_limit", "consent_required", "rate_limited", "not_ready",
               "too_big", "unsupported", "no_text", "locked", "broken", "no_ocr", "ocr_timeout")   # 파일 읽기(fileimport)
JOB_ERROR_CODES = ("model_timeout", "schema_invalid", "ungrounded", "refused_input", "expired")
TERMINAL = ("done", "failed", "refused", "cancelled")
CONSENT_KINDS = ("resume_notice", "improve", "gold_text")

# 들머리 안내와 선택 동의의 문구 — 저장할 때 이 글의 sha256 을 같이 남긴다(무엇을 보고 눌렀나).
# 초안이다: 공개 전에 Privacy·UI/UX 가 확정하고, 글이 바뀌면 판(version)을 올린다.
CONSENT_TEXT: dict[str, tuple[str, str]] = {
    "resume_notice": ("2026-12-16", (
        "내 이력서와 AI 점검 안내\n"
        "· 저장하는 것: 이력서 본문(소개·경력·프로젝트·기술·학력), 연락처 칸, 저장한 판, AI 점검 결과, 내가 누른 반응, "
        "사실 확인 물음에 적은 내 답과 그 답으로 AI 가 다시 쓴 문장.\n"
        "· 공고와 견주기(빈칸 화면)에서 저장하는 것: 내가 열어 본 목표(공고·직무), 항목에 단 표시(할 것·하는 중·끝냄·안 함)와 "
        "내가 적은 글 주소·메모, AI 프로젝트 초안에 단 판정, 화면 기록(어떤 줄이 보였고 무엇을 눌렀나 — 이력서 글은 넣지 않음).\n"
        "· 쓰는 곳: 이력서 보관, AI 점검, 공고와 견주기, 내 결과 다시 보여 주기.\n"
        "· AI 점검은 우리 서버 안의 모델이 합니다. 바깥 회사로 보내지 않습니다. 연락처 칸은 AI 에 보내지 않습니다. "
        "AI 프로젝트 초안은 공고 글만 보고 만들며 내 이력서 글은 보내지 않습니다.\n"
        "· AI 가 만든 제안이라 사실과 다를 수 있습니다. 없는 사실을 대신 써 주지 않습니다.\n"
        "· 보관: 이력서를 지우거나 탈퇴할 때까지. 이력서를 지우면 그 판·점검·반응과 그 판으로 견준 기록이 함께 지워집니다. "
        "목표·표시는 내가 지우거나 탈퇴할 때까지(표시 없이 180일 동안 안 본 목표는 지웁니다), 화면 기록은 1년.")),
    "improve": ("2026-12-10", (
        "(선택) 내 반응과 지원 결과를 AI 점검을 고치는 데 써도 좋습니다.\n"
        "· 쓰는 것: 제안에 누른 수락·고쳐 씀·넘김과 그 이유, 어떤 제안이 보였는지, 지원 결과, "
        "새 버전에서 이력서에 보이게 된 공고 줄(공고와 견주기의 ○→✓ 기록). 이력서 글은 쓰지 않습니다.\n"
        "· 동의하지 않아도 기능은 똑같이 쓸 수 있습니다. 언제든 끌 수 있고, 끄면 ○→✓ 기록은 바로 지웁니다. 보관은 최대 1년.")),
    "gold_text": ("2026-12-09", (
        "(선택) 내 이력서 글을 AI 점검의 품질 시험에 써도 좋습니다.\n"
        "· 이름·회사·숫자를 가린 뒤 운영자가 확인한 문장만 씁니다. 다른 회원에게 보이지 않습니다.\n"
        "· 동의하지 않아도 기능은 똑같이 쓸 수 있습니다. 언제든 끌 수 있고, 끄면 바로 지웁니다.")),
}


def S():  # noqa: N802
    return config.settings


def fail(status: int, code: str, error: str, headers: dict | None = None, **extra) -> HTTPException:  # noqa: ANN003
    return HTTPException(status_code=status, detail={"code": code, "error": error, **extra}, headers=headers)


def not_found() -> HTTPException:
    return fail(404, "not_found", "찾을 수 없습니다")


def narrowed() -> bool:
    return S().review_mode != "full"


# ── 이력서 본문 ───────────────────────────────────────────

def _version_meta(v: dict | None) -> dict | None:
    if not v:
        return None
    return {k: v[k] for k in ("id", "seq", "char_count", "source", "parent_version_id", "from_review_id", "created_at")}


def _consent_view(uid: int) -> dict:
    rows = {r["kind"]: r for r in repo.consents(uid)}
    out = {}
    for kind, (ver, text) in CONSENT_TEXT.items():
        r = rows.get(kind)
        out[kind] = {"current_version": ver, "wording": text,
                     "active": bool(r and r["withdrawn_at"] is None and r["version"] == ver),
                     "version": r["version"] if r else None, "agreed_at": r["agreed_at"] if r else None,
                     "withdrawn_at": r["withdrawn_at"] if r else None}
    return out


def limits() -> dict:
    s = S()
    return {"body_max": s.review_body_max, "body_min_for_review": s.review_body_min,
            "contact_max": s.review_contact_max, "versions_max": s.review_versions_max,
            "daily_limit": s.review_daily_limit, "items_max": s.review_items_max}


def get_resume(uid: int, rid: int) -> dict:
    r = repo.resume(uid, rid)
    if not r:
        raise not_found()
    latest = repo.latest_version(uid, rid)
    version = None
    if latest:
        version = {**_version_meta(latest), "sections": {k: latest[f"sec_{k}"] for k in SECTIONS},
                   "contact": latest["contact"]}
    return {"resume": r, "version": version, "versions": [_version_meta(v) for v in repo.versions(uid, rid)],
            "consents": _consent_view(uid), "limits": limits(), "review_mode": "narrowed" if narrowed() else "full"}


def save_body(uid: int, rid: int, b: BodyIn) -> dict:
    s = S()
    try:
        mypage_service.owned_resume(uid, rid)
    except NotFound:
        raise not_found() from None
    secs = {k: checks.clean(getattr(b.sections, k)) for k in SECTIONS}
    contact = checks.clean(b.contact)
    total = checks.total_chars(secs)
    if total > s.review_body_max:
        raise fail(400, "too_long", f"본문이 너무 깁니다. 다섯 칸을 합쳐 {s.review_body_max:,}자까지 저장할 수 있어요.")
    if not secs["career"] and not secs["project"]:
        raise fail(400, "empty", "경력이나 프로젝트 칸 가운데 하나는 적어 주세요.")
    if len(contact) > s.review_contact_max:
        raise fail(400, "contact_too_long", f"연락처 칸은 {s.review_contact_max:,}자까지 적을 수 있어요.")
    if checks.has_rrn(*secs.values(), contact):
        raise fail(400, "rrn", checks.RRN_MESSAGE)
    if not s.review_key_ok:
        raise fail(503, "not_ready", "지금은 저장할 수 없어요. 잠시 뒤에 다시 해 주세요.")
    sha = checks.keyed_hash(s.review_hmac_key, *(secs[k] for k in SECTIONS), contact)
    try:
        out = repo.save_version(uid, rid, secs=secs, contact=contact, body_sha=sha, char_count=total, source=b.source,
                                base_seq=b.base_seq, from_review_id=b.from_review_id,
                                applied=[a.model_dump() for a in b.applied], versions_max=s.review_versions_max)
    except psycopg.IntegrityError:
        # DB 의 CHECK·UNIQUE 에 걸린 오류 문구에는 넣으려던 줄(본문)이 통째로 실린다 — 그대로 올려 보내 로그에 남기지 않는다.
        raise fail(400, "bad_request", "저장할 수 없는 내용이에요. 길이를 확인하고 다시 해 주세요.") from None
    if out["status"] == "missing":
        raise not_found()
    if out["status"] == "conflict":
        raise fail(409, "conflict", "다른 창에서 먼저 저장했어요. 최신 내용을 불러온 뒤 다시 저장해 주세요.",
                   current=_plain(_version_meta(out["current"])))
    if out["status"] == "limit":
        raise fail(400, "version_limit", f"판은 {s.review_versions_max}개까지 둘 수 있어요.")
    return {"version": _version_meta(out["version"]), "created": out["status"] == "created"}


def _plain(d: dict | None) -> dict | None:
    """HTTPException 의 detail 에 넣을 수 있게 날짜를 글자로."""
    if d is None:
        return None
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in d.items()}


# ── 자동 저장 초안(027) ───────────────────────────────────
# 판이 아니다 — 적는 중인 폼 상태를 서버에 맡겨 두는 것(브라우저 저장소에 글을 두지 않는다). 모델·워커·로그로 가지 않는다.
# 판을 저장하면 그 이력서의 초안은 repository.save_version 이 지운다.

DRAFT_FORM_MAX = 60_000          # 우리 셈(UTF-8 바이트). DB CHECK 는 jsonb 글자로 65,536 — 공백 차이만큼 여유를 둔다
DRAFT_DEPTH_MAX = 8


def _draft_meta(d: dict) -> dict:
    return {"rev": d["rev"], "base_seq": d["base_seq"], "title": d["title"], "updated_at": d["updated_at"]}


def _scrub(v, depth: int = 0):  # noqa: ANN001, ANN202
    """폼 안의 글자를 저장 전 규칙대로(NUL 제거·NFC) 고르고, 글자만 따로 모은다(주민등록번호 검사용)."""
    if depth > DRAFT_DEPTH_MAX:
        raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
    if isinstance(v, str):
        return unicodedata.normalize("NFC", v).replace("\x00", "")
    if isinstance(v, dict):
        return {str(k)[:40]: _scrub(x, depth + 1) for k, x in v.items()}
    if isinstance(v, list):
        return [_scrub(x, depth + 1) for x in v]
    return v


def _strings(v) -> list[str]:  # noqa: ANN001
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [s for x in v.values() for s in _strings(x)]
    if isinstance(v, list):
        return [s for x in v for s in _strings(x)]
    return []


def _draft_owner(uid: int, rid: int | None) -> None:
    if rid is not None and not repo.resume(uid, rid):
        raise not_found()


def get_draft(uid: int, rid: int | None) -> dict:
    _draft_owner(uid, rid)
    d = repo.get_draft(uid, rid)
    return {"draft": {**_draft_meta(d), "form": d["form"]} if d else None}


def put_draft(uid: int, rid: int | None, b: DraftIn) -> dict:
    form = _scrub(b.form)
    if len(json.dumps(form, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > DRAFT_FORM_MAX:
        raise fail(400, "too_long", "적은 글이 너무 길어 자동 저장하지 못했어요. 글을 줄인 뒤 저장해 주세요.")
    title = " ".join(unicodedata.normalize("NFC", b.title).replace("\x00", "").split())
    if checks.has_rrn(title, *_strings(form)):
        raise fail(400, "rrn", checks.RRN_MESSAGE)
    try:
        out = repo.put_draft(uid, rid, form=form, title=title, base_seq=b.base_seq if rid is not None else None, rev=b.rev)
    except (psycopg.IntegrityError, psycopg.DataError):
        # 오류 문구에 넣으려던 줄(폼 글)이 실린다 — 올려 보내지 않는다.
        raise fail(400, "bad_request", "자동 저장할 수 없는 내용이에요.") from None
    if out["status"] == "missing":
        raise not_found()
    if out["status"] == "conflict":
        c = out["current"]
        raise fail(409, "conflict", "다른 창에서 이 글을 먼저 저장했어요.",
                   current_rev=c["rev"] if c else 0,
                   current_updated_at=c["updated_at"].isoformat() if c else None)
    return {"draft": _draft_meta(out["draft"])}


def delete_draft(uid: int, rid: int | None) -> dict:
    _draft_owner(uid, rid)
    return {"ok": True, "deleted": repo.delete_draft(uid, rid) > 0}


# ── 동의 ─────────────────────────────────────────────────

def get_consents(uid: int) -> dict:
    return {"consents": _consent_view(uid)}


def put_consent(uid: int, kind: str, version: str) -> dict:
    if kind not in CONSENT_KINDS:
        raise not_found()
    cur, text = CONSENT_TEXT[kind]
    if version != cur:
        raise fail(400, "bad_request", "안내가 바뀌었어요. 새로 고친 뒤 다시 확인해 주세요.", current_version=cur)
    repo.put_consent(uid, kind, cur, hashlib.sha256(text.encode("utf-8")).hexdigest())
    return get_consents(uid)


def withdraw_consent(uid: int, kind: str) -> dict:
    if kind not in CONSENT_KINDS:
        raise not_found()
    repo.withdraw_consent(uid, kind)
    return get_consents(uid)


# ── 점검 ─────────────────────────────────────────────────

def _beat() -> dict:
    return repo.beat_state(S().review_timeout_s + 120)


def _poll_after(age_s: int) -> int:
    return 3 if age_s < 30 else 5 if age_s < 120 else 10


def _job_view(uid: int, j: dict, *, items: bool, beat: dict | None = None) -> dict:
    beat = beat or _beat()
    sm = j["summary"] or {}
    st = j["status"]
    out = {
        "id": j["id"], "resume_id": j["resume_id"], "version_id": j["version_id"], "version_seq": j["version_seq"],
        "status": st, "mode": j["mode"], "error_code": j["error_code"],
        "ahead": repo.ahead(j["id"]) if st == "queued" else None,
        "step": sm.get("step") if st == "running" else None,
        "sections_done": sm.get("sections_done") if st in ("running", "done") else None,
        "sections_total": sm.get("sections_total") if st in ("running", "done") else None,
        "model_ok": beat["model_ok"], "waiting_model": st == "queued" and not beat["model_ok"],
        "poll_after_s": None if st in TERMINAL else _poll_after(int(j["age_s"])),
        "stale": bool(j["stale"]), "partial": bool(sm.get("partial")) if st == "done" else False,
        "narrowed": bool(sm.get("narrowed", j["prompt_ver"] == prompts.PROMPT_VER_NARROWED)),
        "contains_instructions": bool(sm.get("contains_instructions")) if st == "done" else False,
        "style": sm.get("style") if st == "done" else None,          # AI 문체 지표(숫자만)
        "created_at": j["created_at"], "started_at": j["started_at"], "finished_at": j["finished_at"],
    }
    if items and st == "done":
        rows = repo.shown_items(uid, j["id"])
        out["items"] = [{
            "id": r["id"], "section": r["section"], "rubric_item": r["rubric_item"], "kind": r["kind"],
            "severity": r["severity"], "span_start": r["span_start"], "span_end": r["span_end"], "quote": r["quote"],
            "suggestion": r["suggestion"], "reason": r["reason"], "rank_shown": r["rank_shown"],
            "shown_at": r["shown_at"],
            "reaction": {"action": r["r_action"], "reason_code": r["r_reason"], "at": r["r_at"]} if r["r_action"] else None,
        } for r in rows]
        out["counts"] = {sev: sum(1 for r in rows if r["severity"] == sev) for sev in ("high", "medium", "low")}
        thumb = repo.job_reaction(uid, j["id"])
        out["thumb"] = thumb["action"] if thumb else None
    return out


def _quota_view(uid: int) -> dict:
    q = repo.quota(uid)
    limit = S().review_daily_limit
    return {"limit": limit, "used": q["used"], "left": max(0, limit - q["used"]),
            "retry_after_s": q["retry_after_s"] if q["used"] >= limit else 0}


def get_review(uid: int, jid: int) -> dict:
    j = repo.job(uid, jid)
    if not j:
        raise not_found()
    return {"job": _job_view(uid, j, items=True)}


def list_reviews(uid: int, rid: int) -> dict:
    if not repo.resume(uid, rid):
        raise not_found()
    beat = _beat()
    s = S()
    ready = s.review_provider == "ollama" and s.review_key_ok and beat["fresh"]
    return {"jobs": [_job_view(uid, j, items=False, beat=beat) for j in repo.jobs_for_resume(uid, rid)],
            "quota": _quota_view(uid), "ready": ready, "model_ok": beat["model_ok"],
            "review_mode": "narrowed" if narrowed() else "full"}


SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def latest_findings(uid: int, rid: int, limit: int = 3) -> dict | None:
    """홈 플랜(mypage.plan) ① — 그 이력서의 가장 최근 끝난 점검에서 화면에 보인 항목 중 아직 반응하지 않은 것(심한 것부터).
    끝난 점검이 없으면 None."""
    j = next((x for x in repo.jobs_for_resume(uid, rid, limit=5) if x["status"] == "done"), None)
    if not j:
        return None
    v = repo.latest_version(uid, rid) or {}

    def still_there(r: dict) -> bool:                                  # 앞 판 점검이면 지금 글에 남은 문장만(이력서 화면 검토 메모와 같은 수)
        first = next((ln.strip() for ln in (r["quote"] or "").split("\n") if ln.strip()), "")
        return j.get("version_id") == v.get("id") or first in (v.get(f"sec_{r['section']}") or "")

    rows = [r for r in repo.shown_items(uid, j["id"]) if r["suggestion"] and not r["r_action"] and still_there(r)]
    rows.sort(key=lambda r: (SEVERITY_ORDER.get(r["severity"], 3), r["rank_shown"] or 0))
    return {"job_id": j["id"], "finished_at": j["finished_at"], "open": len(rows),
            "items": [{"id": r["id"], "kind": r["kind"], "section": r["section"], "severity": r["severity"], "quote": r["quote"],
                       "suggestion": r["suggestion"], "reason": r["reason"]} for r in rows[:limit]]}


def request_review(uid: int, version_id: int) -> tuple[int, dict]:
    """(상태 코드, 답). 새 줄이면 202, 있던 줄(돌고 있는 것·같은 입력)이면 200 — 횟수를 쓰지 않는다."""
    s = S()
    beat = _beat()
    if s.review_provider != "ollama" or not s.review_key_ok or not beat["fresh"]:
        raise fail(503, "not_ready", "AI 점검을 지금은 쓸 수 없어요. 잠시 뒤에 다시 해 주세요.")
    v = repo.version_for_review(uid, version_id)
    if not v:
        raise not_found()
    if not repo.consent_active(uid, "resume_notice"):
        raise fail(403, "consent_required", "AI 점검 안내를 먼저 확인해 주세요.", kind="resume_notice",
                   current_version=CONSENT_TEXT["resume_notice"][0])
    pv = prompts.prompt_ver(narrowed())
    sha = checks.keyed_hash(s.review_hmac_key, *(v[f"sec_{k}"] for k in SECTIONS), pv, prompts.RUBRIC_VER)

    def existing(reused: bool) -> tuple[int, dict] | None:
        hit = repo.reusable_job(uid, sha, pv) or repo.same_key_job(uid, version_id, pv) or repo.active_job(uid)
        if not hit:
            return None
        return 200, {"job": _job_view(uid, repo.job(uid, hit["id"]), items=True, beat=beat), "reused": reused}

    found = existing(True)
    if found:
        return found
    snap = repo.pref_snapshot(uid)
    jid = repo.insert_job(uid, version_id, input_sha=sha, prompt_ver=pv, rubric_ver=prompts.RUBRIC_VER,
                          validator_ver=prompts.VALIDATOR_VER, model=s.review_model, limit=s.review_daily_limit,
                          role_group=snap["role_group"], career_bucket=snap["career_bucket"])
    if jid is None:
        found = existing(True)                                      # 다른 탭이 먼저 넣었다 — 그 줄을 준다
        if found:
            return found
        q = repo.quota(uid)
        raise fail(429, "rate_limited", f"AI 점검은 24시간에 {s.review_daily_limit}번까지 할 수 있어요.",
                   headers={"Retry-After": str(q["retry_after_s"])}, retry_after_s=q["retry_after_s"])
    return 202, {"job": _job_view(uid, repo.job(uid, jid), items=False, beat=beat), "reused": False}


def cancel_review(uid: int, jid: int) -> dict:
    j = repo.job(uid, jid)
    if not j:
        raise not_found()
    if not repo.cancel(uid, jid) and j["status"] != "cancelled":
        raise fail(409, "conflict", "이미 시작했거나 끝난 점검은 취소할 수 없어요.", job_status=repo.job(uid, jid)["status"])
    return {"job": _job_view(uid, repo.job(uid, jid), items=False)}


def mark_shown(uid: int, ids: list[int]) -> dict:
    out = repo.mark_shown(uid, sorted(set(ids)))
    if not out["mine"]:
        raise not_found()
    return {"ok": True, "updated": out["updated"]}


def react(uid: int, b: ReactionIn) -> dict:
    item_action = b.action in ("accepted", "edited", "rejected")
    if item_action != (b.item_id is not None) or (not item_action and b.job_id is None):
        raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
    if b.reason_code and b.action != "rejected":
        raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
    if item_action:
        it = repo.showable_item(uid, b.item_id)
        if not it or (b.job_id is not None and b.job_id != it["job_id"]):
            raise not_found()
        if b.action == "edited" and it["kind"] != "rewrite":
            raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
        job_id = it["job_id"]
    else:
        j = repo.job(uid, b.job_id)
        if not j or j["status"] != "done":
            raise not_found()
        job_id = j["id"]
    recorded = repo.add_reaction(uid, job_id=job_id, item_id=b.item_id if item_action else None, action=b.action,
                                 reason_code=b.reason_code, event_key=b.event_key)
    return {"ok": True, "recorded": recorded}


# ── 답변 기반 고쳐 쓰기(compose) ───────────────────────────────────────────────

COMPOSE_DAILY = 60          # 24시간에 회원마다(한 점검의 카드는 12장까지 — 다섯 번을 다시 써도 남는다)
ANSWER_MAX = 200


def _compose_view(c: dict) -> dict:
    st = c["status"]
    return {"id": c["id"], "item_id": c["item_id"], "status": st, "sentence": c["sentence"],
            "dropped": st == "done" and not c["sentence"], "error_code": c["error_code"], "outcome": c["outcome"],
            "reason": c["drop_reason"],                                 # 코드만(글 없음) — 화면이 왜 못 만들었는지 알려 준다
            "poll_after_s": None if st in ("done", "failed") else 2 if c["age_s"] < 30 else 5}


def request_compose(uid: int, item_id: int, b: ComposeIn) -> tuple[int, dict]:
    """사실 확인 카드에 적은 답 → 다시 쓰기 줄. 새 줄이면 202, 같은 답으로 있던 줄이면 200.
    모델에는 원문과 물음·답만 간다(워커가 부른다). 물음은 회원이 보낸 글이 아니라 우리가 저장한 카드에서 읽는다."""
    s = S()
    if s.review_provider != "ollama" or not s.review_key_ok or not _beat()["fresh"]:
        raise fail(503, "not_ready", "AI 문장 만들기를 지금은 쓸 수 없어요. 답은 괄호로 넣어 반영할 수 있어요.")
    it = repo.composable_item(uid, item_id)
    if not it:
        raise not_found()
    if not repo.consent_active(uid, "resume_notice"):
        raise fail(403, "consent_required", "AI 점검 안내를 먼저 확인해 주세요.", kind="resume_notice",
                   current_version=CONSENT_TEXT["resume_notice"][0])
    questions = [q.strip() for q in (it["suggestion"] or "").split("\n") if q.strip()]
    answers = [" ".join(unicodedata.normalize("NFC", a).replace("\x00", "").split()) for a in b.answers]
    if len(answers) != len(questions) or not all(answers):
        raise fail(400, "bad_request", "물음마다 답을 적어 주세요.")
    if any(len(a) > ANSWER_MAX for a in answers):
        raise fail(400, "too_long", f"답은 {ANSWER_MAX}자까지 적을 수 있어요.")
    if checks.has_rrn(*answers):
        raise fail(400, "rrn", checks.RRN_MESSAGE)
    if any(checks.has_link_or_pii(a) for a in answers):
        raise fail(400, "bad_request", "답에는 링크나 연락처를 적지 않아요.")
    qa = [{"q": q, "a": a} for q, a in zip(questions, answers)]
    sha = checks.keyed_hash(s.review_hmac_key, str(item_id), *answers)
    hit = repo.compose_by_key(uid, sha, prompts.COMPOSE_VER)
    if hit:
        return 200, {"compose": _compose_view(hit)}
    cid = repo.insert_compose(uid, item_id, qa=qa, qa_sha=sha, prompt_ver=prompts.COMPOSE_VER, limit=COMPOSE_DAILY)
    if cid is None:
        hit = repo.compose_by_key(uid, sha, prompts.COMPOSE_VER)  # 다른 탭이 먼저 넣었다
        if hit:
            return 200, {"compose": _compose_view(hit)}
        raise fail(429, "rate_limited", f"AI 문장 만들기는 24시간에 {COMPOSE_DAILY}번까지 할 수 있어요.")
    return 202, {"compose": _compose_view(repo.compose(uid, cid))}


def get_compose(uid: int, cid: int) -> dict:
    c = repo.compose(uid, cid)
    if not c:
        raise not_found()
    return {"compose": _compose_view(c)}


def compose_outcome(uid: int, cid: int, b: ComposeOutcomeIn) -> dict:
    if not repo.set_compose_outcome(uid, cid, b.outcome):
        raise not_found()
    return {"ok": True}


# ── 지원서 문항 답 초안(042) — 홈 플랜 '지원 준비'와 자동 지원이 쓴다 ─────────────

DRAFT_DAILY = 40


def _draft_view(d: dict) -> dict:
    st = d["status"]
    return {"id": d["id"], "job_key": d["job_key"], "question": d["question"], "limit": d["limit_chars"], "status": st,
            "answer": d["answer"], "dropped": st == "done" and not d["answer"], "reason": d["drop_reason"],
            "error_code": d["error_code"], "poll_after_s": None if st in ("done", "failed") else 2 if d["age_s"] < 30 else 5}


def request_draft(uid: int, b: AnswerDraftIn) -> tuple[int, dict]:
    """문항 하나 → 초안 줄. 새 줄이면 202, 같은 문항으로 있던 줄이면 200. 모델은 워커가 부른다."""
    s = S()
    if s.review_provider != "ollama" or not s.review_key_ok or not _beat()["fresh"]:
        raise fail(503, "not_ready", "AI 초안을 지금은 만들 수 없어요. 잠시 뒤에 다시 해 주세요.")
    if not repo.consent_active(uid, "resume_notice"):
        raise fail(403, "consent_required", "AI 점검 안내를 먼저 확인해 주세요.", kind="resume_notice",
                   current_version=CONSENT_TEXT["resume_notice"][0])
    site, _, pid = b.job_key.partition("-")
    post = repo.posting_brief(site, pid)
    if not post:
        raise not_found()
    q = draft.norm_question(b.question)
    if checks.has_link_or_pii(q) or checks.has_rrn(q):
        raise fail(400, "bad_request", "문항에는 링크나 연락처를 넣지 않아요.")
    sha = checks.keyed_hash(s.review_hmac_key, b.job_key, q)
    hit = repo.answer_draft_by_key(uid, b.job_key, sha, draft.DRAFT_VER)
    if hit and hit["status"] != "failed":
        return 200, {"draft": _draft_view(hit)}
    did = repo.insert_answer_draft(uid, {"job_key": b.job_key, "question": q, "sha": sha, "limit": draft.limit_of(q, b.limit),
                                  "posting": dict(post), "prompt_ver": draft.DRAFT_VER}, limit=DRAFT_DAILY)
    if did is None:
        raise fail(429, "rate_limited", f"AI 초안은 24시간에 {DRAFT_DAILY}번까지 만들 수 있어요.")
    return 202, {"draft": _draft_view(repo.answer_draft(uid, did))}


def get_answer_draft(uid: int, did: int) -> dict:
    d = repo.answer_draft(uid, did)
    if not d:
        raise not_found()
    return {"draft": _draft_view(d)}


# ── AI 글 검사(따로 누르는 점검 — 횟수를 쓰지 않고 모델을 부르지 않는다) ─────────────

def ai_check_resume(uid: int, rid: int) -> dict:
    """그 이력서의 가장 최근 판을 검사한다. 결과는 저장하지 않는다."""
    if not repo.resume(uid, rid):
        raise not_found()
    latest = repo.latest_version(uid, rid)
    if not latest:
        raise fail(400, "empty", "아직 저장한 글이 없어요. 먼저 글을 저장해 주세요.")
    out = aicheck.check({k: latest[f"sec_{k}"] or "" for k in SECTIONS})
    return {"check": {**out, "version_id": latest["id"], "version_seq": latest["seq"]}}


def ai_check_text(b: AiCheckTextIn) -> dict:
    """저장하지 않은 폼의 글을 검사한다. **어디에도 남기지 않는다** — DB·파일·로그 모두."""
    secs = {k: checks.clean(getattr(b.sections, k)) for k in SECTIONS}
    if checks.total_chars(secs) > S().review_body_max:
        raise fail(400, "too_long", f"글이 너무 깁니다. 다섯 칸을 합쳐 {S().review_body_max:,}자까지 검사할 수 있어요.")
    if not any(secs[k].strip() for k in aicheck.SECTIONS_READ):
        raise fail(400, "empty", "소개·경력·프로젝트 가운데 하나는 적어 주세요.")
    return {"check": aicheck.check(secs)}


def read_file(uid: int, b: FileReadIn) -> dict:
    """이력서 파일에서 글만 꺼낸다(시안 v9). 파일·글은 어디에도 남기지 않는다 — 로그에는 형식·크기·걸린 시간만."""
    try:
        data = base64.b64decode(b.data, validate=True)
    except (binascii.Error, ValueError) as e:
        raise fail(400, "bad_request", "파일을 읽지 못했어요. 다시 올려 주세요.") from e
    t0 = time.perf_counter()
    try:
        got = fileimport.extract(data, b.name)
    except fileimport.ImportFailed as e:
        print(f"[file-read] user={uid} size={len(data)} fail={e.code}", file=sys.stderr, flush=True)
        raise fail(413 if e.code == "too_big" else 400, e.code, e.message) from e
    print(f"[file-read] user={uid} kind={got.kind} size={len(data)} pages={got.pages} ocr={got.ocr} "
          f"ms={int((time.perf_counter() - t0) * 1000)}", file=sys.stderr, flush=True)
    return {"kind": got.kind, "text": got.text, "pages": got.pages, "ocr": got.ocr, "lines": got.text.count("\n") + 1,
            "notes": got.notes}
