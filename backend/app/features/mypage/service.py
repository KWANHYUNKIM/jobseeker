"""내 정보 규칙 — 이력서·지원 기록(단계 이력)·관심 분야. 남의 id 는 없는 id 와 같은 답(404)."""
from __future__ import annotations

import datetime as dt
import re

import psycopg

from app.core.exceptions import BadRequest, NotFound
from app.features.mypage import repository as repo
from app.features.mypage import stages
from app.features.mypage.schemas import ApplicationIn, ApplicationPatch, PreferencesIn, ResumeIn


def _url(v: str | None) -> str | None:
    """링크는 http(s) 만 받는다 — 화면이 href 로 그대로 쓰므로 javascript: 같은 것을 막는다."""
    v = (v or "").strip()
    if not v:
        return None
    if not re.match(r"^https?://", v, re.I):
        raise BadRequest("링크는 http:// 또는 https:// 로 시작해야 합니다")
    return v


def _txt(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


# ── 이력서 ───────────────────────────────────────────────

def add_resume(uid: int, b: ResumeIn) -> dict:
    return repo.create_resume(uid, b.title.strip(), _url(b.url), _txt(b.note))


def edit_resume(uid: int, rid: int, b: ResumeIn) -> dict:
    r = repo.update_resume(uid, rid, b.title.strip(), _url(b.url), _txt(b.note))
    if not r:
        raise NotFound("이력서를 찾을 수 없습니다")
    return r


def remove_resume(uid: int, rid: int) -> None:
    if not repo.delete_resume(uid, rid):
        raise NotFound("이력서를 찾을 수 없습니다")


def owned_resume(uid: int, rid: int) -> None:
    """내 이력서인지 — 남의 id 는 없는 id 와 같은 답(404). 다른 기능(resume_review)이 쓰는 공개 이름."""
    if not repo.resume_owned(uid, rid):
        raise NotFound("이력서를 찾을 수 없습니다")


def _check_resume(uid: int, rid: int | None) -> None:
    if rid is not None and not repo.resume_owned(uid, rid):
        raise NotFound("이력서를 찾을 수 없습니다")   # 남의 id 는 없는 id 와 같은 답(owned_resume 과 같다)


# ── 지원 기록 ─────────────────────────────────────────────

def add_application(uid: int, b: ApplicationIn) -> dict:
    _check_resume(uid, b.resume_id)
    ref_id = _txt(b.ref_id) if b.ref_kind != "manual" else None
    if ref_id and repo.application_by_ref(uid, b.ref_kind, ref_id):
        raise BadRequest("이미 내 지원 기록에 있습니다")
    d = {
        "ref_kind": b.ref_kind, "ref_id": ref_id, "title": b.title.strip(), "company": _txt(b.company),
        "url": _url(b.url), "resume_id": b.resume_id, "stage": b.stage,
        "reached": stages.next_reached("applied", b.stage), "note": _txt(b.note),
    }
    d["applied_on"] = b.applied_on or dt.date.today()
    try:
        return repo.create_application(uid, d)
    except psycopg.errors.UniqueViolation as e:
        raise BadRequest("이미 내 지원 기록에 있습니다") from e


def edit_application(uid: int, aid: int, b: ApplicationPatch) -> dict:
    cur = repo.application(uid, aid)
    if not cur:
        raise NotFound("지원 기록을 찾을 수 없습니다")
    f: dict = {}
    if b.title is not None:
        f["title"] = b.title.strip()
    if b.company is not None:
        f["company"] = _txt(b.company)
    if b.url is not None:
        f["url"] = _url(b.url)
    if b.note is not None:
        f["note"] = _txt(b.note)
    if b.applied_on is not None:
        f["applied_on"] = b.applied_on
    if b.clear_resume:
        f["resume_id"] = None
    elif b.resume_id is not None:
        _check_resume(uid, b.resume_id)
        f["resume_id"] = b.resume_id
    event = None
    if b.stage is not None and b.stage != cur["stage"]:
        f["stage"] = b.stage
        f["reached"] = stages.next_reached(cur["reached"], b.stage)
        event = {"stage": b.stage, "on_date": b.stage_on, "note": _txt(b.stage_note)}
    if not f:
        return cur
    return repo.update_application(uid, aid, f, event)


def remove_application(uid: int, aid: int) -> None:
    if not repo.delete_application(uid, aid):
        raise NotFound("지원 기록을 찾을 수 없습니다")


def my_page(uid: int) -> dict:
    """내 정보 한 장 — 지원 기록(단계 이력 포함)·이력서·집계."""
    apps = repo.applications(uid)
    res = repo.resumes(uid)
    evs: dict[int, list[dict]] = {}
    for e in repo.events(uid):
        evs.setdefault(e["application_id"], []).append(
            {"stage": e["stage"], "on_date": e["on_date"], "note": e["note"]})
    for a in apps:
        a["events"] = evs.get(a["id"], [])
    return {"applications": apps, "resumes": res, "summary": stages.summary(apps, res),
            "labels": stages.LABELS}


# ── 관심 분야(025) — 공고 화면들이 처음 필터로 쓴다 ─────────────────

PREF_ROLES = ("AI/ML", "백엔드", "프론트엔드", "DevOps/인프라", "데이터", "모바일", "펌웨어/임베디드",
              "풀스택", "보안", "QA", "게임")
PREF_CAREERS = ("신입/무관", "1-2년", "3-4년", "5-7년", "8년+")
PREF_REGIONS = ("서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종", "강원", "충북", "충남",
                "전북", "전남", "경북", "경남", "제주", "해외·원격")
PREF_SIZES = ("대기업", "중견기업", "중소기업")
_STACK = re.compile(r"^[\w.+#/ -]{1,40}$")
EMPTY_PREF = {"roles": [], "careers": [], "regions": [], "sizes": [], "stacks": [], "apply_default": True, "updated_at": None}


def _pick(values: list[str], allowed: tuple[str, ...]) -> list[str]:
    """허용 목록에 있는 것만, 순서는 허용 목록 순서, 겹침 없이."""
    got = {v.strip() for v in values if isinstance(v, str)}
    return [a for a in allowed if a in got]


def clean_preferences(b: PreferencesIn) -> dict:
    stacks = []
    for s in b.stacks:
        s = (s or "").strip()
        if s and _STACK.match(s) and s.lower() not in {x.lower() for x in stacks}:
            stacks.append(s)
    return {"roles": _pick(b.roles, PREF_ROLES), "careers": _pick(b.careers, PREF_CAREERS),
            "regions": _pick(b.regions, PREF_REGIONS), "sizes": _pick(b.sizes, PREF_SIZES),
            "stacks": stacks[:20], "apply_default": bool(b.apply_default)}


def preferences(uid: int) -> dict:
    return repo.preferences(uid) or dict(EMPTY_PREF)


def save_preferences(uid: int, b: PreferencesIn) -> dict:
    return repo.save_preferences(uid, clean_preferences(b))
