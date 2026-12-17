"""한 회차 — 출처마다 모으고, 정하고, 기록하고, 공개 파일을 다시 쓴다. careers.cycle 이 하루 한 번 부른다."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid

from . import clinic_pairs, decide, edition, ig_caption, judge, publish, resumes, store, youtube

EVERY_S = 24 * 3600
LAST = store.DIR / "last_run.txt"
RESUMES_EVERY_S = 7 * 24 * 3600
LAST_RESUMES = store.DIR / "last_resumes.txt"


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


def experts() -> dict:
    """첨삭 자료 순환(작업 스케줄러가 하루 한 번) — 새 이력서·포트폴리오 영상의 자막만 받아(영상은 받지 않는다) 전문가
    전→후 짝을 뽑고, 주 1회 공개 이력서를 찾아 받는다. 짝의 GPT 선별·블라인드 채점은 에이전트 단계다(docs/resume-ai-design.md).
    """
    store.DIR.mkdir(parents=True, exist_ok=True)
    store.RAW.mkdir(parents=True, exist_ok=True)
    items = store.items()
    # 새 영상은 여기서도 모은다(수집·판정만) — 하루 한 번 도는 once() 는 careers.cycle 이 부르는데 그 작업이 꺼져 있을 수 있다.
    # 공개(publish)는 하지 않는다.
    collected = _source("youtube", youtube.collect, items, judge._ollama_up())
    done = clinic_pairs.seen()
    urls = [v["url"] for v in items.values()
            if v.get("source") == "youtube" and v.get("topic") in ("resume", "portfolio")
            and v.get("status") in ("published", "shadow") and v["id"].split(":", 1)[1] not in done
            and not any(store.RAW.glob(f"{v['id'].split(':', 1)[1]}*.vtt"))]
    out: dict = {"new_videos": collected["new"], "captions_asked": len(urls)}
    if urls and shutil.which("yt-dlp"):
        subprocess.run(["yt-dlp", "--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "ko",
                        "--sub-format", "vtt", "--sleep-requests", "3", "-o", str(store.RAW / "%(id)s.%(ext)s"), *urls],
                       timeout=3600, check=False, capture_output=True)
    out["pairs"] = clinic_pairs.run()
    try:
        weekly = time.time() - float(LAST_RESUMES.read_text()) >= RESUMES_EVERY_S
    except (FileNotFoundError, ValueError):
        weekly = True
    if weekly and resumes.token():
        resumes.discover()
        out["resumes"] = len([x for x in resumes.collect() if "chars" in x])
        LAST_RESUMES.write_text(str(time.time()))
    out["purged"] = ig_caption.purge_raw()
    return out


def maybe() -> None:
    """careers.cycle 이 회차마다 부른다 — 하루 한 번만 돈다."""
    if due():
        once()
