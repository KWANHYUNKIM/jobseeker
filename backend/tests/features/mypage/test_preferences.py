"""관심 분야 — 허용 목록 밖 값은 버리고, 순서·중복을 정리한다(DB 없이 도는 단위 테스트)."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.features.account import service
from app.features.account.schemas import PreferencesIn


def test_unknown_values_are_dropped_and_order_is_canonical():
    p = service.clean_preferences(PreferencesIn(
        roles=["보안", "백엔드", "마케팅", "백엔드"], careers=["3-4년", "신입/무관", "10년"],
        regions=["경기", "서울", "도쿄"], sizes=["중소기업", "대기업", "스타트업"], apply_default=False))
    assert p["roles"] == ["백엔드", "보안"]
    assert p["careers"] == ["신입/무관", "3-4년"]
    assert p["regions"] == ["서울", "경기"]
    assert p["sizes"] == ["대기업", "중소기업"]
    assert p["apply_default"] is False


def test_stacks_are_trimmed_deduped_and_safe():
    p = service.clean_preferences(PreferencesIn(stacks=[" Java ", "java", "C++", "Node.js", "<script>", "", "x" * 50]))
    assert p["stacks"] == ["Java", "C++", "Node.js"]


def test_too_many_items_is_422():
    with pytest.raises(ValidationError):
        PreferencesIn(stacks=[f"s{i}" for i in range(21)])


def test_empty_preferences_default(monkeypatch):
    monkeypatch.setattr(service.repo, "preferences", lambda uid: None)
    p = service.preferences(1)
    assert p["roles"] == [] and p["apply_default"] is True


def test_save_passes_cleaned_values(monkeypatch):
    seen = {}

    def fake(uid, p):
        seen.update(p, uid=uid)
        return p
    monkeypatch.setattr(service.repo, "save_preferences", fake)
    service.save_preferences(7, PreferencesIn(roles=["데이터", "nope"]))
    assert seen["uid"] == 7 and seen["roles"] == ["데이터"]
