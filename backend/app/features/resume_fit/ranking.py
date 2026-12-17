"""맞는 회사 고르기 — 필터 → 세 목록 → RRF(k=60) → 같은 공고 묶기 → 회사 → 계열 상한 → ≤5, 채우지 않는다.

순수 함수만 있다(DB·네트워크 없음). 설계: IT_Company `_meetings/resume-ai-review/R1_ranking.md` §3–§7.

- **필터가 먼저**(§3): 모집중·마감 안 지남·경력·직군(관심 분야를 정했을 때)·지역(정했을 때)·이미 지원함·관심 없음.
  필터마다 몇 건이 빠졌는지 센다(노출 기록에 남긴다).
- **세 목록**(§4): (a) 벡터 — 이력서 묶음들과의 코사인 중 가장 큰 값, (b) 기술 겹침 — 공고 기술 중 이력서에 있는
  몫(공고 기술 3개 이상일 때만), (c) 자격요건 줄 — 공고 자격요건 줄 가운데 이력서로 맞는 줄의 몫.
  손으로 정한 가중치 없이 **RRF k=60** 으로 합친다. 같으면 공고 id 작은 쪽(결정적).
- **같은 공고는 한 번**(§5): 사이트 간 사본은 묶음(grp)의 대표 한 건만. 회사 = 그 회사의 가장 앞선 공고.
  계열(토스·카카오…)은 최대 2곳. **≤5곳, 모자라면 모자란 대로**(채우지 않는다).
- **이유**(§6): 공고 필드에서 코드가 만든다 — 맞는 줄·안 보이는 줄·기술. 벡터만 맞고 필드 이유가 없는 카드는 안 낸다.
- **권유**(§7): 위 3곳 안 + 모집 상태 확인됨 + 필수(확인 가능한) 요건 빠짐 0 + 경력 모자람 0 + 근거(기술 2개 또는
  자격요건 줄 1개) + 자격요건 절반 이상 + 이 회사에 다른 공고로 권한 적 없음. 모델 출력은 순서·권유에 들어가지 않는다.
- **비슷한 정도**(대표 2026-12-09 "내 경험으로 해서 얼마나 비슷한지"): 퍼센트·점수 대신 자격요건 줄 개수와
  세 단계(많이·꽤·일부 겹쳐요). 단계 문턱은 아래 상수 — 사람 판정 세트가 생기기 전까지 **제안값**이다.
"""
from __future__ import annotations

import re

from app.features.resume_fit import techcanon
from app.features.resume_fit.profile import tokens

RECIPE_VER = "f1"
RRF_K = 60
MAX_COMPANIES = 5
FAMILY_CAP = 2
NUDGE_TOP = 3
STACK_LIST_MIN = 3          # 기술 겹침 목록에 넣을 공고 기술 수 하한(R1_ranking §4)
LINES_MAX = 12              # 공고 칸 하나에서 보는 줄 수
LINE_CHARS = 160

# 비슷한 정도 세 단계 — 코사인(이력서 묶음 중 가장 큰 값)과 자격요건 줄 몫. 제안값(사람 판정 세트 전).
BAND_HIGH_SIM = 0.62
BAND_MID_SIM = 0.55
BAND_HIGH_COV = 0.5
BAND_LABEL = {"high": "경험이 많이 겹쳐요", "mid": "경험이 꽤 겹쳐요", "some": "경험이 일부 겹쳐요"}
NUDGE_TEXT = "필수 요건이 이력서에 모두 보여요 · 지원해 볼 만해요"

# 계열 — catch_capture/store/vectors/config.py 의 COMPANY_GROUPS 와 같은 표(backend 는 catch_capture 를 import
# 하지 않는다). company.norm 의 접두로 가장 긴 것이 이긴다. 한쪽을 고치면 다른 쪽도 고친다.
COMPANY_GROUPS: dict[str, tuple[str, ...]] = {
    "토스": ("토스", "비바리퍼블리카", "toss"),
    "카카오": ("카카오", "kakao"),
    "네이버": ("네이버", "naver"),
    "라인": ("라인플러스", "라인게임즈", "라인넥스트", "라인비즈플러스", "lineplus", "linecorp", "ly코퍼레이션"),
    "쿠팡": ("쿠팡", "coupang"),
    "삼성": ("삼성", "samsung"),
    "sk": ("sk", "에스케이"),
    "lg": ("lg", "엘지"),
    "현대차": ("현대자동차", "현대오토에버", "현대모비스", "기아", "현대글로비스", "현대위아", "현대카드", "현대캐피탈",
            "42dot", "포티투닷"),
    "롯데": ("롯데",),
    "한화": ("한화",),
    "cj": ("cj", "씨제이"),
    "신세계": ("신세계", "이마트", "ssg", "에스에스지"),
    "nhn": ("nhn",),
    "넥슨": ("넥슨", "nexon", "네오플"),
    "kb": ("kb", "국민은행", "케이비"),
    "신한": ("신한",),
    "우아한": ("우아한", "배달의민족"),
    "당근": ("당근",),
    "넷마블": ("넷마블",),
    "엔씨": ("엔씨소프트", "ncsoft", "엔씨"),
    "크래프톤": ("크래프톤", "krafton"),
}
_PREFIXES = sorted(((p, g) for g, ps in COMPANY_GROUPS.items() for p in ps), key=lambda x: -len(x[0]))


def family(norm: str | None, company_id: int) -> str:
    n = (norm or "").lower()
    for p, g in _PREFIXES:
        if n.startswith(p):
            return g
    return f"c{company_id}"


# ── 공고 줄 읽기 ─────────────────────────────────────────

_BULLET = re.compile(r"^\s*(?:[-•·*▪○◦●■□▶>※✓✔]|\d{1,2}[.)])\s*")
_HEADING = re.compile(r"^[\[\(<【]?\s*(?:자격\s*요건|지원\s*자격|필수\s*(?:요건|사항)|우대\s*(?:사항|요건)|"
                      r"requirements?|qualifications?|preferred|non[\s-]*negotiables?|must[\s-]*haves?|nice[\s-]*to[\s-]*haves?|"
                      r"(?:minimum|basic|preferred)\s+qualifications?|what\s+you(?:'ll)?\s+(?:need|bring))\s*[\]\)>】:]?\s*$", re.I)
_YEARS = re.compile(r"(\d{1,2})\s*년\s*(?:차\s*)?(?:이상|↑|\+)|(\d{1,2})\+?\s*years?", re.I)
_ENTRY = re.compile(r"신입(?!\s*(?:불가|제외|지원\s*불가))|경력\s*무관|newcomer|new\s*grad", re.I)
_EDU = re.compile(r"학사|석사|박사|대졸|졸업|전공|학위|degree|bachelor|master|ph\.?\s?d", re.I)


def posting_lines(text: str, limit: int | None = LINES_MAX, chars: int = LINE_CHARS) -> list[str]:
    """공고 칸(자격요건·우대사항) → 줄 목록. 글머리표를 벗기고 머리 줄('자격요건')은 버린다.

    카드는 앞 12줄·160자(limit·chars 기본값)만 본다. 빈칸 화면(resume_gap)은 limit=None·chars=GAP_LINE_CHARS 로
    **모든 줄**을 읽는다 — 13번째 줄의 기술이 말없이 빠지면 안 된다(41_gap_plan step 0-3)."""
    out = []
    for raw in re.split(r"\n|(?<=\S)\s*[•·▪]\s+", text or ""):
        t = _BULLET.sub("", raw).strip()
        # 4자 미만은 버리되 기술 이름 하나인 줄('- Go', '- JPA', '- C++')은 남긴다(D7 — 모든 줄을 읽는 빈칸 화면의 조용한 누락).
        if (len(t) < 4 and not (t and techcanon.claimed(techcanon.norm(t)))) or _HEADING.match(t):
            continue
        out.append(t if len(t) <= chars else t[: chars - 1] + "…")
        if limit is not None and len(out) >= limit:
            break
    return out


GAP_LINE_CHARS = 400

# 문단 하나로 쓴 자격요건(인크루트 요약 등) — '…경험, …역량, … 우대사항으로는 …' 을 줄로 나눈다.
_PREF_MARK = re.compile(r"우\s*대\s*(?:사\s*항|조건|요건)\s*(?:으로는|은|는|:)?")


def is_prose(text: str) -> bool:
    t = (text or "").strip()
    return "\n" not in t and len(t) >= 120 and t.count(",") >= 2


def prose_lines(text: str) -> list[str]:
    """쉼표·'~다.' 에서 끊되 괄호 안('AWS(S3, Lambda, RDS 등)')은 끊지 않는다."""
    t = " ".join((text or "").split())
    out, buf, depth = [], [], 0
    for i, c in enumerate(t):
        buf.append(c)
        depth = max(0, depth + (c in "([") - (c in ")]"))
        at_end = i + 1 == len(t) or t[i + 1] == " "
        if depth == 0 and at_end and (c == "," or (c == "." and i and t[i - 1] in "다요")):
            out.append("".join(buf))
            buf = []
    out.append("".join(buf))
    joined: list[str] = []
    for s in out:                                   # '~경우로,' '~하며,' 처럼 이어지는 어미로 끝난 조각은 다음 조각과 붙인다
        if joined and re.search(r"(?:경우로|경우이며|로서)\s*,?\s*$", joined[-1]) and not _YEARS.search(joined[-1]):
            joined[-1] += s
        else:
            joined.append(s)
    out = joined
    lead = re.compile(r"^(?:또한|또\s+한|그리고|및)\s+")
    return [s for s in (lead.sub("", x.strip(" .,")) for x in out) if len(s) >= 6]


def _word_in(term: str, low: str) -> bool:
    """소문자 글 low 안에 기술 이름 term 이 있나 — 별칭 표(techcanon)로 찾는다('스프링부트' = 'Spring Boot')."""
    return bool(techcanon.mentioned(low, [term], low=techcanon.norm(low)))


# ── 여러 기술 줄의 문법(D1·D4, R5_review_ranking · R5_review_frontend_qa H1) ─────────
# 예전에는 줄 어디든 '/'·'등'·'같은' 이 하나라도 있으면 줄 전체를 '하나만 있으면 됨'으로 읽어(CI/CD, TCP/IP …) 진짜 빈칸이
# ✓ 로 숨었다. 지금은 줄의 **기술 자리 사이**만 본다:
# - 두 기술 사이가 '/'·'또는'·'혹은'·'or'·'(이)나' 뿐이면 '하나만'(Java/Kotlin, Java 또는 Kotlin).
# - 사이가 ','·'및'·'and'·'와/과'·'&' 뿐이면 나열 — 기본은 **모두**. 나열 바로 뒤에 '등'·'같은'·'중 하나'·'택1' 이 오거나
#   'A, B 또는 C' 꼴(마지막 잇기만 '또는')이면 그 나열 전체가 '하나만'.
# - 사이에 다른 낱말이 있으면 끊긴다(따로 따진다): 'Java 등 JVM 언어와 Kubernetes' = (Java) 그리고 (Kubernetes).
# - 기술 바로 뒤 괄호는 예시 묶음: 'AWS(EC2, S3)' 는 AWS 나 괄호 안 하나면 맞고, 안 맞으면 앞 기술(AWS)만 빠진 것으로 보인다.
# - 'A 혹은 B, C' 는 (A|B) 그리고 C — '또는' 이 쉼표보다 단단히 묶는다.
# 판단이 갈리는 것: 'Kafka, Redis 등을 활용한' 은 예시 나열('등')로 읽어 하나면 맞는다(Java, Kotlin 등 JVM 언어와 같은 규칙).
_OR_GAP = re.compile(r"[\s,]*(?:/|\||또는|혹은|or|이나|나)[\s,]*")
_LIST_GAP = re.compile(r"\s*(?:,|및|and|&|와|과|그리고|·|、|\+)?\s*(?:및|그리고|and)?\s*")
_PAREN_OPEN = re.compile(r"\s*[(\[]\s*")
_CLOSE = re.compile(r"\s*[)\]]?\s*(?:등(?![급록장])|같은|(?:[가-힣a-z]{1,6}\s*)?(?:중\s*(?:하나|한\s*가지|1\s*개|택)|"
                    r"하나\s*이상|택\s*1))")


def line_groups(low: str, occ: list[tuple]) -> list[list[dict]]:
    """기술 자리(occ, 자리 순) → 요구 묶음들. 묶음 = 단위 목록, 묶음 안에서는 하나만 있으면 되고 묶음끼리는 모두 있어야 한다.
    단위 = {"occ": [자리…], "head": 괄호 예시 묶음인가, "end": 단위가 끝나는 자리}."""
    units: list[dict] = []
    i, n = 0, len(occ)
    while i < n:
        e = occ[i][1]
        j = i + 1
        if j < n and _PAREN_OPEN.fullmatch(low[e:occ[j][0]]):
            close = low.find(")", occ[j][0])
            close = len(low) if close < 0 else close
            inner = []
            while j < n and occ[j][0] < close:
                inner.append(occ[j])
                j += 1
            units.append({"occ": [occ[i], *inner], "head": True, "end": min(close + 1, len(low))})
        else:
            units.append({"occ": [occ[i]], "head": False, "end": e})
        i = j
    conns = []
    for a, b in zip(units, units[1:]):
        gap = low[a["end"]:b["occ"][0][0]]
        conns.append("or" if _OR_GAP.fullmatch(gap) else "list" if _LIST_GAP.fullmatch(gap) else "break")
    groups: list[list[dict]] = []
    start = 0
    for idx in range(len(units)):
        if idx < len(units) - 1 and conns[idx] != "break":
            continue
        en, cs = units[start:idx + 1], conns[start:idx]
        if _CLOSE.match(low, en[-1]["end"]) or (len(cs) >= 2 and cs[-1] == "or" and all(c == "list" for c in cs[:-1])):
            groups.append(en)
        else:
            cur = [en[0]]
            for c, u in zip(cs, en[1:]):
                if c == "or":
                    cur.append(u)
                else:
                    groups.append(cur)
                    cur = [u]
            groups.append(cur)
        start = idx + 1
    return groups


def is_or_line(line: str) -> bool:
    """줄에 '하나만 있으면 되는' 기술 묶음(둘 이상)이 있나 — 표의 기술 자리만으로 본다."""
    low = techcanon.norm(line)
    occ = techcanon.occurrences(low, ())
    return any(len({o[2] for u in g for o in u["occ"]}) > 1 for g in line_groups(low, occ))


def _edu_check(line: str, edu: str) -> str | None:
    """학력 줄: met | missing | None(판정 못함). 학력 칸이 비었으면 판정하지 않는다."""
    e = (edu or "").lower()
    if not e.strip():
        return None
    low = line.lower()
    if "박사" in low or re.search(r"ph\.?\s?d", low):
        return "met" if ("박사" in e or "ph" in e) else "missing"
    if "석사" in low or "master" in low:
        return "met" if re.search(r"석사|박사|master|ph\.?d", e) else "missing"
    if re.search(r"전공|컴퓨터|computer|cs\b", low):
        return "met" if re.search(r"컴퓨터|소프트웨어|전산|정보|전자|computer|software", e) else None
    if re.search(r"학사|대졸|졸업|학위|degree|bachelor", low):
        return "met" if re.search(r"학사|대학교|대학|졸업|석사|박사|university|bachelor", e) else None
    return None


def _have(prof: dict) -> set[str]:
    """이력서 기술의 열쇠 집합 — 프로필마다 한 번 만든다(손으로 만든 프로필 dict 도 받는다)."""
    h = prof.get("_have_keys")
    if h is None:
        h = techcanon.have_keys(prof.get("stacks_lc") or ())
        prof["_have_keys"] = h
    return h


def _mine(prof: dict) -> dict[str, str]:
    """이력서 기술 {열쇠: 이름} — 프로필마다 한 번."""
    m = prof.get("_mine_by_key")
    if m is None:
        m = {}
        for s_ in sorted(prof.get("stacks_lc") or ()):
            if s_:
                m.setdefault(techcanon.key(s_), s_)
        prof["_mine_by_key"] = m
    return m


def analyze_line(line: str, *, posting_stacks: list[str], prof: dict) -> dict:
    """공고 줄 하나 → {text, status: met|missing|unknown, codes, stacks_met, stacks_missing, need_years}.

    확인할 수 있는 것(경력 햇수·기술·학력)이 하나라도 빠지면 missing, 맞는 것이 있으면 met, 아무것도 못 읽으면
    낱말 겹침으로 met(req_line_match) 아니면 unknown("이력서에서 확인 못함" — '부족하다'가 아니다).
    기술은 별칭 표(techcanon)의 열쇠로 견준다. 기술 여럿을 적은 줄은 line_groups 의 묶음마다 하나씩 있어야 met 이다 —
    일부 묶음만 있으면 missing + `stack_partial`(stacks_met·stacks_missing 에 어느 것이 보이고 안 보이는지).
    stacks_alt = '하나만' 묶음에서 고르지 않은 것·괄호 예시 — 빠진 것으로 보이지 않는다.
    """
    checks: list[str] = []
    codes: list[str] = []
    out: dict = {"text": line, "stacks_met": [], "stacks_missing": [], "stacks_alt": [], "need_years": None,
                 "or_line": False}
    m = _YEARS.search(line)
    need = int(m.group(1) or m.group(2)) if m else None
    years = prof.get("years")
    if m:
        out["need_years"] = need
    if _ENTRY.search(line) and (prof.get("entry") or m):
        # '신입 또는 경력 2년 이상' · '경력 3년 이상(신입 가능)' — 공고가 신입을 받으니 햇수 모자람이 아니다(D2).
        checks.append("met")
        codes.append("years_ok" if m and years is not None and years >= need else "entry_ok")
    elif m:
        if years is None:
            checks.append("unknown")
        elif years >= need:
            checks.append("met")
            codes.append("years_ok")
        else:
            checks.append("missing")
            codes.append("years_short")
    tlow = techcanon.norm(line)
    have = _have(prof)
    mine = _mine(prof)
    chips: dict[str, str] = {}
    for s_ in posting_stacks:
        if s_:
            chips.setdefault(techcanon.key(s_), s_)
    # 줄의 기술 = 표에 있는 모든 기술(공고 칩에 없어도 — D6) + 표에 없는 공고 칩·내 기술의 자리.
    occ = techcanon.occurrences(tlow, [*posting_stacks, *mine.values()])
    if occ:
        def name(o: tuple) -> str:
            # 공고 칩 표기 → 표의 화면 이름 → 내 기술 표기(표에 없는 기술)
            return o[3] or chips.get(o[2]) or (techcanon.display(o[2]) if o[2] in techcanon.ALIASES else mine.get(o[2], o[2]))
        met_n: dict[str, str] = {}
        miss_n: dict[str, str] = {}
        alt_n: dict[str, str] = {}
        groups = line_groups(tlow, occ)
        n_met = 0
        for g in groups:
            ok = [o for u in g for o in u["occ"] if o[2] in have]
            if ok:
                n_met += 1
                for o in ok:
                    met_n.setdefault(o[2], name(o))
                for o in (o for u in g for o in u["occ"] if o[2] not in have):
                    alt_n.setdefault(o[2], name(o))
            else:
                for u in g:
                    show = u["occ"][:1] if u["head"] else u["occ"]
                    for o in show:
                        miss_n.setdefault(o[2], name(o))
                    for o in u["occ"][len(show):]:
                        alt_n.setdefault(o[2], name(o))
            if len({o[2] for u in g for o in u["occ"]}) > 1:
                out["or_line"] = True
        out["stacks_met"] = list(met_n.values())
        out["stacks_missing"] = [v for k, v in miss_n.items() if k not in met_n]
        out["stacks_alt"] = [v for k, v in alt_n.items() if k not in met_n and k not in miss_n]
        if n_met == len(groups):
            checks.append("met")
            codes.append("stack_match")
        elif n_met:
            # 여러 기술을 다 요구하는 줄에서 일부만 보인다 — '맞음'으로 숨기지 않는다(41_gap_plan step 0-1).
            checks.append("missing")
            codes.append("stack_partial")
        else:
            checks.append("missing")
            codes.append("stack_missing")
    if _EDU.search(line):
        e = _edu_check(line, prof.get("edu", ""))
        if e:
            checks.append(e)
            codes.append("edu_ok" if e == "met" else "edu_short")
    if "missing" in checks:
        status = "missing"
    elif "met" in checks:
        status = "met"
    else:
        lt = tokens(line)
        hit = lt & prof["tokens"]
        if len(hit) >= 2 and len(hit) * 3 >= len(lt):
            status = "met"
            codes.append("req_line_match")
        else:
            status = "unknown"
            codes.append("req_unknown")
    return {**out, "status": status, "codes": codes}


def analyze_posting(row: dict, prof: dict, *, limit: int | None = LINES_MAX, chars: int = LINE_CHARS) -> dict:
    """공고 하나의 자격요건·우대 줄 판정과 기술 겹침. 카드는 기본값(앞 12줄), 빈칸 화면은 limit=None(모든 줄)."""
    stacks = row.get("stacks") or []
    # 같은 줄·같은 칩이면 판정이 같다 — 요청 하나(프로필 하나) 안에서 되풀이되는 줄(회사 공통 문구·사본)은 다시 읽지 않는다.
    cache = prof.setdefault("_line_cache", {})
    ck = tuple(stacks)

    def one(t: str) -> dict:
        hit = cache.get((t, ck))
        if hit is None:
            hit = cache[(t, ck)] = analyze_line(t, posting_stacks=stacks, prof=prof)
        return dict(hit)

    quals = row.get("qualifications") or ""
    prose = is_prose(quals)
    if prose:
        m = _PREF_MARK.search(quals)
        def cut(xs: list[str]) -> list[str]:
            return [x if len(x) <= chars else x[: chars - 1] + "…" for x in xs][:limit]
        req_txt = cut(prose_lines(quals[: m.start()] if m else quals))
        pref_txt = cut(posting_lines(row.get("preferences") or "", limit, chars) + (prose_lines(quals[m.end():]) if m else []))
    else:
        req_txt = posting_lines(quals, limit, chars)
        pref_txt = posting_lines(row.get("preferences") or "", limit, chars)
    req = [one(t) for t in req_txt]
    pref = [one(t) for t in pref_txt]
    have = _have(prof)
    seen: set[str] = set()
    st_met, st_miss = [], []
    for s in stacks:
        k = techcanon.key(s)
        if not s or k in seen:
            continue
        seen.add(k)
        (st_met if k in have else st_miss).append(s)
    return {
        "req": req, "pref": pref, "prose": prose,
        "req_total": len(req), "req_met": sum(x["status"] == "met" for x in req),
        "req_missing": sum(x["status"] == "missing" for x in req),
        "req_line_met": sum("req_line_match" in x["codes"] for x in req + pref),
        "pref_total": len(pref), "pref_met": sum(x["status"] == "met" for x in pref),
        "stacks_met": st_met, "stacks_missing": st_miss,
        "years_short": any("years_short" in x["codes"] for x in req),
    }


# ── 필터 ────────────────────────────────────────────────

def career_filter(row: dict, prof: dict) -> tuple[bool, bool]:
    """(남기나, 경력 정보가 다 있나). 신입: 신입 가능이거나 '신입/무관'. 경력: 요구 연차 > 내 연차 + 1 이면 뺀다.
    내 연차를 모르면 거르지 않는다(대신 권유 안 함). 공고 쪽 값이 비면 남기되 권유하지 않는다."""
    years, entry = prof.get("years"), prof.get("entry")
    cmin, acc = row.get("career_min"), row.get("accepts_entry")
    if years is None:
        return True, False
    if entry:
        if acc is True or row.get("career_bucket") == "신입/무관" or cmin == 0:
            return True, True
        if acc is None and cmin is None:
            return True, False
        return False, True
    if cmin is None:
        return True, False
    return cmin <= years + 1, True


def apply_filters(rows: list[dict], prof: dict, *, applied_refs: set[str], dismissed_companies: set[int]) -> tuple[list[dict], dict]:
    counts = {"closed": 0, "deadline": 0, "career": 0, "role": 0, "region": 0, "applied": 0, "dismissed": 0}
    roles, regions = set(prof.get("roles") or []), set(prof.get("regions") or [])
    # 이미 지원한 공고는 그 사본 묶음째 뺀다.
    applied_grps = {r["grp"] for r in rows if f"{r['site']}-{r['pid']}" in applied_refs}
    out = []
    for r in rows:
        if r.get("status") not in (None, "active"):
            counts["closed"] += 1
            continue
        if r.get("dday") is not None and r["dday"] < 0:
            counts["deadline"] += 1
            continue
        if r["grp"] in applied_grps:
            counts["applied"] += 1
            continue
        if r["company_id"] in dismissed_companies:
            counts["dismissed"] += 1
            continue
        keep, known = career_filter(r, prof)
        if not keep:
            counts["career"] += 1
            continue
        if roles and not roles & set(r.get("roles") or []):
            counts["role"] += 1
            continue
        if regions and r.get("region") not in regions:
            counts["region"] += 1
            continue
        out.append({**r, "career_known": known})
    applied = {"open": True, "deadline": True, "applied": True, "dismissed": True,
               "career": prof.get("years") is not None, "role": bool(roles), "region": bool(regions)}
    return out, {"applied": applied, "removed": counts}


def fold_groups(rows: list[dict]) -> list[dict]:
    """사본 묶음(grp)마다 한 건 — 묶음 대표(id == grp)가 있으면 그것, 없으면 id 가 가장 작은 것."""
    by: dict[int, list[dict]] = {}
    for r in rows:
        by.setdefault(r["grp"], []).append(r)
    out = []
    for g, rs in by.items():
        rep = next((r for r in rs if r["id"] == g), None) or min(rs, key=lambda r: r["id"])
        out.append({**rep, "group_ids": sorted(r["id"] for r in rs)})
    return out


# ── 세 목록과 RRF ───────────────────────────────────────

def _ranks(items: list[tuple[int, tuple]]) -> dict[int, int]:
    """[(id, 정렬키)] → {id: 1부터의 순위}. 정렬키가 같으면 id 작은 쪽."""
    return {i: n for n, (i, _) in enumerate(sorted(items, key=lambda x: (x[1], x[0])), start=1)}


def three_lists(rows: list[dict]) -> dict[str, dict[int, int]]:
    vec = [(r["id"], (-r["sim"],)) for r in rows if r.get("sim") is not None]
    stk = []
    for r in rows:
        n = len(r.get("stacks") or [])
        k = len(r["an"]["stacks_met"])
        if n >= STACK_LIST_MIN and k:
            stk.append((r["id"], (-k / n, -k)))
    cov = []
    for r in rows:
        a = r["an"]
        if a["req_total"] and a["req_met"]:
            cov.append((r["id"], (-a["req_met"] / a["req_total"], -a["req_met"])))
    return {"vector": _ranks(vec), "stack": _ranks(stk), "coverage": _ranks(cov)}


def rrf(lists: dict[str, dict[int, int]], k: int = RRF_K) -> list[tuple[int, float]]:
    """RRF — Σ 1/(k + 순위). 결과는 [(id, 합)] 큰 순, 같으면 id 작은 순. 합은 순서에만 쓰고 저장·표시하지 않는다."""
    total: dict[int, float] = {}
    for ranks in lists.values():
        for i, r in ranks.items():
            total[i] = total.get(i, 0.0) + 1.0 / (k + r)
    return sorted(total.items(), key=lambda x: (-x[1], x[0]))


# ── 비슷한 정도·권유 ─────────────────────────────────────

def band(sim: float | None, req_met: int, req_total: int, n_stack: int) -> str:
    """세 단계: high | mid | some. 벡터가 있으면 코사인 + 자격요건 몫, 없으면(Ollama 꺼짐) 몫과 기술 수만."""
    cov = (req_met / req_total) if req_total else None
    if sim is not None:
        if sim >= BAND_HIGH_SIM and (cov is None or cov >= BAND_HIGH_COV):
            return "high"
        if sim >= BAND_MID_SIM:
            return "mid"
        return "some"
    if cov is not None and req_total >= 3 and cov >= 0.8 and n_stack >= 2:
        return "high"
    if (cov is not None and cov >= BAND_HIGH_COV) or n_stack >= 3:
        return "mid"
    return "some"


def nudge_ok(r: dict, position: int, prof: dict, *, role_filter_on: bool, nudged_elsewhere: bool) -> bool:
    a = r["an"]
    return (position <= NUDGE_TOP
            and r.get("status_source") not in (None, "unknown")
            and (r.get("dday") is None or r["dday"] >= 0)
            and prof.get("years") is not None
            and role_filter_on
            and r.get("career_known", False)
            and not a["years_short"]
            and a["req_missing"] == 0
            and a["req_total"] > 0
            and a["req_met"] * 2 >= a["req_total"]
            and (len(a["stacks_met"]) >= 2 or a["req_line_met"] >= 1)
            and not nudged_elsewhere)


def reason_codes(r: dict, prof: dict) -> list[str]:
    a = r["an"]
    codes = []
    if a["stacks_met"]:
        codes.append("stack_match")
    if a["req_line_met"]:
        codes.append("req_line_match")
    if prof.get("roles") and set(prof["roles"]) & set(r.get("roles") or []):
        codes.append("role_match")
    if prof.get("regions") and r.get("region") in prof["regions"]:
        codes.append("region_match")
    lines = a["req"]
    if any("years_ok" in x["codes"] for x in lines):
        codes.append("years_ok")
    if any("entry_ok" in x["codes"] for x in lines):
        codes.append("entry_ok")
    if a["stacks_missing"]:
        codes.append("stack_missing")
    if a["years_short"]:
        codes.append("years_short")
    if any(x["status"] == "unknown" for x in lines):
        codes.append("req_unknown")
    return codes


def explainable(r: dict) -> bool:
    """벡터만 맞고 필드 근거가 없으면 카드로 내지 않는다(R1_ranking §6 끝)."""
    a = r["an"]
    return bool(a["stacks_met"] or a["req_line_met"] or a["req_met"])


# ── 한 번에 ─────────────────────────────────────────────

def pick(rows: list[dict], prof: dict, *, applied_refs: set[str] = frozenset(), dismissed_companies: set[int] = frozenset(),
         nudged_companies: dict[int, set[int]] | None = None, limit: int = MAX_COMPANIES) -> dict:
    """후보 공고 → {cards, n_candidates, n_passed, filters}. cards 는 ≤limit, 채우지 않는다.

    nudged_companies: {company_id: 예전에 권유한 공고 id 들} — 같은 회사의 **다른** 공고로는 다시 권하지 않는다.
    """
    prep = prepare(rows, prof, applied_refs=applied_refs, dismissed_companies=dismissed_companies)
    return finish(prep, prof, nudged_companies=nudged_companies, limit=limit)


def prepare(rows: list[dict], prof: dict, *, applied_refs: set[str] = frozenset(),
            dismissed_companies: set[int] = frozenset()) -> dict:
    """벡터 없이 할 수 있는 앞 절반 — 필터 → 묶기 → 줄 판정. 서비스가 이력서 벡터를 만드는 동안 먼저 돌린다(첫 호출 시간)."""
    passed, filters = apply_filters(rows, prof, applied_refs=set(applied_refs), dismissed_companies=set(dismissed_companies))
    folded = fold_groups(passed)
    for r in folded:
        r["an"] = analyze_posting(r, prof)
    return {"folded": folded, "n_candidates": len(rows), "n_passed": len(passed), "filters": filters}


def finish(prep: dict, prof: dict, *, sims: dict[int, float | None] | None = None,
           nudged_companies: dict[int, set[int]] | None = None, limit: int = MAX_COMPANIES) -> dict:
    """뒤 절반 — 세 목록 → RRF → 회사 → 계열 상한 → ≤limit. sims 를 주면 묶은 공고의 코사인을 그것으로 채운다
    (없는 id 는 None — 예전 한 쿼리의 LATERAL 과 같은 값)."""
    nudged_companies = nudged_companies or {}
    folded, filters = prep["folded"], prep["filters"]
    if sims is not None:
        for r in folded:
            r["sim"] = sims.get(r["id"])
    lists = three_lists(folded)
    fused = rrf(lists)
    by_id = {r["id"]: r for r in folded}
    fused_rank = {i: n for n, (i, _) in enumerate(fused, start=1)}
    companies: dict[int, list[dict]] = {}
    order: list[int] = []
    for i, _ in fused:
        r = by_id[i]
        if not explainable(r):
            continue
        cid = r["company_id"]
        if cid not in companies:
            companies[cid] = []
            order.append(cid)
        companies[cid].append(r)
    fam_n: dict[str, int] = {}
    cards = []
    for cid in order:
        best = companies[cid][0]
        f = family(best.get("company_norm"), cid)
        if fam_n.get(f, 0) >= FAMILY_CAP:
            continue
        fam_n[f] = fam_n.get(f, 0) + 1
        pos = len(cards) + 1
        before = nudged_companies.get(cid, set())
        elsewhere = bool(before) and best["id"] not in before and not (set(best["group_ids"]) & before)
        nudge = nudge_ok(best, pos, prof, role_filter_on=filters["applied"]["role"], nudged_elsewhere=elsewhere)
        a = best["an"]
        cards.append({
            "position": pos, "row": best, "also": companies[cid][1] if len(companies[cid]) > 1 else None,
            "family": f,
            "ranks": {"vector": lists["vector"].get(best["id"]), "stack": lists["stack"].get(best["id"]),
                      "coverage": lists["coverage"].get(best["id"]), "fused": fused_rank[best["id"]]},
            "band": band(best.get("sim"), a["req_met"], a["req_total"], len(a["stacks_met"])),
            "codes": reason_codes(best, prof),
            "nudge": nudge,
            "nudge_trigger": (("deadline_soon" if best.get("dday") is not None and best["dday"] <= 7 else "list")
                              if nudge else None),
        })
        if len(cards) >= limit:
            break
    return {"cards": cards, "n_candidates": prep["n_candidates"], "n_passed": prep["n_passed"], "filters": filters}


# ── 이력서 줄 고르기 ─────────────────────────────────────

def best_resume_lines(lines: list[dict], row: dict, n: int = 3) -> list[dict]:
    """공고와 가장 많이 겹치는 내 이력서 줄 ≤n — 공고 기술이 그 줄에 있으면 2, 공고 낱말 하나에 1. 2 미만은 안 고른다."""
    st = [s.lower() for s in (row.get("stacks") or []) if s]
    ptok = tokens(" ".join((row.get("qualifications") or "", row.get("preferences") or "", row.get("main_tasks") or "",
                            row.get("title") or "")))
    scored = []
    for i, ln in enumerate(lines):
        s = 2 * len(techcanon.mentioned(ln["text"], st))
        s += len(tokens(ln["text"]) & ptok)
        if s >= 2:
            scored.append((-s, i, ln))
    scored.sort(key=lambda x: (x[0], x[1]))
    return [ln for _, _, ln in scored[:n]]
