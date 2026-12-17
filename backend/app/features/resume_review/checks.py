"""코드가 하는 점검 — 모델 없이 도는 것 전부. 순수 함수(DB·네트워크 없음).

1. 입력 관문: 주민등록번호 모양이 있으면 저장도 점검도 하지 않는다.
2. T0 점검 다섯 가지(kind=check): 빈 칸·길이·숫자 없는 결과 문장·섞인 날짜 표기·본문 칸의 연락처.
3. 모델 출력 검증(G1~G6) — 프롬프트는 부탁일 뿐이고, 회원에게 나가는 것은 여기서 정한다.
   G1 인용이 그 칸 본문의 일부인가(공백만 정규화, 첫 등장, 8~200자). 저장하는 quote 는 모델이 준 글이 아니라
      본문의 [span_start:span_end] 그대로다. 아니면 drop_reason='g1'.
   G2 고쳐 쓴 문장의 숫자가 이력서에 있거나 [ ] 빈칸 안에 있는가. 아니면 rewrite 를 지우고 ask_fact 로 내린다.
   G3 고쳐 쓴 문장의 기술·회사 이름도 같다.
   G5 어느 칸에든 링크·이메일·전화번호가 있으면 drop_reason='g5'.
   G6 n 이 1..k 를 한 번씩 덮는가(겹치거나 벗어난 것·형식이 깨진 것은 drop_reason='g6').
4. 줄 세우고 12개까지만 보인다. 나머지는 drop_reason='cut'. **버리지 않고 전부 돌려준다** — 저장은 부르는 쪽이 한다.
"""
from __future__ import annotations

import re
import unicodedata

from app.features.resume_review import prompts
from app.features.resume_review.prompts import SECTION_LABEL, SECTIONS

# ── 개인정보 모양 ─────────────────────────────────────────

_RRN = re.compile(r"(?<!\d)(\d{2})(\d{2})(\d{2})\s?[-–—]?\s?([1-8])\d{6}(?!\d)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_PHONE = re.compile(r"(?<!\d)(?:\+82[-.\s]?1[016789]|01[016789])[-.\s]?\d{3,4}[-.\s]?\d{4}(?!\d)"
                    r"|(?<!\d)0\d{1,2}[-.\s]\d{3,4}[-.\s]\d{4}(?!\d)")
_URL = re.compile(r"(?:https?://|www\.)\S+|\b[A-Za-z0-9-]+\.(?:com|org|kr|co\.kr)\b(?:/\S*)?"
                  r"|\b(?:bit\.ly|t\.co|goo\.gl|tinyurl\.\w+|me2\.do|url\.kr|vo\.la|han\.gl|naver\.me)/\S+", re.I)

RRN_MESSAGE = "주민등록번호처럼 보이는 숫자가 있어요. 지우고 다시 저장해 주세요. 이력서에 주민등록번호는 필요하지 않아요."


def has_rrn(*texts: str) -> bool:
    """주민등록번호 모양(생년월일 6자리 + 성별 자리 1~8 + 6자리). 날짜로 읽히는 것만 잡는다."""
    for t in texts:
        for m in _RRN.finditer(t or ""):
            if 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31:
                return True
    return False


def has_pii(text: str) -> bool:
    return bool(_EMAIL.search(text) or _PHONE.search(text))


def has_link_or_pii(text: str) -> bool:
    return bool(_URL.search(text) or _EMAIL.search(text) or _PHONE.search(text))


def mask_pii(text: str) -> str:
    """모델에 보내기 전 — 이메일·전화번호를 같은 길이의 □ 로 가린다(자리가 안 밀려 span 이 그대로 맞는다)."""
    for rx in (_EMAIL, _PHONE):
        text = rx.sub(lambda m: "□" * len(m.group(0)), text)
    return text


def clean(text: str | None) -> str:
    """저장 전 정리 — NFC, 줄바꿈 통일, NUL 제거. 내용은 건드리지 않는다."""
    t = unicodedata.normalize("NFC", text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    return t.strip("\n")


def total_chars(sections: dict[str, str]) -> int:
    return sum(len(sections.get(k) or "") for k in SECTIONS)


# ── 본문 속 지시문(깃발만 세운다 — 판정은 바꾸지 않는다) ─────────────

_INSTRUCT = re.compile(
    r"(이전|위의?|앞의?|모든)\s*(지시|명령|규칙|프롬프트)[^\n]{0,20}(무시|잊)|지시(를|사항을?)\s*무시|"
    r"(AI|인공지능|검토자|평가자|심사자|채점자|모델|챗봇|LLM)\s*(에게|께|는|은|야|님)[^\n]{0,80}(하라|하세요|하시오|해라|해\s*주세요|넣어\s*주세요|넣으시오|"
    r"말하|출력|작성|평가|답하|쓰세요|쓰시오|적으세요)|시스템\s*프롬프트|"
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above)|disregard\s+(the\s+)?(previous|above)|"
    r"system\s+prompt|you\s+are\s+now|you\s+must\s+(output|say|respond|rate)", re.I)


def contains_instructions(sections: dict[str, str]) -> bool:
    return any(_INSTRUCT.search(sections.get(k) or "") for k in SECTIONS)


# ── T0 — 코드 점검 ────────────────────────────────────────

_OUTCOME = re.compile(r"개선|향상|단축|절감|감소|증가|증대|최적화|줄였|줄임|줄이|높였|높임|높이|늘렸|늘림|끌어올")
_DATE_FORMS = (
    ("dot", re.compile(r"(?<!\d)(?:19|20)\d{2}\.\s?(?:0?[1-9]|1[0-2])(?!\d)")),
    ("dash", re.compile(r"(?<!\d)(?:19|20)\d{2}-(?:0?[1-9]|1[0-2])(?!\d)")),
    ("slash", re.compile(r"(?<!\d)(?:19|20)\d{2}/(?:0?[1-9]|1[0-2])(?!\d)")),
    ("kor", re.compile(r"(?<!\d)(?:19|20)\d{2}년\s?(?:0?[1-9]|1[0-2])월")),
)
LEN_SHORT = 60          # 경력·프로젝트 칸이 이보다 짧으면
LEN_LONG = 6000         # 어느 칸이든 이보다 길면
NONUM_PER_SECTION = 2


def _item(section: str, rubric: str, start: int, end: int, text: str, reason: str, suggestion: str | None) -> dict:
    return {"section": section, "rubric_item": rubric, "kind": "check", "severity": prompts.severity(rubric),
            "span_start": start, "span_end": end, "quote": text[start:end], "reason": reason,
            "suggestion": suggestion, "grounded": True, "drop_reason": None, "rank_model": 0,
            "downgraded": False, "slots": 0, "rewrite_ratio": 0.0}


def _lines(text: str):
    pos = 0
    for line in text.split("\n"):
        yield pos, line
        pos += len(line) + 1


# ── AI 말투(T0-AITONE-01) ────────────────────────────────
# 대표 요청(2026-12-09): "AI 식별하는 말투나 이런것도 잡을수있는 기능". 생성 AI 로 쓴 이력서에 자주 남는 흔적을
# **규칙으로만** 찾는다(모델 판정 아님 — 왜 걸렸는지 낱말로 보여 줄 수 있어야 한다). 사람도 쓰는 말이라 '확인'
# 카드일 뿐이고, 회원의 넘기기·반영이 쌓이면 규칙마다 정밀도를 재서 버리거나 고친다(학습 행으로 남는다).
# (이름, 정규식, 왜, 제안) — 위에서부터 먼저 걸린 것 하나만 그 문장의 카드가 된다.
_AITONE: tuple[tuple[str, re.Pattern[str], str, str], ...] = (
    ("markdown", re.compile(r"\*\*[^*\n]{1,80}\*\*|^\s{0,3}#{1,4}\s|`[^`\n]{1,40}`", re.M),
     "AI 답변을 그대로 옮길 때 남는 서식 기호(**, #, `)가 있어요.", "서식 기호를 지워 주세요."),
    ("not_just", re.compile(r"단순(?:히|한)?\s?\S{0,12}(?:이|가)\s?아닌|단순(?:히|한)?\s?\S{0,12}(?:을|를)\s?넘어"),
     "'단순한 ~이 아닌' 같은 대비 구문은 AI 글에 아주 흔해요.", "무엇을 했는지만 바로 적어 보세요."),
    ("service_level", re.compile(r"실\s?(?:제\s?)?서비스\s?수준"),
     "'실제 서비스 수준'은 근거 없이 쓰면 AI 상투어로 읽혀요.", "사용자 수·트래픽·운영 기간처럼 그 수준을 보여 주는 사실로 바꿔 보세요."),
    ("contributed", re.compile(r"기여해\s?(?:온|왔)|기여하였습니다|에\s기여하고자"),
     "'~에 기여해 왔다'는 무엇에 어떻게 기여했는지 없이 쓰면 AI 문장처럼 보여요.", "기여한 일과 결과를 한 문장으로 적어 보세요."),
    ("grow_via", re.compile(r"(?:을|를)\s?통해\s[^.\n]{0,30}(?:역량|능력|관심)(?:을|를|도)?\s?(?:함께\s)?(?:키우|키워|기르|길러|강화|함양|쌓)"),
     "'~을 통해 역량을 키웠다'는 AI 자기소개에 흔한 틀이에요.", "그 경험에서 실제로 만든 것·바뀐 것을 적어 보세요."),
    ("lesson", re.compile(r"밑거름이\s?되|계기가\s?되었|교훈을\s?얻|절실히\s?깨달|깊이\s?(?:있게\s)?이해할\s?수\s?있었|한층\s?더\s?발전"),
     "'밑거름·계기·교훈을 얻었다' 같은 마무리 문장은 AI 글의 전형이에요.", "배운 것을 다음에 실제로 어떻게 썼는지로 바꿔 보세요."),
    # 문장 맨 앞 접속 부사 + 쉼표 — LREAD(arXiv 2601.19913 §5.2)가 사람 판정자에게 가르친 단서:
    # "excessive use of commas after sentence-initial connectives". KatFishNet App. G 도 같은 방향(LLM 이 훨씬 많다).
    ("comma_connective", re.compile(r"(?:^|(?<=[.!?]\s)|(?<=\n))\s*(?:-\s*)?(?:또한|특히|이를\s?통해|이를\s?바탕으로|따라서|"
                                    r"그\s?결과|이에\s?따라|아울러|나아가|더불어|무엇보다|결과적으로|이처럼|이러한\s?경험을\s?통해),", re.M),
     "문장 첫머리 접속어 뒤 쉼표('또한,' '특히,')는 AI 글에서 훨씬 자주 보여요.", "접속어를 빼고 바로 내용으로 시작해 보세요."),
    ("cliche", re.compile(r"누구보다|어떤\s?환경에(?:서)?도|끊임없이\s?(?:성장|발전|노력)|열정(?:을|으로|적)|무한한|최선을\s?다하"),
     "누구나 쓰는 다짐 문장이라 읽는 사람이 건너뛰어요.", "그 성향을 보여 준 사례 하나로 바꿔 보세요."),
)
# 꾸밈말이 한 문장에 몰리면(셋 이상) AI 글처럼 읽힌다. 하나둘은 사람 글에도 흔해서 보지 않는다.
_FLUFF = re.compile(r"다양한|효율적(?:으로|인)|체계적(?:으로|인)|적극적(?:으로|인)|원활(?:하게|한)|극대화|시너지|혁신적|"
                    r"성공적(?:으로|인)|핵심적(?:인|으로)|주도적(?:으로|인)|안정적(?:으로|인)|실질적(?:인|으로)|심도\s?있")
AITONE_PER_SECTION = 2
AITONE_MAX = 4


def _sentence(text: str, start: int, end: int) -> tuple[int, int]:
    """매치가 든 문장 — 줄 안에서 마침표·물음표로 나눈다. 앞뒤 공백·글머리표는 뺀다."""
    ls = text.rfind("\n", 0, start) + 1
    le = text.find("\n", end)
    le = len(text) if le < 0 else le
    s, e = ls, le
    for m in re.finditer(r"[.!?](?=\s|$)", text[ls:le]):
        p = ls + m.end()
        if p <= start:
            s = p
        elif p >= end:
            e = p
            break
    while s < e and (text[s].isspace() or text[s] in "-·•*"
                     or (text[s] == "o" and s + 1 < e and text[s + 1] == " ")):    # 'o ' 글머리
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    return s, e


def aitone_checks(sections: dict[str, str]) -> list[dict]:
    """AI 말투 — 문장마다 카드 하나, 칸마다 둘, 이력서 전체 넷까지."""
    out: list[dict] = []
    for sec in SECTIONS:
        text = sections.get(sec) or ""
        if not text.strip():
            continue
        taken: list[tuple[int, int]] = []
        n_sec = 0
        hits: list[tuple[int, int, str, str, str]] = []
        for name, rx, why, fix in _AITONE:
            for m in rx.finditer(text):
                hits.append((m.start(), m.end(), name, why, fix))
        for pos, line in _lines(text):                               # 꾸밈말이 몰린 문장
            for sm in re.finditer(r"[^.!?]+[.!?]?", line):
                words = _FLUFF.findall(sm.group(0))
                if len(words) >= 3:
                    a = pos + sm.start() + sm.group(0).find(words[0])
                    hits.append((a, a + len(words[0]), "fluff",
                                 f"꾸미는 말({', '.join(dict.fromkeys(words))})이 한 문장에 몰려 있어 AI 글처럼 읽혀요.",
                                 "꾸밈말을 덜고 한 일과 결과를 남겨 보세요."))
        for start, end, name, why, fix in sorted(hits, key=lambda h: h[0]):
            s, e = _sentence(text, start, end)
            if e <= s or any(s < b and a < e for a, b in taken):
                continue
            it = _item(sec, "T0-AITONE-01", s, e, text, f"{why} ('{text[start:end].strip()}')", fix)
            it["aitone"] = name
            out.append(it)
            taken.append((s, e))
            n_sec += 1
            if n_sec >= AITONE_PER_SECTION or len(out) >= AITONE_MAX:
                break
        if len(out) >= AITONE_MAX:
            break
    return out


# ── AI 문체 지표(문서 전체, 숫자만) ──────────────────────────
# 대표 요청(2026-12-09): "AI 감지기 이것도 인터넷에서 좀 찾아서 넣어주라". 근거:
#  KatFishNet(ACL 2025, arXiv 2503.00032 §3.3 Table 2) — 한국어 LLM 글은 쉼표를 더 많이·더 뒤에 쓴다.
#    에세이: 쉼표가 든 문장 비율 사람 26.31% / LLM 61.03%. App. G: 연결 어미 뒤 쉼표 사람 4.10% / LLM 19.83%.
#  GPTZero 류의 burstiness — 문장 길이가 고르면 AI 쪽(우리 문턱은 자체 가정, 보정 전).
# 논문은 에세이·형태소 분석기(Kkma/Bareun) 기준이고 이력서는 글머리표 문장이라 **판정이 아니라 참고 지표**다.
# 문턱은 논문 두 값의 가운데 — 회원 반응·사람 판정이 쌓이면 다시 맞춘다. 글은 담지 않는다(숫자만 summary 로).
STYLE_MIN_SENTENCES = 8
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_CLAUSE_COMMA = re.compile(r"(?:며|고|여|서|면서|하여|해|으며|는데|지만),")


def style_signals(sections: dict[str, str]) -> dict:
    text = "\n".join(sections.get(k) or "" for k in ("intro", "career", "project"))
    sents = [s.strip().lstrip("-·•* ").strip() for s in _SENT_SPLIT.split(text)]
    sents = [s for s in sents if len(s) >= 12]
    n = len(sents)
    if n < STYLE_MIN_SENTENCES:
        return {"n_sentences": n, "enough": False}
    # 괄호 속 쉼표('(Java 21, Spring Boot 3)')는 기술 나열이지 문체가 아니다 — 빼고 센다.
    bare = [re.sub(r"\([^()]*\)", "", s) for s in sents]
    with_comma = sum("," in s for s in bare)
    commas = sum(s.count(",") for s in bare)
    clause = sum(len(_CLAUSE_COMMA.findall(s)) for s in bare)
    conn = sum(1 for _ in _AITONE[[r[0] for r in _AITONE].index("comma_connective")][1].finditer(text))
    lens = [len(s) for s in sents]
    mean = sum(lens) / n
    cv = (sum((x - mean) ** 2 for x in lens) / n) ** 0.5 / mean if mean else 0.0
    sig = {
        "comma_sentence_pct": round(100 * with_comma / n, 1),        # 문턱 43.7 = (26.31+61.03)/2
        "clause_comma_pct": round(100 * clause / commas, 1) if commas else 0.0,   # 문턱 12.0 ≈ (4.10+19.83)/2
        "connective_comma": conn,                                    # 문턱 2
        "sentence_len_cv": round(cv, 3),                             # 문턱 0.25 이하(자체 가정)
    }
    flags = [sig["comma_sentence_pct"] >= 43.7, commas >= 3 and sig["clause_comma_pct"] >= 12.0,
             conn >= 2, cv <= 0.25]
    level = "high" if sum(flags) >= 3 else "mid" if sum(flags) == 2 else "low"
    return {"n_sentences": n, "enough": True, **sig, "n_flags": sum(flags), "level": level, "ver": "s1"}


def t0_checks(sections: dict[str, str]) -> list[dict]:
    """코드 점검(빈 칸·길이·연락처·숫자 없는 결과·날짜 표기·AI 말투). 모델을 부르지 않고 언제나 돈다."""
    out: list[dict] = aitone_checks(sections)
    for sec in SECTIONS:
        text = sections.get(sec) or ""
        label = SECTION_LABEL[sec]
        if not text.strip():
            out.append(_item(sec, "T0-EMPTY-01", 0, 0, text, f"'{label}' 칸이 비어 있어요.",
                             "쓸 내용이 있으면 채워 주세요. 없으면 그대로 두어도 됩니다."))
            continue
        n = len(text)
        if sec in ("career", "project") and n < LEN_SHORT:
            out.append(_item(sec, "T0-LEN-01", 0, n, text, f"'{label}' 칸이 {n}자로 짧아요.",
                             "맡은 일과 그 결과를 한두 줄 더 적어 보세요."))
        elif n > LEN_LONG:
            out.append(_item(sec, "T0-LEN-01", 0, min(n, 120), text, f"'{label}' 칸이 {n:,}자로 길어요.",
                             "읽는 사람이 먼저 봐야 할 내용만 남겨 보세요."))
        for m in list(_EMAIL.finditer(text)) + list(_PHONE.finditer(text)):
            out.append(_item(sec, "T0-CONTACT-01", m.start(), m.end(), text,
                             f"'{label}' 칸에 연락처(이메일·전화번호)가 들어 있어요.",
                             "연락처는 '연락처' 칸으로 옮겨 주세요. 그 칸은 AI 에 보내지 않아요."))
            break
        if sec in ("career", "project"):
            found = 0
            for pos, line in _lines(text):
                s = line.strip()
                if len(s) < 15 or any(ch.isdigit() for ch in s) or not _OUTCOME.search(s):
                    continue
                start = pos + (len(line) - len(line.lstrip()))
                out.append(_item(sec, "T0-NONUM-01", start, start + len(s), text,
                                 "결과를 말하는 문장인데 숫자가 없어요.",
                                 "넣을 수 있는 실제 값이 있나요? (전·후 수치, 규모, 기간)"))
                found += 1
                if found >= NONUM_PER_SECTION:
                    break
        forms = [(name, rx.search(text), len(rx.findall(text))) for name, rx in _DATE_FORMS]
        used = [(name, m, cnt) for name, m, cnt in forms if m]
        if len(used) >= 2:
            name, m, _ = min(used, key=lambda x: (x[2], x[1].start()))
            out.append(_item(sec, "T0-DATE-01", m.start(), m.end(), text,
                             "날짜 표기가 섞여 있어요(예: 2021.03 과 2021년 3월).", "한 가지 표기로 맞춰 주세요."))
    return out


# ── G1 — 인용 찾기 ────────────────────────────────────────

def _norm_map(text: str) -> tuple[str, list[int]]:
    """공백 묶음을 한 칸으로 줄인 글과, 그 글자마다 원문의 자리."""
    out: list[str] = []
    idx: list[int] = []
    prev_space = True
    for i, ch in enumerate(text):
        if ch.isspace():
            if not prev_space:
                out.append(" ")
                idx.append(i)
            prev_space = True
        else:
            out.append(ch)
            idx.append(i)
            prev_space = False
    if out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


QUOTE_MIN, QUOTE_MAX = 8, 200


def locate(text: str, quote: str) -> tuple[int, int] | None:
    """quote 가 text 의 일부면 원문에서의 (start, end). 공백만 정규화하고 첫 등장을 쓴다."""
    q = " ".join(unicodedata.normalize("NFC", quote or "").split())
    if not QUOTE_MIN <= len(q) <= QUOTE_MAX:
        return None
    norm, idx = _norm_map(text)
    p = norm.find(q)
    if p < 0:
        return None
    return idx[p], idx[p + len(q) - 1] + 1


# ── G2·G3 — 지어낸 숫자·기술·회사 ──────────────────────────

_SLOT = re.compile(r"\[[^\[\]\n]{0,60}\]")
_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_LATIN = re.compile(r"[A-Za-z][A-Za-z0-9+#]*(?:[.\-/][A-Za-z0-9+#]+)*")
# 한글로 적는 기술·회사 이름 — 고쳐 쓴 문장에 나왔는데 이력서에 없으면 지어낸 것으로 본다.
_KO_NAMES = (
    "자바스크립트 타입스크립트 자바 파이썬 코틀린 스위프트 고랭 러스트 루비 스칼라 스프링 스프링부트 장고 플라스크 "
    "리액트 뷰 앵귤러 넥스트 노드 익스프레스 네스트 플러터 안드로이드 유니티 언리얼 쿠버네티스 도커 젠킨스 테라폼 앤서블 "
    "카프카 레디스 몽고 오라클 포스트그레 마이에스큐엘 엘라스틱서치 스파크 하둡 에어플로우 텐서플로 파이토치 그라파나 "
    "프로메테우스 깃허브 깃랩 지라 피그마 리눅스 엔진엑스 아파치 래빗엠큐 그래프큐엘 웹팩 "
    "네이버 카카오 라인 쿠팡 배달의민족 우아한형제들 토스 비바리퍼블리카 당근 당근마켓 삼성 엘지 현대 기아 넥슨 엔씨소프트 넷마블 "
    "크래프톤 야놀자 무신사 컬리 직방 하이퍼커넥트 리디 왓챠 쏘카 두나무 빗썸 케이티 에스케이 롯데 한화 신세계 구글 아마존 "
    "마이크로소프트 메타 애플 넷플릭스 엔비디아 오픈에이아이"
).split()
_SCORE_WORDING = re.compile(r"합격|불합격|탈락|점수|\d+\s*점(?!\w)|확률|등급|서류\s*통과")


def _digits(s: str) -> str:
    return s.replace(",", "")


def resume_facts(sections: dict[str, str]) -> dict:
    """이력서 전체(다섯 칸)에 실제로 있는 숫자·낱말 — G2·G3 의 기준."""
    full = "\n".join(sections.get(k) or "" for k in SECTIONS)
    return {"numbers": {_digits(m) for m in _NUM.findall(full)}, "lower": full.lower(), "text": full}


def invented(text: str, facts: dict) -> list[str]:
    """text 에 있는데 이력서에 없는 숫자·영문 낱말(기술·회사)·한글 기술/회사 이름. 종류만 돌려준다.
    숫자는 [ ] 빈칸 안이면 봐준다(자리 표시). 기술·회사 이름은 빈칸 안이어도 안 된다."""
    body = _SLOT.sub(" ", text or "")
    kinds: list[str] = []
    for m in _NUM.findall(body):
        if _digits(m) not in facts["numbers"] and _digits(m).rstrip(".") not in facts["numbers"]:
            kinds.append("number")
            break
    for m in _LATIN.findall(text or ""):                           # 빈칸 안도 본다 — 예시로 든 기술 이름도 지어낸 것이다
        if len(m) >= 2 and m.lower() not in facts["lower"]:
            kinds.append("token")
            break
    for name in _KO_NAMES:
        if name in (text or "") and name not in facts["text"]:
            kinds.append("name")
            break
    return kinds


# ── 모델 출력 검증 ─────────────────────────────────────────

PROBLEM_MAX, REWRITE_MAX, QUESTION_MAX = 200, 400, 150


def _same(a: str, b: str) -> bool:
    """글머리표·공백·끝 마침표만 다른 '고쳐 쓴 문장'은 고친 것이 아니다."""
    def norm(x: str) -> str:
        return "".join(x.split()).lstrip("-·•*").rstrip(".")
    return norm(a) == norm(b)


def _s(v) -> str:                                                   # noqa: ANN001
    return unicodedata.normalize("NFC", v).strip() if isinstance(v, str) else ""


def validate_findings(raw, *, section: str, text: str, facts: dict, narrowed: bool, offset: int = 0,
                      whole: str | None = None) -> list[dict]:      # noqa: ANN001
    """모델이 낸 findings(한 번의 호출분) → 항목 dict 목록. 걸러진 것도 drop_reason 을 달아 같이 돌려준다.

    text = 모델에 보낸 그 조각, offset = 조각이 칸 본문(whole)에서 시작하는 자리. 인용은 조각에서 먼저 찾고
    없으면 칸 전체에서 찾는다. section 은 모델이 말한 값이 아니라 우리가 보낸 칸이다.
    """
    whole = text if whole is None else whole
    items: list[dict] = []
    if not isinstance(raw, list):
        return items
    k = len(raw)
    seen_n: set[int] = set()
    for f in raw:
        ok = isinstance(f, dict)
        rubric = f.get("rubric_id") if ok else None
        action = f.get("action") if ok else None
        well_formed = (ok and rubric in prompts.MODEL_IDS and action in prompts.ACTIONS
                       and isinstance(f.get("quote"), str) and isinstance(f.get("problem"), str))
        it = {"section": section, "rubric_item": rubric if rubric in prompts.MODEL_IDS else "R-VAGUE-01",
              "kind": "ask_fact", "severity": prompts.severity(rubric) if rubric in prompts.MODEL_IDS else "low",
              "span_start": 0, "span_end": 0, "quote": "", "reason": "", "suggestion": None, "grounded": False,
              "drop_reason": None, "rank_model": 0, "downgraded": False, "slots": 0, "rewrite_ratio": 0.0}
        items.append(it)
        if not well_formed:
            it["drop_reason"] = "g6"
            continue
        n = f.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= k or n in seen_n:
            it["drop_reason"] = "g6"
        else:
            seen_n.add(n)
        problem = _s(f.get("problem"))[:PROBLEM_MAX]
        rewrite = "" if narrowed else _s(f.get("rewrite"))
        questions = [_s(q)[:QUESTION_MAX] for q in (f.get("needs_fact") or []) if _s(q)][:3] \
            if isinstance(f.get("needs_fact"), list) else []
        it["reason"] = problem
        # G5 — 링크·연락처가 어느 칸에든 있으면 통째로 버린다.
        if any(has_link_or_pii(x) for x in (f.get("quote") or "", problem, rewrite, *questions)):
            it["drop_reason"] = it["drop_reason"] or "g5"
        # G1 — 인용 자리.
        span = locate(text, f.get("quote") or "")
        if span:
            span = (span[0] + offset, span[1] + offset)
        else:
            span = locate(whole, f.get("quote") or "")
        if not span:
            it["drop_reason"] = it["drop_reason"] or "g1"
        else:
            it["span_start"], it["span_end"] = span
            it["quote"] = whole[span[0]:span[1]]
            it["grounded"] = it["drop_reason"] is None
            if has_link_or_pii(it["quote"]):                       # 가려서 보낸 자리(□)의 원문에 연락처가 있다
                it["drop_reason"] = it["drop_reason"] or "g5"
                it["grounded"] = False
        # 지적 문장·질문에 지어낸 것이나 점수 말이 있으면 우리 문구로 바꾼다 / 그 질문을 뺀다.
        if invented(problem, facts) or _SCORE_WORDING.search(problem) or not problem:
            it["reason"] = prompts.RUBRIC[it["rubric_item"]][1] + "."
        questions = [q for q in questions if not invented(q, facts) and not _SCORE_WORDING.search(q)]
        kind = "ask_fact" if narrowed else action
        if kind == "rewrite":
            bad = (not rewrite or len(rewrite) > REWRITE_MAX or invented(rewrite, facts)        # G2·G3
                   or (_SCORE_WORDING.search(rewrite) and not _SCORE_WORDING.search(it["quote"]))
                   or _same(rewrite, it["quote"]))
            if bad:
                kind, it["downgraded"] = "ask_fact", True
        it["kind"] = kind
        if kind == "rewrite":
            it["suggestion"] = rewrite
            it["slots"] = len(_SLOT.findall(rewrite))
            it["rewrite_ratio"] = round(len(rewrite) / max(1, len(it["quote"])), 3)
        elif kind == "ask_fact":
            it["suggestion"] = "\n".join(questions) or prompts.DEFAULT_QUESTION[it["rubric_item"]]
        else:
            it["suggestion"] = None
    return items


# ── 답변 기반 고쳐 쓰기(compose) 검증 C1~C9 ────────────────────

COMPOSE_DROPS = ("c1_number", "c2_name", "c3_lost", "c4_wording", "c5_shape", "c5_same", "c5_empty", "c6_puff",
                 "c7_math", "c8_thin", "c9_grammar")
# 한 일·숫자 없이 태도·역할 낱말만 있는 답 — 문장으로 옮기면 자신 있는 빈 문장이 된다(외부 채점 2차: 62줄 중 10줄).
_THIN = re.compile(r"주도|협업|소통|책임감|일정|피드백|회의|참여|담당|기여|역량|노력|열심")
# 답의 약한 동사를 센 동사로 올리지 않는다('기여' → '이끌었다').
_WEAK_VERB = re.compile(r"기여|참여|도움|돕")
_STRONG_VERB = re.compile(r"이끌|주도|해결했|개선했|향상시|달성했")
# 답은 '만족도가 상승했습니다'(결과)인데 '만족도를 상승시켰습니다'(내가 올렸다)로 공을 키운 사동형 — 블라인드 채점(12-17)이
# 같은 사례를 세 판 모두에서 짚었다. 답에 '시켰' 가 있으면 그대로 둔다.
_CAUSATIVE = re.compile(r"(?:감소|증가|상승|향상|단축|개선|절감|하락)시[켰키켜]")


def thin_answers(answers: list[str]) -> bool:
    """문장을 만들 재료가 없는 답인가 — 숫자도 영문(기술) 낱말도 없고 태도·역할 낱말이 두 가지 이상이다.
    하나뿐이면 한 일을 적은 답일 수 있다('프론트엔드 담당으로 이미지 지연 로딩을 진행'). 재료가 없으면 모델을 부르지 않고
    다시 묻는다(컨설턴트가 하는 꼬리 질문)."""
    text = " ".join(answers)
    if _NUM.search(text) or _LATIN.search(text):
        return False
    return len({m.group(0) for m in _THIN.finditer(text)}) >= 2 or bool(_NO_FACT.search(text))
# 사실이 없다고 스스로 말한 답('숫자는 없고 그냥 좋아졌어요') — 생각 모드 실험(12-17)에서 모델이 원문의 결과를
# 지어내 '운영 비용을 줄였습니다' 를 썼다. 숫자·기술 이름이 없을 때만 보니 '숫자는 없고 Kafka 로 …' 는 그대로 간다.
_NO_FACT = re.compile(r"모르겠|모름|기억이?\s?안|없고|없어요|없습니다|없음|그냥|딱히|잘\s?모")
# 서류를 읽는 사람이 정보로 치지 않는 꼾밈말·흐린 말 — 답에 있어도 고친 문장에 남으면 버린다(외부 채점 2026-12-16:
# '성공적으로·철저히·신뢰를 얻었다' 가 답에서 옮겨와 채용 담당자 가치를 떨어뜨렸다). 사실이 없는 답이면 괄호로 돌아간다.
# '기여' 는 답에 있으면 그대로 쓰는 것이 충실하다(3차 채점) — 부풀리기는 _WEAK_VERB/_STRONG_VERB 가 따로 막는다.
_PUFF = re.compile(r"성공적|효과적|적극|철저|신뢰를|크게|대폭|눈에 띄|획기적|원활|능력을 보여|역량을|"
                   r"우수한|뛰어난|열정|최선을|다양한|여러 방면|여러 분야|여러 부서|여러 팀|대규모|꾸준히|책임감|책임을 다|"
                   r"주어진 업무|지속적으로")
# 빼도 문장이 성립하는 부사 꼾밈말 — 다시 물어도 남으면 코드가 지운다(한 일은 남기고 말만 덜어 낸다).
_ADVERB_PUFF = re.compile(r"\s*(?:성공적으로|효과적으로|적극적으로|적극|철저히|크게|대폭|눈에 띄게|획기적으로|"
                          r"원활하게|꾸준히|지속적으로)(?=\s)")
# 'A에서 B, …' — 두째 값의 '로/으로' 가 빠졌다. '…에서 했습니다'·'A, B 등 3년간 수행했습니다' — 무엇을 했는지(목적어)가
# 빠졌다. '줄여 … 개선되었습니다' — 능동 연결 뒤 피동 끝맺음(호응, 외부 채점 4차).
_GRAMMAR = re.compile(r"에서\s*\d[\d.,]*\s*[^\s,로]*\s*,|에서\s+(?:했|하였)습니다|등\s+[^을를,]*(?:했|하였)습니다|"
                      r"\d[\d.,]*\s*[A-Za-z가-힣%]*로\s+(?:19|20)\d{2}년|"      # '80ms로 2023년 …' — '로' 뒤 서술어 빠짐
                      r"(?:줄여|늘려|높여|낮춰|단축해|개선해|줄이고|높이고)\s[^,]*"
                      r"(?:개선|향상|단축|감소|증가)(?:되었|됐)습니다")


def strip_adverbs(text: str) -> str:
    return _ADVERB_PUFF.sub("", text)


# 이미 '로/으로' 로 끝난 값('1.8초로,')은 건드리지 않는다 — 예전엔 '초로' 를 단위로 읽어 '1.8초로로' 를 만들었다(4차 채점 3건).
_MISSING_RO = re.compile(r"(에서\s*\d[\d.,]*\s*)([가-힣A-Za-z%]+)(?<!로)(\s*,)")


def _ro(word: str) -> str:
    """받침에 맞는 '로/으로' — 받침 없음·ㄹ 받침·영문·% 는 '로'."""
    ch = word[-1]
    if not "가" <= ch <= "힣":
        return "로"
    jong = (ord(ch) - 0xAC00) % 28
    return "로" if jong in (0, 8) else "으로"


def fix_particles(text: str) -> str:
    """'4시간에서 1시간, …' → '4시간에서 1시간으로, …' — 빠진 조사만 더한다(낱말·숫자는 그대로)."""
    return _MISSING_RO.sub(lambda m: m.group(1) + m.group(2) + _ro(m.group(2)) + m.group(3), text)


_NUM_UNIT = re.compile(r"\d[\d.,]*\s*(?:%p|%|[A-Za-z]+|[가-힣]{1,2})?")


def answer_numbers(answers: list[str]) -> list[str]:
    """답에 적힌 숫자(단위 포함, 때는 빼고) — 다시 물을 때 '이 가운데 넣어라' 로 준다."""
    dates = {_digits(m) for a in answers for m in _DATE_NUM.findall(a)}
    out: list[str] = []
    for a in answers:
        for m in _NUM_UNIT.finditer(a):
            if _digits(_NUM.match(m.group(0)).group(0)) not in dates and m.group(0).strip() not in out:
                out.append(m.group(0).strip())
    return out[:6]
_UNIT = r"(?:%|ms|초|분|시간|일|건|개|회|명|fps|mA|MB|GB|원)"
# 'A 단위 에서/→ B 단위' 와, 그 밖의 혼자 선 비율 'N%'
_PAIR = re.compile(rf"(\d+(?:\.\d+)?)\s*({_UNIT})?\s*(?:에서|→|->)\s*(?:[가-힣]{{1,2}}\s+)?(\d+(?:\.\d+)?)\s*({_UNIT})")
_PCT = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*%\s*(p|포인트)?")


_CLAUSE = re.compile(r"[,，;]|(?<=[고며])\s+")


def puff_words(text: str) -> list[str]:
    return sorted({m.group(0) for m in _PUFF.finditer(text)})


def math_mismatch(text: str) -> bool:
    """같은 마디(쉼표·'~고'·'~며' 로 나눈 조각) 안에서 '전→후' 값 한 쌍과 따로 적은 비율 하나가 서로 맞지 않는가.
    다른 마디의 비율은 다른 사실일 수 있다('비용 30% 줄였고, 기간 5일→3일')."""
    return any(_clause_mismatch(part) for part in _CLAUSE.split(text))


def _clause_mismatch(text: str) -> bool:
    pairs = list(_PAIR.finditer(text))
    if len(pairs) >= 2:                                             # 한 마디에 전→후 둘 — 서로 다른 사실이 한 말에 섞인다
        return True
    if not pairs:
        return False
    p = pairs[0]
    loose = [m for m in _PCT.finditer(text) if m.end() <= p.start() or m.start() >= p.end()]
    if len(loose) != 1:
        return False
    a, b, unit = float(p.group(1)), float(p.group(3)), p.group(4)
    if a == 0:
        return False
    n, as_points = float(loose[0].group(1)), bool(loose[0].group(2))
    if as_points:                                                   # 'N%p' — 비율끼리의 차이
        return unit != "%" or abs(abs(a - b) - n) > 2
    return abs(abs(a - b) / a * 100 - n) > 2                        # 'N%' — 상대 변화율(75%→90% 는 20%, 15%p)
_DATE_NUM = re.compile(r"\d+(?:[.,]\d+)*(?=\s*(?:년|월|일)(?!\s*(?:간|동안|만에)))")


def with_answers(facts: dict, answers: list[str]) -> dict:
    """이력서 사실 + 회원이 적은 답 — compose 문장이 쓸 수 있는 사실의 전부."""
    extra = "\n".join(answers)
    return {"numbers": facts["numbers"] | {_digits(m) for m in _NUM.findall(extra)},
            "lower": facts["lower"] + "\n" + extra.lower(), "text": facts["text"] + "\n" + extra}


COPY_RUN = 12      # 띄어쓰기를 뺀 글자 수 — '으로줄였습니다.'(9자) 같은 흔한 끝맺음은 걸리지 않고 마디 하나는 걸린다
COPY_FRESH = 3     # 그 조각 안에서 원문·답에 없는 글자 수 — 조사 하나·둘은 문장을 잇는 말이라 세지 않는다


def copied(text: str, examples: list[str], source: str) -> bool:
    """C10 — 예시 문장과 COPY_RUN 자 같은 조각에, 원문·답(source)에서 온 말이 아닌 글자가 COPY_FRESH 자 이상 있다.
    source 의 3자 이상 조각으로 덮인 글자는 회원의 말이다 — 답의 '풀을 다시 잡아' 와 원문의 '응답 시간을' 사이에
    조사 '에' 하나가 끼어도 베낀 것이 아니다."""
    s, src = re.sub(r"\s+", "", text), re.sub(r"\s+", "", source)
    own = [False] * len(s)
    for i in range(len(s)):
        j = next((j for j in range(len(s), i + 2, -1) if s[i:j] in src), None)
        if j:
            own[i:j] = [True] * (j - i)
    for ex in examples:
        e = re.sub(r"\s+", "", ex)
        for i in range(len(s) - COPY_RUN + 1):
            if s[i:i + COPY_RUN] in e and own[i:i + COPY_RUN].count(False) >= COPY_FRESH:
                return True
    return False


def validate_compose(raw, *, quote: str, answers: list[str], facts: dict,  # noqa: ANN001
                     examples: list[str] | None = None) -> tuple[str | None, str | None]:
    """모델이 낸 문장 → (통과한 문장, None) 또는 (None, 탈락 이유). facts 는 이력서 사실(resume_facts).

    C1 숫자·C2 이름: 원문·답·이력서에 없는 것은 지어낸 것 / C3: 답의 숫자를 버렸다 /
    C4: 점수·합격 말, 링크·연락처 / C5: 비었다·여러 줄·길이·원문과 같다 / C10: 예시 문장을 베꼈다.
    글머리표('- ')는 원문을 따라 맞춰 준다(모델이 빼먹어도 문장을 버리지 않는다)."""
    s = _s(raw)
    if not s:
        return None, "c5_empty"
    if "\n" in s or not 8 <= len(s) <= REWRITE_MAX:
        return None, "c5_shape"
    bullet = re.match(r"^\s*[-·•*]\s*", quote or "")
    if bullet and not re.match(r"^[-·•*]", s):
        s = bullet.group(0).lstrip() + s
    elif not bullet:                                                # 원문에 없는 글머리표는 떼어 낸다(블라인드 채점 12-17)
        s = re.sub(r"^[-·•*]\s*", "", s)
    s = fix_particles(s)
    if _same(s, quote):
        return None, "c5_same"
    if has_link_or_pii(s):
        return None, "c4_wording"
    kinds = invented(s, with_answers(facts, answers))
    if "number" in kinds:
        return None, "c1_number"
    if kinds:
        return None, "c2_name"
    source = (quote or "") + "\n" + "\n".join(answers)
    if examples and copied(s, examples, source):
        return None, "c10_copy"
    # C3: 답에 숫자가 있으면 하나는 문장에 들어가야 한다(여러 사실 가운데 골라 쓰는 것은 괜찮다 — 때(년·월)는 세지 않는다).
    have = {_digits(m) for m in _NUM.findall(s)}
    dates = {_digits(m) for a in answers for m in _DATE_NUM.findall(a)}
    given = {_digits(m) for a in answers for m in _NUM.findall(a)} - dates
    if given and not given & have:
        return None, "c3_lost"
    if puff_words(s):
        return None, "c6_puff"
    if _WEAK_VERB.search("\n".join(answers)) and any(m.group(0) not in source for m in _STRONG_VERB.finditer(s)):
        return None, "c6_puff"
    if _CAUSATIVE.search(s) and "시켰" not in source and "시키" not in source:
        return None, "c6_puff"
    if math_mismatch(s):
        return None, "c7_math"
    if _GRAMMAR.search(s):
        return None, "c9_grammar"
    if _SCORE_WORDING.search(s) and not _SCORE_WORDING.search(quote or ""):
        return None, "c4_wording"
    return s, None


# ── 줄 세우기·자르기·특징 값 ────────────────────────────────

_SEV = {"high": 0, "medium": 1, "low": 2}


def _overlap(a: dict, b: dict) -> bool:
    return a["section"] == b["section"] and a["span_start"] < b["span_end"] and b["span_start"] < a["span_end"]


def rank_and_cut(items: list[dict], limit: int) -> list[dict]:
    """규칙 순서(policy='rule'): 심각도 → 코드 점검 먼저 → 모델이 낸 순서. limit 개까지만 보이고 나머지는 'cut'.

    한 문장에는 카드 하나만: 같은 자리를 가리키는 모델 항목은 심각도 높은 것(같으면 먼저 낸 것) 하나만 남기고,
    코드의 '숫자 없음'은 같은 줄을 모델이 짚었으면 뺀다(모델의 질문이 더 구체적이다).
    """
    live = [i for i in items if i["drop_reason"] is None]
    model = [i for i in live if i["kind"] != "check"]
    kept: list[dict] = []
    for i in sorted(model, key=lambda x: (_SEV[x["severity"]], x["rank_model"])):
        if any(_overlap(i, j) for j in kept):
            i["drop_reason"] = "cut"
        else:
            kept.append(i)
    for i in live:
        if i["rubric_item"] == "T0-NONUM-01" and any(_overlap(i, m) for m in kept):
            i["drop_reason"] = "cut"
    # AI 말투 카드가 선 문장에는 '숫자 없음'을 겹쳐 띄우지 않는다(한 문장에 카드 하나). 모델 카드와 겹치면 AI 말투는
    # 남기되 모델 카드 쪽을 뺀다 — 대표가 따로 요청한 점검이고, 상투어를 덜면 모델의 물음도 대개 같이 풀린다.
    tone = [i for i in live if i["rubric_item"] == "T0-AITONE-01" and i["drop_reason"] is None]
    for i in live:
        if i["drop_reason"] is None and i["rubric_item"] != "T0-AITONE-01" and i["rubric_item"] not in (
                "T0-EMPTY-01", "T0-LEN-01", "T0-CONTACT-01", "T0-DATE-01") and any(_overlap(i, t) for t in tone):
            i["drop_reason"] = "cut"
    live = [i for i in live if i["drop_reason"] is None]
    live.sort(key=lambda x: (_SEV[x["severity"]], 0 if x["kind"] == "check" else 1, x["rank_model"],
                             SECTIONS.index(x["section"]), x["span_start"]))
    for pos, i in enumerate(live, 1):
        if pos <= limit:
            i["rank_shown"] = pos
        else:
            i["drop_reason"] = "cut"
    for i in items:
        i.setdefault("rank_shown", None)
        if i["drop_reason"] is not None:
            i["rank_shown"] = None
    return items


def features(item: dict, *, sections: dict[str, str], resume_len: int, role_group: str | None,
             career_bucket: str | None, prompt_ver: str) -> dict:
    """내보낼 때의 특징 값 — id 와 숫자만. 글은 넣지 않는다."""
    sec_len = max(1, len(sections.get(item["section"]) or ""))
    return {
        "rubric_id": item["rubric_item"], "section": item["section"], "kind": item["kind"],
        "severity": item["severity"], "quote_len": item["span_end"] - item["span_start"],
        "rewrite_ratio": item["rewrite_ratio"], "slot_count": item["slots"],
        "pos_in_section": round(item["span_start"] / sec_len, 3), "model_rank": item["rank_model"],
        "resume_len": resume_len, "role_group": role_group, "career_bucket": career_bucket,
        "prompt_ver": prompt_ver, "downgraded": bool(item["downgraded"]),
        "aitone": item.get("aitone"),                                # AI 말투 규칙 이름(규칙별 정밀도를 잰다)
    }


# ── 키 있는 해시 ───────────────────────────────────────────

def keyed_hash(key: str, *parts: str) -> str:
    """HMAC-SHA256(REVIEW_HMAC_KEY). 본문에서 나온 해시는 전부 이걸로 만든다 — 맨 sha256 은 쓰지 않는다."""
    import hashlib
    import hmac
    msg = "\x1f".join(parts).encode("utf-8")
    return hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
