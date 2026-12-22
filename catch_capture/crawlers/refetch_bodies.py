"""본문이 비거나 잘려 저장된 모집중 공고를 다시 받아 채운다.

크롤러는 처음 본 공고만 상세를 받는다. 그때 본문이 비면(그림 공고인데 OCR 이 꺼져 있었다, 목록 API 에
본문이 없었다, 응답이 이상했다) 빈 본문 그대로 '수집함'이 되어 다시는 안 받는다. 그래서 회차마다
통합 직전에 여기를 돌려(crawl_all.refill_bodies) 빈 공고를 출처마다 조금씩 다시 받는다.
  · 잡코리아·사람인·캐치(dev)·게임잡·인크루트: 본문이 포스터 한 장인 공고가 많다 — 이미지 공고면 OCR.
    2026-12 까지 tesseract 가 PATH·한국어 데이터 없이 '켜짐'으로 보여 OCR 이 조용히 실패했다.
  · 토스: 메타 이름이 바뀌어("(채용홈페이지) Job Description을…") 본문이 전부 비었다.
  · 슈퍼루키: 검색 API 의 custom_field 가 대개 비어 상세 페이지에서 받는다.
고친 규칙으로 다시 받아, 이미지 공고면 OCR 을 돌린다. **누적본 jobs.json 과 정본 DB 를 둘 다** 고친다 —
aggregate 가 회차마다 jobs.json 을 DB 로 다시 쓰므로 DB 만 고치면 다음 회차에 되돌아간다.
jobs.json 은 크롤러가 같은 회차에 쓰고 있을 수 있어 저장 직전에 다시 읽어 고친 공고만 덮는다.
섹션은 빈 칸만 채운다. 요청 사이 1.5초(지터)를 둔다. 다시 받아도 못 채운 공고는
var/refetch_bodies.json 에 시각을 적어 RETRY_HOURS 동안 다시 묻지 않는다(회차마다 같은 공고만 묻지 않게).

    python -m crawlers.refetch_bodies all --limit 30      # 회차가 부르는 모양
    python -m crawlers.refetch_bodies saramin --limit 300
    python -m crawlers.refetch_bodies gamejob
    python -m crawlers.refetch_bodies saramin --reocr     # OCR 을 고친 뒤 이미 OCR 한 공고를 다시 읽는다
    python -m crawlers.refetch_bodies remote --resplit    # 칸 규칙을 고친 뒤 저장된 본문을 다시 나눈다(받지 않음, 아무 사이트)
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # catch_capture 루트

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

from core.paths import VAR_DIR
from crawlers.jobs_common import (
    OCR_AVAILABLE, build_jd_sections, extract_img_urls, is_image_only, jitter, ocr_images, save_jobs_json,
)

SECTIONS = ("main_tasks", "qualifications", "preferences", "benefits")
TARGETS = ("saramin", "jobkorea", "dev", "gamejob", "incruit", "superookie", "toss")
LEDGER = VAR_DIR / "refetch_bodies.json"
RETRY_HOURS = 24
FLUSH_EVERY = 20


def _fetcher(target: str):
    """→ (DB site, pid 앞머리, jobs.json 폴더 앞머리, fetch_jd). fetch_jd(pid, referer) → (원문 HTML, 본문 글)."""
    if target == "jobkorea":
        from crawlers.crawl_jobkorea import fetch_jd
        return "jobkorea", "", "jobkorea", fetch_jd
    if target == "saramin":
        from crawlers.crawl_saramin import fetch_jd
        return "saramin", "", "saramin", fetch_jd
    if target == "dev":
        from crawlers.crawl_dev import fetch_jd
        return "dev", "", "dev", fetch_jd
    if target == "gamejob":
        from crawlers.crawl_boards import gamejob_fetch_jd
        return "boards", "gamejob:", "boards", gamejob_fetch_jd
    if target == "incruit":
        from crawlers.crawl_boards import incruit_fetch_jd
        return "boards", "incruit:", "boards", incruit_fetch_jd
    if target == "superookie":
        from crawlers.crawl_boards import superookie_fetch_jd
        return "boards", "superookie:", "boards", superookie_fetch_jd
    if target == "toss":
        from crawlers.kr_portals import toss_fetch_jd
        return "ats", "toss:", "ats", toss_fetch_jd
    raise SystemExit(f"지원하지 않는 사이트: {target} (가능: {', '.join(TARGETS)}, all)")


def _blank(v: str | None) -> bool:
    """빈 칸 — 게임잡 그림 공고는 자격요건 칸에 자리표시 '-' 하나가 들어가 있다."""
    return not (v or "").strip("- \n")


def _job_pid(j: dict) -> str:
    return str(j.get("pid") or j.get("gno") or j.get("rec_idx") or "")


def _load_ledger() -> dict[str, str]:
    try:
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_ledger(ledger: dict[str, str]) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")


def _flush(patches: dict[Path, dict[str, tuple[str, dict, bool]]]) -> int:
    """고친 공고만 jobs.json 에 덮는다 — 저장 직전에 파일을 다시 읽어 크롤러가 그사이 더한 공고를 지우지 않게."""
    for f, by_pid in patches.items():
        jobs = json.loads(f.read_text(encoding="utf-8"))
        for j in jobs:
            if (p := by_pid.get(_job_pid(j))) is None:
                continue
            full, new, redo = p
            if redo or len(full) > len(j.get("full_jd") or ""):
                j["full_jd"] = full
            for k, v in new.items():
                if redo or _blank(j.get(k)):
                    j[k] = v
        save_jobs_json(f.parent, jobs)
    n = len(patches)
    patches.clear()
    return n


def run(site: str, min_len: int = 400, limit: int = 1000, use_ocr: bool = True,
        retry_hours: float = RETRY_HOURS, reocr: bool = False) -> dict:
    from store.db.conn import cursor
    db_site, pid_prefix, folder, fetch_jd = _fetcher(site)
    # 게임잡 그림 공고는 칸이 비어 있지 않을 수 있다 — 그림 옆 지원 링크 몇 줄이 '주요업무' 칸을
    # 차지했다. 그래서 칸 조건 없이 아직 OCR 안 한 공고를 다 보고, 그림 공고로 판정돼 OCR 이 된 것만
    # 고치되 칸은 OCR 글로 갈아 끼운다(redo). 글로 된 게임잡 공고는 건드리지 않는다.
    # reocr 은 이미 OCR 한 공고를 같은 방식(redo)으로 통째 갈아 끼운다.
    redo = site == "gamejob" or reocr
    if reocr:
        target_sql = "coalesce(j.full_jd,'') LIKE '%%[이미지 OCR]%%' AND length(coalesce(j.full_jd,'')) < %s"
        max_len = 10 ** 9
    else:
        target_sql = ("length(coalesce(j.full_jd,'')) < %s AND coalesce(j.full_jd,'') NOT LIKE '%%[이미지 OCR]%%'"
                      + ("" if redo else """
                          AND coalesce(j.main_tasks,'') = ''
                          AND btrim(coalesce(j.qualifications,''), '- ') = ''
                          AND coalesce(j.preferences,'') = ''"""))
        max_len = max(min_len, 1500) if redo else min_len
    with cursor(autocommit=True) as cur:
        cur.execute(f"""SELECT j.id, j.pid, j.url, coalesce(j.full_jd,'') AS jd
                          FROM job j JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
                         WHERE j.site = %s AND j.pid LIKE %s AND {target_sql}
                         ORDER BY j.first_seen_at DESC""",
                    (db_site, pid_prefix + "%", max_len))
        found = cur.fetchall()
    ledger = _load_ledger()
    cutoff = (datetime.now() - timedelta(hours=retry_hours)).isoformat(timespec="seconds")
    rows = [r for r in found if reocr or ledger.get(f"{db_site}:{r['pid']}", "") < cutoff][:limit]
    base = Path(__file__).resolve().parent.parent / "screenshots"
    where: dict[str, list[Path]] = {}
    for f in base.glob(f"{folder}_*/jobs.json"):
        for j in json.loads(f.read_text(encoding="utf-8")):
            where.setdefault(_job_pid(j), []).append(f)
    patches: dict[Path, dict[str, tuple[str, dict, bool]]] = {}
    fixed = ocr_n = failed = files_n = 0
    for i, r in enumerate(rows, 1):
        key = f"{db_site}:{r['pid']}"
        ledger[key] = datetime.now().isoformat(timespec="seconds")
        try:
            html, text = fetch_jd(r["pid"], referer=r["url"])
        except Exception as e:                                  # noqa: BLE001
            failed += 1
            print(f"  [{i}/{len(rows)}] {r['pid']} 실패: {type(e).__name__}: {e}", flush=True)
            time.sleep(jitter(1500) / 1000)
            continue
        full = text or ""
        ocred = False
        if use_ocr and OCR_AVAILABLE and is_image_only(html, text):
            ocr = ocr_images(extract_img_urls(html), referer=r["url"])
            if ocr:
                full = (full + "\n\n[이미지 OCR]\n" + ocr).strip()
                ocr_n += 1
                ocred = True
        time.sleep(jitter(1500) / 1000)
        if redo and not ocred:
            continue
        parts = build_jd_sections(None, full)
        if redo:
            new = {k: parts.get(k) or "" for k in SECTIONS}     # 링크가 차지한 칸까지 OCR 글로 갈아 끼운다
        else:
            new = {k: parts[k] for k in SECTIONS if parts.get(k)}
        if not redo and len(full) <= len(r["jd"]) + 50 and not new:
            print(f"  [{i}/{len(rows)}] {r['pid']} 여전히 빈 본문({len(full)}자)", flush=True)
            continue
        with cursor() as cur:
            if redo or len(full) > len(r["jd"]):
                cur.execute("UPDATE job SET full_jd = %s WHERE id = %s", (full, r["id"]))
            for k, v in new.items():
                only_blank = "" if redo else f" AND btrim(coalesce({k}, ''), '- ') = ''"
                cur.execute(f"UPDATE job SET {k} = %s WHERE id = %s{only_blank}", (v, r["id"]))
        for f in where.get(str(r["pid"]), []):
            patches.setdefault(f, {})[str(r["pid"])] = (full, new, redo)
        ledger.pop(key, None)
        fixed += 1
        print(f"  [{i}/{len(rows)}] {r['pid']} {len(r['jd'])} → {len(full)}자 {sorted(new)}", flush=True)
        if fixed % FLUSH_EVERY == 0:
            files_n += _flush(patches)
            _save_ledger(ledger)
    files_n += _flush(patches)
    _save_ledger(ledger)
    print(f"[{site}] 빈 본문 {len(found)}건(이번 {len(rows)}건) 중 {fixed}건 채움(OCR {ocr_n}, 실패 {failed})"
          f" · jobs.json {files_n}회 갱신", flush=True)
    return {"pending": len(found), "checked": len(rows), "fixed": fixed, "ocr": ocr_n, "failed": failed}


def resplit(site: str) -> dict:
    """세 칸이 다 빈 모집중 공고의 저장된 본문을 지금 규칙(build_jd_sections)으로 다시 나눠 빈 칸만 채운다."""
    from store.db.conn import cursor
    with cursor(autocommit=True) as cur:
        cur.execute("""SELECT j.id, j.pid, coalesce(j.full_jd,'') AS jd
                          FROM job j JOIN job_state s ON s.job_id = j.id AND s.status = 'active'
                         WHERE j.site = %s AND length(coalesce(j.full_jd,'')) >= 50
                           AND coalesce(j.main_tasks,'') = ''
                           AND btrim(coalesce(j.qualifications,''), '- ') = ''
                           AND coalesce(j.preferences,'') = ''""", (site,))
        rows = cur.fetchall()
    base = Path(__file__).resolve().parent.parent / "screenshots"
    where: dict[str, list[Path]] = {}
    for f in base.glob(f"{site}_*/jobs.json"):
        for j in json.loads(f.read_text(encoding="utf-8")):
            where.setdefault(_job_pid(j), []).append(f)
    patches: dict[Path, dict[str, tuple[str, dict, bool]]] = {}
    fixed = 0
    for r in rows:
        parts = build_jd_sections(None, r["jd"])
        if not any(parts.get(k) for k in ("main_tasks", "qualifications", "preferences")):
            continue
        new = {k: parts[k] for k in SECTIONS if parts.get(k)}
        with cursor() as cur:
            for k, v in new.items():
                cur.execute(f"UPDATE job SET {k} = %s WHERE id = %s AND btrim(coalesce({k}, ''), '- ') = ''", (v, r["id"]))
        for f in where.get(str(r["pid"]), []):
            patches.setdefault(f, {})[str(r["pid"])] = (r["jd"], new, False)
        fixed += 1
    files_n = _flush(patches)
    print(f"[{site}] 칸 없는 공고 {len(rows)}건 중 {fixed}건 다시 나눔 · jobs.json {files_n}개 갱신", flush=True)
    return {"checked": len(rows), "fixed": fixed}


def run_all(limit: int = 30, use_ocr: bool = True) -> dict[str, dict]:
    """출처마다 limit 건씩. 한 출처가 실패해도 나머지는 돈다."""
    if use_ocr and not OCR_AVAILABLE:
        print("[!] OCR 을 못 써서 그림 공고는 이번에도 못 채운다 — jobs_common 경고를 보라", flush=True)
    out: dict[str, dict] = {}
    for site in TARGETS:
        try:
            out[site] = run(site, limit=limit, use_ocr=use_ocr)
        except Exception as e:                                  # noqa: BLE001
            print(f"[{site}] 재수집 실패: {type(e).__name__}: {e}", flush=True)
            out[site] = {"error": f"{type(e).__name__}: {e}"}
    return out


if __name__ == "__main__":
    a = _sys.argv[1:]
    site = a[0] if a else "saramin"
    limit = int(a[a.index("--limit") + 1]) if "--limit" in a else 1000
    use_ocr = "--no-ocr" not in a
    if "--resplit" in a:
        resplit(site)
    elif site == "all":
        run_all(limit=limit, use_ocr=use_ocr)
    else:
        run(site, limit=limit, use_ocr=use_ocr, reocr="--reocr" in a)
