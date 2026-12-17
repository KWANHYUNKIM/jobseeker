"""프로필 뽑기 — 기술 사전 맞추기·경력 연수·묶음·이력서 줄. DB·네트워크 없음."""
from __future__ import annotations

import datetime as dt

from app.features.resume_fit import profile as P

TODAY = dt.date(2026, 12, 9)
VOCAB = ["Java", "JavaScript", "Spring Boot", "Spring", "Kafka", "MySQL", "Redis", "C", "C++", "Go", "React", "Node.js", "쿠버네티스"]


def test_stack_matcher_word_boundaries():
    m = P.StackMatcher(VOCAB)
    got = m.find("JavaScript 와 Node.js 로 API 를 만들고 C++ 로 엔진을 고쳤습니다. 쿠버네티스 운영.")
    assert "JavaScript" in got and "Node.js" in got and "C++" in got and "쿠버네티스" in got
    assert "Java" not in got            # javascript 안의 java 는 아니다
    assert "C" not in got               # c++ 안의 c 는 아니다
    assert m.find("Java, Spring Boot, Kafka") == ["Java", "Spring Boot", "Spring", "Kafka"]  # 같은 자리면 긴 이름 먼저


def test_stack_matcher_case_and_dedupe():
    m = P.StackMatcher(["mysql", "MySQL", "Go"])
    assert m.find("MYSQL mysql") == ["mysql"]
    assert m.find("let's go to work") == []          # 짧은 표기는 기술 문맥일 때만(D3)
    assert m.find("Go 언어로 서버 개발") == ["Go"]
    assert m.find("google") == []


def test_career_months_ranges_merge_and_now():
    text = "가나 2021.03 ~ 2023.08\n다라 2023.06 - 현재\n"
    # 2021-03 ~ 2026-12 겹침 합침 = 70개월
    assert P.career_months(text, TODAY) == 70
    assert P.career_years(text, TODAY) == (5, False)


def test_career_month_formats():
    assert P.career_months("2020년 3월 ~ 2021년 2월", TODAY) == 12
    assert P.career_months("2019-01 - 2019-12", TODAY) == 12
    assert P.career_months("2018 ~ 2019", TODAY) == 24          # 월이 없으면 1월~12월
    assert P.career_months("2025.10 ~ 재직중", TODAY) == 15


def test_career_years_unknown_and_entry():
    assert P.career_years("", TODAY) == (0, True)
    assert P.career_years("백엔드 개발을 했습니다", TODAY) == (None, None)    # 지어내지 않는다
    assert P.career_years("총 경력 4년 · 백엔드", TODAY) == (4, False)
    assert P.career_years("인턴 2026.06 ~ 2026.09", TODAY) == (0, True)


def test_career_ignores_future_and_bad_month():
    assert P.career_months("2030.01 ~ 2031.01", TODAY) is None
    assert P.career_months("2020.13 ~ 2021.02", TODAY) is None


def test_chunks_cap_mask_and_no_edu():
    secs = {"intro": "연락 me@example.com 010-1234-5678 백엔드", "career": "\n\n".join(f"회사{i} 2020.01 ~ 2020.12\n- " + "결제 " * 400 for i in range(6)),
            "project": "", "skill": "Java", "edu": "한국대학교 컴퓨터공학과"}
    ch = P.chunks(secs, stacks=["Java"], years=3, entry=False, roles=["백엔드"])
    assert len(ch) == 5 and ch[0]["kind"] == "profile"
    assert all(len(c["text"]) <= P.CHUNK_MAX for c in ch[1:])
    joined = "\n".join(c["text"] for c in ch)
    assert "me@example.com" not in joined and "010-1234-5678" not in joined
    assert "한국대학교" not in joined
    assert P.has_long_chunk(secs)


def test_resume_lines_and_line_text_roundtrip():
    secs = {"intro": "짧음", "career": "가나다소프트 2021.03 ~ 2023.08\n- Kafka 로 주문 이벤트 소비자를 만들었습니다", "project": "",
            "skill": "Java, Spring", "edu": "학교 이름이 있는 줄입니다"}
    lines = P.resume_lines(secs)
    assert {x["section"] for x in lines} <= {"intro", "career", "project", "skill"}
    k = next(x for x in lines if "Kafka" in x["text"])
    assert P.line_text(secs, k["section"], k["line_no"]) == k["text"]
    assert P.line_text(secs, "edu", 0) is None
    assert P.line_text(secs, "contact", 0) is None
    assert P.line_text(secs, "career", 99) is None


def test_tokens_strip_particles_and_stopwords():
    t = P.tokens("대용량 트래픽을 처리한 경험이 있으신 분, MSA 설계 경험 우대")
    assert "트래픽" in t and "msa" in t and "설계" in t
    assert "경험" not in t and "우대" not in t
