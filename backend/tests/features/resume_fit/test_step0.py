"""41_gap_plan step 0 — 거짓 빈칸을 만들던 세 가지: 여러 기술 줄(AND), 표기 차이(별칭), 12줄·160자 자르기. DB·네트워크 없음."""
from __future__ import annotations

from app.features.resume_fit import profile as P
from app.features.resume_fit import ranking as R
from app.features.resume_fit import techcanon as T


def prof(stacks: list[str], **over) -> dict:
    p = {"stacks": stacks, "years": 3, "entry": False, "roles": [], "regions": [], "edu": "", "tokens": set()}
    p.update(over)
    p["stacks_lc"] = {s.lower() for s in stacks}
    return p


# ── 1. 여러 기술을 다 요구하는 줄 ─────────────────────────────

def test_and_line_needs_every_stack():
    x = R.analyze_line("Java, Kotlin 기반 서버 개발 경험", posting_stacks=["Java", "Kotlin"], prof=prof(["Java"]))
    assert x["status"] == "missing" and "stack_partial" in x["codes"]
    assert x["stacks_met"] == ["Java"] and x["stacks_missing"] == ["Kotlin"]
    y = R.analyze_line("Java, Kotlin 기반 서버 개발 경험", posting_stacks=["Java", "Kotlin"], prof=prof(["Java", "Kotlin"]))
    assert y["status"] == "met" and y["stacks_missing"] == []


def test_and_line_with_my_stack_outside_posting_chips():
    # 공고 칩에 Docker 만 있고 줄에 Git 도 있다 — Git 은 내 것, Docker 는 아니다 → 일부만
    x = R.analyze_line("Git, Docker 사용 경험", posting_stacks=["Docker"], prof=prof(["Git"]))
    assert x["status"] == "missing" and "stack_partial" in x["codes"] and x["stacks_missing"] == ["Docker"]


def test_or_lines_need_one():
    p = prof(["Kotlin"])
    for line in ("Java 또는 Kotlin 개발 경험", "Java/Kotlin 개발 경험", "Java, Kotlin 등 JVM 언어 경험",
                 "Java, Kotlin 중 하나 이상 능숙", "Java or Kotlin experience", "Java나 Kotlin 경험"):
        x = R.analyze_line(line, posting_stacks=["Java", "Kotlin"], prof=p)
        assert x["status"] == "met", line
        assert x["or_line"] is True, line


def test_partial_line_is_counted_missing_in_posting():
    row = {"stacks": ["Java", "Kotlin"], "qualifications": "- Java, Kotlin 서버 개발 경험\n- 경력 2년 이상", "preferences": ""}
    a = R.analyze_posting(row, prof(["Java"]))
    assert a["req_missing"] == 1 and a["req_met"] == 1


# ── 2. 별칭(열쇠 하나) ─────────────────────────────────────

def test_canonical_keys():
    assert T.key("Spring Boot") == T.key("SpringBoot") == T.key("스프링부트") == T.key("spring-boot") == "springboot"
    assert T.key("JS") == T.key("JavaScript") == "javascript"
    assert T.key("Postgres") == T.key("PostgreSQL")
    assert T.key("k8s") == T.key("Kubernetes") == T.key("쿠버네티스")
    assert T.key("Java") != T.key("JavaScript")
    assert T.key("SomethingNew") == "somethingnew"        # 표에 없는 이름은 제 꼴이 열쇠


def test_alias_spelling_is_not_a_gap():
    cases = [
        (["SpringBoot"], ["Spring Boot"], "Spring Boot 기반 API 개발 경험"),
        (["JavaScript"], ["JS"], "JS 로 화면 개발 경험"),
        (["PostgreSQL"], ["Postgres"], "Postgres 운영 경험"),
        (["Kubernetes"], ["k8s"], "k8s 환경 배포 경험"),
        (["Spring Boot"], ["Spring"], "Spring 기반 백엔드 개발 경험"),        # Spring Boot 를 쓰면 Spring 도 쓴 것
    ]
    for mine, chips, line in cases:
        x = R.analyze_line(line, posting_stacks=chips, prof=prof(mine))
        assert x["status"] == "met", (mine, line)


def test_longer_name_claims_its_place():
    assert T.mentioned("자바스크립트 개발", ["Java", "JavaScript"]) == ["JavaScript"]
    assert T.mentioned("Spring Boot 경험", ["Spring", "Spring Boot"]) == ["Spring Boot"]
    assert T.mentioned("GitHub Actions 로 배포", ["Git", "GitHub Actions"]) == ["GitHub Actions"]
    # Spring 만 가진 사람에게 'Spring Boot' 줄은 맞지 않는다(반대 방향 함의는 없다)
    x = R.analyze_line("Spring Boot 개발 경험", posting_stacks=["Spring Boot"], prof=prof(["Spring"]))
    assert x["status"] == "missing"


def test_resume_korean_name_found_as_vocab_spelling():
    m = P.StackMatcher(["Spring Boot", "Spring", "Kafka", "Java", "JavaScript"])
    assert m.find("스프링부트로 결제 API, 카프카 소비자") == ["Spring Boot", "Spring", "Kafka"]
    assert "Java" not in m.find("자바스크립트로 화면을 만들었다")


def test_posting_chips_dedupe_by_key():
    row = {"stacks": ["React", "React.js", "Vue"], "qualifications": "", "preferences": ""}
    a = R.analyze_posting(row, prof(["ReactJS"]))
    assert a["stacks_met"] == ["React"] and a["stacks_missing"] == ["Vue"]


# ── 3. 모든 줄 읽기 ─────────────────────────────────────────

def test_gap_reads_all_lines_and_long_lines():
    body = "\n".join(f"- 요건 {i} 번째 줄 Kafka" for i in range(15)) + "\n- " + "가" * 300 + " Redis 경험"
    assert len(R.posting_lines(body)) == R.LINES_MAX                    # 카드는 그대로 12줄
    full = R.posting_lines(body, None, R.GAP_LINE_CHARS)
    assert len(full) == 16 and full[-1].endswith("Redis 경험")
    a = R.analyze_posting({"stacks": ["Redis"], "qualifications": body, "preferences": ""}, prof(["Kafka"]),
                          limit=None, chars=R.GAP_LINE_CHARS)
    assert a["req_total"] == 16 and a["req"][-1]["stacks_missing"] == ["Redis"]
