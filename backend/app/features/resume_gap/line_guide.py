"""공고 줄 길잡이 — 자격요건·우대 줄마다 '필요한 것 · 내 경험에서 끄집어내기 · 이력서에 쓰는 법 · 경험이 없다면(공부)'.

대표 2026-12-09: "자격조건 하고 우대사항이 가장 중요 … 필요한 부분도 지목해 주고, 어떻게 공부하고 어떻게 이력서를 쓸지도"
+ "공부하면 되니깐 그 부분은 어떻게 끄집어낼 수 있을지" — 값은 **이미 한 일을 끄집어내는 것**이다. 그래서 블록 순서는
① 필요한 것(한 문장) ② 내 경험에서 끄집어내기(가까운 내 이력서 줄 + 숨은 사실을 묻는 질문) ③ 이력서에 쓰는 법(본보기 문장 —
가까운 줄이 있으면 '이 줄을 이렇게 바꿔 보세요') ④ 경험이 없다면(공부 순서 기초 → 손으로 → 확인 질문, 접어 둔다).

전부 코드다(모델 없음, 같은 입력이면 같은 답). 숫자·회사·기술을 지어내지 않는다 — 숫자 자리는 `[측정값]`, 무엇 자리는
`[무엇]` 빈칸이다. 회원이 질문에 적은 답과 인용 줄을 문장으로 합치는 것은 **화면(브라우저)의 코드**가 한다 — 답은 서버·모델로
가지 않는다(이력서 쓰기 폼으로만 간다). 여기 문장들은 화면 문구라 '해야 해요' 같은 지시 대신 권유로 쓴다.
"""
from __future__ import annotations

import re

from app.features.resume_fit import profile as prof_mod
from app.features.resume_fit import techcanon
from app.features.resume_gap import templates

GUIDE_VER = "lg1"
M = templates.M                    # [측정값]
W = "[무엇]"
DRAW_MAX = 3
Q_MAX = 4
STUDY_MAX = 4
DRAW_SECTIONS = ("career", "project", "intro")
_SEC_ORDER = {s: i for i, s in enumerate(DRAW_SECTIONS)}

SOFT = re.compile(r"협업|커뮤니케이션|소통|문서화|리더십|주도|책임감|태도|성장|학습|공유|코드\s*리뷰|애자일|스크럼|"
                  r"teamwork|communication|collaborat", re.IGNORECASE)

# (공고 줄 낱말, 동사, 결과 자리) — 앞에서부터 처음 맞는 것. 결과 자리에는 빈칸만 둔다.
_VERBS: tuple[tuple[re.Pattern, str, str], ...] = (
    (re.compile(r"튜닝|최적화|개선|성능"), "개선", f"{W} 시간 {M} → {M}"),
    (re.compile(r"배포|deploy|ci\s*/?\s*cd", re.IGNORECASE), "배포", f"배포 시간 {M} → {M}"),
    (re.compile(r"운영|운용|관리|장애|모니터링"), "운영", f"운영 기간 {M} · 장애 대응 {M}건"),
    (re.compile(r"설계|아키텍처|모델링"), "설계", f"{W} 를 고른 이유와 결과 {M}"),
    (re.compile(r"구축|도입|마이그레이션|전환"), "구축", f"걸린 기간 {M} · 바뀐 것 {M}"),
    (re.compile(r"테스트|test", re.IGNORECASE), "테스트", f"테스트 {M}개 · 찾은 버그 {M}건"),
    (re.compile(r"자동화"), "자동화", f"손으로 하던 {W} {M}분 → {M}분"),
    (re.compile(r"분석|데이터"), "분석", f"다룬 데이터 {M}건 · 찾은 것 {W}"),
)
_DEFAULT_VERB = ("개발", f"결과 {M}")

# 기술 열쇠 → (가까운 기술 열쇠, 가까운 낱말). '그 기술은 없지만 그 곁의 일을 했다'를 찾는 표 — 손으로 썼다.
RELATED: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "linux": (("docker", "nginx", "aws", "gcp", "azure", "kubernetes", "jenkins", "githubactions"),
              ("배포", "운영", "서버", "ci/cd", "인프라", "ssh", "쉘", "shell", "ubuntu", "centos", "리눅스")),
    "docker": (("kubernetes", "githubactions", "jenkins", "linux"), ("배포", "컨테이너", "이미지", "ci/cd")),
    "kubernetes": (("docker", "aws", "gcp", "azure", "linux"), ("배포", "컨테이너", "운영", "오토스케일")),
    "aws": (("docker", "linux", "terraform", "kubernetes", "gcp", "azure"), ("배포", "클라우드", "서버", "인프라", "ec2", "s3", "rds")),
    "gcp": (("docker", "linux", "terraform", "aws", "azure"), ("배포", "클라우드", "서버", "인프라")),
    "azure": (("docker", "linux", "terraform", "aws", "gcp"), ("배포", "클라우드", "서버", "인프라")),
    "terraform": (("aws", "gcp", "azure"), ("인프라", "클라우드", "자동화")),
    "nginx": (("linux", "docker"), ("프록시", "배포", "서버", "https", "로드 밸런")),
    "jenkins": (("githubactions", "docker"), ("ci/cd", "배포", "빌드", "자동화")),
    "githubactions": (("jenkins", "docker"), ("ci/cd", "배포", "빌드", "자동화")),
    "kafka": (("rabbitmq", "redis"), ("이벤트", "메시지", "비동기", "큐", "스트림")),
    "rabbitmq": (("kafka", "redis"), ("이벤트", "메시지", "비동기", "큐")),
    "redis": (("mysql", "postgresql"), ("캐시", "세션", "응답 시간")),
    "elasticsearch": (("mysql", "postgresql"), ("검색", "색인", "로그")),
    "springsecurity": (("spring", "springboot"), ("인증", "인가", "로그인", "jwt", "권한", "oauth")),
    "spring": (("springboot", "java", "kotlin", "jpa"), ("api", "서버", "백엔드")),
    "springboot": (("spring", "java", "kotlin", "jpa"), ("api", "서버", "백엔드")),
    "jpa": (("springboot", "mysql", "postgresql"), ("엔티티", "쿼리", "orm")),
    "mysql": (("postgresql", "mariadb", "jpa"), ("쿼리", "인덱스", "db", "튜닝")),
    "postgresql": (("mysql", "mariadb", "jpa"), ("쿼리", "인덱스", "db", "튜닝")),
    "sql": (("mysql", "postgresql"), ("쿼리", "집계", "db")),
    "react": (("typescript", "javascript", "nextjs", "vue"), ("화면", "프론트", "컴포넌트", "ui")),
    "vue": (("typescript", "javascript", "react"), ("화면", "프론트", "컴포넌트", "ui")),
    "typescript": (("javascript", "react", "vue", "nodejs"), ("타입", "프론트", "화면")),
    "python": (("django", "fastapi", "flask", "pandas"), ("스크립트", "자동화", "데이터", "크롤")),
    "java": (("spring", "springboot", "kotlin"), ("서버", "백엔드", "api")),
    "kotlin": (("java", "spring", "springboot", "android"), ("서버", "앱")),
    "git": (("githubactions",), ("브랜치", "리뷰", "pr", "협업")),
}

# 기술 열쇠 → 숨은 사실을 끌어내는 질문 [(id, 질문, 예시, 문장 틀)]. 틀의 {a} 자리에 회원의 답이 들어간다(화면 코드가 합친다).
QUESTIONS: dict[str, list[tuple[str, str, str, str]]] = {
    "linux": [("os", "그 배포는 어느 OS 서버였나요?", "예: Ubuntu 22.04, Amazon Linux", "{a} 서버에서"),
              ("access", "직접 접속해서 로그를 보거나 서비스를 재시작한 적이 있나요? 무엇으로 했나요?",
               "예: SSH 접속 후 systemctl restart, tail 로 로그 확인", "{a}"),
              ("incident", "장애가 났을 때 무엇으로 원인을 찾았나요?", "예: journalctl, top, df", "장애 때 {a} 로 원인 확인"),
              ("scope", "서버 몇 대를, 얼마 동안 맡았나요?", f"예: 서버 {M}대 · {M}개월", "{a} 운영")],
    "docker": [("what", "무엇을 이미지로 만들었나요? Dockerfile 을 직접 썼나요?", "예: 정산 API 이미지, Dockerfile 직접 작성", "{a}"),
               ("run", "어디에서, 무엇으로 띄웠나요?", "예: 개발 서버에서 docker compose 로", "{a}"),
               ("fix", "컨테이너가 안 뜨거나 느렸을 때 무엇을 고쳤나요?", "예: 이미지 크기 줄이기, 헬스체크 추가", "{a}")],
    "kubernetes": [("where", "클러스터는 어디였나요? 직접 만들었나요, 있던 것을 썼나요?", "예: EKS, 사내 클러스터", "{a} 에서"),
                   ("objects", "직접 쓴 것은 무엇인가요?", "예: Deployment·Service YAML, Helm 차트", "{a} 작성"),
                   ("trouble", "Pending·CrashLoopBackOff 같은 상태를 직접 풀어 본 적이 있나요?", "예: 리소스 요청값 조정", "{a}")],
    "aws": [("services", "직접 만지거나 설정한 서비스는 무엇이었나요?", "예: EC2, RDS, S3", "{a} 사용"),
            ("who", "콘솔·코드 중 무엇으로, 내가 직접 했나요?", "예: 콘솔에서 보안 그룹 설정", "{a}"),
            ("cost", "비용이나 권한(IAM)을 다룬 일이 있나요?", f"예: 월 비용 {M} 확인, 최소 권한 정책", "{a}")],
    "kafka": [("role", "생산자·소비자 중 어느 쪽 코드를 썼나요?", "예: 주문 이벤트 소비자", "{a} 구현"),
              ("fail", "메시지가 중복되거나 빠진 적이 있나요? 어떻게 막았나요?", "예: 멱등 키, 오프셋 수동 커밋", "{a}"),
              ("volume", "하루에 오간 메시지 양을 알 수 있나요?", f"예: 하루 {M}건", "{a}")],
    "redis": [("use", "무엇을 Redis 에 두었나요?", "예: 조회 캐시, 세션, 순위표", "{a}"),
              ("expire", "만료 시간이나 캐시를 지우는 때를 직접 정했나요?", "예: 데이터 수정 시 키 삭제", "{a}"),
              ("effect", "넣기 전·후로 무엇이 달라졌나요?", f"예: 응답 시간 {M} → {M}", "{a}")],
    "springsecurity": [("auth", "로그인·인증을 어떤 방식으로 만들었나요?", "예: JWT, 세션, OAuth 로그인", "{a} 인증"),
                       ("filter", "필터나 권한 설정을 직접 고친 적이 있나요?", "예: 관리자 경로 권한 분리", "{a}"),
                       ("bug", "인증 때문에 막혔던 요청을 직접 풀어 본 적이 있나요?", "예: CORS·CSRF 설정", "{a}")],
    "jpa": [("entity", "어떤 엔티티·연관관계를 직접 설계했나요?", "예: 주문–주문상품 1:N", "{a}"),
            ("n1", "쿼리가 너무 많이 나간 적이 있나요? 어떻게 줄였나요?", "예: fetch join, batch size", "{a}"),
            ("effect", "줄이기 전·후 쿼리 수나 시간을 알 수 있나요?", f"예: 쿼리 {M}개 → {M}개", "{a}")],
    "mysql": [("slow", "느린 쿼리를 직접 찾아 고친 적이 있나요?", "예: 실행 계획 보고 인덱스 추가", "{a}"),
              ("size", "다룬 테이블은 얼마나 컸나요?", f"예: {M}만 건", "{a}"),
              ("effect", "고치기 전·후 시간을 알 수 있나요?", f"예: {M}초 → {M}초", "{a}")],
    "react": [("screen", "React 로 만든 화면은 무엇이었나요?", "예: 주문 목록·상세 화면", "{a}"),
              ("state", "서버 데이터·상태를 무엇으로 다뤘나요?", "예: React Query, Redux", "{a}"),
              ("effect", "성능이나 사용성을 고친 것이 있나요?", f"예: 첫 화면 시간 {M} → {M}", "{a}")],
    "git": [("flow", "브랜치·PR은 어떤 규칙으로 썼나요?", "예: main 보호, PR 리뷰 후 머지", "{a}"),
            ("conflict", "충돌을 풀거나 되돌린 일이 있나요?", "예: revert 로 배포 되돌림", "{a}")],
    "githubactions": [("pipe", "자동으로 돌게 만든 일은 무엇이었나요?", "예: 푸시마다 테스트, 태그 시 배포", "{a}"),
                      ("fix", "파이프라인이 깨졌을 때 직접 고쳤나요?", "예: 캐시 설정으로 빌드 시간 줄임", "{a}")],
    "elasticsearch": [("index", "무엇을 색인했고, 매핑·분석기를 직접 정했나요?", "예: 상품명, nori 분석기", "{a}"),
                      ("query", "검색 결과를 직접 고친 적이 있나요?", "예: 동의어 사전, 가중치", "{a}")],
    "nginx": [("conf", "설정 파일을 직접 썼나요? 무엇을 위해서였나요?", "예: 리버스 프록시, HTTPS 인증서", "{a}"),
              ("fix", "설정 때문에 생긴 문제를 고친 적이 있나요?", "예: 502 오류, 업로드 크기 제한", "{a}")],
}
QUESTIONS["jenkins"] = QUESTIONS["githubactions"]
QUESTIONS["gcp"] = QUESTIONS["azure"] = [(i, q.replace("RDS, S3", "Cloud Run, Cloud SQL"), h.replace("EC2, RDS, S3", "관리형 서비스"), f)
                                         for i, q, h, f in QUESTIONS["aws"]]
QUESTIONS["postgresql"] = QUESTIONS["mariadb"] = QUESTIONS["sql"] = QUESTIONS["mysql"]
QUESTIONS["vue"] = [(i, q.replace("React", "Vue"), h.replace("React Query, Redux", "Pinia, Vuex"), f) for i, q, h, f in QUESTIONS["react"]]

_SOFT_Q = [("team", "함께 일한 사람은 몇 명이었고, 그중 내 역할은 무엇이었나요?", f"예: 백엔드 {M}명 중 정산 담당", "{a}"),
           ("align", "의견이 갈렸거나 일정이 꼬였을 때 내가 직접 조율한 일이 있나요?", "예: API 모양을 프론트와 맞춤", "{a}"),
           ("trace", "회의록·문서·코드 리뷰처럼 남은 기록이 있나요?", f"예: 리뷰 {M}건, 설계 문서", "{a} 를 남김")]
_PLAIN_Q = [("where", "이 줄과 가장 가까운 일을 한 곳은 어디인가요?", "예: 결제 서비스, 졸업 프로젝트", "{a} 에서"),
            ("scope", "그때 다룬 양이나 범위는 어느 정도였나요?", f"예: 하루 요청 {M}건, 사용자 {M}명", "{a}"),
            ("mine", "그 일에서 내가 직접 정하거나 고친 것은 무엇인가요?", "예: 재시도 규칙을 직접 정함", "{a}")]

# 확인 질문(공부의 마지막 걸음) — guide 의 gap_check 가 없을 때.
CHECKS: dict[str, str] = {
    "linux": "서비스가 멈췄을 때 어디부터 보는지 순서대로(프로세스 → 로그 → 디스크·메모리 → 포트) 말할 수 있나요?",
    "docker": "이미지와 컨테이너의 차이, 컨테이너가 바로 꺼지는 흔한 이유 두 가지를 말할 수 있나요?",
    "kubernetes": "Pod 가 Pending 일 때와 CrashLoopBackOff 일 때 각각 무엇부터 보나요?",
    "aws": "보안 그룹과 IAM 정책이 각각 무엇을 막는지 말할 수 있나요?",
    "kafka": "소비자를 다시 띄우면 어디서부터 다시 읽는지, 같은 메시지가 두 번 오면 어떻게 하는지 말할 수 있나요?",
    "redis": "캐시의 데이터가 DB 와 달라지는 경우 하나와 막는 방법을 말할 수 있나요?",
    "springsecurity": "요청 하나가 지나가는 필터 순서와, 인증과 인가의 차이를 말할 수 있나요?",
    "jpa": "N+1 쿼리가 왜 생기는지와 줄이는 방법 두 가지를 말할 수 있나요?",
}

def _verb(text: str) -> tuple[str, str]:
    for rx, v, res in _VERBS:
        if rx.search(text or ""):
            return v, res
    return _DEFAULT_VERB


def _key(name: str) -> str:
    return techcanon.key(name) if name else ""


def _keys_of(text: str) -> set[str]:
    return {k for _, _, k in techcanon.claimed(techcanon.norm(text or ""))}


def _join(names: list[str]) -> str:
    return "·".join(names)


# 자리(곳)인 기술 — 'Linux 에서 운영했습니다'(도구인 기술은 'Kafka 로').
PLACE_KEYS = frozenset({"linux", "aws", "gcp", "azure", "kubernetes", "windows", "unix"})


def has_final(word: str) -> bool | None:
    """마지막 소리에 받침이 있는가. 한글은 글자로, 영문은 끝소리로(l=ㄹ 은 None — '로' 쪽), 모르면 False."""
    c = word.rstrip()[-1:]
    if "가" <= c <= "힣":
        jong = (ord(c) - 0xAC00) % 28
        return None if jong == 8 else jong > 0
    low = word.rstrip().lower()
    if low.endswith("l"):
        return None
    return low in _FINAL_WORDS or low.endswith(("m", "n", "ng", "k", "b", "p", "d"))


_FINAL_WORDS = frozenset({"git", "c#", "jit"})       # 끝 t·# 를 받침으로 읽는 이름(UART·REST 는 '트'라 받침 없음)


def josa(word: str, with_final: str, without: str) -> str:
    """word 에 받침에 맞는 조사를 붙인다 — josa('Git', '으로', '로') = 'Git으로', josa('MySQL', '이', '가') = 'MySQL이'."""
    f = has_final(word)
    if with_final == "으로":
        return word + ("으로" if f else "로")
    return word + (with_final if f or (f is None and with_final != "으로") else without)


def _with(name: str) -> str:
    """'Linux에서' / 'Kafka로' — 기술 이름 뒤 조사(받침에 맞춰 붙여 쓴다)."""
    return f"{name}에서" if _key(name.split("·")[0]) in PLACE_KEYS else josa(name, "으로", "로")


_LIST_LINE = re.compile(r"^\s*(?:기술|사용\s*기술|기술\s*스택|스택|stack|tech|skills?)\s*[:：]", re.IGNORECASE)
_HANGUL_RUN = re.compile(r"[가-힣]")


def is_list_line(text: str) -> bool:
    """'기술: Java, MySQL' 같은 목록 줄 — 한 일을 말하지 않아서 끄집어낼 줄·고쳐 쓸 줄로 쓰지 않는다."""
    if _LIST_LINE.search(text or ""):
        return True
    low = techcanon.norm(text or "")
    spans = techcanon.claimed(low)
    rest = low
    for a, b, _ in sorted(spans, reverse=True):
        rest = rest[:a] + rest[b:]
    return len(spans) >= 2 and len(_HANGUL_RUN.findall(rest)) < 6


def line_kind(it: dict) -> str:
    """'stack'(기술 이름이 있는 줄) · 'soft'(협업·커뮤니케이션 같은 줄) · 'plain'(그 밖)."""
    if it.get("stacks_missing") or it.get("stacks_met") or it.get("stacks_alt"):
        return "stack"
    return "soft" if SOFT.search(it.get("text") or "") else "plain"


def _main_stacks(it: dict) -> list[str]:
    if it.get("status") == "missing" and it.get("stacks_missing"):
        return list(it["stacks_missing"])
    if it.get("evidence_only") and it.get("stacks_met"):
        return list(it["stacks_met"])
    return list(it.get("stacks_missing") or it.get("stacks_met") or it.get("stacks_alt") or [])


# ── ② 내 경험에서 끄집어내기 — 가까운 내 이력서 줄 ──────────────────────

def near_lines(it: dict, p: dict, secs: dict, *, limit: int = DRAW_MAX) -> list[dict]:
    """공고 줄과 가까운 내 이력서 줄(경력·프로젝트·소개) ≤limit — 같은 기술(4) · 곁의 기술(3) · 곁의 낱말(2) · 겹친 낱말(1).
    점수 2 미만은 버린다. 순서: 점수 → 경력·프로젝트·소개 → 줄 순서. 글은 지금 판에서 다시 꺼낸다(화면에만)."""
    own = {_key(s) for s in (it.get("stacks_met") or []) + (it.get("stacks_missing") or []) + (it.get("stacks_alt") or [])}
    own.discard("")
    near_keys: set[str] = set()
    words: list[str] = []
    for k in own:
        ks, ws = RELATED.get(k, ((), ()))
        near_keys.update(ks)
        words.extend(w for w in ws if w not in words)
    near_keys -= own
    verb_words = [w for w in ("운영", "배포", "설계", "구축", "튜닝", "개선", "테스트", "자동화", "장애", "모니터링", "트래픽", "대용량")
                  if w in (it.get("text") or "") and w not in words]
    words.extend(verb_words)
    ltok = prof_mod.tokens(it.get("text") or "")
    scored = []
    for i, ln in enumerate(p.get("lines") or []):
        sec = ln.get("section")
        if sec not in _SEC_ORDER or is_list_line(ln.get("text") or ""):
            continue
        low = techcanon.norm(ln.get("text") or "")
        ks = _keys_of(ln.get("text") or "")
        hit_own = sorted(ks & own)
        hit_near = sorted(ks & near_keys)
        hit_words = [w for w in words if w in low and not any(w in techcanon.display(k).lower() for k in hit_own + hit_near)]
        overlap = len(prof_mod.tokens(ln.get("text") or "") & ltok)
        score = 4 * len(hit_own) + 3 * len(hit_near) + 2 * len(hit_words) + overlap
        if score < 2:
            continue
        hits = [techcanon.display(k) for k in hit_own + hit_near] + hit_words
        scored.append(((-score, _SEC_ORDER[sec], i), ln, hits[:4]))
    out = []
    for _, ln, hits in sorted(scored, key=lambda t: t[0]):
        t = prof_mod.line_text(secs, ln["section"], ln["line_no"])
        if t and not any(o["text"] == t for o in out):
            out.append({"section": ln["section"], "text": t, "hits": hits})
        if len(out) >= limit:
            break
    return out


def questions(it: dict, kind: str, near: list[dict]) -> list[dict]:
    """숨은 사실을 묻는 질문 2–4개(코드 틀). 가까운 줄이 있으면 첫 질문이 그 줄을 짚는다."""
    stacks = _main_stacks(it)
    out: list[dict] = []
    if kind == "soft":
        base = _SOFT_Q
    elif kind == "stack" and stacks:
        k = _key(stacks[0])
        s = stacks[0]
        base = QUESTIONS.get(k) or [
            ("where", f"{josa(s, '을', '를')} 써 본 곳이 있나요? 어느 일·프로젝트에서, 무엇을 만들 때였나요?", "예: 정산 API 를 만들 때", "{a}"),
            ("did", f"그때 {josa(s, '으로', '로')} 직접 한 일은 무엇이었나요? 설정·코드·운영 중 어디까지요?", "예: 설정 파일을 직접 쓰고 배포", "{a}"),
            ("effect", "그 결과로 무엇이 달라졌나요? 숫자를 알면 같이 적어 보세요.", f"예: 응답 시간 {M} → {M}", "{a}")]
        if near and it.get("status") != "met":
            hits = [h for h in near[0]["hits"] if _key(h) != k][:2]
            if hits:
                out.append({"id": "near", "q": f"이력서의 {_join(hits)} 일을 할 때 {s} 도 같이 다뤘나요? 무엇을 했나요?",
                            "hint": "예: 그 서버에 직접 접속해 설정을 바꿈", "frame": "{a}"})
    else:
        base = _PLAIN_Q
    for qid, q, hint, frame in base:
        if len(out) >= Q_MAX:
            break
        out.append({"id": qid, "q": q, "hint": hint, "frame": frame})
    return out


# ── ① 필요한 것 ─────────────────────────────────────────────

_FACTS = ((re.compile(r"트래픽|대용량|동시|tps|rps", re.IGNORECASE), "다룬 양(초당 요청·하루 데이터 크기)과 기간"),
          (re.compile(r"운영|운용"), "운영한 기간과 맡은 범위"),
          (re.compile(r"설계|아키텍처"), "설계한 것과 그렇게 고른 이유"),
          (re.compile(r"리드|리더|주도"), "이끈 사람 수와 정한 일"))


def _fact_hint(text: str, kind: str) -> str:
    if kind == "soft":
        return "함께 일한 사람 수·내 역할·직접 조율한 일 하나"
    for rx, f in _FACTS:
        if rx.search(text or ""):
            return f
    return "그 일을 한 곳·기간·결과 한 가지"


INTEREST = re.compile(r"도메인|관심", re.I)
ACTIVITY = re.compile(r"블로그|오픈\s*소스|open\s*source|기여|발표|컨퍼런스|세미나|스터디|커뮤니티|기고|강연", re.I)


def need_text(it: dict, kind: str, near: list[dict]) -> str:
    """필요한 것 — 코드로 만든 한 문장."""
    st = it.get("status")
    text = (it.get("text") or "").strip()
    verb, _ = _verb(text)
    if st == "met" and not it.get("evidence_only"):
        return "이미 근거가 있어요 — 아래 내 이력서 줄이 이 공고 줄을 보여 줘요."
    if st != "met" and ACTIVITY.search(text):
        return "이력서에 블로그·오픈소스·발표 같은 활동이 안 보여요 — 글이나 기여 링크가 있다면 한 줄로 적어 두세요."
    if it.get("shallow"):
        s = _join(it.get("stacks_met") or []) or "이 기술"
        return f"{josa(s, '은', '는')} 경력에 보이지만 '{it['shallow']}'까지 한 문장은 안 보여요 — 한 일과 결과(수치)를 한 줄 더 쓰세요."
    if it.get("evidence_only"):
        s = _join(it.get("stacks_met") or [])
        return f"{josa(s, '을', '를')} 실제로 쓴 일 한 줄 — 기술 칸에는 있지만 경력·프로젝트 줄에 쓴 곳이 안 보여요."
    if st == "unknown":
        if it.get("type") == "info":
            return "근무 조건·전형 안내 같은 줄이에요. 이력서로 채울 것은 없고, 지원 전에 조건만 확인하세요."
        if kind == "soft" or (it.get("type") == "soft" and SOFT.search(text)):
            return f"태도·일하는 방식을 묻는 줄이라 면접에서 확인해요. '{_fact_hint(text, kind)}' 같은 일을 한 줄 적어 두면 좋아요."
        if INTEREST.search(text):
            return "관심을 보여 줄 한 줄이 안 보여요 — 관련 프로젝트·글·직접 써 본 서비스 하나를 적어 두세요."
        what = it.get("gist") or text[:40]
        hint = _fact_hint(text, kind)
        if near:
            return f"{what} — 가까운 줄은 있지만 이 요건을 직접 보여 주진 않아요. 아래 내 줄에 '{hint}'을 더해 보세요."
        return f"{what} — 이력서에서 '{hint}' 같은 사실을 찾지 못했어요."
    miss = list(it.get("stacks_missing") or [])
    s = _join(miss) if miss else "이 일"
    if it.get("partial") and it.get("stacks_met"):
        return f"{josa(s, '을', '를')} 실제로 다룬 일 한 줄 — {josa(_join(it['stacks_met']), '은', '는')} 보이지만 {josa(s, '은', '는')} 이력서에 안 보여요."
    raw = [h for h in (near[0]["hits"] if near else []) if _key(h) not in {_key(m) for m in miss}]
    tech = [h for h in raw if _key(h) in techcanon.ALIASES]
    hits = (tech or raw)[:3]
    if hits and miss:
        return f"{s} {verb} 경험 — 이력서에 {josa(_join(hits), '은', '는')} 보이지만 {_with(miss[0])} 직접 {verb}한 일이 안 보여요."
    if miss:
        return f"{_with(s)} 직접 {verb}한 일 — 이력서에 {josa(s, '이', '가')} 안 보여요."
    return f"이 줄에 맞는 일 — 이력서에 '{_fact_hint(text, kind)}' 가 안 보여요."


# ── ③ 이력서에 쓰는 법 ─────────────────────────────────────────

def write_block(it: dict, kind: str, near: list[dict]) -> dict:
    """본보기 문장(빈칸 그대로) + 가까운 줄이 있으면 그 줄을 고쳐 쓰는 문장. 숫자·회사는 넣지 않는다."""
    text = it.get("text") or ""
    verb, result = _verb(text)
    stacks = _main_stacks(it)
    s = _join(stacks[:2])
    if it.get("shallow"):
        d = it["shallow"]
        model = f"{josa(d, '으로', '로')} {W}을 확인하고 {W}을 바꿔 {M}ms → {M}ms 로 줄였습니다."
        tail = f"{josa(d, '으로', '로')} {W} 확인 · {W} 변경 · {M}ms → {M}ms"
    elif kind == "soft":
        model = f"{W} 를 하며 {W} 팀과 {W} 를 맞춰 {W} 를 정했습니다 — 리뷰 {M}건 · 문서 {M}개."
        tail = f"함께 {W} 를 맞춰 {W} 를 정함 · 결과 {M}"
    elif s:
        model = f"{_with(s)} {W}을 {verb}했습니다 — {result}."
        tail = f"{_with(s)} {W}을 직접 {verb} · {result}"
    else:
        model = f"{W}을 {verb}했습니다 — {result}."
        tail = f"{W}을 직접 {verb} · {result}"
    src = near[0] if near else None
    rewrite = f"{src['text'].rstrip(' .')} — {tail}." if src else None
    return {"model": model, "rewrite": rewrite, "from": {"section": src["section"], "text": src["text"]} if src else None,
            "stacks": stacks[:4]}


# ── ④ 경험이 없다면(공부) ───────────────────────────────────────

def study_block(it: dict, kind: str, project: dict | None = None) -> dict:
    """2–4 걸음: 기초 → 손으로 해 보기 → 확인 질문(+ 더 읽기). 협업 같은 줄은 공부 대신 '보여 주는 법'."""
    if kind == "soft":
        return {"soft": True, "steps": [
            {"kind": "basics", "text": "형용사(원활한·적극적인) 대신 한 일로 — '누구와, 무엇을 맞췄는지'를 한 줄로 적어 보세요.", "links": []},
            {"kind": "hands", "text": f"코드 리뷰 횟수·쓴 문서 개수처럼 셀 수 있는 것을 {M} 자리에 넣어 보세요.", "links": []},
            {"kind": "check", "text": "의견이 갈린 일 하나와 어떻게 정했는지를 30초로 말해 보세요(면접에서 자주 물어요).", "links": []}]}
    stacks = _main_stacks(it)
    k = _key(stacks[0]) if stacks else ""
    learn = list(it.get("learn") or [])
    steps: list[dict] = []
    docs = next((x for x in learn if x.get("kind") == "docs"), None)
    first = docs or next((x for x in learn if x.get("kind") in ("guide", "roles", "book", "lecture")), None)
    if first:
        steps.append({"kind": "basics", "ref": first["ref"], "path": first.get("path"),
                      "text": f"{first['title']}" + (f" — {first['check']}" if first.get("check") and first.get("kind") != "guide" else ""),
                      "links": list(first.get("links") or [])[:2]})
    elif k in templates.OFFICIAL_DOCS:
        d = templates.OFFICIAL_DOCS[k]
        steps.append({"kind": "basics", "ref": f"docs:{re.sub(r'[^a-z0-9]', '', k)[:60]}", "text": f"{d['title']} — {d['check']}",
                      "links": [{"title": t, "url": u} for t, u in d["links"][:2]]})
    drill = next((x for x in learn if x.get("kind") == "guide" and x.get("drill")), None)
    if drill:
        steps.append({"kind": "hands", "ref": drill["ref"], "text": drill["drill"], "links": []})
    elif project:
        steps.append({"kind": "hands", "ref": project["id"],
                      "text": f"{project['title']} — {(project.get('build') or [''])[0]}".rstrip(" —"), "links": []})
    elif stacks:
        _, t = templates.pick(k, [])
        steps.append({"kind": "hands", "ref": f"tpl:{k}", "links": [],
                      "text": f"{t['title'].replace('{stack}', stacks[0])} — {t['build'][0].replace('{stack}', stacks[0])}"})
    chk = next((x for x in learn if x.get("kind") == "guide" and x.get("check")), None)
    if chk:
        steps.append({"kind": "check", "ref": chk["ref"], "text": chk["check"], "links": []})
    elif stacks:
        steps.append({"kind": "check", "links": [],
                      "text": CHECKS.get(k) or f"{josa(stacks[0], '으로', '로')} 한 일을 30초 안에 말로 설명할 수 있나요 — 무엇을, 왜, 결과는?"})
    used = {s.get("ref") for s in steps}
    more = next((x for x in learn if x.get("kind") in ("book", "lecture") and x["ref"] not in used and x.get("path")), None)
    if more and len(steps) < STUDY_MAX:
        steps.append({"kind": "more", "ref": more["ref"], "path": more["path"], "text": more["title"], "links": []})
    if len(steps) < 2 and not stacks:                                # 기술 없는 줄 — 공부보다 사실 찾기
        steps = [{"kind": "basics", "text": f"이 줄이 묻는 것: {_fact_hint(it.get('text') or '', kind)}. 했던 일 중 가장 가까운 것을 골라 보세요.", "links": []},
                 {"kind": "check", "text": "그 일을 무엇을·왜·결과 순서로 30초 안에 말해 보세요.", "links": []}]
    return {"soft": False, "steps": steps[:STUDY_MAX]}


# ── 한 줄 · 여러 줄 ─────────────────────────────────────────

def build(it: dict, p: dict | None, secs: dict, project: dict | None = None) -> dict:
    """줄 하나의 길잡이. p 가 없으면(이력서 판 없음) 가까운 줄 없이."""
    kind = line_kind(it)
    met = it.get("status") == "met" and not it.get("evidence_only")
    near = [] if met or not p else near_lines(it, p, secs)
    return {"ver": GUIDE_VER, "kind": kind, "need": need_text(it, kind, near),
            "proof": it.get("quote") if met else None,
            "draw": {"lines": near, "questions": [] if met else questions(it, kind, near)},
            "write": None if met else write_block(it, kind, near),
            "study": {"soft": False, "steps": []} if met else study_block(it, kind, project),
            "ai": None}


def attach(lines: list[dict], projects: list[dict], p: dict | None, secs: dict) -> None:
    """줄마다 guide 칸을 단다(제자리). 프로젝트 틀은 그 줄을 덮는 것(공부의 '손으로 해 보기')."""
    by_id = {pr["id"]: pr for pr in projects or []}
    for it in lines:
        pr = by_id.get(it.get("project") or "")
        it["guide"] = build(it, p, secs, pr)


# ── 검사(테스트·AI 검증이 같이 쓴다) ──────────────────────────────

_BRACKETS = re.compile(r"\[[^\]]*\]")


def invented_number(text: str, allowed: str = "") -> bool:
    """빈칸([…]) 밖에 숫자가 있나 — allowed 글(인용한 내 이력서 줄·공고 줄)에 있던 숫자는 된다."""
    bare = _BRACKETS.sub("", text or "")
    ok = set(re.findall(r"\d+", allowed or ""))
    return any(n not in ok for n in re.findall(r"\d+", bare))


def has_blank(text: str) -> bool:
    return M in (text or "") or W in (text or "")
