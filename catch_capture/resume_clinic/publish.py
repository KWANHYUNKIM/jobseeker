"""공개 파일 — `jd-viewer/public/resume_clinic/` (docs 적재가 /api/docs 로 옮긴다). 우리가 쓴 칸만 나간다.

- index.json: 공개 카드(캡션 원문·개인 계정 이름·조회수·판정 내부값은 나가지 않는다)
- editions/<연도>.json: 연도판(카드 id 는 공개 카드인 것만)
비정상 실행 막기: 공개 카드가 0개가 되거나 지난번보다 30% 넘게 줄면 쓰지 않는다(docs 적재가 사라진 파일을 지운다).
"""
from __future__ import annotations

from . import store

PUBLIC_FIELDS = ("id", "source", "url", "title", "channel", "published_on", "duration_s", "groups", "topic",
                 "takeaway", "takeaway_basis")


def public_items(items: dict[str, dict]) -> list[dict]:
    wf = store.window_from().isoformat()
    out = []
    for it in items.values():
        if it.get("status") != "published" or (it.get("published_on") or "") < wf:
            continue
        row = {k: it.get(k) for k in PUBLIC_FIELDS}
        if it.get("source") == "instagram" and it.get("channel_kind") != "brand":
            row["channel"] = None
        out.append(row)
    out.sort(key=lambda r: r.get("published_on") or "", reverse=True)
    return out


def write(force: bool = False) -> dict:
    items = store.items()
    rows = public_items(items)
    prev = store.load_json(store.PUBLIC / "index.json", {})
    n_prev = len(prev.get("items", []))
    if not force:
        if not rows:
            raise RuntimeError("publish refused: 0 public items")
        if n_prev and len(rows) < n_prev * 0.7:
            raise RuntimeError(f"publish refused: {n_prev} → {len(rows)} (>30% drop)")
    year = store.today().year
    store.save_json(store.PUBLIC / "index.json", {"schema_version": 1, "generated_at": store.now(), "year": year,
                                                 "window_from": store.window_from().isoformat(), "items": rows})
    public_ids = {r["id"] for r in rows}
    for f in store.EDITIONS.glob("*.json"):
        ed = store.load_json(f, {})
        for ss in ed.get("groups", {}).values():
            for s in ss:
                s["card_ids"] = [i for i in s.get("card_ids", []) if i in public_ids]
        store.save_json(store.PUBLIC / "editions" / f.name, ed)
    return {"public": len(rows), "prev": n_prev}
