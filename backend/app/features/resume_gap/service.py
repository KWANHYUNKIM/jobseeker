"""빈칸 화면 — 고른 공고(또는 직무) 하나와 가장 새 이력서 판을 줄마다 견주고, 배울 것·근거가 될 프로젝트를 붙이고,
회원이 단 표시(할 것·하는 중·끝냄·안 함)를 돌려준다. 요청 안에서는 모델을 부르지 않는다(코드만).

흐름(공고): 문지기 → 이력서 주인 확인 → 가장 새 판(다섯 칸) → 프로필(resume_fit.service.build_profile — 카드와 같은 판정)
→ 공고(키) → 엔진 자료(guide·roles·강의·책) → compute.build_view → **기술로 넓히기**(모든 회사 guide·비슷한 줄 풀이·공식 문서,
content.stack_items) → AI 초안(T-C) 대기열에 줄 묶음 넣기·다 된 초안 고르기(ideas.pick) → 목표 upsert(상한 TARGETS_MAX)
→ 기록(한 트랜잭션: shown 은 같은 판이면 15분에 한 번, line_flip 은 improve 동의가 있을 때만, no_material) → 응답.

직무: 직군 × 경력의 기술 건수(+비율) — ○ 기술마다 배울 것·근거가 될 프로젝트(틀)·표시를 붙여 공고 화면과 같은 옆 카드를
연다. 기본 경력 구간 = 프로필의 경력(없으면 관심 분야).

규칙: 점수·합격 낱말 없음, 비율은 직무 화면의 숫자에만. 이력서 글은 로그·기록·예외 문구에 싣지 않는다(증명 줄은 응답에만).
"""
from __future__ import annotations

import functools
import re
import sys
import threading
import time
import unicodedata
from collections import deque
from datetime import date

import psycopg

from ai_check_learn import cases as learn_cases
from ai_check_learn import score as learn_score
from ai_check_learn.learning import kind_of, model_version
from ai_check_learn.model import rule_type
from app.core import config
from app.features.mypage import repository as mypage_repo
from app.features.careers import service as careers_service
from app.features.resume_fit import repository as fit_repo
from app.features.resume_fit import service as fit_service
from app.features.resume_fit import techcanon
from app.features.resume_gap import compute, content, ideas, line_ai, line_guide, screen, templates
from app.features.resume_gap import repository as repo
from app.features.resume_review.service import CONSENT_TEXT, fail, not_found

SHOWN_TTL_S = 15 * 60
MARKS_MAX = 100
RETENTION_DAYS = 365
TARGETS_MAX = 200                  # 회원 한 명의 목표 — 넘으면 표시 없는 오래된 것부터 지운다
TARGET_STALE_DAYS = 180            # 표시 없이 이만큼 안 본 목표는 cleanup 이 지운다
IDEA_KEEP_DAYS = 90                # 아무도 안 찾은 AI 초안 줄
ROLE_TTL_S = 3600
LEARN_MAX = 5                      # 줄 하나의 배울 것(공고에 묶인 것 + 기술로 넓힌 것)
EVENTS_PER_MIN = 30                # POST /events — 회원마다 1분에
SECTIONS = ("intro", "career", "project", "skill", "edu")
ROLES = ("AI/ML", "백엔드", "프론트엔드", "DevOps/인프라", "데이터", "모바일", "펌웨어/임베디드", "풀스택", "보안", "QA", "게임")
CAREERS = ("신입/무관", "1-2년", "3-4년", "5-7년", "8년+")


def _log(event: str, **kv) -> None:                                  # noqa: ANN003
    """숫자·코드만 찍는다 — 이력서 글·증거 주소·메모는 절대 넘기지 않는다."""
    print(f"[resume-gap] {event} " + " ".join(f"{k}={v}" for k, v in kv.items()), file=sys.stderr, flush=True)


def _sections(v: dict) -> dict[str, str]:
    return {k: v.get(f"sec_{k}") or "" for k in SECTIONS}


def _profile(uid: int, v: dict) -> tuple[dict, dict, dict | None]:
    secs = _sections(v)
    prefs = mypage_repo.preferences(uid)
    p = fit_service.build_profile(secs, prefs, fit_repo.stack_vocab())
    return p, secs, prefs


def _resume(uid: int, rid: int) -> dict | None:
    if not repo.resume_owned(uid, rid):
        raise not_found()
    return fit_repo.latest_version(uid, rid)


_REQ_HINT = re.compile(r"경험|경력|실무|능력|능숙|이해|지식|개발|설계|운영|구축|\d+\s*년|experience|proficien|knowledge|"
                       r"understanding|familiar|skills?\b|ability|\d+\+?\s*years?", re.I)


def _line_type(text: str, section: str, has_tech: bool) -> str:
    """줄을 분류기가 soft·info 로 내리면 점수 분모에서 빠진다(자격요건·우대 모두) — 기술이나 경험·능력·지식·이해·연차를
    묻는 줄은 늘 hard(분류기 soft F1 이 낮아 요건이 조용히 빠지지 않게), 요건 낱말이 없는 줄은 규칙 기준선도 같은 답일
    때만 내린다. 법적 고지·근무지·제목 줄(NOT_REQUIREMENT)은 info."""
    if screen.NOT_REQUIREMENT.search(text):
        return "info"
    k = kind_of(text, section, has_tech)
    if k == "hard" or has_tech or _REQ_HINT.search(text):
        return "hard"
    return k if rule_type(text, has_tech) == k else "hard"


def _improve_ver() -> str:
    return CONSENT_TEXT["improve"][0]


# ── 공고 ────────────────────────────────────────────────

def _names(row: dict) -> list[str]:
    return [n for n in [row.get("company_name") or "", row.get("company_norm") or "",
                        *repo.company_aliases(row["company_id"])] if n]


def _docs(row: dict, names: list[str]) -> dict:
    key = f"{row['site']}-{row['pid']}"
    guide = content.guide_posting(content.load_doc("guide/index.json"),
                                  lambda slug: content.load_doc(f"guide/companies/{slug}.json") if slug else None,
                                  names, row.get("url") or "")
    role = content.role_item(content.load_doc("roles/index.json"),
                             lambda rid: content.load_doc(f"roles/items/{rid}.json"), key)
    return {"guide": guide, "role": role, "lectures": content.load_doc("lectures/index.json"),
            "books": content.load_doc("book/index.json")}


def _posting(row: dict) -> dict:
    key = f"{row['site']}-{row['pid']}"
    open_ = row.get("status") in (None, "active") and (row.get("dday") is None or row["dday"] >= 0)
    return {"key": key, "path": f"/jobs/{key}", "title": row["title"], "company": row["company_name"],
            "company_id": row.get("company_id"),
            "company_slug": row["company_slug"], "deadline": str(row["deadline"]) if row.get("deadline") else None,
            "open": open_, "url_ok": bool(row.get("url"))}


def widen(lines: list[dict], *, guide_idx: dict | None = None, role_idx: dict | None = None) -> None:
    """○ 줄의 배울 것을 빠진 기술로 넓힌다 — 이 공고에 묶인 자료 뒤에 모든 회사의 guide·비슷한 줄 풀이·공식 문서.
    자리는 LEARN_MAX 까지. 그래도 없으면 no_material(엔진 대기열 후보)."""
    gi = guide_idx if guide_idx is not None else content.guide_index()
    ri = role_idx if role_idx is not None else content.role_index()
    for it in lines:
        if it["status"] != "missing":
            continue
        room = LEARN_MAX - len(it["learn"])
        if room > 0 and it["stacks_missing"]:
            it["learn"] = it["learn"] + content.stack_items(it["stacks_missing"], exclude={x["ref"] for x in it["learn"]},
                                                            limit=room, guide_idx=gi, role_idx=ri)
        it["no_material"] = not it["learn"]


def _ideas(uid: int, row: dict, body: dict, p: dict, names: list[str]) -> dict:
    """AI 초안 — 공고 줄 묶음을 대기열에 넣고(같은 묶음은 한 번), 다 된 것이면 이 회원에게 맞는 것 ≤3 을 고른다."""
    if config.settings.review_provider != "ollama" or not body["lines"]:
        return {"status": "off", "label": ideas.LABEL, "items": []}
    roles = list(row.get("roles") or []) or list(p.get("roles") or [])
    group = roles[0] if roles else None
    set_hash, lines = ideas.line_set(body["lines"], group)
    try:
        r = repo.idea_want(set_hash, f"{row['site']}-{row['pid']}", group, lines, list(row.get("stacks") or []),
                           names[:20], ideas.PROMPT_VER)
    except Exception as e:                                              # noqa: BLE001 — 030 전이거나 DB 가 바쁘다: 틀만 보인다
        _log("ideas_off", why=type(e).__name__)
        return {"status": "off", "label": ideas.LABEL, "items": []}
    open_h = {it["hash"] for it in body["lines"] if it["status"] != "met"}
    miss_h = {it["hash"] for it in body["lines"] if it["status"] == "missing"}
    items = ideas.pick({**(r or {}), "set_hash": set_hash}, lines=lines, open_hashes=open_h, missing_hashes=miss_h,
                       have_keys=techcanon.have_keys(p.get("stacks") or []))
    grades = repo.idea_grades(uid, [i["id"] for i in items])
    for i in items:
        g = grades.get(i["id"])
        i["grade"] = {"verdict": g["verdict"], "reason": g["reason"]} if g else None
    return {"status": (r or {}).get("status") or "queued", "label": ideas.LABEL, "items": items}


def _line_ai(uid: int, row: dict, lines: list[dict], p: dict, names: list[str]) -> dict:
    """줄 길잡이 AI 초안 — 공고 줄 묶음을 대기열에 넣고(같은 묶음은 한 번), 다 된 것이면 줄마다 guide.ai 에 붙인다.
    입력은 공고 줄뿐(이력서 글·회원 답은 모델로 가지 않는다). 못 하면 틀(코드)만 보인다."""
    if config.settings.review_provider != "ollama" or not lines:
        return {"status": "off", "label": line_ai.LABEL}
    roles = list(row.get("roles") or []) or list(p.get("roles") or [])
    group = roles[0] if roles else None
    set_hash, sent = line_ai.line_set(lines, group)
    try:
        r = repo.idea_want(set_hash, f"{row['site']}-{row['pid']}", group, sent, list(row.get("stacks") or []),
                           names[:20], line_ai.PROMPT_VER)
    except Exception as e:                                              # noqa: BLE001 — 030 전이거나 DB 가 바쁘다
        _log("line_ai_off", why=type(e).__name__)
        return {"status": "off", "label": line_ai.LABEL}
    got = line_ai.by_hash({**(r or {}), "set_hash": set_hash}, sent)
    grades = repo.idea_grades(uid, [g["id"] for g in got.values()]) if got else {}
    for it in lines:
        g = got.get(it["hash"])
        if g and it.get("guide") and (it["status"] != "met" or it.get("evidence_only")):
            gr = grades.get(g["id"])
            it["guide"]["ai"] = {**g, "grade": {"verdict": gr["verdict"], "reason": gr["reason"]} if gr else None}
    return {"status": (r or {}).get("status") or "queued", "label": line_ai.LABEL}


def _market(row: dict, p: dict, prefs: dict | None) -> dict | None:
    """회원 직군(관심 분야 → 이력서 → 공고) × 경력 구간의 직무 숫자 — 빈칸 무리 안의 순서. 못 세면 None(공고 순서)."""
    role = role_default(p, prefs) or next((r for r in row.get("roles") or [] if r in ROLES), None)
    career = my_career(p, prefs) or "신입/무관"
    if not role:
        return None
    try:
        return {**_role_counts(role, career), "role": role, "career": career}
    except Exception as e:                                              # noqa: BLE001 — 순서만 잃는다
        _log("market_off", why=type(e).__name__)
        return None


def evaluate(row: dict, p: dict, secs: dict, prefs: dict | None, names: list[str]) -> dict:
    """공고 한 건 + 프로필 → 화면 몸통(줄·조건·길잡이·판정·면접 질문). DB 에 쓰지 않는다 — 판정 검증셋도 이 함수를 부른다."""
    body = compute.build_view(row, p, secs, _docs(row, names), market=_market(row, p, prefs), kind_of=_line_type)
    widen(body["lines"])
    for it in body["lines"]:
        it["gist"] = screen.gist(it["text"])
    line_guide.attach(body["lines"], body["projects"], p, secs)
    for it in body["lines"]:
        it["blocked"] = screen.blocked(it)
        it["strength"] = screen.strength(it)
        if it["blocked"] and it.get("guide"):
            it["guide"]["study"] = {"soft": False, "steps": screen.learning_path(it)}
    for c in body["conditions"]:
        c["unverified"] = c["kind"] == "years" and c["status"] == "met" and bool(screen.years_domain(c["text"]))
    st = learn_cases.load_strictness()
    strict = learn_cases.rate(st, row.get("company_name"), None) if st else None
    body["verdict"] = screen.judge(body, row, p, score_fn=learn_score.score, strict=strict, model=model_version())
    body["interview"] = screen.interview(body, body["verdict"])
    return body


NO_DOCS = {"guide": None, "role": None, "lectures": None, "books": None}


@functools.lru_cache(maxsize=200_000)
def _line_type_cached(text: str, section: str, has_tech: bool) -> str:
    return _line_type(text, section, has_tech)


def judge_fast(row: dict, p: dict, secs: dict) -> dict:
    """판정만(등급·점수·이유·빈칸) — 모든 공고 판정(verdicts)이 부른다. evaluate 와 같은 build_view·judge 를 쓰되, 판정에
    쓰이지 않는 상세 화면용 자료(가이드·직무 풀이·강의·책 → 배울 것, 시장 순서, line_guide, 면접 질문)와 회사 별칭 DB 조회를 뺀다.
    judge 는 줄의 상태·종류·근거 강도와 점수 함수만 본다 — 같은지는 test_judge_fast_matches_evaluate 가 지킨다."""
    body = compute.build_view(row, p, secs, NO_DOCS, market=None, kind_of=_line_type_cached)
    st = learn_cases.load_strictness()
    strict = learn_cases.rate(st, row.get("company_name"), None) if st else None
    vd = screen.judge(body, row, p, score_fn=learn_score.score, strict=strict, model=model_version())
    return {"band": vd["band"], "score": vd.get("score"), "reason": next((r["code"] for r in vd["reasons"]), None),
            "gaps": [{"hash": it["hash"], "tier": it["tier"],
                      "stacks": it["stacks_missing"] if it["status"] == "missing" else it["stacks_met"]}
                     for it in body["lines"] if it.get("tier") in GAP_TIERS]}


def view(uid: int, rid: int, target: str) -> dict:
    v = _resume(uid, rid)
    key = target.split(":", 1)[1]
    site, _, pid = key.partition("-")
    row = repo.job_by_key(site, pid)
    base = {"target_id": None, "kind": "job", "resume_id": rid, "version": None, "compared": compute.COMPARED,
            "gap_ver": compute.GAP_VER, "posting": None, "status": "no_version", "base_status": None, "cold": [],
            "gaps": [], "gaps_top": compute.GAPS_TOP, "gaps_more": 0, "market": None,
            "lines": [], "conditions": [], "projects": [], "ideas": {"status": "off", "label": ideas.LABEL, "items": []},
            "line_ai": {"status": "off", "label": line_ai.LABEL}, "chip_only": [], "stacks_met": [], "counts": {}, "marks": [],
            "verdict": None, "interview": [], "peers": None, "application": _application(repo.application_for(uid, key))}
    if not row:
        # 공고가 내려갔다 — 예전에 단 표시는 남아 있으니 목표가 있으면 표시만 돌려준다.
        t = repo.find_target(uid, "job", key)
        return {**base, "target_id": t["id"] if t else None, "status": "gone",
                "posting": {"key": key, "title": (t or {}).get("title")}, "marks": _marks(uid, t["id"]) if t else []}
    posting = _posting(row)
    t = repo.upsert_target(uid, "job", key, rid, row["title"], cap=TARGETS_MAX)
    if not v:
        return {**base, "target_id": t["id"], "posting": posting, "marks": _marks(uid, t["id"])}
    p, secs, prefs = _profile(uid, v)
    names = _names(row)
    body = evaluate(row, p, secs, prefs, names)
    cold = fit_service.cold_reasons(p)
    status = "cold" if cold and body["status"] != "no_lines" else body["status"]
    out = {**base, **body, "target_id": t["id"], "posting": posting, "status": status, "base_status": body["status"],
           "cold": cold, "version": {"id": v["id"], "seq": v["seq"]}, "marks": _marks(uid, t["id"]),
           "ideas": _ideas(uid, row, body, p, names), "line_ai": _line_ai(uid, row, body["lines"], p, names),
           "peers": _peers(row, body, secs, names)}
    rec = repo.record_view(uid, t["id"], v["id"], ttl_s=SHOWN_TTL_S,
                           lines=[{"h": it["hash"], "k": it["kind"][0], "s": "ev" if it["evidence_only"] else it["status"]}
                                  for it in body["lines"]]
                           + [{"h": "verdict", "k": "v", "s": body["verdict"]["band"],
                              "r": next((r["code"] for r in body["verdict"]["reasons"]), None), "ver": screen.SCREEN_VER}],
                           no_material=[it["hash"] for it in body["lines"] if it["no_material"]],
                           flips_allowed=repo.improve_active(uid, _improve_ver()), gap_ver=compute.GAP_VER)
    if rec is not None:
        _log("shown", target=t["id"], lines=len(body["lines"]), missing=body["counts"]["required"]["missing"]
             + body["counts"]["preferred"]["missing"], projects=len(body["projects"]), ideas=len(out["ideas"]["items"]),
             flips=rec["flips"], status=status)
    return out


PEER_FAMILY = "IT·전산"                 # 이 서비스의 공고는 개발 직무다 — 독취사 직무군 중 같은 자리


def _peers(row: dict, body: dict, secs: dict, names: list[str]) -> dict | None:
    """이 공고와 같은 직무군·채용 형태(공고의 경력 조건으로 가른다)에 서류 이상 붙은 사람들의 학점·토익·자격증 분포와
    내 위치. 못 세면 None."""
    lows = [re.search(r"(\d+)\s*(?:[~\-]\s*\d+\s*)?년", c.get("text") or "") for c in body.get("conditions") or []
            if c.get("kind") == "years"]
    years = [m for m in lows if m and int(m.group(1)) > 0]      # '경력 0~2년' 은 신입도 받는다
    hire = "경력" if years else "신입"
    text = "\n".join(secs.values())
    try:
        return careers_service.peers(names, [row.get("company_norm") or ""], PEER_FAMILY, hire,
                                     careers_service.my_spec(secs.get("edu") or "", text), text)
    except psycopg.Error as e:                                          # 039 전이거나 DB 가 바쁘다 — 칸만 빠진다
        _log("peers_off", why=type(e).__name__)
        return None


def _application(a: dict | None) -> dict | None:
    """그 공고의 내 지원 기록(있으면) — 결과를 넣으라고 알려 주는 데 쓴다. 날짜·단계·사진 판정만."""
    if not a:
        return None
    return {"id": a["id"], "stage": a["stage"], "reached": a["reached"], "applied_on": a["applied_on"],
            "fit_band": a["fit_band"], "fit_score": a["fit_score"], "fit_at": a["fit_at"]}


def applied(uid: int, rid: int, target: str) -> dict:
    """'이 공고에 지원했어요' — 지원 기록을 만들거나 잇고, 지금 본 판정·점수·판을 사진으로 남긴다(036).
    서류 결과가 들어오면 passrate 가 이 사진과 결과를 짝지어 점수를 보정한다. 판정은 화면과 같은 evaluate 로 다시 잰다."""
    v = _resume(uid, rid)
    key = target.split(":", 1)[1]
    site, _, pid = key.partition("-")
    row = repo.job_by_key(site, pid)
    if not row:
        raise not_found()
    if not v:
        raise fail(400, "no_version", "이력서를 먼저 저장해 주세요. 지원할 때 낸 판을 남겨야 결과와 이을 수 있어요.")
    p, secs, prefs = _profile(uid, v)
    verdict = evaluate(row, p, secs, prefs, _names(row))["verdict"]
    a = repo.apply_with_fit(uid, key, row, rid, v["id"], score=verdict["score"], band=verdict["band"],
                            ver=f"{verdict['ver']}/{verdict['scorer']}")
    _log("applied", created=a["created"], band=a["fit_band"])
    return {"application": _application(a), "created": a["created"]}


def _marks(uid: int, tid: int) -> list[dict]:
    return [{**m, "updated_at": m["updated_at"].isoformat() if m.get("updated_at") else None} for m in repo.marks(uid, tid)]


def entry(uid: int) -> dict:
    return {"ok": True, "resume_id": repo.latest_resume_with_body(uid)}


# ── 직무 ────────────────────────────────────────────────

class _Flight:
    """열쇠마다 ttl 들고 있는 값. 만료 때 같은 열쇠의 요청이 몰려도 한 요청만 만든다(single-flight). 열쇠 수 상한을 넘으면
    가장 오래된 것부터 버린다."""

    def __init__(self, ttl_s: int, max_keys: int = 512) -> None:
        self.ttl_s = ttl_s
        self.max_keys = max_keys
        self.cache: dict = {}
        self._lock = threading.Lock()
        self._keys: dict = {}

    def get(self, k, make):                                             # noqa: ANN001, ANN201
        with self._lock:
            hit = self.cache.get(k)
            if hit and time.time() - hit[0] < self.ttl_s:
                return hit[1]
            lock = self._keys.setdefault(k, threading.Lock())
        with lock:
            with self._lock:
                hit = self.cache.get(k)
                if hit and time.time() - hit[0] < self.ttl_s:
                    return hit[1]
            out = make()
            with self._lock:
                self.cache[k] = (time.time(), out)
                while len(self.cache) > self.max_keys:
                    old = min(self.cache, key=lambda x: self.cache[x][0])
                    self.cache.pop(old, None)
                    self._keys.pop(old, None)
            return out


_role_flight = _Flight(ROLE_TTL_S)
_role_cache = _role_flight.cache


def _role_counts(role: str, bucket: str) -> dict:
    """한 시간 들고 있는 직무 숫자(single-flight)."""
    def make() -> dict:
        out = compute.role_counts(repo.role_rows(role, bucket), unknown_career=repo.role_unknown_career(role))
        out["as_of"] = date.today().isoformat()
        return out
    return _role_flight.get((role, bucket), make)


def my_career(p: dict | None, prefs: dict | None) -> str | None:
    """직무 화면의 기본 경력 구간 — 프로필의 경력 햇수(compute.career_bucket) → 관심 분야의 첫 경력 → None."""
    b = compute.career_bucket(p.get("years"), p.get("entry")) if p else None
    if b in CAREERS:
        return b
    return next((c for c in (prefs or {}).get("careers") or [] if c in CAREERS), None)


def role_default(p: dict | None, prefs: dict | None) -> str | None:
    return next((r for r in [*((prefs or {}).get("roles") or []), *((p or {}).get("roles") or [])] if r in ROLES), None)


def skill_learn(name: str, *, guide_idx: dict | None = None, role_idx: dict | None = None) -> list[dict]:
    """직무 화면 ○ 기술 하나의 배울 것 — 모든 회사 guide·공식 문서·비슷한 줄 풀이, 그 뒤 책장·강의 노트. ≤LEARN_MAX."""
    out = content.stack_items([name], limit=3, guide_idx=guide_idx, role_idx=role_idx)
    refs = {x["ref"] for x in out}
    for it in content.book_items(content.load_doc("book/index.json"), [name]) + \
            content.lecture_items(content.load_doc("lectures/index.json"), [name]):
        if it["ref"] not in refs and len(out) < LEARN_MAX:
            out.append(it)
            refs.add(it["ref"])
    return out


def role_view(uid: int, rid: int, role: str, career: str) -> dict:
    if role not in ROLES or career not in CAREERS:
        raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
    v = _resume(uid, rid)
    t = repo.upsert_target(uid, "role", f"{role}|{career}", rid, f"{role} · {career}", cap=TARGETS_MAX)
    counts = _role_counts(role, career)
    p, prefs = None, None
    if v:
        p, _, prefs = _profile(uid, v)
        skills = compute.mark_mine(counts["skills"], p)
    else:
        prefs = mypage_repo.preferences(uid)
        skills = [{**s, "mine": False} for s in counts["skills"]]
    gi, ri = content.guide_index(), content.role_index()
    out_skills = []
    for s in skills:
        s = {**s, "hash": templates.skill_hash(s["key"])}
        if not s["mine"]:
            s["learn"] = skill_learn(s["name"], guide_idx=gi, role_idx=ri)
            s["project"] = templates.skill_project(s["key"], s["name"], [role])
        out_skills.append(s)
    out = {"target_id": t["id"], "kind": "role", "role": role, "career": career, "resume_id": rid,
           "version": {"id": v["id"], "seq": v["seq"]} if v else None, "compared": compute.COMPARED, **counts,
           "skills": out_skills, "marks": _marks(uid, t["id"]),
           "my_career": my_career(p, prefs), "role_default": role_default(p, prefs)}
    _log("role", target=t["id"], n=counts["n"], status=counts["status"])
    return out


# ── 회사 한 곳 × 직군 ───────────────────────────────────────

COMPANY_TTL_S = 600                # 회사 공고 묶음(회원 글 없음)을 들고 있는 시간
COMPANY_ROWS_MAX = 500             # 회사 한 곳에서 읽는 모집중 공고(사본 묶음 뒤)
COMPANY_POSTINGS_MAX = 30          # 그중 줄마다 견주는 공고 — 마감 가까운 것부터
COMPANY_LINES_MAX = 150            # 합친 줄(빈칸이 앞이라 잘리는 것은 뒤쪽 ✓ 줄)
COMPANY_SEARCH_MAX = 20
ALL_ROLES = "*"                    # 목표 ref 의 '직군 전체'

_company_flight = _Flight(COMPANY_TTL_S, max_keys=256)
_company_cache = _company_flight.cache


def _company_rows(cid: int) -> dict:
    """회사 표기 + 모집중·묶은 공고(회원 글이 없는 공용 값) — 10분 들고 있는다(single-flight)."""
    return _company_flight.get(cid, lambda: {"company": repo.company_info(cid),
                                             "rows": repo.company_rows(cid, COMPANY_ROWS_MAX)})


def company_ref(cid: int, role: str | None) -> str:
    return f"{cid}|{role or ALL_ROLES}"


def _dev(row: dict) -> bool:
    return any(r in ROLES for r in row.get("roles") or [])


def search_companies(q: str | None, norm: str | None) -> dict:
    """회사 고르기 — 모집중 개발 공고가 있는 회사만(id·이름·슬러그·모집중 건수)."""
    if not (q and q.strip()) and not norm:
        return {"companies": []}
    rows = repo.search_companies(q=q, norm=norm, roles=list(ROLES), limit=COMPANY_SEARCH_MAX)
    return {"companies": [{"id": r["id"], "name": r["name"], "slug": r["slug"], "norm": r["norm"], "open": r["open"]}
                          for r in rows]}


def company_view(uid: int, rid: int, cid: int, role: str | None) -> dict:
    role = role or None
    if role is not None and role not in ROLES:
        raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
    v = _resume(uid, rid)
    data = _company_rows(cid)
    co = data["company"]
    if not co:
        raise not_found()
    dev = [r for r in data["rows"] if _dev(r)]
    groups = compute.role_groups(dev, ROLES)
    pool = [r for r in dev if role is None or role in (r.get("roles") or [])]
    pool.sort(key=lambda r: (r.get("dday") is None, r.get("dday") if r.get("dday") is not None else 0, -r["id"]))
    rows = pool[:COMPANY_POSTINGS_MAX]
    t = repo.upsert_target(uid, "company", company_ref(cid, role), rid, f"{co['name']} · {role or '전체'}", cap=TARGETS_MAX)
    base = {"target_id": t["id"], "kind": "company", "resume_id": rid, "version": None, "compared": compute.COMPARED,
            "gap_ver": compute.GAP_VER, "company": {"id": co["id"], "name": co["name"], "slug": co["slug"]},
            "role": role, "roles": groups, "n": len(rows), "n_total": len(pool), "n_lines": 0,
            "as_of": date.today().isoformat(), "postings": [_posting(r) for r in rows], "status": "no_version",
            "base_status": None, "cold": [], "lines": [], "conditions": [], "projects": [], "gaps": [],
            "gaps_top": compute.GAPS_TOP, "gaps_more": 0, "skills": [], "n_read": 0, "counts": {},
            "ideas": {"status": "off", "label": ideas.LABEL, "items": []}, "line_ai": {"status": "off", "label": line_ai.LABEL},
            "marks": _marks(uid, t["id"])}
    if not rows:
        return {**base, "status": "no_postings"}
    p, secs = None, {}
    if v:
        p, secs, _prefs = _profile(uid, v)
    have = techcanon.have_keys((p or {}).get("stacks") or [])
    sk = compute.company_skills(rows, have)
    gi, ri = content.guide_index(), content.role_index()
    skills = []
    for s in sk["skills"]:
        s = {**s, "hash": templates.skill_hash(s["key"])}
        if not s["mine"] and v:
            s["learn"] = skill_learn(s["name"], guide_idx=gi, role_idx=ri)
            s["project"] = templates.skill_project(s["key"], s["name"], [role] if role else [])
        skills.append(s)
    base = {**base, "skills": skills, "n_read": sk["n_read"]}
    if not v:
        return base
    names = _names(rows[0])
    bodies = [(f"{r['site']}-{r['pid']}", compute.build_view(r, p, secs, _docs(r, names))) for r in rows]
    merged = compute.merge_company(bodies, learn_max=LEARN_MAX)
    lines = merged["lines"]
    widen(lines, guide_idx=gi, role_idx=ri)
    gaps = compute.rank_company_gaps(lines)
    roles_for = [role] if role else [g["role"] for g in groups[:1]]
    projects = compute.projects_for(lines, roles_for, p)
    line_guide.attach(lines, projects, p, secs)
    n_lines = sum(1 for _, b in bodies if b["status"] != "no_lines")
    missing = any(it["status"] == "missing" for it in lines)
    body_status = "no_lines" if not n_lines else ("ok" if missing else "none_missing")
    cold = fit_service.cold_reasons(p)
    status = "cold" if cold and body_status != "no_lines" else body_status
    out = {**base, "version": {"id": v["id"], "seq": v["seq"]}, "status": status, "base_status": body_status,
           "cold": cold, "n_lines": n_lines, "lines": lines[:COMPANY_LINES_MAX], "conditions": merged["conditions"],
           "projects": projects, "gaps": gaps, "gaps_more": max(0, len(gaps) - compute.GAPS_TOP),
           "counts": compute.line_counts(lines)}
    rec = repo.record_view(uid, t["id"], v["id"], ttl_s=SHOWN_TTL_S,
                           lines=[{"h": it["hash"], "k": it["kind"][0], "s": it["status"]} for it in lines],
                           no_material=[it["hash"] for it in lines if it["no_material"]],
                           flips_allowed=repo.improve_active(uid, _improve_ver()), gap_ver=compute.GAP_VER)
    if rec is not None:
        _log("company", target=t["id"], n=len(rows), lines=len(lines), gaps=len(gaps), status=status)
    return out


# ── 표시·기록·목표 ───────────────────────────────────────

_URL = re.compile(r"^https?://[^\s<>\"'@]{3,290}$")
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def clean_url(u: str | None) -> str | None:
    """증거 주소 — http(s)만, 사용자·비밀번호(@)·제어 문자 없이, 300자 안. 아니면 400."""
    if u is None or not u.strip():
        return None
    u = u.strip()
    if _CTRL.search(u) or not _URL.match(u):
        raise fail(400, "bad_url", "주소는 https:// 로 시작하는 블로그·GitHub 주소만 받아요")
    return u


def clean_note(n: str | None) -> str | None:
    if n is None:
        return None
    t = _CTRL.sub(" ", unicodedata.normalize("NFC", n)).strip()
    return t[:200] or None


def put_mark(uid: int, body) -> dict:                                  # noqa: ANN001
    t = repo.target(uid, body.target_id)
    if not t:
        raise not_found()
    if body.reason and body.status != "dropped":
        raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
    m = {"line_hash": body.line_hash, "line_kind": body.line_kind, "item_kind": body.item_kind,
         "item_ref": body.item_ref, "status": body.status, "reason": body.reason if body.status == "dropped" else None,
         "evidence_url": clean_url(body.evidence_url), "note": clean_note(body.note)}
    vid = repo.latest_version_id(uid, t["resume_id"]) if t.get("resume_id") else None
    try:
        row = repo.put_mark(uid, t["id"], m, vid, cap=MARKS_MAX)
    except psycopg.errors.ForeignKeyViolation:                          # 그 사이 목표가 지워졌다
        raise not_found() from None
    if row is None:
        raise fail(400, "mark_limit", f"표시는 {MARKS_MAX}개까지 둘 수 있어요")
    _log("mark", target=t["id"], kind=m["item_kind"], status=m["status"], evidence=int(bool(m["evidence_url"])))
    return {"ok": True, "mark": {**row, "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None}}


_ev_hits: dict[int, deque] = {}
_ev_lock = threading.Lock()


def _event_allowed(uid: int) -> bool:
    """회원마다 1분에 EVENTS_PER_MIN 번(프로세스 안 — 8771 은 한 프로세스다)."""
    now = time.monotonic()
    with _ev_lock:
        q = _ev_hits.setdefault(uid, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= EVENTS_PER_MIN:
            return False
        q.append(now)
        return True


def event(uid: int, body) -> dict:                                     # noqa: ANN001
    t = repo.target(uid, body.target_id)
    if not t:
        raise not_found()
    if not _event_allowed(uid):
        raise fail(429, "rate_limited", "잠시 뒤에 다시 해 주세요", headers={"Retry-After": "60"})
    try:
        repo.add_event(uid, t["id"], body.event, line_hash=body.line_hash, item_kind=body.item_kind,
                       item_ref=body.item_ref, gap_ver=compute.GAP_VER)
    except psycopg.errors.ForeignKeyViolation:
        raise not_found() from None
    return {"ok": True}


def grade_idea(uid: int, body) -> dict:                                # noqa: ANN001
    """AI 초안에 단 '쓸만해요 / 별로예요'(대표의 D-L4 판정). 초안 글은 공개 글에서 나온 것이라 판정과 같이 남긴다."""
    t = repo.target(uid, body.target_id)
    if not t:
        raise not_found()
    if body.reason and body.verdict != "bad":
        raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")
    _, set_hash, idx_s = body.idea_id.split(":")
    idx = int(idx_s)
    row = repo.idea_row(set_hash)
    if not row or row["status"] != "done" or not isinstance(row.get("ideas"), list) or idx >= len(row["ideas"]):
        raise not_found()
    if body.verdict is None:
        repo.delete_idea_grade(uid, body.idea_id)
        return {"ok": True, "grade": None}
    g = repo.put_idea_grade(uid, body.idea_id, set_hash, idx, body.verdict, body.reason, row["ideas"][idx],
                            row.get("prompt_ver"))
    _log("idea_grade", target=t["id"], verdict=g["verdict"], reason=g["reason"] or "-")
    return {"ok": True, "grade": {"verdict": g["verdict"], "reason": g["reason"]}}


def list_targets(uid: int) -> dict:
    return {"targets": [{**r, "last_viewed_at": r["last_viewed_at"].isoformat()} for r in repo.targets(uid, TARGETS_MAX)],
            "max": TARGETS_MAX}


def delete_target(uid: int, tid: int) -> dict:
    if not repo.delete_target(uid, tid):
        raise not_found()
    return {"ok": True}


def cleanup(user_ids: list[int] | None = None) -> dict:
    """하루 한 번 — 1년 지난 기록, 표시 없이 오래 안 본 목표, 아무도 안 찾은 AI 초안. user_ids 를 주면 그 회원 것만(테스트)."""
    out = {"events": repo.delete_old_events(RETENTION_DAYS, user_ids),
           "targets": repo.delete_stale_targets(TARGET_STALE_DAYS, user_ids)}
    if user_ids is None:
        try:
            out["ideas"] = repo.delete_unwanted_ideas(IDEA_KEEP_DAYS)
        except psycopg.Error:                                           # 030 전
            out["ideas"] = 0
    return out


def checked_jobs(uid: int, rid: int) -> dict:
    version = _resume(uid, rid)
    items = repo.checked_jobs(uid, version["id"], compute.GAP_VER) if version else []
    return {"version": version["seq"] if version else None,
            "items": [{**r, "label": screen.LABELS.get(r.get("band") or "") if r.get("ver") == screen.SCREEN_VER else None,
                       "reason": screen.REASON_SHORT.get(r.get("reason") or "") if r.get("ver") == screen.SCREEN_VER else None,
                       "stale": r.get("ver") != screen.SCREEN_VER}
                      for r in items]}


# ── 홈 플랜 — 여러 공고를 한 번에 ─────────────────────────────

SCREEN_MANY_MAX = 20
SCREEN_MANY_TTL_S = 6 * 3600                                         # 열쇠에 이력서 판·공고 목록이 들어 있어 바뀌면 바로 새로 만든다(10분이면 플랜이 10분마다 4초 멈췄다)
GAP_TIERS = ("req", "req_partial", "evidence", "pref")
_many_flight = _Flight(SCREEN_MANY_TTL_S, max_keys=256)


def _gaps(body: dict) -> list[dict]:
    return [{"hash": it["hash"], "tier": it["tier"], "kind": it["kind"], "gist": it["gist"],
             "stacks": it["stacks_missing"] if it["status"] == "missing" else it["stacks_met"],
             "project": it.get("project")}
            for it in body["lines"] if it.get("tier") in GAP_TIERS]


def screen_many(uid: int, keys: list[str]) -> dict:
    """홈 플랜(mypage.plan)이 부른다 — 가장 새 이력서 판 하나로 공고 여러 건을 `evaluate` 한다. view 와 같은 판정이지만
    목표·열람 기록·AI 초안 대기열은 건드리지 않는다(읽기만). 공고 줄 글은 빈칸 줄의 짧은 요지(gist)만 돌려준다.
    바로 앞 판이 있으면 같은 공고를 그 판으로도 판정해 `prev`(판정·빈칸)를 붙인다 — 홈의 '이전 판 대비' 변화.
    `peers` 는 같은 직무군·채용 형태(프로필 경력으로 가른다)에 서류 이상 붙은 사람들의 스펙 분포와 내 위치."""
    rid = repo.latest_resume_with_body(uid)
    v = fit_repo.latest_version(uid, rid) if rid else None
    if not v:
        return {"status": "no_resume", "resume_id": rid, "version": None, "prev_version": None, "jobs": [],
                "peers": None}
    pv = fit_repo.previous_version(uid, rid, v["seq"])
    keys = list(dict.fromkeys(keys))[:SCREEN_MANY_MAX]

    def make() -> dict:
        p, secs, prefs = _profile(uid, v)
        prev = _profile(uid, pv) if pv else None
        out = []
        for key in keys:
            site, _, pid = key.partition("-")
            row = repo.job_by_key(site, pid)
            if not row:
                continue
            names = _names(row)
            body = evaluate(row, p, secs, prefs, names)
            vd = body["verdict"]
            before = None
            if prev:
                pb = evaluate(row, prev[0], prev[1], prev[2], names)
                before = {"band": pb["verdict"]["band"], "gaps": _gaps(pb)}
            out.append({
                "key": key, "company": row["company_name"],
                "band": vd["band"], "label": screen.LABELS.get(vd["band"]),
                "reason": screen.REASON_SHORT.get(next((r["code"] for r in vd["reasons"]), "")),
                "gaps": _gaps(body), "projects": body["projects"], "prev": before,
            })
        hire = "신입" if (my_career(p, prefs) or "신입/무관") == "신입/무관" else "경력"
        text = "\n".join(secs.values())
        try:
            peers = careers_service.peers([], [], PEER_FAMILY, hire, careers_service.my_spec(secs.get("edu") or "", text), text)
        except psycopg.Error as e:                                      # 039 전이거나 DB 가 바쁜다 — 칸만 빠진다
            _log("peers_off", why=type(e).__name__)
            peers = None
        return {"jobs": out, "peers": peers}

    got = _many_flight.get((uid, v["id"], pv["id"] if pv else None, tuple(keys)), make)
    _log("screen_many", jobs=len(got["jobs"]), prev=bool(pv))
    return {"status": "ok", "resume_id": rid, "version": v["seq"], "prev_version": pv["seq"] if pv else None, **got}
