"""빈칸 화면 계산 — 순수 함수(DB·네트워크 없음). 판정은 맞는 회사 카드와 **같은 함수**(ranking.analyze_posting)를 쓴다.

공고 하나(41_gap_plan v1):
- 줄마다 ✓ 근거 있음(met) · ○ 이력서에 안 보임(missing) · ? 확인 못함(unknown). '?' 는 빈칸이라고 부르지 않는다.
- 경력 햇수·학력은 '지원 조건' 칸(conditions)으로만 — 배울 것·프로젝트가 붙지 않는다. 기술과 햇수가 한 줄에 있으면
  기술 부분은 줄로, 햇수 부분은 조건으로 나눈다.
- ○ 줄마다 배울 것(guide·roles·강의·책, ≤3)과 근거가 될 프로젝트(공고당 ≤3: guide drill 먼저, 없으면 틀).
- ✓ 줄에는 그 줄을 증명하는 내 이력서 줄 하나(줄 번호 → 지금 판에서 다시 꺼낸 글, 화면에만).

직무 전체(v1b): 직군 × 경력 구간의 모집중·묶은 공고에서 기술마다 몇 건·몇 곳이 적었나. N<30 은 비율 없이 개수만,
N<10 은 보이지 않는다(대표 2026-12-09 "건수 + 비율 같이").
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from collections import Counter
from collections.abc import Callable

from app.features.resume_fit import profile as prof_mod
from app.features.resume_fit import ranking, techcanon
from app.features.resume_gap import content, line_guide, templates

GAP_VER = "g1"
PROJECTS_MAX = 3
LEARN_MAX = 3
COMPARED = "이력서 글과 공고 글을 줄마다 비교했어요. 합격을 뜻하지 않아요."
ROLE_SHARE_MIN = 30
ROLE_SHOW_MIN = 10
ROLE_SKILLS_MAX = 20

_YEAR_CODES = {"years_ok", "years_short", "entry_ok"}
_EDU_CODES = {"edu_ok", "edu_short"}
_STACK_CODES = {"stack_match", "stack_missing", "stack_partial"}
# 자격요건 칸에 섞여 있는 우대 줄('Preferred …', 'Nice-to-have …', '… 경험자 우대') — 필수 분모에 넣지 않는다.
_PREF_HINT = re.compile(r"\bpreferred\b|nice[\s-]*to[\s-]*have|\bbonus\b|\ba\s+plus\b|우대|가산점|있으면\s*좋|환영", re.I)
_MUST_HINT = re.compile(r"\bmandatory\b|\bmust\b|\brequired\b|필수", re.I)
_ENROLL = re.compile(r"재학|휴학|졸업\s*예정|currently\s+(?:pursuing|enrolled)|enrolled|expected\s+to\s+graduate", re.I)
_STILL = re.compile(r"재학|휴학|졸업\s*예정|수료\s*예정|현재|present|expected", re.I)
_EDU_END = re.compile(r"[~\-–]\s*(20\d{2})[.\-/년\s]*(\d{1,2})?")


def line_kind(kind: str, text: str) -> str:
    """칸 이름보다 줄 문구가 이긴다 — 자격요건 칸의 'Nice-to-have …' 는 우대다('필수'·mandatory 가 같이 있으면 그대로)."""
    if kind == "required" and _PREF_HINT.search(text) and not _MUST_HINT.search(text):
        return "preferred"
    return kind


def enroll_status(text: str, edu: str, today: dt.date | None = None) -> tuple[str, str] | None:
    """'재학생'·'currently pursuing' 조건 → (상태, 설명). 재학 조건이 아니면 None.
    학력 칸에 재학·졸업예정이 보이면 met, 끝난 날짜가 모두 지났으면 missing, 알 수 없으면 unknown."""
    if not _ENROLL.search(text):
        return None
    if _STILL.search(edu or ""):
        return "met", "학력 칸에 재학·졸업예정이 보여요"
    today = today or dt.date.today()
    ends = [dt.date(int(y), int(m or 12), 1) for y, m in _EDU_END.findall(edu or "") if 1 <= int(m or 12) <= 12]
    if ends and max(ends) < today:
        last = max(ends)
        return "missing", f"재학생 조건 · 이력서 학력은 {last.year}.{last.month:02d} 졸업으로 보여요"
    return "unknown", "재학생 조건 · 학력 칸에 재학 여부가 안 보여요"


def line_hash(text: str) -> str:
    """공고 줄의 열쇠 — 정규화한 글의 sha256 앞 16자(공고 글은 공개 글이라 키 없는 해시로 충분하다)."""
    return hashlib.sha256(content.line_norm(text).encode("utf-8")).hexdigest()[:16]


def _years_detail(x: dict, p: dict) -> str:
    if "entry_ok" in x["codes"]:
        return "신입도 받는 줄이에요"                       # '신입 또는 경력 2년 이상' — 햇수를 견주지 않는다(D2)
    if x.get("need_years") is None:
        return ""
    if p.get("years") is None:
        return f"공고 {x['need_years']}년 이상 · 경력 칸의 기간을 적으면 셀 수 있어요"
    return f"공고 {x['need_years']}년 이상 · 이력서 기간 합 {p['years']}년"


def _edu_detail(x: dict) -> str:
    return "학력 칸에 보여요" if "edu_ok" in x["codes"] else "학력 칸에 안 보여요"


# 범주 요건 → 하위 기술(공고 줄이 범주로 묻고 예시를 괄호에 단 경우: 'RDBMS(Oracle 등)'). 예시는 필수가 아니다.
CATEGORIES: tuple[tuple[re.Pattern, tuple[str, ...]], ...] = (
    (re.compile(r"rdbms|관계형\s*(?:db|데이터베이스)|\bsql\s*db", re.I),
     ("MySQL", "PostgreSQL", "Oracle", "MSSQL", "MariaDB")),
    (re.compile(r"nosql", re.I), ("Redis", "MongoDB", "DynamoDB", "Cassandra", "Elasticsearch")),
    (re.compile(r"(?:퍼블릭\s*)?클라우드|public\s*cloud|cloud\s*(?:환경|platform)", re.I), ("AWS", "GCP", "Azure")),
    (re.compile(r"ci\s*/\s*cd", re.I), ("Jenkins", "GitHub Actions", "GitLab CI", "Argo CD")),
    (re.compile(r"메시지\s*(?:큐|브로커)|message\s*(?:queue|broker)", re.I), ("Kafka", "RabbitMQ", "SQS")),
    (re.compile(r"컨테이너|container", re.I), ("Docker", "Kubernetes")),
)


# 함축 — 요건 기술이 경력 문장에 더 구체적인 이름으로 나오면 그것도 그 기술을 쓴 근거다(GitHub Actions 배포 ⊃ Git).
IMPLIES: dict[str, tuple[str, ...]] = {
    "git": ("GitHub", "GitLab", "Bitbucket", "GitHub Actions"),
    "docker": ("Docker Compose",),
    "linux": ("Ubuntu", "CentOS", "Amazon Linux", "Debian"),
    "javascript": ("TypeScript",),
    "restapi": ("Spring Boot", "Spring MVC", "Spring", "FastAPI", "Django", "Flask", "Express", "NestJS"),
    "http": ("Spring Boot", "Spring MVC", "Spring", "FastAPI", "Django", "Flask", "Express", "NestJS"),
}

# 개념 요건 — 기술 이름 없이 '서비스 개발·배포 경험' 을 묻는 줄은 운영·배포한 서비스가 나오는 경력·프로젝트 문장이 근거다.
_SERVICE_REQ = re.compile(r"(?:B2[BC]|웹|서비스)[^,]{0,24}(?:개발|배포|운영)|서비스\s*(?:개발|배포|운영)", re.I)
_SERVICE_MINE = re.compile(r"배포|운영|플랫폼|출시|런칭|서비스|\.(?:kr|com|io|net)\b", re.I)


# 활동형 요건(블로그·오픈소스·발표)은 그 활동이 나오는 문장만, 깊이 요건(실행계획·튜닝)은 그 깊이나 결과 수치가 나오는 문장만 강한 근거다.
_ACTIVITY = line_guide.ACTIVITY
_ACTIVITY_MINE = re.compile(r"블로그|blog|velog|tistory|medium|오픈\s*소스|open\s*source|기여|contribut|PR\s*merged|발표|컨퍼런스|세미나|스터디|강연|기고", re.I)
_DEPTH = re.compile(r"실행\s*계획|튜닝|최적화|장애\s*대응|성능\s*개선|query\s*plan|tuning|optimi[sz]", re.I)
_DEPTH_MINE = re.compile(r"실행\s*계획|튜닝|최적화|장애|성능|인덱스|쿼리|explain|\d+\s*(?:ms|%|배|초|분)", re.I)


_DEPTH_NAMES = ((r"실행|plan", "실행계획"), (r"튜닝|tuning", "튜닝"), (r"최적화|optimi", "최적화"),
                (r"장애", "장애 대응"), (r"성능", "성능 개선"))


def depth_name(word: str) -> str:
    """깊이어(정규식에 걸린 낱말)의 화면용 이름 — 'optimiz' 같은 매칭 어간이 문장에 새지 않게."""
    return next((name for rx, name in _DEPTH_NAMES if re.search(rx, word, re.I)), "깊이 있는 경험")


def concept_proof(text: str, p: dict, secs: dict) -> dict | None:
    if not _SERVICE_REQ.search(text):
        return None
    lines = sorted(p.get("lines") or [], key=lambda ln: not re.search(r"\.(?:kr|com|io|net)\b", ln["text"]))
    for ln in lines:
        if ln["section"] in ("career", "project") and _SERVICE_MINE.search(ln["text"]) and not line_guide.is_list_line(ln["text"]):
            t = prof_mod.line_text(secs, ln["section"], ln["line_no"])
            if t:
                return {"section": ln["section"], "text": t}
    return None


def implied_members(stacks: list[str]) -> list[str]:
    return [m for s in stacks for m in IMPLIES.get(techcanon.key(s), ())]


def category_members(text: str) -> list[str]:
    return [m for rx, ms in CATEGORIES if rx.search(text) for m in ms]


def line_counts(lines: list[dict]) -> dict:
    """칸마다 줄 수 — met 은 경력·프로젝트로 보인 줄만, ev 는 기술 칸에만 있는 줄(근거 약함). 판정·카드·섹션 머리가 같은 셈을 쓴다."""
    out = {}
    for k in ("required", "preferred"):
        xs = [it for it in lines if it["kind"] == k]
        out[k] = {"total": len(xs), "met": sum(it["status"] == "met" and not it["evidence_only"] for it in xs),
                  "ev": sum(it["status"] == "met" and it["evidence_only"] for it in xs),
                  "missing": sum(it["status"] == "missing" for it in xs),
                  "unknown": sum(it["status"] == "unknown" for it in xs)}
    return out


def split_line(x: dict) -> tuple[dict | None, list[dict]]:
    """analyze_line 결과 → (줄 부분, 조건들). 줄 부분의 상태는 기술(또는 낱말 겹침)만으로 다시 정한다.
    햇수와 학력이 한 줄에 같이 있으면 조건이 둘이다('컴퓨터공학 학사 이상, 경력 3년 이상' — D8)."""
    codes = set(x["codes"])
    conds: list[dict] = []
    if codes & _YEAR_CODES or x.get("need_years") is not None:
        conds.append({"kind": "years", "status": "missing" if "years_short" in codes else
                      ("met" if codes & {"years_ok", "entry_ok"} else "unknown")})
    if codes & _EDU_CODES:
        conds.append({"kind": "edu", "status": "missing" if "edu_short" in codes else "met"})
    if codes & _STACK_CODES:
        st = "met" if "stack_match" in codes and not ({"stack_missing", "stack_partial"} & codes) else "missing"
        return {"status": st, "partial": "stack_partial" in codes}, conds
    if conds:
        return None, conds
    return {"status": "met" if "req_line_match" in codes else "unknown", "partial": False}, []


def proof_line(x: dict, p: dict, secs: dict, sections: tuple[str, ...] | None = None) -> dict | None:
    """✓ 줄을 증명하는 내 이력서 줄 하나 — 그 줄의 맞는 기술이 든 경력·프로젝트 줄 먼저, 없으면 낱말이 가장 많이 겹치는 줄.
    sections 를 주면 그 칸의 줄만 본다(강한 근거는 경력·프로젝트 문장으로만 — 화면 인용이 판정을 증명하게)."""
    want = x.get("stacks_met") or []
    ltok = prof_mod.tokens(x["text"])
    best = None
    for i, ln in enumerate(p.get("lines") or []):
        if sections and ln["section"] not in sections:
            continue
        if sections and ((want and not techcanon.mentioned(ln["text"], want)) or line_guide.is_list_line(ln["text"])):
            continue
        s = 3 * len(techcanon.mentioned(ln["text"], want)) if want else 0
        s += len(prof_mod.tokens(ln["text"]) & ltok)
        if ln["section"] in ("career", "project"):
            s += 1
        if s >= 2 and (best is None or (-s, i) < best[0]):
            best = ((-s, i), ln)
    if not best:
        return None
    ln = best[1]
    t = prof_mod.line_text(secs, ln["section"], ln["line_no"])
    return {"section": ln["section"], "text": t} if t else None


def build_view(row: dict, p: dict, secs: dict, docs: dict, market: dict | None = None,
               kind_of: Callable[[str, str, bool], str] | None = None) -> dict:
    """공고 한 건 + 프로필 → 화면 몸통(상태·줄·조건·프로젝트·셈·빈칸 순서). docs = {guide: (slug, posting)|None,
    role: (id, item)|None, lectures: index|None, books: index|None}. market = 회원 직군·경력 구간의 role_counts 결과
    (+ role·career) — 있으면 빈칸 무리 안을 시장 빈도·회사 수로 줄 세운다(R4 §4), 없으면 공고 순서.
    kind_of(글, 칸, 기술 있음) → hard|soft|info(ai_check_learn 줄 종류 분류기) — 주면 줄마다 type 을 단다."""
    an = ranking.analyze_posting(row, p, limit=None, chars=ranking.GAP_LINE_CHARS)
    key = f"{row['site']}-{row['pid']}"
    roles = list(row.get("roles") or []) or list(p.get("roles") or [])
    guide = docs.get("guide")
    role = docs.get("role")
    lines, conditions = [], []
    seen: set[tuple[str, str]] = set()
    line_stacks: set[str] = set()
    for section, xs in (("required", an["req"]), ("preferred", an["pref"])):
        for x in xs:
            kind = line_kind(section, x["text"])
            h = line_hash(x["text"])
            body, conds = split_line(x)
            line_stacks.update(techcanon.key(s) for s in x["stacks_met"] + x["stacks_missing"] + x.get("stacks_alt", []))
            for cond in conds:
                status, detail = cond["status"], _years_detail(x, p) if cond["kind"] == "years" else _edu_detail(x)
                if cond["kind"] == "edu" and (enr := enroll_status(x["text"], p.get("edu") or "")):
                    status, detail = enr
                conditions.append({"hash": h, "kind": cond["kind"], "line_kind": kind, "text": x["text"],
                                   "status": status, "detail": detail, "need": x.get("need_years")})
            if not body:
                continue
            item = {"hash": h, "kind": kind, "text": x["text"], "status": body["status"], "partial": body["partial"],
                    "or_line": bool(x.get("or_line")), "stacks_met": x["stacks_met"], "stacks_missing": x["stacks_missing"],
                    "stacks_alt": x.get("stacks_alt", []), "quote": None, "learn": [], "project": None,
                    "no_material": False, "evidence_only": False, "tier": None, "rank": None,
                    "type": kind_of(x["text"], "req" if section == "required" else "pref", bool(x["stacks_met"] or x["stacks_missing"]))
                    if kind_of else None}
            members = category_members(x["text"])
            cat = proof_line({**x, "stacks_met": members}, p, secs, ("career", "project")) if members else None
            miss = x.get("stacks_missing") or []
            via_missing = None
            if not cat and body["status"] == "missing" and miss and all(implied_members([s]) for s in miss):
                via = [proof_line({**x, "stacks_met": implied_members([s])}, p, secs, ("career", "project")) for s in miss]
                if all(via):                                   # 'REST API' 를 Spring Boot 로 API 를 만든 경력 문장이 채운다
                    cat = via_missing = via[0]
                    item["stacks_missing"] = []
            if not cat and body["status"] != "met" and not miss:
                cat = concept_proof(x["text"], p, secs)
            if cat and body["status"] != "met":
                body = {**body, "status": "met"}
                item.update(status="met", partial=False)
            if body["status"] == "met":
                item["evidence_only"] = _evidence_only(x, p)
                strong = None if item["evidence_only"] else proof_line(x, p, secs, ("career", "project"))
                implied = implied_members(x["stacks_met"]) if not strong else []
                if implied:
                    strong = proof_line({**x, "stacks_met": implied}, p, secs, ("career", "project"))
                    if strong:
                        item["evidence_only"] = False
                if not strong and cat:                        # 'RDBMS(Oracle 등)' 는 MySQL 경력 문장으로도 채워진다
                    strong, item["evidence_only"] = cat, False
                if via_missing:                               # 빠졌던 기술(REST API)을 채운 문장이 판정 근거다
                    strong, item["evidence_only"] = via_missing, False
                if x["stacks_met"] and not strong:
                    item["evidence_only"] = True
                item["quote"] = strong or proof_line(x, p, secs)
                if not x["stacks_met"] and _ACTIVITY.search(x["text"]) and not _ACTIVITY_MINE.search((item["quote"] or {}).get("text", "")):
                    item.update(status="unknown", quote=None)
                depth = _DEPTH.search(x["text"])
                if item["status"] == "met" and depth and strong and not _DEPTH_MINE.search(strong["text"]):
                    item.update(evidence_only=True, shallow=depth_name(depth.group(0)), quote=strong)
                if not x["stacks_met"] and (item["quote"] or {}).get("section") not in ("career", "project"):
                    item.update(status="unknown", quote=None)       # 낱말만 겹친 줄은 경력·프로젝트 문장이 아니면 근거가 아니다
            elif body["status"] == "missing":
                learn: list[dict] = []
                if guide:
                    learn += content.guide_items(guide[0], guide[1], x["text"])
                if role:
                    learn += content.role_items(role[0], role[1], x["text"], key)
                learn += content.lecture_items(docs.get("lectures"), x["stacks_missing"])
                learn += content.book_items(docs.get("books"), x["stacks_missing"])
                item["learn"] = _dedupe(learn)[:LEARN_MAX]
                item["no_material"] = not item["learn"]
            if (kind, h) not in seen:
                seen.add((kind, h))
                lines.append(item)
    conditions = list({(c["hash"], c["kind"]): c for c in reversed(conditions)}.values())[::-1]
    longest: dict[tuple, dict] = {}                   # 같은 연차를 묻는 조건은 하나로 — 분야가 붙은(더 긴) 문장을 남긴다
    for c in conditions:
        if c["kind"] == "years" and c.get("need") is not None:
            k = (c["line_kind"], c["need"])
            if k not in longest or len(c["text"]) > len(longest[k]["text"]):
                longest[k] = c
    conditions = [c for c in conditions if c["kind"] != "years" or c.get("need") is None
                  or longest[(c["line_kind"], c["need"])] is c]
    gaps = rank_gaps(lines, market)
    for it in lines:
        it["market"] = market_note(it, market)
    projects = _projects(lines, roles, p)
    chip_only = [s for s in an["stacks_missing"] if techcanon.key(s) not in line_stacks]
    counts = line_counts(lines)
    missing = [it for it in lines if it["status"] == "missing"]
    status = "no_lines" if not an["req"] and not an["pref"] else ("none_missing" if not missing else "ok")
    return {"status": status, "lines": lines, "conditions": conditions, "prose": an.get("prose", False), "projects": projects, "chip_only": chip_only[:8],
            "stacks_met": an["stacks_met"][:12], "counts": counts, "gap_ver": GAP_VER,
            "gaps": gaps, "gaps_top": GAPS_TOP, "gaps_more": max(0, len(gaps) - GAPS_TOP),
            "market": ({"role": market.get("role"), "career": market.get("career"), "n": market.get("n_lines")}
                       if market else None)}


# ── 빈칸 순서(R4_gap_ranking §4 — 가중치 없는 사전식 열쇠) ─────────────────
# 무리: 필수 줄 빠짐 → 필수 줄 일부 빠짐 → 근거 적기(이력서 기술 칸에만 있고 경력·프로젝트 줄에 없음) → 우대 빠짐(일부 포함)
# → 확인 못함(? — 빈칸이 아니다, 따로 보인다) → 맞음. 조건(햇수·학력)은 conditions 칸이 먼저 보인다.
# 무리 안: 내 직군·경력 구간 공고에서 그 기술을 자격요건에 적은 몫(n_req/N_lines) 큰 순 → 적은 회사 수 큰 순 → 이름 순.
# 시장 숫자가 없으면(직무 숫자를 못 셌거나 N<10) 무리 안은 이름 순이 아니라 공고 순서 그대로다.
GAPS_TOP = 5
TIERS = ("req", "req_partial", "evidence", "pref", "unknown", "met")


def _tier(it: dict) -> str:
    if it["status"] == "missing":
        if it["kind"] == "required":
            return "req_partial" if it["partial"] else "req"
        return "pref"
    if it["status"] == "unknown":
        return "unknown"
    return "evidence" if it.get("evidence_only") else "met"


MARKET_MIN_N = 10                  # 모집단이 이보다 작으면 숫자를 보이지 않는다(빈칸 순서와 같은 문턱)


def market_note(it: dict, market: dict | None) -> dict | None:
    """약하거나 빠진 줄의 근거 문장 재료 — '내 직군·경력 구간 공고 N건 중 k건이 자격요건에 이 기술을 적었다'.
    비율(%)이 아니라 건수다(공고 화면은 비율을 쓰지 않는다). 컨설턴트가 감으로 말하는 '요즘 다 이걸 봐요'를 숫자로 대신한다."""
    if not market or market.get("status") == "hidden":
        return None
    n = market.get("n_lines") or market.get("n") or 0
    if n < MARKET_MIN_N:
        return None
    weak_line = it["status"] == "missing" or (it["status"] == "met" and it.get("evidence_only"))
    stacks = it["stacks_missing"] if it["status"] == "missing" else it["stacks_met"]
    if not weak_line or not stacks:
        return None
    by = {s["key"]: s for s in market.get("skills") or []}
    hits = [by[techcanon.key(s)] for s in stacks if techcanon.key(s) in by and by[techcanon.key(s)].get("n_req")]
    if not hits:
        return None
    top = max(hits, key=lambda s: s["n_req"])
    return {"stack": top.get("name") or top["key"], "n_req": int(top["n_req"]), "n": int(n),
            "companies": int(top.get("companies") or 0), "role": market.get("role"), "career": market.get("career")}


def _market_of(market: dict | None) -> dict[str, tuple[float, int]]:
    """role_counts 결과 → {열쇠: (자격요건 몫, 회사 수)}."""
    if not market or market.get("status") == "hidden":
        return {}
    n = market.get("n_lines") or market.get("n") or 0
    return {s["key"]: ((s.get("n_req", 0) / n) if n else 0.0, s.get("companies", 0)) for s in market.get("skills") or []}


def rank_gaps(lines: list[dict], market: dict | None = None) -> list[dict]:
    """줄을 R4 §4 순서로 정렬하고(제자리) 빈칸 목록 [{hash, tier, rank}] 를 돌려준다 — 화면은 앞 GAPS_TOP 개를 보이고
    나머지는 '외 N개'(gaps_more)로 접는다. 빈칸 = 빠진 줄 + 근거 적기 줄('?' 와 맞음은 빈칸이 아니다)."""
    mk = _market_of(market)
    for pos, it in enumerate(lines):
        it["tier"] = _tier(it)
        it["_pos"] = pos

    def sort_key(it: dict) -> tuple:
        keys = [techcanon.key(s_) for s_ in (it["stacks_missing"] if it["status"] == "missing" else it["stacks_met"])]
        freq = max((mk[k][0] for k in keys if k in mk), default=0.0)
        cos = max((mk[k][1] for k in keys if k in mk), default=0)
        name = min(keys, default="") if mk else ""
        return (TIERS.index(it["tier"]), it["kind"] == "preferred", it["partial"], -freq, -cos, name, it["_pos"])

    lines.sort(key=sort_key)
    return _gap_list(lines)


def _gap_list(lines: list[dict]) -> list[dict]:
    """정렬된 줄 → 빈칸 목록(rank 를 줄에도 단다)."""
    gaps = []
    for it in lines:
        it.pop("_pos", None)
        if it["tier"] in ("req", "req_partial", "evidence", "pref"):
            it["rank"] = len(gaps) + 1
            gaps.append({"hash": it["hash"], "tier": it["tier"], "rank": it["rank"]})
    return gaps


def _evidence_only(x: dict, p: dict) -> bool:
    """맞는 기술 줄인데 그 기술이 경력·프로젝트 줄 어디에도 없다(기술 칸에만 적었다) — '근거 적기' 빈칸(G-evidence)."""
    want = x.get("stacks_met") or []
    if not want or not any(c in x["codes"] for c in ("stack_match", "stack_partial")):
        return False
    want_keys = {techcanon.key(s_) for s_ in want}
    free = [s_ for s_ in want if techcanon.key(s_) not in techcanon.ALIASES]
    for ln in p.get("lines") or []:
        if ln["section"] not in ("career", "project"):
            continue
        low = techcanon.norm(ln["text"])
        spans = techcanon.claimed(low)
        ks = techcanon.have_keys([k for _, _, k in spans])          # 'Spring Boot 로 개발' 줄은 'Spring' 의 근거다
        ks |= {techcanon.key(n) for n in techcanon.mentioned(ln["text"], free, low=low, spans=spans)}
        if ks & want_keys:
            return False
    return True


def _dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in items:
        if it["ref"] not in seen:
            seen.add(it["ref"])
            out.append(it)
    return out


def projects_for(lines: list[dict], roles: list[str], p: dict) -> list[dict]:
    """회사 화면이 합친 줄로 프로젝트를 다시 고를 때(공고 화면과 같은 규칙)."""
    return _projects(lines, roles, p)


def _projects(lines: list[dict], roles: list[str], p: dict) -> list[dict]:
    """○ 줄 순서대로 — guide drill(T-A)이 있으면 그것, 없으면 첫 빠진 기술의 틀(T-B). 같은 틀은 한 장에 줄을 모은다. ≤3."""
    out: dict[str, dict] = {}
    for it in lines:
        if it["status"] != "missing":
            continue
        drill = next((g for g in it["learn"] if g["kind"] == "guide" and g.get("drill")), None)
        if drill:
            pid = f"drill:{drill['ref']}"
            card = {"id": pid, "source": "guide", "title": drill["title"], "build": [drill["drill"]],
                    "done_when": f"저장소와 글 주소 · 결과 {templates.M}", "stacks": it["stacks_missing"][:4]}
        elif it["stacks_missing"]:
            s = it["stacks_missing"][0]
            pid, t = templates.pick(techcanon.key(s), roles)
            card = {"id": pid, "source": "template", "title": t["title"].replace("{stack}", s),
                    "build": [b.replace("{stack}", s) for b in t["build"]][:3], "done_when": t["done_when"],
                    "stacks": [s]}
        else:
            continue
        if pid in out:
            out[pid]["covers"].append(it["hash"])
        elif len(out) < PROJECTS_MAX:
            card["covers"] = [it["hash"]]
            out[pid] = card
        else:
            continue
        it["project"] = pid
    return list(out.values())


# ── 직무 전체 ────────────────────────────────────────────

def posting_key_sets(row: dict) -> tuple[set[str], set[str], set[str], bool]:
    """공고 한 건 → (칩 열쇠, 자격요건 줄 열쇠, 우대 줄 열쇠, 줄이 있나). 줄의 기술은 카드·빈칸과 같은 함수로 찾는다
    (techcanon.occurrences — 표의 모든 기술 + 표에 없는 칩, D6)."""
    stacks = [s_ for s_ in row.get("stacks") or [] if s_]
    chips = {techcanon.key(s_) for s_ in stacks}
    req_lines = ranking.posting_lines(row.get("qualifications") or "", None, ranking.GAP_LINE_CHARS)
    pref_lines = ranking.posting_lines(row.get("preferences") or "", None, ranking.GAP_LINE_CHARS)

    def keys(lines: list[str]) -> set[str]:
        out: set[str] = set()
        for ln in lines:
            out |= {o[2] for o in techcanon.occurrences(techcanon.norm(ln), stacks)}
        return out

    return chips, keys(req_lines), keys(pref_lines), bool(req_lines or pref_lines)


def posting_keys(row: dict) -> tuple[set[str], set[str], bool]:
    """공고 한 건 → (어디든 적힌 기술 열쇠, 자격요건 줄에 적힌 열쇠, 읽을 수 있었나)."""
    chips, req, pref, has_lines = posting_key_sets(row)
    return chips | req | pref, req, bool(chips or has_lines)


def role_counts(rows: list[dict], *, unknown_career: int = 0) -> dict:
    """모집중·묶은 공고 → 기술별 {n, n_req, n_pref, n_chip, companies, share, share_req, share_chip}.

    분모는 섞지 않는다(D10, R4 §3): n = 읽을 수 있던 공고(칩이나 줄이 있음) — 상태 문턱과 share(어디든 적은 몫)의 분모,
    n_lines = 자격요건·우대 줄이 있던 공고 — share_req 의 분모(본문이 이미지라 줄이 없는 공고가 필수 몫을 묽게 하지 않게),
    n_chips = 기술 칩이 있던 공고 — share_chip 의 분모. 비율은 그 분모가 30 이상일 때만, n<10 이면 기술 목록을 비운다."""
    n_all = len(rows)
    n = n_lines = n_chips = 0
    hit: Counter = Counter()
    hit_req: Counter = Counter()
    hit_pref: Counter = Counter()
    hit_chip: Counter = Counter()
    cos: dict[str, set[int]] = {}
    names: dict[str, Counter] = {}
    for r in rows:
        chips, req, pref, has_lines = posting_key_sets(r)
        if not (chips or has_lines):
            continue
        n += 1
        n_lines += has_lines
        n_chips += bool(chips)
        for k in chips | req | pref:
            hit[k] += 1
            cos.setdefault(k, set()).add(r["company_id"])
        hit_req.update(req)
        hit_pref.update(pref)
        hit_chip.update(chips)
        for s_ in r.get("stacks") or []:
            if s_:
                names.setdefault(techcanon.key(s_), Counter())[s_] += 1
    show = n >= ROLE_SHOW_MIN

    def pct(c: int, d: int) -> int | None:
        return round(100 * c / d) if d >= ROLE_SHARE_MIN else None

    skills = []
    if show:
        for k, c in sorted(hit.items(), key=lambda kv: (-kv[1], -len(cos[kv[0]]), kv[0]))[:ROLE_SKILLS_MAX]:
            nm = names[k].most_common(1)[0][0] if k in names else techcanon.display(k)
            skills.append({"key": k, "name": nm, "n": c, "n_req": hit_req.get(k, 0), "n_pref": hit_pref.get(k, 0),
                           "n_chip": hit_chip.get(k, 0), "companies": len(cos[k]),
                           "share": pct(c, n), "share_req": pct(hit_req.get(k, 0), n_lines),
                           "share_chip": pct(hit_chip.get(k, 0), n_chips)})
    return {"n_total": n_all, "n": n, "n_lines": n_lines, "n_chips": n_chips, "n_unreadable": n_all - n,
            "n_unknown_career": unknown_career,
            "status": "ok" if n >= ROLE_SHARE_MIN else ("few" if show else "hidden"), "skills": skills}


def career_bucket(years: int | None, entry: bool | None) -> str | None:
    """회원 프로필의 경력 햇수 → 직무 화면의 경력 구간(job_facet.career_bucket 과 같은 칸). 햇수를 모르면 None —
    화면은 그때만 '신입/무관' 을 기본으로 두고 '경력 칸에 기간을 적으면 맞춰져요' 를 보인다."""
    if entry or years == 0:
        return "신입/무관"
    if years is None:
        return None
    if years <= 2:
        return "1-2년"
    if years <= 4:
        return "3-4년"
    if years <= 7:
        return "5-7년"
    return "8년+"


def mark_mine(skills: list[dict], p: dict) -> list[dict]:
    have = techcanon.have_keys(p.get("stacks") or [])
    return [{**s, "mine": s["key"] in have} for s in skills]


# ── 회사 한 곳(R4 §2) ──────────────────────────────────────
# 모집중·묶은(사본 묶음마다 한 건) 그 회사 공고(직군을 고르면 그 직군만)를 공고마다 build_view 로 판정하고, 같은 줄
# (정규화한 글 = 같은 line_hash)은 한 줄로 합쳐 '공고 N건 중 k건' 을 단다. mv_company_stack(평생 누적)은 쓰지 않는다.
# 순서는 공고 화면과 같은 무리(TIERS) → 무리 안은 이 회사 공고 중 자격요건에 적은 수(k_req) → 적은 공고 수(k) → 처음 본 순서.
COMPANY_SHARE_MIN = 5            # 공고 5건 밑이면 비율(share)을 주지 않는다 — 화면은 어차피 'N건 중 k건' 만 쓴다
COMPANY_SKILLS_MAX = 20
_STATUS_TIE = ("missing", "unknown", "met")


def _union(seqs) -> list[str]:                                          # noqa: ANN001
    out: list[str] = []
    for xs in seqs:
        for x in xs or []:
            if x not in out:
                out.append(x)
    return out


def merge_company(bodies: list[tuple[str, dict]], *, learn_max: int = LEARN_MAX) -> dict:
    """[(공고 키, build_view 결과)] → {lines, conditions}. 같은 줄 해시는 한 줄 — 공고마다 한 번만 센다.

    줄 상태는 그 줄이 나온 공고들에서 가장 많은 상태(동점이면 안 보임 → 확인 못함 → 근거 있음 — 빈칸을 숨기지 않는 쪽).
    줄마다 k(그 줄을 적은 공고 수)·k_req·k_pref·postings(공고 키). 자격요건으로 적은 공고가 하나라도 있으면 자격요건 줄.
    배울 것은 그 상태의 공고들 것을 합쳐 learn_max 까지, 프로젝트·순서는 비운다(합친 줄로 다시 정한다)."""
    inst: dict[str, list[dict]] = {}
    conds: dict[tuple[str, str], dict] = {}
    for key, b in bodies:
        here: set[str] = set()
        for it in b.get("lines") or []:
            h = it["hash"]
            if h in here:
                continue
            here.add(h)
            inst.setdefault(h, []).append({**it, "_posting": key})
        here_c: set[tuple[str, str]] = set()
        for c in b.get("conditions") or []:
            ck = (c["hash"], c["kind"])
            if ck in here_c:
                continue
            here_c.add(ck)
            m = conds.get(ck)
            if m is None:
                conds[ck] = {**c, "k": 1, "postings": [key]}
            else:
                m["k"] += 1
                m["postings"].append(key)
    lines = []
    for h, xs in inst.items():
        cnt = Counter(x["status"] for x in xs)
        status = sorted(cnt, key=lambda s_: (-cnt[s_], _STATUS_TIE.index(s_) if s_ in _STATUS_TIE else 9))[0]
        chosen = [x for x in xs if x["status"] == status]
        first = next((x for x in chosen if x["kind"] == "required"), chosen[0])
        k_req = sum(1 for x in xs if x["kind"] == "required")
        it = {k: v for k, v in first.items() if k != "_posting"}
        it.update({"kind": "required" if k_req else "preferred", "status": status,
                   "k": len(xs), "k_req": k_req, "k_pref": len(xs) - k_req, "postings": [x["_posting"] for x in xs],
                   "stacks_met": _union(x.get("stacks_met") for x in chosen),
                   "stacks_missing": _union(x.get("stacks_missing") for x in chosen),
                   "stacks_alt": _union(x.get("stacks_alt") for x in chosen),
                   "partial": any(x.get("partial") for x in chosen),
                   "quote": next((x["quote"] for x in chosen if x.get("quote")), None),
                   "learn": _dedupe([g for x in chosen for g in x.get("learn") or []])[:learn_max],
                   "project": None, "tier": None, "rank": None})
        it["no_material"] = status == "missing" and not it["learn"]
        lines.append(it)
    return {"lines": lines, "conditions": list(conds.values())}


def rank_company_gaps(lines: list[dict]) -> list[dict]:
    """합친 줄을 정렬(제자리)하고 빈칸 목록을 돌려준다 — 무리(TIERS) → 자격요건 → 일부 빠짐 뒤 → k_req 큰 순 → k 큰 순 →
    처음 본 순서. 가중치 없는 사전식 열쇠(R4 §4)."""
    for pos, it in enumerate(lines):
        it["tier"] = _tier(it)
        it["_pos"] = pos
    lines.sort(key=lambda it: (TIERS.index(it["tier"]), it["kind"] == "preferred", it["partial"],
                               -it.get("k_req", 0), -it.get("k", 0), it["_pos"]))
    return _gap_list(lines)


def company_skills(rows: list[dict], have: set[str], *, limit: int = COMPANY_SKILLS_MAX) -> dict:
    """회사 공고 → 기술마다 '공고 N건 중 k건'(어디든 적은 공고 k, 자격요건 줄 k_req, 우대 줄 k_pref). 분모 n = 읽을 수
    있던 공고(칩이나 줄이 있음). share 는 n ≥ COMPANY_SHARE_MIN 일 때만(화면은 비율을 쓰지 않는다)."""
    n = 0
    hit: Counter = Counter()
    hit_req: Counter = Counter()
    hit_pref: Counter = Counter()
    names: dict[str, Counter] = {}
    for r in rows:
        chips, req, pref, has_lines = posting_key_sets(r)
        if not (chips or has_lines):
            continue
        n += 1
        hit.update(chips | req | pref)
        hit_req.update(req)
        hit_pref.update(pref)
        for s_ in r.get("stacks") or []:
            if s_:
                names.setdefault(techcanon.key(s_), Counter())[s_] += 1
    skills = []
    for k, c in sorted(hit.items(), key=lambda kv: (-kv[1], -hit_req.get(kv[0], 0), kv[0]))[:limit]:
        nm = names[k].most_common(1)[0][0] if k in names else techcanon.display(k)
        skills.append({"key": k, "name": nm, "k": c, "k_req": hit_req.get(k, 0), "k_pref": hit_pref.get(k, 0),
                       "share": round(100 * c / n) if n >= COMPANY_SHARE_MIN else None, "mine": k in have})
    return {"n_read": n, "skills": skills}


def role_groups(rows: list[dict], allowed: tuple[str, ...]) -> list[dict]:
    """회사 공고의 직군 칩 — [{role, n}] 공고 많은 순(같으면 allowed 순서). 한 공고가 두 직군이면 둘 다 센다."""
    c: Counter = Counter()
    for r in rows:
        c.update({x for x in r.get("roles") or [] if x in allowed})
    return [{"role": r, "n": n} for r, n in sorted(c.items(), key=lambda kv: (-kv[1], allowed.index(kv[0])))]
