"""전형 테스트 판정(hiring_tests) — 잡아야 할 것과 잡으면 안 되는 것."""
from __future__ import annotations

import pytest

from app.features.jobs.hiring_tests import KINDS, detect, detect_job
from app.features.jobs.mapping import row_to_job


def kinds(text: str) -> list[str]:
    return [t["kind"] for t in detect(text)]


@pytest.mark.parametrize("text, want", [
    ("■ 전형 절차\n서류전형 → 코딩테스트 → 1차 기술면접 → 2차 임원면접", ["coding"]),
    ("채용절차: 서류 > 프로그래머스 코딩 테스트 > 면접", ["coding"]),
    ("■ 전형절차\n- 서류 전형\n- 사전 과제\n- 기술 면접(라이브 코딩 포함)", ["assignment", "live"]),
    ("전형 절차\n서류 → 실무 과제 → 과제 발표 면접 → 최종", ["assignment", "presentation"]),
    ("채용절차: 서류전형 > 인적성검사(SKCT) > 1차면접 > 2차면접", ["aptitude"]),
    ("서류 합격자에 한해 AI 면접 진행 후 대면 면접", ["aptitude"]),
    ("서류 → 필기시험 → 면접", ["written"]),
    ("서류 → PT 면접 → 임원 면접", ["presentation"]),
    ("Interview process: recruiter call -> take-home assignment -> onsite (pair programming) -> English interview",
     ["assignment", "live", "english"]),
    ("서류 → 면접 → 채용전환형 인턴(3개월) → 최종 합격", ["trial"]),
    ("Interview process: 1. HR call 2. Paid two-day work trial", ["trial"]),
])
def test_finds_tests_in_process(text, want):
    assert kinds(text) == want


@pytest.mark.parametrize("text", [
    "합류 여정\n서류 접수 > 직무 인터뷰 > 문화적합성 인터뷰 > 레퍼런스 체크 > 처우 협의 > 최종 합격",
    # 다른 뜻으로 쓰인 '과제'·'AI 면접'·'페어 프로그래밍'
    "주요업무\n- 국책 과제 수행 및 실무 과제 관리\n- AI 면접 솔루션 개발\n- 페어 프로그래밍 문화",
    "자격요건\n- Java 개발 경험 3년 이상\n- 테스트 코드 작성 경험",
    "",
])
def test_ignores_non_tests(text):
    assert kinds(text) == []


def test_evidence_is_original_text():
    [t] = detect("■ 전형 절차\n서류전형 → 코딩테스트 → 면접")
    assert "코딩테스트" in t["evidence"]


def test_falls_back_to_split_fields_when_no_body():
    assert [t["kind"] for t in detect_job({"benefits": "전형: 서류 → 코딩테스트 → 면접"})] == ["coding"]


def test_kinds_match_viewer():
    """뷰어 아이콘 표(src/utils/hiringTests.ts)와 종류가 같아야 한다 — 모르는 종류는 화면이 버린다."""
    from pathlib import Path
    ts = (Path(__file__).resolve().parents[4] / "jd-viewer" / "src" / "utils" / "hiringTests.ts").read_text(encoding="utf-8")
    for k in KINDS:
        assert f"  {k}: {{ name:" in ts, k


def _row(**kw):
    base = dict(site="wanted", pid="1", company="회사", company_slug="c", title="백엔드", url="u",
                career_text="", location_text="", tech_stack=[], main_tasks="", qualifications="",
                preferences="", benefits="", full_jd="", status="active", status_source="unknown",
                deadline_on=None, dday=None, last_verified_at=None, region=None, source_board=None,
                overseas=False, deadline_text="", employment=None, education=None, posted_on=None,
                first_seen_at=None)
    base.update(kw)
    return base


def test_row_to_job_carries_tests_only_when_found():
    assert "hiring_tests" not in row_to_job(_row(), 0)
    job = row_to_job(_row(full_jd="전형절차: 서류 → 코딩테스트 → 면접"), 0)
    assert [t["kind"] for t in job["hiring_tests"]] == ["coding"]


@pytest.mark.parametrize("text", [
    # 실데이터에서 잘못 잡혔던 것들(2026-11-27)
    "Communicate through clear and concise reports and presentations",
    "false statement, omission, or misrepresentation may disqualify me",
    "고용 형태 : 인턴(※ 본 인턴십은 정규직 채용과 연계되지 않는 \"체험형 인턴십\"입니다.)",
    "본 채용은 인턴(계약직/3개월) 채용으로, 직무 역량 평가에 따라 정규직 전환이 가능합니다.",
    "• Kubernetes 환경에서 라이브 코딩 및 컨테이너 기반 실습 세션의 생성·스케줄링 구조를 설계",
])
def test_ignores_false_positives_seen_in_real_data(text):
    assert kinds(text) == []


def test_maybe_when_only_said_it_might_happen():
    text = "전형절차는 변동될 수 있으며 전형별 결과에 따라 절차(코딩테스트, 사전과제, 평판조회 등)가 추가될 수 있습니다."
    got = detect(text)
    assert [t["kind"] for t in got] == ["coding", "assignment"]
    assert all(t.get("maybe") for t in got)


def test_sure_evidence_wins_over_maybe():
    text = ("※ 필요 시 코딩테스트가 추가될 수 있습니다.\n"
            "■ 전형 절차\n서류전형 → 코딩테스트 → 1차 면접")
    [t] = detect(text)
    assert t["kind"] == "coding" and "maybe" not in t and "→" in t["evidence"]


def test_plain_process_is_not_maybe():
    [t] = detect("(1차 또는 2차 인터뷰 전형 중 라이브 코딩 테스트가 진행될 예정입니다.)")
    assert t["kind"] == "live" and "maybe" not in t


# ── 전형 단계(process_steps) ──────────────────────────────────────────────
from app.features.jobs.hiring_tests import process_steps  # noqa: E402


def names(text):
    steps = process_steps(text)
    return [s["name"] for s in steps] if steps else None


@pytest.mark.parametrize("text, want", [
    ("전형절차 : 서류전형 > 코딩테스트 > 1차면접 > 최종합격 ㆍ면접일정은 추후 통보",
     ["서류전형", "코딩테스트", "1차면접", "최종합격"]),
    ("접수방법 : 홈페이지 지원 전형절차 : 서류 → SKCT 전형 → 면접 전형 → 건강검진",
     ["서류", "SKCT 전형", "면접 전형", "건강검진"]),
    ("채용 절차는 서류 전형 > 과제 전형 > 실무 인터뷰 > 최종 합격으로 진행되며, 일부 절차는 조정될 수 있습니다.",
     ["서류 전형", "과제 전형", "실무 인터뷰", "최종 합격"]),
    ("■ 전형 절차\n- 서류 전형\n- 사전 과제\n- 기술 면접\n- 최종 합격\n\n■ 기타", ["서류 전형", "사전 과제", "기술 면접", "최종 합격"]),
])
def test_process_steps(text, want):
    assert names(text) == want


def test_process_marks_test_and_optional_steps():
    steps = process_steps("서류 → 코딩테스트 → 과제 전형 (필요할 경우) → 면접 → 최종 합격")
    by = {s["name"]: s for s in steps}
    assert by["코딩테스트"]["tests"] == ["coding"]
    assert by["과제 전형 (필요할 경우)"]["tests"] == ["assignment"] and by["과제 전형 (필요할 경우)"]["optional"]
    assert by["면접"]["tests"] == []


@pytest.mark.parametrize("text", [
    "Java > Kotlin > Spring 순으로 경험",           # 단계 낱말이 없다
    "서류 > 면접",                                   # 두 단계뿐
    "",
])
def test_no_process(text):
    assert process_steps(text) is None


# ── 전형 갈래(stages_in) — 준비 팁의 열쇠 ─────────────────────────────────
from app.features.jobs.hiring_tests import STAGE_KEYS, stages_in  # noqa: E402


@pytest.mark.parametrize("text, want", [
    ("2차 컬쳐핏 인터뷰", ["culture"]),
    ("문화적합성 인터뷰", ["culture"]),
    ("레퍼런스 체크", ["reference"]),
    ("처우 협의", ["offer"]),
    ("전화 인터뷰", ["screen"]),
    ("SKCT 전형", ["aptitude"]),
    ("1차 기술 면접", ["tech"]),
    ("2차 임원면접", ["exec"]),
    ("PT 면접", ["presentation"]),
    ("1차 합격 발표", []),                  # 알림이지 발표 면접이 아니다
    ("Python 개발 경험", []),               # 'pt' 가 PT 면접으로 잡히면 안 된다
    ("서류 전형", []),
])
def test_stages_in(text, want):
    assert stages_in(text) == want


def test_stage_keys_match_prep_guide():
    """준비 팁 원고(jd-viewer/public/prep/stages.json)의 갈래가 규칙과 같아야 — 어긋나면 팁이 안 뜬다."""
    import json
    from pathlib import Path
    doc = json.loads((Path(__file__).resolve().parents[4] / "jd-viewer" / "public" / "prep" / "stages.json")
                     .read_text(encoding="utf-8"))
    assert set(doc["stages"]) == set(STAGE_KEYS)
    assert set(doc["order"]) == set(STAGE_KEYS)
    for k, g in doc["stages"].items():
        assert g["name"] and g["what"] and len(g["tips"]) >= 2, k
        assert len(g["pitfalls"]) >= 2 and len(g["plan"]) >= 2, k          # 왜 조심·어떻게 준비는 빠지면 안 된다
