"""이력서 판 → 프로필(코드만) — 기술·경력 연수·신입 여부·벡터 묶음·이력서 줄. 모델을 부르지 않는다.

- 기술: 공고 기술 사전(job_facet.stacks 에 실제로 나온 표기)과 글자를 맞춘다 — 공고 쪽과 같은 낱말이라야
  '맞는 기술'을 셀 수 있다(R1_ranking §11).
- 경력 연수: 경력 칸의 기간(2021.03 ~ 2023.08, 2020년 3월 - 현재 …)을 겹침 없이 합친 개월 ÷ 12.
  기간을 하나도 못 읽으면 '모름'(None) — 지어내지 않는다. 경력 칸이 비었으면 신입.
- 벡터 묶음(≤5): 프로필 한 줄 + 경력·프로젝트 묶음 ≤4(각 700자) — R1_ranking §2. 앞에 이메일·전화·주소 같은
  신원 정보는 가린다. 학력 칸(학교 이름)과 연락처 칸은 묶음에 넣지 않는다.
- 이력서 줄: 카드에 '내 경험에서 맞는 줄'로 인용할 후보(소개·경력·프로젝트·기술). 연락처 칸은 여기에 없다.

여기 함수는 전부 순수 함수다(DB·네트워크 없음) — 테스트가 그대로 부른다.
"""
from __future__ import annotations

import datetime as dt
import re

from app.features.resume_fit import techcanon
from app.features.resume_review import checks


def mask_pii(text: str) -> str:
    """이메일·전화(checks.mask_pii)에 더해 주소 링크도 가린다 — 벡터·인용 어디에도 신원·링크가 실리지 않게."""
    return checks._URL.sub(lambda m: "□" * len(m.group(0)), checks.mask_pii(text))  # noqa: SLF001

EXTRACTOR_VER = "p1"
CHUNK_MAX = 700
PROFILE_MAX = 2000
CHUNKS_MAX = 4               # 경력·프로젝트 묶음(프로필 줄을 빼고)
LONG_CHUNK = 200             # 콜드 스타트: 경력·프로젝트 글이 합쳐 이만큼은 있어야 한다(R1_ranking §8 의 변형, 제안값)
LINE_MIN = 8
SECTIONS_FOR_LINES = ("intro", "career", "project", "skill")

# ── 기술 사전 맞추기 ─────────────────────────────────────

_ASCII = re.compile(r"^[\x00-\x7f]+$")


def _term_pattern(term: str) -> re.Pattern | None:
    t = term.strip().lower()
    if len(t) < 2 and t not in ("c", "r"):
        return None
    if _ASCII.match(t):
        # 앞뒤가 영문·숫자·+#. 가 아니어야 한다 — 'java' 가 'javascript' 안에서, 'c' 가 'c++' 안에서 걸리지 않게.
        return re.compile(rf"(?<![a-z0-9+#.]){re.escape(t)}(?![a-z0-9+#]|\.[a-z0-9])")
    return re.compile(re.escape(t))


class StackMatcher:
    """공고 기술 사전 → 글 안의 기술 이름(사전 표기). 짧은 이름(C·R·Go·TS)은 기술 문맥일 때만(techcanon.SHORT).

    별칭 표(`techcanon`)를 같이 쓴다 — '스프링부트'·'SpringBoot' 라고 적어도 사전의 'Spring Boot' 로 잡히고, 'Spring Boot'
    를 적으면 사전의 'Spring' 도 같이 잡힌다(IMPLIES). 같은 열쇠의 사전 표기가 여럿이면(React·React.js) 앞의 하나만."""

    def __init__(self, vocab: list[str]):
        seen: dict[str, str] = {}
        for v in vocab:
            k = (v or "").strip()
            if k and k.lower() not in seen:
                seen[k.lower()] = k
        self.terms = [(lc, disp, p) for lc, disp in seen.items() if (p := _term_pattern(disp))]
        self.by_key: dict[str, str] = {}
        for _, disp, _ in self.terms:
            self.by_key.setdefault(techcanon.key(disp), disp)

    def find(self, text: str) -> list[str]:
        low = techcanon.norm(text)
        spans = techcanon.claimed(low)
        first: dict[str, int] = {}
        for s, _, k in spans:
            first.setdefault(k, s)
        hits: list[tuple[int, int, str]] = []
        for k, pos in first.items():
            # 사전에 없는 표의 기술도 잡는다(표기는 표의 화면 이름) — '전자정부프레임워크' 가 공고 칩 사전에 없어도
            # 그 이력서는 '전자정부 표준프레임워크' 줄의 근거다(대표 확인 2026-12-09).
            disp = self.by_key.get(k) or techcanon.display(k)
            hits.append((pos, -len(disp), disp))
            for imp in techcanon.IMPLIES.get(k, ()):
                d2 = self.by_key.get(imp)
                if d2:
                    hits.append((pos, -len(d2), d2))
        for lc, disp, pat in self.terms:
            if techcanon.key(disp) in techcanon.ALIASES or lc not in low:
                continue
            for m in pat.finditer(low):
                if not any(s <= m.start() and m.end() <= e for s, e, _ in spans):
                    hits.append((m.start(), -len(disp), disp))
                    break
        hits.sort()
        out, seen = [], set()
        for _, _, d in hits:
            k = techcanon.key(d)
            if k not in seen:
                seen.add(k)
                out.append(d)
        return out


# ── 경력 연수 ────────────────────────────────────────────

_DATE = r"((?:19|20)\d{2})(?:\s*(?:[.\-/]|년)\s*(\d{1,2})(?!\d)\s*월?)?"
_NOW = r"(현재|재직\s*중|재직|진행\s*중|now|present)"
_RANGE = re.compile(rf"{_DATE}\s*(?:~|∼|–|—|-|부터|to)\s*(?:{_DATE}|{_NOW})", re.IGNORECASE)
_TOTAL = re.compile(r"(?:총\s*경력|경력\s*총|총)\s*(\d{1,2})\s*년")


def career_months(text: str, today: dt.date | None = None) -> int | None:
    """경력 칸의 기간을 겹침 없이 합친 개월 수. 기간이 하나도 없으면 None."""
    today = today or dt.date.today()
    now_m = today.year * 12 + today.month - 1
    spans: list[tuple[int, int]] = []
    for m in _RANGE.finditer(text or ""):
        y1, m1, y2, m2, now = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        mo1 = int(m1) if m1 else 1
        if not 1 <= mo1 <= 12:
            continue
        start = int(y1) * 12 + mo1 - 1
        if now:
            end = now_m
        else:
            mo2 = int(m2) if m2 else 12
            if not 1 <= mo2 <= 12:
                continue
            end = min(int(y2) * 12 + mo2 - 1, now_m)
        if end < start or start > now_m:
            continue
        spans.append((start, end))
    if not spans:
        return None
    spans.sort()
    total, cur_s, cur_e = 0, spans[0][0], spans[0][1]
    for s, e in spans[1:]:
        if s <= cur_e + 1:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s + 1
            cur_s, cur_e = s, e
    total += cur_e - cur_s + 1
    return total


def career_years(career: str, today: dt.date | None = None) -> tuple[int | None, bool | None]:
    """(경력 햇수, 신입 여부). 경력 칸이 비었으면 (0, True). 기간도 '총 N년'도 없으면 (None, None)."""
    if not (career or "").strip():
        return 0, True
    months = career_months(career, today)
    if months is None:
        m = _TOTAL.search(career)
        if not m:
            return None, None
        years = int(m.group(1))
    else:
        years = months // 12
    return years, years == 0


# ── 벡터 묶음 ────────────────────────────────────────────

_BULLET = re.compile(r"^\s*(?:[-•·*▪○◦●■□▶>]|\d{1,2}[.)])\s*")


def _blocks(text: str) -> list[str]:
    """빈 줄로 나누고, 빈 줄이 없으면 머리 줄(글머리표 없는 줄)이 새 묶음을 연다."""
    text = (text or "").strip()
    if not text:
        return []
    if re.search(r"\n\s*\n", text):
        parts = re.split(r"\n\s*\n", text)
    else:
        parts, cur = [], []
        for line in text.splitlines():
            if cur and line.strip() and not _BULLET.match(line):
                parts.append("\n".join(cur))
                cur = []
            cur.append(line)
        if cur:
            parts.append("\n".join(cur))
    return [p.strip() for p in parts if p.strip()]


def chunks(sections: dict[str, str], *, stacks: list[str], years: int | None, entry: bool | None,
           roles: list[str]) -> list[dict]:
    """벡터로 만들 글 ≤5개: [{chunk_no, kind, text}]. 신원 정보는 가리고, 학력·연락처 칸은 넣지 않는다."""
    head = []
    if roles:
        head.append(f"희망 직군: {', '.join(roles)} 개발자")
    if entry:
        head.append("경력: 신입")
    elif years is not None:
        head.append(f"경력: {years}년")
    if stacks:
        head.append(f"기술스택: {', '.join(stacks)}")
    intro = mask_pii((sections.get("intro") or "").strip())[:300]
    if intro:
        head.append(intro)
    skill = mask_pii((sections.get("skill") or "").strip())[:300]
    if skill and not stacks:
        head.append(skill)
    out: list[dict] = []
    if head:
        out.append({"chunk_no": 0, "kind": "profile", "text": "\n".join(head)[:PROFILE_MAX]})
    n = 0
    for kind in ("career", "project"):
        for b in _blocks(sections.get(kind) or ""):
            if n >= CHUNKS_MAX:
                break
            t = mask_pii(b)[:CHUNK_MAX]
            if len(t) < 30:
                continue
            n += 1
            out.append({"chunk_no": n, "kind": kind, "text": t})
    return out


def has_long_chunk(sections: dict[str, str]) -> bool:
    """경험 글이 넉넉한가 — 경력·프로젝트 칸을 합쳐 LONG_CHUNK 자 이상(묶음 하나로 재면 짧게 나눠 쓴 이력서가 걸린다)."""
    return sum(len(b) for k in ("career", "project") for b in _blocks(sections.get(k) or "")) >= LONG_CHUNK


# ── 이력서 줄(카드에 인용할 후보) ─────────────────────────

def resume_lines(sections: dict[str, str]) -> list[dict]:
    """[{section, line_no, text}] — 줄 번호는 그 칸의 splitlines() 순번. 글머리표는 벗기고 신원 정보는 가린다."""
    out = []
    for sec in SECTIONS_FOR_LINES:
        for i, raw in enumerate((sections.get(sec) or "").splitlines()):
            t = _BULLET.sub("", raw).strip()
            if len(t) >= LINE_MIN:
                out.append({"section": sec, "line_no": i, "text": mask_pii(t)[:200]})
    return out


def line_text(sections: dict[str, str], section: str, line_no: int) -> str | None:
    """저장해 둔 (칸, 줄 번호) → 지금 그 판의 그 줄. 연락처 칸은 돌려주지 않는다."""
    if section not in SECTIONS_FOR_LINES:
        return None
    lines = (sections.get(section) or "").splitlines()
    if not 0 <= line_no < len(lines):
        return None
    t = _BULLET.sub("", lines[line_no]).strip()
    # 화면 인용은 본인에게만 보인다 — 이메일·전화만 가리고 주소 링크(서비스 도메인 등)는 그대로 둔다(대표 확인 2026-12-09,
    # "monitor.□□□" 로 보이던 것). 벡터로 가는 글(mask_pii)은 링크까지 가린 그대로다.
    return checks.mask_pii(t)[:200] if len(t) >= LINE_MIN else None


# ── 낱말(줄 맞추기용) ────────────────────────────────────

_TOKEN = re.compile(r"[a-z][a-z0-9+#.]*[a-z0-9+#]|[a-z]|[가-힣]{2,}")
_PARTICLES = ("에서는", "으로는", "에서", "으로", "에게", "까지", "부터", "하고", "이나", "이며", "이고", "에는",
              "을", "를", "이", "가", "은", "는", "의", "에", "와", "과", "로", "도", "만")
STOP = frozenset((
    "경험", "경험이", "이상", "관련", "있는", "있으신", "있으며", "능력", "우대", "업무", "개발", "경력", "가능", "가능한",
    "활용", "이해", "기반", "사용", "대한", "위한", "통한", "보유", "보유하신", "지식", "사항", "필수", "자격", "요건",
    "수행", "하신", "해본", "하는", "합니다", "있습니다", "했습니다", "주세요", "분을", "분이", "모집", "담당", "역량",
    "원활한", "커뮤니케이션", "등의", "등을", "또는", "및", "년", "신입", "학력", "무관", "이력서", "기타", "능숙",
    "and", "or", "the", "with", "of", "in", "to", "for", "a", "an", "experience", "years", "year", "skills",
    "knowledge", "strong", "ability", "plus", "preferred", "required",
))


def _stem(t: str) -> str:
    if t[0] >= "가":
        for p in _PARTICLES:
            if t.endswith(p) and len(t) > len(p) + 1:
                return t[: -len(p)]
    return t


def tokens(text: str) -> set[str]:
    out = set()
    for t in _TOKEN.findall((text or "").lower()):
        s = _stem(t)
        if len(s) >= 2 and s not in STOP:
            out.add(s)
    return out
