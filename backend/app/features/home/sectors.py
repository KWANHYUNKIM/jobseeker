"""회사 유형별 메인 구역 — 모집중인 IT 공고를 낸 회사 전부를 유형 하나씩에 넣는다.

두 줄이다.
  ① 갈래(kind) — 취업 준비생이 '어디 갈래' 를 말할 때 쓰는 말: 방산·회계법인·은행·증권보험·SI·SM·공기업·외국계.
     이름으로 가른다(업종을 적은 데이터가 없다 — industry.py 머리말). SI·SM 만은 이름에 티가 안 나는
     작은 회사가 많아, 공고 제목 절반 이상에 SI·SM·유지보수·운영·상주가 적힌 회사도 넣는다.
  ② 산업(industry) — 갈래에 안 든 회사는 업종(industry.py)으로: 플랫폼·게임·반도체·모빌리티·커머스…
     업종으로도 못 가른 대기업·중견은 '그 밖의 대기업·중견'.
  ③ 도메인(domain) — 이름으로 못 가른 중소·스타트업은 공고의 '하는 일'(제목 + 주요업무) 키워드로:
     AI·데이터·커머스·핀테크·헬스케어·임베디드·보안·클라우드… 그래도 못 가르면 '그 밖의 중소·스타트업'.
     빠지는 회사가 없게.
한 회사는 한 구역에만 — 위에서부터 처음 맞는 구역이 이긴다(국방과학연구소는 공공기관보다 방산,
토스뱅크는 금융·핀테크보다 은행). 업종이 분명하면 해외 공고가 많아도 업종으로 간다.
"""
from __future__ import annotations

import re

from app.features.home import repository, service
from app.utils.cache import cached

# (key, 줄, 제목, 한 줄 설명). 순서가 곧 화면 순서다.
SECTORS: list[tuple[str, str, str, str]] = [
    ("defense", "kind", "방위산업", "방산 체계·전자·항공우주 회사와 국방 연구기관"),
    ("accounting", "kind", "회계법인·컨설팅펌", "Big4 회계법인과 전략·IT 컨설팅펌"),
    ("bank", "kind", "은행", "시중·지방·인터넷전문·저축은행"),
    ("finance", "kind", "증권·보험·카드·핀테크", "증권사·자산운용·보험·카드·캐피탈·간편결제·핀테크"),
    ("si", "kind", "SI·SM", "시스템 구축(SI)과 운영·유지보수(SM) — 그룹 IT 계열사와 전문 업체"),
    ("public", "kind", "공기업·공공기관", "공사·공단·진흥원·정부 출연 연구기관"),
    ("foreign", "kind", "외국계·해외 기업", "해외 본사 회사와 해외·원격 근무 위주로 뽑는 곳"),
    ("platform", "industry", "IT 플랫폼·통신", "네이버·카카오·당근 같은 서비스 플랫폼과 통신사"),
    ("software", "industry", "IT 솔루션·스타트업", "B2B 솔루션·SaaS·AI·보안 등 소프트웨어 회사"),
    ("game", "industry", "게임", "게임 개발사·퍼블리셔"),
    ("semi", "industry", "반도체·전자", "반도체·디스플레이·전자 부품과 팹리스"),
    ("mobility", "industry", "자동차·모빌리티", "완성차·부품·자율주행·모빌리티 서비스"),
    ("commerce", "industry", "커머스·유통·물류", "이커머스·리테일·배송·물류"),
    ("media", "industry", "미디어·콘텐츠", "방송·엔터·웹툰·음악·OTT"),
    ("health", "industry", "바이오·헬스케어", "제약·바이오·의료기기·디지털 헬스"),
    ("edu", "industry", "교육·에듀테크", "교육 서비스·에듀테크"),
    ("maker", "industry", "제조·에너지·건설", "제조·화학·에너지·건설·중공업"),
    ("etc-big", "industry", "그 밖의 대기업·중견", "이름만으로는 업종을 가를 수 없는 대기업·중견기업"),
    # ③ 도메인(domain) — 이름으로 못 가른 중소·스타트업을 공고의 '하는 일'(주요업무) 키워드로
    ("d-ai", "domain", "AI·데이터", "AI 모델·LLM·비전·데이터 플랫폼을 만드는 중소·스타트업"),
    ("d-commerce", "domain", "커머스·물류 솔루션", "쇼핑몰·이커머스·물류·배송 시스템을 만드는 중소·스타트업"),
    ("d-fintech", "domain", "핀테크·금융 IT", "결제·금융 서비스·금융권 시스템을 만드는 중소·스타트업"),
    ("d-health", "domain", "헬스케어·의료 IT", "의료·병원 시스템·디지털 헬스를 만드는 중소·스타트업"),
    ("d-mobility", "domain", "모빌리티·자율주행", "차량·자율주행·전장 소프트웨어를 만드는 중소·스타트업"),
    ("d-maker", "domain", "임베디드·스마트팩토리", "펌웨어·회로·설비·MES 를 만드는 중소·스타트업"),
    ("d-security", "domain", "보안", "보안 솔루션·관제·모의해킹을 하는 중소·스타트업"),
    ("d-cloud", "domain", "클라우드·인프라", "클라우드 전환·MSP·네트워크·데이터센터를 하는 중소·스타트업"),
    ("d-biz", "domain", "ERP·업무 솔루션", "ERP·그룹웨어·HR·공공 시스템을 만드는 중소·스타트업"),
    ("d-content", "domain", "게임·콘텐츠·광고", "게임·미디어·교육 콘텐츠·광고 플랫폼을 만드는 중소·스타트업"),
    ("d-life", "domain", "여행·부동산·생활 서비스", "여행·숙박·부동산·O2O 서비스를 만드는 중소·스타트업"),
    ("etc", "domain", "그 밖의 중소·스타트업", "공고의 하는 일로도 도메인을 가를 수 없는 회사"),
]

# 갈래 — 이름 규칙. 순서가 곧 우선순위다.
_NAME_RULES: list[tuple[str, str]] = [
    ("defense", r"방산|방위산업|넥스원|^한화(시스템|에어로스페이스|오션)|항공우주|국방|디펜스|Defen[cs]e|단암시스템즈|^제노코|"
                r"^풍산|현대로템|휴니드|퍼스텍|빅텍|연합정밀|이오시스템|아이쓰리시스템|쎄트렉아이|솔탑|삼양컴텍|SNT다이내믹스"),
    ("accounting", r"회계법인|딜로이트|Deloitte|PwC|삼일회계|삼정회계|KPMG|한영회계|안진|\bEY\b|맥킨지|McKinsey|\bBCG\b|"
                   r"보스턴컨설팅|베인앤드|Bain|액센츄어|Accenture"),
    ("bank", r"은행|^(토스|카카오|케이|아이엠|iM)뱅크$|\bBank\b"),
    ("finance", r"증권|자산운용|신탁운용|보험|^\S*생명$|화재해상|손해|카드$|캐피탈|금융그룹|금융지주|금융투자"),
    ("si", r"씨엔에스|\bCNS\b|C&C|씨앤씨|에스디에스|\bSDS\b|오토에버|아이앤씨|I&C|정보통신|정보기술|정보시스템|"
           r"롯데이노베이트|포스코DX|올리브네트웍스|베니트|DB ?Inc|디비아이엔씨|데이타시스템|에프아이에스|\bFIS\b|"
           r"KT ?DS|케이티디에스|한전KDN|^SK주식회사|^SK\(주\)|아이티센|메타넷|티시스|엔디에스|대보정보"),
    # 업종의 '공공·기관'(재단·협회·조합·연구소까지)보다 좁게 — 민간 연구소·협동조합은 뺀다
    ("public", r"공사$|공단$|진흥원|관리원|평가원|^국립|국책|^한국\S*(연구원|기술원)$|^한국은행$|금융감독원|예금보험|"
               r"^(서울|부산|인천|대구|광주|대전|울산|경기)\S*(공사|공단)$"),
]
_COMPILED = [(k, re.compile(rx, re.I)) for k, rx in _NAME_RULES]

# 산업 — 업종(industry.py) → 구역
_BY_INDUSTRY = {
    "금융": "finance",
    "IT·플랫폼": "platform", "통신": "platform",
    "IT·소프트웨어": "software",
    "게임": "game",
    "반도체·전자": "semi",
    "자동차·모빌리티": "mobility",
    "유통·커머스": "commerce", "물류": "commerce",
    "미디어·콘텐츠": "media",
    "바이오·헬스케어": "health",
    "교육": "edu",
    "제조": "maker", "화학·에너지": "maker", "건설·중공업": "maker",
}

# 도메인 — 공고 '하는 일'(제목 + 주요업무) 키워드. 회사의 모집중 공고 중 DOMAIN_SHARE 이상에 나와야 그 도메인이다.
# AI 는 요즘 거의 모든 공고에 한 줄씩 들어가서, 다른 도메인이 하나도 안 걸릴 때만 본다(DOMAIN_LAST).
DOMAINS: dict[str, str] = {
    "d-commerce": r"커머스|쇼핑몰|오픈마켓|리테일|주문 ?관리|물류|배송|풀필먼트|WMS|OMS|정산 ?시스템",
    "d-fintech": r"핀테크|결제|PG|간편 ?송금|금융 ?(서비스|플랫폼|시스템|IT|권)|자산 ?관리|보험사|증권사|카드사|은행 ?(시스템|프로젝트)",
    "d-health": r"헬스 ?케어|의료|병원|EMR|PACS|제약|바이오|디지털 ?치료|진단",
    "d-mobility": r"자율 ?주행|차량|자동차|모빌리티|ADAS|AUTOSAR|전장|ECU",
    "d-maker": r"임베디드|펌웨어|MCU|PLC|스마트 ?팩토리|MES|공정|설비|FPGA|회로|로봇|드론|IoT",
    "d-security": r"정보 ?보안|보안 ?(솔루션|관제|컨설팅|제품)|모의 ?해킹|취약점|침해|SOC|DLP|암호",
    "d-cloud": r"클라우드 ?(MSP|전환|인프라|네이티브|운영)|MSP|데이터 ?센터|IDC|네트워크 ?(장비|구축|운영)|서버 ?구축",
    "d-biz": r"ERP|그룹웨어|HR ?(솔루션|테크)|인사 ?(관리|솔루션)|CRM|SCM|전자 ?(결재|정부)|공공 ?(기관|사업)|나라장터",
    "d-content": r"게임|Unity|언리얼|Unreal|미디어|방송|웹툰|OTT|광고 ?(플랫폼|솔루션|서버)|애드 ?테크|마케팅 ?(솔루션|플랫폼)|"
                 r"에듀 ?테크|교육 ?(서비스|플랫폼|콘텐츠)|LMS|이러닝",
    "d-life": r"여행|숙박|호텔|항공권|부동산|프롭 ?테크|O2O|예약 ?(서비스|플랫폼)|배달|반려",
    "d-ai": r"LLM|생성형|딥러닝|머신 ?러닝|컴퓨터 ?비전|인공 ?지능|RAG|MLOps|데이터 ?(플랫폼|파이프라인|분석)|"
            r"AI ?(솔루션|플랫폼|모델|서비스|에이전트|기업)",
}
_DOMAIN_RX = {k: re.compile(v, re.I) for k, v in DOMAINS.items()}
DOMAIN_LAST = "d-ai"
DOMAIN_SHARE = 0.3


def domain_of(texts: list[str]) -> str:
    """회사의 모집중 공고 '하는 일' 글들 → 도메인 key(못 가르면 'etc')."""
    if not texts:
        return "etc"
    need = max(1, len(texts) * DOMAIN_SHARE)
    hits = {k: sum(bool(rx.search(t or "")) for t in texts) for k, rx in _DOMAIN_RX.items()}
    # 다른 도메인 먼저(많이 걸린 순, 같으면 DOMAINS 순서), AI 는 마지막
    for k in sorted((k for k in hits if k != DOMAIN_LAST), key=lambda k: -hits[k]):
        if hits[k] >= need:
            return k
        break
    return DOMAIN_LAST if hits[DOMAIN_LAST] >= need else "etc"


# SI·SM 공고 제목 — 이름에 티가 안 나는 회사를 공고로 알아본다
SI_TITLE = re.compile(r"(?<![A-Za-z])(SI|SM)(?![A-Za-z])|유지\s?보수|운영\s?유지|시스템\s?운영|운영\s?관리|상주|파견", re.I)
SI_TITLE_SHARE = 0.5
SI_TITLE_MIN = 2          # 공고 하나만 보고 SI 회사로 부르지 않는다

# 이름 규칙에 걸리지만 아닌 곳 — 확인한 것만 적는다
_NOT = {"한국정보보안기술원": "public"}   # (주) 민간 보안 회사
# 해외 공고가 많아 외국계로 잡히던 국내 회사 — 이름이 영문 약칭이라 업종 규칙에 안 걸린다
_KNOWN = {"NC": "game", "NC AI": "software", "NICE": "finance"}


def sector_of(name: str, industry: str, titles: list[str], size: str = "") -> str | None:
    """구역 key. 헤드헌팅·채용대행만 None — 남의 자리를 대신 올린 것이라 어느 유형에도 안 넣는다."""
    if industry == service.AGENCY:
        return None
    if name in _KNOWN:
        return _KNOWN[name]
    for key, rx in _COMPILED:
        if rx.search(name) and _NOT.get(name) != key:
            return key
    hits = sum(bool(SI_TITLE.search(t or "")) for t in titles)
    if hits >= SI_TITLE_MIN and hits >= len(titles) * SI_TITLE_SHARE:
        return "si"
    # 업종이 분명하면 업종(엔씨·NICE 처럼 해외 공고가 많은 국내 회사가 외국계로 가지 않게),
    # 그다음 해외 기업, 소프트웨어 티만 나는 회사, 나머지는 규모로
    key = _BY_INDUSTRY.get(industry)
    if key and key != "software":
        return key
    if size == "해외 기업":
        return "foreign"
    if key:
        return key
    return "etc-big" if size in ("대기업", "중견기업") else "etc"


def _build() -> list[dict]:
    b = cached(("home_board",), service._board)
    groups: dict[str, list[dict]] = {k: [] for k, *_ in SECTORS}
    tasks: dict[str, list[str]] | None = None
    for c in b["companies"]:
        titles = [r["title"] for r in b["rows_by_co"][c["id"]]]
        key = sector_of(c["name"], c["industry"], titles, c["size"])
        if key == "etc":
            if tasks is None:       # 본문을 읽는 질의라 남은 회사가 있을 때만 한 번
                tasks = {}
                for r in repository.task_texts():
                    tasks.setdefault(service.company_key(r["company"]), []).append(r["t"])
            key = domain_of(tasks.get(c["id"], []))
        if key:
            groups[key].append(c)
    out = []
    for key, band, title, lead in SECTORS:
        cos = groups[key]
        # 마감 있는 공고가 있는 회사가 먼저, 그 안에서는 메인 카드와 같은 주목순(큰 회사·공고 많은 곳)
        cos.sort(key=lambda c: (not c["always"], *service._sort_key("popular")(c)), reverse=True)
        out.append({
            "key": key, "band": band, "title": title, "lead": lead,
            "total": len(cos), "jobs": sum(c["active"] for c in cos),
            "companies": [{k: v for k, v in c.items() if k not in ("id", "slugs")} for c in cos],
        })
    return out


def sectors(limit: int = 12) -> dict:
    b = cached(("home_board",), service._board)
    groups = cached(("home_sectors",), _build)
    return {
        "generated_at": b["generated_at"],
        "totals": {"companies": sum(g["total"] for g in groups), "jobs": sum(g["jobs"] for g in groups)},
        "groups": [{**g, "companies": g["companies"][:limit]} for g in groups if g["total"]],
    }
