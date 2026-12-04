"""한 회차 — 출처마다 모으고, 정하고, 기록하고, 공개 파일을 다시 쓴다. careers.cycle 이 하루 한 번 부른다."""
from __future__ import annotations

import time
import uuid

from . import decide, edition, ig_caption, judge, publish, store, youtube

EVERY_S = 24 * 3600
LAST = store.DIR / "last_run.txt"


def due() -> bool:
    try:
        return time.time() - float(LAST.read_text()) >= EVERY_S
    except (FileNotFoundError, ValueError):
        return True


def _source(name: str, fn, items: dict, use_llm: bool) -> dict:
    run = {"run_id": uuid.uuid4().hex[:10], "source": name, "started": store.now(), "ok": True,
           "collected": 0, "new": 0, "rule_pass": 0, "judged": 0, "published": 0, "rejected": 0,
           "quarantined": 0, "shadow": 0, "errors": []}
    known = set(items)
    try:
        found, errs = fn(known)
    except Exception as e:  # noqa: BLE001
        found, errs = [], [f"{type(e).__name__}: {e}"[:200]]
        run["ok"] = False
    run["errors"] = errs[:20]
    run["collected"] = run["new"] = len(found)
    for it in found:
        it["first_seen"] = store.now()
        it["edition_year"] = int((it.get("published_on") or str(store.today().year))[:4])
        store.trace(it["id"], "collect", "pass", [name, it.get("date_source") or "-"], f"{name} 수집")
        d = decide.decide(it, use_llm=use_llm)
        if d["status"] != "rejected" or not str(d.get("reason_code", "")).startswith("X-"):
            run["rule_pass"] += 1
        if d.get("llm"):
            run["judged"] += 1
        run[d["status"]] = run.get(d["status"], 0) + 1
        if name == "instagram":
            d.pop("caption", None)          # 캡션 원문은 raw/(30일)에만 — 정본 항목에는 남기지 않는다
        items[it["id"]] = d
        store.save_items(items)
    run["finished"] = store.now()
    if errs and not found:
        run["ok"] = False
    store.append_jsonl(store.RUNS, run)
    return run


def once(sources: tuple[str, ...] = ("youtube", "instagram")) -> list[dict]:
    store.DIR.mkdir(parents=True, exist_ok=True)
    LAST.write_text(str(time.time()))
    use_llm = judge._ollama_up()
    items = store.items()
    runs = []
    if "youtube" in sources:
        runs.append(_source("youtube", youtube.collect, items, use_llm))
    if "instagram" in sources:
        runs.append(_source("instagram", ig_caption.collect, items, use_llm))
    ig_caption.purge_raw()
    try:
        edition.build(store.today().year)
        print(publish.write())
    except Exception as e:  # noqa: BLE001 — 공개를 못 해도 지난 파일이 남는다
        print(f"publish skipped: {e}")
    for r in runs:
        print(f"[{r['source']}] new {r['new']} · pub {r['published']} · shadow {r['shadow']} · q {r['quarantined']} · x {r['rejected']} · err {len(r['errors'])}")
    return runs


def maybe() -> None:
    """careers.cycle 이 회차마다 부른다 — 하루 한 번만 돈다."""
    if due():
        once()
