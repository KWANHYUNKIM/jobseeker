"""주소 신뢰도 모델 — 라벨이 모자라면 꺼지고, 갈리는 특징이 있으면 맞는 후보에 높은 점수를 준다 (파일만, DB·모델 없이)."""
import random

import pytest

from app.features.geo import addr_model


@pytest.fixture(autouse=True)
def _tmp_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(addr_model, "DIR", tmp_path)
    monkeypatch.setattr(addr_model, "EXAMPLES", tmp_path / "examples.jsonl")
    monkeypatch.setattr(addr_model, "MODEL", tmp_path / "model.json")


def _examples(n: int) -> list[dict]:
    rng = random.Random(7)
    out = []
    for i in range(n):
        good = i % 2 == 0
        out.append({"ck": f"co{i}", "src": "rag", "label": int(good),
                    "f": {"src_rag": 1, "keyword": int(good), "sim": (0.7 if good else 0.3) + rng.uniform(-0.05, 0.05)}})
    return out


def test_too_few_labels_keeps_model_off():
    assert addr_model.train(_examples(10))["active"] is False
    assert addr_model.load() is None


def test_separable_labels_turn_model_on_and_rank_good_candidates_higher():
    addr_model.append_examples(_examples(200))
    model = addr_model.train(addr_model.load_examples())
    assert model["active"] and model["cv_precision"] >= addr_model.TARGET_PRECISION
    gate = addr_model.load()
    good = addr_model.predict(gate, {"src_rag": 1, "keyword": 1, "sim": 0.7})
    bad = addr_model.predict(gate, {"src_rag": 1, "keyword": 0, "sim": 0.3})
    assert addr_model.passes(gate, "rag", good) and not addr_model.passes(gate, "rag", bad)


def test_source_that_never_reaches_precision_is_switched_off():
    rows = _examples(200) + [{"ck": f"vw{i}", "src": "vworld", "label": i % 2, "f": {"src_vworld": 1}} for i in range(40)]
    model = addr_model.train(rows)
    assert model["thresholds"]["vworld"] is None
    assert not addr_model.passes(model, "vworld", 0.99)
