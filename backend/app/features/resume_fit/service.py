"""맞는 회사 카드 — 이력서 판 하나로 '어느 회사에 지원하면 맞나'를 코드로 고르고, 보여 준 것을 남긴다.

흐름: 가장 새 판(다섯 칸만) → 프로필(기술·경력 연수·신입, 직군은 관심 분야) → 벡터 ≤5개(로컬 bge-m3) →
후보(모집중 전부) → ranking.pick(필터 → 세 목록 → RRF → 묶기 → 회사 → 계열 상한 → ≤5) → 카드 근거 →
app_fit_list + 카드 줄(노출 기록, S10) → 응답. 같은 판이면 15분 동안 같은 목록을 돌려준다(새 노출 줄을 만들지 않는다).

규칙: 점수·퍼센트·합격 낱말 없음. 비슷한 정도는 자격요건 줄 개수와 세 단계 문장. 근거 줄은 공고 필드와 내 이력서
줄(번호로 저장, 응답 때 그 판에서 다시 꺼낸다). 이력서 글은 로그·예외 문구·노출 기록에 싣지 않는다.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from app.core import config
from app.features.account import repository as account_repo
from app.features.resume_fit import profile as prof_mod
from app.features.resume_fit import ranking
from app.features.resume_fit import repository as repo
from app.features.resume_review import checks
from app.features.resume_review.service import fail, not_found
from app.features.search.embedding import embed_query

TTL_S = 15 * 60
COLD_MIN_STACKS = 3            # R1_ranking §8 (제안값)
RETENTION_DAYS = 365           # D-20
MATCHED_MAX, MISSING_MAX, UNKNOWN_MAX, STACKS_MAX = 5, 4, 3, 8
SECTIONS = ("intro", "career", "project", "skill", "edu")
COMPARED = "이력서 글과 공고 글을 비교했어요. 합격을 뜻하지 않아요."


def _sections(v: dict) -> dict[str, str]:
    return {k: v.get(f"sec_{k}") or "" for k in SECTIONS}


def _log(event: str, **kv) -> None:                                  # noqa: ANN003
    """숫자·코드만 찍는다 — 이력서 글은 절대 넘기지 않는다."""
    print(f"[resume-fit] {event} " + " ".join(f"{k}={v}" for k, v in kv.items()), file=sys.stderr, flush=True)


# ── 프로필·벡터 ─────────────────────────────────────────

_matcher_cache: tuple[list[str], prof_mod.StackMatcher] | None = None


def _matcher(vocab: list[str]) -> prof_mod.StackMatcher:
    """사전이 같은 목록이면(repository 가 한 시간 들고 있다) 정규식을 다시 만들지 않는다."""
    global _matcher_cache
    if _matcher_cache is None or _matcher_cache[0] is not vocab:
        _matcher_cache = (vocab, prof_mod.StackMatcher(vocab))
    return _matcher_cache[1]


def build_profile(secs: dict[str, str], prefs: dict | None, vocab: list[str]) -> dict:
    """순수 — 판의 다섯 칸 + 관심 분야 → 프로필. (DB 에 쓰는 값과 랭킹이 쓰는 값을 같이 만든다)"""
    matcher = _matcher(vocab)
    text = "\n".join(secs[k] for k in ("intro", "career", "project", "skill"))
    stacks = matcher.find(text)[:80]
    years, entry = prof_mod.career_years(secs["career"])
    p = prefs or {}
    roles = list(p.get("roles") or [])
    regions = list(p.get("regions") or [])
    chunks = prof_mod.chunks(secs, stacks=stacks, years=years, entry=entry, roles=roles)
    lines = prof_mod.resume_lines(secs)
    return {
        "stacks": stacks, "stacks_lc": {s.lower() for s in stacks}, "years": years, "entry": entry,
        "roles": roles, "regions": regions, "edu": secs["edu"],
        "tokens": prof_mod.tokens(" ".join(x["text"] for x in lines)),
        "chunks": chunks, "lines": lines, "n_chunks": len(chunks),
        "long_chunk": prof_mod.has_long_chunk(secs), "extractor_ver": prof_mod.EXTRACTOR_VER,
    }


def cold_reasons(p: dict) -> list[str]:
    out = []
    if len(p["stacks"]) < COLD_MIN_STACKS:
        out.append("few_stacks")
    if not p["long_chunk"]:
        out.append("short_experience")
    return out


def ensure_vectors(uid: int, vid: int, chunks: list[dict]) -> bool:
    """이 판의 벡터가 없으면 로컬 Ollama(bge-m3)로 만든다. 하나라도 있으면 True. 바깥 API 는 없다."""
    if repo.vector_count(uid, vid):
        return True
    rows = []
    for c in chunks:
        emb = embed_query(c["text"])
        if emb is None:
            break                          # Ollama 가 꺼졌거나 느리다 — 다음 요청이 다시 만든다
        rows.append({"chunk_no": c["chunk_no"], "kind": c["kind"], "n_chars": len(c["text"]), "embedding": emb})
    if rows:
        repo.save_vectors(uid, vid, rows, config.settings.embed_model)
    return bool(rows)


def _profile_hash(p: dict) -> str | None:
    s = config.settings
    if not s.review_key_ok:
        return None
    return checks.keyed_hash(s.review_hmac_key, ranking.RECIPE_VER, ",".join(sorted(p["stacks_lc"])),
                             str(p["years"]), str(p["entry"]), ",".join(p["roles"]), ",".join(p["regions"]))


# ── 카드 근거(저장하는 모양) ──────────────────────────────

def _missing_detail(line: dict, p: dict) -> str:
    if "years_short" in line["codes"]:
        return f"공고 {line['need_years']}년 이상 · 이력서 {p['years']}년"
    if line["stacks_missing"] and not line["stacks_met"]:
        return f"{', '.join(line['stacks_missing'][:4])} — 이력서에 안 보여요"
    if "edu_short" in line["codes"]:
        return "학력 칸에 안 보여요"
    return "이력서에 안 보여요"


def card_reasons(card: dict, p: dict, resume_lines: list[dict]) -> dict:
    """카드 한 장의 근거 — 공고 줄(공개 글)·개수·내 이력서 줄 번호. 이력서 글은 넣지 않는다."""
    r, a = card["row"], card["row"]["an"]
    matched = [{"text": x["text"], "kind": "required", "stacks": x["stacks_met"]} for x in a["req"] if x["status"] == "met"]
    matched += [{"text": x["text"], "kind": "preferred", "stacks": x["stacks_met"]} for x in a["pref"] if x["status"] == "met"]
    missing = [{"text": x["text"], "kind": "required", "detail": _missing_detail(x, p)}
               for x in a["req"] if x["status"] == "missing"]
    unknown = [{"text": x["text"], "kind": "required"} for x in a["req"] if x["status"] == "unknown"]
    also = card["also"]
    return {
        "company": {"id": r["company_id"], "name": r["company_name"], "slug": r["company_slug"]},
        "posting": {"key": f"{r['site']}-{r['pid']}", "title": r["title"],
                    "deadline": str(r["deadline"]) if r.get("deadline") else None, "dday": r.get("dday"),
                    "verified_open": r.get("status_source") not in (None, "unknown")},
        "also": ({"key": f"{also['site']}-{also['pid']}", "title": also["title"]} if also else None),
        "coverage": {"required_total": a["req_total"], "required_met": a["req_met"],
                     "required_missing": a["req_missing"], "preferred_total": a["pref_total"],
                     "preferred_met": a["pref_met"]},
        "matched": matched[:MATCHED_MAX], "missing": missing[:MISSING_MAX], "unknown": unknown[:UNKNOWN_MAX],
        "stacks_met": a["stacks_met"][:STACKS_MAX], "stacks_missing": a["stacks_missing"][:STACKS_MAX],
        "resume_lines": [{"section": x["section"], "line_no": x["line_no"]}
                         for x in ranking.best_resume_lines(resume_lines, r)],
    }


def coverage_text(c: dict) -> str:
    t, m = c["required_total"], c["required_met"]
    if not t:
        return "자격요건 줄이 따로 없는 공고예요"
    return f"자격요건 {t}줄 중 {m}줄이 내 경험과 맞아요"


def render_card(position: int, reasons: dict, *, band: str, nudge: bool, secs: dict[str, str]) -> dict:
    """저장한 근거 → 화면 카드. 이력서 줄은 지금 판에서 번호로 다시 꺼낸다(글은 저장하지 않았다)."""
    lines = []
    for x in reasons.get("resume_lines") or []:
        t = prof_mod.line_text(secs, x["section"], x["line_no"])
        if t:
            lines.append({"section": x["section"], "text": t})
    return {
        "position": position, **{k: reasons[k] for k in ("company", "posting", "also", "coverage", "matched", "missing",
                                                          "unknown", "stacks_met", "stacks_missing")},
        "posting_path": f"/jobs/{reasons['posting']['key']}",
        "band": band, "band_label": ranking.BAND_LABEL[band],
        "coverage_text": coverage_text(reasons["coverage"]),
        "resume_lines": lines,
        "nudge": nudge, "nudge_text": ranking.NUDGE_TEXT if nudge else None,
    }


def _response(lst: dict, cards: list[dict], *, cached: bool, cold: list[str] | None = None) -> dict:
    return {"list_id": lst["id"], "version_id": lst["version_id"], "status": lst["status"], "cached": cached,
            "embedded": lst["embedded"], "n_candidates": lst["n_candidates"], "n_passed": lst["n_passed"],
            "filters": lst["filters"], "cold": cold or lst["filters"].get("cold") or [], "compared": COMPARED,
            "cards": cards, "shown_at": lst.get("shown_at")}


# ── 엔드포인트 ──────────────────────────────────────────

def companies(uid: int, rid: int, surface: str = "resume_workspace") -> dict:
    if not repo.resume_owned(uid, rid):
        raise not_found()
    v = repo.latest_version(uid, rid)
    if not v:
        return {"list_id": None, "version_id": None, "status": "no_version", "cached": False, "embedded": False,
                "n_candidates": 0, "n_passed": 0, "filters": {}, "cold": [], "compared": COMPARED, "cards": []}
    secs = _sections(v)
    hit = repo.recent_list(uid, v["id"], ranking.RECIPE_VER, TTL_S)
    if hit:
        cards = [render_card(i["position"], i["reasons"], band=i["reasons"].get("band", "some"), nudge=i["nudge"],
                             secs=secs)
                 for i in hit["items"] if not i["dismissed_at"]]
        return _response(hit, cards, cached=True)

    prefs = account_repo.preferences(uid)
    p = build_profile(secs, prefs, repo.stack_vocab())
    repo.save_profile(uid, rid, v["id"], p)
    meta = {"resume_id": rid, "version_id": v["id"], "surface": surface, "recipe_ver": ranking.RECIPE_VER,
            "embed_model": None, "embedded": False, "profile_hash": _profile_hash(p),
            "n_candidates": 0, "n_passed": 0}
    cold = cold_reasons(p)
    if cold:
        meta.update(status="cold", filters={"cold": cold})
        lid = repo.save_list(uid, meta, [])
        _log("cold", list_id=lid, codes=",".join(cold))
        return _response({**meta, "id": lid}, [], cached=False, cold=cold)

    # 첫 호출 시간(2026-12-09 29초): 이력서 벡터(로컬 bge-m3, 모델이 식어 있으면 수 초)는 공고 읽기·줄 판정과 상관이
    # 없다 — 벡터를 옆 스레드에서 만드는 동안 공고를 읽고 줄을 판정한 뒤, 벡터가 끝나면 묶은 공고의 코사인만 잰다.
    # 결과는 예전 한 줄 흐름(벡터 → candidates 한 쿼리 → pick)과 같다(ranking.prepare + finish = pick).
    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(ensure_vectors, uid, v["id"], p["chunks"])
        rows = repo.candidates_plain()
        prep = ranking.prepare(rows, p, applied_refs=repo.applied_refs(uid),
                               dismissed_companies=repo.dismissed_companies(uid))
        embedded = fut.result()
    sims = repo.similarities(uid, v["id"], [r["id"] for r in prep["folded"]]) if embedded else {}
    picked = ranking.finish(prep, p, sims=sims, nudged_companies=repo.nudged_companies(uid))
    tasks = repo.main_tasks([c["row"]["id"] for c in picked["cards"]])
    items = []
    for c in picked["cards"]:
        c["row"]["main_tasks"] = tasks.get(c["row"]["id"], "")
        reasons = card_reasons(c, p, p["lines"]) | {"band": c["band"]}
        items.append({"position": c["position"], "company_id": c["row"]["company_id"], "job_id": c["row"]["id"],
                      "group_job_ids": c["row"]["group_ids"], "ranks": c["ranks"], "band": c["band"],
                      "codes": c["codes"], "reasons": reasons, "nudge": c["nudge"],
                      "nudge_trigger": c["nudge_trigger"]})
    meta.update(status="ok" if items else "empty", embedded=embedded,
                embed_model=config.settings.embed_model if embedded else None,
                n_candidates=picked["n_candidates"], n_passed=picked["n_passed"], filters=picked["filters"])
    lid = repo.save_list(uid, meta, items)
    _log("list", list_id=lid, cards=len(items), nudges=sum(i["nudge"] for i in items),
         candidates=picked["n_candidates"], passed=picked["n_passed"], embedded=int(embedded))
    cards = [render_card(i["position"], i["reasons"], band=i["band"], nudge=i["nudge"], secs=secs) for i in items]
    return _response({**meta, "id": lid, "shown_at": None}, cards, cached=False)


EVENT_COLUMN = {"click": "clicked_at", "dismiss": "dismissed_at"}


def event(uid: int, lid: int, position: int, action: str) -> dict:
    it = repo.item(uid, lid, position)
    if not it:
        raise not_found()
    if action in EVENT_COLUMN:
        repo.mark(uid, it["id"], EVENT_COLUMN[action])
        return {"ok": True}
    if action == "apply":
        out = repo.apply_from_card(uid, it, lid, position)
        if out["status"] == "missing":
            raise not_found()
        return {"ok": True, "application_id": out["application_id"], "created": out["status"] == "created"}
    raise fail(400, "bad_request", "요청 형식이 올바르지 않습니다")


def cleanup() -> int:
    return repo.delete_old_lists(RETENTION_DAYS)
