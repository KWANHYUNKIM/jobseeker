"""R5 리뷰(2026-12-09) — 줄 문법(D1·D4·H1)·신입 받는 햇수 줄(D2)·짧은 표기(D3)·함의(D5)·칩 밖 기술(D6)·짧은 줄(D7)·
전자정부 표준프레임워크 별칭·첫 호출 속도(트라이 정규식·줄 캐시·prepare/finish). DB·네트워크 없음.

사례는 R5_review_ranking 의 표와 probe.py·probe2.py, R5_review_frontend_qa H1 의 여섯 줄에서 그대로 옮겼다."""
from __future__ import annotations

import copy
import random
import re

import pytest

from app.features.resume_fit import profile as P
from app.features.resume_fit import ranking as R
from app.features.resume_fit import techcanon as T
from app.features.resume_fit.service import build_profile

VOCAB = ["Java", "Kotlin", "Spring", "Spring Boot", "JPA", "MySQL", "AWS", "EC2", "S3", "Git", "Docker", "Kubernetes",
         "Go", "RDBMS", "SQL", "C", "C#", "C++", "TypeScript", "Elasticsearch", "Python", "GitHub Actions", "GitHub",
         "React", "Redis", "Kafka", "Rust"]


def prof(stacks: list[str], **over) -> dict:
    p = {"stacks": stacks, "years": 3, "entry": False, "roles": [], "regions": [], "edu": "", "tokens": set()}
    p.update(over)
    p["stacks_lc"] = {s.lower() for s in stacks}
    return p


def built(career: str, skill: str, edu: str = "", project: str = "") -> dict:
    return build_profile({"intro": "", "career": career, "project": project, "skill": skill, "edu": edu}, None, VOCAB)


def line(text: str, chips: list[str], p: dict) -> dict:
    return R.analyze_line(text, posting_stacks=chips, prof=p)


# ── D1 / H1: '/'·'등'·'같은' 이 줄 전체를 '하나만'으로 만들지 않는다 ────────────────

@pytest.mark.parametrize("text,chips,mine,hidden", [
    # R5_review_ranking 표(이력서는 Java·Docker)
    ("CI/CD 구축 및 Docker, Kubernetes 운영 경험", ["Docker", "Kubernetes"], ["Java", "Docker"], ["Kubernetes"]),
    ("TCP/IP 이해와 Java, Go 경험", ["Java", "Go"], ["Java", "Docker"], ["Go"]),
    ("Java 혹은 Kotlin, Spring Boot 필수", ["Java", "Kotlin", "Spring Boot"], ["Java", "Docker"], ["Spring Boot"]),
    ("Java 등 JVM 언어와 Kubernetes 경험", ["Java", "Kubernetes"], ["Java", "Docker"], ["Kubernetes"]),
    # R5_review_frontend_qa H1(이력서는 앞에 적힌 기술 하나만)
    ("CI/CD 파이프라인 구축 및 Kubernetes, Docker 운영 경험", [], ["Docker"], ["Kubernetes"]),
    ("RESTful API 설계/개발 경험 (Java, Spring Boot, JPA)", [], ["Java"], ["Spring Boot", "JPA"]),
    ("TCP/IP 이해와 Go, Rust 개발 경험", [], ["Go"], ["Rust"]),
    ("Java 또는 Kotlin 경험, 그리고 Kubernetes 운영 경험", [], ["Java"], ["Kubernetes"]),
    ("React 같은 SPA 프레임워크와 TypeScript 경험", [], ["React"], ["TypeScript"]),
])
def test_and_groups_are_not_hidden_by_or_markers(text, chips, mine, hidden):
    x = line(text, chips, prof(mine))
    assert x["status"] == "missing" and "stack_partial" in x["codes"], x
    assert [T.key(s) for s in x["stacks_missing"]] == [T.key(s) for s in hidden]


def test_h1_row6_example_list_with_deung_is_any_of():
    # 판단: 'A, B 등을 활용한' 은 예시 나열 — 'Java, Kotlin 등 JVM 언어' 와 같은 규칙으로 하나면 맞는다(QA 가 '논쟁' 으로 단 줄).
    x = line("Kafka, Redis 등을 활용한 대용량 처리 경험", [], prof(["Kafka"]))
    assert x["status"] == "met" and x["or_line"] and x["stacks_missing"] == [] and x["stacks_alt"] == ["Redis"]


@pytest.mark.parametrize("text", ["Java 또는 Kotlin 사용 경험", "Spring/Spring Boot 경험", "RDBMS(MySQL 등) 사용 경험",
                                  "Git 등 형상관리 도구 사용 경험", "React/Vue 중 하나 이상 경험", "Java/Spring 기반 개발",
                                  "Python, Kotlin 또는 Java 경험", "Oracle, MySQL 등 RDBMS 경험"])
def test_any_of_lines_still_need_one(text):
    p = prof(["Java", "Spring Boot", "MySQL", "Git", "React", "Docker"])
    x = line(text, [], p)
    assert x["status"] == "met", (text, x)


def test_true_partial_and_full_lines():
    p = prof(["JPA", "Docker"])
    assert line("JPA, QueryDSL 사용 경험", ["JPA", "QueryDSL"], p)["stacks_missing"] == ["QueryDSL"]
    assert line("Docker 및 Kubernetes 운영 경험", [], p)["stacks_missing"] == ["Kubernetes"]
    assert line("Kotlin & Spring 경험", [], prof(["Kotlin"]))["stacks_missing"] == ["Spring"]


def test_is_or_line_scope():
    assert R.is_or_line("Java/Kotlin 경험") and R.is_or_line("Java, Kotlin 중 하나")
    for t in ("CI/CD 구축 및 Docker, Kubernetes", "TCP/IP 이해와 Java, Go 경험", "UI/UX 와 React 경험"):
        assert not R.is_or_line(t), t


# ── D4: 기술 바로 뒤 괄호는 예시 ──────────────────────────────────

def test_parenthesis_after_tech_is_examples():
    x = line("AWS(EC2, S3) 운영 경험", ["AWS", "EC2", "S3"], prof(["AWS", "EC2"]))
    assert x["status"] == "met" and x["stacks_missing"] == [] and "S3" in x["stacks_alt"]
    y = line("AWS(EC2, S3) 운영 경험", ["AWS", "EC2", "S3"], prof(["Python"]))
    assert y["status"] == "missing" and y["stacks_missing"] == ["AWS"]             # 예시는 빠진 것으로 보이지 않는다
    z = line("Node.js(Express, NestJS) 경험", ["Express"], prof(["NestJS"]))
    assert z["status"] == "met"


# ── D2: 신입을 받는 햇수 줄 ──────────────────────────────────────

@pytest.mark.parametrize("text", ["신입 또는 경력 2년 이상", "경력 3년 이상 (신입 가능)"])
def test_entry_accepting_years_line_is_never_short(text):
    p1 = built("B사 2023.06 ~ 2024.12\n- Java 개발", "Java")
    assert p1["years"] == 1 and not p1["entry"]
    x = line(text, [], p1)
    assert x["status"] == "met" and "years_short" not in x["codes"] and "entry_ok" in x["codes"]
    assert line("경력 3년 이상", [], p1)["codes"] == ["years_short"]           # 신입 언급 없는 줄은 그대로
    assert "years_short" in line("신입 불가, 경력 3년 이상", [], p1)["codes"]


# ── D3: 짧은 표기는 기술 문맥일 때만 ─────────────────────────────────

@pytest.mark.parametrize("text", ["C사에서 Java 개발", "R&D 센터에서 근무", "A/B/C 등급 관리", "신규 서비스 go-live 리딩",
                                  "go/no-go 판단", "TS 회로 설계 문서화", "ES 모듈 정리", "let's go to market"])
def test_short_aliases_do_not_match_prose(text):
    keys = {k for _, _, k in T.claimed(T.norm(text))}
    assert not keys & {"c", "r", "golang", "typescript", "elasticsearch"}, (text, keys)


def test_short_aliases_resume_side():
    m = P.StackMatcher(VOCAB + ["R"])
    assert m.find("C사에서 Java 개발") == ["Java"]
    assert m.find("R&D 센터, A/B/C 등급") == []
    assert m.find("신규 서비스 go-live 리딩, Python 개발") == ["Python"]
    assert m.find("TS 회로 설계, ES 모듈 정리") == []


@pytest.mark.parametrize("text,key", [("C 언어 개발 경험", "c"), ("C/C++ 개발 경험", "c"), ("Go 언어로 서버 개발", "golang"),
                                      ("Go로 서버 개발", "golang"), ("Java, Go 경험", "golang"), ("MSA 우대 (Go)", "golang"),
                                      ("R 또는 Python 데이터 분석", "r"), ("TS로 프론트 개발", "typescript")])
def test_short_aliases_in_tech_context(text, key):
    assert key in {k for _, _, k in T.claimed(T.norm(text))}


def test_es_is_not_elasticsearch_but_c_and_csharp_stay_apart():
    assert T.key("ES") != T.key("Elasticsearch")
    pc = built("G사 2020.01 ~ 2024.01\n- C# 으로 Unity 툴 개발", "C#")
    assert line("C 언어 개발 경험", ["C"], pc)["status"] == "missing"
    pcc = built("G사 2020.01 ~ 2024.01\n- C/C++ 펌웨어 개발", "C, C++")
    assert "C" in pcc["stacks"] and "C++" in pcc["stacks"]
    assert line("C# 개발 경험", ["C#"], pcc)["status"] == "missing"


# ── D5: 함의(가진 쪽만) ─────────────────────────────────────────

def test_implications_ec2_to_aws_and_rdb_to_sql():
    pe = built("C사 2020.01 ~ 2024.01\n- EC2, S3, RDS 로 서비스 운영\n- MySQL 쿼리 튜닝", "EC2, S3, MySQL")
    for text, chip in (("AWS 클라우드 운영 경험", "AWS"), ("RDBMS 설계 경험", "RDBMS"), ("SQL 작성 능숙", "SQL"),
                       ("관계형 데이터베이스 설계 경험", "RDBMS"), ("RDBMS 설계 / SQL 작성 능숙", "SQL")):
        assert line(text, [chip], pe)["status"] == "met", text
    # 반대 방향은 없다: AWS 만 쓴 사람에게 EC2 줄은 맞지 않는다
    assert line("EC2 운영 경험", ["EC2"], prof(["AWS"]))["status"] == "missing"


# ── D6: 칩에 없는 줄의 기술도 읽는다 ──────────────────────────────

def test_line_techs_outside_chips_are_gaps_not_unknown():
    pd = prof(["Java", "Docker"])
    k = line("Kotlin 개발 경험", [], pd)
    assert k["status"] == "missing" and k["stacks_missing"] == ["Kotlin"]
    g = line("GitHub Actions CI 경험", [], pd)
    assert g["status"] == "missing" and g["stacks_missing"] == ["GitHub Actions"]


# ── 전자정부 표준프레임워크(대표 확인 2026-12-09) ─────────────────────

@pytest.mark.parametrize("resume", ["전자정부프레임워크 기반 SI 개발", "eGovFrame 3.x 로 개발", "전자정부 표준프레임워크 유지보수",
                                    "표준프레임워크 기반 공공 SI"])
def test_egovframe_spellings_meet_the_line(resume):
    p = built("D사 2019.01 ~ 2024.01\n- " + resume, "Java")
    x = line("전자정부 표준프레임워크 사용 경험", ["Java"], p)
    assert x["status"] == "met", (resume, p["stacks"], x)
    assert T.key("전자정부 표준 프레임워크") == T.key("eGovFrame") == T.key("전자정부프레임워크") == "egovframe"


def test_display_names_round_trip_to_their_key():
    for k in T.ALIASES:
        assert T.key(T.display(k)) == k, k


# ── D7: 기술 이름 하나인 짧은 줄 ───────────────────────────────────

def test_short_bullet_lines_that_are_techs_are_kept():
    assert R.posting_lines("- AWS\n- Go\n- JPA\n- C++\n- Kotlin\n- 짧\n- 우대") == ["AWS", "Go", "JPA", "C++", "Kotlin"]


# ── 속도: 트라이 정규식은 예전 줄줄이 정규식과 같은 것을 차지한다 ─────────────

def test_trie_regex_claims_same_spans_as_plain_alternation():
    plain = re.compile("|".join(T._alt(a) for a in T._ALL))         # 예전 방식(긴 것부터 '|')
    rnd = random.Random(7)
    words = [*T._ALL, "경험", "기반", "및", ",", "/", " ", "(", ")", "등", "javax", "reactor", "c+", "sparkle", "개발"]
    texts = ["자바스크립트, 자바", "Spring Boot와 GitHub Actions", "node.js 와 nodejs", "MySQL, NoSQL, PL/SQL"]
    texts += [" ".join(rnd.choice(words) for _ in range(rnd.randint(1, 12))) for _ in range(400)]
    for t in texts:
        low = T.norm(t)
        assert [(m.start(), m.end()) for m in T._RX.finditer(low)] == [(m.start(), m.end()) for m in plain.finditer(low)], t


def test_line_cache_gives_same_answers():
    p = prof(["Java", "Docker"])
    row = {"stacks": ["Java", "Kubernetes"], "qualifications": "- Java 개발\n- Java 개발\n- Docker, Kubernetes 운영",
           "preferences": "- Java 개발"}
    a = R.analyze_posting(row, p)
    b = R.analyze_posting(row, prof(["Java", "Docker"]))
    assert a == b and a["req"][0] == a["req"][1] and a["req"][0] is not a["req"][1]


def _rows(n: int) -> list[dict]:
    rnd = random.Random(3)
    st = ["Java", "Kotlin", "Spring Boot", "Kafka", "Docker", "Kubernetes", "AWS", "MySQL", "React", "Go"]
    out = []
    for i in range(n):
        a, b = rnd.sample(st, 2)
        out.append({"id": i, "site": "wanted", "pid": str(i), "title": "t", "company_id": i % 37, "company_name": "c",
                    "company_slug": "c", "company_norm": f"회사{i % 37}", "career_min": rnd.choice([None, 0, 2, 5]),
                    "accepts_entry": None, "qualifications": f"- {a}, {b} 개발 경험\n- {a} 또는 {b}\n- 경력 2년 이상",
                    "preferences": f"- {b} 운영", "roles": ["백엔드"], "career_bucket": "1-2년", "region": "서울",
                    "stacks": rnd.sample(st, 4), "status": "active", "status_source": "list", "dday": 5, "deadline": None,
                    "grp": i if i % 4 else max(0, i - 1), "sim": None})
    return out


def test_prepare_finish_with_sims_equals_one_shot_pick():
    rows = _rows(300)
    sims = {r["id"]: (r["id"] * 37 % 100) / 100 for r in rows}
    p = prof(["Java", "Spring Boot", "Docker"], roles=["백엔드"], years=2)
    one = R.pick([{**r, "sim": sims[r["id"]]} for r in rows], copy.deepcopy(p))
    prep = R.prepare(copy.deepcopy(rows), copy.deepcopy(p))
    two = R.finish(prep, p, sims=sims)

    def shape(o: dict) -> list:
        return [(c["position"], c["row"]["id"], c["band"], c["codes"], c["nudge"], c["ranks"]) for c in o["cards"]]
    assert shape(one) == shape(two) and one["n_passed"] == two["n_passed"] and one["filters"] == two["filters"]
    # 벡터가 없을 때(sims={})는 예전 LATERAL 의 NULL 과 같다
    none = R.pick([{**r, "sim": None} for r in rows], copy.deepcopy(p))
    assert shape(none) == shape(R.finish(R.prepare(copy.deepcopy(rows), copy.deepcopy(p)), p, sims={}))
