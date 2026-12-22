import numpy as np

from ai_check_learn import spec_pu as S


def test_auc_counts_ties_as_half():
    assert S.auc(np.array([2.0, 3.0]), np.array([1.0])) == 1.0
    assert S.auc(np.array([1.0]), np.array([1.0])) == 0.5
    assert S.auc(np.array([1.0]), np.array([])) is None


def test_same_spec_lands_in_same_fold():
    a = {"gpa": 3.8, "toeic": 850, "certs": ["정보처리기사", "SQLD"], "school_type": "4년제", "major": "컴공"}
    b = dict(a, certs=["SQLD", "정보처리기사"], stage="서류탈락")       # 같은 사람의 다른 글(자격증 순서만 다름)
    keys = [S.fingerprint(a), S.fingerprint(b)]
    assert keys[0] == keys[1] and len(set(S.folds_by_group(keys))) == 1


def test_labels_keep_failures_out_of_training():
    assert [S.label(s) for s in ("서류", "필기", "합격", "서류탈락", "평가요청", None)] == ["P", "P", "P", "N", "U", None]


def test_gpa_uses_written_scale_and_flags_missing():
    rows = [{"gpa": 3.8, "gpa_max": 4.3, "certs": []}, {"gpa": None, "certs": []}]
    fz = S.Featurizer(rows)
    x = dict(zip(fz.names, fz.row(rows[0])))
    assert abs(x["학점비율"] - 3.8 / 4.3) < 1e-9 and x["학점없음"] == 0.0 and x["만점모름"] == 0.0
    y = dict(zip(fz.names, fz.row(rows[1])))
    assert y["학점비율"] == 0.0 and y["학점없음"] == 1.0


def test_logistic_learns_a_separable_signal():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(400, 3))
    y = (X[:, 0] > 0).astype(float)
    s = S.score(X, S.fit_logistic(X, y))
    assert S.auc(s[y == 1], s[y == 0]) > 0.95
