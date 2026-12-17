"""AI 말투(T0-AITONE-01) — 규칙으로만 찾는다. 걸린 낱말을 보여 주고, 문장마다 하나, 칸마다 둘, 전체 넷까지."""
from __future__ import annotations

import pytest

from app.features.resume_review import checks, prompts


def tone(sections: dict[str, str]) -> list[dict]:
    secs = {"intro": "", "career": "", "project": "", "skill": "", "edu": ""} | sections
    return checks.aitone_checks(secs)


@pytest.mark.parametrize("line,rule", [
    ("이 프로젝트를 통해 **\"설계가 성공을 좌우한다\"**는 것을 배웠습니다.", "markdown"),
    ("단순 클론이 아닌, 실제 문제 해결 중심의 플랫폼을 만들었습니다.", "not_just"),
    ("지도 검색 등 실제 서비스 수준의 기능을 구현했습니다.", "service_level"),
    ("백엔드 시스템의 안정성에 기여해온 개발자입니다.", "contributed"),
    ("개인 프로젝트를 통해 클라우드 배포 역량도 함께 키워가고 있습니다.", "grow_via"),
    ("이 경험은 이후 프로젝트의 밑거름이 되었습니다.", "lesson"),
    ("누구보다 빠르게 배우고 어떤 환경에도 잘 적응합니다.", "cliche"),
    ("다양한 업무를 체계적으로 정리하고 효율적으로 처리했습니다.", "fluff"),
    ("또한, 배포 파이프라인을 다시 짰습니다.", "comma_connective"),
])
def test_each_rule_fires_with_sentence_span(line, rule):
    text = f"- 첫 줄은 평범합니다.\n- {line}\n- 끝 줄."
    got = tone({"career": text})
    assert [i["aitone"] for i in got] == [rule]
    i = got[0]
    assert i["rubric_item"] == "T0-AITONE-01" and i["kind"] == "check" and i["grounded"]
    assert i["severity"] == prompts.RUBRIC["T0-AITONE-01"][0]
    assert i["quote"] == text[i["span_start"]:i["span_end"]] == line      # 글머리표는 빼고 그 문장만
    assert "('" in i["reason"] and i["suggestion"]


@pytest.mark.parametrize("line", [
    "주문 조회 API 의 p95 응답 시간을 820ms 에서 190ms 로 줄였습니다.",
    "Kafka 소비자의 재처리 로직을 직접 만들어 정산 누락을 없앴습니다.",
    "결제 승인 모듈을 효율적으로 다시 작성했습니다.",                   # 꾸밈말 하나는 사람 글에도 흔하다
    "다양한 브라우저에서 화면을 안정적으로 맞췄습니다.",                 # 둘도 본다지 않는다
    "Spring Boot, JPA, MySQL, Redis",
])
def test_plain_lines_pass(line):
    assert tone({"career": line}) == []


def test_one_card_per_sentence_and_caps():
    s = "단순 클론이 아닌 실제 서비스 수준의 기능에 기여해온 경험입니다. 누구보다 열정적으로 합니다. 이 경험이 밑거름이 되었습니다."
    got = tone({"intro": s, "career": s, "project": s})
    assert len([i for i in got if i["section"] == "intro"]) == checks.AITONE_PER_SECTION
    assert len(got) == checks.AITONE_MAX
    spans = [(i["section"], i["span_start"]) for i in got]
    assert len(spans) == len(set(spans))


def test_tone_card_wins_over_model_card_on_same_sentence():
    text = "- 단순 클론이 아닌 실용적인 데이터 플랫폼을 개발했습니다.\n- 배치를 고쳤습니다."
    items = tone({"project": text})
    model = {"section": "project", "rubric_item": "R-VAGUE-01", "kind": "ask_fact", "severity": "medium",
             "span_start": 2, "span_end": 20, "quote": text[2:20], "drop_reason": None, "rank_model": 1}
    out = checks.rank_and_cut(items + [model], limit=12)
    assert model["drop_reason"] == "cut"
    assert [i["rubric_item"] for i in out if i["drop_reason"] is None] == ["T0-AITONE-01"]


def test_t0_includes_tone():
    secs = {"intro": "누구보다 빠르게 배웁니다.", "career": "가" * 80, "project": "나" * 80, "skill": "Java", "edu": "학교"}
    assert "T0-AITONE-01" in {i["rubric_item"] for i in checks.t0_checks(secs)}


def test_style_signals_needs_enough_sentences():
    assert checks.style_signals({"intro": "이 문장 하나로는 판단하기에 짧습니다."}) == {"n_sentences": 1, "enough": False}


def test_style_signals_flags_comma_heavy_uniform_text():
    ai = "\n".join(f"또한, 이 시스템을 설계하며, 안정성을 높였습니다 {i}." for i in range(10))
    s = checks.style_signals({"intro": ai, "career": "", "project": ""})
    assert s["enough"] and s["comma_sentence_pct"] == 100.0 and s["connective_comma"] == 10
    assert s["clause_comma_pct"] >= 12.0 and s["sentence_len_cv"] <= 0.25 and s["level"] == "high"


def test_style_signals_plain_bullets_low():
    lines = ["- 주문 조회 API 응답을 820ms 에서 190ms 로 줄였습니다", "- 결제 승인 모듈을 Spring Boot 로 다시 작성",
             "- 통합 테스트 180개 작성으로 분기 롤백 5회에서 1회로 감소",
             "- Kafka 재처리 로직 구현해 정산 누락 0건", "- 설계 문서 작성과 핵심 모듈 구현, 배포 후 2주 모니터링 담당",
             "- 주문 테이블 인덱스 재설계로 느린 쿼리 정리", "- N+1 쿼리 23곳 수정으로 DB CPU 68%→41%",
             "- 정산 시스템 재구축에서 백엔드 담당 (5명 중 2명)", "- 사내 배치 서버를 Docker 이미지로 옮겨 배포 시간을 줄임"]
    s = checks.style_signals({"career": "\n".join(lines)})
    assert s["enough"] and s["level"] == "low"
