"""공고 원문에서 점검·분류·직군 통계까지 같은 요건을 읽는지 확인한다."""
import json
from collections import Counter
from pathlib import Path

import pytest

from app.features.resume_fit import ranking
from app.features.resume_gap import compute
from .posting_cases import CASES


def test_frozen_posting_audit():
    """독립 평가 때 먼저 고정한 40건. 표제·인원 표기 등 이견이 있는 정답도 그대로 둔다."""
    rows = json.loads(Path(__file__).with_name("posting_audit.json").read_text("utf-8"))
    assert len(rows) == 40
    missed, extra = {}, {}
    for row in rows:
        req, pref, _ = ranking.posting_sections(row, None, ranking.GAP_LINE_CHARS)
        expected = Counter((s, t) for s in ("required", "preferred") for t in row[s])
        actual = Counter((s, t) for s, lines in (("required", req), ("preferred", pref)) for t in lines)
        if expected != actual:
            missed[row["key"]] = expected - actual
            extra[row["key"]] = actual - expected
    # 표제 제거 등까지 원문·칸 완전 일치로 채점한다. 오탐을 늘려 누락만 줄일 수 없도록 양쪽을 본다.
    assert len(missed) <= 4, (missed, extra)
    assert sum(x.total() for x in missed.values()) <= 6, missed
    assert sum(x.total() for x in extra.values()) <= 6, extra


def test_collapsed_bullets_respect_compounds_and_parentheses():
    row = {"qualifications": "· 설계·개발 경험이 있는 분· 보안· 네트워크 관련 전공자· C++ 활용 경험\n"
                             "•API 개발•운영 경험•SQL 사용 경험 (MySQL, SQLite)",
           "preferences": "= 모바일 경험\n+ 분산 시스템 경험"}
    req, pref, _ = ranking.posting_sections(row)
    assert req == ["설계·개발 경험이 있는 분", "보안· 네트워크 관련 전공자", "C++ 활용 경험",
                   "API 개발•운영 경험", "SQL 사용 경험 (MySQL, SQLite)"]
    assert pref == ["모바일 경험", "분산 시스템 경험"]


def test_one_bullet_explanation_and_labeled_values():
    row = {"qualifications": "- Ownership. You see work through.\n- 협업을 중요하게 생각합니다. 문서로 맥락을 공유합니다.",
           "preferences": "• 역량: SQL 활용 가능자, Java 경험, 클라우드 운영 경험"}
    assert ranking.posting_sections(row) == (["Ownership. You see work through.", "협업을 중요하게 생각합니다. 문서로 맥락을 공유합니다."],
                                             ["역량: SQL 활용 가능자, Java 경험, 클라우드 운영 경험"], False)


def test_optional_scope_and_short_eligibility():
    row = {"qualifications": "신입\n학사\nRedis 경험자 선호\nScala 사용 경험(우대사항)\nExperience with Linux (Ubuntu preferred)\n"
                             "Experience with integration tests is a strong plus.\nCloud operations highly appreciated\n"
                             "Design experience (not a hard requirement)\n전공 무관 (통계학 우대)"}
    req, pref, _ = ranking.posting_sections(row)
    assert req == ["신입", "학사", "Experience with Linux (Ubuntu preferred)"]
    assert pref == ["Redis 경험자 선호", "Scala 사용 경험(우대사항)", "Experience with integration tests is a strong plus.",
                    "Cloud operations highly appreciated", "Design experience (not a hard requirement)", "통계학 우대"]


def test_notices_and_staffing_do_not_hide_actual_requirements():
    row = {"qualifications": "모집부문\n플랫폼 엔지니어 (○명)\n근무지: 부산\n해외 근무 가능자\n채용 프로세스 설계 경험\n"
                             "코드 리뷰를 중시하는 개발자\n접수방법\n이메일 지원\n우대 조건 (Preferred)\nGit 사용 경험\n"
                             "Why join us?\nTeam lunches"}
    assert ranking.posting_sections(row)[:2] == (["해외 근무 가능자", "채용 프로세스 설계 경험", "코드 리뷰를 중시하는 개발자"],
                                                 ["Git 사용 경험"])


def test_unpunctuated_table_sections():
    row = {"preferences": "모바일 앱 개발 업무\n자격조건 관련 학위 소지자 영어회화 가능자 우대사항 Android 경험자 우대 Swift 경험자 우대 0명"}
    assert ranking.posting_sections(row)[:2] == (["관련 학위 소지자", "영어회화 가능자"], ["Android 경험자 우대", "Swift 경험자 우대"])


@pytest.mark.parametrize("group,key,q,p,required,preferred", CASES, ids=[f"{g}-{k}" for g, k, *_ in CASES])
def test_real_posting(group, key, q, p, required, preferred):
    row = {"qualifications": q, "preferences": p}
    out = ranking.analyze_posting(row, {"tokens": set()}, limit=None, chars=ranking.GAP_LINE_CHARS)
    assert [x["text"] for x in out["req"]] == required
    assert [x["text"] for x in out["pref"]] == preferred


def test_inline_headers_markup_versions_and_nested_bullets():
    row = {"qualifications": "<strong>이런 분을 찾아요</strong><br/>1. Java,&nbsp;Spring 경험 2) Node.js 18.2 사용 경험"
                              "<li>① Go</li><li>② C++</li>[우대사항] AWS(S3, Lambda, RDS) 경험 [필수] Git"}
    req, pref, _ = ranking.posting_sections(row)
    assert req == ["Java, Spring 경험", "Node.js 18.2 사용 경험", "Go", "C++", "Git"]
    assert pref == ["AWS(S3, Lambda, RDS) 경험"]


def test_explicit_hint_applies_only_to_one_line_and_precedes_card_limit():
    row = {"qualifications": "Kafka 운영 경험자 우대\nJava 개발 경험\nGit 사용 경험",
           "preferences": "Python 필수\nAWS 사용 경험"}
    assert ranking.posting_sections(row, 1)[:2] == (["Java 개발 경험"], ["Kafka 운영 경험자 우대"])
    assert ranking.posting_sections(row, None)[:2] == (
        ["Java 개발 경험", "Git 사용 경험", "Python 필수"], ["Kafka 운영 경험자 우대", "AWS 사용 경험"])


def test_tech_lists_and_qualifiers_stay_together():
    assert ranking.posting_lines("Java, Spring, Kotlin 등 JVM 언어 개발 경험 (Kafka, Redis 우대)\n"
                                 "C++ 3년 이상, 또는 동등한 실력\n- Python 3.11 사용 경험") == [
        "Java, Spring, Kotlin 등 JVM 언어 개발 경험 (Kafka, Redis 우대)",
        "C++ 3년 이상, 또는 동등한 실력", "Python 3.11 사용 경험"]


def test_range_and_unrelated_section_do_not_create_requirements():
    row = {"qualifications": "경력 3년 - 5년\n복리후생\n점심 제공\n이런 경험이 있다면 더 좋아요!\nGo\n채용 절차\n면접 2회"}
    assert ranking.posting_sections(row)[:2] == (["경력 3년 - 5년"], ["Go"])


def test_view_classifier_and_market_use_the_same_section():
    row = {"site": "wanted", "pid": "test", "qualifications": "우대사항: Kafka 운영 경험",
           "preferences": "[필수] Python 개발 경험", "stacks": ["Python", "Kafka"]}
    _, req, pref, _ = compute.posting_key_sets(row)
    assert req == {"python"} and pref == {"kafka"}
    body = compute.build_view(row, {"tokens": set()}, {}, {}, kind_of=lambda _, section, tech: section)
    assert [(x["text"], x["kind"], x["type"]) for x in body["lines"]] == [
        ("Python 개발 경험", "required", "req"), ("Kafka 운영 경험", "preferred", "pref")]
