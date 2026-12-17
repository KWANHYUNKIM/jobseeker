import csv
import json
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from ai_check_learn import cases, console, learning, passrate
from ai_check_learn.model import Model, features, macro_f1, rule_type
from ai_check_learn.score import score


def test_rate_falls_back_when_a_company_has_fewer_than_three_cases():
    st = {"global": 0.5, "table": {"c:가나다": {"n": 1, "rate": 1.0, "type": "금융"},
                                   "t:금융": {"n": 4, "rate": 0.7}}}
    assert cases.rate(st, "가나다", None) == (0.7, "같은 유형 회사 사례")
    st["table"]["t:금융"]["n"] = 2
    assert cases.rate(st, "가나다", None) == (0.5, "전체 사례")


def test_model_learns_three_kinds():
    data = [("Java Spring 서버 개발 경험 3년 이상", "hard"), ("Kafka 운영 경험", "hard"), ("AWS 인프라 구축 경험", "hard"),
            ("소통을 즐기시는 분", "soft"), ("주도적으로 일하시는 분", "soft"), ("호기심이 많은 분", "soft"),
            ("주 5일 사무실 근무", "info"), ("수습기간 3개월", "info"), ("장애인 및 보훈대상자 우대", "info")] * 4
    X = [features(t) for t, _ in data]
    m = Model.fit(X, [y for _, y in data], epochs=6)
    pred = [m.predict(f)[0] for f in X]
    f1, _ = macro_f1([y for _, y in data], pred)
    assert f1 > 0.9


def test_rule_baseline():
    assert rule_type("신논현역 오피스에서 주 5일 대면 근무") == "info"
    assert rule_type("서버 개발 경험 3년 이상") == "hard"
    assert rule_type("방향이 틀리면 접을 줄 아는 분") == "soft"


def test_score_skips_soft_and_info():
    lines = [
        {"text": "서버 개발 경험 3년 이상 또는 이에 준하는 실력", "kind": "required", "status": "missing", "codes": ["years_short"]},
        {"text": "Java Spring", "kind": "required", "status": "met", "codes": ["stack_match"]},
        {"text": "지표 개선 경험", "kind": "required", "status": "met", "codes": ["req_line_match"]},
        {"text": "질문하는 분", "kind": "required", "status": "unknown", "codes": ["req_unknown"]},
        {"text": "수습 3개월", "kind": "preferred", "status": "unknown", "codes": ["req_unknown"]},
    ]
    kinds = {"질문하는 분": "soft", "수습 3개월": "info"}
    s = score(lines, lambda t: kinds.get(t, "hard"))
    assert s["soft"] == 1 and s["info"] == 1
    assert s["parts"]["cond"] == (12.5, 25)
    assert s["parts"]["req"] == (37.5, 50)
    assert "pref" not in s["parts"]
    assert 0 < s["score"] < 100


def test_passrate_stays_closed_without_outcomes():
    assert passrate.evaluate([])["open"] is False
    rows = [{"score": 80, "y": 1, "company": f"c{i}"} for i in range(20)]
    assert passrate.evaluate(rows)["open"] is False


def test_score_uses_case_strictness():
    lines = [{"text": "서버 개발 경험 3년 이상 또는 이에 준하는 실력", "kind": "required", "status": "missing", "codes": ["years_short"]},
             {"text": "Java", "kind": "required", "status": "met", "codes": ["stack_match"]}]
    lenient = score(lines, lambda t: "hard", strict=0.2)["parts"]["cond"]
    strict = score(lines, lambda t: "hard", strict=0.95)["parts"]["cond"]
    assert lenient == (20.0, 25) and strict[0] < 2


def test_strictness_from_cases(tmp_path, monkeypatch):
    f = tmp_path / "cases.jsonl"
    rows = [{"post": f"p{i}", "hash": "h", "cases": [{"company": "엄격회사", "type": "금융", "need": 3, "mine": 2,
             "stage": "서류", "result": "탈락", "strict": True}]} for i in range(6)]
    rows += [{"post": f"q{i}", "hash": "h", "cases": [{"company": "느슨회사", "type": "스타트업", "need": 3, "mine": 2,
              "stage": "최종", "result": "합격", "strict": False}]} for i in range(6)]
    f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "utf-8")
    monkeypatch.setattr(cases, "CASES", f)
    st = cases.strictness()
    hard, why = cases.rate(st, "엄격회사", "금융")
    soft, _ = cases.rate(st, "느슨회사", "스타트업")
    assert why == "회사 사례" and hard > 0.8 and soft < 0.4


def test_bootstrap_gate():
    truth = ["hard", "soft", "info"] * 100
    old = ["hard", "hard", "info"] * 100
    for pred, rule, expected in [(truth, 0.4, True), (truth, 1.0, False), (old, 0.4, False),
                                 (truth[:3] + old[3:], 0.4, False)]:
        ci = learning.bootstrap(truth, pred, old)
        assert ci == learning.bootstrap(truth, pred, old)
        score_new = macro_f1(truth, pred)[0]
        rep = {"promote": False, "gain_ci": ci, "f1_candidate": score_new,
               "f1_rule": rule, "gain": score_new - macro_f1(truth, old)[0]}
        learning.decide(rep)
        assert rep["promote"] is expected
    rep.update(gain=-0.038, gain_ci=[-0.06, 0.01])
    learning.decide(rep)
    assert "-0.038" in rep["reason"] and "+-" not in rep["reason"]


def test_fixed_evaluation_rescores_active(tmp_path, monkeypatch):
    monkeypatch.setattr(learning, "OUT", tmp_path)
    lines = {str(i): {"h": str(i), "company": str(i), "text": f"근무 {i}", "tech": False,
                      "section": "req", "n": 1} for i in range(500)}
    monkeypatch.setattr(learning, "load_lines", lambda: lines)
    lab = dict.fromkeys(lines, "info")
    monkeypatch.setattr(learning, "labels", lambda: (lab, set()))
    fixed = learning.evaluation(lines, lab, set())
    assert len(fixed) >= 300
    h = fixed[0]["h"]
    del lines[h]
    lab[h] = "hard"
    assert learning.evaluation(lines, lab, set()) == fixed
    assert learning.evaluation(lines, lab, {h})[0]["t"] == "hard"
    new = next(k for k in lines if k not in {r["h"] for r in fixed})
    lab[new] = "soft"
    monkeypatch.setattr(learning, "labels", lambda: (lab, {h, new}))
    Model().save(tmp_path / "active.npz")
    meta = tmp_path / "active.json"
    meta.write_text(json.dumps({"when": "이전", "f1_candidate": 0.99}), "utf-8")
    rep = learning.run_cycle(label_new=False)
    saved = json.loads(meta.read_text("utf-8"))
    assert rep["eval_human"] == 2 and rep["test"] == len(fixed) + 1
    assert not rep["promote"] and saved["when"] == "이전"
    assert saved["f1_candidate"] == rep["f1_active"] < 0.99


def test_anonymous_and_small_company(monkeypatch):
    names = ["A기업", "b기업", "c사", "OO회사", "ㅇㅇ", "익명", "모 기업", "소규모", "소규모"]
    data = [{"company": name, "type": "금융", "need": 3, "mine": 2, "result": "탈락", "strict": False}
            for name in names]
    monkeypatch.setattr(cases, "_read", lambda: [{"post": "p", "cases": data}])
    st = cases.strictness()
    assert set(st["table"]) == {"*", "t:금융", "c:소규모"}
    assert st["table"]["*"]["n"] == st["table"]["t:금융"]["n"] == len(names)
    assert cases.rate(st, "소규모", None)[1] == "같은 유형 회사 사례"
    assert cases.rate(st, "익명", None)[1] == "전체 사례"
    data.append(data[-1])
    assert cases.rate(cases.strictness(), "소규모", None)[1] == "회사 사례"


def test_case_retry_and_failures(tmp_path, monkeypatch):
    from app.db import session

    posts = [{"id": i, "content_hash": "h", "body": "본문", "company_type": "금융"} for i in range(2)]
    monkeypatch.setattr(session, "fetch_all", lambda _: posts)
    monkeypatch.setattr(cases, "CASES", tmp_path / "cases.jsonl")
    ask = Mock(side_effect=[cases.OutputLimitError(), [{"company": "회사명"}] * 20, TimeoutError(), TimeoutError()])
    monkeypatch.setattr(cases, "_ask", ask)
    assert cases.collect() == {"read": 1, "reread": 0, "failures": 1, "errors": {"TimeoutError": 1},
                               "retries": {"OutputLimitError": 1, "TimeoutError": 1}}
    assert ask.call_count == 4 and len(cases._read()) == 1
    assert len(cases._read()[0]["cases"]) == 1


def test_case_bad_output_not_retried(tmp_path, monkeypatch):
    from app.db import session

    posts = [{"id": 1, "content_hash": "h", "body": "경력 3년 이상 공고 서류 탈락", "company": None, "company_type": "금융"}]
    monkeypatch.setattr(session, "fetch_all", lambda _: posts)
    monkeypatch.setattr(cases, "CASES", tmp_path / "cases.jsonl")
    ask = Mock(side_effect=cases.OutputLimitError())
    monkeypatch.setattr(cases, "_ask", ask)
    assert cases.collect()["errors"] == {"OutputLimitError": 1}
    assert cases._read()[0]["failed"] == "OutputLimitError" and cases._read()[0]["cases"] == []
    assert cases.collect()["read"] == 0 and ask.call_count == 2
    posts[0]["content_hash"] = "h2"
    cases.collect()
    assert ask.call_count == 4


def test_eval_samples_hide_teacher(tmp_path, monkeypatch):
    monkeypatch.setattr(console, "OUT", tmp_path)
    rows = [{"h": f"h{i}", "text": f"줄 {i}", "company": "회사", "section": "req", "t": "hard", "src": "teacher"} for i in range(3)]
    rows.append({**rows[0], "h": "hx", "src": "human"})
    (tmp_path / "evalset.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    (tmp_path / "human.jsonl").write_text(json.dumps({"h": "h1", "t": "soft"}) + "\n", "utf-8")
    got = console.eval_samples()
    assert sorted(r["h"] for r in got) == ["h0", "h2"] and got[0]["left"] == 2
    assert all("teacher" not in r and "t" not in r for r in got)


def test_kind_of_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(learning, "OUT", tmp_path)
    assert learning.kind_of("수습") == "info" and learning.model_version() is None
    meta = tmp_path / "active.json"
    meta.write_text("{}", "utf-8")
    load = Mock(side_effect=[Model(meta={"when": "첫째"}), Model(meta={"when": "둘째"})])
    monkeypatch.setattr(learning, "active", load)
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(learning.kind_of, ["수습"] * 20)) == ["hard"] * 20
    assert learning.classify("수습") == "hard" and learning.model_version() == "첫째"
    assert load.call_count == 1
    os.utime(meta, (100, 100))
    assert learning.model_version() == "둘째" and load.call_count == 2
    meta.unlink()
    assert learning.kind_of("수습") == "info"


def test_load_strictness(tmp_path, monkeypatch):
    monkeypatch.setattr(cases, "OUT", tmp_path)
    assert cases.load_strictness() is None
    path = tmp_path / "strictness.json"
    path.write_text("{", "utf-8")
    assert cases.load_strictness() is None
    path.write_text('{"global": 0.5, "table": {}}', "utf-8")
    assert cases.load_strictness() == {"global": 0.5, "table": {}}


def test_review_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(console, "OUT", tmp_path)
    monkeypatch.setattr(console, "lines", lambda: {"a": {}, "b": {}})
    monkeypatch.setattr(console, "samples", lambda n, uncertain: [{"h": "a"}])
    path = console.export_human(1)
    row = json.loads(path.read_text("utf-8"))
    assert row["t"] == ""
    row["t"] = "soft"
    path.write_text(json.dumps(row), "utf-8")
    assert console.import_human(path) == 1
    csv_path = tmp_path / "review.csv"
    csv_path.write_text("h,t\nb,info\na,오류", "utf-8")
    with pytest.raises(ValueError):
        console.import_human(csv_path)
    csv_path.write_text("h,t\nb,hard", "utf-8")
    assert console.import_human(csv_path) == 1
    assert [r["t"] for r in console._jsonl(tmp_path / "human.jsonl")] == ["soft", "hard"]


def test_review_fixed_and_agreement(tmp_path, monkeypatch):
    for mod in (learning, console):
        monkeypatch.setattr(mod, "OUT", tmp_path)
    monkeypatch.setattr(console, "lines", lambda: {})
    data = [{"h": h, "company": "시험", "src": "teacher", "text": "한 줄", "section": "pref", "t": t}
            for h, t in zip("abc", ["hard", "soft", "info"])]
    for name in ("labels.jsonl", "evalset.jsonl"):
        (tmp_path / name).write_text("\n".join(map(json.dumps, data)), "utf-8")
    assert learning.agreement()["text"] == "대기"
    path = console.export_human(2, fixed=True)
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    with (tmp_path / "human_todo_key.csv").open(encoding="utf-8-sig") as f:
        key = {r["h"]: r["teacher"] for r in csv.DictReader(f)}
    assert set(key.values()) == {"soft", "info"} and set(key) == {r["h"] for r in rows}
    assert all(not r["t"] and "teacher" not in r and r["section"] == "우대" for r in rows)
    with pytest.raises(FileExistsError):
        console.export_human(2, fixed=True)
    path.write_text("h,t\nb,info\nc,soft", "utf-8")
    assert console.import_human(path) == 2
    assert learning.agreement()["kappa"] == -1
    console.save_label("b", "soft")
    assert learning.agreement()["rate"] == 0.5 and learning.agreement()["n"] == 2
    console.save_label("c", "info")
    assert learning.agreement()["kappa"] == 1


def test_pause_and_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(learning, "OUT", tmp_path)
    monkeypatch.setattr(learning, "load_lines", lambda: {})
    monkeypatch.setattr(learning, "labels", lambda: ({}, set("abcde")))
    label = Mock(return_value={})
    monkeypatch.setattr(learning.teacher, "label", label)
    monkeypatch.setattr(learning.teacher, "digest", lambda: None)
    monkeypatch.setattr(cases, "collect", lambda: {"read": 0})
    monkeypatch.setattr(cases, "_read", lambda: [])
    rounds = tmp_path / "rounds"
    rounds.mkdir()
    miss = {"added": 200, "gain_ci": [-0.1, 0.1], "human": 5, "promote": False}
    for i in range(3):
        assert not learning.teacher_gate(5)["paused"]
        (rounds / f"{i}.json").write_text(json.dumps(miss), "utf-8")
    rep = learning.run_cycle()
    assert rep["teacher_gate"]["paused"] and rep["asked"] == rep["added"] == 0
    assert rep["agreement"]["text"] == "대기" and rep["cases"]["read"] == 0
    label.assert_not_called()
    assert learning.teacher_gate(204)["remaining"] == 1
    monkeypatch.setattr(learning, "labels", lambda: ({}, set(range(205))))
    assert learning.run_cycle()["teacher_gate"]["resumed"]
    label.assert_called_once()
    (rounds / "z.json").write_text(json.dumps({**miss, "teacher_gate": {"resumed": True}}), "utf-8")
    assert not learning.teacher_gate(205)["paused"]


def test_focus_late_requirement_once(tmp_path, monkeypatch):
    from app.db import session

    text = "신입 지원" + "가" * 6200 + "경력 3년 이상 공고에 서류 합격" + "나" * 4000
    excerpt = cases._excerpt(text)
    assert len(excerpt) <= cases.BODY_CHARS and "신입 지원" in excerpt and "3년 이상" in excerpt
    old = {"post": 1, "hash": "h", "cases": []}
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps(old) + "\n", "utf-8")
    monkeypatch.setattr(cases, "CASES", path)
    monkeypatch.setattr(session, "fetch_all", lambda _: [{"id": 1, "content_hash": "h", "body": text}])
    monkeypatch.setattr(cases, "_ask", lambda *args, **kwargs: [])
    assert cases.collect()["reread"] == 1
    assert cases.collect()["read"] == 0
    assert "신입 지원" not in path.read_text("utf-8")


def test_years_evidence():
    text = ("8개월(이직 준비 당시)의 경력\n가회사(5년차 이하): 탈락\n나회사(1일 이상): 합격\n"
            "다회사(2년 이상): 합격\n라회사: 탈락\n마회사 신입: 합격")
    rows = [{"company": name + "회사", "need": value, "mine": 1.0}
            for name, value in zip("가나다라마", [5, 1, 2, 2, 0])]
    cases._verify_years(text, rows)
    assert [x["need"] for x in rows] == [None, None, 2, None, None]
    assert rows[2]["mine"] == pytest.approx(8 / 12)
    row = {"company": "예시", "need": 2, "mine": 0}
    cases._verify_years("예시 2년차 이상 공고에 지원했다.", [row])
    assert row["mine"] is None and row["need"] == 2
