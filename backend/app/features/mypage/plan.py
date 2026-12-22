"""홈 플랜 — 로그인한 사람의 홈 맨 위 '이번 주 서류 합격 플랜'(`GET /api/account/plan`).

흐름: 지원 기록·찜·관심 분야·맞춤순을 읽고 → 지원 큐(찜했는데 안 낸 곳 + 맞춤 상위 중 안 낸 곳, 마감 순)를 세우고 →
이력서 기능을 쓸 수 있는 회원이면(REVIEW_ALLOWED_USER_IDS) 큐 앞쪽 공고를 가장 새 이력서 판으로 판정해(resume_gap.screen_many,
읽기만) ① 여러 공고에 걸리는 빈칸 ② 그 빈칸을 가장 많이 덮는 프로젝트 ③ 공고마다 판정을 붙이고 → ④ 내 기록으로 본
합격률 비교와 C 관심 회사의 새 공고를 더한다.

아래 순수 함수(빈칸 모으기·프로젝트 고르기·무응답·비교)는 DB 없이 돈다 — 테스트가 이것들을 직접 부른다.
비교는 표본이 MIN_SAMPLE 보다 적으면 숫자 대신 '표본 부족'으로 돌려준다(두세 건으로 규칙을 만들지 않는다).
"""
from __future__ import annotations

import datetime as dt
import sys

from app.core import config
from app.features.auto_apply import adapters
from app.features.fit import service as fit_service
from app.features.mypage import job_stars, stages
from app.features.mypage import repository as repo

WEEK_GOAL = 5                       # 한 주에 낼 곳 — 화면의 '이번 주 n / 5'
QUEUE_MAX = 20
FIT_POOL = 60                       # 맞춤순 앞쪽에서 큐 후보를 고르는 폭
SCREEN_KEYS = 20                    # 판정할 공고(큐 전부 — 자동 지원 후보는 판정이 있어야 한다) — resume_gap.SCREEN_MANY_MAX 와 같다
URGENT_DDAY = 3
NO_REPLY_DAYS = {"alba": 3, "other": 7}   # account/utils/noReply.ts CHECK_AFTER 와 같다
EARLY_DAYS = 3                      # '올라온 지 3일 안에 냈나'
MIN_SAMPLE = 3
NEW_DAYS = 7
FIX_MAX = 3
TIER_WEIGHT = {"req": 3, "req_partial": 2, "evidence": 2, "pref": 1}


def _log(event: str, **kv) -> None:                                  # noqa: ANN003
    print(f"[plan] {event} " + " ".join(f"{k}={v}" for k, v in kv.items()), file=sys.stderr, flush=True)


# ── 순수 함수 ─────────────────────────────────────────────

def last_change(app: dict, events: list[dict]) -> dt.date:
    days = [e["on_date"] for e in events if e["on_date"]]
    return max([app["applied_on"], *days])


def no_reply(apps: list[dict], events: dict[int, list[dict]], today: dt.date) -> list[dict]:
    """진행 중(지원 단계)인데 오래 소식이 없는 지원 — 오래된 것부터."""
    out = []
    for a in apps:
        if a["stage"] != "applied":
            continue
        days = (today - last_change(a, events.get(a["id"], []))).days
        if days >= NO_REPLY_DAYS["alba" if a["ref_kind"] == "alba" else "other"]:
            out.append({"id": a["id"], "title": a["title"], "company": a["company"], "days": days})
    return sorted(out, key=lambda x: -x["days"])


def next_event(apps: list[dict], events: dict[int, list[dict]], today: dt.date) -> dict | None:
    """오늘 이후로 적힌 과제·면접 단계 — 가장 가까운 것."""
    by_id = {a["id"]: a for a in apps}
    up = [(e["on_date"], e, by_id[aid]) for aid, es in events.items() if aid in by_id
          for e in es if e["stage"] in ("test", "interview") and e["on_date"] and e["on_date"] >= today]
    if not up:
        return None
    on, e, a = min(up, key=lambda x: x[0])
    return {"on_date": on, "stage": e["stage"], "label": stages.LABELS[e["stage"]], "title": a["title"],
            "company": a["company"], "application_id": a["id"]}


def gap_key(g: dict) -> tuple[str, str]:
    """같은 빈칸을 공고끼리 묶는 열쇠와 보일 이름 — 기술이 있으면 첫 기술, 없으면 줄 요지."""
    name = (g["stacks"] or [None])[0]
    if name:
        return (("ev:" if g["tier"] == "evidence" else "st:") + name.lower(), name)
    return ("tx:" + g["gist"], g["gist"])


def fix_items(jobs: list[dict]) -> list[dict]:
    """여러 공고에 걸친 빈칸 → 많이 걸린 순. 한 공고 안의 같은 빈칸은 한 번만 센다."""
    acc: dict[str, dict] = {}
    for j in jobs:
        seen = set()
        for g in j["gaps"]:
            k, name = gap_key(g)
            if k in seen:
                continue
            seen.add(k)
            it = acc.setdefault(k, {"key": k, "name": name, "tier": g["tier"], "jobs": [], "weight": 0,
                                    "project": None})
            it["jobs"].append({"key": j["key"], "company": j["company"]})
            it["weight"] += TIER_WEIGHT.get(g["tier"], 1)
            if TIER_WEIGHT.get(g["tier"], 1) > TIER_WEIGHT.get(it["tier"], 1):
                it["tier"] = g["tier"]
            it["project"] = it["project"] or g.get("project")
    items = sorted(acc.values(), key=lambda x: (-len(x["jobs"]), -x["weight"], x["name"]))
    for it in items:
        it["count"] = len(it["jobs"])
        it["kind"] = "evidence" if it["key"].startswith("ev:") else "missing"
    return items


def best_project(jobs: list[dict], fixes: list[dict]) -> dict | None:
    """프로젝트 카드(공고마다 최대 3장)를 id 로 합쳐, 덮는 빈칸이 걸린 공고 수가 가장 많은 것 하나."""
    by_fix = {}
    for f in fixes:
        by_fix[f["key"]] = f
    cards: dict[str, dict] = {}
    for j in jobs:
        hashes = {g["hash"]: gap_key(g)[0] for g in j["gaps"]}
        for c in j["projects"]:
            card = cards.setdefault(c["id"], {**{k: c[k] for k in ("id", "source", "title", "build", "done_when", "stacks")},
                                              "covers": {}, "jobs": set()})
            for h in c.get("covers") or []:
                k = hashes.get(h)
                if k and k in by_fix:
                    card["covers"][k] = by_fix[k]
                    card["jobs"].add(j["key"])
    if not cards:
        return None
    best = max(cards.values(), key=lambda c: (len({x["key"] for f in c["covers"].values() for x in f["jobs"]}), len(c["covers"])))
    covered = {x["key"] for f in best["covers"].values() for x in f["jobs"]}
    if not covered:
        return None
    return {k: best[k] for k in ("id", "source", "title", "build", "done_when", "stacks")} | {
        "covers": [{"name": f["name"], "count": f["count"], "companies": [x["company"] for x in f["jobs"]][:3]}
                   for f in sorted(best["covers"].values(), key=lambda f: -f["count"])],
        "jobs_covered": len(covered), "job_keys": sorted(covered)}


def progress(jobs: list[dict], prev_version: int | None) -> dict | None:
    """① 이전 판 대비 — 같은 공고를 두 판으로 판정한 것만 센다. 채워진 빈칸 = 앞 판엔 있고 지금은 없는 빈칸 이름."""
    both = [j for j in jobs if j.get("prev")]
    if prev_version is None or not both:
        return None
    before = {gap_key(g)[0]: gap_key(g)[1] for j in both for g in j["prev"]["gaps"]}
    now = {gap_key(g)[0] for j in both for g in j["gaps"]}
    return {"prev_version": prev_version, "jobs": len(both),
            "high_before": sum(1 for j in both if j["prev"]["band"] == "high"),
            "high_after": sum(1 for j in both if j["band"] == "high"),
            "gaps_before": sum(len(j["prev"]["gaps"]) for j in both), "gaps_after": sum(len(j["gaps"]) for j in both),
            "filled": [name for k, name in before.items() if k not in now][:6]}


def peer_advice(peers: dict | None, project: dict | None) -> dict | None:
    """④ '그래서 할 일' — 비슷한 사람 분포에서 가장 크게 모자란 칸 하나. 자격증(합격자 30% 이상이 가졌는데 나는 없음)
    → 학점(하위 40%) → 그 밖엔 ② 프로젝트. 표본이 없으면 None."""
    if not peers:
        return None
    mine = peers.get("mine") or {}
    have = set(mine.get("certs") or [])
    miss = next(((c, pct) for c, _, pct in peers.get("certs") or [] if pct >= 30 and c not in have), None)
    if miss:
        return {"key": "cert", "title": f"합격자 {miss[1]}%가 가진 {miss[0]}가 없어요",
                "detail": "같은 직무군·채용 형태의 서류 합격자가 가장 많이 가진 자격증이에요.", "action": None}
    gpa_above = mine.get("gpa_above")
    if gpa_above is not None and gpa_above < 40:
        return {"key": "gpa", "title": "학점은 낮은 쪽이에요 — 프로젝트 근거로 만회해요",
                "detail": f"합격자 중 학점 상위 {100 - gpa_above}% 자리예요. 학점은 바꿀 수 없으니 해 본 일의 증거를 늘려요.",
                "action": "project" if project else None}
    return {"key": "project", "title": "스펙은 비슷한 사람들 범위 안이에요 — 프로젝트 근거가 갈라요",
            "detail": "학점·어학·자격증이 비슷하면 서류는 해 본 일의 구체성에서 갈려요.",
            "action": "project" if project else None}


def _rate(xs: list[dict]) -> dict:
    n = len(xs)
    k = sum(1 for a in xs if stages.rank(a["reached"]) >= 1)
    return {"n": n, "k": k}


def compare(title_ok: str, groups: list[tuple[str, list[dict]]], *, key: str, action: dict | None, basis: str) -> dict:
    """서류 합격률 비교 한 장 — 무리마다 [낸 수, 서류 합격]. 무리 둘 이상이 MIN_SAMPLE 을 넘어야 결론을 쓴다."""
    bars = [{"label": label, **_rate(xs)} for label, xs in groups if xs]
    ok = [b for b in bars if b["n"] >= MIN_SAMPLE]
    if len(ok) < 2:
        return {"key": key, "enough": False, "title": f"결과가 더 쌓이면 비교해요(무리마다 {MIN_SAMPLE}건 이상)",
                "bars": bars, "action": None, "basis": basis}
    top = max(ok, key=lambda b: b["k"] / b["n"])
    low = min(ok, key=lambda b: b["k"] / b["n"])
    if top["k"] / top["n"] == low["k"] / low["n"]:
        return {"key": key, "enough": True, "title": "무리 사이에 차이가 없어요", "bars": bars, "action": None, "basis": basis}
    return {"key": key, "enough": True, "title": title_ok.format(top=top["label"], low=low["label"]), "bars": bars,
            "action": action, "best": top["label"], "basis": basis}


def tips(apps: list[dict], resumes: list[dict], briefs: dict[str, dict]) -> list[dict]:
    """④ 내 기록으로 본 서류 합격률 — 이력서 판별 · 지원 시점별 · 회사 규모별."""
    names = {r["id"]: r["title"] for r in resumes}
    by_res: dict[int, list[dict]] = {}
    for a in apps:
        if a["resume_id"] is not None:
            by_res.setdefault(a["resume_id"], []).append(a)
    res_groups = sorted(((names.get(rid, "이력서"), xs) for rid, xs in by_res.items()), key=lambda g: -len(g[1]))[:3]

    early, late, sized = [], [], {}
    for a in apps:
        b = briefs.get(a["ref_id"] or "") if a["ref_kind"] == "job" else None
        if not b:
            continue
        if b.get("posted_on"):
            (early if (a["applied_on"] - b["posted_on"]).days <= EARLY_DAYS else late).append(a)
        if b.get("size") and b["size"] != "미분류":
            sized.setdefault(b["size"], []).append(a)

    return [
        compare("「{top}」이 「{low}」보다 서류가 잘 붙어요", res_groups, key="resume",
                action={"label": "앞으로는 그 판으로 내기", "href": "/me?tab=resume"}, basis="내 지원 기록 · 이력서를 고른 지원만"),
        compare("올라온 지 {top} 낸 곳이 더 붙어요", [(f"{EARLY_DAYS}일 안에", early), (f"{EARLY_DAYS + 1}일 뒤에", late)],
                key="timing", action={"label": "새 맞춤 공고 알림 받기", "href": "/me?tab=account"},
                basis="내 지원 기록 · 공고 등록일을 아는 채용공고만"),
        compare("{top} 서류 합격률이 {low}보다 높아요", sorted(sized.items()), key="size",
                action={"label": "그 규모 공고 보기", "href": "/jobs"}, basis="내 지원 기록 · 회사 규모를 아는 채용공고만"),
    ]


def queue_items(stars: list[str], fit_items: list[dict], applied: set[str], briefs: dict[str, dict]) -> list[dict]:
    """③ 지원 큐 — 찜했는데 안 낸 모집중 공고(마감 가까운 순, 상시는 뒤) 다음에 맞춤 상위 중 안 낸 것(맞는 순, 회사당 한 건).
    맞춤 공고를 마감 순으로 줄 세우면 오늘 마감인 안 맞는 공고가 앞에 오고, 앞쪽을 판정하는 ①② 도 그 공고로 채워진다."""
    why = {x["key"]: x["why"] for x in fit_items}
    rank = {x["key"]: i for i, x in enumerate(fit_items)}
    always = 10 ** 6

    def row(key: str, starred: bool) -> dict | None:
        b = briefs.get(key)
        if key in applied or not b or b["status"] != "active":
            return None
        return {**b, "starred": starred, "why": why.get(key, []), "fit_rank": rank.get(key), "apply": adapters.describe(b["url"])}

    starred = [r for r in (row(k, True) for k in dict.fromkeys(stars)) if r]
    starred.sort(key=lambda x: x["dday"] if x["dday"] is not None and not x["always_open"] else always)
    seen = {r["key"] for r in starred}
    companies: set[int] = set()
    fits = []
    for x in fit_items[:FIT_POOL]:
        r = row(x["key"], False)
        if not r or r["key"] in seen or r["company_id"] in companies:
            continue
        companies.add(r["company_id"])
        fits.append(r)
    return (starred + fits)[:QUEUE_MAX]


def companies_news(rows: list[dict], sources: dict[int, str], applied: set[str], limit: int = 4) -> list[dict]:
    """C 관심 회사의 새 공고 — 회사마다 묶고(같은 제목은 한 번), 새 공고가 많은 순. 이미 낸 공고는 뺀다."""
    acc: dict[int, dict] = {}
    for r in rows:
        if r["key"] in applied:
            continue
        c = acc.setdefault(r["company_id"], {"company_id": r["company_id"], "company": r["company"],
                                             "company_slug": r["company_slug"], "logo": r["logo"],
                                             "source": sources.get(r["company_id"], "star"), "jobs": [], "_titles": set()})
        t = r["title"].strip().lower()
        if t in c["_titles"]:
            continue
        c["_titles"].add(t)
        c["jobs"].append({"key": r["key"], "title": r["title"]})
    out = sorted(acc.values(), key=lambda c: (-len(c["jobs"]), c["company"]))[:limit]
    for c in out:
        c.pop("_titles")
        c["count"] = len(c["jobs"])
        c["jobs"] = c["jobs"][:2]
    return out


# ── 모으기 ───────────────────────────────────────────────

def _screen(uid: int, keys: list[str]) -> dict:
    """이력서 기능 회원만 — 아니면 off. 판정이 실패해도 플랜의 나머지는 보인다."""
    off = {"jobs": [], "resume_id": None, "version": None, "prev_version": None, "peers": None}
    if uid not in (config.settings.review_allowed_ids or ()):
        return {"status": "off", **off}
    from app.features.resume_gap import service as gap_service             # 문지기 뒤에서만 싣는다(무거운 엔진 자료)
    try:
        return gap_service.screen_many(uid, keys)
    except Exception as e:                                              # noqa: BLE001 — 판정만 잃는다
        _log("screen_off", why=type(e).__name__)
        return {"status": "error", **off}


def _findings(uid: int, rid: int | None) -> dict | None:
    if rid is None:
        return None
    from app.features.resume_review import service as review_service
    try:
        return review_service.latest_findings(uid, rid)
    except Exception as e:                                              # noqa: BLE001
        _log("findings_off", why=type(e).__name__)
        return None


def build(uid: int, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    apps = repo.applications(uid)
    resumes = repo.resumes(uid)
    events: dict[int, list[dict]] = {}
    for e in repo.events(uid):
        events.setdefault(e["application_id"], []).append(e)
    prefs = repo.preferences(uid)
    stars = job_stars.read(uid)["keys"]
    try:
        fit = fit_service.ranking(uid)
    except Exception as e:                                              # noqa: BLE001 — 임베딩 꺼짐: 찜만으로 큐
        _log("fit_off", why=type(e).__name__)
        fit = {"basis": "none", "items": []}
    fit_items = fit["items"] if fit["basis"] != "none" else []

    applied = {a["ref_id"] for a in apps if a["ref_kind"] == "job" and a["ref_id"]}
    want = [*stars, *(x["key"] for x in fit_items[:FIT_POOL]), *applied]
    briefs = {b["key"]: b for b in repo.jobs_by_keys(want)}

    queue = queue_items(stars, fit_items, applied, briefs)
    screened = _screen(uid, [q["key"] for q in queue[:SCREEN_KEYS]])
    verdicts = {j["key"]: j for j in screened["jobs"]}
    for q in queue:
        v = verdicts.get(q["key"])
        q["verdict"] = {"band": v["band"], "label": v["label"], "reason": v["reason"],
                        "gaps": [g["gist"] for g in v["gaps"][:3]], "gap_count": len(v["gaps"])} if v else None
    fixes = fix_items(screened["jobs"])
    project = best_project(screened["jobs"], fixes)

    sources = {}
    for a in apps:
        b = briefs.get(a["ref_id"] or "")
        if b:
            sources[b["company_id"]] = "applied"
    for k in stars:
        b = briefs.get(k)
        if b:
            sources.setdefault(b["company_id"], "star")
    news = companies_news(repo.new_jobs_of_companies(list(sources), NEW_DAYS), sources, applied)

    silent = no_reply(apps, events, today)
    urgent = [q for q in queue if q["starred"] and q["dday"] is not None and not q["always_open"] and q["dday"] <= URGENT_DDAY]
    week = sum(1 for a in apps if a["applied_on"] >= monday)
    _log("built", queue=len(queue), screened=len(screened["jobs"]), fixes=len(fixes), news=len(news))
    return {
        "today": today, "week": {"applied": week, "goal": WEEK_GOAL, "since": monday},
        "summary": stages.summary(apps, resumes) | {"labels": stages.LABELS},
        "next_event": next_event(apps, events, today),
        "no_reply": silent[:3], "no_reply_count": len(silent),
        "urgent": [{"key": q["key"], "title": q["title"], "company": q["company"], "dday": q["dday"]} for q in urgent],
        "badge": len(urgent) + len(silent),
        "basis": fit["basis"],
        "prefs": prefs,
        "onboarding": {"prefs": bool(prefs and any(prefs[k] for k in ("roles", "careers", "regions", "sizes", "stacks"))),
                       "resume": len(resumes) > 0, "stars": len(stars)},
        "screen": {"status": screened["status"], "resume_id": screened["resume_id"], "version": screened["version"],
                   "jobs": len(screened["jobs"])},
        "fixes": fixes[:FIX_MAX], "fixes_total": len(fixes),
        "findings": _findings(uid, screened["resume_id"]),
        "progress": progress(screened["jobs"], screened["prev_version"]),
        "project": project,
        "peers": screened["peers"],
        "peer_advice": peer_advice(screened["peers"], project),
        "queue": queue,
        "tips": tips(apps, resumes, briefs),
        "companies": news,
        "background": background(uid),
    }


def background(uid: int) -> dict | None:
    """뒤에서 도는 일의 상태(시안 v6 맨 위 작은 줄) + 빈칸별 효과(오늘 할 일 1번). 판정 워커(044·046)가 채운다."""
    run = repo.verdict_run(uid)
    if not run:
        return None
    n = repo.verdict_count(uid)
    return {"status": run["status"], "judged_s": run["judged_at_s"], "version": run["version_seq"], "jobs": n,
            "gains": run.get("gains") or {}}
