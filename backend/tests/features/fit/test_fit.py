"""맞춤순 — 프로필 문장(관심 분야+이력서), 점수와 순서, 숨기는 공고가 없는지(DB 없이)."""
from __future__ import annotations

from app.features.fit import service


def row(i, sim=None, roles=(), career="정보없음", region="서울", size=None, stacks=()):
    return {"id": i, "site": "wanted", "pid": str(i), "url": f"https://x/{i}", "company_slug": f"c{i}",
            "roles": list(roles), "career_bucket": career, "region": region, "company_size": size,
            "stacks_lc": list(stacks), "sim": sim}


PREFS = {"roles": ["백엔드"], "careers": ["신입/무관"], "regions": ["서울"], "sizes": [], "stacks": ["Java", "Spring"]}


def test_profile_basis_switches_to_resume_when_written():
    text, basis = service.profile_text(PREFS, [])
    assert basis == "prefs" and "희망 직군: 백엔드" in text
    text, basis = service.profile_text(PREFS, [{"title": "백엔드 신입 이력서", "note": "Spring Boot 로 결제 API 개발", "created_at": "2026-12-04"}])
    assert basis == "resume+prefs" and "결제 API" in text
    assert service.profile_text(None, [])[1] == "none"
    assert service.profile_text(None, [{"title": "", "note": ""}])[1] == "none"


def test_latest_resume_wins():
    text, _ = service.profile_text(None, [{"title": "옛 이력서", "note": "PHP", "created_at": "2025-01-01"},
                                          {"title": "새 이력서", "note": "Kotlin", "created_at": "2026-11-01"}])
    assert "Kotlin" in text and "PHP" not in text


def test_bonuses_reorder_and_nothing_is_dropped():
    rows = [row(1, sim=0.60), row(2, sim=0.55, roles=["백엔드"], career="신입/무관", stacks=["java", "spring"]),
            row(3, sim=None, roles=["게임"]), row(4, sim=0.58, region="부산")]
    ranked = service.rank_rows(rows, PREFS)
    assert [r["id"] for r in ranked][0] == 2                      # 유사도는 조금 낮아도 직군·경력·기술이 맞으면 위로
    assert sorted(r["id"] for r in ranked) == [1, 2, 3, 4]         # 숨기지 않는다
    top = ranked[0]
    assert top["why"] == ["직군", "경력", "지역", "기술 2"] and top["key"] == "wanted-2"


def test_missing_embedding_uses_floor():
    ranked = service.rank_rows([row(1, sim=None), row(2, sim=0.5)], {})
    assert [r["id"] for r in ranked] == [2, 1] and ranked[1]["score"] == service.NO_SIM


def test_cache_is_keyed_by_profile(monkeypatch):
    calls = {"n": 0}
    state = {"resumes": []}
    monkeypatch.setattr(service.account_repo, "preferences", lambda uid: PREFS)
    monkeypatch.setattr(service.account_repo, "resumes", lambda uid: state["resumes"])
    monkeypatch.setattr(service, "embed_query", lambda t: None)

    def rows(emb):
        calls["n"] += 1
        return [row(1, sim=0.5)]
    monkeypatch.setattr(service.repository, "active_with_similarity", rows)
    service._cache.clear()
    service.ranking(9)
    service.ranking(9)
    assert calls["n"] == 1                                         # 같은 프로필 → 캐시
    state["resumes"] = [{"title": "새 이력서", "note": "Go", "created_at": "2026-12-04"}]
    assert service.ranking(9)["basis"] == "resume+prefs" and calls["n"] == 2   # 이력서를 쓰면 다시 잰다
