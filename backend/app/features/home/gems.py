"""숨은 알짜 회사 — 이름은 덜 알려졌지만 개발 문화가 분명하고, 요즘 기술을 쓰고, 급여가 많이 낮지 않은 중소·중견.

'좋은 회사'를 우리가 판정하지 않는다. 회사가 공고에 직접 적은 것과 공개 통계만으로 거른다:

  · 덜 알려짐 — 중소·중견, 직원 500명 이하(모르면 중소만), 채용대행·헤드헌팅 제외
  · 문화      — 모집중 공고 본문에 적힌 개발 문화 신호(코드 리뷰·테스트·스터디·컨퍼런스 지원 …)가 MIN_CULTURE 가지 이상
  · 트렌드    — 공고 기술 스택 중 요즘 기술(TREND)이 MIN_TREND 개 이상
  · 급여      — 회사 평균 연봉(국민연금 추정, 없으면 원티드)이 같은 인원 규모 평균의 MIN_PAY_RATIO 이상.
                원티드 값은 여러 회사에 같은 숫자가 반복되는 일이 많아(5,852·5,932·6,032만원이 수십 곳)
                회사 고유 값이 아니다 — GENERIC_MIN 곳 이상에서 같은 값이면 버린다.
                급여를 확인할 수 없는 회사는 뺀다(낮은지 아닌지 모르는 것을 '낮지 않다'고 말하지 않는다).

회사 평균 연봉은 개발자만이 아니라 전 직원 평균이고, 규모 평균도 전 직종(대졸 이상)이다 — 화면에 그렇게 적는다.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from app.features.company_facts.service import co_norm
from app.features.home import repository
from app.features.home.industry import classify
from app.features.home.service import AGENCY, display_name
from app.utils.cache import cached

# 개발 문화 신호 — 이름 → PostgreSQL 정규식(~*, 대소문자 무시)
CULTURE: dict[str, str] = {
    "코드 리뷰": r"코드\s*리뷰|code\s*review|PR\s*리뷰",
    "테스트 코드": r"테스트\s*코드|단위\s*테스트|TDD|test\s*code",
    "CI/CD": r"CI\s*/\s*CD|github\s*actions|jenkins|argo\s*cd",
    "사내 스터디": r"스터디",
    "컨퍼런스 지원": r"컨퍼런스|세미나\s*참[석가]",
    "도서 지원": r"도서\s*(구입|구매)?\s*지원|책\s*구입",
    "기술 공유": r"기술\s*공유|테크\s*톡|tech\s*talk|기술\s*블로그|테크\s*블로그",
    "오픈소스": r"오픈\s*소스|open\s*source",
    "페어 프로그래밍": r"페어\s*프로그래밍|pair\s*programming|몹\s*프로그래밍",
    "회고": r"회고",
}
# 요즘 기술 — job_facet.stacks 의 표기(소문자 비교)
TREND = {
    "kotlin", "go", "golang", "rust", "typescript", "next.js", "nextjs", "kubernetes", "k8s", "terraform",
    "kafka", "graphql", "llm", "langchain", "pytorch", "swift", "flutter", "argo", "argocd", "fastapi",
    "nestjs", "webflux", "grpc", "spring boot", "react", "elasticsearch", "airflow", "spark", "aws", "gcp",
}
MIN_CULTURE = 4
MIN_TREND = 3
MIN_PAY_RATIO = 0.9
MAX_EMPLOYEES = 500
GENERIC_MIN = 5

# 규모 평균의 인원 구간(market_wage_size.size)
BANDS = [(5, 9, "5~9인"), (10, 29, "10~29인"), (30, 99, "30~99인"), (100, 299, "100~299인"),
         (300, 499, "300~499인"), (500, 10**9, "500인이상")]


def band_of(employees: int | None) -> str | None:
    if not employees or employees < 5:
        return None
    return next(name for lo, hi, name in BANDS if lo <= employees <= hi)


def _tokens(name: str) -> set[str]:
    """같은 회사의 다른 표기를 잇는 낱말 — '버즈빌(buzzvil)' ↔ 'Buzzvil', '핀다' ↔ '핀다(FINDA)'."""
    n = co_norm(name)
    out = {re.sub(r"\(.*?\)", "", n)} | set(re.findall(r"\((.*?)\)", n))
    return {t for t in out if len(t) >= 2}


def group_same(rows: list[dict]) -> list[list[dict]]:
    """표기만 다른 같은 회사를 한 묶음으로(낱말 하나라도 같으면)."""
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict[str, int] = {}
    for i, r in enumerate(rows):
        for t in _tokens(r["name"]):
            if t in seen:
                parent[find(i)] = find(seen[t])
            else:
                seen[t] = i
    groups: dict[int, list[dict]] = defaultdict(list)
    for i, r in enumerate(rows):
        groups[find(i)].append(r)
    return list(groups.values())


def company_pay(fact: dict | None, generic: set[int]) -> tuple[int | None, str | None]:
    """(만원, 출처) — 국민연금 추정이 먼저, 원티드는 여러 회사에 반복되는 값이 아닐 때만."""
    if not fact:
        return None, None
    if fact.get("nps_annual_est"):
        return fact["nps_annual_est"], "국민연금 추정"
    w = fact.get("wanted_avg_pay")
    if w and w not in generic:
        return w, "원티드"
    return None, None


def _fact_index(facts: list[dict]) -> dict[str, dict]:
    idx = {}
    for f in facts:
        for n in [f["name"], *(f["names"] or [])]:
            idx.setdefault(co_norm(n), f)
    return idx


def gems(limit: int = 8) -> dict:
    return cached(("home-gems", limit), lambda: _gems(limit))


def _gems(limit: int) -> dict:
    names = list(CULTURE)
    rows = repository.gem_rows(CULTURE)
    stacks: dict[int, Counter] = defaultdict(Counter)
    for r in repository.gem_stacks():
        stacks[r["id"]][r["stack"]] += r["n"]
    fact_rows = repository.company_facts()
    wanted = Counter(f["wanted_avg_pay"] for f in fact_rows if f["wanted_avg_pay"])
    generic = {v for v, n in wanted.items() if n >= GENERIC_MIN}
    facts = _fact_index(fact_rows)
    wage_rows = repository.wage_by_size()
    wages = {w["size"]: w["annual_pay"] for w in wage_rows}
    year = wage_rows[0]["year"] if wage_rows else None

    out = []
    for g in group_same(rows):
        main = max(g, key=lambda r: r["active"])
        if classify(main["name"]) == AGENCY:
            continue
        culture = Counter()
        st = Counter()
        for r in g:
            for i, n in enumerate(names):
                culture[n] += r[f"sig{i}"]
            st.update(stacks[r["id"]])
        culture = Counter({k: v for k, v in culture.items() if v})
        trend = [s for s, _ in st.most_common() if s.lower() in TREND]
        fact = next((facts[co_norm(r["name"])] for r in g if co_norm(r["name"]) in facts), None)
        employees = fact and fact["employees"]
        size = main["size"]
        if employees and employees > MAX_EMPLOYEES:
            continue
        if not employees and size != "중소기업":
            continue
        if len(culture) < MIN_CULTURE or len(trend) < MIN_TREND:
            continue
        pay, source = company_pay(fact, generic)
        band = band_of(employees)
        if not pay or not band or not wages.get(band):
            continue
        ratio = pay / wages[band]
        if ratio < MIN_PAY_RATIO:
            continue
        score = 2 * len(culture) + min(len(trend), 6) + min(3.0, max(0.0, (ratio - 1) * 10))
        out.append({
            "name": display_name(main["name"]),
            "slug": main["slug"],
            "logo": main["logo"],
            "size": size,
            "employees": employees,
            "active": sum(r["active"] for r in g),
            "soonest_dday": min((r["soonest_dday"] for r in g if r["soonest_dday"] is not None), default=None),
            "title": (main["titles"] or [None])[0],
            "culture": [{"name": k, "jobs": v} for k, v in culture.most_common()],
            "trend": trend[:6],
            "pay": {
                "avg": pay,
                "source": source,
                "band": band,
                "band_avg": wages[band],
                "ratio": round(ratio, 2),
            },
            "score": round(score, 1),
        })
    out.sort(key=lambda c: (-c["score"], -c["active"], c["name"]))
    return {
        "wage_year": year,
        "rule": {"culture": MIN_CULTURE, "trend": MIN_TREND, "pay_ratio": MIN_PAY_RATIO, "employees": MAX_EMPLOYEES},
        "total": len(out),
        "companies": out[:limit],
    }
