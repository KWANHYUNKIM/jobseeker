"""맞는 회사 고르기 — 필터·RRF·묶기·계열 상한·채우지 않음·권유 규칙·비슷한 정도 단계. DB·네트워크 없음."""
from __future__ import annotations

import itertools

from app.features.resume_fit import profile as P
from app.features.resume_fit import ranking as R
from app.features.resume_fit import service as S

_ids = itertools.count(1000)

QUAL = "- Java, Spring 기반 서버 개발 경험\n- 경력 3년 이상\n- Kafka 메시지 처리 경험\n- 대용량 트래픽 주문 처리 경험"


def prof(**over) -> dict:
    p = {"stacks": ["Java", "Spring", "Kafka", "MySQL"], "years": 4, "entry": False, "roles": ["백엔드"], "regions": [],
         "edu": "한국대학교 컴퓨터공학과 졸업", "tokens": P.tokens("주문 트래픽 처리 서버 결제 정산 메시지 소비자 대용량")}
    p.update(over)
    p["stacks_lc"] = {s.lower() for s in p["stacks"]}
    return p


def job(**over) -> dict:
    i = over.pop("id", None) or next(_ids)
    r = {"id": i, "site": "wanted", "pid": str(i), "title": f"서버 개발자 {i}", "company_id": i, "company_name": f"회사{i}",
         "company_slug": f"c{i}", "company_norm": f"회사{i}", "career_min": 3, "accepts_entry": False,
         "qualifications": QUAL, "preferences": "- Redis 경험", "roles": ["백엔드"], "career_bucket": "3-4년",
         "region": "서울", "stacks": ["Java", "Spring", "Kafka", "Redis"], "stacks_lc": ["java", "spring", "kafka", "redis"],
         "status": "active", "status_source": "ledger", "dday": 20, "deadline": None, "grp": i, "sim": 0.6}
    r.update(over)
    return r


# ── 공고 줄 ─────────────────────────────────────────────

def test_posting_lines_strip_bullets_and_headings():
    lines = R.posting_lines("[자격요건]\n• Java 경험\n1. 경력 3년 이상\n\n우대사항\n- 짧\n" + "가" * 300)
    assert lines[0] == "Java 경험" and lines[1] == "경력 3년 이상"
    assert all(len(x) <= R.LINE_CHARS for x in lines)
    assert "우대사항" not in lines


def test_analyze_line_years_stack_edu_unknown():
    p = prof(years=2)
    stacks = ["Java", "Go"]
    assert R.analyze_line("경력 3년 이상", posting_stacks=stacks, prof=p)["status"] == "missing"
    assert R.analyze_line("경력 2년 이상", posting_stacks=stacks, prof=p)["status"] == "met"
    x = R.analyze_line("Go 또는 Java 경험", posting_stacks=stacks, prof=p)
    # '하나만' 묶음에서 고르지 않은 Go 는 빠진 것이 아니라 다른 선택지(stacks_alt)다
    assert x["status"] == "met" and x["stacks_met"] == ["Java"] and x["stacks_missing"] == [] and x["stacks_alt"] == ["Go"]
    assert R.analyze_line("Go 언어 경험", posting_stacks=stacks, prof=p)["status"] == "missing"
    assert R.analyze_line("석사 이상", posting_stacks=[], prof=p)["status"] == "missing"
    assert R.analyze_line("컴퓨터 관련 전공", posting_stacks=[], prof=p)["status"] == "met"
    assert R.analyze_line("원활한 협업 태도", posting_stacks=[], prof=p)["status"] == "unknown"
    assert R.analyze_line("대용량 트래픽 주문 처리", posting_stacks=[], prof=p)["status"] == "met"
    assert R.analyze_line("경력 3년 이상", posting_stacks=[], prof=prof(years=None))["status"] == "unknown"


def test_entry_line_met_for_entry_member():
    p = prof(years=0, entry=True)
    assert R.analyze_line("신입 또는 경력 2년 이상", posting_stacks=[], prof=p)["status"] == "met"


# ── 필터 ────────────────────────────────────────────────

def test_filters_count_each_reason():
    rows = [job(), job(status="closed"), job(dday=-1), job(career_min=7), job(roles=["프론트엔드"]),
            job(id=5001, grp=5001), job(company_id=777)]
    p = prof()
    passed, f = R.apply_filters(rows, p, applied_refs={"wanted-5001"}, dismissed_companies={777})
    assert len(passed) == 1
    assert f["removed"] == {"closed": 1, "deadline": 1, "career": 1, "role": 1, "region": 0, "applied": 1, "dismissed": 1}
    assert f["applied"]["role"] and not f["applied"]["region"]


def test_applied_drops_whole_duplicate_group():
    a, b = job(id=6001, grp=6001), job(id=6002, grp=6001, site="jumpit")
    passed, f = R.apply_filters([a, b], prof(), applied_refs={"jumpit-6002"}, dismissed_companies=set())
    assert passed == [] and f["removed"]["applied"] == 2


def test_career_filter_entry_and_gap():
    e = prof(years=0, entry=True)
    assert R.career_filter(job(accepts_entry=True, career_min=None), e) == (True, True)
    assert R.career_filter(job(accepts_entry=None, career_min=None, career_bucket="정보없음"), e) == (True, False)
    assert R.career_filter(job(accepts_entry=False, career_min=3, career_bucket="3-4년"), e) == (False, True)
    x = prof(years=2)
    assert R.career_filter(job(career_min=3), x) == (True, True)       # 1년 모자람은 남기고 '안 보이는 줄'로
    assert R.career_filter(job(career_min=4), x)[0] is False
    assert R.career_filter(job(career_min=9), prof(years=None)) == (True, False)


# ── RRF ────────────────────────────────────────────────

def test_rrf_k60_and_tie_by_id():
    lists = {"vector": {1: 1, 2: 2}, "stack": {2: 1, 1: 2}, "coverage": {}}
    out = R.rrf(lists)
    assert [i for i, _ in out] == [1, 2]                  # 같은 합 → id 작은 쪽
    assert abs(out[0][1] - (1 / 61 + 1 / 62)) < 1e-12
    out = R.rrf({"vector": {1: 1}, "stack": {2: 1}, "coverage": {2: 3}})
    assert [i for i, _ in out] == [2, 1]


def test_three_lists_rules():
    rows = [job(id=1, sim=0.7), job(id=2, sim=None), job(id=3, stacks=["Java"], stacks_lc=["java"])]
    for r in rows:
        r["an"] = R.analyze_posting(r, prof())
    ls = R.three_lists(rows)
    assert 2 not in ls["vector"]
    assert 3 not in ls["stack"]                           # 공고 기술 3개 미만은 기술 목록에 없다
    assert ls["vector"][1] == 1


# ── 묶기·회사·계열·채우지 않음 ─────────────────────────────

def test_dedupe_one_per_group_prefers_representative():
    rows = [job(id=11, grp=10, site="jumpit"), job(id=10, grp=10), job(id=12, grp=12)]
    out = R.fold_groups(rows)
    assert sorted(r["id"] for r in out) == [10, 12]
    assert next(r for r in out if r["id"] == 10)["group_ids"] == [10, 11]


def test_company_once_and_family_cap():
    rows = [job(company_id=1, company_norm="토스뱅크"), job(company_id=1, company_norm="토스뱅크"),
            job(company_id=2, company_norm="토스증권"), job(company_id=3, company_norm="토스페이먼츠"),
            job(company_id=4, company_norm="가나다")]
    out = R.pick(rows, prof())
    cids = [c["row"]["company_id"] for c in out["cards"]]
    assert len(cids) == len(set(cids))
    assert sum(1 for c in out["cards"] if c["family"] == "토스") == 2
    assert 4 in cids
    assert out["cards"][0]["also"] is not None or 1 not in cids[:1]


def test_never_padded_and_limit():
    out = R.pick([job(), job()], prof())
    assert len(out["cards"]) == 2
    out = R.pick([job() for _ in range(9)], prof())
    assert len(out["cards"]) == R.MAX_COMPANIES
    assert [c["position"] for c in out["cards"]] == [1, 2, 3, 4, 5]


def test_vector_only_card_is_not_shown():
    r = job(stacks=["Rust", "Elixir", "Haskell"], stacks_lc=["rust", "elixir", "haskell"], qualifications="- 원활한 협업 태도",
            preferences="", sim=0.9)
    assert R.pick([r], prof())["cards"] == []


def test_empty_when_nothing_passes():
    out = R.pick([job(status="closed")], prof())
    assert out["cards"] == [] and out["n_candidates"] == 1 and out["n_passed"] == 0


# ── 권유 ────────────────────────────────────────────────

def _one(row, p=None, **kw):
    return R.pick([row], p or prof(), **kw)["cards"][0]


def test_nudge_fires_only_when_all_hold():
    assert _one(job())["nudge"] is True
    assert _one(job(status_source="unknown"))["nudge"] is False                       # 모집 상태 확인 안 됨
    assert _one(job(), prof(years=2))["nudge"] is False                               # 3년 이상 줄이 모자람
    assert _one(job(), prof(roles=[]))["nudge"] is False                              # 직군 필터가 안 걸림
    assert _one(job(career_min=None, accepts_entry=None))["nudge"] is False           # 공고 경력 정보 없음
    assert _one(job(qualifications="- Go 언어 경험\n- Java 경험", stacks=["Go", "Java", "Spring"],
                    stacks_lc=["go", "java", "spring"]))["nudge"] is False            # 필수 기술 줄 하나가 빠짐
    assert _one(job(qualifications=""))["nudge"] is False                             # 자격요건 줄이 없음


def test_nudge_only_inside_top3():
    rows = [job(sim=0.9 - i * 0.01) for i in range(5)]
    cards = R.pick(rows, prof())["cards"]
    assert [c["nudge"] for c in cards] == [True, True, True, False, False]


def test_nudge_not_again_for_other_posting_of_same_company():
    r = job()
    assert _one(r, nudged_companies={r["company_id"]: {999999}})["nudge"] is False
    assert _one(r, nudged_companies={r["company_id"]: {r["id"]}})["nudge"] is True    # 같은 공고면 계속 보인다


def test_nudge_trigger_deadline():
    assert _one(job(dday=3))["nudge_trigger"] == "deadline_soon"
    assert _one(job(dday=None))["nudge_trigger"] == "list"


# ── 비슷한 정도 ─────────────────────────────────────────

def test_band_thresholds():
    assert R.band(0.62, 3, 4, 2) == "high"
    assert R.band(0.62, 1, 4, 2) == "mid"           # 코사인은 높아도 자격요건 절반 미만이면 한 단계 낮춘다
    assert R.band(0.55, 4, 4, 3) == "mid"
    assert R.band(0.549, 4, 4, 3) == "some"
    assert R.band(0.70, 0, 0, 0) == "high"          # 자격요건 줄이 없는 공고는 코사인만
    assert R.band(None, 4, 4, 2) == "high"          # 벡터가 없을 때(Ollama 꺼짐)
    assert R.band(None, 2, 4, 0) == "mid"
    assert R.band(None, 0, 4, 1) == "some"
    assert set(R.BAND_LABEL) == {"high", "mid", "some"}


def test_copy_has_no_score_or_pass_wording():
    import re
    banned = re.compile(r"합격률|확률|점수|%|퍼센트|붙을|보장|놓치지|지금 지원하세요")
    texts = [*R.BAND_LABEL.values(), R.NUDGE_TEXT, S.COMPARED, S.coverage_text({"required_total": 6, "required_met": 5}),
             S.coverage_text({"required_total": 0, "required_met": 0})]
    for t in texts:
        assert not banned.search(t), t
    assert S.coverage_text({"required_total": 6, "required_met": 5}) == "자격요건 6줄 중 5줄이 내 경험과 맞아요"


# ── 카드 근거와 이력서 줄 ─────────────────────────────────

SECS = {"intro": "주문·결제 백엔드를 만드는 개발자입니다", "career": "가나다소프트 2021.03 ~ 2025.08\n- Kafka 로 주문 이벤트 소비자를 만들었습니다\n- 회식 담당",
        "project": "- Spring Boot 로 정산 API 를 만들어 대용량 트래픽 주문을 처리했습니다", "skill": "Java, Spring, Kafka, MySQL", "edu": "한국대학교"}


def test_card_reasons_store_line_numbers_not_text_and_render_quotes():
    p = S.build_profile(SECS, {"roles": ["백엔드"]}, ["Java", "Spring", "Spring Boot", "Kafka", "MySQL", "Redis"])
    assert p["years"] == 4 and "Kafka" in p["stacks"]
    card = R.pick([job(main_tasks="주문 이벤트 처리")], p)["cards"][0]
    reasons = S.card_reasons(card, p, p["lines"])
    blob = str(reasons)
    assert "회식" not in blob and "소비자를 만들었습니다" not in blob      # 이력서 글은 근거에 없다
    assert reasons["resume_lines"] and all(set(x) == {"section", "line_no"} for x in reasons["resume_lines"])
    out = S.render_card(1, reasons, band="high", nudge=True, secs=SECS)
    quoted = [x["text"] for x in out["resume_lines"]]
    assert any("Kafka" in q for q in quoted) and not any("회식" in q for q in quoted)
    assert 1 <= len(quoted) <= 3
    assert out["posting_path"] == f"/jobs/{reasons['posting']['key']}"
    assert out["nudge_text"] == R.NUDGE_TEXT
    assert out["coverage_text"].startswith("자격요건 4줄 중")
    assert "score" not in out and "sim" not in out


def test_cold_reasons():
    p = S.build_profile({"intro": "", "career": "", "project": "짧은 글", "skill": "Java", "edu": ""}, None, ["Java"])
    assert set(S.cold_reasons(p)) == {"few_stacks", "short_experience"}


def test_missing_detail_years_wording():
    p = prof(years=2)
    line = R.analyze_line("경력 3년 이상", posting_stacks=[], prof=p)
    assert S._missing_detail(line, p) == "공고 3년 이상 · 이력서 2년"
    line = R.analyze_line("Go 언어 경험", posting_stacks=["Go"], prof=p)
    assert "부족" not in S._missing_detail(line, p) and "안 보여요" in S._missing_detail(line, p)


def test_no_contact_column_anywhere_in_feature():
    import pathlib
    root = pathlib.Path(S.__file__).parent
    for f in root.glob("*.py"):
        assert "contact" not in f.read_text(encoding="utf-8"), f.name


def test_line_with_my_stack_name_counts_even_without_posting_chip():
    from app.features.resume_fit import ranking
    prof = {"stacks_lc": {"git", "java"}, "tokens": set(), "years": 2, "edu": ""}
    r = ranking.analyze_line("Git을 이용한 형상 관리 경험", posting_stacks=["Java"], prof=prof)
    assert r["status"] == "met" and r["stacks_met"] == ["Git"] and "stack_match" in r["codes"]
