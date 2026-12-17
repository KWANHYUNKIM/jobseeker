"""공고 줄 모으기 — all_jobs_enriched.json 의 자격요건·우대사항을 서비스와 같은 규칙(posting_lines)으로 자른다."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.features.resume_fit import techcanon
from app.features.resume_fit.ranking import posting_lines

from .model import norm

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "jd-viewer" / "public" / "all_jobs_enriched.json"
OUT = REPO / "backend" / "var" / "ai_check_learn"
CHARS = 200


def line_hash(text: str) -> str:
    return hashlib.sha1(norm(text).encode("utf-8")).hexdigest()[:16]


def has_tech(text: str, stacks: list[str]) -> bool:
    return bool(techcanon.occurrences(techcanon.norm(text), [s for s in stacks if s]))


def load_lines(path: Path = SOURCE) -> dict[str, dict]:
    """같은 문장(정규화)은 한 줄로 — 회사 공통 문구가 수백 번 되풀이되기 때문이다."""
    jobs = json.loads(path.read_text("utf-8"))
    out: dict[str, dict] = {}
    for j in jobs:
        company = (j.get("company") or "").strip()
        seen = (j.get("first_seen_at") or j.get("posted_date") or "")[:10]
        stacks = j.get("tech_stack") or []
        for section, field in (("req", "qualifications"), ("pref", "preferences")):
            for t in posting_lines(j.get(field) or "", None, CHARS):
                h = line_hash(t)
                row = out.get(h)
                if row is None:
                    out[h] = {"h": h, "text": t, "section": section, "company": company, "seen": seen,
                              "tech": has_tech(t, stacks), "n": 1}
                else:
                    row["n"] += 1
                    if seen and (not row["seen"] or seen < row["seen"]):
                        row["seen"] = seen
    return out
