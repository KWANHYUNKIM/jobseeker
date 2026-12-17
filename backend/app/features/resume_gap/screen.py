"""서류 판정 · 고칠 점 · 면접 예상 질문 — 순수 함수(DB·네트워크·모델 호출 없음).

판정(verdict)은 '합격 확률'이 아니라 요건 대조 추정이다. 실제 지원 결과로 보정한 %는 ai_check_learn.passrate 의
열림 조건을 채울 때까지 보이지 않는다. 근거(사람인 기업 조사): 서류 탈락 사유 1위는 자격조건 미달, 평가 1순위는 직무
관련 경험 — 그래서 ① 지원 조건(연차·재학) ② 직무 일치 ③ 필수 요건 근거 순으로 본다.

  low  즉시 탈락 사유(재학 조건 불충족, 연차 2년 이상 미달, 직무 불일치 + 필수 근거 절반 이하)가 있거나
       준비 점수 < 40 이거나 필수 요건 절반 이상이 '이력서에 없음'(확실히 빠진 기술)
       — '확인 못함'(보류) 줄은 점수를 낮추지만 그것만으로 low 를 주지 않는다
  high 탈락 사유가 없고 준비 점수 ≥ 75 · 필수 근거 ≥ 80%(약한 근거 0.5) · 지원 조건에 분야 미확인·연차 경계선이 없음
  mid  그 사이
  none 공고에서 확인할 요건을 못 읽었거나, 채용이 아니라 교육과정(수강생 모집) 공고다(판정 보류)

줄 종류(type: hard 확인 가능 요건 · soft 면접에서 확인 · info 요건 아님)는 ai_check_learn 의 분류기가 단다.
hard 인데 '확인 못함'인 줄은 이력서에 근거가 없는 필수 요건으로 센다(예전에는 분모에서 빠져 핵심 요건이 사라졌다).
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable

from app.features.resume_fit import techcanon
from app.features.resume_gap import line_guide
from app.features.resume_gap.line_guide import SOFT, josa

SCREEN_VER = "v4"                 # v4: 교육과정(수강생 모집) 공고는 판정 보류
BASIS = "공고 요건과 이력서를 대조한 추정이에요. 실제 지원 결과로 보정한 확률은 결과가 쌓이면 열려요."
# 카드·검사 기록에 남기는 첫 이유 — 이력서 글 없이 코드만 저장하고 화면은 이 짧은 이름을 쓴다.
REASON_SHORT = {"enroll": "재학 조건 불충족", "years": "요구 연차 부족", "cond": "지원 조건 확인 필요", "domain": "분야 경력 미확인",
                "edge": "연차 경계선", "role": "직무 불일치", "req": "필수 요건 근거 없음", "thin": "근거 약함",
                "pref": "우대 사항 근거 없음", "course": "교육과정 공고", "few": "읽은 필수 요건 부족", "stacks": "공고 기술 대조(참고)", "over": "연차 상한 초과", "prose": "문단형 공고(나눠 읽음)", "senior": "경력직 공고", "nonum": "근거 문장에 숫자 성과 없음", "strong": "필수 요건 근거 충분"}
# 날짜·기간을 지운 뒤 남는 숫자 = 결과 수치(건수·%·배·ms·명 …). 카카오페이·원티드 채용팀이 꼽은 '정량 성과' 신호.
_DATE = re.compile(r"(?:19|20)\d{2}\s*[.\-/년]\s*\d{0,2}\s*월?|\d{1,2}\s*개월|\d{1,2}\s*년\s*차?")
_RESULT_NUM = re.compile(r"\d")
LABELS = {"high": "서류 통과 가능성 높음", "mid": "서류 통과 경계", "low": "서류 탈락 가능성 높음",
          "none": "판정 보류"}
YEARS_KNOCKOUT = 2
_YEARS_CAP = re.compile(r"(\d{1,2})\s*년\s*(?:이하|미만|까지)|(\d{1,2})\s*years?\s*(?:or\s+less|max)", re.I)
# 국비·부트캠프 같은 수강생 모집이 채용 보드에 섞여 온다(모집 중 59건, 2026-12-16). 강사·교사·멘토·운영 매니저 채용은 일자리다.
_COURSE = re.compile(r"교육생|수강생|훈련생|연수생|부트\s*캠프|bootcamp|양성\s*과정|국비|내일배움|청년취업사관학교|"
                     r"취업\s*(?:연계\s*)?(?:교육|과정)|신입생\s*모집", re.I)
_COURSE_STAFF = re.compile(r"강사|교사|멘토|튜터|매니저|코디네이터|운영")
# 교육기관이 강좌를 광고처럼 올린 것('웹 숏폼 실무 교육', 'JAVA 개발자 취업 준비') — 모집 낱말 없이 온다.
_EDU_ORG = re.compile(r"교육원|교육센터|아카데미|학원|직업전문학교|인재개발")
_COURSE_HINT = re.compile(r"교육|취업\s*준비|과정")
MIN_REQ_HIGH = 3                  # 필수 요건을 이보다 적게 읽었으면 '높음'을 주지 않는다(거짓 높음 방지)
_SENIOR = re.compile(r"경력|시니어|senior|staff|principal|lead\b|\d+\s*\+?\s*years", re.I)
LOW_SCORE = 40
ROLE_MIN_HITS = 2
REASONS_MAX = 4
Q_VERIFY, Q_SKILL, Q_PREF, Q_TECH, Q_CULTURE = 3, 2, 2, 4, 2
RISKS_MIN = 2

# 이력서 기술 → 직군(관심 분야가 비었을 때 이력서로 직군을 짐작한다). 직군 이름은 job_facet.roles 와 같다.
ROLE_STACKS: dict[str, tuple[str, ...]] = {
    "백엔드": ("java", "spring", "spring boot", "kotlin", "django", "fastapi", "flask", "node.js", "express", "nestjs",
             "mysql", "postgresql", "redis", "mybatis", "jpa", ".net", "c#", "go", "mongodb", "elasticsearch", "kafka"),
    "프론트엔드": ("react", "vue", "vue.js", "angular", "typescript", "javascript", "next.js", "svelte", "redux"),
    "AI/ML": ("pytorch", "tensorflow", "scikit-learn", "keras", "huggingface", "llm", "langchain", "opencv"),
    "펌웨어/임베디드": ("c", "c++", "rtos", "freertos", "arm", "stm32", "verilog", "embedded", "firmware", "linux kernel"),
    "데이터": ("spark", "airflow", "hadoop", "hive", "dbt", "bigquery", "snowflake", "pandas"),
    "모바일": ("android", "ios", "swift", "flutter", "react native", "kotlin multiplatform"),
    "DevOps/인프라": ("kubernetes", "terraform", "ansible", "aws", "gcp", "azure", "prometheus", "argo cd"),
}
# 요건이 아닌 줄 — 법적 고지(수출 통제·평등 고용·비자), 공고 제목·칸 머리말이 줄로 잘려 들어온 것,
# 처우·근무 형태·복지·직급 표기·연락처. '연봉 협상 경험'·'근무 시간 관리 시스템'처럼 업무로 묻는 줄은 걸리지 않게 좁게 잡는다.
# 괄호 머리말은 줄 전체가 괄호 하나일 때만('[직무 2]' 요건 아님, '[필수] Python 3년' 요건).
NOT_REQUIREMENT = re.compile(r"conform to|export control|ITAR|EAR\b|equal (?:employment )?opportunity|you may be asked|"
                             r"visa sponsorship|병역|보훈|장애인|(?:모집|채용)\s*[.!]?\s*$|인근\s*거주|거주자|출퇴근\s*가능|"
                             r"근무\s*가능|relocat|^[\sㆍ·•\-*]*(?:경력|학력|나이|성별|전공)\s*무관|신입\s*(?:지원\s*)?가능|"
                             r"^[\sㆍ·•\-*]*(?:우대|자격|필수)\s*(?:사항|요건|조건)\s*[:：]?\s*$|"
                             r"[$€£]\s?\d[\d,.]*\s*[kK]?\s*(?:[—–~-]|to)\s*[$€£]?\s?\d|\d[\d,]*\s*(?:USD|EUR|GBP)\b|"
                             r"연봉\s*(?:[:：]|\d|협의|수준|범위|상승|협상\s*\()|salary\s+(?:range|expectations?)|compensation\s+package|"
                             r"equal\s+pay|fully\s+remote|remote[\s-]*first|work\s+from\s+anywhere|재택\s*근무|원격\s*근무|"
                             r"하이브리드\s*근무|근무\s*(?:형태|시간|요일)\s*[:：]|복리\s*후생|\bPTO\b|401\s*\(k\)|"
                             r"benefits?\s+(?:include|package)|^\s*[\[〈<【]\s*[^\]〉>】]{1,24}\s*[\]〉>】]\s*$|"
                             r"^[\sㆉ·•\-*]*(?:직급|직책|pay\s*grade)\s*[:：-]|\d{2,4}-\d{3,4}-\d{4}|문\s*의\s*[:：]", re.I)
_EXPERIENCE = re.compile(r"experience|경험|경력|실무|hands[\s-]*on|운영해|개발해", re.I)
_EN_HEAD = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 /&+.#-]{1,40}?)\s*:\s*")
_ASCII_WORD = re.compile(r"[A-Za-z]{2,}")


def resume_roles(p: dict) -> list[str]:
    if p.get("roles"):
        return list(p["roles"])
    have = {s.lower() for s in p.get("stacks") or []}
    hits = {r: sum(1 for s in ss if s in have) for r, ss in ROLE_STACKS.items()}
    return [r for r, n in sorted(hits.items(), key=lambda kv: -kv[1]) if n >= ROLE_MIN_HITS][:2]


HEAD_KO = {"embedded systems": "임베디드 시스템", "machine learning": "머신러닝", "deep learning": "딥러닝",
           "signal processing": "신호 처리", "real time systems or low power": "실시간·저전력 시스템",
           "real time systems": "실시간 시스템", "low power": "저전력 설계", "programming": "프로그래밍",
           "education": "학력", "computer vision": "컴퓨터 비전", "communication": "커뮤니케이션", "english": "영어",
           "cloud": "클라우드", "data engineering": "데이터 엔지니어링", "security": "보안", "testing": "테스트"}


def gist(text: str) -> str | None:
    """영문 줄의 한국어 한 문장('임베디드 시스템 실무 경험 (필수)'). 한국어 줄이면 None. 사전에 없는 머리말은 영문 그대로."""
    if len(_ASCII_WORD.findall(text)) < 4 or len(re.findall(r"[가-힣]", text)) > 3:
        return None
    m = _EN_HEAD.match(text)
    if not m:
        return None
    head = m.group(1).strip()
    low = text.lower()
    what = ("실무 경험" if re.search(r"hands[\s-]*on", low) else "경험" if "experience" in low
            else "기초 지식" if re.search(r"knowledge|understanding|familiar", low)
            else "학위" if re.search(r"degree|bachelor|master|ph\.?d|pursuing", low) else "")
    tag = ("필수" if re.search(r"mandatory|must|required", low)
           else "우대" if re.search(r"preferred|nice[\s-]*to[\s-]*have|\bplus\b|bonus", low) else "")
    return " ".join(x for x in (HEAD_KO.get(head.lower(), head), what, f"({tag})" if tag else "") if x)


def _topic(line: dict) -> str:
    if line.get("stacks_missing"):
        return ", ".join(line["stacks_missing"][:2])
    g = line.get("gist") or gist(line["text"])
    if g:
        return re.sub(r"\s*\((필수|우대)\)$", "", g)
    return line["text"][:24].rstrip() + ("…" if len(line["text"]) > 24 else "")


def weak(line: dict) -> bool:
    return line["status"] == "missing" or (line["status"] == "unknown" and line.get("type") in (None, "hard"))


def _counted(line: dict) -> bool:
    return line.get("type") not in ("soft", "info") and not NOT_REQUIREMENT.search(line["text"])


def strength(line: dict) -> str | None:
    """근거 있음 줄의 강도 — 기술 칸에만 있으면(evidence_only, 화면의 △) weak, 아니면 strong. 낱말만 겹친 줄은
    compute 가 이미 '확인 못함'으로 내렸다."""
    if line["status"] != "met":
        return None
    return "weak" if line.get("evidence_only") else "strong"


def blocked(line: dict) -> bool:
    """약한 줄 가운데 경험을 묻는데 가까운 내 이력서 줄(line_guide 의 near)이 하나도 없는 줄 — 문장으로는 못 메운다
    (근거가 될 프로젝트를 먼저 만들거나 지원을 다시 생각할 줄)."""
    return (weak(line) and bool(_EXPERIENCE.search(line["text"])) and not ((line.get("guide") or {}).get("near"))
            and not line_guide.ACTIVITY.search(line["text"]))           # 블로그·오픈소스는 프로젝트가 아니라 링크 한 줄로 메운다


_YEARS_GENERIC = re.compile(r"\d+|경력|이상|이하|년|차|신입|무관|가능|및|또는|우대|필수|요구|보유|지원자?|관련|해당|분야|업무|"
                            r"동종|유관|실무|자|분|\b(?:years?|of|experience|or|more|and|in|with|the|a|an|plus|minimum|at|least)\b|"
                            r"[()\[\],./·~+:'’-]", re.I)
_EDU_WORDS = re.compile(r"degree|bachelor|master|ph\.?d|학사|석사|박사|학위|졸업|전공", re.I)


def years_domain(text: str) -> str | None:
    """연차 줄에서 햇수 말고 남는 분야 낱말('공공기관 프로그램 SI, SM') — 전체 경력 합으로는 확인되지 않는 부분."""
    if _EDU_WORDS.search(text):
        return None
    n = re.search(r"\d+\s*(?:년|\+?\s*years?)", text, re.I)
    head = text[: n.start()] if n and n.start() else ("" if len(text) > 60 else text)
    head = re.sub(r"^\s*(?:지원\s*)?자격(?:\s*요건)?\s*(?:은|는|:)?\s*", "", head)
    head = re.sub(r"[ㆍ•▪●○■□◦*]", " ", head)
    words = [w for w in _YEARS_GENERIC.sub(" ", head).split()
             if len(w) >= 2 and not re.fullmatch(r"으?로는|으?로|에서|학력|기반|관련|이상", w)]
    cut = next((i for i, w in enumerate(words) if re.fullmatch(r"혹은|또는|및|이나|or|and", w, re.I)), len(words))
    words = words[:cut]                                                  # 'A 경험 혹은 그에 준하는' → 'A 경험'
    while words and words[-1] in ("경험", "경력"):
        words.pop()
    out = re.sub(r"\b([A-Z]{2,})\s+(?=[A-Z]{2,}\b)", r"\1·", " ".join(words[:4]))      # 'SI SM' → 'SI·SM'
    return out if 2 <= len(out) <= 20 else None


def score_lines(body: dict) -> list[dict]:
    out = []
    for c in body.get("conditions") or []:
        if c["kind"] == "years":
            code = {"met": "years_ok", "missing": "years_short"}.get(c["status"])
        else:
            code = {"met": "edu_ok", "missing": "edu_short"}.get(c["status"])
        if code and c["line_kind"] == "required":
            out.append({"text": c["text"], "kind": "required", "status": c["status"], "codes": [code]})
    for it in body.get("lines") or []:
        codes = ["stack_match"] if strength(it) == "strong" else ["req_line_match"]
        out.append({"text": it["text"], "kind": it["kind"], "status": it["status"], "codes": codes,
                    "type": it.get("type")})
    return out


def _label(it: dict) -> str:
    return it.get("gist") or gist(it["text"]) or _topic(it)


def is_course(title: str, company: str = "") -> bool:
    """수강생을 모으는 교육과정 공고인가 — 강사·멘토 등 교육기관의 채용은 아니다."""
    if _COURSE_STAFF.search(title):
        return False
    return bool(_COURSE.search(title)) or bool(_EDU_ORG.search(company) and _COURSE_HINT.search(title))


def judge(body: dict, row: dict, p: dict, *, score_fn: Callable, strict: tuple[float, str] | None,
          model: str | None) -> dict:
    """build_view 결과(+ line_guide) + 공고 행 + 프로필 → 판정 블록. score_fn = ai_check_learn.score.score,
    strict = (연차 미달일 때 떨어진 비율, 근거 이름) 또는 None.
    필수 근거 비율은 강한 근거 1 · 약한 근거 0.5(경험을 묻는 줄이면 0.5 도 '근거 약함' 위험으로 보인다)."""
    lines = body.get("lines") or []
    req = [it for it in lines if it["kind"] == "required" and _counted(it)]
    strong = [it for it in req if strength(it) == "strong"]
    thin = [it for it in req if strength(it) == "weak"]
    req_weak = [it for it in req if weak(it)]
    req_missing = [it for it in req if it["status"] == "missing"]
    excluded = [it for it in lines if it["kind"] == "required" and not _counted(it)]
    conds = [c for c in body.get("conditions") or [] if c["line_kind"] == "required"]
    def kind(t: str) -> str:
        return next((it.get("type") or "hard" for it in lines if it["text"] == t), "hard")
    sc = score_fn(score_lines(body), kind, strict[0] if strict else None)   # 엄격도는 점수에만 — 화면 문구에 % 로 내지 않는다
    score = sc.get("score")
    known = [x for x in score_lines(body) if x["status"] != "unknown"]
    score_known = score_fn(known, kind, strict[0] if strict else None).get("score") if known else None
    coverage = (len(strong) + 0.5 * len(thin)) / len(req) if req else None
    knockouts: list[dict] = []
    risks: list[dict] = []
    cond_risk = False
    short_years = 0
    for c in conds:
        cap = _YEARS_CAP.search(c["text"]) if c["kind"] == "years" else None
        over = (p.get("years") or 0) - int(cap.group(1) or cap.group(2)) if cap else 0
        if over > 0:
            risks.append({"kind": "risk", "code": "over", "hash": c["hash"],
                          "text": f"공고 연차 상한({int(cap.group(1) or cap.group(2))}년)보다 경력이 많아요 — 주니어 자리일 수 있어요"})
            cond_risk = cond_risk or over >= 2
        if c["status"] == "missing":
            if c["kind"] == "edu" and "재학" in c["detail"]:
                knockouts.append({"kind": "knockout", "code": "enroll", "text": f"지원 조건: {c['detail']}", "hash": c["hash"]})
            elif c["kind"] == "years":
                short = (c.get("need") or 0) - (p.get("years") or 0)
                hard_ko = short >= YEARS_KNOCKOUT
                cond_risk = cond_risk or short > 0
                short_years = max(short_years, short)                 # 1년 부족도 '높음' 은 아니다
                note = f" — 요구 연차보다 {short}년 부족해요. 보통 서류에서 걸리는 조건이에요" if short > 0 else ""
                (knockouts if hard_ko else risks).append({"kind": "knockout" if hard_ko else "risk", "code": "years",
                                                          "text": f"지원 조건: {c['detail']}{note}", "hash": c["hash"]})
            else:
                risks.append({"kind": "risk", "code": "cond", "text": f"지원 조건: {c['detail']}", "hash": c["hash"]})
        elif c["kind"] == "years" and c["status"] == "met":
            dom = years_domain(c["text"])
            cond_risk = cond_risk or bool(dom) or (c.get("need") is not None and p.get("years") is not None
                                                   and p["years"] - c["need"] < 1)
            if dom:
                risks.append({"kind": "risk", "code": "domain", "text": f"연차 조건의 분야('{dom}') 경력인지는 확인 못 했어요 — 전체 경력 합으로만 맞췄어요",
                              "hash": c["hash"]})
            elif c.get("need") is not None and p.get("years") is not None and p["years"] - c["need"] < 1:
                risks.append({"kind": "risk", "code": "edge", "text": f"연차가 요구 기준({c['need']}년)과 거의 같아요 — 경계선이에요",
                              "hash": c["hash"]})
    posting_roles = [r for r in row.get("roles") or [] if r and r != "기타"]
    mine = resume_roles(p)
    role_match = None if not posting_roles or not mine else bool(set(posting_roles) & set(mine))
    if role_match is False:
        severe = coverage is None or coverage <= 0.5          # 읽은 필수 요건이 없으면 직무 불일치가 남은 유일한 신호다
        (knockouts if severe else risks).append({
            "kind": "knockout" if severe else "risk", "code": "role",
            "text": f"직무 불일치: 공고는 {'·'.join(posting_roles)}, 이력서는 {'·'.join(mine)} 쪽으로 보여요", "hash": None})
    for it in req_weak[:3]:
        risks.append({"kind": "risk", "code": "req", "text": f"필수 요건 근거 없음: {_label(it)}", "hash": it["hash"]})
    for it in thin[:2]:
        why = (f"'{it['shallow']}'까지 한 문장이 안 보여요. 한 일과 결과 수치를 한 줄 더 쓰세요" if it.get("shallow")
               else "기술 칸에만 보여요. 경력·프로젝트 문장으로 쓰세요")
        risks.append({"kind": "risk", "code": "thin", "text": f"근거 약함: {_label(it)} — {why}", "hash": it["hash"]})
    quotes = [it["quote"]["text"] for it in strong if it.get("quote")]
    if quotes and not any(_RESULT_NUM.search(_DATE.sub(" ", q)) for q in quotes):
        risks.append({"kind": "risk", "code": "nonum", "hash": strong[0]["hash"],
                      "text": "근거 문장에 숫자로 된 결과가 없어요 — 개선 폭·규모·건수를 하나씩 붙이면 서류에서 더 잘 보여요"})
    pref_gap = [it for it in lines if it["kind"] == "preferred" and _counted(it) and weak(it)]
    for it in pref_gap[:1]:
        risks.append({"kind": "risk", "code": "pref", "text": f"우대 사항 근거 없음: {_label(it)}", "hash": it["hash"]})
    caveats: list[dict] = []                # 공고 자체에 대한 주의 — 다른 사유를 밀어내지 않고 끝에 늘 붙는다
    if 0 < len(req) < MIN_REQ_HIGH:
        caveats.append({"kind": "risk", "code": "few", "hash": None,
                      "text": f"공고에서 읽은 필수 요건이 {len(req)}줄뿐이라 판단 근거가 부족해요 — 공고 원문을 확인하세요"})
    has_years = any(c["kind"] == "years" for c in conds)
    senior = not has_years and (p.get("years") or 0) <= 1 and bool(_SENIOR.search(row.get("title") or ""))
    if senior:
        caveats.append({"kind": "risk", "code": "senior", "hash": None,
                      "text": "경력직 공고로 보여요 — 요구 연차를 공고 원문에서 확인하세요"})
    plus = [{"kind": "plus", "code": "strong", "text": f"필수 요건 {len(req)}개 중 {len(strong)}개는 경력·프로젝트 문장에 근거가 있어요",
             "hash": strong[0]["hash"]}] if strong else []
    course = is_course(row.get("title") or "", row.get("company_name") or "")
    if course:
        caveats.append({"kind": "risk", "code": "course", "hash": None,
                        "text": "채용이 아니라 교육과정(수강생 모집) 공고로 보여요 — 서류 통과를 판정하지 않아요"})
    if course or (not req and not knockouts):
        band = "none"
    elif knockouts or (score_known is not None and score_known < LOW_SCORE) or (req and len(req_missing) / len(req) >= 0.5):
        band = "low"
    elif (score is None or score >= 75) and (coverage is None or coverage >= 0.8) and not cond_risk \
            and len(req) >= MIN_REQ_HIGH and not senior and not req_weak:     # 근거 없는 필수 요건이 하나라도 있으면 높음 아님
        band = "high"
    else:
        band = "mid"
    label = LABELS[band]
    if course:
        label = "판정 보류 · 교육과정 공고"
    elif band == "none" and short_years > 0:               # 요건은 못 읽었어도 확인된 불리한 사실은 제목에 남긴다
        label = f"요건 판정 보류 · 연차 {short_years}년 부족은 확인됐어요"
    chips = list(dict.fromkeys(row.get("stacks") or []))
    if not req and chips:
        mine_n = len(body.get("stacks_met") or [])
        risks.append({"kind": "plus" if mine_n * 2 >= len(chips) else "risk", "code": "stacks", "hash": None,
                      "text": f"참고: 공고 기술 {len(chips)}개 중 {mine_n}개가 이력서에 보여요 — 필수 요건을 못 읽어 판정에는 쓰지 않았어요"})
    room = REASONS_MAX - len(plus)
    seen: set[str] = set()
    uniq = [r for r in knockouts + risks if not (r["text"] in seen or seen.add(r["text"]))]
    if band not in ("mid", "none"):                  # 주의 사유는 '높음을 막았을 때'만 — 즉시 탈락 판정을 흐리지 않게
        caveats = []
    if body.get("prose"):
        caveats.append({"kind": "risk", "code": "prose", "hash": None,
                        "text": "공고 자격요건이 한 문단이라 쉼표·문장 단위로 나눠 읽었어요 — 원문과 다를 수 있어요"})
    shown = uniq[:max(room, RISKS_MIN)] + caveats
    return {"band": band, "label": label, "score": score if req else None, "parts": sc.get("parts") if req else None,
            "required": {"total": len(req), "met": len(strong), "thin": len(thin), "weak": len(req_weak)},
            "excluded": [{"hash": it["hash"], "type": it.get("type"), "text": _label(it)} for it in excluded],
            "roles": {"posting": posting_roles, "resume": mine, "match": role_match,
                      "guessed": not p.get("roles") and bool(mine)},
            "reasons": shown + plus, "basis": BASIS, "ver": SCREEN_VER, "scorer": sc.get("ver"), "model": model,
            "strict_source": strict[1] if strict else None}


# 문장으로 못 메우는 줄의 '경험이 없다면' — 주제별 손으로 해 보는 두 걸음(결과물이 곧 근거 문장이 된다).
PATHS: tuple[tuple[re.Pattern, str, tuple[str, str]], ...] = (
    (re.compile(r"rtos|real[\s-]*time|실시간|low\s*power|저전력", re.I), "실시간·저전력",
     ("FreeRTOS 예제로 태스크·큐를 써서 주기 작업 두 개를 나눠 돌린다",
      "슬립 모드 전후 소비전류와 응답 지연을 재서 README에 표로 남긴다")),
    (re.compile(r"embedded|임베디드|firmware|펌웨어|mcu", re.I), "임베디드",
     ("STM32·Arduino 보드로 센서 값을 읽어 UART로 내보내는 펌웨어를 C로 짠다",
      "인터럽트·타이머로 주기를 바꿔 보고 지연 측정값을 README에 남긴다")),
    (re.compile(r"machine\s*learning|머신\s*러닝|deep\s*learning|딥러닝", re.I), "머신러닝",
     ("scikit-learn으로 공개 데이터 분류 모델을 학습하고 교차검증 점수를 낸다",
      "모델 두 개를 같은 데이터로 비교해 고른 이유와 지표를 README에 쓴다")),
    (re.compile(r"signal\s*processing|\bdsp\b|신호\s*처리", re.I), "신호 처리",
     ("NumPy·SciPy로 잡음 섞인 신호에 FFT 와 저역통과 필터를 걸어 본다",
      "필터 전후 그래프와 차단 주파수를 고른 이유를 정리한다")),
    (re.compile(r"kubernetes|쿠버네티스|k8s", re.I), "쿠버네티스",
     ("kind·minikube로 클러스터를 띄워 앱을 Deployment·Service로 배포한다",
      "롤링 업데이트와 오토스케일을 시험하고 명령·결과를 기록한다")),
    (re.compile(r"kafka|카프카", re.I), "Kafka",
     ("Docker Compose로 Kafka를 띄워 생산자·소비자를 하나씩 만든다",
      "소비자를 죽였다 살려 중복·유실을 재현하고 막은 방법을 기록한다")),
    (re.compile(r"\baws\b|gcp|azure|클라우드|cloud", re.I), "클라우드",
     ("프리티어로 앱을 서버·관리형 DB에 배포한다",
      "보안 그룹·최소 권한 설정과 한 달 비용을 정리한다")),
)


def learning_path(it: dict) -> list[dict]:
    """못 메우는 줄의 공부 걸음(line_guide study step 모양). 주제를 모르면 지어내지 않고 정직하게 한 걸음만."""
    hit = next(((topic, steps) for rx, topic, steps in PATHS if rx.search(it["text"])), None)
    if not hit and it.get("stacks_missing"):
        s = it["stacks_missing"][0]
        hit = (s, (f"{s} 공식 문서의 시작 예제를 끝까지 돌려 작은 결과물을 만든다",
                   "그 결과물에 공고 줄이 묻는 일 하나를 더하고, 막힌 곳과 고친 방법을 README에 남긴다"))
    if not hit:
        return [{"kind": "check", "ref": f"path:{it['hash']}:0", "path": None, "links": [],
                 "text": "이 요건은 단기간에 메우기 어려워요 — 비슷한 직무의 다른 공고를 먼저 보거나 지원을 다시 생각해 보세요."}]
    topic, (first, second) = hit
    steps = [("hands", first), ("hands", second),
             ("check", f"끝낸 결과물을 '[무엇]을 {josa(topic, '으로', '로')} 만들어 [측정값]' 문장으로 이력서 프로젝트 칸에 적는다")]
    return [{"kind": k, "ref": f"path:{it['hash']}:{i}", "path": None, "links": [], "text": t} for i, (k, t) in enumerate(steps)]


_ROLE = re.compile(r"맡|담당|설계|주도|직접|리드|구현|개발했|만들었|작성|도입|lead|owned|designed|built", re.I)
_WHY = re.compile(r"위해|때문|대신|비교|선택|도입|해결|줄이|개선", re.I)


def first_question(quote: str, stack: str | None) -> str:
    """기술 꼬리 질문의 첫 문장 — 인용 문장에 없는 것부터 묻는다: 본인 역할 → 고른 이유 → 결과 측정."""
    short = quote if len(quote) <= 60 else quote[:59] + "…"
    if not _ROLE.search(quote):
        return f"이력서의 '{short}' — 이 일에서 본인이 직접 결정하거나 만든 부분은 어디까지였나요?"
    if stack and not _WHY.search(quote):
        return f"이력서의 '{short}' — 왜 {josa(stack, '이었', '였')}나요? 함께 검토한 대안은 무엇이었나요?"
    return f"이력서의 '{short}' — 이 결과를 어떻게 측정했고, 다시 한다면 무엇을 바꾸겠어요?"


def _qid(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12]


LADDER = ("다른 방법은 무엇을 검토했고, 왜 그걸 골랐나요?",
          "가장 막혔거나 실패했던 순간과 그때 한 일은요?",
          "규모(사용자·데이터)가 10배가 되면 무엇부터 바뀌나요?")


def ladder(stacks: list[str]) -> list[str]:
    """꼬리 질문 사다리 — 그 줄의 기술이 있으면 그 기술로(이유 → 실패 → 규모), 없으면 일반 사다리."""
    if not stacks:
        return list(LADDER)
    s = stacks[0]
    return [f"{josa(s, '을', '를')} 고른 이유와, 함께 검토한 대안은 무엇이었나요?",
            f"{josa(s, '을', '를')} 쓰다 장애나 실패가 난 적이 있나요? 원인을 어떻게 찾았나요?",
            f"{s} 쪽 부하가 10배가 되면 무엇부터 바꾸겠어요?"]


_CERT = re.compile(r"자격증|기사\b|기사\(|certif|license", re.I)
_KNOW = re.compile(r"지식|이해|개념|knowledge|understanding|familiar|concept", re.I)
_PAREN = re.compile(r"\(([^)]{2,40})\)")


_DOMAIN = re.compile(r"^(.{2,30}?)\s*(?:등\s*)?(?:관련\s*)?도메인", re.I)


def verify_question(it: dict) -> dict:
    """서류에서 약한 줄 하나의 검증 질문 — 자격증 줄은 취득 계획, 지식 줄은 개념 + 적용 예, 나머지는 해 본 일."""
    text = it["text"]
    if _CERT.search(text):
        m = _PAREN.search(text)
        name = m.group(1) if m else "이 자격증"
        return {"q": f"{name}이 이력서에 없는데, 취득 계획이나 대신 보여 줄 역량이 있나요?",
                "tip": "시험 회차·취득 예정 시기를 말하고, 같은 지식을 실무에서 쓴 예로 대신 보이세요.",
                "follow": ["그 지식을 실제 업무에서 쓴 적이 있나요?", "취득 전까지 무엇으로 빈자리를 메우겠어요?"]}
    dom = _DOMAIN.search(text)
    if dom:
        area = dom.group(1).strip(" ·,") or "이 분야"
        return {"q": f"{josa(area, '에', '에')} 관심을 갖게 된 계기와, 직접 찾아보거나 써 본 서비스 사례 하나를 말해 주세요.",
                "tip": f"{area} 쪽 서비스 하나를 골라 사용자 문제 → 그 회사의 해법 → 내가 만든다면 바꿀 점 순서로 답하세요.",
                "follow": ["그 분야에서 가장 어려운 기술 문제는 무엇이라고 보나요?", "지원하는 회사 서비스를 써 보고 느낀 점은요?"]}
    t = _topic(it)
    if _KNOW.search(text):
        t = re.sub(r"\s*기초 지식$", "", t)
        return {"q": f"{t}의 핵심 개념을 설명하고, 직접 적용해 본 예를 하나 들어 주세요.",
                "tip": f"{t}의 정의 → 왜 필요한지 → 내가 써 본 곳(없으면 해 본 실습) 순서로 1분 안에 답하세요.",
                "follow": [f"{josa(t, '을', '를')} 이 회사 제품에 쓴다면 어디에 쓰겠어요?", "헷갈렸거나 틀렸던 부분은 무엇이었나요?"]}
    what = t if t.endswith("경험") else f"{t} 경험"
    return {"q": f"이력서에 {what}이 잘 안 보이는데, 관련해서 해 본 일이 있나요?",
            "tip": f"{josa(t, '과', '와')} 가장 가까운 일을 먼저 말하고, 지금 무엇을 어떻게 익히는 중인지 구체적으로 이어 가세요.",
            "follow": [f"{t}에서 가장 어렵다고 생각하는 부분은 무엇인가요?", "다시 한다면 무엇을 다르게 하겠어요?"]}


def interview(body: dict, verdict: dict | None = None) -> list[dict]:
    """면접 예상 질문 — 서류에서 약한 필수·우대 줄은 검증 질문, 근거 있는 경력·프로젝트 줄은 그 기술의 꼬리 질문 사다리,
    태도 줄(soft)은 컬처핏, 직무가 다르면 지원 동기 질문. 질문마다 id(연습 표시 열쇠)와 나온 줄의 hash."""
    lines = body.get("lines") or []
    out: list[dict] = []
    roles = (verdict or {}).get("roles") or {}
    if roles.get("match") is False and lines:
        first = next((x for x in lines if x["kind"] == "required"), lines[0])
        out.append({"id": _qid("motive", first["hash"]), "hash": first["hash"], "line_kind": first["kind"], "kind": "verify",
                    "q": f"지금까지 {'·'.join(roles['resume'])} 일을 해 오셨는데, 왜 {'·'.join(roles['posting'])} 직무에 지원했나요?",
                    "tip": "옮기려는 이유를 지금까지 한 일과 이어서 말하고, 이미 시작한 준비(공부·프로젝트)를 구체적으로 보이세요.",
                    "follow": ["이 직무에서 가장 부족하다고 느끼는 부분은요?", "입사 후 3개월 동안 무엇을 익히겠어요?"]})
    for it in [x for x in lines if x["kind"] == "required" and _counted(x) and weak(x)][:Q_VERIFY]:
        out.append({"id": _qid("verify", it["hash"]), "hash": it["hash"], "line_kind": it["kind"], "kind": "verify",
                    **verify_question(it)})
    for it in [x for x in lines if x["status"] == "met" and x.get("evidence_only") and _counted(x)][:Q_SKILL]:
        s = ", ".join(it["stacks_met"][:2]) or _topic(it)
        if it.get("shallow"):
            out.append({"id": _qid("skill", it["hash"]), "hash": it["hash"], "line_kind": it["kind"], "kind": "verify",
                        "q": f"{josa(s, '으로', '로')} {josa(it['shallow'], '을', '를')} 직접 해 본 적이 있나요? 무엇을 보고 무엇을 바꿨는지 말해 주세요.",
                        "tip": f"{it['shallow']}은 깊이를 확인하는 질문이에요 — 본 지표 하나, 바꾼 것 하나, 결과 수치 하나로 답하세요.",
                        "follow": ["그때 가장 오래 걸린 쿼리는 무엇이었나요?", "바꾼 뒤 무엇으로 개선을 확인했나요?"]})
            continue
        out.append({"id": _qid("skill", it["hash"]), "hash": it["hash"], "line_kind": it["kind"], "kind": "verify",
                    "q": f"이력서 기술 칸에 {josa(s, '이', '가')} 있는데, 핵심 개념을 설명하고 실제로 써 본 예를 하나 들어 주세요.",
                    "tip": f"기술 칸에만 적힌 {josa(s, '은', '는')} 면접관이 가장 먼저 확인해요 — 개념 한 줄, 쓴 곳 한 곳, 결과 하나로 답하세요.",
                    "follow": [f"{josa(s, '을', '를')} 쓰다 막힌 적이 있나요?", f"{s} 대신 쓸 수 있는 것과 차이는요?"]})
    for it in [x for x in lines if x["kind"] == "preferred" and _counted(x) and weak(x)][:Q_PREF]:
        out.append({"id": _qid("verify", it["hash"]), "hash": it["hash"], "line_kind": it["kind"], "kind": "verify",
                    **verify_question(it)})
    met = [x for x in lines if x["status"] == "met" and _counted(x) and strength(x) == "strong"]
    met.sort(key=lambda x: x["kind"] != "required")
    quoted: set[str] = set()
    for it in met:
        quote = it["quote"]["text"]
        if quote in quoted or len(quoted) >= Q_TECH:
            continue
        quoted.add(quote)
        stack = next((x for x in it.get("stacks_met") or [] if techcanon.mentioned(quote, [x])), None)
        q = first_question(quote, stack)
        out.append({"id": _qid("tech", it["hash"]), "hash": it["hash"], "line_kind": it["kind"], "kind": "tech", "q": q,
                    "tip": "상황 → 내가 한 일 → 숫자로 본 결과 순서로 1분 안에 답하세요.", "follow": ladder(it.get("stacks_met") or [])})
    for it in [x for x in lines if x.get("type") == "soft" and SOFT.search(x["text"])][:Q_CULTURE]:
        out.append({"id": _qid("culture", it["hash"]), "hash": it["hash"], "line_kind": it["kind"], "kind": "culture",
                    "q": f"공고에 '{it['text'][:60]}'라고 있어요. 이에 맞는 경험을 하나 들려주세요.",
                    "tip": "상황·과제·행동·결과(STAR)로, 의견이 갈렸던 순간과 그 뒤 달라진 점을 넣으세요.",
                    "follow": ["그때 다른 사람은 어떻게 반응했나요?", "지금이라면 다르게 할 점은요?"]})
    return out
