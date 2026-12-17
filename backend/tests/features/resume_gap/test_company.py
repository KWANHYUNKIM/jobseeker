"""회사 화면 계산 — 공고마다 판정한 줄을 합치기(같은 줄은 한 번, '공고 N건 중 k건'), 순서, 기술 셈, 직군 칩, 목표 열쇠.
DB·네트워크 없음(build_view 는 test_compute 와 같은 가짜 공고·프로필로 돌린다)."""
from __future__ import annotations

import json
import re

from app.features.resume_gap import compute as C
from app.features.resume_gap import service as S
from tests.features.resume_gap.test_compute import SECS, docs, prof, row

BANNED = re.compile(r"합격률|확률|점수|퍼센트|부족|모자라|미달|탈락")


def ln(h: str, kind: str, status: str, **over) -> dict:
    it = {"hash": h, "kind": kind, "text": f"줄 {h}", "status": status, "partial": False, "or_line": False,
          "stacks_met": [], "stacks_missing": [], "stacks_alt": [], "quote": None, "learn": [], "project": None,
          "no_material": False, "evidence_only": False, "tier": None, "rank": None}
    it.update(over)
    return it


def learn(ref: str) -> dict:
    return {"ref": ref, "kind": "docs", "title": ref}


def test_same_line_is_one_row_with_posting_counts():
    a = {"lines": [ln("a" * 16, "required", "missing", stacks_missing=["Kafka"], learn=[learn("docs:kafka")]),
                   ln("b" * 16, "preferred", "met", quote={"section": "career", "text": "x"})], "conditions": []}
    b = {"lines": [ln("a" * 16, "preferred", "missing", stacks_missing=["Kafka"], learn=[learn("book:kafka")]),
                   ln("c" * 16, "required", "unknown")], "conditions": []}
    c = {"lines": [ln("a" * 16, "required", "missing", stacks_missing=["Kafka"], learn=[learn("docs:kafka")]),
                   ln("a" * 16, "preferred", "missing")], "conditions": []}          # 한 공고에 두 번 — 한 번만 센다
    m = C.merge_company([("w-1", a), ("w-2", b), ("w-3", c)])
    by = {it["hash"]: it for it in m["lines"]}
    k = by["a" * 16]
    assert (k["k"], k["k_req"], k["k_pref"]) == (3, 2, 1) and k["postings"] == ["w-1", "w-2", "w-3"]
    assert k["kind"] == "required"                                       # 한 공고라도 자격요건이면 자격요건 줄
    assert [x["ref"] for x in k["learn"]] == ["docs:kafka", "book:kafka"]  # 겹친 자료는 한 번
    assert by["b" * 16]["kind"] == "preferred" and by["b" * 16]["k"] == 1 and by["b" * 16]["quote"]
    assert len(m["lines"]) == 3


def test_status_is_majority_and_ties_do_not_hide_gaps():
    h = "d" * 16
    two_met = [("p1", {"lines": [ln(h, "required", "met")]}), ("p2", {"lines": [ln(h, "required", "met")]}),
               ("p3", {"lines": [ln(h, "required", "missing", stacks_missing=["Go"])]})]
    assert C.merge_company(two_met)["lines"][0]["status"] == "met"
    tie = [("p1", {"lines": [ln(h, "required", "met")]}), ("p2", {"lines": [ln(h, "required", "missing")]})]
    it = C.merge_company(tie)["lines"][0]
    assert it["status"] == "missing" and it["no_material"] is True       # 동점이면 빈칸을 숨기지 않는 쪽


def test_conditions_counted_once_per_posting():
    cond = {"hash": "e" * 16, "kind": "years", "line_kind": "required", "text": "경력 3년 이상", "status": "missing",
            "detail": ""}
    m = C.merge_company([("p1", {"lines": [], "conditions": [cond, dict(cond)]}), ("p2", {"lines": [], "conditions": [cond]})])
    assert len(m["conditions"]) == 1 and m["conditions"][0]["k"] == 2 and m["conditions"][0]["postings"] == ["p1", "p2"]


def test_rank_required_first_then_how_many_postings_ask():
    lines = [ln("1" * 16, "preferred", "missing", k=5, k_req=0), ln("2" * 16, "required", "missing", k=1, k_req=1),
             ln("3" * 16, "required", "missing", k=4, k_req=3), ln("4" * 16, "required", "met", k=4, k_req=4),
             ln("5" * 16, "required", "unknown", k=2, k_req=2)]
    gaps = C.rank_company_gaps(lines)
    assert [g["hash"][0] for g in gaps] == ["3", "2", "1"]               # 자격요건(k_req 큰 순) → 우대
    assert [it["hash"][0] for it in lines] == ["3", "2", "1", "5", "4"]  # ? 와 ✓ 는 빈칸 뒤
    assert [g["rank"] for g in gaps] == [1, 2, 3]


def test_build_view_per_posting_then_merge_counts_k_of_n():
    p = prof()
    r1 = row()
    r2 = row(id=2, pid="200", url="https://www.wanted.co.kr/wd/200",
             qualifications="- Java, Spring Boot 기반 API 개발 경험\n- Go 서비스 운영 경험", preferences="")
    bodies = [(f"wanted-{r['pid']}", C.build_view(r, p, SECS, docs())) for r in (r1, r2)]
    m = C.merge_company(bodies)
    api = next(it for it in m["lines"] if it["text"].startswith("Java, Spring Boot"))
    assert api["k"] == 2 and api["status"] == "met"
    go = next(it for it in m["lines"] if it["text"].startswith("Go 서비스"))
    assert go["k"] == 1 and go["postings"] == ["wanted-200"]
    gaps = C.rank_company_gaps(m["lines"])
    counts = C.line_counts(m["lines"])
    assert counts["required"]["total"] == sum(1 for it in m["lines"] if it["kind"] == "required")
    assert gaps and BANNED.search(json.dumps(m, ensure_ascii=False)) is None


def test_company_skills_counts_and_share_threshold():
    rows = [{"stacks": ["Java", "Kafka"], "qualifications": "- Spring Boot 경험", "preferences": ""} for _ in range(3)]
    rows.append({"stacks": [], "qualifications": "", "preferences": ""})                 # 읽을 것 없는 공고는 분모에서 뺀다
    out = C.company_skills(rows, {"java"})
    assert out["n_read"] == 3
    java = next(s for s in out["skills"] if s["key"] == "java")
    assert java["k"] == 3 and java["mine"] is True and java["share"] is None             # 5건 밑 — 비율 없음
    many = C.company_skills(rows[:3] * 2, set())
    assert next(s for s in many["skills"] if s["key"] == "kafka")["share"] == 100


def test_role_groups_most_postings_first():
    rows = [{"roles": ["백엔드"]}, {"roles": ["백엔드", "데이터"]}, {"roles": ["데이터", "요리"]}, {"roles": ["프론트엔드"]}]
    assert C.role_groups(rows, S.ROLES) == [{"role": "백엔드", "n": 2}, {"role": "데이터", "n": 2},
                                            {"role": "프론트엔드", "n": 1}]


def test_company_ref_and_single_flight():
    assert S.company_ref(12, "백엔드") == "12|백엔드" and S.company_ref(3, None) == "3|*"
    f = S._Flight(60, max_keys=2)                                                         # noqa: SLF001
    calls = []
    assert f.get("a", lambda: calls.append(1) or "A") == "A"
    assert f.get("a", lambda: calls.append(1) or "B") == "A" and calls == [1]
    f.get("b", lambda: "B")
    f.get("c", lambda: "C")
    assert len(f.cache) == 2                                                              # 열쇠 수 상한
