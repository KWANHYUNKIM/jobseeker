"""맞춤순 — '나에게 맞는 공고부터'. 공고를 숨기지 않고 순서만 바꾼다.

기준(프로필)은 **관심 분야 + 내가 쓴 이력서**다. 이력서를 새로 쓰거나 고치면 프로필 문장이 바뀌고, 다음 요청부터
순서가 알아서 그 이력서 쪽으로 바뀐다(캐시 키가 프로필 문장의 해시라서).

점수 = 임베딩 유사도(bge-m3, 공고 벡터와 같은 모델·정규화) + 칩 일치 가산점(직군·경력·지역·규모·기술).
임베딩이 없는 공고나 Ollama 가 꺼진 때는 가산점만으로 줄 세운다(빠지는 공고는 없다).
"""
from __future__ import annotations

import hashlib
import threading
import time

from app.features.account import repository as account_repo
from app.features.fit import repository
from app.features.search.embedding import embed_query

W_ROLE, W_CAREER, W_REGION, W_SIZE, W_STACK, STACK_CAP = 0.12, 0.08, 0.04, 0.04, 0.04, 0.12
NO_SIM = 0.30                      # 임베딩이 없는 공고의 바탕 유사도(대략 하위권)
TTL_S = 15 * 60
RESUME_CHARS = 2500

_cache: dict[int, tuple[str, float, dict]] = {}
_lock = threading.Lock()


def profile_text(prefs: dict | None, resumes: list[dict]) -> tuple[str, str]:
    """(프로필 문장, 기준) — 기준은 'resume+prefs' · 'prefs' · 'resume' · 'none'."""
    p = prefs or {}
    parts = []
    if p.get("roles"):
        parts.append(f"희망 직군: {', '.join(p['roles'])} 개발자")
    if p.get("careers"):
        parts.append(f"경력: {', '.join(p['careers'])}")
    if p.get("regions"):
        parts.append(f"근무 지역: {', '.join(p['regions'])}")
    if p.get("sizes"):
        parts.append(f"회사 규모: {', '.join(p['sizes'])}")
    if p.get("stacks"):
        parts.append(f"기술: {', '.join(p['stacks'])}")
    has_prefs = bool(parts)
    # 가장 최근에 쓴 이력서 하나 — 제목과 본문(메모 칸)
    resume = ""
    for r in sorted(resumes, key=lambda r: str(r.get("created_at") or ""), reverse=True):
        body = " ".join(x for x in (r.get("title"), r.get("note")) if x)
        if body.strip():
            resume = body.strip()[:RESUME_CHARS]
            break
    if resume:
        parts.append(f"이력서: {resume}")
    basis = ("resume+prefs" if has_prefs else "resume") if resume else ("prefs" if has_prefs else "none")
    return "\n".join(parts), basis


def _bonus(row: dict, p: dict) -> tuple[float, list[str]]:
    why, b = [], 0.0
    if p.get("roles") and set(row["roles"] or []) & set(p["roles"]):
        b += W_ROLE
        why.append("직군")
    if p.get("careers") and row["career_bucket"] in p["careers"]:
        b += W_CAREER
        why.append("경력")
    if p.get("regions") and row["region"] in p["regions"]:
        b += W_REGION
        why.append("지역")
    if p.get("sizes") and row["company_size"] in p["sizes"]:
        b += W_SIZE
        why.append("규모")
    if p.get("stacks"):
        n = len({s.lower() for s in p["stacks"]} & set(row["stacks_lc"] or []))
        if n:
            b += min(STACK_CAP, W_STACK * n)
            why.append(f"기술 {n}")
    return b, why


def rank_rows(rows: list[dict], prefs: dict | None) -> list[dict]:
    """점수 높은 순. 같은 점수면 id 큰(최근) 순 — 순수 함수라 테스트한다."""
    p = prefs or {}
    out = []
    for r in rows:
        b, why = _bonus(r, p)
        sim = r["sim"] if r["sim"] is not None else NO_SIM
        out.append({"id": r["id"], "key": f"{r['site']}-{r['pid']}", "url": r["url"], "slug": r["company_slug"],
                    "score": round(float(sim) + b, 4), "why": why})
    out.sort(key=lambda x: (-x["score"], -x["id"]))
    return out


def ranking(uid: int) -> dict:
    prefs = account_repo.preferences(uid)
    resumes = account_repo.resumes(uid)
    text, basis = profile_text(prefs, resumes)
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    with _lock:
        hit = _cache.get(uid)
        if hit and hit[0] == h and time.time() - hit[1] < TTL_S:
            return hit[2]
    emb = embed_query(text) if text else None
    rows = repository.active_with_similarity(emb)
    ranked = rank_rows(rows, prefs)
    out = {"basis": basis, "embedded": emb is not None, "profile_hash": h,
           "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "items": ranked}
    with _lock:
        _cache[uid] = (h, time.time(), out)
    return out


def public_ranking(uid: int, limit: int) -> dict:
    """화면이 직접 줄 세울 때 쓰는 가벼운 판 — 키·url·회사·점수만(이유 낱말 포함)."""
    r = ranking(uid)
    return {k: r[k] for k in ("basis", "embedded", "profile_hash", "generated_at")} | {
        "n": len(r["items"]),
        "items": [[x["key"], x["url"], x["slug"], x["score"], x["why"]] for x in r["items"][:limit]],
    }


def order_ids(uid: int) -> list[int] | None:
    r = ranking(uid)
    return [x["id"] for x in r["items"]] if r["basis"] != "none" else None
