"""llm_train 학습 예제 고르기 — 모델 없이 돈다. 심은 결함을 못 찾은 답 · 심지 않은 줄을 지적한 답은 버리고,
숫자 없는 줄이 섞인 '깨끗한 이력서'는 받지 않는다."""
from __future__ import annotations

from llm_train import gen_resumes, make_sft, train

CAREER = "\n".join([
    "모노드림소프트 · 백엔드 개발자 (2023.01 ~ 2024.12)",
    "- 주문 조회 API 를 다시 짜 p95 를 820ms 에서 190ms 로 줄였습니다.",
    "- 팀원들과 함께 정산 시스템 재구축을 성공적으로 마무리했습니다.",
    "- 배포 스크립트를 GitHub Actions 로 옮겨 배포 시간을 30분에서 6분으로 줄였습니다.",
])
PLANTED = [{"rubric_id": "R-ROLE-01", "section": "career",
            "quote": "- 팀원들과 함께 정산 시스템 재구축을 성공적으로 마무리했습니다."}]
FACTS = {"numbers": {"820", "190", "30", "6", "2023", "01", "2024", "12"}, "lower": CAREER.lower(), "text": CAREER}


def finding(quote: str, rubric: str = "R-ROLE-01", n: int = 1) -> dict:
    return {"n": n, "section": "career", "rubric_id": rubric, "quote": quote, "problem": "본인이 맡은 부분이 없다",
            "action": "ask_fact", "needs_fact": ["맡은 부분"], "rewrite": ""}


def grade(raw: list) -> dict:
    return make_sft.grade(raw, sec="career", part=CAREER, off=0, whole=CAREER, facts=FACTS, planted=PLANTED)


def test_answer_that_finds_the_planted_line_is_kept():
    g = grade([finding(PLANTED[0]["quote"])])
    assert g["ok"] and g["found"] == 1 and g["stray"] == 0


def test_answer_that_misses_the_planted_line_is_dropped():
    g = grade([])
    assert not g["ok"] and g["found"] == 0


def test_answer_with_the_wrong_rubric_is_dropped_but_line_still_counts():
    g = grade([finding(PLANTED[0]["quote"], rubric="R-METRIC-01")])
    assert not g["ok"] and g["found"] == 0 and g["lines_found"] == 1


def test_answer_that_flags_a_clean_line_is_dropped():
    clean = "- 주문 조회 API 를 다시 짜 p95 를 820ms 에서 190ms 로 줄였습니다."
    g = grade([finding(PLANTED[0]["quote"]), finding(clean, rubric="R-VAGUE-01", n=2)])
    assert not g["ok"] and g["stray"] == 1


def test_clean_examples_are_cut_to_the_requested_share():
    rows = [{"meta": {"planted": [{}]}}] * 7 + [{"meta": {"planted": []}}] * 20
    kept = train.keep_clean_share(rows, 0.3, seed=1)
    assert sum(1 for r in kept if r["meta"]["planted"]) == 7
    assert sum(1 for r in kept if not r["meta"]["planted"]) == 3


def test_specific_question_beats_generic_one():
    generic = [finding(PLANTED[0]["quote"])]
    specific = [{**finding(PLANTED[0]["quote"]), "needs_fact": ["정산 재구축에서 본인이 직접 맡은 부분은?", "오류는 몇 건에서 몇 건으로?"]}]
    assert make_sft.specificity(specific) > make_sft.specificity(generic)


def test_intro_sentences_split_on_sentence_end_and_skip_short_ones():
    intro = "백엔드 3년 차 개발자입니다. 주문 API 응답을 820ms 에서 190ms 로 줄였습니다. 끝."
    assert gen_resumes.sentences(intro) == ["백엔드 3년 차 개발자입니다.", "주문 API 응답을 820ms 에서 190ms 로 줄였습니다."]


def test_clean_resume_must_have_a_number_on_every_line():
    secs = {"intro": "백엔드 3년 차, 주문 API 응답을 4배 빠르게 만든 개발자입니다.", "career": CAREER,
            "project": "결제 정산 (2024)\n- 정산 배치를 40분에서 9분으로 줄였습니다.\n- 재처리 큐를 만들어 실패를 하루 12건에서 1건으로 줄였습니다.",
            "skill": "Java 3년 · Spring 3년", "edu": "모노대학교 컴퓨터공학 학사 (2019)"}
    assert gen_resumes.clean_rejection(secs, []) == "line_without_number"
    secs["career"] = CAREER.replace("마무리했습니다.", "마무리해 정산 오류를 월 9건에서 0건으로 줄였습니다.")
    assert gen_resumes.clean_rejection(secs, []) is None
