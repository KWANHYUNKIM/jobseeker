#!/usr/bin/env python3
"""기업 기술스택·잡 리스트 기반 커리어 마인드맵 (markmap markdown) 생성기.

입력: jd-viewer/public/all_jobs_enriched.json
출력: jd-viewer/public/mindmap.md  (markmap-lib 호환 markdown)
      jd-viewer/public/career_matrix.json  (분야 × 직군 표 — 커리어 마인드맵 화면)

구조:  도메인 → 기업 → 직군 → (실관측 스택 + 실제 공고 링크)
모든 노드가 실제 크롤링 데이터(기업/직군/스택/공고)에서 나온다.
큐레이션 텍스트는 쓰지 않는다 — "현실감" 우선.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "catch_capture"))  # core.classifier
sys.path.insert(0, str(BIN))
from core.classifier import (  # noqa: E402
    classify_company_size,
    classify_dev_roles,
    extract_headcount,
    extract_revenue_eok,
    _norm_company,
)
from core.normalize import company as norm_company  # noqa: E402
from store.jobs.facets import OVERSEAS, career_bucket, classify_roles, place_of  # noqa: E402
from build_company_stacks import canon_tech, infer_domains  # noqa: E402
from jobs_filter import active_only, load_jobs  # noqa: E402

INPUT = ROOT / "jd-viewer" / "public" / "all_jobs_enriched.json"
OUTPUT = ROOT / "jd-viewer" / "public" / "mindmap.md"

MIN_POSTING = 2          # 공고 N건 이상인 기업만 (company_stacks 탭과 일치)
TOP_TECH_PER_ROLE = 6    # 직군 노드 옆에 인라인으로 붙일 스택 수
MAX_POSTINGS_PER_ROLE = 4
DOMAIN_FALLBACK = "기타/미상"

ROLE_ORDER = [
    "백엔드", "프론트엔드", "풀스택", "모바일", "AI/ML", "데이터",
    "DevOps/인프라", "펌웨어/임베디드", "보안", "게임", "QA",
]
ROLE_RANK = {r: i for i, r in enumerate(ROLE_ORDER)}


def md_inline(s: str) -> str:
    return s.replace("\n", " ").replace("[", "(").replace("]", ")").strip()


def build_companies(jobs: list[dict]) -> list[dict]:
    """회사별로 묶어 직군→스택→공고 까지 집계."""
    by_norm: dict[str, list[dict]] = defaultdict(list)
    name_votes: dict[str, Counter] = defaultdict(Counter)
    for j in jobs:
        name = (j.get("company") or "").strip()
        if not name:
            continue
        nk = _norm_company(name)
        if not nk:
            continue
        by_norm[nk].append(j)
        name_votes[nk][name] += 1

    companies: list[dict] = []
    for nk, group in by_norm.items():
        if len(group) < MIN_POSTING:
            continue
        display = name_votes[nk].most_common(1)[0][0]

        # 직군별 스택/공고 집계
        role_tech: dict[str, Counter] = defaultdict(Counter)
        role_postings: dict[str, list[dict]] = defaultdict(list)
        role_count: Counter = Counter()
        text_parts: list[str] = []
        hc_max: int | None = None        # 회사 사원수 (공고들 중 최댓값)
        rev_max: float | None = None     # 회사 매출액(억원)

        for j in group:
            text_parts.append(" ".join([
                j.get("title") or "", j.get("main_tasks") or "",
                j.get("qualifications") or "", j.get("preferences") or "",
                (j.get("full_jd") or "")[:1500],
            ]))
            size_text = " ".join([
                j.get("full_jd") or "", j.get("benefits") or "",
                j.get("qualifications") or "", j.get("preferences") or "",
            ])
            hc = extract_headcount(size_text)
            if hc and (hc_max is None or hc > hc_max):
                hc_max = hc
            rev = extract_revenue_eok(size_text)
            if rev and (rev_max is None or rev > rev_max):
                rev_max = rev
            roles = classify_dev_roles(
                title=j.get("title") or "",
                tech_stack=j.get("tech_stack") or [],
                extra_text=(j.get("qualifications") or "")[:500],
            )
            roles = [r for r in roles if r != "기타"] or ["기타"]
            canon: list[str] = []
            seen: set[str] = set()
            for t in j.get("tech_stack") or []:
                ct = canon_tech(t)
                if ct is None or ct[0] in seen:
                    continue
                seen.add(ct[0])
                canon.append(ct[0])
            posting = {
                "title": j.get("title") or "",
                "url": j.get("url") or "",
                "site": j.get("site") or "",
            }
            for r in roles:
                role_count[r] += 1
                for c in canon:
                    role_tech[r][c] += 1
                if posting["url"]:
                    role_postings[r].append(posting)

        size, _alias = classify_company_size(display, hc_max, rev_max)
        domains = infer_domains("\n".join(text_parts), top=1)
        domain = domains[0]["name"] if domains else DOMAIN_FALLBACK

        # 직군 정렬: 표준 순서 → 공고수
        roles_sorted = sorted(
            role_count.keys(),
            key=lambda r: (ROLE_RANK.get(r, 99), -role_count[r]),
        )
        companies.append({
            "name": display,
            "size": size,
            "domain": domain,
            "posting_count": len(group),
            "roles": roles_sorted,
            "role_count": role_count,
            "role_tech": role_tech,
            "role_postings": role_postings,
        })

    companies.sort(key=lambda c: -c["posting_count"])
    return companies


def render_md(companies: list[dict], total_jobs: int) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 도메인별 그룹화
    by_domain: dict[str, list[dict]] = defaultdict(list)
    for c in companies:
        by_domain[c["domain"]].append(c)
    # 도메인 정렬: 기업 수 많은 순 (미상은 맨 뒤)
    domain_order = sorted(
        by_domain.keys(),
        key=lambda d: (d == DOMAIN_FALLBACK, -len(by_domain[d])),
    )

    lines: list[str] = []
    lines.append("---")
    lines.append("markmap:")
    lines.append("  colorFreezeLevel: 2")
    lines.append("  maxWidth: 340")
    lines.append("  initialExpandLevel: 1")
    lines.append("---")
    lines.append("")
    lines.append("# 채용 기업 맵 · 실데이터")
    lines.append("")
    # 개요 (버튼에서 제외하기 위해 📊 prefix)
    lines.append("## 📊 데이터 개요")
    lines.append(f"- 총 **{total_jobs}건** 공고 · **{len(companies)}개 기업** · {len(domain_order)}개 도메인")
    lines.append(f"- 공고 {MIN_POSTING}건 이상 채용 기업만 · 생성 {now}")
    lines.append("- 도메인 → 기업 → 직군 → 스택·공고 (전부 실제 크롤링 데이터)")
    lines.append("- 직군 옆 `코드`는 그 회사·직군 공고에서 실제 관측된 스택")
    lines.append("")

    for domain in domain_order:
        comps = by_domain[domain]
        lines.append(f"## {md_inline(domain)} ({len(comps)}개사)")
        for c in comps:
            lines.append(f"### {md_inline(c['name'])} `{c['size']}` · {c['posting_count']}건")
            display_roles = [r for r in c["roles"] if r != "기타"] or c["roles"]
            for role in display_roles:
                if role == "기타":
                    continue
                n = c["role_count"][role]
                techs = [t for t, _ in c["role_tech"][role].most_common(TOP_TECH_PER_ROLE)]
                chips = " ".join(f"`{md_inline(t)}`" for t in techs)
                head = f"- **{role}** [{n}건]"
                if chips:
                    head += f" · {chips}"
                lines.append(head)
                # 공고 링크 (중복 url 제거)
                seen_urls: set[str] = set()
                shown = 0
                for p in c["role_postings"][role]:
                    if p["url"] in seen_urls:
                        continue
                    seen_urls.add(p["url"])
                    title = md_inline(p["title"]) or "(제목없음)"
                    lines.append(f"  - [{title} ↗]({p['url']})")
                    shown += 1
                    if shown >= MAX_POSTINGS_PER_ROLE:
                        break
            lines.append("")
        lines.append("")

    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────
# 분야 × 직군 표 (career_matrix.json) — 커리어 마인드맵 화면이 읽는다.
#
# 사업 도메인(회사 단위)으로 묶으면 개발자가 묻는 "백엔드인 내가 어디서 무슨 기술로
# 일하나"에 답하지 못한다. 그래서 공고 한 건을 직군 하나 × 개발 분야 하나에 넣는다.
#   - 직군은 공고마다 **하나**만 고른다. classify_roles 는 멀티라벨이라(풀스택 공고가
#     백엔드·프론트엔드에도 붙는다) 그대로 세면 한 공고가 칸 셋에 잡힌다.
#   - 분야는 제목(가중 3)·주요 업무·자격요건·기술 키워드(가중 1)로 고르고, 단서가
#     없으면 같은 회사의 다른 공고가 주로 속한 분야로 채운다(inferred). 그래도 없으면
#     GENERAL_FIELD.
#   - 지역·경력 판정은 뷰어 필터와 같은 facets 규칙을 쓴다.
# ─────────────────────────────────────────────────────────────────────────

OUTPUT_MATRIX = ROOT / "jd-viewer" / "public" / "career_matrix.json"
GENERAL_FIELD = "일반 서비스 개발"
GENERAL_GROUP = "공통"
MATRIX_TECH = 6
MATRIX_COMPANIES = 8
MATRIX_SAMPLES = 3

# (분야, 묶음, 키워드). 영문 키워드는 단어 경계로, 한글은 부분 일치로 찾는다.
FIELDS: list[tuple[str, str, list[str]]] = [
    ("결제·정산·금융코어", "핀테크", ["결제", "정산", "PG사", "코어뱅킹", "증권", "여신", "대출", "FDS", "이상거래",
                              "payment", "settlement", "트레이딩", "금융권", "은행", "카드사", "보험사", "핀테크"]),
    ("주문·재고·물류", "커머스", ["주문", "재고", "물류", "WMS", "배송", "풀필먼트", "fulfillment", "logistics", "OMS"]),
    ("검색·추천·광고", "커머스", ["검색", "추천", "랭킹", "광고", "search", "recommend", "ranking", "애드테크"]),
    ("LLM·생성형 AI", "AI", ["LLM", "RAG", "생성형", "GenAI", "GPT", "AI 에이전트", "AI Agent", "프롬프트", "prompt"]),
    ("비전·음성 AI", "AI", ["컴퓨터 비전", "Computer Vision", "영상 인식", "객체 인식", "OCR", "음성 인식", "STT", "TTS", "speech"]),
    ("MLOps·AI 인프라", "AI", ["MLOps", "모델 서빙", "model serving", "Kubeflow", "Triton", "GPU 클러스터", "학습 인프라",
                            "추론 최적화", "inference"]),
    ("데이터 파이프라인", "데이터", ["Airflow", "Spark", "데이터 파이프라인", "data pipeline", "ETL", "데이터 웨어하우스",
                             "BigQuery", "Snowflake", "데이터 레이크", "dbt"]),
    ("클라우드·SRE", "인프라", ["SRE", "Terraform", "Kubernetes", "쿠버네티스", "IaC", "observability", "모니터링 체계",
                           "클라우드 인프라"]),
    ("자율주행·로보틱스", "모빌리티", ["자율주행", "ROS", "SLAM", "로봇", "로보틱스", "LiDAR", "라이다", "autonomous", "robot", "측위"]),
    ("차량 SW·전장", "모빌리티", ["AUTOSAR", "CAN 통신", "차량", "전장", "ECU", "인포테인먼트", "SDV", "ADAS", "vehicle",
                            "automotive"]),
    ("지도·배차·이동 플랫폼", "모빌리티", ["지도", "내비", "배차", "호출", "GIS", "모빌리티", "라우팅", "경로 탐색", "mobility"]),
    ("임베디드·반도체", "하드웨어", ["펌웨어", "firmware", "MCU", "RTOS", "임베디드", "embedded", "FPGA", "반도체", "SoC", "BSP"]),
    ("에듀테크·학습 서비스", "교육", ["에듀테크", "LMS", "강의", "튜터", "교육 서비스", "학습 서비스", "교육 플랫폼", "이러닝",
                              "e-learning", "edtech", "교과서"]),
    ("헬스케어·의료", "헬스케어", ["의료", "병원", "EMR", "헬스케어", "의료기기", "healthcare", "medical", "임상", "디지털 치료"]),
    ("게임 개발", "게임", ["Unity", "Unreal", "언리얼", "유니티", "게임 클라이언트", "게임 서버", "게임 엔진", "game client",
                       "game server"]),
    ("보안", "보안", ["보안", "취약점", "침해", "모의해킹", "SOC", "security", "DevSecOps", "SIEM"]),
    ("미디어·스트리밍", "미디어", ["스트리밍", "streaming", "WebRTC", "동영상", "미디어 서버", "라이브 방송", "HLS", "OTT"]),
    ("SI·ERP·기업 시스템", "기업 IT", ["SI", "SM", "ERP", "차세대", "ITO", "그룹웨어", "전자정부", "공공기관", "SAP", "정보시스템"]),
    ("제조·스마트팩토리", "제조", ["스마트팩토리", "스마트 팩토리", "MES", "제조 AI", "공정", "PLC", "산업 자동화", "설비"]),
]


def _kw(k: str) -> re.Pattern[str]:
    e = re.escape(k)
    if re.fullmatch(r"[A-Za-z0-9 \-/]+", k):
        e = r"(?<![A-Za-z])" + e + r"(?![A-Za-z])"
    return re.compile(e, re.IGNORECASE)


_FIELD_RULES = [(f, [_kw(k) for k in ks]) for f, _g, ks in FIELDS]
# 제목에 'AI'·'개발' 이 들어가도 기획·디자인·영업·고객지원은 개발 공고가 아니다.
_NON_DEV = re.compile(
    r"기획|디자이너|디자인|마케팅|마케터|영업|세일즈|Sales|컨설턴트|Consultant|강사|교육 담당|상담|Support Engineer"
    r"|Customer|Recruit|채용 담당|Account (?:Executive|Manager)|Product Manager|사업개발|운영 담당|Specialist|번역|더빙",
    re.IGNORECASE,
)
_FULLSTACK = re.compile(r"풀스택|full[\s-]?stack", re.IGNORECASE)
_PAREN = re.compile(r"\([^)]*\)|주식회사|㈜")


def primary_role(job: dict) -> str | None:
    """공고의 대표 직군 하나. 제목만으로 먼저 보고, 안 되면 기술·자격요건까지 본다."""
    title = job.get("title") or ""
    if _FULLSTACK.search(title):
        return "풀스택"
    for roles in (classify_roles(title, [], None),
                  classify_roles(title, job.get("tech_stack"), job.get("qualifications"))):
        known = [r for r in roles if r in ROLE_RANK]
        if known:
            return min(known, key=ROLE_RANK.__getitem__)
    return None


def field_of(job: dict) -> str:
    title = job.get("title") or ""
    body = " ".join([job.get("main_tasks") or "", (job.get("qualifications") or "")[:600],
                     " ".join(job.get("tech_stack") or [])])
    best, best_score = GENERAL_FIELD, 0
    for f, pats in _FIELD_RULES:
        score = sum(3 for p in pats if p.search(title)) + sum(1 for p in pats if p.search(body))
        if score > best_score:
            best, best_score = f, score
    return best if best_score >= 2 else GENERAL_FIELD


def _matrix_rows(jobs: list[dict]) -> tuple[list[dict], dict[str, int]]:
    """공고 → 표에 넣을 행. 회사·제목이 같은 중복과 비개발 공고, 직군을 모르는 공고는 뺀다."""
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    dropped = Counter()
    for j in jobs:
        raw = (j.get("company") or "").strip()
        title = j.get("title") or ""
        # 별칭 괄호는 버리고 묶는다 — '쿠팡 (Coupang)' 과 '쿠팡' 은 같은 회사다.
        key = norm_company(_PAREN.sub("", raw)) or norm_company(raw)
        if not key:
            continue
        dedup = (key, re.sub(r"\W", "", title.lower()))
        if dedup in seen:
            dropped["duplicate"] += 1
            continue
        seen.add(dedup)
        if _NON_DEV.search(title):
            dropped["non_dev"] += 1
            continue
        role = primary_role(j)
        if role is None:
            dropped["no_role"] += 1
            continue
        techs: list[str] = []
        for t in j.get("tech_stack") or []:
            ct = canon_tech(t)
            if ct and ct[0] not in techs:
                techs.append(ct[0])
        rows.append({
            "key": key,
            "name": _PAREN.sub("", raw).strip() or raw,
            "role": role,
            "field": field_of(j),
            "inferred": False,
            "domestic": place_of(j.get("location"), j.get("overseas"))[0] != OVERSEAS,
            "new": career_bucket(j.get("career")) == "신입/무관",
            "tech": techs,
            "title": title,
            "url": j.get("url") or "",
        })

    # 분야 단서가 없는 공고는 같은 회사의 다른 공고가 주로 속한 분야로 채운다.
    by_company: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        if r["field"] != GENERAL_FIELD:
            by_company[r["key"]][r["field"]] += 1
    for r in rows:
        fields = by_company.get(r["key"])
        if r["field"] != GENERAL_FIELD or not fields:
            continue
        top, n = fields.most_common(1)[0]
        if n >= 2 and n / sum(fields.values()) >= 0.4:
            r["field"], r["inferred"] = top, True
    return rows, dict(dropped)


def _matrix_scope(rows: list[dict], names: dict[str, str]) -> dict:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[f"{r['role']}|{r['field']}"].append(r)
    cells = {}
    for k, g in groups.items():
        tech = Counter(t for r in g for t in r["tech"])
        comp = Counter(names[r["key"]] for r in g)
        samples = sorted((r for r in g if r["url"]), key=lambda r: (not r["new"], r["inferred"]))
        cells[k] = {
            "n": len(g),
            "new": sum(r["new"] for r in g),
            "inferred": sum(r["inferred"] for r in g),
            "company_count": len(comp),
            "tech": [[t, n] for t, n in tech.most_common(MATRIX_TECH)],
            "companies": [[c, n] for c, n in comp.most_common(MATRIX_COMPANIES)],
            # 회사 검색용 — 이 칸에 공고를 낸 회사 전부(공고 많은 순).
            "all_companies": [c for c, _ in comp.most_common()],
            "samples": [{"title": r["title"], "company": names[r["key"]], "url": r["url"], "new": r["new"]}
                        for r in samples[:MATRIX_SAMPLES]],
        }
    return {"jobs": len(rows), "companies": len({r["key"] for r in rows}), "cells": cells}


def build_matrix(jobs: list[dict]) -> dict:
    rows, dropped = _matrix_rows(jobs)
    votes: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        votes[r["key"]][r["name"]] += 1
    names = {k: v.most_common(1)[0][0] for k, v in votes.items()}
    domestic = [r for r in rows if r["domestic"]]
    groups: list[str] = []
    for _f, g, _k in FIELDS:
        if g not in groups:
            groups.append(g)
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "roles": ROLE_ORDER,
        "groups": [*groups, GENERAL_GROUP],
        "fields": [{"name": f, "group": g} for f, g, _k in FIELDS] + [{"name": GENERAL_FIELD, "group": GENERAL_GROUP}],
        "dropped": dropped,
        "scopes": {
            "kr": _matrix_scope(domestic, names),
            "all": _matrix_scope(rows, names),
            "kr_new": _matrix_scope([r for r in domestic if r["new"]], names),
            "all_new": _matrix_scope([r for r in rows if r["new"]], names),
        },
    }


def main() -> None:
    if not INPUT.exists():
        print(f"[!] 입력 파일 없음: {INPUT}", file=sys.stderr)
        sys.exit(1)
    # 마감 공고는 뺀다. all_jobs_enriched.json 은 이제 모집중과 마감을 함께 담는데
    # (색인·과거 조회를 살리려고) 이 빌더의 결과는 "지금 시장"이라 만료 공고를 세면
    # 수요가 과거에 눌린다.
    jobs = active_only(load_jobs(INPUT))
    print(f"[*] 입력 {len(jobs)}건 로드", flush=True)
    companies = build_companies(jobs)
    print(f"[*] {len(companies)}개 기업 집계 (공고 {MIN_POSTING}건 이상)", flush=True)
    doms = Counter(c["domain"] for c in companies)
    for d, n in doms.most_common():
        print(f"    {d}: {n}개사", flush=True)
    md = render_md(companies, total_jobs=len(jobs))
    OUTPUT.write_text(md, encoding="utf-8")
    print(f"[*] {OUTPUT.relative_to(ROOT)} 작성 ({len(md):,} bytes)", flush=True)

    matrix = build_matrix(jobs)
    matrix_json = json.dumps(matrix, ensure_ascii=False, separators=(",", ":"))
    OUTPUT_MATRIX.write_text(matrix_json, encoding="utf-8")
    kr = matrix["scopes"]["kr"]
    print(f"[*] {OUTPUT_MATRIX.relative_to(ROOT)} 작성 ({len(matrix_json):,} bytes) — 국내 {kr['jobs']}건 · "
          f"{kr['companies']}개사 · 제외 {matrix['dropped']}", flush=True)


if __name__ == "__main__":
    main()
