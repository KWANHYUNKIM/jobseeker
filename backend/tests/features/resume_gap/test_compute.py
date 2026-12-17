"""빈칸 화면 계산 — 줄 상태·조건 칸·배울 것 잇기·프로젝트·셈·직무 숫자·문구. DB·네트워크 없음."""
from __future__ import annotations

import json
import pathlib
import re

from app.features.resume_fit import service as fit_service
from app.features.resume_gap import compute as C
from app.features.resume_gap import content as K
from app.features.resume_gap import service as S
from app.features.resume_gap import templates as TP

VOCAB = ["Java", "Spring Boot", "Spring", "Kafka", "MySQL", "Redis", "Docker", "Kubernetes", "Kotlin", "AWS"]
SECS = {"intro": "주문·결제 백엔드를 만드는 개발자입니다",
        "career": "가나다소프트 · 백엔드 · 2023.01 ~ 2025.08\n- Spring Boot 로 결제 API 를 만들었습니다\n- 회식 담당",
        "project": "정산 개편 · 2024.02 ~ 2024.06\n기술: Java, MySQL\n- MySQL 인덱스로 정산 조회를 고쳤습니다",
        "skill": "언어: Java\nDB: MySQL", "edu": "한국대학교 컴퓨터공학과 졸업"}
LONG = "Kafka 기반 이벤트 처리 시스템을 설계하고 운영해 본 경험이 있으며 " + "대용량 메시지의 순서 보장과 재처리 전략을 " * 6 + "설명할 수 있는 분"


def prof(secs=SECS, roles=("백엔드",)):
    return fit_service.build_profile(secs, {"roles": list(roles)}, VOCAB)


def row(**over):
    r = {"id": 1, "site": "wanted", "pid": "100", "title": "서버 개발자", "url": "https://www.wanted.co.kr/wd/100",
         "company_id": 7, "company_name": "가나다", "company_slug": "ganada", "company_norm": "가나다",
         "qualifications": "- Java, Spring Boot 기반 API 개발 경험\n- 경력 3년 이상 Kafka 운영 경험\n- 학사 이상\n"
                           f"- {LONG}\n- 원활한 협업 태도",
         "preferences": "- Docker, Kubernetes 운영 경험\n- Redis 캐시 설계 경험", "roles": ["백엔드"],
         "career_bucket": "3-4년", "stacks": ["Java", "Spring Boot", "Kafka", "Docker", "Kubernetes", "Redis", "AWS"],
         "status": "active", "deadline": None, "dday": 10}
    r.update(over)
    return r


GUIDE_POSTING = {"url": "https://www.wanted.co.kr/wd/100", "study": [
    {"topic": "Kafka 소비자 재처리", "from": "qualification", "quote": "• " + LONG[:120],
     "gap_check": "오프셋을 언제 커밋하나?", "drill": "토픽 하나에 소비자 둘을 붙여 재처리를 시험한다.", "hours": 6,
     "resources": [{"title": "Kafka docs", "url": "https://kafka.apache.org/documentation/", "kind": "docs"},
                   {"title": "bad", "url": "javascript:alert(1)", "kind": "docs"}]},
    {"topic": "업무 항목", "from": "task", "quote": "Java, Spring Boot 기반 API 개발 경험", "drill": "x"}]}
BOOKS = {"books": [{"id": "docker", "title": "개발자를 위한 도커", "blurb": "명령과 출력"},
                   {"id": "kubernetes", "title": "쿠버네티스 입문"}]}
LECTURES = {"items": [{"id": "lec1", "title_ko": "캐시 이야기", "tags": ["Redis"], "level": "입문", "one_line": "캐시"}]}


def docs(**over):
    d = {"guide": ("ganada", GUIDE_POSTING), "role": None, "lectures": LECTURES, "books": BOOKS}
    d.update(over)
    return d


def view(**over):
    p = prof()
    return C.build_view(row(**over), p, SECS, docs()), p


# ── 줄 상태와 조건 칸 ──────────────────────────────────────

def test_line_statuses_and_conditions_are_split():
    v, p = view()
    by = {it["text"][:12]: it for it in v["lines"]}
    api = next(it for it in v["lines"] if it["text"].startswith("Java, Spring Boot"))
    assert api["status"] == "met" and api["quote"] and "Spring Boot" in api["quote"]["text"]
    assert "회식" not in json.dumps(v, ensure_ascii=False)                      # 증명 줄은 그 줄에 맞는 것만
    kafka = next(it for it in v["lines"] if it["text"].startswith("경력 3년 이상 Kafka"))
    assert kafka["status"] == "missing" and kafka["stacks_missing"] == ["Kafka"]
    # 햇수는 조건 칸으로(배울 것이 붙지 않는다), 같은 줄의 기술은 줄로
    cond = {c["kind"]: c for c in v["conditions"]}
    assert cond["years"]["status"] == "missing" and "이력서 기간 합 2년" in cond["years"]["detail"]
    assert cond["edu"]["status"] == "met"
    assert not any(it["text"] == "학사 이상" for it in v["lines"])
    unk = next(it for it in v["lines"] if it["text"] == "원활한 협업 태도")
    assert unk["status"] == "unknown" and unk["learn"] == [] and unk["project"] is None
    assert by


def test_partial_and_line_is_missing_with_names():
    v, _ = view()
    dk = next(it for it in v["lines"] if it["text"].startswith("Docker, Kubernetes"))
    assert dk["status"] == "missing" and set(dk["stacks_missing"]) == {"Docker", "Kubernetes"}


def test_order_follows_r4_tiers_and_gaps_list():
    # R4_gap_ranking §4: 필수 빠짐 → 필수 일부 → 근거 적기 → 우대 빠짐 → 확인 못함 → 맞음
    v, _ = view()
    tiers = [it["tier"] for it in v["lines"]]
    assert [C.TIERS.index(t) for t in tiers] == sorted(C.TIERS.index(t) for t in tiers)
    assert [g["rank"] for g in v["gaps"]] == list(range(1, len(v["gaps"]) + 1))
    assert {g["tier"] for g in v["gaps"]} <= {"req", "req_partial", "evidence", "pref"}
    assert v["gaps_top"] == 5 and v["gaps_more"] == max(0, len(v["gaps"]) - 5)


def test_counts_and_status():
    v, _ = view()
    req = v["counts"]["required"]
    assert req["total"] == req["met"] + req["missing"] + req["unknown"]
    assert v["status"] == "ok" and v["gap_ver"] == C.GAP_VER
    assert v["chip_only"] == ["AWS"]                                          # 칩에만 있고 줄에는 없는 기술


def test_no_lines_and_none_missing():
    v, _ = view(qualifications="", preferences="")
    assert v["status"] == "no_lines" and v["lines"] == []
    v2, _ = view(qualifications="- Java 개발 경험", preferences="", stacks=["Java"])
    assert v2["status"] == "none_missing"


def test_hash_is_stable_and_shaped():
    assert C.line_hash("• Java 경험…") == C.line_hash("Java 경험") and re.fullmatch(r"[0-9a-f]{16}", C.line_hash("x"))


# ── 배울 것 ────────────────────────────────────────────────

def test_guide_item_joins_long_line_by_prefix_and_keeps_only_http_links():
    v, _ = view()
    long = next(it for it in v["lines"] if it["text"].startswith("Kafka 기반"))
    assert len(long["text"]) > 160                                            # 모든 글자를 읽었다
    g = [x for x in long["learn"] if x["kind"] == "guide"]
    assert g and g[0]["drill"] and [ln["url"] for ln in g[0]["links"]] == ["https://kafka.apache.org/documentation/"]
    # 'task' 항목은 줄에 붙지 않는다
    assert not any("업무 항목" == x["title"] for it in v["lines"] for x in it["learn"])


def test_book_and_lecture_by_stack_key_and_no_material_flag():
    v, _ = view()
    dk = next(it for it in v["lines"] if it["text"].startswith("Docker, Kubernetes"))
    assert any(x["ref"] == "book:docker" and x["path"] == "/wiki/docker" for x in dk["learn"])
    redis = next(it for it in v["lines"] if it["text"].startswith("Redis"))
    assert any(x["ref"] == "lecture:lec1" for x in redis["learn"])
    v2 = C.build_view(row(), prof(), SECS, docs(guide=None, lectures=None, books=None))
    k = next(it for it in v2["lines"] if it["text"].startswith("경력 3년 이상 Kafka"))
    assert k["learn"] == [] and k["no_material"] is True


def test_role_reading_line_joins():
    item = {"lines": [{"section": "qualification", "quote": "Redis 캐시 설계 경험이 있는 분", "short": "캐시를 직접 설계[1]",
                       "how_far": "만료·무효화까지{추론}", "study": ["r1"]}],
            "resources": [{"id": "r1", "title": "Redis docs", "url": "https://redis.io/docs/"}]}
    v = C.build_view(row(), prof(), SECS, docs(role=("ganada-server", item)))
    redis = next(it for it in v["lines"] if it["text"].startswith("Redis"))
    r = next(x for x in redis["learn"] if x["kind"] == "roles")
    assert r["title"] == "캐시를 직접 설계" and "{추론}" not in r["check"] and r["path"] == "/jobs/wanted-100"
    assert r["links"][0]["url"] == "https://redis.io/docs/"


# ── 근거가 될 프로젝트 ──────────────────────────────────────

def test_projects_drill_first_then_template_max_three_and_no_invented_numbers():
    v, _ = view()
    ps = v["projects"]
    assert 1 <= len(ps) <= C.PROJECTS_MAX
    assert ps[0]["source"] == "guide" or any(p["source"] == "guide" for p in ps)
    for p in ps:
        assert p["covers"] and all(re.fullmatch(r"[0-9a-f]{16}", h) for h in p["covers"])
        assert not re.search(r"\d+\s*(?:%|배|ms|초|건|만)", " ".join([p["title"], *p["build"]]))  # 숫자 결과를 지어내지 않는다
    tpl = [p for p in ps if p["source"] == "template"]
    assert all(TP.M in p["done_when"] for p in tpl)
    # 한 줄에 프로젝트는 하나까지
    assert all(isinstance(it["project"], (str, type(None))) for it in v["lines"])


def test_template_pick_role_group_then_any_then_generic():
    assert TP.pick("springboot", ["백엔드"])[0] == "tpl:springboot:backend"
    assert TP.pick("docker", ["데이터"])[0] == "tpl:docker:any"
    pid, t = TP.pick("someweird+lang", [])
    assert pid == "tpl:someweirdlang:generic" and t is TP.GENERIC


# ── 문구 ───────────────────────────────────────────────────

BANNED = re.compile(r"합격률|확률|점수|%|퍼센트|부족|모자라|미달|탈락|못 가|보장|붙을|해야 해요|필수 역량")


def test_wording_everywhere_has_no_score_or_lack_words():
    v, _ = view()
    # 공고 글·엔진 글은 남의 글이라 빼고, 우리가 만든 문구(조건 설명·틀·상태 코드)만 본다
    ours = [c["detail"] for c in v["conditions"]] + [x for p in v["projects"] if p["source"] == "template"
                                                       for x in (p["title"], p["done_when"], *p["build"])]
    assert not BANNED.search(" ".join(ours))
    assert not BANNED.search(C.COMPARED.replace("합격을 뜻하지 않아요", ""))
    for t in [*TP.TEMPLATES.values(), TP.GENERIC]:
        assert not BANNED.search(json.dumps(t, ensure_ascii=False)), t["title"]


def test_no_contact_column_anywhere_in_feature():
    root = pathlib.Path(C.__file__).parent
    for f in root.glob("*.py"):
        assert "contact" not in f.read_text(encoding="utf-8"), f.name


# ── 직무 숫자 ──────────────────────────────────────────────

def _rows(n, stacks=("Java", "Kafka"), company=None):
    return [{"id": i, "company_id": company or i, "stacks": list(stacks), "qualifications": "- Spring Boot 경험",
             "preferences": ""} for i in range(n)]


def test_role_counts_thresholds():
    assert C.role_counts(_rows(9))["status"] == "hidden" and C.role_counts(_rows(9))["skills"] == []
    few = C.role_counts(_rows(12))
    assert few["status"] == "few" and all(s["share"] is None for s in few["skills"])
    ok = C.role_counts(_rows(40) + [{"id": 99, "company_id": 1, "stacks": [], "qualifications": "", "preferences": ""}])
    assert ok["status"] == "ok" and ok["n"] == 40 and ok["n_unreadable"] == 1 and ok["n_total"] == 41
    java = next(s for s in ok["skills"] if s["key"] == "java")
    assert java["n"] == 40 and java["share"] == 100 and java["companies"] == 40
    sb = next(s for s in ok["skills"] if s["key"] == "springboot")
    assert sb["n_req"] == 40 and sb["name"] == "Spring Boot"


def test_role_counts_company_spread_and_mine():
    out = C.role_counts(_rows(30, company=5))
    assert next(s for s in out["skills"] if s["key"] == "java")["companies"] == 1
    mine = C.mark_mine(out["skills"], {"stacks": ["Spring Boot"]})
    assert next(s for s in mine if s["key"] == "springboot")["mine"] is True
    assert next(s for s in mine if s["key"] == "kafka")["mine"] is False


# ── 엔진 자료 잇기·입력 정리 ────────────────────────────────

def test_same_line_prefix_and_contains():
    assert K.same_line("Kafka 운영 경험이 있는 분…", "• Kafka 운영 경험이 있는 분과 함께")
    assert K.same_line("- Java 개발 경험", "Java 개발 경험")
    assert not K.same_line("Java", "Java 개발 경험이 있으신 분")                   # 8자 미만은 같은 글이어야
    assert not K.same_line("Kafka 운영 경험", "Redis 운영 경험")


def test_guide_posting_by_alias_url_and_duplicate():
    index = {"companies": [{"slug": "ganada", "name": "가나다", "aliases": ["㈜가나다"]}]}
    files = {"ganada": {"postings": [{"url": "u1", "duplicate_of": "u2"}, {"url": "u2", "study": [1]}]}}
    hit = K.guide_posting(index, files.get, ["(주)가나다"], "u1")
    assert hit and hit[0] == "ganada" and hit[1]["url"] == "u2"
    assert K.guide_posting(index, files.get, ["다른회사"], "u1") is None


def test_clean_url_and_note():
    import pytest
    from fastapi import HTTPException
    assert S.clean_url(" https://blog.example.com/post/1 ") == "https://blog.example.com/post/1"
    assert S.clean_url("") is None
    for bad in ("javascript:alert(1)", "http://user:pw@evil.example", "ftp://x.example/a", "https://a b"):
        with pytest.raises(HTTPException):
            S.clean_url(bad)
    assert S.clean_note("  메모\x00 줄 ") == "메모  줄" and S.clean_note("가" * 300) == "가" * 200


# ── R5 리뷰(2026-12-09): 조건 둘·빈칸 순서·근거 적기·분모·경력 구간 ─────────────────

def test_years_and_edu_on_one_line_give_two_conditions():
    from app.features.resume_fit import ranking as R
    p = fit_service.build_profile({**SECS, "edu": "한국대학교 경영학과 학사"}, {"roles": ["백엔드"]}, VOCAB)
    x = R.analyze_line("석사 이상, 경력 3년 이상", posting_stacks=[], prof=p)
    body, conds = C.split_line(x)
    assert body is None and {c["kind"]: c["status"] for c in conds} == {"years": "missing", "edu": "missing"}
    v = C.build_view(row(qualifications="- 석사 이상, 경력 3년 이상", preferences=""), p, SECS, docs())
    assert sorted(c["kind"] for c in v["conditions"]) == ["edu", "years"]


def test_evidence_tier_when_stack_only_in_skill_section():
    # Kafka 를 기술 칸에만 적었다 — ✓ 지만 '근거 적기' 빈칸(G-evidence), 경력 줄에 있는 Spring Boot 는 그냥 맞음
    secs = {**SECS, "skill": "언어: Java\nDB: MySQL\n메시징: Kafka"}
    p = fit_service.build_profile(secs, {"roles": ["백엔드"]}, VOCAB)
    v = C.build_view(row(qualifications="- Kafka 운영 경험\n- Spring Boot 기반 API 개발 경험", preferences=""), p, secs, docs())
    kafka = next(it for it in v["lines"] if it["text"].startswith("Kafka"))
    sb = next(it for it in v["lines"] if it["text"].startswith("Spring Boot"))
    assert kafka["status"] == "met" and kafka["evidence_only"] and kafka["tier"] == "evidence" and kafka["rank"] == 1
    assert sb["tier"] == "met" and sb["rank"] is None
    assert v["gaps"] == [{"hash": kafka["hash"], "tier": "evidence", "rank": 1}]


def test_gap_order_uses_market_frequency_then_companies_then_name():
    q = "- Kubernetes 운영 경험\n- Redis 캐시 경험\n- Kafka 운영 경험\n- Docker, Kotlin 경험"
    market = {"status": "ok", "n": 100, "n_lines": 80, "skills": [
        {"key": "kafka", "n_req": 40, "companies": 30}, {"key": "redis", "n_req": 40, "companies": 35},
        {"key": "kubernetes", "n_req": 10, "companies": 9}]}
    p = prof()
    v = C.build_view(row(qualifications=q, preferences=""), p, SECS, docs(), market)
    req = [it["text"] for it in v["lines"] if it["tier"] == "req"]
    assert req == ["Redis 캐시 경험", "Kafka 운영 경험", "Kubernetes 운영 경험", "Docker, Kotlin 경험"]
    # 시장 숫자가 없으면 공고 순서
    v0 = C.build_view(row(qualifications=q, preferences=""), p, SECS, docs())
    assert [it["text"] for it in v0["lines"] if it["tier"] == "req"] == [ln[2:] for ln in q.split("\n")]
    # 위 5개 + 외 N개
    many = "\n".join(f"- {s} 경험" for s in ("Kafka", "Redis", "Docker", "Kubernetes", "AWS", "Kotlin", "Go 언어"))
    vm = C.build_view(row(qualifications=many, preferences=""), p, SECS, docs())
    assert len(vm["gaps"]) == 7 and vm["gaps_more"] == 2


def test_market_note_counts_postings_for_weak_lines_only():
    q = "- Kafka 운영 경험\n- Java, Spring Boot 기반 API 개발 경험"
    market = {"status": "ok", "n": 100, "n_lines": 80, "role": "백엔드", "career": "3-4년", "skills": [
        {"key": "kafka", "name": "Kafka", "n_req": 40, "companies": 30}, {"key": "java", "name": "Java", "n_req": 50, "companies": 40}]}
    p = prof()
    v = C.build_view(row(qualifications=q, preferences=""), p, SECS, docs(), market)
    by = {it["text"]: it for it in v["lines"]}
    kafka, java = by["Kafka 운영 경험"], by["Java, Spring Boot 기반 API 개발 경험"]
    assert kafka["status"] == "missing" and java["status"] == "met" and not java["evidence_only"]
    assert kafka["market"] == {"stack": "Kafka", "n_req": 40, "n": 80, "companies": 30, "role": "백엔드", "career": "3-4년"}
    assert java["market"] is None                                     # 근거 있는 줄에는 붙이지 않는다
    small = {**market, "n_lines": 9, "n": 9}
    assert all(it["market"] is None for it in C.build_view(row(qualifications=q, preferences=""), p, SECS, docs(), small)["lines"])
    assert C.market_note({"status": "missing", "stacks_missing": ["Kafka"], "stacks_met": []}, None) is None


def test_role_counts_keeps_denominators_apart():
    lines_only = [{"id": i, "company_id": i, "stacks": [], "qualifications": "- Kafka 운영 경험", "preferences": ""}
                  for i in range(30)]
    chips_only = [{"id": 100 + i, "company_id": 100 + i, "stacks": ["Java"], "qualifications": "", "preferences": ""}
                  for i in range(30)]
    out = C.role_counts(lines_only + chips_only)
    assert out["n"] == 60 and out["n_lines"] == 30 and out["n_chips"] == 30
    kafka = next(s for s in out["skills"] if s["key"] == "kafka")
    java = next(s for s in out["skills"] if s["key"] == "java")
    assert kafka["n_req"] == 30 and kafka["share_req"] == 100 and kafka["share"] == 50 and kafka["share_chip"] == 0
    assert java["n_chip"] == 30 and java["share_chip"] == 100 and java["share_req"] == 0


def test_posting_keys_read_chipless_techs_like_the_line_view():
    r = {"stacks": ["Java"], "qualifications": "- Kotlin 개발 경험\n- 전자정부 표준프레임워크", "preferences": "- C사 협업"}
    anywhere, req, ok = C.posting_keys(r)
    assert ok and {"java", "kotlin", "egovframe"} <= anywhere and "c" not in anywhere and "kotlin" in req


def test_career_bucket_from_profile_years():
    assert C.career_bucket(0, True) == "신입/무관" and C.career_bucket(2, False) == "1-2년"
    assert C.career_bucket(3, False) == "3-4년" and C.career_bucket(7, False) == "5-7년" and C.career_bucket(12, False) == "8년+"
    assert C.career_bucket(None, None) is None
    assert set(filter(None, (C.career_bucket(y, y == 0) for y in range(20)))) == set(S.CAREERS)


def test_entry_accepting_line_condition_is_met_with_entry_wording():
    p = prof()                                                             # 2년
    v = C.build_view(row(qualifications="- 신입 또는 경력 3년 이상", preferences=""), p, SECS, docs())
    c = v["conditions"][0]
    assert c["status"] == "met" and c["detail"] == "신입도 받는 줄이에요"
