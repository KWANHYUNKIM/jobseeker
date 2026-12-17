"""공고별 검사의 '붙은 사람들의 스펙' — 내 스펙 읽기·범위·자격증 표시·표본 하한(DB 없이 가짜 줄로)."""
from __future__ import annotations

import pytest

from app.features.careers import repository, service


def _spec(i, **kw):
    base = {"article": str(i), "stage": "서류", "year": 2017, "company": "토스", "company_key": "토스",
            "job_family": "IT·전산", "hire_type": "신입", "school_type": "4년제", "gpa": 3.0 + i / 10, "toeic": 700 + 20 * i,
            "speaking": "IH", "certs": ["정처기"], "intern": i % 2 == 0}
    return base | kw


@pytest.fixture
def rows(monkeypatch):
    data: list[dict] = []
    monkeypatch.setattr(repository, "specs", lambda: data)
    monkeypatch.setattr(service, "cached", lambda _k, fn: fn())
    return data


RESUME = """기술: Spring Boot 2.7, Python 3.10, Redis 7.0 — 응답 속도 2.5배 개선
경력: 2019.03 ~ 2021.02 가나소프트
자격: 정처기, sqld, 컴퓨터활용능력 1급 필기 합격(실기 준비 중)
어학: 토익 스피킹 IH, 토익 2023.05 870점"""
EDU = "2015.03 ~ 2021.02 가나대학교 컴퓨터공학 학점 3.71/4.5"


def test_my_spec_reads_gpa_only_next_to_its_word_in_education_and_skips_versions_dates_and_speaking():
    m = service.my_spec(EDU, RESUME + "\n" + EDU)
    assert (m["gpa"], m["toeic"]) == (3.71, 870)
    assert m["certs"] == {"정보처리기사", "SQLD"}
    assert service.my_spec("2019.03 졸업", "Spring Boot 2.7")["gpa"] is None   # 날짜·버전은 학점이 아니다
    assert service.my_spec("평점 3.6/4.3", "")["gpa"] == 3.77                     # 4.3 만점은 4.5 로 맞춘다


def test_company_scope_needs_ten_of_the_same_family_and_hire(rows):
    rows += [_spec(i, job_family="생산·정비") for i in range(20)]               # 같은 회사라도 다른 직무군은 섞지 않는다
    rows += [_spec(100 + i, company="다른회사", company_key="다른회사") for i in range(6)]
    p = service.peers(["토스"], ["토스"], "IT·전산", "신입", None)
    assert (p["scope"], p["label"], p["n"]) == ("family_hire", "IT·전산 · 신입", 6)
    rows += [_spec(200 + i) for i in range(10)]
    p = service.peers(["토스"], ["토스"], "IT·전산", "신입", None)
    assert (p["scope"], p["label"], p["n"]) == ("company", "토스 · IT·전산 · 신입", 10)


def test_experienced_posting_is_not_compared_with_new_grads_and_rejections_are_not_counted(rows):
    rows += [_spec(i) for i in range(30)]
    rows += [_spec(100 + i, hire_type="경력", stage="서류탈락") for i in range(9)]
    assert service.peers(["토스"], ["토스"], "IT·전산", "경력", None) is None


def test_position_counts_ties_as_half_and_marks_only_held_certificates(rows):
    rows += [_spec(i, gpa=3.5, toeic=800, certs=["정처기", "컴퓨터활용능력 1급"]) for i in range(6)]
    text = "정보처리기사 취득, 컴퓨터활용능력 1급 필기 합격"
    p = service.peers(["가나"], [], "IT·전산", "신입", {"gpa": 3.5, "toeic": 900, "certs": service._my_certs(text)}, text)
    assert p["mine"]["gpa_above"] == 50 and p["mine"]["toeic_above"] == 100
    assert p["mine"]["certs"] == ["정보처리기사"]                                # 필기 합격은 아직 없는 것
    assert p["years"] == [2017, 2017]


def test_nothing_shown_below_the_floor(rows):
    rows += [_spec(i) for i in range(4)]
    assert service.peers(["토스"], ["토스"], "IT·전산", "신입", None) is None


def test_held_after_both_exams_and_scale_written_in_parentheses():
    assert service._my_certs("정보처리기사 필기·실기 합격") == {"정보처리기사"}
    assert service.my_spec("학점 3.8(4.3 만점)", "")["gpa"] == 3.98
