"""공고 목록의 고정값.

지역 목록의 원본은 뷰어 `src/features/jobs/utils/region.ts` 의 REGION_OPTIONS 이고, 값을
채우는 쪽은 파이프라인의 `store/jobs/facets.py` 다. 셋이 어긋나면 칩이 사라지므로
`tests/features/jobs/test_constants.py` 가 TS 원본과 대조한다.
"""
from __future__ import annotations

REGIONS = ["서울", "경기", "인천", "부산", "대구", "광주", "대전", "울산", "세종",
           "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]
REGION_OPTIONS = [*REGIONS, "해외·원격", "정보없음"]
COMPANY_SIZES = ["대기업", "중견기업", "중소기업"]

# 한 요청이 통째로 DB 를 훑어가지 못하게 막는 상한.
MAX_QUERY_CHARS = 200
PAGE_SIZE_DEFAULT = 50
PAGE_SIZE_MAX = 200
# 쪽 번호 상한 — 뷰어는 20건씩 넘기므로 5000쪽 = 10만 건(2026-12 전체 22,141건의 4배 남짓).
# 터무니없는 수(bigint 넘침·큰 OFFSET)를 들어오는 자리에서 자른다(AppSec SEC-09).
PAGE_MAX = 5000
# 목록 필터 한 축에 고를 수 있는 값 수(쉼표로 묶은 것도 풀어서 센다). 가장 많은 축이 시군구(경기 31)다.
MAX_FILTER_VALUES = 50
SEMANTIC_HITS = 100         # 의미 검색으로 먼저 뽑아 올 후보 수(그 안에서 필터를 건다)
# '직무 풀이만'을 켜면 풀이가 있는 공고가 전체의 몇 %뿐이라 100건 안에서 거르면 거의 안 남는다
# search_jobs 가 후보를 GREATEST(n, 200) 으로 자른다(migrations/032) — 그 전엔 200 에 막혀 ~395건만 왔다.
SEMANTIC_HITS_READING = 1000

# 공고 사이트 — DB enum job_site(db/schema.sql)와 같아야 한다(test_constants.py 가 대조한다).
# backend 는 catch_capture 를 import 하지 않아서 등록부(core/sites.py)를 여기 한 번 더 적는다.
JOB_SITES = frozenset({"wanted", "jumpit", "jobkorea", "saramin", "dev", "remote", "ats", "boards"})
# 상세 주소 키 `<사이트>-<번호>`. 번호의 글자는 2026-12-11 DB 전수(22,141건)에서 영숫자와
# `-` `:` `_` 뿐이었다(ats·boards 는 쌍점, remote 는 밑줄도). 가장 긴 키는 115자.
JOB_KEY_MAX = 256
JOB_KEY_PATTERN = r"^[a-z]+-[A-Za-z0-9:_-]+$"

# 목록에는 본문을 싣지 않는다. 184MB 중 90% 가 이 다섯 필드다(full_jd 만 115MB) —
# 상세 화면에서 한 건씩 받는다.
HEAVY_FIELDS = ("full_jd", "main_tasks", "qualifications", "preferences", "benefits", "hiring_process")
