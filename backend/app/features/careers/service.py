"""커리어 후기 API — 연도·회사·회사 유형으로 잘라 '누가 어떤 스펙으로 어디에 갔나'를 센다.

경험담(career_story)은 4천여 건이라 한 번 읽어 캐시하고, 거르기·세기는 여기서 한다.
표본이 MIN_N 건 미만인 칸은 비율을 내지 않는다(건수만) — careers/report.py 와 같은 규칙.
본문(career_post.body)은 열쇠(settings.careers_key)를 아는 요청에만 붙인다.
"""
from __future__ import annotations

import hmac
import re
from collections import Counter, defaultdict
from statistics import median

from app.core.config import settings
from app.core.exceptions import NotFound
from app.features.careers import repository
from app.utils.cache import cached

MIN_N = 3
UNKNOWN = "확인되지 않음"
FILTERS = ("year", "company", "type", "level", "kind", "role", "origin", "q")
YB_BANDS = [("1년 미만", 0, 1), ("1~3년", 1, 3), ("3~5년", 3, 5), ("5~10년", 5, 10), ("10년 이상", 10, 99)]


# ── 읽기 ───────────────────────────────────────────────────────────────

def _rows() -> list[dict]:
    return cached(("careers", "rows"), repository.stories)


def _blank(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip().lower() in ("", "null", "none", "없음", "모름", UNKNOWN.lower()))


def _strs(v) -> list[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if not isinstance(x, (dict, list)) and not _blank(x)]
    return [] if _blank(v) else [str(v).strip()]


def _d(r: dict, *keys):
    cur = r.get("data") or {}
    for k in keys:
        cur = cur.get(k) if isinstance(cur, dict) else None
    return cur


def _match(r: dict, f: dict) -> bool:
    if f.get("year") and str(r.get("year")) != str(f["year"]):
        return False
    if f.get("company") and r.get("company_key") != f["company"] and r.get("company") != f["company"]:
        return False
    for k, col in (("type", "company_type"), ("level", "level"), ("kind", "kind"), ("role", "role"), ("origin", "origin")):
        if f.get(k) and (r.get(col) or "") != f[k]:
            return False
    if f.get("q"):
        hay = " ".join(str(x) for x in (r.get("title"), r.get("company"), _d(r, "summary"), r.get("role"),
                                        " ".join(_strs(_d(r, "stack")))) if x)
        if f["q"].lower() not in hay.lower():
            return False
    return True


def _filtered(f: dict) -> list[dict]:
    f = {k: v for k, v in f.items() if v not in (None, "")}
    return [r for r in _rows() if _match(r, f)]


# ── 세기 ───────────────────────────────────────────────────────────────

def _top(c: Counter, n: int = 10) -> list[list]:
    return [[k, v] for k, v in c.most_common(n) if k]


def _share(c: Counter, total: int, n: int = 8) -> list[list]:
    if total < MIN_N:
        return _top(c, n)
    return [[k, v, round(100 * v / total)] for k, v in c.most_common(n) if k]


def _med(xs: list[float]) -> float | None:
    return round(median(xs), 1) if xs else None


_CERT_ALIAS = [(r"정처기|정보처리\s?기사", "정보처리기사"), (r"정보처리\s?산업기사", "정보처리산업기사"),
               (r"(?i)sqld", "SQLD"), (r"(?i)sqlp", "SQLP"), (r"(?i)adsp", "ADsP"), (r"(?i)aws.*saa|solutions?\s?architect", "AWS SAA"),
               (r"(?i)aws.*(clf|practitioner)", "AWS CLF"), (r"(?i)cka", "CKA"), (r"빅데이터\s?분석\s?기사", "빅데이터분석기사"),
               (r"정보보안\s?기사", "정보보안기사"), (r"리눅스\s?마스터\s?1", "리눅스마스터 1급"), (r"리눅스\s?마스터", "리눅스마스터 2급"),
               (r"네트워크\s?관리사", "네트워크관리사"), (r"(?i)topcit", "TOPCIT"), (r"한국사", "한국사능력검정")]
_LANG_ALIAS = [(r"(?i)(?:opic|오픽)\s*(AL|IH|IM\s?[1-3]?|IL)", lambda m: "OPIc " + m.group(1).replace(" ", "").upper()),
               (r"(?i)(?:토익\s?스피킹|toeic\s?speaking)\s*(\S+)?", lambda m: "토익스피킹" + (" " + m.group(1) if m.group(1) else "")),
               (r"(?i)(?:토익|toeic)\s*(\d{3})", lambda m: f"토익 {int(m.group(1)) // 50 * 50}점대"),
               (r"(?i)jlpt\s*(N[1-5])", lambda m: "JLPT " + m.group(1).upper())]


def _cert(x: str) -> str:
    for rx, name in _CERT_ALIAS:
        if re.search(rx, x):
            return name
    return x


def _lang(x: str) -> str:
    for rx, fn in _LANG_ALIAS:
        m = re.search(rx, x)
        if m:
            return fn(m)
    return x


_GPA = re.compile(r"(\d\.\d+)\s*(?:/\s*(4\.[035]|4|100))?")


def _gpa(s: str) -> float | None:
    """4.5 만점으로 맞춘 학점. 숫자가 없으면('3점 후반') None."""
    m = _GPA.search(s or "")
    if not m:
        return None
    v = float(m.group(1))
    scale = float(m.group(2)) if m.group(2) else 4.5
    if scale == 100 or v > 4.5:
        return None
    return round(v * 4.5 / scale, 2) if scale in (4.0, 4.3) else v if 1.5 <= v <= 4.5 else None


_TIER = [("백준 다이아·루비", r"다이아|루비|diamond|ruby"), ("백준 플래티넘", r"플래|플레|platinum"),
         ("백준 골드", r"골드|골\d|gold"), ("백준 실버", r"실버|silver"), ("백준 브론즈", r"브론즈|bronze"),
         ("프로그래머스 Lv3 이상", r"(?:lv|level|레벨|단계)\s*\.?\s*[3-5]|[3-5]\s*단계"),
         ("프로그래머스 Lv1~2", r"(?:lv|level|레벨)\s*\.?\s*[12]|[12]\s*단계"), ("리트코드", r"(?i)leetcode|리트코드"),
         ("SWEA", r"(?i)swea|sw\s?역량"), ("코딩테스트 준비", r"코테|코딩\s?테스트")]


def _tier(s: str) -> str | None:
    for name, rx in _TIER:
        if re.search(rx, s or "", re.I):
            return name
    return None


def _yb_band(y) -> str | None:
    if not isinstance(y, (int, float)):
        return None
    for name, lo, hi in YB_BANDS:
        if lo <= y < hi:
            return name
    return None


def _spec(rs: list[dict]) -> dict:
    """스펙 묶음 — 학력·학점·자격증·어학·대외활동·수상·인턴·알고리즘·나이·경력."""
    n = len(rs)
    spec = [(_d(r, "spec") or {}) for r in rs]
    with_spec = sum(1 for s in spec if any(_strs(v) for v in s.values()))
    gpas = [g for s in spec if (g := _gpa(str(s.get("gpa") or "")))]
    ages = [r["age"] for r in rs if isinstance(r.get("age"), int)]
    ybs = [r["years_before"] for r in rs if isinstance(r.get("years_before"), (int, float)) and r["years_before"] > 0]
    return {
        "n": n, "with_spec": with_spec,
        "levels": _share(Counter(r.get("level") for r in rs), n),
        "education": _share(Counter(r.get("education") or UNKNOWN for r in rs), n),
        "gpa": {"n": len(gpas), "median": _med(gpas),
                "bands": _top(Counter("4.0 이상" if g >= 4.0 else "3.5~4.0" if g >= 3.5 else "3.0~3.5" if g >= 3.0 else "3.0 미만"
                                      for g in gpas), 4)},
        "certs": _top(Counter(_cert(x) for s in spec for x in {*_strs(s.get("certs"))}), 12),
        "language": _top(Counter(_lang(x) for s in spec for x in _strs(s.get("language"))), 10),
        "activities": _top(Counter(x for s in spec for x in _strs(s.get("activities"))), 12),
        "awards": _top(Counter(x for s in spec for x in _strs(s.get("awards"))), 8),
        "internships": _top(Counter(x for s in spec for x in _strs(s.get("internships"))), 8),
        "algorithm": _top(Counter(t for s in spec if (t := _tier(str(s.get("algorithm") or "")))), 8),
        "age": {"n": len(ages), "median": _med(ages)},
        "years_before": {"n": len(ybs), "median": _med(ybs)},
        "stack": _top(Counter(x for r in rs for x in _strs(_d(r, "stack"))), 14),
        "programs": _top(Counter(r.get("program") for r in rs if r.get("program")), 8),
    }


def _brief(r: dict) -> dict:
    return {"id": r["id"], "title": r.get("title"), "source": r.get("source"), "year": r.get("year"),
            "kind": r.get("kind"), "company": r.get("company"), "company_type": r.get("company_type"),
            "role": r.get("role"), "level": r.get("level"), "years_before": r.get("years_before"),
            "origin": r.get("origin"), "education": r.get("education"), "summary": _d(r, "summary"),
            "steps": [s.get("step") for s in (_d(r, "path") or []) if isinstance(s, dict) and s.get("step")][:8]}


def _moves(rs: list[dict]) -> dict:
    """경력직 — 어디서(출발지 갈래) 어디로(회사 유형·회사) 몇 년 차에 갔나."""
    mv = [r for r in rs if r.get("origin")]
    n = len(mv)
    matrix = Counter((r["origin"], r.get("company_type") or "미분류") for r in mv)
    dest = Counter((r["company"], r.get("company_type")) for r in mv if r.get("company") and not r.get("program"))
    by_band: dict[str, Counter] = defaultdict(Counter)
    for r in mv:
        if (b := _yb_band(r.get("years_before"))):
            by_band[b][r.get("company_type") or "미분류"] += 1
    return {
        "n": n,
        "origins": _share(Counter(r["origin"] for r in mv), n, 14),
        "matrix": [{"origin": o, "type": t, "n": c} for (o, t), c in matrix.most_common()],
        "years": [{"band": b, "n": sum(by_band[b].values()), "types": _top(by_band[b], 6)} for b, _, _ in YB_BANDS],
        "destinations": [{"company": c, "type": t, "n": k} for (c, t), k in dest.most_common(30)],
        "transitions": _share(Counter(r.get("transition_cat") for r in rs if r.get("transition_cat")), len(rs), 10),
        "examples": [_brief(r) for r in mv if r.get("company") and len(_d(r, "path") or []) >= 2][:80],
    }


def _paths(rs: list[dict]) -> dict:
    """어떤 길로 왔나 — 경로 단계의 갈래·준비 방법·전형."""
    n = len(rs)
    pm = [m for r in rs if isinstance((m := _d(r, "prep_months")), (int, float)) and 0 < m < 120]
    return {
        "tags": _share(Counter(t for r in rs for t in (_d(r, "path_tags") or [])), n, 10),
        "prep": _top(Counter(x for r in rs for x in _strs(_d(r, "prep_methods"))), 12),
        "prep_months": {"n": len(pm), "median": _med(pm)},
        "interviews": _top(Counter(x for r in rs for x in _strs(_d(r, "selection", "interviews"))), 10),
        "coding_test": _top(Counter(x for r in rs for x in _strs(_d(r, "selection", "coding_test"))), 8),
    }


def _applied(rs: list[dict]) -> list[dict]:
    """같이 지원한 회사들 — 어디서 붙고 어느 단계에서 떨어졌나(other_companies)."""
    agg: dict[str, dict] = {}
    for r in rs:
        for o in _d(r, "other_companies") or []:
            co = o.get("company") if isinstance(o, dict) else None
            if _blank(co):
                continue
            res = str(o.get("result") or "")
            a = agg.setdefault(co.strip(), {"company": co.strip(), "pass": 0, "fail": 0, "stages": Counter()})
            if "불" in res or "탈락" in res:
                a["fail"] += 1
                if not _blank(o.get("stage")):
                    a["stages"][str(o["stage"])] += 1
            elif "합격" in res:
                a["pass"] += 1
    out = sorted(agg.values(), key=lambda a: -(a["pass"] + a["fail"]))[:40]
    return [a | {"stages": _top(a["stages"], 4)} for a in out]


def _voices(rs: list[dict], key: tuple[str, ...], n: int = 30) -> list[dict]:
    out = []
    for r in rs:
        for t in _strs(_d(r, *key)):
            out.append({"t": t, "id": r["id"], "company": r.get("company"), "year": r.get("year")})
            break                                       # 한 글에서 하나씩 — 한 사람 말이 칸을 채우지 않게
        if len(out) >= n:
            break
    return out


def _docs(rs: list[dict]) -> dict:
    ap = [(_d(r, "application") or {}) for r in rs]
    return {k: _top(Counter(x for a in ap for x in _strs(a.get(k))), 12)
            for k in ("resume_points", "portfolio_points", "portfolio_projects", "cover_letter_points", "cover_letter_questions")}


# ── 전형별 준비(prep) ───────────────────────────────────────────────────
# 공고의 전형 단계(코딩테스트·과제·컬처핏 인터뷰…)마다 "후기에서는 어땠나" 를 센다. 갈래 규칙은 공고
# 쪽과 한 벌이다(jobs.hiring_tests.STAGES). 준비 팁 원고는 public/prep/stages.json — 여기는 숫자와
# 후기의 목소리(형식·받은 질문·조언)만 낸다.

_NONE = re.compile(r"\s*(없음|언급\s*없음|모름|해당\s*없음|null|none|-)?\s*(\(|$)", re.I)
_YES = re.compile(r"^\s*있음\s*[(:：]?\s*|\)\s*$")
_REASON = re.compile(r"부족|미흡|실수|못\s?|긴장|당황|어려|아쉬|않|없|약하|낮|차이|의심|실패|미달|애매|표상|피상|막혔|헤맸|놓쳤")
_ASK_STAGES = {"live", "presentation", "english", "culture", "screen", "tech", "exec"}   # 받은 질문을 보여 줄 면접 갈래


def _said(v) -> list[str]:
    """'없음'·'언급 없음'·'모름' 은 빈 값. '있음(구현 3시간)' → '구현 3시간', 그냥 '있음' 은 ''."""
    out = []
    for x in _strs(v):
        if _NONE.match(x):
            continue
        out.append(_YES.sub("", x).strip())
    return out


def _story_stages(r: dict) -> dict[str, list[str]]:
    """경험담 하나 → {갈래: [그 갈래를 말한 짧은 글(형식)]}"""
    from app.features.jobs.hiring_tests import stages_in
    got: dict[str, list[str]] = defaultdict(list)
    for x in _said(_d(r, "selection", "coding_test")):
        got["live" if re.search(r"라이브|live", x, re.I) else "coding"].append(x)
    for x in _said(_d(r, "selection", "assignment")):
        got["assignment"].append(x)
    for x in _strs(_d(r, "selection", "interviews")):
        for k in stages_in(x):
            got[k].append(x)
    return got


def prep() -> dict:
    return cached(("careers", "prep"), _prep)


def _prep() -> dict:
    from app.features.jobs.hiring_tests import STAGE_KEYS, STAGES
    rx = dict(STAGES)
    rs = _rows()
    per: dict[str, dict] = {k: {"n": 0, "types": Counter(), "formats": Counter(), "questions": Counter(),
                                "q_show": {}, "advice": []}
                            for k in STAGE_KEYS}
    for r in rs:
        for k, said in _story_stages(r).items():
            p = per[k]
            p["n"] += 1
            p["types"][r.get("company_type") or "미분류"] += 1
            # 형식은 이름만 적힌 것('코테', '인성면접')이 아니라 어떻게 봤는지 적힌 것만 —
            # '구현·알고리즘, 2차는 BFS/DFS', '1차 면접(라이브 코딩 포함)'.
            for x in said:
                if 6 <= len(x) <= 60 and (re.search(r"[(,·/]|\d", x) or len(x) >= 14):
                    p["formats"][x] += 1
            if k in _ASK_STAGES:
                for q in _strs(_d(r, "selection", "notable_questions")):
                    if len(q) <= 60:
                        qk = re.sub(r"\s+", "", q)          # '지원동기' = '지원 동기'
                        p["questions"][qk] += 1
                        p["q_show"].setdefault(qk, q)
            # 그 갈래를 말한 조언만 — 한 글에서 하나씩.
            for a in _strs(_d(r, "advice")):
                if rx[k].search(a) and len(a) <= 90 and len(p["advice"]) < 40:
                    p["advice"].append({"t": a, "id": r["id"], "company": r.get("company"), "year": r.get("year")})
                    break
    # 왜 조심해야 하나 — 두 가지 근거.
    #  fails: 경험담의 '같이 지원한 회사'(other_companies)에서 그 단계에서 떨어졌다고 적은 건수.
    #  fail_reasons: 불합격 경험담이 꼽은 떨어진 이유(key_factors). 이유 문장이 단계를 말하면 그 단계로,
    #                아니면 글 요약이 말한 단계가 하나뿐일 때 그 단계로 센다.
    from app.features.jobs.hiring_tests import stages_in
    fails: Counter = Counter()
    reasons: dict[str, list[dict]] = defaultdict(list)
    for r in rs:
        for o in _d(r, "other_companies") or []:
            if isinstance(o, dict) and re.search(r"불|탈락", str(o.get("result") or "")):
                for k in stages_in(str(o.get("stage") or "")):
                    fails[k] += 1
        if (r.get("kind") or "") != "불합격":
            continue
        ctx = stages_in(" ".join([str(_d(r, "summary") or "")] +
                                 [str(s.get("step")) for s in (_d(r, "path") or []) if isinstance(s, dict)]))
        for t in _strs(_d(r, "key_factors")):
            # 이유를 말하는 문장만 — '과제 전형 합격'·'코딩테스트에서 떨어짐'·'인턴 기간' 은 이유가 아니다.
            # '~하지 않기'·'~하라' 같은 다짐·조언 문장도 뺀다(이유가 아니다).
            if (len(t) > 60 or not _REASON.search(t) or re.search(r"합격|통과|수령", t)
                    or re.search(r"(않기|하기|하라|하세요|할 것|말자|하자)\s*$", t)):
                continue
            own = stages_in(t)
            for k in (own or (ctx if len(ctx) == 1 else [])):
                if len(reasons[k]) < 12 and not any(v["id"] == r["id"] or v["t"] == t for v in reasons[k]):
                    reasons[k].append({"t": t, "id": r["id"], "company": r.get("company"), "year": r.get("year")})
    return {
        "total": len(rs),
        "stages": {k: {"n": p["n"], "fails": fails[k], "fail_reasons": reasons[k],
                       "types": _top(p["types"], 6), "formats": _top(p["formats"], 12),
                       "questions": [[p["q_show"][q], c] for q, c in p["questions"].most_common(12)],
                       "advice": p["advice"][:12]}
                   for k, p in per.items()},
    }


# ── 응답 ───────────────────────────────────────────────────────────────

def overview(f: dict) -> dict:
    key = tuple(f.get(k) for k in FILTERS)
    return cached(("careers", "overview", key), lambda: _overview(f))


def _overview(f: dict) -> dict:
    allrows = _rows()
    if not allrows:
        raise NotFound("커리어 후기가 아직 DB 에 없다(python -m store.ingest.careers)")
    rs = _filtered(f)
    n = len(rs)
    years = Counter(r.get("year") for r in rs if r.get("year"))
    by_year = []
    for y in sorted(years, reverse=True):
        yr = [r for r in rs if r.get("year") == y]
        by_year.append({"year": y, "kinds": _top(Counter(r.get("kind") for r in yr), 6),
                        "types": _top(Counter(r.get("company_type") for r in yr), 8)} | _spec(yr))
    by_type = []
    for t, c in Counter(r.get("company_type") for r in rs).most_common():
        tr = [r for r in rs if r.get("company_type") == t]
        by_type.append({"type": t, "companies": _top(Counter(r.get("company") for r in tr if r.get("company")), 10)}
                       | _spec(tr))
    cos = Counter((r["company_key"], r["company"], r.get("company_type")) for r in rs
                  if r.get("company_key") and not r.get("program"))
    progs = Counter((r["company_key"], r["program"]) for r in rs if r.get("program"))
    c = repository.counts()
    return {
        "updated_at": c.get("updated_at"), "total": {k: c.get(k) for k in ("posts", "stories", "counted")},
        "n": n, "filters": {k: f.get(k) for k in FILTERS if f.get(k)},
        "facets": {
            "years": sorted(([y, v] for y, v in Counter(r.get("year") for r in allrows if r.get("year")).items()), reverse=True),
            "types": _top(Counter(r.get("company_type") for r in allrows), 20),
            "levels": _top(Counter(r.get("level") for r in allrows), 10),
            "kinds": _top(Counter(r.get("kind") for r in allrows), 12),
            "roles": _top(Counter(r.get("role") for r in allrows), 16),
            "origins": _top(Counter(r.get("origin") for r in allrows if r.get("origin")), 16),
        },
        "companies": [{"key": k, "name": nm, "type": t, "n": v} for (k, nm, t), v in cos.most_common(80)],
        "programs": [{"key": k, "name": nm, "n": v} for (k, nm), v in progs.most_common(30)],
        "spec": _spec(rs),
        "by_year": by_year,
        "by_type": by_type,
        "moves": _moves(rs),
        "paths": _paths(rs),
        "applied": _applied(rs),
        "docs": _docs(rs),
        "voices": {"factors": _voices(rs, ("key_factors",)), "advice": _voices(rs, ("advice",)),
                   "questions": _voices(rs, ("selection", "notable_questions"))},
    }


def stories(f: dict, offset: int = 0, limit: int = 50) -> dict:
    rs = _filtered(f)
    return {"n": len(rs), "offset": offset, "items": [_brief(r) for r in rs[offset: offset + limit]]}


def _key_ok(key: str | None) -> bool:
    return bool(settings.careers_key) and bool(key) and hmac.compare_digest(settings.careers_key, key)


def story(post_id: str, key: str | None) -> dict:
    r = repository.story(post_id)
    if r is None:
        raise NotFound(f"후기 {post_id} 없음")
    ok = _key_ok(key)
    out = {k: v for k, v in r.items() if k not in ("body", "data")} | (r.get("data") or {})
    out["body"] = r.get("body") if ok else None
    out["body_locked"] = not ok
    out["body_chars"] = len(r.get("body") or "")
    return out


def roster() -> dict:
    return cached(("careers", "roster"), _roster)


def _n(x: dict) -> int:
    """명단 한 줄의 인원 — 모델이 글자('3명')로 적기도 한다."""
    m = re.search(r"\d+", str(x.get("count") or ""))
    return max(1, int(m.group())) if m else 1


def _year(v) -> int | None:
    m = re.search(r"(19|20)\d{2}", str(v or ""))
    return int(m.group()) if m else None


def _roster() -> dict:
    posts = [p for p in repository.roster() if p.get("it")]
    people = [x | {"year": _year(x.get("year"))} for p in posts for x in (p.get("rows") or []) if isinstance(x, dict)]
    orgs: dict[str, list] = defaultdict(list)
    for x in people:
        if not _blank(x.get("org")):
            orgs[x["org"]].append(x)

    def cnt(xs, k):
        c = Counter()
        for x in xs:
            if not _blank(x.get(k)):
                c[x[k]] += _n(x)
        return c

    def total(xs):
        return sum(_n(x) for x in xs)

    return {
        "posts": len(posts), "people": total(people),
        "years": sorted(([y, v] for y, v in cnt(people, "year").items()), reverse=True),
        "orgs": [{"org": o, "n": total(xs), "type": _top(cnt(xs, "org_type"), 1)[0][0] if cnt(xs, "org_type") else None,
                  "schools": _top(cnt(xs, "school"), 8), "majors": _top(cnt(xs, "major"), 6),
                  "cs": sum(_n(x) for x in xs if x.get("major_cs") is True),
                  "years": sorted(([y, v] for y, v in cnt(xs, "year").items()), reverse=True)}
                 for o, xs in sorted(orgs.items(), key=lambda kv: -total(kv[1]))[:60]],
        "schools": _top(cnt(people, "school"), 20),
    }


# ── 합격·지원 스펙(독취사, 039) — 공고별 검사의 '이 회사·직무 합격자 스펙' ─────────────────────

PEER_MIN_N = 5                       # 이보다 적으면 그 범위는 내지 않는다(사람 몇 명의 스펙이 그대로 드러나지 않게)
PEER_COMPANY_MIN_N = 10              # 회사 범위는 더 높게 — 한 회사의 몇 명이면 사람을 짐작할 수 있다
PASSED = ("서류", "필기", "합격")      # 서류 이상 붙은 글만 — 서류탈락·평가요청은 '붙은 사람' 이 아니다
# 학점은 학점·평점·GPA 낱말 바로 뒤의 숫자만 — 'Spring Boot 2.7'·'Python 3.10'·'2019.03' 을 학점으로 읽었다(2026-12-17 검토)
_MY_GPA = re.compile(r"(?:학점|평점|GPA)\s*[:：]?\s*(\d\.\d{1,2})(?!\d)\s*(?:/\s*(4\.[035]|4)(?![\d.])|\(\s*(4\.[035]|4)\s*만점\s*\))?", re.I)
# 토익(스피킹 아님) 뒤에 날짜가 끼어도('토익 2023.05 870점') 세 자리 점수만 — 연도 네 자리는 점수가 아니다
_MY_TOEIC = re.compile(r"(?:토익|TOEIC)(?!\s*(?:스피킹|speaking|S&W))\s*[:：]?\s*(?:\d{4}[.\-/]\d{1,2}\.?\s*)?(?<!\d)(\d{3})(?![\d.])", re.I)
_NOT_YET = re.compile(r"^\s*\(?\s*(?:필기(?!\s*[·,/및]?\s*실기)|준비|예정|응시|공부|취득\s*예정)")   # '필기·실기 합격'은 가진 것


def _spec_rows() -> list[dict]:
    return cached(("careers", "specs"), repository.specs)


def _q(xs: list[float]) -> dict | None:
    """사분위(25·50·75%) — 표본이 PEER_MIN_N 보다 적으면 None."""
    if len(xs) < PEER_MIN_N:
        return None
    s = sorted(xs)
    at = lambda p: s[min(len(s) - 1, int(p * (len(s) - 1) + 0.5))]  # noqa: E731
    return {"p25": at(0.25), "p50": at(0.5), "p75": at(0.75), "n": len(s)}


def _above(xs: list[float], mine: float | None) -> int | None:
    """내 값이 붙은 사람들 사이 어디쯤인가(%) — 같은 값은 반만 센다(동점이 많으면 낮게 읽히지 않게)."""
    if mine is None or len(xs) < PEER_MIN_N:
        return None
    return round(100 * (sum(x < mine for x in xs) + 0.5 * sum(x == mine for x in xs)) / len(xs))


def my_spec(edu: str, text: str) -> dict:
    """이력서에서 학점(학력 칸에서, 낱말 바로 뒤)·토익·자격증만 줍는다. 못 믿을 값이면 비운다. 글은 응답·로그에 싣지 않는다."""
    m = _MY_GPA.search(edu or "")
    scale = (m.group(2) or m.group(3)) if m else None
    gpa = _gpa(f"{m.group(1)}/{scale}" if scale else m.group(1)) if m else None
    t = _MY_TOEIC.search(text or "")
    toeic = int(t.group(1)) if t and 100 <= int(t.group(1)) <= 990 else None
    return {"gpa": gpa, "toeic": toeic, "certs": _my_certs(text or "")}


def _my_certs(text: str) -> set[str]:
    """이력서에 있는 자격증(같은 별칭 규칙) — '필기 합격'·'준비 중'·'예정' 이 바로 뒤에 붙은 것은 아직 없는 것으로 본다."""
    have = set()
    for rx, name in _CERT_ALIAS:
        for m in re.finditer(rx, text):
            if not _NOT_YET.match(text[m.end():m.end() + 12]):
                have.add(name)
                break
    return have


_ALIAS_NAMES = {n for _, n in _CERT_ALIAS}


def _has_cert(name: str, have: set[str], text: str) -> bool:
    """붙은 사람들이 가진 자격증이 내 이력서에도 있나 — 별칭 규칙에 있으면 그 판정, 없으면 이름 그대로(띄어쓰기·대소문자 무시)."""
    if name in have:
        return True
    if name in _ALIAS_NAMES:
        return False
    rx = r"\s*".join(map(re.escape, name.replace(" ", "")))
    return any(not _NOT_YET.match(text[m.end():m.end() + 12]) for m in re.finditer(rx, text, re.I))


def peers(names: list[str], keys: list[str], family: str, hire: str, mine: dict | None, text: str = "") -> dict | None:
    """공고와 같은 직무군·채용 형태에 서류 이상 붙은 사람들의 스펙 분포 — 이 회사가 PEER_COMPANY_MIN_N 이상이면 이 회사만,
    아니면 직무군·채용 형태 전체. 직무군·채용 형태가 다른 사람과는 섞지 않는다(경력 공고에 신입 분포를 대지 않는다)."""
    keyset, nameset = {k for k in keys if k}, {n for n in names if n}
    same = [r for r in _spec_rows() if r.get("stage") in PASSED and r.get("job_family") == family and r.get("hire_type") == hire]
    at_co = [r for r in same if r.get("company_key") in keyset or r.get("company") in nameset]
    if len(at_co) >= PEER_COMPANY_MIN_N:
        kind, got = "company", at_co
    elif len(same) >= PEER_MIN_N:
        kind, got = "family_hire", same
    else:
        return None
    # 학점은 4.5 만점으로 맞춰 잰다(잡코리아는 만점을 주고, 독취사는 적힌 글만 있다 — 없으면 4.5 로 본다).
    gpas = [r["gpa"] * 4.5 / float(r["gpa_max"]) if r.get("gpa_max") else r["gpa"] for r in got if r.get("gpa")]
    toeics = [float(r["toeic"]) for r in got if r.get("toeic")]
    # 자격증 이름·인턴 여부는 독취사 글로만 잔다 — 잡코리아는 자격증 이름 없이 개수만 주고, 인턴은 했을 때만 적혀 있어
    # 섞으면 자격증 비율은 낮게, 인턴 비율은 높게 쏠린다.
    named = [r for r in got if (r.get("source") or "dokchi") == "dokchi"]
    certs = Counter(_cert(c) for r in named for c in (r.get("certs") or []) if c)
    known_intern = [r["intern"] for r in named if r.get("intern") is not None]
    years = sorted(r["year"] for r in got if r.get("year"))
    mine = mine or {}
    have = mine.get("certs") or set()
    return {
        "scope": kind, "label": f"{names[0]} · {family} · {hire}" if kind == "company" and names else f"{family} · {hire}",
        "n": len(got), "min_n": PEER_MIN_N,
        "years": [years[len(years) // 4], years[(3 * len(years)) // 4]] if len(years) >= PEER_MIN_N else None,
        "stages": _top(Counter(r["stage"] for r in got), 3),
        "gpa": _q(gpas), "toeic": _q(toeics),
        "certs": [[c, v, round(100 * v / len(named))] for c, v in certs.most_common(6) if v >= 2] if len(named) >= PEER_MIN_N else [],
        "intern": round(100 * sum(known_intern) / len(known_intern)) if len(known_intern) >= PEER_MIN_N else None,
        "mine": {"gpa": mine.get("gpa"), "gpa_above": _above(gpas, mine.get("gpa")),
                 "toeic": mine.get("toeic"), "toeic_above": _above(toeics, mine.get("toeic")),
                 "certs": [c for c, _ in certs.most_common(6) if c and _has_cert(c, have, text)]},
    }
