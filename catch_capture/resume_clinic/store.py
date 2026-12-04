"""이력서 첨삭의 런타임 데이터 자리와 읽고 쓰기 — 전부 `var/resume_clinic/` 아래(커밋 안 함)."""
from __future__ import annotations

import json
import os
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.paths import VAR_DIR, VIEWER_PUBLIC

KST = timezone(timedelta(hours=9))
DIR = VAR_DIR / "resume_clinic"
ITEMS = DIR / "items.json"          # { id: Item } — 정본
RUNS = DIR / "runs.jsonl"           # 수집 회차 기록
AUDIT = DIR / "audit.jsonl"         # 주간 표본 점검(사람 판정)
DECISIONS = DIR / "decisions"       # <연도>.jsonl — 결정 이유(캡션 원문은 넣지 않는다)
EDITIONS = DIR / "editions"         # <연도>.json
EVAL = DIR / "eval"                 # latest.json · history.jsonl
RAW = DIR / "raw"                   # 캡션 원문(판정용, 30일 뒤 지운다) — 공개하지 않는다
OPTOUT = DIR / "optout.json"        # 삭제 요청 — 채널 id·영상 id·게시물 코드
HOLD = DIR / "HOLD"                 # 있으면 새로 공개하지 않는다(멈춤 스위치)
CHANNELS = DIR / "channels.json"    # 따라갈 유튜브 채널(시드에서 만든다)
PUBLIC = VIEWER_PUBLIC / "resume_clinic"

GROUPS = ["AI/ML", "백엔드", "프론트엔드", "DevOps/인프라", "데이터", "모바일", "펌웨어/임베디드",
          "풀스택", "보안", "QA", "게임"]
COMMON = "공통"
TOPICS = ["resume", "portfolio", "cover_letter", "posting", "interview"]

_lock = threading.Lock()


def now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def today() -> date:
    return datetime.now(KST).date()


def window_from(d: date | None = None) -> date:
    """보여 줄 날짜의 시작 — max(2026-01-01, 오늘 − 12개월). 해가 바뀌어도 화면이 비지 않는다."""
    d = d or today()
    try:
        back = d.replace(year=d.year - 1)
    except ValueError:                      # 2/29
        back = d.replace(year=d.year - 1, day=28)
    return max(date(2026, 1, 1), back)


def load_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def append_jsonl(p: Path, row: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with _lock, p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def items() -> dict[str, dict]:
    return load_json(ITEMS, {})


def save_items(d: dict[str, dict]) -> None:
    save_json(ITEMS, d)


def trace(item_id: str, step: str, result: str, codes: list[str] | None = None, detail: str = "",
          year: int | None = None) -> None:
    """결정 이유 한 줄. detail 은 120자까지 — 캡션 원문을 넣지 않는다."""
    append_jsonl(DECISIONS / f"{year or today().year}.jsonl", {
        "ts": now(), "id": item_id, "step": step, "result": result,
        "codes": codes or [], "detail": (detail or "")[:120]})


def traces_of(item_id: str) -> list[dict]:
    out: list[dict] = []
    for f in sorted(DECISIONS.glob("*.jsonl")):
        out += [r for r in read_jsonl(f) if r.get("id") == item_id]
    return out


def held() -> bool:
    return HOLD.exists()


def optout() -> set[str]:
    return set(load_json(OPTOUT, []))
