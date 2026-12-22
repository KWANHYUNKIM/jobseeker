"""크롤러와 이력서 점검이 함께 쓰는 공고 머리말·줄 판정. DB·모델 의존성 없음."""
from __future__ import annotations

import re
from html import unescape

_REQ = (
    r"자격\s*(?:요건|조건|기준|사항)|(?:지원|응시|참가)\s*자격|지원\s*대상|"
    r"필수(?:\s*(?:요건|자격|사항|기준|역량|조건|기술|경험))?|(?:필요|요구)\s*(?:역량|기술|경험|사항|조건)|"
    r"(?:저희는\s*)?이런\s*분(?:들)?(?:을|과|께)?\s*(?:찾아요|찾습니다|찾고\s*있어요|원해요|기다려요|"
    r"함께\s*(?:일\s*)?하고\s*싶어요|적합합니다|모십니다)|"
    r"(?:(?:minimum|basic|required|essential)\s+)?(?:requirements?|qualifications?|skills?)|"
    r"required|non[\s-]*negotiables?|must[\s-]*haves?|what\s+you(?:['’]ll)?\s+(?:need|bring)|who\s+you\s+are"
)
_PREF = (
    r"(?:공통\s*)?우대(?:\s*(?:사항|조건|요건|역량|자격|기술))?|선호\s*(?:자격\s*요건|조건)|"
    r"(?:이런\s*)?(?:분이면|(?:경험|역량)이?\s*(?:있다면|있으면))\s*(?:더(?:욱)?\s*)?좋(?:아요|습니다|겠어요)|"
    r"preferred(?:\s+(?:qualifications?|skills?|requirements?))?|nice[\s-]*to[\s-]*haves?|bonus\s+points?"
)
_HEADING = re.compile(rf"(?P<qualifications>{_REQ})|(?P<preferences>{_PREF})", re.I)
_OTHER = re.compile(
    r"(?:주요|담당|수행)\s*업무|업무\s*내용|근무\s*(?:조건|환경|지|지역|장소|시간|형태)|"
    r"(?:채용|전형|합류|영입)\s*(?:절차|과정|프로세스|여정|일정)|(?:지원|접수)\s*(?:방법|기간|절차|안내|서류)|"
    r"(?:필수\s*)?제출\s*(?:서류|사항)|유의\s*사항|복리\s*후생|복지(?:\s*및\s*혜택)?|혜택(?:\s*및\s*복지)?|"
    r"(?:회사|팀|기업)\s*소개|이렇게\s*일을?\s*(?:합니다|해요)|이런\s*(?:일|경험)을?\s*(?:할 수 있습니다|하게 됩니다|해요)|"
    r"benefits|perks|responsibilities|how to apply|why (?:join|work with) us|what we offer|"
    r"(?:interview|hiring|application) process|about us|compensation(?: and benefits)?", re.I,
)
_SUBTITLE = re.compile(r"(?:핵심|기본|공통)\s*역량|(?:기술\s*)?skill\s*set|모집\s*(?:부문|분야|직무|인원)|채용\s*인원", re.I)
_META = re.compile(
    r"^(?:근무\s*(?:지|지역|장소|조직|형태|조건|시간|일시|요일)|(?:채용|고용)\s*형태|수행\s*장소|"
    r"프로젝트\s*명|기\s*간|접수\s*(?:방법|기간)|지원\s*방법|채용\s*절차|전형\s*절차|복리\s*후생|"
    r"급여|연봉|처우|문의(?:처)?|모집\s*인원|location|salary|employment type)\s*[:：]|"
    r"^(?:직전|희망|현재)\s*연봉.*(?:기재|제출|작성)|^originally posted (?:on|at)\b|"
    r"^(?:서류\s*전형|서류\s*심사|서류\s*접수).*(?:면접|인터뷰|합격)|^(?:채용\s*시\s*마감|조기\s*마감)$",
    re.I,
)
_COUNT = r"(?:\d+|[○◯ㅇO]+|약간)\s*명"
_STAFF = re.compile(rf"(?:\(?\s*{_COUNT}\s*\)?|.{{0,45}}(?:개발자|엔지니어|프로그래머|디자이너|기획자)"
                    rf"(?:\s*(?:계약직|정규직|모집|채용|경력|신입|\(\s*(?:{_COUNT}|경력|신입)\s*\)))*)")
_UNRESTRICTED = re.compile(r"(?:학력|전공|성별|연령|나이)\s*[:：]?\s*(?:무관|제한\s*없음)\s*(?:\((.+)\))?\.?")
# 머리말과 값이 한 줄에 있는 경우. '(React preferred)' 등 본문의 괄호는 건드리지 않는다.
_INLINE = re.compile(
    rf"[\[【]\s*({_REQ}|{_PREF})\s*[\]】]|(?<!\w)({_REQ}|{_PREF})\s*[:：]|"
    r"(우\s*대\s*(?:사\s*항|조건|요건))\s*(?:으로는|은|는)\s+|"
    r"(?<!\w)(자격\s*(?:요건|조건)|지원\s*자격|필수\s*(?:사항|요건)|우대\s*(?:사항|조건|요건))"
    r"(?=\s+(?!(?:및|참고|확인|미충족|중|등|안내|증빙)\b)\S)", re.I,
)
_TABLE_END = re.compile(
    r"((?:전공자|소지자|가능자|경험자|보유자|면제자|졸업자|하신 분|있는 분|우대)(?:\([^()]*\))?)"
    r"\s+(?!(?:및|또는|혹은|우대|선호|필수|한정|중|이상|등|포함|에\s*한함)\b)(?=[가-힣A-Za-z])"
)
_TABLE_START = re.compile(r"^\s*(?:자격\s*(?:요건|조건)|지원\s*자격|필수\s*(?:사항|요건))\s+.+\s우대\s*(?:사항|조건|요건)\s+\S")
_CLAIM = re.compile(r"경험|경력|가능|능력|기술|역량|학력|전공|숙련|필수|우대|[0-9]\s*년|자격|보유|이상|이해|\s분$")
_DECOR = re.compile(r"^[\W_ㆍ]+|[\W_ㆍ]+$")
_NUMBER = re.compile(r"^(?:\(\d{1,2}\)|\d{1,2}[.)]|[①-⑳])\s*")
_OPTIONAL = (r"not\s+(?:required|mandatory|(?:a\s+)?(?:hard\s+)?requirement|(?:a\s+)?must)|"
             r"필수(?:\s*(?:사항|요건))?(?:는|가|이|은)?\s*아[니닙님닌]")
_PREF_HINT = re.compile(
    r"\b(?:preferred|desirable|optional|highly appreciated|nice[\s-]*to[\s-]*have|good to have|"
    r"(?:a|an|is|are)\s+(?:(?:big|strong|major|huge|added|definite)\s+)?(?:plus|advantage|bonus)|bonus points?)\b|"
    r"우대|가산점|선호(?:합니다|함|한다|하는|해요)?[.!]?$|(?:있으면|있다면|이면)\s*더(?:욱)?\s*좋|있으면\s*좋|환영", re.I)
_OPTIONAL_HINT = re.compile(_OPTIONAL, re.I)
_PREF_TAG = re.compile(rf"[(（]\s*(?:{_OPTIONAL}|우대\s*(?:사항|조건|요건)?|선호|preferred|optional|nice[- ]to[- ]have|a plus)\s*[)）]", re.I)
_PAREN = re.compile(r"[(（][^()（）]*[)）]")
_MUST_HINT = re.compile(r"\bmandatory\b|\bmust\b|\brequired\b|필수", re.I)
_MUST_LINE = re.compile(r"^(?:mandatory\b|must\b|required\b|필수\s)|(?:\bmandatory|\brequired|필수(?:입니다|임)?)\s*[.!]?$", re.I)
_BREAK = re.compile(r"<\s*/?\s*(?:br|p|li|div|ul|ol|tr|h[1-6])\b[^>]*>", re.I)
_TAG = re.compile(r"</?(?:span|strong|em|b|i|a|font)\b[^>]*>", re.I)


def clean_text(text: str) -> str:
    text = unescape(text or "").translate({0x200B: None, 0xFEFF: None, 0xAD: None, 0xA0: 32})
    return _TAG.sub("", _BREAK.sub("\n", text)) if "<" in text else text


def heading(line: str) -> str | None:
    """본문 중간의 '우대'·'자격증'이 아니라 줄 전체가 머리말일 때만 칸을 바꾼다."""
    if len(line) <= 80:
        title = _NUMBER.sub("", line.strip())
        # '필수 요건 (Must-have)'처럼 병기된 표제의 번역을 첫 요건으로 읽지 않는다.
        if "(" in title and title.index("(") > 0:
            plain, _, alias = title.partition("(")
            if _HEADING.fullmatch(_DECOR.sub("", alias)):
                title = plain
        m = _HEADING.fullmatch(_DECOR.sub("", title))
        if m:
            return m.lastgroup
    return None


def candidate_text(text: str) -> str:
    """표의 메타 정보는 빼되, '경력 5년 개발자 2명'처럼 조건이 섞인 행은 버리지 않는다."""
    if _META.search(text):
        return ""
    if _STAFF.fullmatch(text) and not re.search(
        r"경험|이상|\d+\s*년|가능|보유|능숙|우대|필수|이해|역량|신입\s*개발자|(?:하는|있는|갖춘|가진|아는|려는)\s", text
    ):
        return ""
    if m := _UNRESTRICTED.fullmatch(text):
        # 제한이 없는 항목에도 괄호 안에 실제 우대 조건이 붙기도 한다.
        detail = m[1] or ""
        return detail if _PREF_HINT.search(detail) else ""
    return text


def section_lines(text: str, *, fields_only: bool = False):
    """(바꿀 칸 또는 None, 원문 줄). 머리말과 본문을 따로 보내 값이 버려지지 않게 한다."""
    lines = clean_text(text).splitlines()
    # 표 전체가 한 칸에 들어온 경우, 첫 자격·우대 표 앞의 직무 소개를 제외한다.
    # 앞에 별도 글머리표나 요건이 하나라도 있으면 그대로 읽는다.
    if fields_only and text and "우대" in text:
        for i, line in enumerate(lines):
            if _TABLE_START.match(line):
                lines = lines[i:]
                break
            if _CLAIM.search(line) or re.match(r"\s*[-•·ㆍ*▪●○①\d]", line):
                break
    for line in lines:
        key = heading(line)
        if key:
            yield key, ""
            continue
        if fields_only and len(line) <= 80:
            title = _DECOR.sub("", _NUMBER.sub("", line.strip()))
            if _OTHER.fullmatch(title):
                yield "other", ""
                continue
            if _SUBTITLE.fullmatch(title):
                continue
        markers = list(_INLINE.finditer(line))
        # 표에서 자격·우대 머리말 모두 한 줄로 눌린 경우에만 종결어 뒤 공백도 경계로 본다.
        table = len(markers) > 1 and all(m[4] for m in markers)
        if table:
            line = re.sub(r"\s+[0○ㅇO]+\s*명\s*$", "", line)
        start = 0
        for m in markers:
            prefix = line[start:m.start()]
            if prefix.count("(") > prefix.count(")"):
                continue
            body = _DECOR.sub("", _NUMBER.sub("", prefix.strip()))
            if m[4] and body and not table and not re.search(r"(?:경험|이상|보유|필수|우대|분|자|가능|이해|역량)$", body):
                continue
            if body:
                yield from _table_rows(prefix.rstrip(), table)
            yield heading(m[1] or m[2] or m[3] or m[4]), ""
            start = m.end()
        if not start or line[start:].strip():
            yield from _table_rows(line[start:].lstrip() if start else line, table)


def _table_rows(text: str, table: bool):
    if not table:
        yield None, text
        return
    for row in _TABLE_END.sub(r"\1\n", text).splitlines():
        yield None, row


def line_kind(kind: str, text: str) -> str:
    """한 줄만의 명시적 우대·필수는 다음 줄로 이어지지 않는다. 괄호 속 선호 기술은 예외."""
    # '(우대사항)'은 줄 전체를 꾸미지만 '(PostgreSQL preferred)'는 괄호 속 선택지만 꾸민다.
    outer = _PAREN.sub("", text).strip()
    if _OPTIONAL_HINT.search(outer):
        return "preferred"
    if (_PREF_HINT.search(outer) or _PREF_TAG.search(text)) and not _MUST_HINT.search(outer):
        return "preferred"
    if kind == "preferred" and (_MUST_LINE.search(outer.strip()) or re.search(r"\((?:필수|required)\)", text, re.I)):
        return "required"
    return kind
