import pytest

from ai_check_learn import verdict_gold as VG


def test_agreement_counts_only_labeled_pairs_with_a_prediction():
    rows = [{"human_band": b} for b in ("high", "high", "low", "mid")]
    preds = iter(["high", "low", "low", None])
    rep = VG.agreement(rows, lambda r: next(preds))
    assert rep["n"] == 3 and rep["rate"] == pytest.approx(2 / 3)
    assert rep["confusion"]["high"] == {"high": 1, "low": 1}
    assert rep["precision"] == {"high": 1.0, "mid": None, "low": 0.5}
    assert rep["ok"] is False


def test_agreement_passes_only_with_enough_labels_and_rate():
    many = [{"human_band": "high"}] * VG.MIN_LABELED
    assert VG.agreement(many, lambda r: "high")["ok"] is True
    assert VG.agreement(many[:-1], lambda r: "high")["ok"] is False


def test_current_verdicts_agree_with_human_labels():
    rows = VG.labeled()
    if len(rows) < VG.MIN_LABELED:
        pytest.skip(f"사람 정답 {len(rows)}/{VG.MIN_LABELED}줄 — {VG.CSV} 의 human_band 를 채우면 돈다")
    rep = VG.agreement(rows, VG.predict_now)
    assert rep["ok"], rep
