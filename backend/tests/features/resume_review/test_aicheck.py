"""AI 글 검사(aicheck) — DB 없이 돈다. 단서마다 만든 문장에 걸리나, 평범한 글머리표 글은 낮게 나오나,
짧은 글 상태, 문턱 파일 읽기·물러서기, 저장 전 글 검사가 아무것도 남기지 않나, 보정 계산(합성 숫자)."""
from __future__ import annotations

import json
import logging

import pytest

from app.features.resume_review import aicheck, aicheck_calibrate as cal, service
from app.features.resume_review.schemas import AiCheckTextIn

PLAIN = "\n".join([
    "- 주문 조회 API 를 다시 짰습니다. p95 를 820ms 에서 190ms 로 줄였습니다.",
    "- Kafka 소비자 재처리 로직을 직접 만들었습니다.",
    "- 정산 배치 시간을 40분에서 9분으로 줄였습니다.",
    "- 온콜 교대에 1년 동안 들어갔고 장애 회고 문서를 매주 썼습니다.",
    "- 결제 모듈을 Java 로 새로 만들었습니다.",
    "- 사내 어드민 화면을 React 로 옮기는 일을 혼자 맡아 석 달 걸렸습니다.",
    "- 신입 두 명의 코드 리뷰를 맡았습니다.",
    "- 로그 수집을 ELK 에서 Loki 로 바꿔 저장 비용을 절반으로 줄였습니다.",
    "- 배포 스크립트를 GitHub Actions 로 옮겼습니다.",
])
AI = "\n".join([
    "저는 사용자 경험을 중요하게 생각하는 백엔드 개발자입니다.",
    "또한, 대규모 트래픽 환경에서 시스템의 안정성과 확장성, 효율성을 높이는 데 집중해 왔습니다.",
    "주문 시스템을 설계하며, 데이터 정합성을 확보하고, 장애 대응 체계를 마련했습니다.",
    "특히, 캐시 계층을 도입하여 응답 속도를 개선하고 사용자 만족도를 향상시켰습니다.",
    "다양한 팀과 협업하며, 체계적인 문서화와 효율적인 커뮤니케이션을 실천했습니다.",
    "아울러, 테스트 자동화를 통해 배포 안정성을 강화하고, 운영 효율화를 이뤘습니다.",
    "이러한 경험은 저에게 큰 밑거름이 되었습니다.",
    "앞으로도 끊임없이 성장하는 개발자가 되겠습니다.",
])
PAPER = aicheck.parse_thresholds(None)


def run(**secs: str) -> dict:
    return aicheck.check(secs, PAPER)


# ── 문장 단서 ────────────────────────────────────────────

@pytest.mark.parametrize("sent,rule", [
    ("또한, 배포 파이프라인을 다시 짰습니다.", "comma_connective"),
    ("이를 바탕으로, 정산 로직을 나눴습니다.", "comma_connective"),
    ("주문 데이터를 정리하며, 정산 기준을 새로 잡았습니다.", "clause_comma"),
    ("결제 흐름을 다시 짜고, 실패 알림을 붙였습니다.", "clause_comma"),
    ("시스템의 안정성과 확장성, 유지보수성을 함께 챙겼습니다.", "nominal_stack"),
    ("저는 문제를 끝까지 파고드는 백엔드 개발자입니다.", "opener"),
    ("사용자 가치를 중시하는 개발자 김아무개입니다.", "opener"),
    ("팀과 함께 성장하는 개발자가 되겠습니다.", "closer"),
    ("회사의 성장에 보탬이 되고자 합니다.", "closer"),
    ("단순한 클론이 아닌 실제 문제를 푸는 서비스를 만들었습니다.", "not_just"),
    ("이 경험은 이후 프로젝트의 밑거름이 되었습니다.", "lesson"),
    ("다양한 업무를 체계적으로 정리하고 효율적으로 처리했습니다.", "fluff"),
])
def test_each_cue_fires(sent, rule):
    text = f"- 첫 줄은 평범하게 적었습니다.\n- {sent}\n- 끝 줄도 평범합니다."
    got = run(career=text)["findings"]
    assert len(got) == 1, got
    f = got[0]
    assert rule in f["cues"]
    assert f["quote"] == sent == text[f["span_start"]:f["span_end"]]     # 본문 그대로의 부분 문자열
    assert f["section"] == "career" and f["reason"] and f["hint"] and f["label"]


@pytest.mark.parametrize("sent", [
    "문서, 코드, 테스트를 한 저장소에 모았습니다.",                       # 명사 나열의 쉼표는 어미 뒤 쉼표가 아니다
    "광고, 결제, 정산 서버를 맡았습니다.",
    "안정성 문제를 고쳤습니다.",                                          # 추상 명사 하나
    "기술 스택은 (Java 21, Spring Boot 3, MySQL) 입니다.",               # 괄호 속 쉼표
    "그해 매출이 늘었습니다.",
])
def test_plain_sentences_do_not_fire(sent):
    assert run(career=f"- {sent}")["findings"] == []


def test_plain_bullets_stay_low():
    r = run(career=PLAIN)
    assert r["enough"] and r["level"] == "low" and r["level_text"] == "적음"
    assert r["findings"] == []


def test_ai_text_is_high_with_findings():
    r = run(intro=AI, career=PLAIN)
    assert r["level"] in ("mid", "high")
    rules = {f["rule"] for f in r["findings"]}
    assert {"opener", "comma_connective", "clause_comma"} <= rules
    for f in r["findings"]:
        assert f["quote"] in AI


def test_short_text_state():
    r = run(career="- 결제 모듈을 만들었습니다.\n- 정산 배치를 고쳤습니다.")
    assert not r["enough"] and r["level"] is None and r["level_text"] == "판단하기에 짧아요"
    assert r["n_sentences"] == 2 and r["min_sentences"] == aicheck.MIN_SENTENCES
    assert all(s["value"] is None and not s["hit"] for s in r["signals"])


def test_no_score_wording_and_note():
    r = run(intro=AI)
    blob = json.dumps(r, ensure_ascii=False)
    assert "참고 지표" in r["note"] and "판정이 아니" in r["note"]
    for bad in ("점수", "확률", "합격", "불합격"):
        assert bad not in blob
    assert len(r["sources"]) >= 2 and r["calibration"]["source"] == "paper"


def test_signal_rows_carry_paper_refs():
    rows = {s["id"]: s for s in run(intro=AI)["signals"]}
    assert set(rows) == set(aicheck.SIGNAL_IDS)
    assert rows["comma_sentence_pct"]["ref"]["human"] == 26.31 and rows["comma_sentence_pct"]["ref"]["ai"] == 61.03
    assert rows["comma_sentence_pct"]["threshold"] == pytest.approx(43.67)
    assert rows["clause_comma_pct"]["ref"] == {"human": 4.10, "ai": 19.83, "source": rows["clause_comma_pct"]["ref"]["source"]}
    assert rows["sentence_len_cv"]["direction"] == "le"


def test_skill_and_edu_are_not_read():
    r = run(skill="또한, Java, Spring, Kafka, MySQL, Redis", edu="저는 성실한 개발자입니다.")
    assert r["findings"] == [] and r["n_sentences"] == 0


def test_signal_values_consistent_with_findings():
    v = aicheck.signal_values({"intro": AI})
    assert v["n_sentences"] == 8 and v["connective_comma_pct"] == pytest.approx(37.5)


# ── 문턱 읽기 ────────────────────────────────────────────

def test_thresholds_fallback_when_missing(tmp_path):
    th = aicheck.thresholds(tmp_path / "none.json")
    assert th["source"] == "paper" and th["level"] == aicheck.LEVEL_FALLBACK
    assert th["signals"]["comma_sentence_pct"]["threshold"] == pytest.approx(43.67)


def test_thresholds_broken_file_falls_back(tmp_path):
    p = tmp_path / "t.json"
    p.write_text("{not json", encoding="utf-8")
    assert aicheck.thresholds(p)["source"] == "paper"


def test_thresholds_partial_file(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"created_at": "2026-12-20", "dataset": {"n_docs": 900},
                             "signals": {"comma_sentence_pct": {"threshold": 50, "direction": "ge", "auroc": 0.8},
                                         "phrase_pct": {"threshold": "x"},              # 깨진 칸 → 물러선다
                                         "sentence_len_cv": {"threshold": 0.3, "direction": "??", "use": False}},
                             "level": {"mid_at": 3, "high_at": 2}}), encoding="utf-8")   # mid > high → 물러선다
    th = aicheck.thresholds(p)
    assert th["source"] == "calibrated" and th["date"] == "2026-12-20" and th["n_docs"] == 900
    assert th["signals"]["comma_sentence_pct"] == {"threshold": 50.0, "direction": "ge", "use": True, "auroc": 0.8}
    assert th["signals"]["phrase_pct"]["threshold"] == 20.0
    assert th["signals"]["sentence_len_cv"]["direction"] == "le" and th["signals"]["sentence_len_cv"]["use"] is False
    assert th["level"] == aicheck.LEVEL_FALLBACK


def test_unused_signal_never_hits(tmp_path):
    th = aicheck.parse_thresholds({"signals": {s: {"threshold": 0, "direction": "ge", "use": False}
                                               for s in aicheck.SIGNAL_IDS}})
    r = aicheck.check({"intro": AI}, th)
    assert r["n_hits"] == 0 and r["level"] == "low" and r["calibration"]["source"] == "calibrated"


def test_repo_thresholds_file_if_present_is_numbers_only():
    if not aicheck.THRESHOLDS_PATH.exists():
        pytest.skip("아직 보정 전 — 논문 값으로 돈다")
    raw = json.loads(aicheck.THRESHOLDS_PATH.read_text(encoding="utf-8"))
    assert aicheck.parse_thresholds(raw)["source"] == "calibrated"


# ── 저장 전 글 검사: 아무것도 남기지 않는다 ───────────────────

def test_text_check_touches_no_db_and_logs_nothing(monkeypatch, caplog):
    from app.features.resume_review import repository as repo
    touched = []
    for name in dir(repo):
        if not name.startswith("_") and callable(getattr(repo, name)):
            monkeypatch.setattr(repo, name, lambda *a, _n=name, **k: touched.append(_n))
    import app.db.session as sess
    for name in ("connect", "fetch_all", "fetch_one", "cursor"):
        monkeypatch.setattr(sess, name, lambda *a, _n=name, **k: touched.append(_n))
    caplog.set_level(logging.DEBUG)
    out = service.ai_check_text(AiCheckTextIn(sections={"intro": AI, "career": PLAIN}))
    assert touched == []
    assert "AI" not in caplog.text and "개발자" not in caplog.text
    assert out["check"]["findings"] and "version_id" not in out["check"]


def test_text_check_size_cap_and_empty(monkeypatch):
    import dataclasses
    from app.core import config
    monkeypatch.setattr(config, "settings", dataclasses.replace(config.settings, review_body_max=100))
    with pytest.raises(Exception) as e:
        service.ai_check_text(AiCheckTextIn(sections={"career": "가" * 101}))
    assert e.value.status_code == 400 and e.value.detail["code"] == "too_long"
    assert "가가" not in json.dumps(e.value.detail, ensure_ascii=False)
    with pytest.raises(Exception) as e:
        service.ai_check_text(AiCheckTextIn(sections={"skill": "Java"}))
    assert e.value.detail["code"] == "empty"


# ── 보정 계산(합성 숫자) ──────────────────────────────────

def test_auroc():
    assert cal.auroc([3, 4, 5], [0, 1, 2]) == 1.0
    assert cal.auroc([0, 1, 2], [3, 4, 5]) == 0.0
    assert cal.auroc([1, 1], [1, 1]) == 0.5
    assert cal.auroc([], [1]) is None
    assert cal.auroc([2, 1], [1, 0]) == pytest.approx(0.875)


def test_best_threshold_and_orient():
    pos, neg = [60, 70, 80, 55], [20, 30, 25, 50]
    assert cal.orient(pos, neg) == "ge"
    thr, ba = cal.best_threshold(pos, neg, "ge")
    assert thr == 55 and ba == pytest.approx(1.0)
    thr, ba = cal.best_threshold([60, 70, 80, 55], [20, 30, 25, 58], "ge")     # 같은 정확도면 작은 문턱
    assert thr == 55 and ba == pytest.approx(0.875)
    assert cal.orient([0.1, 0.2], [0.4, 0.5]) == "le"
    thr, ba = cal.best_threshold([0.1, 0.2], [0.4, 0.5], "le")
    assert thr == 0.2 and ba == 1.0


def test_level_cuts():
    lv = cal.level_cuts([4, 5, 3, 4, 2], [0, 1, 1, 2, 0], 6)
    assert lv["mid_at"] == 2 and lv["high_at"] == 3          # 2 이상은 정밀도 5/6, 3 이상은 4/4


def _synthetic(n: int = 40) -> list[dict]:
    rows = []
    for g in range(n):
        base = {"n_sentences": 10, "connective_comma_pct": 5.0, "nominal_stack_pct": 5.0, "phrase_pct": 5.0}
        rows.append({"group": f"g{g}", "label": 0, "values": {**base, "comma_sentence_pct": 20 + g % 7,
                                                              "clause_comma_pct": 3 + g % 3, "sentence_len_cv": 0.5}})
        rows.append({"group": f"g{g}", "label": 1, "values": {**base, "comma_sentence_pct": 60 + g % 7,
                                                              "clause_comma_pct": 3 + g % 3, "sentence_len_cv": 0.2}})
    rows.append({"group": "short", "label": 1, "values": {"n_sentences": 3}})       # 짧은 글은 빠진다
    return rows


def test_calibrate_synthetic_and_roundtrip(tmp_path):
    res = cal.calibrate(_synthetic())
    s = res["signals"]
    assert s["comma_sentence_pct"]["auroc"] == 1.0 and s["comma_sentence_pct"]["use"]
    assert 26 <= s["comma_sentence_pct"]["threshold"] <= 60
    assert s["sentence_len_cv"]["direction"] == "le" and s["sentence_len_cv"]["use"]
    assert not s["clause_comma_pct"]["use"]                   # 사람·AI 가 같은 값 → 쓰지 않는다
    assert res["dataset"]["n_docs"] == 80 and res["dataset"]["n_groups"] == 40
    p = cal.write_thresholds(res, model="qwen3:14b", digest="abc123", path=tmp_path / "t.json", today="2026-12-09")
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw["model_digest"] == "abc123" and raw["created_at"] == "2026-12-09"
    assert not any(isinstance(v, str) and len(v) > 40 for v in json.dumps(raw).split('"'))   # 글 없음
    th = aicheck.thresholds(p)
    assert th["source"] == "calibrated" and th["signals"]["clause_comma_pct"]["use"] is False


def test_split_groups_keeps_pairs_together():
    train, test = cal.split_groups(_synthetic())
    assert not ({r["group"] for r in train} & {r["group"] for r in test})


def test_calibrate_needs_both_labels():
    with pytest.raises(ValueError):
        cal.calibrate([r for r in _synthetic() if r["label"] == 1])


def test_chunk_drops_links_and_short():
    body = ("첫 문단의 문장은 충분히 깁니다. " * 9) + "\n\n짧음.\n\n" + "https://example.test 에서 봤습니다 정말로요."
    chunks = cal.chunk(body)
    assert len(chunks) == 1 and "https" not in chunks[0]


def test_main_dry_run_calls_no_model_and_writes_nothing(tmp_path):
    def boom():
        raise AssertionError("모델을 부르면 안 된다")
    posts = lambda n: [{"id": "velog-1", "body": "경험을 적은 문장이 여기 있습니다. " * 20,  # noqa: E731
                        "company": "가나다", "role": "백엔드", "year": 2021}]
    logs: list[str] = []
    rc = cal.main(["--dry-run", "--limit", "5"], posts=posts, client_factory=boom, cache=tmp_path / "c",
                  out_path=tmp_path / "t.json", log=logs.append)
    assert rc == 0 and not (tmp_path / "c").exists() and not (tmp_path / "t.json").exists()
    assert "dry-run" in logs[-1]


def test_main_generates_with_fake_client(tmp_path):
    class Fake:
        def __init__(self):
            self.n = 0

        def digest(self):
            return "fake01"

        def chat(self, system, user, schema, timeout=None):
            from app.features.resume_review import llm
            self.n += 1
            return llm.Reply([AI], 1, 1, 1)
    fake = Fake()
    posts = lambda n: [{"id": f"p{i}", "body": PLAIN.replace("- ", "") + "\n" + PLAIN.replace("- ", ""),  # noqa: E731
                        "company": None, "role": None, "year": None} for i in range(12)]
    rc = cal.main(["--limit", "12"], posts=posts, client_factory=lambda: (fake, "qwen3:14b"), cache=tmp_path / "c",
                  out_path=tmp_path / "t.json", log=lambda s: None)
    assert rc == 0 and fake.n == 24
    raw = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))
    assert raw["model"] == "qwen3:14b" and raw["dataset"]["n_human"] == 12 and raw["dataset"]["n_ai"] == 24
    # 다시 돌리면 캐시에서 읽고 모델을 부르지 않는다
    cal.main(["--limit", "12"], posts=posts, client_factory=lambda: (fake, "qwen3:14b"), cache=tmp_path / "c",
             out_path=tmp_path / "t.json", log=lambda s: None)
    assert fake.n == 24
