"""기술 이름 하나 = 열쇠 하나 — 이력서 쪽(profile.StackMatcher)과 공고 쪽(ranking.analyze_line)이 같이 쓰는 별칭 표.

왜(IT_Company `_meetings/resume-ai-review/41_gap_plan.md` step 0-2, R4_gap_ranking §1-2): 'Spring Boot' 와 'SpringBoot',
'JS' 와 'JavaScript', '스프링부트' 와 'Spring Boot' 를 글자로만 견주면 가진 기술이 '이력서에 안 보여요'로 나온다(거짓 빈칸).

- `key(name)`  — 소문자 · NFKC · 공백/점/하이픈/밑줄을 뺀 꼴을 별칭 표에 넣어 본 열쇠. 표에 없으면 그 꼴 그대로가 열쇠다.
- `spellings(name)` — 글 안에서 찾아볼 표기들(소문자). 열쇠가 같은 모든 별칭 + 이름 자체.
- 한 글자·흔한 낱말과 겹치는 별칭(예: '깃', 'go' 의 한글 '고')은 넣지 않는다 — 거짓 '맞음'도 거짓 빈칸만큼 나쁘다.

표는 손으로 고친다(사람 판정 세트에서 거짓 빈칸이 나오면 여기에 한 줄). DB `tech_alias` 와 합치는 것은 다음 단계.
"""
from __future__ import annotations

import functools
import re
import unicodedata

# 열쇠 → 별칭(열쇠 자신은 적지 않아도 된다). 별칭은 소문자 · 띄어쓰기 그대로 적는다(찾을 때 쓰는 표기다).
ALIASES: dict[str, tuple[str, ...]] = {
    "javascript": ("javascript", "js", "자바스크립트", "ecmascript"),
    "typescript": ("typescript", "ts", "타입스크립트"),
    "java": ("java", "자바"),
    "kotlin": ("kotlin", "코틀린"),
    "python": ("python", "파이썬", "python3"),
    "golang": ("go", "golang", "go lang", "고랭", "go 언어", "go언어"),
    "c": ("c", "c언어", "c 언어"),
    "r": ("r", "r언어", "r 언어"),
    "csharp": ("c#", "csharp", "c sharp", "씨샵"),
    "cpp": ("c++", "cpp", "씨쁠쁠"),
    "springboot": ("spring boot", "springboot", "spring-boot", "스프링부트", "스프링 부트"),
    "spring": ("spring", "spring framework", "스프링", "스프링 프레임워크"),
    "jpa": ("jpa", "spring data jpa", "hibernate"),
    "nodejs": ("node.js", "nodejs", "node js"),
    "nestjs": ("nest.js", "nestjs", "nest js"),
    "react": ("react", "react.js", "reactjs", "리액트"),
    "reactnative": ("react native", "react-native", "reactnative", "리액트 네이티브"),
    "vue": ("vue", "vue.js", "vuejs"),
    "nextjs": ("next.js", "nextjs", "next js"),
    "angular": ("angular", "angularjs", "앵귤러"),
    "django": ("django", "장고"),
    "flask": ("flask", "플라스크"),
    "fastapi": ("fastapi", "fast api"),
    "postgresql": ("postgresql", "postgres", "postgre", "포스트그레스", "포스트그레스큐엘"),
    "mysql": ("mysql", "마이에스큐엘"),
    "mariadb": ("mariadb", "maria db"),
    "mssql": ("mssql", "ms sql", "sql server", "ms-sql"),
    "oracle": ("oracle", "oracle db", "오라클"),
    "mongodb": ("mongodb", "mongo", "몽고db", "몽고디비"),
    "redis": ("redis", "레디스"),
    "elasticsearch": ("elasticsearch", "elastic search", "엘라스틱서치", "엘라스틱 서치"),
    "kafka": ("kafka", "apache kafka", "카프카"),
    "rabbitmq": ("rabbitmq", "rabbit mq"),
    "docker": ("docker", "도커"),
    "kubernetes": ("kubernetes", "k8s", "쿠버네티스"),
    "aws": ("aws", "amazon web services", "아마존 웹 서비스"),
    "gcp": ("gcp", "google cloud", "google cloud platform"),
    "azure": ("azure", "microsoft azure", "애저"),
    "terraform": ("terraform", "테라폼"),
    "jenkins": ("jenkins", "젠킨스"),
    "githubactions": ("github actions", "github action", "gh actions"),
    "git": ("git", "깃허브", "github", "gitlab"),
    "linux": ("linux", "리눅스"),
    "graphql": ("graphql", "graph ql"),
    "pytorch": ("pytorch", "파이토치", "torch"),
    "tensorflow": ("tensorflow", "텐서플로", "텐서플로우"),
    "swift": ("swift", "스위프트"),
    "flutter": ("flutter", "플러터"),
    "android": ("android", "안드로이드"),
    "ios": ("ios",),
    "unity": ("unity", "unity3d", "유니티"),
    "unrealengine": ("unreal engine", "unreal", "ue4", "ue5", "언리얼", "언리얼 엔진"),
    "spark": ("spark", "apache spark", "스파크"),
    "airflow": ("airflow", "apache airflow", "에어플로우"),
    "hadoop": ("hadoop", "하둡"),
    "nginx": ("nginx", "엔진엑스"),
    "rust": ("rust", "러스트"),
    "html": ("html", "html5"),
    "css": ("css", "css3"),
    "tailwindcss": ("tailwind", "tailwindcss", "tailwind css"),
    "sql": ("sql",),
    # 2026-12-09 R5_review_ranking D5 · 대표 확인("전자정부 표준프레임워크" 가 '?' 로 나오던 것)
    "rdbms": ("rdbms", "rdb", "관계형 db", "관계형db", "관계형 데이터베이스", "관계형데이터베이스"),
    "ec2": ("ec2", "aws ec2", "amazon ec2"),
    "s3": ("s3", "aws s3", "amazon s3"),
    "rds": ("rds", "aws rds", "amazon rds"),
    "awslambda": ("aws lambda", "amazon lambda"),
    "egovframe": ("egovframe", "egov frame", "egovframework", "egov framework", "egov", "e-gov",
                  "전자정부프레임워크", "전자정부 프레임워크", "전자정부 표준프레임워크", "전자정부 표준 프레임워크",
                  "전자정부표준프레임워크", "전자정부 표준프레임웍", "전자정부프레임웍", "표준프레임워크", "표준 프레임워크",
                  "egov 표준프레임워크"),
    "mybatis": ("mybatis", "my batis", "마이바티스", "ibatis", "아이바티스"),
    "querydsl": ("querydsl", "query dsl", "쿼리dsl"),
    "springsecurity": ("spring security", "springsecurity", "스프링 시큐리티", "스프링시큐리티"),
    "springbatch": ("spring batch", "springbatch", "스프링 배치", "스프링배치"),
    "jquery": ("jquery", "제이쿼리"),
    "jsp": ("jsp",),
    "tomcat": ("tomcat", "apache tomcat", "톰캣"),
    "nexacro": ("nexacro", "넥사크로"),
    "websquare": ("websquare", "웹스퀘어"),
}

# 'git' 열쇠에 github·gitlab 을 둔 까닭: 공고의 'Git 경험' 줄을 'GitHub 로 협업' 이력서가 증명한다. 반대 방향(공고가 GitHub
# Actions 를 말할 때)은 githubactions 가 따로 있어 그쪽 열쇠가 먼저 잡힌다(긴 표기가 이긴다 — spellings 정렬).

_SQUASH = re.compile(r"[\s.\-_]+")


def _squash(s: str) -> str:
    return _SQUASH.sub("", unicodedata.normalize("NFKC", s or "").strip().lower())


_BY_FORM: dict[str, str] = {}
for _k, _al in ALIASES.items():
    _BY_FORM[_squash(_k)] = _k
    for _a in _al:
        _BY_FORM.setdefault(_squash(_a), _k)


@functools.lru_cache(maxsize=65536)
def key(name: str) -> str:
    """기술 이름 → 열쇠. 'Spring Boot' · 'SpringBoot' · '스프링부트' → 'springboot'."""
    f = _squash(name)
    return _BY_FORM.get(f, f)


def spellings(name: str) -> tuple[str, ...]:
    """글에서 찾아볼 표기(소문자) — 긴 것부터. 이름 자체도 넣는다(표에 없는 기술)."""
    k = key(name)
    out = {unicodedata.normalize("NFKC", name or "").strip().lower(), *ALIASES.get(k, ())}
    out.discard("")
    return tuple(sorted(out, key=lambda s: (-len(s), s)))


def same(a: str, b: str) -> bool:
    return key(a) == key(b)


_DISPLAY = {"javascript": "JavaScript", "typescript": "TypeScript", "golang": "Go", "csharp": "C#", "cpp": "C++",
            "springboot": "Spring Boot", "nodejs": "Node.js", "nestjs": "NestJS", "reactnative": "React Native",
            "nextjs": "Next.js", "postgresql": "PostgreSQL", "mysql": "MySQL", "mariadb": "MariaDB", "mssql": "MS SQL",
            "mongodb": "MongoDB", "elasticsearch": "Elasticsearch", "rabbitmq": "RabbitMQ", "aws": "AWS", "gcp": "GCP",
            "githubactions": "GitHub Actions", "graphql": "GraphQL", "pytorch": "PyTorch", "tensorflow": "TensorFlow",
            "ios": "iOS", "unrealengine": "Unreal Engine", "html": "HTML", "css": "CSS", "tailwindcss": "Tailwind CSS",
            "sql": "SQL", "jpa": "JPA", "fastapi": "FastAPI", "c": "C", "r": "R", "rdbms": "RDBMS", "ec2": "EC2",
            "s3": "S3", "rds": "RDS", "awslambda": "AWS Lambda", "egovframe": "전자정부 표준프레임워크",
            "mybatis": "MyBatis", "querydsl": "QueryDSL", "springsecurity": "Spring Security",
            "springbatch": "Spring Batch", "jquery": "jQuery", "jsp": "JSP", "nexacro": "Nexacro",
            "websquare": "WebSquare", "kubernetes": "Kubernetes"}


def display(k: str) -> str:
    """열쇠 → 화면 이름(공고 칩에 표기가 없을 때만 쓴다)."""
    return _DISPLAY.get(k) or (k[:1].upper() + k[1:])


# 하나를 쓰면 다른 하나도 쓴 것 — 'Spring Boot 로 개발' 이력서는 '스프링 기반' 공고 줄의 근거다(반대는 아니다).
IMPLIES: dict[str, tuple[str, ...]] = {
    "springboot": ("spring",),
    "nextjs": ("react",),
    "nestjs": ("nodejs",),
    "reactnative": ("react",),
    "githubactions": ("git",),
    # D5 — 쓴 것이 더 넓은 것을 증명한다(가진 쪽에만 적용).
    "ec2": ("aws",), "s3": ("aws",), "rds": ("aws",), "awslambda": ("aws",),
    "mysql": ("sql", "rdbms"), "postgresql": ("sql", "rdbms"), "oracle": ("sql", "rdbms"), "mariadb": ("sql", "rdbms"),
    "mssql": ("sql", "rdbms"),
    "springsecurity": ("spring",), "springbatch": ("spring",),
}


def have_keys(names) -> set[str]:                                    # noqa: ANN001
    """이력서 기술 이름들 → 열쇠 집합(IMPLIES 로 넓힌 것)."""
    out = {key(n) for n in names if n}
    for k in list(out):
        out.update(IMPLIES.get(k, ()))
    return out


# ── 글에서 찾기 ───────────────────────────────────────────
# 별칭 전부를 한 정규식으로 — 왼쪽부터 겹치지 않게, 같은 자리면 **가장 긴 표기**가 '차지'한다. 그래서 '자바스크립트' 안의
# '자바', 'Spring Boot' 안의 'Spring', 'GitHub Actions' 안의 'GitHub' 이 따로 잡히지 않는다.
# 정규식은 글자 트라이로 만든다(별칭 수백 개를 줄줄이 '|' 로 이으면 자리마다 전부를 시험해 느리다 — 2026-12-09 첫 호출 29초).
# 트라이에서도 자식(더 긴 표기)을 끝맺음보다 먼저 시험하므로 고르는 것은 '가장 긴 표기'로 같다.

_ASCII = re.compile(r"^[\x00-\x7f]+$")
_LB = r"(?<![a-z0-9+#.])"                   # 영문으로 시작하는 표기 — 앞이 영문·숫자·+#. 가 아니어야 한다
_LA = r"(?![a-z0-9+#]|\.[a-z0-9])"          # 영문으로 끝나는 표기 — 'java' 가 'javascript' 안에서 걸리지 않게


def _alt(s: str) -> str:
    e = re.escape(s)
    if _ASCII.match(s):
        return rf"{_LB}{e}{_LA}"
    return e


def _trie_rx(words: list[str]) -> str:
    root: dict = {}
    for w in words:
        node = root
        for ch in w:
            node = node.setdefault(ch, {})
        node[""] = w

    def emit(node: dict) -> str:
        parts = [re.escape(ch) + emit(sub) for ch, sub in sorted((c, n) for c, n in node.items() if c)]
        if "" in node:
            parts.append(_LA if node[""][-1].isascii() else "")     # 끝맺음은 맨 뒤 — 긴 표기가 먼저
        if len(parts) == 1:
            return parts[0]
        return "(?:" + "|".join(parts) + ")"

    return emit(root) if root else "(?!)"


_ALL = sorted({a for k, al in ALIASES.items() for a in (k, *al) if len(a) >= 2 or a in ("c", "r")},
              key=lambda s: (-len(s), s))
_RX = re.compile(_LB + _trie_rx([a for a in _ALL if a[0].isascii()]) + "|" + _trie_rx([a for a in _ALL if not a[0].isascii()]))
_FREE: dict[str, re.Pattern | None] = {}

# D3(R5_review_ranking) — 짧은 표기는 산문과 겹친다('C사', 'R&D', 'A/B/C 등급', 'go-live', 'go/no-go', 'TS 회로').
# 이 표기들은 기술 문맥일 때만 기술로 친다: 줄 전체가 그 이름 · 뒤에 '언어·개발·프로그래밍' 이나 조사 · 괄호 안 홀로 ·
# 바로 옆(쉼표·'/'·'또는'·'및' 사이)에 다른 기술.
SHORT = frozenset({"c", "r", "go", "ts"})
_SHORT_AFTER = re.compile(r"\s*(?:언어|lang(?:uage)?\b|프로그래밍|programming|개발|코딩|coding|기반|"
                          r"(?:로|으로|를|을|와|과|나|이나|및|또는|혹은)(?![가-힣]))")
_SHORT_BAD_EDGE = "-&'’_"
_NEXT_TO = re.compile(r"\s*(?:[,/|+·]|및|또는|혹은|or|and|이나|나|와|과)?\s*")


def _short_ok(low: str, s: int, e: int, others: list[tuple[int, int]]) -> bool:
    prev = low[s - 1] if s > 0 else ""
    nxt = low[e] if e < len(low) else ""
    if not low[:s].strip() and not low[e:].strip(" \t.:;,)"):
        return True                                            # '- Go' 처럼 줄이 그 이름 하나
    if (prev and prev in _SHORT_BAD_EDGE) or (nxt and nxt in _SHORT_BAD_EDGE):
        return False                                           # go-live · no-go · R&D · objective-c
    if re.match(r"\s*\)", low[e:]) and re.search(r"\(\s*$", low[:s]):
        return True                                            # '(Go)'
    for os_, oe in others:
        gap = low[oe:s] if oe <= s else low[e:os_] if os_ >= e else None
        if gap is not None and len(gap) <= 6 and _NEXT_TO.fullmatch(gap):
            return True                                        # 'C/C++', 'Java, Go', 'R 또는 Python'
    if nxt == "/" or prev == "/":
        return False                                           # 'A/B/C' · 'go/no-go' — 옆이 기술이 아니다
    return bool(_SHORT_AFTER.match(low, e))


def norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").lower()


def claimed(low: str) -> list[tuple[int, int, str]]:
    """소문자 글 → [(시작, 끝, 열쇠)] — 표에 있는 기술이 차지한 자리. 짧은 표기(SHORT)는 기술 문맥일 때만."""
    raw = [(m.start(), m.end(), m.group(0)) for m in _RX.finditer(low)]
    if not any(t in SHORT for _, _, t in raw):
        return [(s, e, key(t)) for s, e, t in raw]
    others = [(s, e) for s, e, t in raw if t not in SHORT]
    out = []
    for s, e, t in raw:
        if t in SHORT and not _short_ok(low, s, e, others + [(a, b) for a, b, u in raw if u in SHORT and a != s]):
            continue
        out.append((s, e, key(t)))
    return out


def _free_pattern(name: str) -> re.Pattern | None:
    t = norm(name).strip()
    if t in _FREE:
        return _FREE[t]
    p = None
    if len(t) >= 2 or t in ("c", "r"):
        p = re.compile(_alt(t))
    _FREE[t] = p
    return p


@functools.lru_cache(maxsize=16384)
def _free_info(name: str) -> tuple[str, str, re.Pattern] | None:
    """표에 없는 이름 → (열쇠, 찾을 글자, 정규식). 표에 있거나 너무 짧으면 None."""
    k = key(name)
    if k in ALIASES:
        return None
    p = _free_pattern(name)
    return (k, norm(name).strip(), p) if p is not None else None


def mentioned(text: str, names, *, low: str | None = None, spans=None) -> list[str]:  # noqa: ANN001
    """글 안에 나온 기술 이름(names 중, 넣은 순서대로, 같은 열쇠는 한 번). 표에 있는 기술은 차지한 자리로,
    표에 없는 기술은 낱말 경계로 찾되 다른 기술이 차지한 자리 안의 것은 세지 않는다."""
    low = norm(text) if low is None else low
    spans = claimed(low) if spans is None else spans
    here = {k for _, _, k in spans}
    out: list[str] = []
    seen: set[str] = set()
    for n in names:
        if not n:
            continue
        k = key(n)
        if k in seen:
            continue
        if k in ALIASES:
            hit = k in here
        else:
            p = _free_pattern(n)
            hit = False
            if p is not None and norm(n).strip() in low:
                for m in p.finditer(low):
                    if not any(s <= m.start() and m.end() <= e for s, e, _ in spans):
                        hit = True
                        break
        if hit:
            seen.add(k)
            out.append(n)
    return out


def occurrences(low: str, names, *, spans=None) -> list[tuple[int, int, str, str | None]]:  # noqa: ANN001
    """소문자 글 → [(시작, 끝, 열쇠, 이름|None)] 자리 순 — 표의 기술(이름 None) + 표에 없는 names(공고 칩·내 기술)의 자리.
    다른 자리 안에 든 더 짧은 자리는 뺀다('Spring Cloud' 칩 안의 'Spring')."""
    spans = claimed(low) if spans is None else spans
    occ: list[tuple[int, int, str, str | None]] = [(s, e, k, None) for s, e, k in spans]
    seen: set[str] = set()
    for n in names:
        info = _free_info(n) if n else None
        if info is None or info[0] in seen:
            continue
        k, needle, p = info
        seen.add(k)
        if needle not in low:
            continue
        for m in p.finditer(low):
            occ.append((m.start(), m.end(), k, n))
    if len(occ) > 1:
        occ.sort(key=lambda o: (o[0], -(o[1] - o[0])))
        occ = [o for o in occ if not any((a <= o[0] and o[1] <= b) and (b - a) > (o[1] - o[0]) for a, b, _, _ in occ)]
        # 같은 자리를 두 번 세지 않는다
        dedup, last = [], None
        for o in occ:
            if last and o[0] < last[1]:
                continue
            dedup.append(o)
            last = o
        occ = dedup
    return occ
