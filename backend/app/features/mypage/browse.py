"""③ 지원할 곳 보기 설정(시안 v5) — 모든 공고 판정(044)을 거르고(판정·범위·목표 규모) 줄 세우고(판정·점수·마감·새 공고·맞춤)
묶어서(판정·회사·지원 방식·직군·안 묶음) 돌려준다. 묶음마다 앞쪽 몇 줄만 화면 요약(PlanJob 꼴 — 지원 큐의 줄·지원 준비
서랍을 그대로 쓴다)으로 채우고, '펼치기'는 only=<묶음> 으로 그 묶음만 더 받는다. 판정은 요청 안에서 하지 않는다(표만 읽는다).
"""
from __future__ import annotations

import threading

from app.features.auto_apply import adapters
from app.features.mypage import job_stars
from app.features.mypage import repository as repo
from app.features.resume_gap import screen

BANDS = ("high", "mid", "low", "none")
BAND_TEXT = {"high": "유력", "mid": "보통", "low": "어려움", "none": "보류"}
BAND_HINT = {"high": "필수 요건을 대부분 채웠어요", "mid": "빈칸 몇 개만 메우면 돼요", "low": "경력 연수·다른 직군·필수 요건에 막혀요",
             "none": "공고 글이 짧아 판정을 미뤘어요"}
SORTS = ("band", "score", "deadline", "new", "fit")
GROUPS = ("band", "company", "adapter", "role", "none")
SCOPES = ("all", "star")
SIZES = ("대기업", "중견기업", "중소기업")
PER_GROUP = 5
MAX_LIMIT = 50
FAR = 10 ** 6
_ROWS: dict[tuple, tuple] = {}                                      # (회원, 규모) → (판정이 끝난 시각, 행)
_ROWS_LOCK = threading.Lock()
_ROWS_MAX = 64


def _rows(uid: int, size: str | None, run: dict) -> list[dict]:
    """판정 표는 판정 워커가 돌 때만 바뀐다 — 끝난 시각이 같으면 읽어 둔 행을 쓴다(16,370건 읽기 300ms → 0).
    행은 호출마다 얕게 복사해 넘긴다(browse 가 _apply 를 단다)."""
    stamp = run.get("finished_at")
    key = (uid, size)
    with _ROWS_LOCK:
        hit = _ROWS.get(key)
    if hit and stamp is not None and hit[0] == stamp:
        return [dict(r) for r in hit[1]]
    rows = repo.verdict_rows(uid, size)
    with _ROWS_LOCK:
        _ROWS[key] = (stamp, rows)
        while len(_ROWS) > _ROWS_MAX:
            _ROWS.pop(next(iter(_ROWS)))
    return [dict(r) for r in rows]


def _apply(r: dict) -> dict:
    if "_apply" not in r:
        r["_apply"] = adapters.describe(r["url"])
    return r["_apply"]


def _band_rank(b: str) -> int:
    return BANDS.index(b)


def _sort_key(sort: str, fit: dict[str, int]):                       # noqa: ANN202
    def deadline(r: dict) -> int:
        return r["dday"] if r["dday"] is not None and not r["always_open"] else FAR

    if sort == "score":
        return lambda r: (-(r["v_score"] or 0), _band_rank(r["v_band"]))
    if sort == "deadline":
        return lambda r: (deadline(r), _band_rank(r["v_band"]))
    if sort == "new":
        return lambda r: (-(r["first_seen_at"].timestamp() if r["first_seen_at"] else 0), _band_rank(r["v_band"]))
    if sort == "fit":
        return lambda r: (fit.get(r["key"], FAR), _band_rank(r["v_band"]))
    return lambda r: (_band_rank(r["v_band"]), -(r["v_score"] or 0), deadline(r))


def _group_of(group: str, r: dict) -> tuple[str, str]:
    if group == "band":
        return r["v_band"], BAND_TEXT[r["v_band"]]
    if group == "company":
        return f"c{r['company_id']}", r["company"]
    if group == "adapter":
        a = _apply(r)
        return a["group"], a["label"]
    if group == "role":
        role = (r["roles"] or ["기타"])[0]
        return role, role
    return "all", "전체"


def item(r: dict, starred: set[str], fit: dict[str, int]) -> dict:
    """화면 줄(PlanJob 꼴). 빈칸은 공고 줄 글 대신 비는 기술 이름으로 — 줄 글은 상세 화면이 다시 견준다."""
    gaps = [" · ".join(g["stacks"][:2]) for g in (r["v_gaps"] or []) if g.get("stacks")]
    brief = {k: v for k, v in r.items() if not k.startswith("v_") and k not in ("_apply", "first_seen_at")}
    return {**brief, "starred": r["key"] in starred, "why": [], "fit_rank": fit.get(r["key"]), "apply": _apply(r),
            "verdict": {"band": r["v_band"], "label": screen.LABELS.get(r["v_band"]),
                        "reason": screen.REASON_SHORT.get(r["v_reason"] or ""), "gaps": list(dict.fromkeys(gaps))[:3],
                        "gap_count": r["v_gap_count"]}}


def browse(uid: int, *, scope: str = "all", bands: tuple[str, ...] = ("high", "mid"), sort: str = "band",
           group: str = "band", size: str | None = None, only: str | None = None, offset: int = 0,
           limit: int = PER_GROUP) -> dict:
    limit = max(1, min(limit, MAX_LIMIT))
    run = repo.verdict_run(uid) or {}
    rows = _rows(uid, size if size in SIZES else None, run)
    applied = {a["ref_id"] for a in repo.applications(uid) if a["ref_kind"] == "job" and a["ref_id"]}
    stars = set(job_stars.read(uid)["keys"])
    rows = [r for r in rows if r["key"] not in applied and (scope != "star" or r["key"] in stars)]
    counts = {b: 0 for b in BANDS}
    for r in rows:
        counts[r["v_band"]] += 1
    rows = [r for r in rows if r["v_band"] in bands]
    fit: dict[str, int] = {}
    if sort == "fit":
        from app.features.fit import service as fit_service
        try:
            fit = {x["key"]: i for i, x in enumerate(fit_service.ranking(uid)["items"])}
        except Exception:                                               # noqa: BLE001 — 임베딩이 꺼지면 판정순으로
            sort = "band"
    rows.sort(key=_sort_key(sort, fit))

    groups: dict[str, dict] = {}
    for r in rows:
        key, label = _group_of(group, r)
        g = groups.setdefault(key, {"key": key, "label": label, "n": 0, "bands": {b: 0 for b in BANDS}, "_rows": []})
        g["n"] += 1
        g["bands"][r["v_band"]] += 1
        g["_rows"].append(r)
    order = list(groups.values())
    if group == "band":
        order.sort(key=lambda g: _band_rank(g["key"]))
    elif group in ("company", "adapter", "role"):
        order.sort(key=lambda g: (-g["bands"]["high"], -g["bands"]["mid"], -g["n"]))
    if only is not None:
        order = [g for g in order if g["key"] == only]
    out = []
    for g in order if only is not None else order[:40]:
        shown = g.pop("_rows")[offset:offset + limit] if only is not None else g.pop("_rows")[:limit]
        if group == "band":
            g["hint"] = BAND_HINT[g["key"]]
        g["items"] = [item(r, stars, fit) for r in shown]
        out.append(g)
    return {"counts": counts, "total": sum(counts.values()), "shown": len(rows), "groups": out, "n_groups": len(order),
            "judged_s": run.get("judged_at_s"), "version_seq": run.get("version_seq"), "status": run.get("status"),
            "scope": scope, "sort": sort, "group": group, "bands": list(bands), "size": size}
