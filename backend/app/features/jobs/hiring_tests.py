"""공고 본문에서 채용 전형의 '테스트'를 찾는다 — 코딩테스트·과제·라이브 코딩·인적성 따위.

전형 정보는 따로 된 칸이 없다. 사이트마다 본문(full_jd) 끝의 '전형 절차' 문단에 적혀 있다
("서류 → 코딩테스트 → 1차 면접 …"). 그 글에서 테스트 단서를 찾아 공고 한 건에
`hiring_tests: [{kind, evidence}]` 로 싣는다. evidence 는 근거가 된 원문 한 토막이다 —
화면이 아이콘만 띄우지 않고 "어디에 그렇게 써 있었는지" 를 보여 줄 수 있게.

이 파일은 `mapping.row_to_job` 이 부른다. 그래서 API(목록·상세)와 파이프라인의 파일 내보내기,
빌더(회사 페이지)·통계 대시보드가 모두 같은 판정을 본다. fastapi·DB 를 import 하지 않는다.

오탐을 줄이는 방식: 낱말 자체가 전형인 것(코딩테스트·인적성검사·PT 면접)은 어디서 나와도 잡는다.
다른 뜻으로도 쓰이는 것(과제 — '국책 과제', 페어 프로그래밍 — 팀 문화, AI 면접 — 만드는 제품)은
가까이(같은 줄 앞뒤 80자)에 전형을 말하는 낱말(전형·절차·면접·서류·합격·→)이 있을 때만 잡는다.
"""
from __future__ import annotations

import re

_F = re.IGNORECASE

# 전형을 말하고 있다는 단서. 애매한 낱말은 이것과 가까이 있어야 인정한다.
_CONTEXT = re.compile(
    r"전형|절차|면접|인터뷰|서류|합격|채용\s*(과정|프로세스)|지원\s*과정|단계|"
    r"process|interview|stage|round|→|->|⇒|➔|➜|▶|>",
    _F,
)
_NEAR = 80

# (종류, 어디서나 잡는 식, 전형 단서가 가까이 있을 때만 잡는 식)
_RULES: list[tuple[str, re.Pattern | None, re.Pattern | None]] = [
    ("coding",
     # '라이브 코딩 테스트' 는 아래 live 가 잡는다 — 같은 말을 두 아이콘으로 띄우지 않는다.
     re.compile(r"(?<!라이브)(?<!라이브\s)(?<!live)(?<!live\s)코딩\s*테스트|코테(?![가-힣])|알고리즘\s*(테스트|시험|평가|문제\s*풀이)|"
                r"온라인\s*코딩|코딩\s*(역량\s*)?(시험|평가|진단)|"
                r"프로그래머스\s*(코딩|테스트|기반|를\s*통한)|"
                r"(?<!live)(?<!live\s)coding\s*(test|challenge|assessment|interview)|algorithm(ic)?\s*(test|assessment)|"
                r"online\s*(coding\s*)?assessment|hacker\s*rank|codility|codesignal", _F),
     re.compile(r"온라인\s*테스트|online\s*test|기술\s*(테스트|시험)", _F)),
    ("assignment",
     re.compile(r"과제\s*(전형|테스트)|사전\s*과제|채용\s*과제|take[\s-]?home|home\s*assignment|"
                r"(coding|technical|design)\s*(assignment|exercise)", _F),
     re.compile(r"(실무|기술|개발|코딩)\s*과제|과제\s*(제출|수행|발표|면접)|assignment|work\s*sample", _F)),
    # '라이브 코딩' 은 교육 회사 제품 설명에도 나온다("라이브 코딩 실습 세션") — 전형 단서가 있어야 한다.
    ("live",
     re.compile(r"라이브\s*코딩\s*(테스트|면접|인터뷰|전형)|live\s*coding\s*(test|interview)", _F),
     re.compile(r"라이브\s*코딩|\blive\s*coding\b|페어\s*(프로그래밍|코딩)|\bpair\s*(programming|coding)\b|"
                r"화이트\s*보드|\bwhiteboard\b|화상\s*코딩|실시간\s*코딩", _F)),
    ("aptitude",
     re.compile(r"인적성|적성\s*검사|인성\s*검사|직무\s*적성|역량\s*검사|역검(?![가-힣])|"
                r"잡다\s*(AI|검사|역량)|GSAT|SKCT|HMAT|CJAT|LG\s*Way\s*Fit|NCS\s*(기반|필기|직업)?", _F),
     re.compile(r"AI\s*(면접|인터뷰)|인성\s*(평가|테스트)|personality\s*test|aptitude", _F)),
    ("written",
     # '직무 역량 평가에 따라 정규직 전환' 은 시험이 아니다 — 평가는 넣지 않는다.
     re.compile(r"필기\s*(시험|전형|테스트|평가)|전공\s*(시험|필기)|직무\s*(테스트|시험)|"
                r"직무\s*역량\s*(테스트|시험)", _F),
     re.compile(r"(기술|실무)\s*(필기|시험)|written\s*(test|exam)", _F)),
    ("presentation",
     # 영어 'presentation' 은 업무 설명("reports and presentations")에 흔해서 면접이라고 적힌 것만.
     re.compile(r"PT\s*면접|발표\s*면접|프레젠테이션\s*면접|\bpresentation\s*(interview|round)\b", _F),
     re.compile(r"(포트폴리오|과제|사례)\s*발표|프레젠테이션", _F)),
    ("english",
     re.compile(r"영어\s*(면접|인터뷰|테스트|시험|회화\s*(테스트|평가)|(oral|speaking)\s*(test|테스트|면접|인터뷰))|영어\s*역량\s*평가|"
                r"\benglish\s*(interview|test|assessment)\b", _F),
     re.compile(r"(외국어|어학)\s*(면접|테스트|평가)", _F)),
    # '체험형 인턴' 은 정규직과 이어지지 않는 근무 형태라 테스트가 아니다. 근무해 보고 뽑는 것만 잡는다 —
    # 체험 근무·트라이얼, 그리고 인턴으로 일한 뒤 평가해 정규직으로 전환하는 전형.
    ("trial",
     re.compile(r"체험\s*(근무|전형)|원데이\s*(인턴|근무)|\bwork\s*trials?\b|\btrial\s*(day|week)s?\b|"
                r"(채용\s*)?전환형\s*인턴|인턴\s*(근무\s*)?(후|기간\s*(후|중))\s*(정규직\s*)?(전환|평가)", _F),
     None),
]

KINDS = [k for k, _, _ in _RULES]


def _snippet(text: str, start: int, end: int, pad: int = 36) -> str:
    a = max(0, start - pad)
    b = min(len(text), end + pad)
    s = " ".join(text[a:b].split())
    return ("…" if a > 0 else "") + s + ("…" if b < len(text) else "")


def _has_context(text: str, start: int, end: int) -> bool:
    # 같은 줄 안에서만 본다 — 다른 문단의 '면접' 이 끌려오지 않게.
    ls = text.rfind("\n", 0, start) + 1
    le = text.find("\n", end)
    le = len(text) if le < 0 else le
    a = max(ls, start - _NEAR)
    b = min(le, end + _NEAR)
    window = text[a:start] + " " + text[end:b]
    if _CONTEXT.search(window):
        return True
    # 전형 절차 문단 안의 한 줄('■ 전형 절차' 아래 '- 과제 제출') — 바로 위 몇 줄에 단서가 있으면 인정.
    above = text[max(0, ls - 160):ls]
    return bool(re.search(r"전형|절차|채용\s*(과정|프로세스)|process|interview", above, _F))


# "직무에 따라 코딩테스트·사전과제가 추가될 수 있습니다" — 있다는 게 아니라 있을 수 있다는 안내다.
# 회사 공통 문구라 기획·디자인 공고에도 붙는다. 화면이 '있음' 과 갈라 보여 주도록 표시해 둔다.
_MAYBE = re.compile(
    r"수\s*(도\s*)?있|필요\s*(시|한\s*경우|에\s*따라)|경우에\s*따라|(포지션|직무|직군|전형|상황|이력|결과)에\s*따라|"
    r"일부\s*(포지션|직무|직군)|추가될|추가\s*진행|생략|선택적|optional|\bmay\b|\bmight\b|if\s+(needed|required)",
    _F,
)
_SENT_END = re.compile(r"[.。!?\n]|다\s")


def _sentence(text: str, start: int, end: int) -> str:
    """찾은 자리가 든 문장 — 앞뒤로 문장 끝(마침표·줄바꿈·'~다 ')까지, 길어도 120자."""
    a = start
    while a > 0 and start - a < 120 and not _SENT_END.match(text, a - 1):
        a -= 1
    m = _SENT_END.search(text, end)
    b = min(m.end() if m else len(text), end + 120)
    return text[a:b]


def _hits(text: str, strong: re.Pattern | None, weak: re.Pattern | None):
    if strong:
        yield from strong.finditer(text)
    if weak:
        for m in weak.finditer(text):
            if _has_context(text, m.start(), m.end()):
                yield m


def detect(text: str | None) -> list[dict]:
    """[{kind, evidence, maybe?}] — 종류마다 근거 하나. '있다' 고 적힌 근거를 '있을 수 있다' 보다
    먼저 고르고, 있을 수 있다는 것뿐이면 maybe: True 를 단다. 없으면 []."""
    if not text:
        return []
    out: list[dict] = []
    for kind, strong, weak in _RULES:
        first_maybe = None
        for m in _hits(text, strong, weak):
            if not _MAYBE.search(_sentence(text, m.start(), m.end())):
                out.append({"kind": kind, "evidence": _snippet(text, m.start(), m.end())})
                break
            if first_maybe is None:
                first_maybe = m
        else:
            if first_maybe is not None:
                m = first_maybe
                out.append({"kind": kind, "evidence": _snippet(text, m.start(), m.end()), "maybe": True})
    return out


def _job_text(job: dict) -> str:
    return job.get("full_jd") or "\n".join(
        job.get(k) or "" for k in ("main_tasks", "qualifications", "preferences", "benefits"))


def detect_job(job: dict) -> list[dict]:
    """공고 한 건(뷰어 Job 모양 또는 v_job 행). 본문이 비면 나눠진 칸들을 이어 본다."""
    return detect(_job_text(job))


# ── 전형 단계 ────────────────────────────────────────────────────────────
# 상세 화면은 테스트만 따로 띄우지 않고 공고가 적은 전형 순서("서류 → 코딩테스트 → 1차 면접 → …")를
# 단계로 그린다. 공고들이 쓰는 모양은 둘이다:
#   한 줄에 화살표로 잇기 — '서류전형 > 코딩테스트 > 면접', '서류 → 과제 ➝ 인터뷰', '>>', '＞', '-'
#   머리말 아래 글머리표 — '■ 전형 절차' 다음 줄들이 '- 서류 전형', '1. 코딩테스트' …

_ARROW = r"(?:\s*(?:→|->|>>|>|＞|➔|➜|➝|⇒|▶|►|›|〉)\s*)"
_STEP_WORD = re.compile(
    r"서류|면접|인터뷰|interview|합격|입사|처우|협의|테스트|test|과제|검사|전형|평판|레퍼런스|"
    r"코테|코딩|발표|채용\s*검진|검진|offer|screen|onsite|call", _F)
# 첫 칸 앞의 머리말('채용 절차는 ', '전형 안내 ', 'Recruiting Process '). '서류전형' 의 '전형' 을
# 머리말로 보고 지우지 않게, 절차·과정 같은 낱말 뒤에 띄어쓰기·쌍점이 오고 그 뒤에 글이 남을 때만.
_LABEL = re.compile(r"^.*?(?:절차|과정|프로세스|process|여정|안내|방식|채용\s*전형)(?:은|는)?\s*[:：]?\s+(?=\S)", _F)
_BULLET = re.compile(r"^\s*(?:[-•ㆍ·*▪◦○●✔✓]|\d{1,2}\s*[.)]|[①-⑳]|STEP\s*\d+\.?|\d+\s*차\s*[:.])\s*", _F)
_HEAD = re.compile(r"(전형|채용)\s*(절차|과정|프로세스|안내|방법)|합류\s*여정|recruiting\s*process|"
                   r"(interview|hiring)\s*process|영입\s*프로세스", _F)


def _clean_step(s: str) -> str:
    s = _BULLET.sub("", s.strip())
    s = re.sub(r"^\d+\s*[.)]\s*", "", s)
    # 끝에 붙은 다음 문단 머리('ㆍ면접일정은…', '※ …')는 자른다.
    s = re.split(r"\s*[ㆍ•※*■□]\s*|\s{2,}", s)[0]
    s = re.sub(r"\([^)]*$", "", s)                     # 닫히지 않은 괄호('인터뷰 프로세스(') 꼬리
    s = re.sub(r"^(채용|전형)\s*(절차|과정|프로세스)\s*", "", s.strip())   # 붙어 버린 머리말('전형절차서류 검토')
    s = re.sub(r"^[^\w(\[]+", "", s)                   # 앞에 남은 기호('⎸서류 전형')
    return " ".join(s.split()).strip(" -·:：,")


def _kinds_in(step: str) -> list[str]:
    out = []
    for kind, strong, weak in _RULES:
        if (strong and strong.search(step)) or (weak and weak.search(step)):
            out.append(kind)
    return out


# ── 전형 단계의 갈래(준비 팁의 열쇠) ─────────────────────────────────────
# 테스트 여덟 가지에 더해, 처음 보면 당황하는 면접 갈래들. 단계 이름 한 칸('2차 컬처핏 인터뷰')이나
# 취업후기의 전형 칸('문화적합성 면접')처럼 **짧은 글**에 쓴다 — 본문 전체에 걸면 오탐이 많다.
# 준비 팁 원고는 jd-viewer/public/prep/stages.json 이고 열쇠가 이것과 같아야 한다(테스트가 대조한다).
STAGES: list[tuple[str, re.Pattern]] = [
    ("coding", re.compile(r"(?<!라이브)(?<!라이브\s)코딩\s*테스트|코테|알고리즘|프로그래머스|백준|hacker\s*rank|codility|"
                          r"(?<!live\s)coding\s*test|(?-i:\bCT\b)|SW\s*역량\s*테스트|온라인\s*테스트", _F)),
    ("live", re.compile(r"라이브\s*코딩|live\s*coding|페어\s*(프로그래밍|코딩)|pair\s*programming|화이트\s*보드|whiteboard|"
                        r"손\s*코딩|실시간\s*코딩|화상\s*코딩", _F)),
    ("assignment", re.compile(r"과제|take[\s-]?home|assignment|미션", _F)),
    ("aptitude", re.compile(r"인적성|인성\s*검사|적성\s*(검사|진단)|GSAT|SKCT|SKST|LG\s*Way\s*Fit|HMAT|CJAT|역량\s*검사|역검|"
                            r"AI\s*(면접|인터뷰|역량)|잡다|fit\s*test|조직\s*적합도\s*검사", _F)),
    ("written", re.compile(r"필기|전공\s*시험|NCS|직무\s*(테스트|시험)|written\s*test", _F)),
    # '합격 발표'·'결과 발표' 는 알림이지 발표 면접이 아니다.
    ("presentation", re.compile(r"(?-i:\bPT(?![a-z]))|(?<!합격)(?<!합격\s)(?<!결과)(?<!결과\s)(?<!자\s)(?<!자)발표|"
                                r"프레젠테이션|presentation", _F)),
    ("english", re.compile(r"영어|english", _F)),
    ("culture", re.compile(r"컬[처쳐]\s*핏|culture|문화\s*적합|인성\s*(면접|인터뷰)|가치관|핏\s*인터뷰", _F)),
    ("screen", re.compile(r"전화|폰\s*스크리닝|phone|스크리닝|screening|리크루터|recruiter|HR\s*(면접|인터뷰|콜)|커피\s*챗|"
                          r"coffee\s*chat|사전\s*인터뷰|캐주얼", _F)),
    ("tech", re.compile(r"기술\s*(면접|인터뷰|QA)|직무\s*(면접|인터뷰)|실무\s*(진\s*)?(면접|인터뷰)|technical|tech\s*interview|"
                        r"CS\s*면접|팀\s*(면접|인터뷰)|1차\s*(면접|인터뷰)", _F)),
    ("exec", re.compile(r"임원|대표\s*(면접|인터뷰)|CEO|CTO|최종\s*(면접|인터뷰)|경영진|executive", _F)),
    ("reference", re.compile(r"레퍼런스|평판|reference", _F)),
    ("offer", re.compile(r"처우|연봉\s*협상|오퍼|offer", _F)),
    ("trial", re.compile(r"체험\s*(근무|전형)|전환형\s*인턴|인턴\s*(근무|기간)|트라이얼|work\s*trial|trial", _F)),
]
STAGE_KEYS = [k for k, _ in STAGES]


def stages_in(text: str | None) -> list[str]:
    """짧은 글(전형 단계 한 칸·후기의 전형 칸) → 걸리는 갈래들. 순서는 STAGES 순서."""
    if not text:
        return []
    return [k for k, rx in STAGES if rx.search(text)]


def _as_steps(items: list[str]) -> list[dict] | None:
    # 글자가 두 자도 안 되는 칸('6')은 다음 문장 조각이다.
    steps = [s for s in (_clean_step(i) for i in items)
             if s and len(s) <= 45 and len(re.findall(r"[가-힣A-Za-z]", s)) >= 2]
    if len(steps) < 3 or sum(1 for s in steps if _STEP_WORD.search(s)) < 2:
        return None
    out = []
    for s in steps[:9]:
        # tests: 시험 종류(목록·요약 줄), stages: 준비 팁을 붙일 갈래(면접 갈래 포함).
        step = {"name": s, "tests": _kinds_in(s), "stages": stages_in(s)}
        # '과제 전형 (필요할 경우)', '레퍼런스 체크(필요시)' — 모두가 거치는 단계는 아니다.
        if re.search(r"필요\s*(시|할|한|에)|선택|optional|일부|해당\s*(직군|자)|직무에\s*따라|생략", s, _F):
            step["optional"] = True
        out.append(step)
    return out


def process_steps(text: str | None) -> list[dict] | None:
    """[{name, tests}] — 공고가 적은 전형 순서. 못 찾으면 None. 단계가 가장 그럴듯한 줄 하나를 고른다."""
    if not text:
        return None
    best: list[dict] | None = None

    def score(steps: list[dict]) -> int:
        return sum(1 for s in steps if _STEP_WORD.search(s["name"])) * 10 + len(steps)

    for line in text.split("\n"):
        items = re.split(_ARROW, line)
        if len(items) < 3:
            continue
        # 한 줄로 뭉개진 본문이 많다 — 첫 칸에는 앞 문장이, 끝 칸에는 뒤 문단이 딸려 온다.
        # 첫 칸: 마지막 문장 경계·쌍점 뒤만('… 접수방법 : 홈페이지 지원 전형절차 : 서류전형' → '서류전형').
        head = re.split(r"[.。!?]\s|다\s|[ㆍ•※■□]|[:：]", items[0])[-1]
        head = _LABEL.sub("", head)
        items[0] = re.sub(r"^(은|는|이|가)\s+", "", head.strip())
        # 끝 칸: 다음 문단 머리 앞까지('최종합격 ㆍ면접일정은 추후 통보' → '최종합격',
        # '최종 합격으로 진행되며, …' → '최종 합격').
        tail = re.split(r"[ㆍ•※*■□]|\s{2,}|[.。]\s|다\s|\s[-–]\s|,|(?:으로|로|순으로)\s*진행", items[-1])[0]
        items[-1] = tail
        steps = _as_steps(items)
        if steps and (best is None or score(steps) > score(best)):
            best = steps

    if best is None:
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if not _HEAD.search(line) or len(line.strip()) > 30:
                continue
            items = []
            for nxt in lines[i + 1:i + 12]:
                if not nxt.strip():
                    if items:
                        break
                    continue
                if not _BULLET.match(nxt):
                    break
                items.append(nxt)
            steps = _as_steps(items)
            if steps and (best is None or score(steps) > score(best)):
                best = steps
    return best


def process_job(job: dict) -> list[dict] | None:
    return process_steps(_job_text(job))
