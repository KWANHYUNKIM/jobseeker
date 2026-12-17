import numpy as np

from ai_check_learn import verdict_learn as VL


def test_fit_learns_a_separable_band_mapping():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 3, 90)
    x = np.c_[np.ones(90), np.eye(3)[y] + rng.normal(0, 0.1, (90, 3))]
    w = VL.fit(x, y)
    assert (VL.predict(w, x) == y).mean() > 0.95


def test_gain_ci_excludes_zero_only_when_the_model_is_clearly_better():
    better = np.array([True] * 40)
    rule = np.array([True] * 10 + [False] * 30)
    gain, lo, _ = VL.gain_ci(better, rule)
    assert gain == 0.75 and lo > 0
    _, lo_same, hi_same = VL.gain_ci(rule, rule)
    assert lo_same == hi_same == 0


def test_suspects_flags_flipped_labels_not_clean_ones():
    rng = np.random.default_rng(1)
    y = np.repeat([0, 2], 30)
    x = np.c_[np.ones(60), (y == 0) + rng.normal(0, 0.05, 60), (y == 2) + rng.normal(0, 0.05, 60)]
    noisy = y.copy()
    noisy[[3, 40]] = [2, 0]
    bad = VL.suspects(x, noisy)
    assert bad[3] and bad[40] and bad.sum() <= 4


def test_pick_takes_model_rule_disagreements_first():
    names = ["bias", "a"]
    w = [[0, 0, 0], [5, 0, -5]]                                  # a=1 → high, a=-1 → low
    cands = [{"f": {"bias": 1, "a": a}, "row": {"model_band": b, "id": i}}
             for i, (a, b) in enumerate([(1, "high"), (-1, "low"), (1, "low"), (-1, "low")])]
    out = VL.pick(cands, 2, {"names": names, "w": w}, VL.random.Random(0))
    assert out[0]["row"]["id"] == 2                               # 모델은 high, 규칙은 low


def test_split_is_by_posting_so_one_posting_never_lands_on_both_sides():
    a = VL.is_test({"job_key": "wanted-1", "resume": "r1"})
    assert all(VL.is_test({"job_key": "wanted-1", "resume": r}) == a for r in ("r2", "db-24", "ex-data-5y"))
