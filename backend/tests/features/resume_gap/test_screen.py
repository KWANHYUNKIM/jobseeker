"""서류 판정·면접 예상 질문 — 줄 칸 바로잡기·재학 조건·판정 등급·질문 출처. DB·네트워크 없음."""
from __future__ import annotations

import datetime as dt
import re

from ai_check_learn import score as learn_score
from app.features.resume_fit import service as fit_service
from app.features.resume_gap import compute as C
from app.features.resume_gap import line_guide
from app.features.resume_gap import screen as SC

VOCAB = ["Java", "Spring Boot", "Spring", "MySQL", "Redis", "Python", "C++"]
DOCS = {"guide": None, "role": None, "lectures": None, "books": None}
BACKEND = {"intro": "결제 백엔드 개발자입니다",
           "career": "가나다소프트 · 백엔드 · 2021.01 ~ 2025.08\n- Spring Boot 로 결제 API 를 만들었습니다\n- MySQL 인덱스로 정산 조회를 고쳤습니다",
           "project": "정산 개편 · 2024.02 ~ 2024.06\n- Redis 캐시로 조회 시간을 줄였습니다",
           "skill": "언어: Java, Python\nDB: MySQL, Redis", "edu": "한국대학교 컴퓨터공학 학사 · 2016.03 ~ 2020.02"}


def build(row: dict, secs: dict = BACKEND, roles: tuple = (), kind=lambda t, s, h: "hard"):
    p = fit_service.build_profile(secs, {"roles": list(roles)}, VOCAB)
    body = C.build_view(row, p, secs, DOCS, kind_of=kind)
    line_guide.attach(body["lines"], body["projects"], p, secs)
    return body, p


def job(**over) -> dict:
    r = {"id": 1, "site": "wanted", "pid": "1", "title": "x", "url": "", "company_id": 1, "company_name": "가나다",
         "company_slug": "g", "company_norm": "가나다", "qualifications": "", "preferences": "", "roles": ["백엔드"],
         "career_bucket": "3-4년", "stacks": ["Java", "Spring Boot", "MySQL"], "status": "active", "deadline": None, "dday": 3}
    r.update(over)
    return r


EDGE = job(roles=["AI/ML", "펌웨어/임베디드"], stacks=["C++", "Python"], qualifications=(
    "Education: Must be currently pursuing a Bachelor's degree in Computer Engineering. (재학생)\n"
    "Embedded systems: Mandatory hands-on experience with embedded systems development\n"
    "Programming: Mandatory project experience in C or C++ or Python\n"
    "Signal processing: Nice-to-have understanding of DSP or signal processing concepts\n"
    "Real time systems: Nice-to-have experience with RTOS"))


def judge(body, row, p, strict=None):
    return SC.judge(body, row, p, score_fn=learn_score.score, strict=strict, model="m1")


EDGE_RESUME = {**BACKEND, "edu": "QUT 컴퓨터공학 학사 · 2020.06 ~ 2023.02",
               "project": "냉방장비 원격 모니터링 · 2025.01 ~ 2025.10\n- Docker Compose 로 배포, 테스트 파일 164개(Python 94, TS 70)를 직접 작성했습니다"}


def test_edge_ai_snapshot_band_counts_and_quote_section():
    body, p = build(EDGE, secs=EDGE_RESUME)
    v = judge(body, EDGE, p)
    assert (v["band"], v["required"]["total"], v["required"]["met"]) == ("low", 2, 1)
    prog = next(it for it in body["lines"] if it["text"].startswith("Programming"))
    assert prog["quote"]["section"] == "project" and "Python" in prog["quote"]["text"]   # 괄호 안 개수로만 나온 기술도 직접 쓴 근거
    assert [r["code"] for r in v["reasons"][:2]] == ["enroll", "role"]


def test_line_kind_moves_nice_to_have_out_of_required():
    assert C.line_kind("required", "Signal processing: Nice-to-have understanding of DSP") == "preferred"
    assert C.line_kind("required", "Kafka 운영 경험자 우대") == "preferred"
    assert C.line_kind("required", "Mandatory hands-on experience (preferred: RTOS)") == "required"
    assert C.line_kind("preferred", "Nice-to-have RTOS") == "preferred"


def test_enroll_status_reads_graduation_date():
    today = dt.date(2026, 12, 15)
    assert C.enroll_status("Bachelor's degree", "x 학사 · 2016 ~ 2020.02") is None
    assert C.enroll_status("currently pursuing a degree (재학생)", "x 학사 · 2016.03 ~ 2020.02", today)[0] == "missing"
    assert C.enroll_status("재학생", "x 대학교 컴퓨터공학 재학 중", today)[0] == "met"
    assert C.enroll_status("재학생", "x 대학교 2025.03 ~ 2027.02 졸업예정", today)[0] == "met"
    assert C.enroll_status("재학생", "x 대학교 컴퓨터공학", today)[0] == "unknown"


def test_edge_posting_is_low_with_enrollment_knockout_first():
    body, p = build(EDGE)
    assert sum(1 for it in body["lines"] if it["kind"] == "required") == 2       # Nice-to-have 두 줄은 우대
    v = judge(body, EDGE, p)
    assert v["band"] == "low"
    assert v["reasons"][0]["kind"] == "knockout" and "재학생" in v["reasons"][0]["text"]
    assert v["roles"]["match"] is False and v["roles"]["guessed"] is True
    assert v["required"]["met"] == 0 and v["required"]["thin"] == 1        # C/C++/Python 줄은 기술 칸에만 있다
    assert [r["kind"] for r in v["reasons"] if r["text"].startswith("직무 불일치")] == ["knockout"]
    assert any(r["text"].startswith("근거 약함") for r in v["reasons"])


def test_hard_unknown_required_line_counts_as_weak_soft_does_not():
    row = job(qualifications="- 대용량 트래픽 서비스 운영 경험\n- 문제를 끝까지 파고드는 분")
    kinds = {"대용량 트래픽 서비스 운영 경험": "hard", "문제를 끝까지 파고드는 분": "soft"}
    body, p = build(row, kind=lambda t, s, h: kinds.get(t, "hard"))
    v = judge(body, row, p)
    assert v["required"] == {"total": 1, "met": 0, "thin": 0, "weak": 1}
    assert v["band"] == "mid"                                            # 보류 줄만으로는 low 를 주지 않는다
    assert v["excluded"] == [{"hash": C.line_hash("문제를 끝까지 파고드는 분"), "type": "soft", "text": "문제를 끝까지 파고드는 분"}]


def test_matching_backend_posting_is_high():
    row = job(qualifications="- Java, Spring Boot 기반 API 개발 경험\n- MySQL 사용 경험\n- Spring Boot 기반 서비스 운영 경험")
    body, p = build(row, roles=("백엔드",))
    v = judge(body, row, p)
    assert v["band"] == "high", v
    assert v["required"]["met"] == v["required"]["total"] == 3
    assert [r["code"] for r in v["reasons"]] == ["nonum", "strong"]           # 예시 경력 문장에 숫자 성과가 없다


def test_high_verdict_still_shows_remaining_risks():
    row = job(qualifications="- Java, Spring Boot 기반 API 개발 경험\n- 공공기관 SI 경력 2년 이상",
              preferences="- 정보처리기사 자격증 소지자")
    body, p = build(row, roles=("백엔드",))
    v = judge(body, row, p)
    texts = [r["text"] for r in v["reasons"] if r["kind"] == "risk"]
    assert any("공공기관 SI" in t for t in texts)
    assert any(t.startswith("우대 사항 근거 없음") for t in texts)


def test_years_domain_keeps_only_field_words():
    assert SC.years_domain("공공기관 프로그램 SI, SM 경력 2년 이상(초급,중급)") == "공공기관 프로그램 SI·SM"
    assert SC.years_domain("경력 3년 이상") is None
    assert SC.years_domain("3+ years of experience") is None


def test_years_short_by_one_is_a_risk_and_no_percentage_is_shown():
    row = job(qualifications=f"- 경력 {build(job())[1]['years'] + 1}년 이상\n- Java, Spring Boot 기반 API 개발 경험")
    body, p = build(row, roles=("백엔드",))
    v = judge(body, row, p, strict=(0.9, "회사 사례"))
    assert v["reasons"][0]["kind"] == "risk" and "1년 부족" in v["reasons"][0]["text"]
    assert not any("%" in r["text"] for r in v["reasons"])


def test_unverified_field_in_years_condition_caps_high_at_mid():
    row = job(qualifications="- Java, Spring Boot 기반 API 개발 경험\n- 공공기관 SI 경력 2년 이상")
    body, p = build(row, roles=("백엔드",))
    assert judge(body, row, p)["band"] == "mid"


def test_duplicate_condition_and_requirement_lines_merge():
    row = job(qualifications="- 경력 2년 이상\n- 경력 2년 이상\n- Java, Spring Boot 기반 API 개발 경험\n- Java, Spring Boot 기반 API 개발 경험")
    body, _ = build(row, roles=("백엔드",))
    assert len(body["conditions"]) == 1
    assert sum(1 for it in body["lines"] if it["kind"] == "required") == 1


def test_word_overlap_without_career_or_project_sentence_is_not_evidence():
    secs = {**BACKEND, "intro": "꼼꼼한 문서화를 좋아하는 개발자입니다"}
    row = job(qualifications="- 꼼꼼한 문서화 습관")
    body, _ = build(row, secs=secs)
    line = body["lines"][0]
    assert line["status"] == "unknown" and line["quote"] is None
    assert body["counts"]["required"]["met"] == 0


def test_strong_evidence_is_always_quoted_from_a_career_or_project_line():
    secs = {**BACKEND, "skill": "언어: Java, Python, C(AVR)\nDB: MySQL, Redis"}
    row = job(qualifications="- Mandatory project experience in C or C++ or Python\n- Java, Spring Boot 기반 API 개발 경험",
              stacks=["C", "C++", "Python", "Java", "Spring Boot"])
    body, _ = build(row, secs=secs)
    for it in body["lines"]:
        if it["status"] == "met" and not it["evidence_only"]:
            assert it["quote"]["section"] in ("career", "project"), it
    c_line = next(it for it in body["lines"] if it["text"].startswith("Mandatory"))
    assert c_line["evidence_only"] and SC.strength(c_line) == "weak"     # C·Python 은 기술 칸에만 있다
    for q in SC.interview(body):
        assert "언어:" not in q["q"]


def test_category_requirement_is_met_by_a_member_in_a_career_sentence():
    row = job(qualifications="- RDBMS 환경 경험(Oracle 등)", stacks=["Oracle"])
    body, _ = build(row, roles=("백엔드",))
    line = body["lines"][0]
    assert line["status"] == "met" and not line["evidence_only"]
    assert line["quote"]["section"] in ("career", "project") and "MySQL" in line["quote"]["text"]


def test_few_required_lines_never_give_high():
    one = job(qualifications="- Java, Spring Boot 기반 API 개발 경험")
    body, p = build(one, roles=("백엔드",))
    v = judge(body, one, p)
    assert v["band"] == "mid" and any(r["code"] == "few" for r in v["reasons"])
    empty = job(qualifications="", preferences="- Docker 사용 경험")
    body, p = build(empty, roles=("백엔드",))
    assert judge(body, empty, p)["band"] == "none"


def test_senior_title_without_years_line_caps_a_new_grad_at_mid():
    row = job(title="JAVA 풀스택 개발자 경력", qualifications="- Java, Spring Boot 기반 API 개발 경험\n- MySQL 사용 경험\n- Redis 사용 경험")
    body, p = build(row, secs={**BACKEND, "career": ""}, roles=("백엔드",))
    v = judge(body, row, p)
    assert v["band"] != "high" and any(r["code"] == "senior" for r in v["reasons"])


def test_josa_ro_follows_the_last_syllable():
    from app.features.resume_gap.line_guide import josa
    assert [josa(w, "으로", "로") for w in ("임베디드", "머신러닝", "실시간·저전력", "UART", "C", "Kafka", "MySQL", "Git")] == \
        ["임베디드로", "머신러닝으로", "실시간·저전력으로", "UART로", "C로", "Kafka로", "MySQL로", "Git으로"]
    assert [josa(w, "이", "가") for w in ("Git", "Redis", "MySQL", "자격증")] == ["Git이", "Redis가", "MySQL이", "자격증이"]
    assert all(" 로 " not in s["text"] and " 으로 " not in s["text"]
               for s in SC.learning_path({"hash": "a" * 16, "text": "Embedded systems experience"}))


def test_blocked_line_gets_a_topic_path_or_an_honest_note():
    emb = SC.learning_path({"hash": "a" * 16, "text": "Embedded systems: Mandatory hands-on experience"})
    assert [s["kind"] for s in emb] == ["hands", "hands", "check"] and "펌웨어" in emb[0]["text"]
    other = SC.learning_path({"hash": "b" * 16, "text": "결제 도메인 5년 이상 운영 경험"})
    assert len(other) == 1 and "단기간에 메우기 어려워요" in other[0]["text"]


def test_first_tech_question_asks_what_the_quote_is_missing():
    assert "직접 결정하거나 만든 부분" in SC.first_question("결제 API 를 Spring Boot 로", "Spring Boot")
    assert "왜 Redis였나요" in SC.first_question("Redis 캐시를 직접 설계했습니다", "Redis")
    assert "어떻게 측정" in SC.first_question("Redis 캐시를 직접 도입해 응답을 줄였습니다", "Redis")


def test_weak_skill_lines_become_concept_questions():
    secs = {**BACKEND, "skill": "언어: Java, Python\nDB: MySQL, Redis\n도구: Kafka"}
    row = job(qualifications="- Kafka 사용 경험", stacks=["Kafka"])
    body, _ = build(row, secs=secs)
    assert body["lines"][0]["evidence_only"]
    assert any("기술 칸에 Kafka" in q["q"] for q in SC.interview(body))


def test_git_requirement_is_met_by_a_github_actions_career_sentence():
    secs = {**BACKEND, "career": "티원소프트 · 백엔드 · 2023.01 ~ 2025.08\n- GitHub Actions 배포 재설계: 머지와 운영 배포 분리(수동 승인)",
            "skill": "도구: Git, Docker"}
    row = job(qualifications="- Git을 이용한 형상 관리 경험", stacks=["Git"])
    body, _ = build(row, secs=secs)
    line = body["lines"][0]
    assert line["status"] == "met" and not line["evidence_only"]
    assert "GitHub Actions" in line["quote"]["text"]


_BAD_JOSA = re.compile(r"[A-Za-z0-9#+] (?:을|를|이|가|로|으로|은|는)(?=[\s,.?]|$)|(?:SQL|[Ll]) ?였")


def test_rendered_template_text_has_no_spaced_or_wrong_particles():
    secs = {**BACKEND, "skill": "언어: Java, Python\nDB: MySQL, Redis\n도구: Git, Kafka"}
    row = job(qualifications="- Kafka 사용 경험\n- Git을 이용한 형상 관리 경험\n- MySQL 기반 API 개발 경험",
              preferences="- Kubernetes 운영 경험", stacks=["Kafka", "Git", "MySQL", "Kubernetes"])
    body, p = build(row, secs=secs, roles=("백엔드",))
    line_guide.attach(body["lines"], body["projects"], p, secs)
    texts = []
    for it in body["lines"]:
        g = it.get("guide") or {}
        texts += [g.get("need") or ""] + [q["q"] for q in (g.get("draw") or {}).get("questions", [])]
    for q in SC.interview(body):
        texts += [re.sub(r"'[^']*'", "", q["q"]), q["tip"], *q["follow"]]
    bad = [t for t in texts if _BAD_JOSA.search(t)]
    assert not bad, bad


PROSE = ("지원 자격은 백엔드 개발 경력 1년 이상이며, Java·Spring Boot 기반 서비스 개발 경험, "
         "RDBMS의 정규화·인덱스 등 기본 개념 이해, AWS 환경(S3, Lambda, RDS 등) 운영 경험이 필요하다. "
         "우대사항으로는 JPA 활용 경험, JUnit 테스트 작성 경험이 있다.")


def test_prose_qualifications_split_into_lines_and_preferences():
    from app.features.resume_fit import ranking
    assert ranking.is_prose(PROSE)
    row = job(qualifications=PROSE, stacks=["Java", "Spring Boot", "AWS", "JPA", "JUnit"])
    body, p = build(row, roles=("백엔드",))
    req = [it["text"] for it in body["lines"] if it["kind"] == "required"]
    pref = [it["text"] for it in body["lines"] if it["kind"] == "preferred"]
    assert any("AWS 환경(S3, Lambda, RDS 등)" in t for t in req)       # 괄호 안 쉼표에서 끊지 않는다
    assert any("JPA" in t for t in pref) and not any("JPA" in t for t in req)
    v = judge(body, row, p)
    assert v["band"] != "none" and any(r["code"] == "prose" for r in v["reasons"])


def test_no_restriction_lines_are_not_requirements_and_tech_lines_get_a_path():
    assert SC.NOT_REQUIREMENT.search("• 경력 무관 (신입 지원 가능)")
    path = SC.learning_path({"hash": "c" * 16, "text": "REST API·HTTP·인증에 대한 기본적인 이해", "stacks_missing": ["REST API"]})
    assert path[0]["kind"] == "hands" and "REST API" in path[0]["text"]
    assert not any("단기간에 메우기 어려워요" in s["text"] for s in path)


def test_prose_lines_drop_leading_conjunctions():
    from app.features.resume_fit import ranking
    assert ranking.prose_lines("가 경험이 필요하며, 또한 RDBMS 기본 개념 이해가 필요하다.") == ["가 경험이 필요하며", "RDBMS 기본 개념 이해가 필요하다"]


def test_concept_requirements_are_met_by_backend_career_sentences():
    secs = {**BACKEND, "career": "가나다소프트 · 백엔드 · 2023.01 ~ 2025.08\n- 원격 제어 플랫폼 monitor.example.kr 를 Spring Boot 로 개발·운영했습니다\n"
                                  "- GitHub Actions 로 운영 배포를 재설계했습니다"}
    row = job(qualifications="- REST API·HTTP·인증에 대한 기본적인 이해와 Git 기반 협업 경험\n- B2C 또는 B2B 서비스의 개발·배포 경험",
              stacks=["REST API", "Git"])
    body, p = build(row, secs=secs, roles=("백엔드",))
    for it in body["lines"]:
        it["blocked"] = SC.blocked(it)
    assert all(it["status"] == "met" for it in body["lines"]), [(it["text"], it["status"]) for it in body["lines"]]
    assert "Spring Boot" in body["lines"][0]["quote"]["text"]                   # REST API 를 채운 문장을 인용한다
    assert not any(it["blocked"] for it in body["lines"])


def test_none_band_hides_score_and_role_mismatch_without_lines_is_low():
    row = job(qualifications="- 경력 무관", roles=["펌웨어/임베디드"])
    body, p = build(row, roles=("백엔드",))
    v = judge(body, row, p)
    assert v["score"] is None
    assert v["band"] == "low" and v["reasons"][0]["code"] == "role" and v["reasons"][0]["kind"] == "knockout"


def test_course_posting_is_held_but_school_staff_hiring_is_judged():
    quals = "- Java, Spring Boot 기반 API 개발 경험\n- MySQL 사용 경험\n- Redis 사용 경험"
    for title, company in (("[채용연계] AI 활용 풀스택 부트캠프", "한국IT교육원"),
                           ("2027학년도 국비지원과정 교육생 모집", "한국폴리텍대학"),
                           ("부산 JAVA 개발자 취업 준비, 정보처리산업기사까지 함께", "동성인재개발교육원")):
        row = job(title=title, company_name=company, qualifications=quals)
        body, p = build(row, roles=("백엔드",))
        v = judge(body, row, p)
        assert v["band"] == "none" and any(r["code"] == "course" for r in v["reasons"]), title
    for title, company in (("[코드잇 스프린트] AI 엔지니어 부트캠프 멘토", "코드잇"),           # 교육기관의 채용
                           ("풀스택 교사 채용(Front-end,자바, 스프링)", "디더블유아카데미학원"),
                           ("대치에듀 ERP 및 웹 플랫폼 신규 구축 개발자 모집", "대치학원"),
                           ("스마트빌딩 인증 시스템 개발 초급 C# / 웹 개발자", "(주)케이디티콘트롤")):
        assert not SC.is_course(title, company), title


def test_unmet_required_line_blocks_high():
    row = job(qualifications="- Java, Spring Boot 기반 API 개발 경험\n- MySQL 사용 경험\n- Redis 사용 경험\n- Rust 개발 경험",
              stacks=["Java", "Spring Boot", "MySQL", "Redis", "Rust"])
    body, p = build(row, roles=("백엔드",))
    assert judge(body, row, p)["band"] != "high"


def test_years_cap_over_by_two_caps_at_mid():
    row = job(qualifications="- 백엔드 경력 1년 이상 2년 이하\n- Java, Spring Boot 기반 API 개발 경험\n- MySQL 사용 경험\n- Redis 사용 경험")
    body, p = build(row, roles=("백엔드",))
    p = {**p, "years": 5}
    v = judge(body, row, p)
    assert v["band"] != "high" and any(r["code"] == "over" for r in v["reasons"])


def test_prose_joins_clauses_that_end_with_a_connective():
    from app.features.resume_fit import ranking
    got = ranking.prose_lines("신입이거나 프로젝트 수행 경험이 있는 경우로, Java 기반 개발 경험이 요구된다.")
    assert got == ["신입이거나 프로젝트 수행 경험이 있는 경우로, Java 기반 개발 경험이 요구된다"]


def test_domain_interest_line_gets_a_domain_question():
    q = SC.verify_question({"text": "모빌리티·커머스·금융 등 관련 도메인에 대한 이해 또는 관심", "stacks_missing": []})
    assert q["q"].startswith("모빌리티·커머스·금융에 관심을") and "개념을 설명" not in q["q"]


def test_activity_and_depth_requirements_need_matching_sentences():
    row = job(qualifications="- RDBMS의 정규화·인덱스 등 기본 개념을 이해하고 실행계획 분석이 가능해야 함",
              preferences="- 기술 블로그 작성이나 오픈소스 기여 등 기술 공유 경험", stacks=["MySQL"])
    mention = {**BACKEND, "career": "가나다소프트 · 백엔드 · 2021.01 ~ 2025.08\n- MySQL 기반 정산 API 를 만들었습니다"}
    body, _ = build(row, secs=mention, roles=("백엔드",))
    req = next(it for it in body["lines"] if it["kind"] == "required")
    blog = next(it for it in body["lines"] if it["kind"] == "preferred")
    assert req["evidence_only"] and req.get("shallow") == "실행계획"
    assert blog["status"] != "met"
    deep, _ = build(row, roles=("백엔드",))                                     # 'MySQL 인덱스로 정산 조회를 고쳤습니다'
    assert not next(it for it in deep["lines"] if it["kind"] == "required")["evidence_only"]


def test_one_year_short_is_never_high():
    row = job(qualifications=f"- 경력 {build(job())[1]['years'] + 1}년 이상\n- Java, Spring Boot 기반 API 개발 경험\n- MySQL 사용 경험\n- Redis 사용 경험")
    body, p = build(row, roles=("백엔드",))
    assert judge(body, row, p)["band"] != "high"


def test_prose_does_not_glue_a_years_condition_to_the_next_requirement():
    from app.features.resume_fit import ranking
    got = ranking.prose_lines("경력 1년 이상 4년 이하이거나 프로젝트 경험이 있는 경우로, Java 기반 개발 경험이 요구된다.")
    assert len(got) == 2 and got[1].startswith("Java")


def test_years_domain_reads_only_the_noun_phrase_before_the_years():
    assert SC.years_domain("지원 자격은 백엔드 개발 경력 1년 이상 4년 이하이거나 이에 준하는 프로젝트 수행 경험이 있는 경우로") == "백엔드 개발"


def test_shallow_line_rewrite_frame_carries_the_depth_word_and_passes_the_depth_check():
    mention = {**BACKEND, "career": "가나다소프트 · 백엔드 · 2021.01 ~ 2025.08\n- MySQL 기반 정산 API 를 만들었습니다"}
    row = job(qualifications="- RDBMS 기본 개념을 이해하고 실행계획 분석이 가능해야 함", stacks=["MySQL"])
    body, p = build(row, secs=mention, roles=("백엔드",))
    line_guide.attach(body["lines"], body["projects"], p, mention)
    w = body["lines"][0]["guide"]["write"]
    assert "실행계획으로" in w["model"] and C._DEPTH_MINE.search(w["model"])
    assert any(r["code"] == "thin" and "실행계획" in r["text"] for r in judge(body, row, p)["reasons"])


def test_none_band_keeps_confirmed_years_short_in_the_title_and_merges_same_years():
    row = job(qualifications="- 경력 8년 이상\n- 유관업무 경력 8년 이상 보유자", stacks=["Java", "Vue", "Linux"])
    body, p = build(row, roles=("백엔드",))
    assert len([c for c in body["conditions"] if c["kind"] == "years"]) == 1
    v = judge(body, row, p)
    if v["band"] == "none":
        assert v["label"].startswith("요건 판정 보류 · 연차") and "부족은 확인됐어요" in v["label"]
    assert any(r["code"] == "stacks" and "공고 기술 3개 중" in r["text"] for r in v["reasons"])


def test_years_domain_drops_trailing_connectives():
    assert SC.years_domain("서버 개발 경험 혹은 그에 준하는 경력 3년 이상") == "서버 개발"
    assert SC.years_domain("서버 개발 경험 혹은 3년 이상") == "서버 개발"
    assert SC.years_domain("자격요건으로는 Java Spring 기반 개발 경력 3년 이상") == "Java Spring 개발"
    assert SC.years_domain("ㆍ그래픽스 경력 3년 이상") == "그래픽스"
    assert SC.years_domain("ㆍ학력 무관 경력 3년 이상") is None


def test_depth_word_is_shown_by_its_display_name():
    assert C.depth_name("optimiz") == "최적화" and C.depth_name("query plan") == "실행계획" and C.depth_name("Tuning") == "튜닝"


def test_caveats_do_not_dilute_a_knockout_low():
    body, p = build(EDGE)
    v = judge(body, EDGE, p)
    assert v["band"] == "low" and not any(r["code"] in ("few", "senior") for r in v["reasons"])


def test_tech_list_line_inside_project_is_not_strong_evidence():
    secs = {**BACKEND, "project": "정산 개편 · 2024.02 ~ 2024.06\n기술: Python, FastAPI, PostgreSQL"}
    row = job(qualifications="- Mandatory project experience in C or C++ or Python", stacks=["C", "C++", "Python"])
    body, _ = build(row, secs=secs)
    assert body["lines"][0]["evidence_only"]


def test_evidence_without_result_numbers_is_a_risk():
    secs = {**BACKEND, "career": "가나다소프트 · 백엔드 · 2021.01 ~ 2025.08\n- Spring Boot 로 결제 API 를 만들었습니다",
            "project": ""}
    row = job(qualifications="- Java, Spring Boot 기반 API 개발 경험")
    body, p = build(row, secs=secs, roles=("백엔드",))
    assert any(r["code"] == "nonum" for r in judge(body, row, p)["reasons"])
    secs2 = {**secs, "career": secs["career"] + " · 응답 시간 40% 단축"}
    body2, p2 = build(row, secs=secs2, roles=("백엔드",))
    assert not any(r["code"] == "nonum" for r in judge(body2, row, p2)["reasons"])


def test_reasons_carry_short_codes_for_cards():
    body, p = build(EDGE)
    v = judge(body, EDGE, p)
    assert all(r["code"] in SC.REASON_SHORT for r in v["reasons"])
    assert v["reasons"][0]["code"] == "enroll"


def test_residence_and_workplace_lines_are_not_requirements():
    assert SC.NOT_REQUIREMENT.search("보유역량: 컴퓨터활용능력 우수, 인근거주자")
    assert SC.NOT_REQUIREMENT.search("대전, 세종 근무 가능자")


def test_verify_question_template_follows_the_line_type():
    cert = SC.verify_question({"text": "해당 직무 관련 자격증 소지자(정보처리기사, 정보처리산업기사)", "stacks_missing": []})
    know = SC.verify_question({"text": "Machine learning: Preferred basic knowledge of machine learning concepts", "stacks_missing": []})
    exp = SC.verify_question({"text": "대용량 트래픽 서비스 운영 경험", "stacks_missing": []})
    assert cert["q"].startswith("정보처리기사, 정보처리산업기사이") and "취득" in cert["q"]
    assert "개념을 설명" in know["q"] and "경험" not in know["q"]
    assert "해 본 일" in exp["q"] and "경험 경험" not in exp["q"]
    assert len({cert["tip"], know["tip"], exp["tip"]}) == 3


def test_years_short_by_two_or_more_is_always_knockout():
    row = job(qualifications="- 경력 8년 이상\n- Java, Spring Boot 기반 API 개발 경험")
    body, p = build(row, roles=("백엔드",))
    v = judge(body, row, p, strict=None)
    assert v["band"] == "low" and v["reasons"][0]["kind"] == "knockout"


def test_legal_and_heading_lines_are_not_requirements():
    assert SC.NOT_REQUIREMENT.search("To conform to U.S. Government export regulations, applicant must be a U.S. person")
    assert SC.NOT_REQUIREMENT.search("하드웨어 및 펌웨어 개발자 모집")
    assert SC.NOT_REQUIREMENT.search("ㆍ우대사항 :")
    assert not SC.NOT_REQUIREMENT.search("대용량 트래픽 서비스 운영 경험")


def test_pay_work_style_and_contact_lines_are_not_requirements():
    for t in ("$277,600—$347,000 USD", "Fully remote and async — work on your own schedule from anywhere",
              "연봉: 4,000~5,000만원", "근무 형태: 주 5일 하이브리드", "Receive a competitive compensation package.",
              "Please apply with your updated CV and salary expectations.", "Equal Pay Act Statement",
              "[기술 스택 / 툴]", "〈 VD 〉", "ㆉ직급 : 대리", "Pay Grade - N", "문 의 : 02-6915-5456"):
        assert SC.NOT_REQUIREMENT.search(t), t
    for t in ("연봉 협상 경험이 있는 영업 담당자", "HR 보상(연봉 테이블) 설계 경험", "근무 시간 관리 시스템 운영 경험",
              "Experience leading on-site customer deployments", "Remote sensing data analysis experience",
              "Compensation & benefits 실무 경험", "[필수] Python 3년 이상"):
        assert not SC.NOT_REQUIREMENT.search(t), t


def test_interview_questions_come_from_the_right_lines():
    row = job(qualifications="- Java, Spring Boot 기반 API 개발 경험\n- Kafka 운영 경험\n- 원활한 협업과 소통",
              stacks=["Java", "Spring Boot", "Kafka"])
    kinds = {"원활한 협업과 소통": "soft"}
    body, _ = build(row, kind=lambda t, s, h: kinds.get(t, "hard"))
    qs = SC.interview(body)
    by = {q["kind"]: q for q in qs}
    assert "Kafka" in by["verify"]["q"]
    assert "Spring Boot" in by["tech"]["q"] and by["tech"]["follow"][0].startswith("Java")
    assert "협업" in by["culture"]["q"]
    assert len({q["id"] for q in qs}) == len(qs)


def test_soft_typed_tech_line_does_not_become_culture_question():
    row = job(qualifications="- Signal processing understanding of DSP concepts")
    body, _ = build(row, kind=lambda t, s, h: "soft")
    assert not [q for q in SC.interview(body) if q["kind"] == "culture"]


def test_gist_summarises_english_lines_only():
    assert SC.gist("Embedded systems: Mandatory hands-on experience with embedded systems") == "임베디드 시스템 실무 경험 (필수)"
    assert SC.gist("Kubernetes: Preferred experience operating clusters in production") == "Kubernetes 경험 (우대)"
    assert SC.gist("Java, Spring Boot 기반 API 개발 경험") is None
