"""독취사 합격·지원 스펙(var/careers/dokchi_specs.jsonl) → 정본 DB `career_spec`(039).

    python -m store.ingest.dokchi            # 바뀐 것만 쓴다(content_hash)
    python -m store.ingest.dokchi --dry-run  # 몇 건인지만
    python -m store.ingest.dokchi --full     # 전부 다시 쓴다(규칙을 고친 뒤)

독취사 회차(careers.dokchi)가 끝날 때마다 부른다 — 실패해도 회차는 그대로 끝난다.
회사 유형·회사 키는 커리어 후기(store.ingest.careers)와 같은 규칙으로 매겨 두 표를 같이 자를 수 있게 한다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys as _sys
from datetime import date
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent.parent))

from careers.dokchi import SPECS  # noqa: E402
from careers.jobkorea_pass import SPECS as JK_SPECS  # noqa: E402
from core.normalize import company as norm  # noqa: E402
from store.ingest.careers import _h, _upsert, company_type  # noqa: E402

SOURCES = (SPECS, JK_SPECS)                    # 독취사 · 잡코리아 합격자소서 — 같은 모양의 기록이다(article 로 구분)
_YEAR = re.compile(r"(?<!\d)(20\d{2}|\d{2})\s*(?:년|상반기|하반기)")      # '10월' 은 해가 아니다


def year_of(period: str | None) -> int | None:
    """'2024년 하반기' · '18년 상반기' · '2019하반기' → 해. 두 자리는 2000년대로 본다."""
    m = _YEAR.search(period or "")
    if not m:
        return None
    y = int(m.group(1))
    y = y + 2000 if y < 100 else y
    return y if 2000 <= y <= date.today().year + 1 else None


def _num(v, lo: float, hi: float, cast=float):
    try:
        x = cast(float(v))
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


def speaking(v: str | None) -> str | None:
    """말하기 점수 표기를 맞춘다 — 오픽은 대문자('ih'→'IH'), 토스는 'Lv6'('lv6'·'레벨6'·'Level 6')."""
    if not v:
        return None
    s = re.sub(r"\s|\.", "", v)
    lv = re.fullmatch(r"(?:lv|level|레벨)(\d)", s, re.I)
    return f"Lv{lv.group(1)}" if lv else s.upper()


def spec_row(r: dict) -> dict:
    co = r.get("company")
    ctype, _ = company_type(co, None)
    row = {"article": str(r["article"]), "source": r.get("src") or "dokchi", "board": int(r["menu"]), "stage": r.get("stage"),
           "period": r.get("period"),
           "year": year_of(r.get("period")), "company": co, "company_key": norm(co) if co else None,
           "company_type": ctype, "grp": r.get("group"), "role": r.get("role"), "job_family": r.get("job_family"),
           "hire_type": r.get("hire_type"), "hire_guess": bool(r.get("hire_guess")),
           "school_type": r.get("school_type"), "school_region": r.get("school_region"), "national": r.get("national"),
           "major": r.get("major"),
           "gpa": _num(r.get("gpa"), 1.5, 4.5), "gpa_max": _num(r.get("gpa_max"), 4.0, 4.5), "toeic": _num(r.get("toeic"), 100, 990, int),
           "speaking": speaking(r.get("speaking")), "certs": [c for c in r.get("certs") or [] if isinstance(c, str)],
           "intern": r.get("intern"), "abroad": r.get("abroad"), "activities": r.get("activities"),
           "parttime": r.get("parttime"), "filled_by_llm": list(r.get("llm") or []), "opinions": r.get("opinions"),
           "extras": r.get("extras") or None,
           "collected_on": r.get("at")}
    row["content_hash"] = _h({k: v for k, v in row.items()})
    return row


def rows() -> list[dict]:
    """같은 글이 두 번 있으면(다시 읽기 전·후) 뒤의 것을 쓴다."""
    out: dict[str, dict] = {}
    for path in SOURCES:
        for line in path.read_text("utf-8").splitlines() if path.exists() else []:
            if line.strip():
                r = json.loads(line)
                out[str(r["article"])] = spec_row(r)
    return list(out.values())


def sync(*, dry_run: bool = False, full: bool = False) -> dict:
    specs = rows()
    counts = {"specs": len(specs)}
    if dry_run:
        return counts
    from store.db import conn as store_conn
    with store_conn.cursor() as cur:
        counts["written"] = _upsert(cur, "career_spec", "article", specs, full=full, json_cols=("opinions", "extras"))
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    print(json.dumps(sync(dry_run=a.dry_run, full=a.full), ensure_ascii=False))


if __name__ == "__main__":
    main()
