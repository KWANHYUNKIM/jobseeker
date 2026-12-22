"""독취사(네이버 카페) 합격·지원 스펙 수집 — 사용자 계정으로 로그인해 둔 전용 크롬을 이어받아 읽기만 한다.

    python -m careers.dokchi login            # 전용 크롬을 띄운다 — 사람이 네이버에 로그인(로그인 상태 유지)
    python -m careers.dokchi [--posts 15]     # 새 글 먼저, 남은 몴은 옛 쪽을 차례로 읽어 칸 값으로 쌓는다
    python -m careers.dokchi loop             # 4시간마다 한 회차 — 윈도우 작업 jobseeker-dokchi (install-dokchi-task.ps1)
    python -m careers.dokchi reclass          # 저장된 제목으로 분류만 다시(글을 읽지 않는다 — 분류 규칙을 고친 뒤)
    python -m careers.dokchi refill           # 제목 칸이 없는 옛 기록을 다시 읽어 분류(직무군·채용 형태)를 다시 매긴다
    python -m careers.dokchi refill --intern  # 양식 예시 때문에 '인턴'이 잘못 붙은 기록만 다시 읽는다(--weak 는 추정까지 전부)
    python -m careers.dokchi all              # 옛 글을 끝까지 한 번에(JSON 주소로 회차 200건·글 사이 2~4초) — 로그인 풀리거나 새 글이 없으면 멈춘다

- 크롬: var/careers/dokchi-chrome 프로필, --remote-debugging-port=9334 (인스타 전용 크롬과 별개).
- 읽기만 한다: 글쓰기·댓글·좋아요 없음. 글 사이 6~12초, 회차당 글 수 상한(카페 약관·계정 보호).
- 원문·닉네임은 남기지 않는다 — 칸 값(시기·회사·직무·단계·학교 유형·전공·학점·어학·자격증·경험 여부)만
  var/careers/dokchi_specs.jsonl 에. 학교 이름 대신 유형(전문대·4년제·대학원·고졸)과 국립 여부만 둔다.
- '합/불 조사' 투표는 집계 숫자(선택지·표 수·%)만 var/careers/dokchi_polls.jsonl 에.
- 데이터랩(📊, 운영진이 만든 그림 통계)은 '무단 복제·재가공 금지' 라 읽지 않는다.
"""
from __future__ import annotations

import argparse
import contextlib
import http.client
import html
import json
import random
import re
import time
from datetime import date

from . import store

CAFE = 16996348
CDP = "http://127.0.0.1:9334"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PROFILE = store.DIR / "dokchi-chrome"
SPECS = store.DIR / "dokchi_specs.jsonl"
POLLS = store.DIR / "dokchi_polls.jsonl"
CERTS = store.DIR / "dokchi_certs.jsonl"       # 자격증 응시 이야기 — 자격증·결과·준비 기간·공부 방법만
SEEN = store.DIR / "dokchi_seen.json"          # 읽었지만 스펙 글이 아니었던 것까지 — 다시 열지 않는다
BACKFILL = store.DIR / "dokchi_backfill.json"
QUEUE = store.DIR / "dokchi_queue.json"        # 목록에서 골랐지만 아직 못 읽은 글 — 다음 회차가 먼저 읽는다
SKIPS = store.DIR / "dokchi_title_skips.jsonl" # 제목으로 거른 글(제목·규칙 판) — 규칙이 나아지면 다시 채점한다
LOCK = store.DIR / "dokchi.lock"  # 게시판마다 다음에 읽을 옛 쪽수 — {"481": 7, "6071": "done"}
# 게시판 — 스펙 글(합격스펙·지원스펙·그룹별 합격스펙), 합격후기, 스펙평가(댓글 의견까지), 자격증 이야기
BOARDS = {481: "합격스펙", 6071: "지원스펙", 3288: "공기업 합격스펙", 1368: "고초대 합격스펙", 1641: "금융권 합격스펙",
          1321: "삼성", 1293: "SK", 1296: "LG", 1316: "CJ", 1292: "현대/기아", 1362: "KT", 1388: "롯데", 1348: "두산",
          1291: "이랜드", 1308: "GS", 1397: "금호", 1317: "대림", 1310: "STX",
          660: "최종합격후기", 3292: "공기업 합격후기", 340: "고초대 합격후기", 409: "금융권 합격후기", 3856: "인턴 합격후기",
          218: "스펙평가", 187: "자격증 이야기", 193: "자격증 이야기"}
GROUP = {1321: "삼성", 1293: "SK", 1296: "LG", 1316: "CJ", 1292: "현대자동차그룹", 1362: "KT", 1388: "롯데", 1348: "두산", 1291: "이랜드",
         1308: "GS", 1397: "금호아시아나", 1317: "대림", 1310: "STX"}
REVIEW_BOARDS = {660, 3292, 340, 409, 3856}     # 합격후기 — 제목에 단계가 없으면 '합격'
INTERN_BOARD = 3856                             # 인턴 합격후기 — 제목에 '인턴'이 없어도 인턴 채용이다
EVAL_BOARD = 218                                # 스펙평가 — 결과는 없고 '평가요청' + 댓글 의견 집계
CERT_BOARDS = {187, 193}
# '합/불 조사' 투표가 올라오는 자유게시판 — 독취사·SK·삼성·LG·포스코·삼성 4·5급·대기업·CJ·롯데
POLL_BOARDS = [313, 268, 154, 156, 157, 344, 490, 262, 270]
EVERY = 4 * 3600                               # 카페 약관·계정 보호로 4시간에 한 번
# 옛 글은 이 순서로 돌아가며 한 쪽씩 넘긴다 — 한 게시판을 2010년까지 다 파고 다음으로 가면 다른 게시판의 최근 글이 끝에 남는다.
# 앞일수록 열어 본 글 중 스펙 글이 많다(2026-12-17 각 게시판 최신 3쪽 표본 1,096건). 로그인이 약 1,000건 읽으면 풀려 수율이 곧 양이다.
PRIORITY = [481, 1296, 1293, 1641, 3288, 1388, 1316, 1292, 1362, 6071, 218, 1368, 3292, 660, 340, 409,
            3856, 1321, 193, 187, 1348, 1308]
MAX_FLIPS = 10                                 # 한 회차에 넘길 옛 쪽 상한
_AD = re.compile(r"[🚨🎁🚀🎄💛📂📆💸💥🔎🎯🦺⭐📊]|공지|이벤트|필독|무료|설명회|패스|올인원|강의|할인|쿠폰")
_NONE = re.compile(r"^(x|×|없음|-|무|해당\s*없음|n)$", re.I)
_Q = re.compile(r"^(✍|\d{1,2}\s*[.)]|★|※)")
ALIAS = [(r"한국전력기술|한전기술", "한국전력기술"), (r"(?:한국)?전력거래소", "한국전력거래소"), (r"한전원자력연료", "한전원자력연료"),
         (r"코레일유통", "코레일유통"), (r"코레일네트웍스", "코레일네트웍스"), (r"농협하나로마트|하나로마트", "농협하나로유통"),
         (r"한전\s*KDN|KDN", "한전KDN"), (r"한전|한국전력", "한국전력공사"), (r"기아", "기아"), (r"현대자동차|현대차", "현대자동차"),
         (r"포스코|POSCO", "포스코"), (r"삼성\s*SDI", "삼성SDI"), (r"삼성\s*디스플레이", "삼성디스플레이"), (r"삼성전자", "삼성전자"), (r"하이닉스", "SK하이닉스"),
         (r"LG\s*전자|엘지전자", "LG전자"), (r"LG\s*화학", "LG화학"), (r"LG\s*CNS", "LG CNS"),
         (r"LG\s*디스플레이|LG\s*디플", "LG디스플레이"), (r"LG\s*에너지솔루션|LG엔솔", "LG에너지솔루션"),
         (r"두산\s*에너빌리티|두산중공업", "두산에너빌리티"), (r"두산", "두산"), (r"효성", "효성"),
         (r"현대모비스", "현대모비스"), (r"한화", "한화"), (r"롯데", "롯데"), (r"KT&G", "KT&G"), (r"cj\s*제일제당", "CJ제일제당"), (r"에스오일|s-?oil", "S-OIL"), (r"농협|농축협", "지역농축협"),
         (r"동서발전", "한국동서발전"), (r"국민건강보험", "국민건강보험공단"), (r"근로복지공단", "근로복지공단"), (r"코레일|한국철도", "한국철도공사")]


# 경쟁은 같은 직무끼리다 — 나중에 비교·학습은 (회사/그룹 × 직무군) 안에서만 한다. 앞에서부터 첫 맞는 것(순서가 뜻이다).
JOB_FAMILY = [("IT·전산", r"전산|\bIT\b|ICT|SW|소프트웨어|개발자|정보보안|데이터|통신|정보기술|디지털"),
              ("품질", r"품질|\bQ[AC]\b|QA|QC"),
              ("연구개발", r"연구|R&D|개발직|회로|하드웨어|개발(?!자)"),
              ("설계·공정", r"설계|공정|생산기술원|엔지니어(?!\s*생산)"),
              ("생산·정비", r"생산|정비|보전|조업|운전|설비|기능직|현장|모빌리티기술|메인터넌스|제조|오퍼레이터"),
              ("영업·마케팅", r"영업|마케팅|\bMD\b|판매"),
              ("서비스", r"서비스|고객|여객|승무|요양|간호|의료|상담"),
              ("사무·경영지원", r"사무|관리직|경영|인사|총무|재무|회계|기획|행정|일반직|영농지도|문과")]


_INTERN_HIRE = re.compile(r"(?:체험형|채용형|채용연계형|하계|동계|청년|행정|연구)\s*인턴|"
                          r"인턴십?\s*(?:채용|전형|합격|최종|최합|서합|서류|면접|모집|공고|과정|프로그램|붙)")
_HIRE_FIELD = re.compile(r"지원\s*자격[^:：\n]*[:：]\s*(신입|경력|인턴)")   # 합격후기 양식 '응시 지원 자격(신입/경력) : 신입'


def _body_head(text: str) -> str:
    """채용 형태를 가릴 본문 앞부분 — 양식 질문 줄(★ 인턴경험 같은)은 모든 글에 있어 뺀다."""
    keep = [ln for ln in text.split("\n") if ln.strip() and not _Q.match(ln.strip()) and not re.search(r"예\s*[:)]", ln)]
    # '인턴/대외활동'·'인턴경험' 같은 양식 칸 이름은 인턴 채용이 아니다(합격후기 양식 — 2026-12-17 표본 15건 중 3건 오판)
    head = re.sub(r"\(\s*신입\s*/\s*경력\s*\)", "", " ".join(keep))[:300]
    # 본문의 '인턴'은 대개 경험 이야기다('인턴 경험이 도움이 됐다') — 채용을 가리킬 때만 남긴다(2026-12-17 다시 읽은 60건 중 52건 오판)
    return head if _INTERN_HIRE.search(head) else head.replace("인턴", "")


def hire_type(menu: int, *texts: str) -> str | None:
    """신입·경력·인턴·고졸·초대졸 — 같은 직무군이라도 자리가 다르다. 고초대 게시판은 글에 없어도 고졸·초대졸."""
    blob = " ".join(t for t in texts if t)
    if menu == INTERN_BOARD or re.search(r"인턴|채용연계", blob):   # 인턴 합격후기 게시판은 제목에 '인턴'이 없어도 인턴이다
        return "인턴"
    if re.search(r"경력|이직|\d+\s*년\s*차", blob):
        return "경력"
    if menu in (1368, 340) or re.search(r"고졸|초대졸|고초대|생산기능직|마이스터고|특성화고", blob):
        return "고졸·초대졸"
    if re.search(r"신입|공채|대졸|졸업예정", blob):
        return "신입"
    return None


def guess_hire(rec: dict) -> None:
    """경력·인턴 표시 없이 '○년 상/하반기' 에 지원한 글은 대개 신입 공채다 — 추정이라 hire_guess 로 표시한다."""
    if not rec.get("hire_type") and re.search(r"상반기|하반기|공채", f"{rec.get('period') or ''} {rec.get('title') or ''}"):
        rec["hire_type"], rec["hire_guess"] = "신입", True


def reclass(rec: dict) -> dict:
    """저장된 제목·직무로 회사·직무군·채용 형태를 다시 매긴다 — 분류 규칙을 고친 뒤 글을 다시 읽지 않는다."""
    t, role = rec.get("title") or "", rec.get("role") or ""
    rec["company"] = company(role, t) or rec.get("company")
    rec["job_family"] = job_family(role, t) or rec.get("job_family")
    old = None if rec.pop("hire_guess", None) else rec.get("hire_type")    # 본문에서 읽은 값은 제목에 없어도 남긴다
    rec["hire_type"] = hire_type(int(rec["menu"]), role, t) or old
    guess_hire(rec)
    return rec


def job_family(*texts: str) -> str | None:
    blob = " ".join(t for t in texts if t)
    return next((name for name, pat in JOB_FAMILY if re.search(pat, blob, re.I)), None)


# 별칭 바로 뒤에 붙으면 다른 회사다 — 'NH농협은행'·'한전KPS'·'현대차증권'·'한화손해보험'·'롯데카드'(2026-12-17 검토)
_UNITS = (r"(?:은행|증권|보험|생명|화재|카드|캐피탈|저축|투자|자산운용|KPS|건설|물산|이앤씨|E&C|E&A|엔지니어링|오토에버|글로비스|"
          r"로템|위아|제철|스틸|정보통신)")
# 사업부 단어가 바로 붙거나, 조사로 시작하지 않는 글자 1~4개 뒤에 붙을 때('롯데에서건설'은 조사라 아니다)
_UNIT = re.compile(rf"{_UNITS}|(?!에서|의|은|는|이|가|을|를|과|와|로|도|에)[가-힣A-Za-z]{{1,4}}?{_UNITS}", re.I)


def company(*texts: str) -> str | None:
    """알려진 회사 이름으로만 맞춘다 — 모르는 이름을 제목에서 짐작해 넣지 않는다. 별칭 뒤에 사업부 이름이 붙으면(농협 + 은행)
    다른 회사라 별칭으로 바꾸지 않고 글에 적힌 그대로('농협은행') 둔다."""
    blob = " ".join(t for t in texts if t)
    for pat, name in ALIAS:
        m = re.search(pat, blob, re.I)
        if m:
            u = _UNIT.match(blob, m.end())
            return re.sub(r"[a-z]+", lambda x: x.group(0).upper(), blob[m.start():u.end()]) if u else name
    return None


def school_type(s: str | None) -> str | None:
    if not s:
        return None
    if re.search(r"대학원|석사|박사", s):
        return "대학원"
    if re.search(r"고등학교|고졸|마이스터고|특성화고", s):
        return "고졸"
    if re.search(r"전문대|폴리텍|전문|기능대|공업대학|공과대학교|보건대|과학대|[23]년제", s):
        return "전문대"
    return "4년제"


def answer_after(text: str, pat: str) -> str | None:
    """'02. 합격한 회사 …' 같은 질문 줄 다음의 첫 답 줄 — ☞ 가 있든 없든, '(예: …)' 예시 줄은 건너뛴다."""
    lines = [ln.replace("\u200b", "").strip() for ln in text.split("\n")]
    i = next((k for k, ln in enumerate(lines) if re.search(pat, ln) and not ln.startswith("※")), None)
    if i is None:
        return None
    tail = _EXAMPLE.split(lines[i], 1)              # '01. 지원시기는? ( 예 : 2017년 하반기) 2019하반기' — 예시 뒤 같은 줄의 답
    if len(tail) == 2 and re.sub(r"^☞\s*", "", tail[1].strip()):
        return re.sub(r"^☞\s*", "", tail[1].strip())
    for ln in lines[i + 1:i + 8]:
        a = re.sub(r"^☞\s*", "", ln).strip()
        if not a or re.match(r"^\(?\s*예\s*[:)]", a) or a.startswith("(예"):
            continue
        return None if _Q.match(ln) else a
    return None


def _first(pat: str, text: str) -> str | None:
    m = re.search(pat, text)
    return m.group(0) if m else None


def stage(title: str, text: str) -> str | None:
    blob = title + " " + text
    if re.search(r"서탈|서류\s*탈락|불합|서류에서\s*(?:떨|탈)", blob):
        return "서류탈락"
    if re.search(r"서류|서합", title):
        return "서류"
    if re.search(r"필기|인적성|필합", title):
        return "필기"
    if re.search(r"최종|합격", title):
        return "합격"
    return None


# 열기 전에 제목으로 거른다 — 로그인 한 번에 읽을 수 있는 글이 정해져 있어 헛읽기가 곧 못 쓴 스펙이다.
# 순서가 뜻이다: 홍보·자료 거래는 버리고 → 스펙 신호가 있으면 열고('인적성 합격 스펙'의 인적성은 단계다) → 질문·잡담만 버린다.
TITLE_V = 2                                    # 제목 규칙 판 — 바꾸면 올린다(예전 판에서 거른 글을 다시 채점)
_T_AD = re.compile(r"분석자료|최신판|총정리|대비\s*!|모임방|스터디|양도|쉐어|구해요|구합니다")
_T_PROMO = re.compile(r"해커스")                  # 자격증 게시판에선 광고여도 자격증·기간이 들어 있어 연다
_T_SPEC = re.compile(r"스펙|서류|서합|서탈|합격|불합|탈락|최합|필합|면합|(?<![가-힣])[합탈](?![가-힣])|"
                     r"(?:인적성|서류|최종|필기|면접)\s*[합탈]")
_T_REVIEW = re.compile(r"후기|수기|합격|입사")
_T_NOISE = re.compile(r"인적성|GSAT|SKCT|모집|교재|추천|모임|질문|여쭤|여쭙|조언|꿀팁|도와|궁금|가능할까|어떻게|"
                      r"있나요|인가요|일까요|될까요|할까요|나요|\?", re.I)
_T_CERT = re.compile(r"합격|불합|떨어|탈락|취득|붙|후기|\d+\s*(?:주|일|개월|달)")


def worth(menu: int, title: str) -> bool:
    """제목만 보고 열 가치가 있나. 표본 1,096건에서 스펙 글 97.9% 를 열고 헛읽기 42% 를 덜었다(2026-12-17)."""
    if _AD.search(title) or _T_AD.search(title) or (menu not in CERT_BOARDS and _T_PROMO.search(title)):
        return False
    if menu in REVIEW_BOARDS and _T_REVIEW.search(title):   # 합격후기의 '조언'·'질문'은 후기 안의 내용이다
        return True
    if menu in CERT_BOARDS:                        # 자격증 게시판은 질문·스터디가 대부분 — 결과나 기간이 제목에 있어야 연다
        return bool(_T_CERT.search(title)) and not _T_NOISE.search(title)
    if menu == EVAL_BOARD or _T_SPEC.search(title):  # 스펙평가는 묻는 글이 곧 내용이다
        return True
    return not _T_NOISE.search(title)


# 규칙이 못 읽은 회사·직무·시기를 로컬 모델로 채운다(API 토큰 없음). 로컬 모델은 모르면 그럴듯한 값을 지어내서
# (careers/checks.py) 글에 글자 그대로 있는 값만 받는다. 채운 칸은 rec["llm"] 에 적어 규칙 값과 가른다.
FILL_PROMPT = """다음은 취업 카페의 합격·지원 스펙 글이다. 글쓴이가 지원한(합격한) 회사, 직무, 지원 시기를 찾아라.
규칙: 각 값은 제목이나 본문에 적힌 글자를 그대로 베껴 적는다(고치거나 줄이거나 짐작하지 말 것).
양식의 예시 줄('예: 현대자동차 연구개발직' 같은)은 답이 아니다. 글에 없으면 null.
시기는 '2024년 하반기', '23년 상반기' 같은 지원 시기만(글쓴 날짜·생년은 아니다).

제목: {title}
본문:
{text}"""
FILL_SCHEMA = {"type": "object", "properties": {k: {"type": ["string", "null"]} for k in ("company", "role", "period")},
               "required": ["company", "role", "period"]}


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s or "").lower()


_EXAMPLE = re.compile(r"[(\[]\s*(?:예시?|ex)\s*[:：)\]][^)\]]*[)\]]", re.I)
_GENERIC_ROLE = re.compile(r"^(직무|부서|직군|부서명|공채|신입|경력|인턴|정규직|계약직|채용|없음)$")
FILL_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException)


def _no_examples(text: str) -> str:
    """양식의 예시 '(예: 현대자동차 연구개발직)'·'예) …' 줄을 뺀 글 — 모델이 예시를 베껴도 글에 있는 값처럼 보이지 않게."""
    lines = [_EXAMPLE.sub("", ln) for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if not re.match(r"\s*(?:※|예시?\s*[:：)]|ex\))", ln, re.I))


def fill_llm(rec: dict, title: str, text: str, ask) -> list[str]:
    """빈 company·role·period 를 ask(prompt) → dict 로 채운다. 글(예시 줄 뺀)에 없는 값·뭉뚱그린 값은 버린다.
    채운 칸 이름을 돌려준다."""
    from .extract import _GENERIC_CO
    want = [k for k in ("company", "role", "period") if not rec.get(k)]
    if not want:
        return []
    body = _no_examples(text.replace("\u200b", ""))
    ans = ask(FILL_PROMPT.format(title=title, text=body[:2500]))
    if not isinstance(ans, dict):
        raise ValueError("모델 답이 객체가 아니다")
    src = _flat(_no_examples(title) + body)
    filled = []
    for k in want:
        v = ans.get(k)
        v = v.strip() if isinstance(v, str) else ""
        if not v or _flat(v) not in src:
            continue
        if k == "company":
            if _GENERIC_CO.match(v):
                continue                           # 별칭은 값 전체가 맞을 때만 — 'NH농협은행' 이 '지역농축협' 이 되면 안 된다
            v = next((name for pat, name in ALIAS if re.fullmatch(rf"\s*(?:{pat})\s*", v, re.I)), None) or v[:30]
        elif k == "period":
            if not re.fullmatch(r"(?:20)?\d{2}\s*년?\s*(?:상|하)반기", v):   # '97년생'·'2024년 12월 17일' 은 지원 시기가 아니다
                continue
            v = v[:20]
        else:
            if _GENERIC_ROLE.match(v):
                continue
            v = v[:40]
        rec[k] = v
        filled.append(k)
    role, co = rec.get("role") or "", ans.get("company") if isinstance(ans.get("company"), str) else ""
    if "company" in filled and "role" not in filled and role:   # 'LG D&O 총무' → 규칙은 직무를 'D&O 총무' 로 잘랐다
        for tok in co.split():
            if role.startswith(tok + " "):
                rec["role"] = role[len(tok) + 1:]
    if filled:                                     # 새 직무로 직무군·채용 형태를 다시 매긴다(회사 이름으론 직무군을 짐작하지 않는다)
        rec["job_family"] = rec.get("job_family") or job_family(rec.get("role") or "", title)
        if not rec.get("hire_type") or rec.get("hire_guess"):
            h = hire_type(int(rec["menu"]), rec.get("role") or "", title)
            if h:
                rec["hire_type"] = h
                rec.pop("hire_guess", None)
            else:
                guess_hire(rec)
        rec["llm"] = filled
    return filled


def _local_ask(prompt: str) -> dict:
    from .extract import _ask
    # 4096: 같은 모델을 쓰는 다른 회차(4096)와 크기가 다르면 Ollama 가 매번 모델을 다시 올려 한 건에 17초가 걸렸다(2026-12-17)
    return json.loads(_ask(prompt, "local", fmt=FILL_SCHEMA, timeout=60, num_ctx=4096))


def notify(msg: str) -> None:
    """윈도우 알림 — 로그인이 풀리면 사람이 다시 로그인해야 하는데, 예전엔 로그를 열어 보기 전엔 몰랐다."""
    import os
    import subprocess
    ps = ("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]>$null;"
          "$x=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
          "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);$t=$x.GetElementsByTagName('text');"
          "$t.Item(0).InnerText='독취사 수집';$t.Item(1).InnerText=$env:DOKCHI_MSG;"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
          "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe')"
          ".Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "DOKCHI_MSG": msg},
                       capture_output=True, text=True, timeout=30)
    if r.returncode:
        print(f"알림 실패: {r.stderr.strip()[:200]}", flush=True)


RELOGIN = r"네이버 로그인이 풀려 수집이 멈췄어요 — catch_capture 에서 python -m careers.dokchi login 후 automation\dokchi-all-then-loop.ps1"


def parse(article: str, menu: int, title: str, text: str) -> dict | None:
    """글 하나 → 칸 값. 스펙 칸이 하나도 없으면(질문·잡담·광고) None."""
    if _AD.search(title):
        return None
    t = text.replace("\u200b", "")
    star = {m.group(1).strip(): m.group(2).strip() for m in re.finditer(r"★\s*([^:：\n]+?)\s*[:：]\s*([^\n]*)", t)}
    def get(key: str) -> str | None:
        v = next((v for k, v in star.items() if k.startswith(key)), None)
        return None if v is None or _NONE.match(v) else v
    def yes(key: str) -> bool | None:
        v = next((v for k, v in star.items() if k.startswith(key)), None)
        return None if v is None else not _NONE.match(v)
    cr = answer_after(t, r"합격한 회사|지원한 회사")
    if cr:                                         # 한 줄로 뭉친 양식 — 다음 질문(★·'03.')에서 끊는다
        cr = re.split(r"★|\s03\s*[.)]", cr)[0].strip() or None
    role = None
    if cr:
        parts = [p.strip() for p in re.split(r"\s+&\s*|\s*&\s+|/|,|\s-\s", cr) if p.strip()]   # 'LG D&O' 의 & 는 이름이다
        role = " ".join(parts[1:]) or (re.match(r"^\S+\s+(.+)$", parts[0]) or [None, None])[1]
    school = get("학교")
    certs = [c.strip() for c in re.split(r",|·|/|\s{2,}", get("자격증") or "") if c.strip()][:8]
    if not star:                                   # 자유 글 — 본문에서 자격증 이름만 줍는다('쌍기사'·'산안기' 같은 줄임말 포함)
        certs = list(dict.fromkeys(re.findall(r"쌍기사|산안기|[가-힣A-Za-z]{2,12}(?:기사|산업기사|기능사|기능장)", t)))[:8]
    rec = {
        "src": "dokchi", "menu": menu, "article": article, "stage": stage(title, t),
        "period": (answer_after(t, r"지원시기") or "")[:20] or None,
        "company": company(cr or "", title), "role": (role or "")[:40] or None, "job_family": job_family(role or "", cr or "", title),
        # 양식 글은 회사·직무 답과 제목만 본다 — 본문의 팁·광고 칸에 나온 '인턴'을 채용으로 읽었다
        "hire_type": (_HIRE_FIELD.search(t) or [None, None])[1] or hire_type(menu, role or "", cr or "", title,
                                                                            "" if (cr or star) else _body_head(t)),
        "title": title[:80],                     # 회사·직무·단계 정도 — 분류 규칙을 고칠 때 다시 읽지 않고 다시 매긴다
        "school_type": school_type(school if star else _first(r"대학원|석사|전문대|폴리텍|고졸|특성화고|[234]년[제재]|대졸|학사", t)),
        "national": bool(re.search(r"국립", school)) if school else None,
        "major": (get("전공") or "")[:30] or None,
        "gpa": (re.search(r"\d\.\d{1,2}", get("학점") or "") or re.search(r"(?:학점|평점|GPA)[^\d]{0,6}(\d\.\d{1,2})", t, re.I)
                or re.search(r"(\d\.\d{1,2})\s*/\s*4\.[35]", t)),
        # 학점 만점(4.5·4.3·4.0) — 같은 3.8 이라도 만점이 다르면 다른 점수다. 없으면 비워 둔다(짐작하지 않는다).
        "gpa_max": (re.search(r"/\s*(4\.[035])", get("학점") or "") or re.search(r"\d\.\d{1,2}\s*/\s*(4\.[035])", t)),
        "toeic": re.search(r"\d{3}", get("토익") or "") or re.search(r"토익[^\d]{0,6}(\d{3})", t),
        "speaking": re.search(r"IM\d|IH|AL|AM|IL|Lv\.?\s?\d|레벨\s?\d", (get("토스") or get("오픽") or ""), re.I),
        "certs": certs, "intern": yes("인턴"), "abroad": yes("어학연수"), "activities": yes("대외활동"), "parttime": yes("아르바이트"),
        "template": len(star) >= 4, "at": date.today().isoformat(),
    }
    guess_hire(rec)
    for k in ("gpa", "gpa_max", "toeic", "speaking"):
        m = rec[k]
        rec[k] = (m.group(1) if m.lastindex else m.group(0)) if m else None
    if not (rec["gpa"] or rec["certs"] or rec["toeic"] or star):
        return None
    return rec


def parse_polls(article: str, title: str, text: str) -> list[dict]:
    """'[회사] 최종발표 합/불 조사' 투표 → 선택지별 표 수·%. 집계 숫자만 남는다."""
    out = []
    for blk in re.split(r"무기명 투표 중|기명 투표 중", text)[1:]:
        lines = [ln.strip() for ln in blk.split("\n") if ln.strip()]
        if not lines:
            continue
        opts = []
        for i in range(1, len(lines) - 1):
            m = re.match(r"^(\d[\d,]*)표,\s*([\d.]+)%$", lines[i + 1])
            if m:
                opts.append({"label": lines[i][:20], "votes": int(m.group(1).replace(",", "")), "pct": float(m.group(2))})
        if opts:
            out.append({"src": "dokchi", "article": article, "title": title[:80], "question": lines[0][:60], "options": opts,
                        "at": date.today().isoformat()})
    return out


_POS = re.compile(r"가능|충분|합격권|괜찮|무난|좋아요|좋은데|훌륭|경쟁력 있")
_NEG = re.compile(r"부족|어렵|힘들|낮|아쉽|보완|올리|채우|필요|불리")
ADVICE = {"자격증": r"자격증|기사|기능사|컴활|ADsP|SQLD|한국사", "어학": r"토익|토스|오픽|어학", "인턴": r"인턴",
          "경력·실무": r"경력|실무|현장", "자소서": r"자소서|자기소개서", "학점": r"학점", "대외활동·공모전": r"대외활동|공모전|동아리",
          "인적성·필기": r"인적성|NCS|필기|GSAT|SKCT", "면접": r"면접"}


def opinions(comments: list[str]) -> dict:
    """스펙평가 댓글 → 숫자만: 댓글 수, 긍정·부정 판단 수, 조언이 가리킨 항목별 댓글 수. 댓글 글은 남기지 않는다."""
    return {"n": len(comments), "pos": sum(bool(_POS.search(c)) for c in comments),
            "neg": sum(bool(_NEG.search(c)) for c in comments),
            "advice": {k: n for k, p in ADVICE.items() if (n := sum(bool(re.search(p, c, re.I)) for c in comments))}}


_CERT = re.compile(r"정보처리(?:산업)?기사|컴퓨터활용능력\s*[12]급|컴활\s*[12]급|한국사(?:능력검정)?|ADsP|SQLD|신용분석사|"
                   r"[가-힣]{2,10}(?:산업기사|기사|기능사|기능장)", re.I)


def parse_cert(article: str, menu: int, title: str, text: str) -> dict | None:
    """자격증 이야기 → 자격증·결과·준비 기간(주)·공부 방법. 자격증 이름과 결과·기간 중 하나는 있어야 남긴다."""
    if _AD.search(title):
        return None
    blob = title + "\n" + text.replace("\u200b", "")
    cert = _CERT.search(blob)
    if not cert:
        return None
    result = ("불합격" if re.search(r"불합|떨어|탈락", blob) else
              "필기합격" if re.search(r"필기\s*합격|필합", blob) else
              "최종합격" if re.search(r"최종\s*합격|실기\s*합격|합격", blob) else None)
    m = re.search(r"(\d{1,2})\s*(개월|달|주|일)\s*(?:동안|만에|공부|준비|쯤)?", blob)
    weeks = None
    if m:
        n, u = int(m.group(1)), m.group(2)
        weeks = round(n * 4.3) if u in ("개월", "달") else n if u == "주" else max(1, round(n / 7))
    if not (result or weeks):
        return None
    methods = [k for k, p in (("인강", r"인강|강의"), ("독학", r"독학|혼자"), ("학원", r"학원"), ("기출", r"기출"),
                                       ("유튜브", r"유튜브"), ("교재", r"교재|책")) if re.search(p, blob)]
    return {"src": "dokchi", "menu": menu, "article": article, "cert": re.sub(r"\s+", "", cert.group(0)), "result": result,
            "prep_weeks": weeks, "methods": methods, "at": date.today().isoformat()}


def _ensure_chrome(visible: bool = False, url: str = "https://cafe.naver.com/dokchi") -> None:
    import subprocess
    import urllib.request
    def up() -> bool:
        try:
            urllib.request.urlopen(CDP + "/json/version", timeout=2)
            return True
        except Exception:  # noqa: BLE001 — 아직 안 떴다
            return False
    if up():
        if visible:                                # 최소화로 떠 있던 크롬엔 창이 안 보인다 — 같은 프로필로 새 창을 연다
            subprocess.Popen([CHROME, f"--user-data-dir={PROFILE}", "--new-window", url])
        return
    args = [CHROME, f"--user-data-dir={PROFILE}", "--remote-debugging-port=9334", "--remote-debugging-address=127.0.0.1",
            "--no-first-run"] + ([] if visible else ["--start-minimized"]) + [url]
    subprocess.Popen(args, creationflags=0x00000008 | 0x00000200)        # DETACHED | NEW_GROUP
    for _ in range(20):
        time.sleep(1)
        if up():
            return
    raise SystemExit("독취사 전용 크롬을 못 띄웠어요")


def _pause(a: float = 6.0, b: float = 12.0) -> None:
    time.sleep(random.uniform(a, b))


def _list(page, menu: int, n: int = 1) -> list[tuple[str, str]]:
    page.goto(f"https://cafe.naver.com/f-e/cafes/{CAFE}/menus/{menu}?page={n}", wait_until="domcontentloaded")
    try:
        page.wait_for_function("document.querySelectorAll('a[href*=\"articles/\"]').length > 0", timeout=30000)
    except Exception:  # noqa: BLE001 — 마지막 쪽을 넘기면 글이 없다
        return []
    rows = page.evaluate("""() => { const out = [], seen = new Set();
      for (const a of document.querySelectorAll('a[href*="articles/"]')) {
        const id = (a.href.match(/articles\\/(\\d+)/) || [])[1], t = a.innerText.trim();
        if (!id || seen.has(id) || !t || /^댓글수/.test(t)) continue; seen.add(id); out.push([id, t]); }
      return out; }""")
    return [(i, t) for i, t in rows]


def _read(page, menu: int, article: str) -> str:
    page.goto(f"https://cafe.naver.com/ca-fe/cafes/{CAFE}/articles/{article}?menuid={menu}", wait_until="domcontentloaded")
    page.wait_for_function("document.body.innerText.length > 300", timeout=30000)
    text = page.evaluate("() => (document.querySelector('.se-main-container, .ContentRenderer') || document.body).innerText")
    return text.split("📣")[0].split("🔥")[0]


# 카페 화면이 쓰는 JSON 주소 — 화면을 그리지 않아 글 하나 0.3초, 목록 50개 0.4초(화면 읽기의 약 10배).
# 목록은 쪽 수 상한 없이 첫 글(2010년)까지 간다. 끝을 넘기면 1쪽을 다시 주므로 hasNext 로 끝을 본다.
API = "https://apis.naver.com/cafe-web"
_TAG = re.compile(r"<[^>]+>")


def html_text(h: str) -> str:
    h = re.sub(r"<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", h or "", flags=re.I)
    return html.unescape(_TAG.sub("", h))


class CafeApiError(RuntimeError):
    def __init__(self, status: int):
        super().__init__(f"카페 API {status}")
        self.status = status


GONE = (404, 410)                                  # 지운 글 — 다시 묻지 않는다. 그 밖(429·5xx)은 다음 회차에 다시 묻는다


class CafeOutage(RuntimeError):
    """글 읽기가 연달아 실패한다 — 글 하나가 아니라 카페 쪽(조절·장애) 문제로 본다. all 은 회차 실패로 센다."""


def _api(ctx, url: str) -> dict:
    r = ctx.request.get(url, headers={"Referer": "https://cafe.naver.com/"}, timeout=30000)
    if r.status != 200:
        raise CafeApiError(r.status)
    return r.json()


def api_list(ctx, menu: int, n: int) -> tuple[list[tuple[str, str]], bool]:
    res = _api(ctx, f"{API}/cafe2/ArticleListV2dot1.json?search.clubid={CAFE}&search.queryType=lastArticle"
                    f"&search.menuid={menu}&search.page={n}&search.perPage=50")["message"]["result"]
    return [(str(a["articleId"]), a.get("subject") or "") for a in res.get("articleList") or []], bool(res.get("hasNext"))


def api_article(ctx, article: str) -> tuple[str, str, list[str]]:
    """(제목, 본문 글, 댓글 글) — 댓글은 저장하지 않고 opinions() 에만 넘긴다."""
    res = _api(ctx, f"{API}/cafe-articleapi/v2.1/cafes/{CAFE}/articles/{article}?query=&useCafeId=true&requestFrom=A")["result"]
    a = res.get("article") or {}
    text = html_text(a.get("contentHtml", "")).split("📣")[0].split("🔥")[0]
    comments = [html_text(c.get("content", "")).strip() for c in (res.get("comments") or {}).get("items") or []]
    return a.get("subject") or "", text, [c for c in comments if c]


def _logged_in(page) -> bool:
    page.goto("https://cafe.naver.com/dokchi", wait_until="domcontentloaded")
    page.wait_for_timeout(1500)
    return "카페 가입하기" not in page.inner_text("body")[:3000]


def _jsonl_ids(path, key: str) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(ln)[key] for ln in path.read_text("utf-8").splitlines() if ln.strip()}


def _append(path, rows: list[dict]) -> None:
    with path.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


@contextlib.contextmanager
def _locked():
    """run·refill·reclass 가 스펙 파일을 같이 쓰지 않게 — 회차(4시간 감시)와 전체 수집·다시 읽기가 겹친다."""
    from crawlers.alba.common import try_lock
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+") as fh:
        yield try_lock(fh)


def _rewrite(path, rows: list[dict]) -> None:
    """통째로 다시 쓸 때는 임시 파일 → 바꿔치기(도중에 죽어도 원본이 잘리지 않는다)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    tmp.replace(path)


def _order(cursor: dict) -> list[int]:
    """옛 쪽을 넘길 게시판 순서 — 지난 회차가 멈춘 다음 게시판부터 돌아간다(끝난 게시판은 뺀다)."""
    boards = PRIORITY + [m for m in BOARDS if m not in PRIORITY]
    k = boards.index(cursor["rr"]) + 1 if cursor.get("rr") in boards else 0
    return [m for m in boards[k:] + boards[:k] if cursor.get(f"api:{m}") != "done"]


def run(posts: int = 15, flips: int | None = None, gap: tuple[float, float] = (6.0, 12.0)) -> int | None:
    """새 글(없으면 옛 쪽) posts 개까지 읽는다. 로그인이 풀려 있으면 None, 읽을 글이 남지 않았으면 -1.

    목록에서 고른 글은 대기열에 두고, 이번에 못 읽은 것은 다음 회차가 먼저 읽는다 — 쪽 단위로 넘기는 커서는
    한 번 지나가면 돌아오지 않아서, 남은 글을 버리면 영영 못 읽었다(2026-12-17 검토). 읽은 목록·대기열·커서는
    도중에 로그인이 풀려도 finally 에서 저장한다."""
    flips = MAX_FLIPS if flips is None else flips
    from playwright.sync_api import sync_playwright
    from .extract import _ollama_up
    store.ensure()
    with _locked() as ok:
        if not ok:
            print("다른 독취사 회차(또는 refill)가 돌고 있어 건너뜀", flush=True)
            return 0
        _ensure_chrome()
        seen = set(store.load_json(SEEN, [])) | _jsonl_ids(SPECS, "article") | _jsonl_ids(CERTS, "article")
        polled = _jsonl_ids(POLLS, "article")
        skips = [json.loads(ln) for ln in SKIPS.read_text("utf-8").splitlines() if ln.strip()] if SKIPS.exists() else []
        skip_ids = {r["article"] for r in skips}
        q = [x for x in store.load_json(QUEUE, []) if x[1] not in seen]
        todo = [tuple(x) for x in q if len(x) == 3]
        retry = [tuple(x[:3]) for x in q if len(x) > 3]   # 전에 못 읽은 글(넷째 칸 = 글 탓으로 센 실패 수) — 새 글 뒤에 묻는다
        fails = {x[1]: x[3] for x in q if len(x) > 3}
        stale = [r for r in skips if r.get("v") != TITLE_V]
        if stale:                                  # 제목 규칙이 바뀌면 예전에 거른 글을 다시 채점한다 — 붙은 글은 대기열로, 아니면 새 판으로
            queued0 = {a for _, a, _ in todo}
            todo += [(r["menu"], r["article"], r["title"]) for r in stale
                     if r["article"] not in seen and r["article"] not in queued0 and worth(r["menu"], r["title"])]
            rescued = {a for _, a, _ in todo}
            skips = [dict(r, v=TITLE_V) for r in skips if r["article"] not in rescued]
            _rewrite(SKIPS, skips)
            skip_ids = {r["article"] for r in skips}
        cursor = store.load_json(BACKFILL, {})
        got = skipped = filled = fill_fail = read_n = streak = 0
        failed_now: list[str] = []
        outage: list[str] = []                     # 장애로 본 연속 실패 — 글 탓이 아니라 은퇴 횟수에 넣지 않는다
        healthy = None                             # 마지막 건강 확인 읽기 결과
        probes = [json.loads(ln)["article"] for ln in SPECS.read_text("utf-8").splitlines()[-5:] if ln.strip()][::-1] \
            if SPECS.exists() else []              # 최근에 읽은 글 — 맨 끝 글이 지워졌으면 그 앞 글로 확인한다

        def alive() -> bool:
            for p in probes:
                try:
                    return bool(api_article(ctx, p)[1].strip())
                except CafeApiError as e:
                    if e.status not in GONE:
                        return False
            return False
        fill = _ollama_up()
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(CDP)
            page = browser.contexts[0].new_page()
            page.on("dialog", lambda d: d.dismiss())     # 글에 뜨는 알림창이 탭을 멈춰 다음 회차 연결까지 막았다(2026-12-16)
            try:
                if not _logged_in(page):
                    print("독취사 로그인 풀림 — python -m careers.dokchi login 으로 다시 로그인", flush=True)
                    notify(RELOGIN)
                    return None
                ctx = browser.contexts[0]
                queued = {a for _, a, _ in todo + retry}
                def take(menu: int, rows: list[tuple[str, str]]) -> None:
                    nonlocal skipped
                    for a, t in rows:
                        if a in seen or a in queued or a in skip_ids:
                            continue
                        if worth(menu, t):
                            todo.append((menu, a, t))
                            queued.add(a)
                        else:                          # 읽은 목록엔 넣지 않는다 — 규칙이 나아지면 다시 채점한다
                            _append(SKIPS, [{"menu": menu, "article": a, "title": t[:80], "v": TITLE_V}])
                            skip_ids.add(a)
                            skipped += 1
                for menu in BOARDS:
                    take(menu, api_list(ctx, menu, 1)[0])
                    _pause(0.5, 1.0)
                flips_used = 0
                live = _order(cursor)
                while live and len(todo) < posts and flips_used < flips:   # 옛 쪽은 게시판마다 돌아가며 한 쪽씩
                    for menu in list(live):
                        if len(todo) >= posts or flips_used >= flips:
                            break
                        key = f"api:{menu}"
                        n = int(cursor.get(key, 2))
                        rows, has_next = api_list(ctx, menu, n)
                        flips_used += 1
                        _pause(0.5, 1.0)
                        take(menu, rows)
                        cursor[key] = n + 1 if has_next and rows else "done"
                        cursor["rr"] = menu
                        if cursor[key] == "done":
                            live.remove(menu)
                todo += retry
                for board in POLL_BOARDS:
                    for a, t in _list(page, board):
                        if "합/불" in t and a not in polled:
                            _pause()
                            rows = parse_polls(a, t, _read(page, board, a))
                            _append(POLLS, rows)
                            polled.add(a)
                            print(f"  투표 {a} {len(rows)}개", flush=True)
                    _pause(2, 4)
                if not todo:                       # 거르기만 하고 넘길 쪽이 남았으면 끝이 아니다
                    return 0 if live else -1
                for menu, a, t in list(todo):         # 못 읽은 글은 몫을 쓰지 않는다 — 실패도 회차당 posts 번까지만
                    if read_n >= posts or len(failed_now) >= posts:
                        break
                    if a in seen:
                        continue
                    _pause(*gap)
                    try:
                        _, text, comments = api_article(ctx, a)
                    except CafeApiError as e:          # 대기열 맨 앞의 글 하나가 회차를 영영 막지 않게
                        if not _logged_in(page):
                            print("독취사 로그인 풀림(읽는 중) — python -m careers.dokchi login 으로 다시 로그인", flush=True)
                            notify(RELOGIN)
                            return None
                        if e.status in GONE:
                            seen.add(a)
                            print(f"  글 {a} 못 읽음({e.status}) — 지운 글", flush=True)
                            continue
                        failed_now.append(a)
                        streak += 1
                        print(f"  글 {a} 못 읽음({e.status}) — 다음 회차에 다시", flush=True)
                        if streak % 3 == 0:            # 연달아 3번 실패할 때마다 이미 읽은 글로 카페가 멀쩡한지 다시 본다
                            healthy = alive()
                        if streak >= 3 and not healthy:   # 장애 — 남은 글을 은퇴시키지 않고 멈춘다(all 은 회차 실패로 센다)
                            outage = failed_now[-streak:]
                            raise CafeOutage(f"글 읽기가 연달아 실패(마지막 {e.status})")
                        continue
                    if not text.strip() and not _logged_in(page):   # 로그아웃 뒤엔 200 에 빈 본문이 올 수 있다 — 읽은 걸로 치지 않는다
                        print("독취사 로그인 풀림(읽는 중) — python -m careers.dokchi login 으로 다시 로그인", flush=True)
                        notify(RELOGIN)
                        return None
                    seen.add(a)
                    read_n += 1
                    streak = 0
                    if menu in CERT_BOARDS:
                        rec = parse_cert(a, menu, t, text)
                        if rec:
                            _append(CERTS, [rec])
                            got += 1
                        continue
                    rec = parse(a, menu, t, text)
                    if not rec:
                        continue
                    if menu in GROUP:
                        rec["group"] = GROUP[menu]
                    if menu in REVIEW_BOARDS and not rec["stage"]:
                        rec["stage"] = "합격"
                    if menu == EVAL_BOARD:
                        rec["stage"] = "평가요청"
                        rec["opinions"] = opinions(comments)
                    if fill:
                        try:
                            filled += bool(fill_llm(rec, t, text, _local_ask))
                        except FILL_ERRORS as e:           # 모델이 멈추거나 답이 깨져도 규칙 값은 저장한다
                            fill_fail += 1
                            print(f"  로컬 모델 채우기 실패 {a}: {type(e).__name__}", flush=True)
                    _append(SPECS, [rec])
                    got += 1
            finally:
                page.close()
                store.save_json(SEEN, sorted(seen))
                if read_n or healthy:              # 카페는 멀쩡한데 이 글만 안 된다 — 그때만 은퇴 횟수를 센다(3번이면 은퇴)
                    for a in set(failed_now) - set(outage):
                        fails[a] = fails.get(a, 0) + 1
                        if fails[a] >= 3:
                            seen.add(a)
                            print(f"  글 {a} 세 번 못 읽어 버림", flush=True)
                left = [x for x in todo if x[1] not in seen]   # 이번에 실패한 글은 맨 뒤로 — 앞자리를 막지 않게
                left = [x for x in left if x[1] not in failed_now] + [x for x in left if x[1] in failed_now]
                store.save_json(QUEUE, [[*x, fails.get(x[1], 0)] if x[1] in fails or x[1] in failed_now else list(x)
                                        for x in left])
                store.save_json(BACKFILL, cursor)
    left = sum(1 for x in todo if x[1] not in seen)
    print(f"독취사 스펙 {got}건 (확인 {read_n}건, 대기 {left}건, 제목으로 거름 {skipped}건, "
          f"로컬 모델 채움 {filled}건" + (f"·실패 {fill_fail}건" if fill_fail else "") + ("" if fill else " — Ollama 꺼짐") + ")",
          flush=True)
    return got


def suspect_intern(r: dict) -> bool:
    """양식 예시 줄 때문에 '인턴' 이 붙었을 수 있는 옛 기록 — 제목·직무에 인턴 근거가 없다(2026-12-17 전엔 253건 중 193건)."""
    role = (r.get("role") or "").split("★")[0]     # 한 줄로 뭉친 양식이 남긴 직무 찌꺼기('… ★ 인턴경험')는 근거가 아니다
    return (r.get("hire_type") == "인턴" and int(r["menu"]) != INTERN_BOARD
            and not re.search(r"인턴|채용연계", f"{r.get('title') or ''} {role}"))


def refill(gap: tuple[float, float] = (1.0, 2.0), weak: bool = False, intern: bool = False) -> int:
    """title 칸이 생기기 전에 모은 기록(weak: 채용 형태가 비었거나 추정·의심인 기록도)을 글 번호로 다시 읽어 갈아끼운다.
    한 번 다시 읽은 기록엔 refilled 를 달아 다음에 또 읽지 않는다. 도중에 멈춰도 고친 것까지는 파일에 남는다."""
    from playwright.sync_api import sync_playwright
    from .extract import _ollama_up
    with _locked() as ok:
        if not ok:
            raise SystemExit("독취사 회차가 돌고 있어요 — 끝난 뒤(또는 전체 수집을 멈춘 뒤) 다시 실행하세요")
        rows = [json.loads(ln) for ln in SPECS.read_text("utf-8").splitlines() if ln.strip()]
        todo = [i for i, r in enumerate(rows) if not r.get("refilled") and ("title" not in r or (weak and (
            r.get("hire_guess") or not r.get("hire_type") or suspect_intern(r))) or (intern and suspect_intern(r)))]
        done = 0
        fill = _ollama_up()
        _ensure_chrome()
        with sync_playwright() as pw:
            ctx = pw.chromium.connect_over_cdp(CDP).contexts[0]
            try:
                for k, i in enumerate(todo):
                    r = rows[i]
                    _pause(*gap)
                    try:
                        title, text, _ = api_article(ctx, r["article"])
                    except CafeApiError as e:              # 지운 글(404·410)은 표시하고 넘어간다, 일시 오류는 다음에 다시
                        page = ctx.new_page()
                        try:
                            if not _logged_in(page):
                                print("독취사 로그인 풀림 — 다시 로그인한 뒤 refill 을 다시 실행하세요", flush=True)
                                break
                        finally:
                            page.close()
                        if e.status in GONE:
                            rows[i]["refilled"] = date.today().isoformat()
                        continue
                    new = parse(r["article"], int(r["menu"]), title, text) if title else None
                    if new and fill:
                        try:
                            fill_llm(new, title, text, _local_ask)
                        except FILL_ERRORS as e:
                            print(f"  로컬 모델 채우기 실패 {r['article']}: {type(e).__name__}", flush=True)
                    if new:
                        new.update({k2: r[k2] for k2 in ("group", "opinions") if k2 in r})
                        menu = int(r["menu"])
                        if menu in REVIEW_BOARDS and not new["stage"]:
                            new["stage"] = "합격"
                        if menu == EVAL_BOARD:
                            new["stage"] = "평가요청"
                        rows[i] = new
                        done += 1
                    rows[i]["refilled"] = date.today().isoformat()
                    if k % 20 == 19:
                        _rewrite(SPECS, rows)
            finally:
                _rewrite(SPECS, rows)
    print(f"다시 매김 {done}/{len(todo)}건", flush=True)
    return done


def _to_db() -> None:
    """회차 끝마다 정본 DB(career_spec, 039)로 옮긴다 — 화면은 DB 에서 읽는다. 실패해도 수집은 계속한다."""
    try:
        from store.ingest.dokchi import sync
        print(f"  DB {sync()}", flush=True)
    except Exception as e:  # noqa: BLE001 — DB 가 내려가 있어도 회차는 끝난다
        print(f"  DB 적재 실패: {type(e).__name__}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "login", "loop", "all", "refill", "reclass"])
    ap.add_argument("--posts", type=int, default=15)
    ap.add_argument("--weak", action="store_true", help="refill: 채용 형태가 비었거나 추정인 기록도 다시 읽는다")
    ap.add_argument("--intern", action="store_true", help="refill: 양식 예시 때문에 '인턴'이 붙었을 수 있는 기록만 다시 읽는다")
    a = ap.parse_args()
    if a.cmd == "login":
        _ensure_chrome(visible=True, url="https://nid.naver.com/nidlogin.login?url=https%3A%2F%2Fcafe.naver.com%2Fdokchi")
        print("전용 크롬에서 네이버에 로그인하세요('로그인 상태 유지' 체크). 끝나면 창은 최소화해 두면 됩니다.")
        return
    if a.cmd == "refill":
        refill(weak=a.weak, intern=a.intern)
        return
    if a.cmd == "reclass":
        with _locked() as ok:
            if not ok:
                raise SystemExit("독취사 회차가 돌고 있어요 — 끝난 뒤 다시 실행하세요")
            rows = [reclass(json.loads(ln)) for ln in SPECS.read_text("utf-8").splitlines() if ln.strip()]
            _rewrite(SPECS, rows)
        print(f"분류 다시 {len(rows)}건", flush=True)
        return
    if a.cmd == "all":
        total = fails = 0
        while True:
            try:
                got = run(200, flips=60, gap=(2.0, 4.0))   # 1~2초에서 로그인이 풀렸다(2026-12-16, 약 1,100건 뒤)
                fails = 0
            except Exception as e:  # noqa: BLE001 — 크롬 연결이 잠깐 막히는 일이 있다(connect_over_cdp 시간 초과)
                fails += 1
                print(f"회차 실패 {fails}/3: {type(e).__name__}", flush=True)
                if fails >= 3:
                    print(f"끝 — 연속 실패 · 이번에 {total}건", flush=True)
                    notify(f"전체 수집이 연속 실패로 멈췄어요({type(e).__name__}) — var/careers/dokchi_all.log 확인")
                    return
                time.sleep(60)
                continue
            if got is None or got == -1:
                print(f"끝 — {'로그인 풀림' if got is None else '읽을 글 없음'} · 이번에 {total}건", flush=True)
                return
            total += got
            if got:
                _to_db()
            time.sleep(10)
    if a.cmd == "loop":
        while True:                                # 한 회차가 깨져도(로그인 풀림·크롬) 다음 회차는 돈다
            try:
                if run(a.posts):
                    _to_db()
            except Exception as e:  # noqa: BLE001
                print(f"독취사 회차 실패: {e}", flush=True)
            time.sleep(EVERY)
    run(a.posts)


if __name__ == "__main__":
    main()
