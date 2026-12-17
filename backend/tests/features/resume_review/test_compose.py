"""답변 기반 고쳐 쓰기(compose) — 검증 C1~C5, 모델에 가는 글, 대기열 한 바퀴, 같은 답 재사용, 결과 기록, 지울 때 같이 감."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.features.resume_review import checks, llm, worker
from tests.features.resume_review.conftest import MARKER, SECTIONS, FakeLLM, ack, finding, ready, save, sql

A = "/api/account"
QUOTE = "- 주문 조회 API 의 응답 시간을 크게 개선했습니다."
QUESTIONS = ("개선 전 응답 시간은 얼마였나요?", "개선 후에는 얼마가 됐나요?")
FACTS = checks.resume_facts(SECTIONS)


def check(sentence: str, answers=("820ms", "190ms")):
    return checks.validate_compose(sentence, quote=QUOTE, answers=list(answers), facts=FACTS)


@pytest.mark.parametrize(("sentence", "expect"), [
    ("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다.", None),
    ("주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다.", None),            # 글머리표는 원문을 따라 붙인다
    ("- 주문 조회 API 의 응답 시간을 820ms 에서 150ms 로 줄였습니다.", "c1_number"),
    ("- Elasticsearch 로 주문 조회 API 를 820ms 에서 190ms 로 줄였습니다.", "c2_name"),
    ("- 주문 조회 API 의 응답 시간을 190ms 로 줄였습니다.", None),                 # 답의 사실을 골라 써도 된다
    ("- 주문 조회 API 의 응답 시간을 줄였습니다.", "c3_lost"),                     # 답의 숫자를 하나도 안 썼다
    ("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 크게 줄였습니다.", "c6_puff"),
    ("- 주문 조회 API 를 820ms 에서 190ms 로 줄여 서류 통과에 도움이 됐습니다.", "c4_wording"),
    ("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 성공적으로 줄였습니다.", "c6_puff"),
    ("- 여러 부서와 협업해 주문 조회 API 를 820ms 에서 190ms 로 줄였습니다.", "c6_puff"),   # 생각 모드 실험에서 새어 나왔다
    ("- 820ms 에서 190ms 로 줄이는 데 책임을 다했습니다.", "c6_puff"),             # RAG 실험에서 새어 나왔다
    ("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 단축시켰습니다.", "c6_puff"),        # 사동형 — 답에 없는 공
    ("- 응답 시간을 820ms 에서 190ms 로 단축시켜 주문 조회 API 를 안정화했습니다.", "c6_puff"),   # '시켜' 도 사동형(c9 채점)
    (QUOTE, "c5_same"),
    ("- 주문 조회 API 를 820ms 에서\n190ms 로 줄였습니다.", "c5_shape"),
    ("", "c5_empty"),
])
def test_validate_compose(sentence, expect):
    out, why = check(sentence)
    assert why == expect
    assert (out is None) == (expect is not None)
    if out:
        assert out.startswith("- ")


def test_bullet_follows_the_quote():
    plain = "주문 조회 API 의 응답 시간을 크게 개선했습니다."
    out, why = checks.validate_compose("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다.", quote=plain,
                                       answers=["820ms", "190ms"], facts=FACTS)
    assert why is None and out.startswith("주문")                         # 원문에 없는 글머리표는 뗀다
    assert checks.validate_compose("- 만족도가 65%에서 89%로 상승시켰습니다.", quote=QUOTE, answers=["만족도를 65%에서 89%로 상승시켰습니다"],
                                   facts=FACTS)[1] is None                # 답이 그렇게 말했으면 그대로 둔다
    assert checks.validate_compose("- 주문 조회 API 응답 시간을 820ms에서 190ms로 2023년 3월부터 개선했습니다.", quote=QUOTE,
                                   answers=["820ms", "190ms", "2023년 3월부터"], facts=FACTS)[1] == "c9_grammar"   # '로' 뒤 서술어 빠짐


def test_answer_facts_count_as_known_but_resume_text_still_rules():
    out, why = check("- Redis 캐시로 주문 조회 API 를 820ms 에서 190ms 로 줄였습니다.", ("820ms", "Redis 캐시를 붙여 190ms"))
    assert why is None and out                                         # Redis 는 이력서·답 모두에 있다
    _, why = check("- 주문 조회 API 를 820ms 에서 190ms 로 줄였습니다(연락 gildong@example.test).")
    assert why == "c4_wording"
    _, why = check("- 주문 조회 API 의 응답 시간을 줄였습니다.", ("2024년 3월부터", "빨라졌어요"))
    assert why is None                                                 # 때(년·월)만 있는 답은 숫자를 요구하지 않는다
    _, why = check("- 팀원과 협업해 성공적으로 마무리했습니다.", ("성공적으로 마무리", "협업"))
    assert why == "c6_puff"                                            # 답에 있는 자찬도 고친 문장에서는 빼야 한다


@pytest.mark.parametrize(("text", "bad"), [
    ("- 후보 추출 시간을 320ms에서 45ms로 70% 줄였습니다.", True),          # 실제는 약 86%
    ("- 후보 추출 시간을 320ms에서 45ms로 86% 줄였습니다.", False),
    ("- 만족도가 75%에서 90%로 15% 상승했습니다.", True),                  # %p 를 % 로 썼다
    ("- 만족도가 75%에서 90%로 15%p 상승했습니다.", False),
    ("- 만족도가 75%에서 90%로 20% 상승했습니다.", False),                 # 상대 변화율로는 맞다
    ("- 빌드 시간을 40분에서 8분으로 줄였습니다.", False),                       # 비율이 없으면 보지 않는다
    ("- 운영 비용을 30% 줄였고, 개발 기간을 5일에서 3일로 단축했습니다.", False),     # 다른 마디의 비율은 다른 사실
    ("- 비용을 연간 60회에서 4회로 줄여 3.2mA에서 0.4mA로 낮췄습니다.", True),          # 한 마디에 전→후 둘
    ("- 빌드를 4시간에서 1시간으로, 배포를 2시간에서 30분으로 줄였습니다.", False),     # 마디마다 하나씩은 괜찮다
])
def test_math_mismatch(text, bad):
    assert checks.math_mismatch(text) is bad


def test_grammar_and_answer_numbers():
    out, why = checks.validate_compose("- 빌드 시간을 4시간에서 1시간, 배포를 30분으로 줄였습니다.", quote=QUOTE,
                                       answers=["빌드 4시간에서 1시간, 배포 30분"], facts=FACTS)
    assert why is None and "1시간으로," in out                             # 빠진 조사는 코드가 채운다
    assert checks.fix_particles("- 부하를 70%에서 40%, 오류를 줄였다") == "- 부하를 70%에서 40%로, 오류를 줄였다"
    for done in ("- LCP를 4.1초에서 1.8초로, 이탈률을 줄였다", "- 빌드를 15분에서 3분으로, 배포를 줄였다"):
        assert checks.fix_particles(done) == done                     # 이미 있는 '로' 에 더 붙이지 않는다('초로로')
    for bad in ("- 서버 처리 속도를 1.2초에서 80ms로 줄여 8개월간 개선되었습니다.",   # 능동 → 피동 호응
                "- 펌웨어 개발, OTA 구현 등 3년간 수행했습니다."):                  # '등' 뒤 목적어 없음
        assert checks._GRAMMAR.search(bad)
    for ok in ("- 펌웨어 개발, OTA 구현 등 업무를 3년간 맡았습니다.", "- 성능을 위해 캐시가 도입되었습니다.",
               "- 처리 속도를 1.2초에서 80ms로 줄여 응답 지연을 없앰습니다."):
        assert not checks._GRAMMAR.search(ok)
    _, why = checks.validate_compose("- 취약점 점검과 Splunk 규칙 작성을 팀에서 했습니다.", quote=QUOTE,
                                     answers=["취약점 점검, Splunk 규칙 작성"], facts=FACTS)
    assert why == "c9_grammar"                                         # 무엇을 했는지 빠진 '…에서 했습니다'
    assert checks.math_mismatch("- 전 3.2mA에서 후 0.4mA로 줄여 비용을 70% 절감했습니다.")      # 사이의 '후' 도 쌍이다
    assert checks.answer_numbers(["배포 후 2주 모니터링", "2024년 3월부터 30% 줄임"]) == ["2주", "30%"]
    assert checks.strip_adverbs("- 일정을 철저히 관리해 3일 단축") == "- 일정을 관리해 3일 단축"


class ComposeLLM:
    """compose 자리의 가짜 모델 — 정해 둔 문장(또는 예외)을 주고 받은 글을 적어 둔다."""

    def __init__(self, answer, digest: str | None = "fakedigest01"):
        self.answer, self._digest, self.calls = answer, digest, []

    def digest(self) -> str | None:
        return self._digest

    def chat(self, system: str, user: str, schema: dict, timeout: float | None = None) -> llm.Reply:
        self.calls.append(json.loads(user))
        if isinstance(self.answer, Exception):
            raise self.answer
        return llm.Reply([{"sentence": self.answer}], 80, 30, 5)


QA = [{"q": QUESTIONS[0], "a": "820ms"}, {"q": QUESTIONS[1], "a": "190ms"}]


def test_compose_sends_only_quote_and_answers_and_maps_errors():
    fake = ComposeLLM("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다.")
    out = worker.compose(QUOTE, QA, SECTIONS, fake, timeout=10)
    assert out["status"] == "done" and out["sentence"].endswith("줄였습니다.") and out["drop_reason"] is None
    assert fake.calls == [{"quote": QUOTE, "qa": QA}]                  # 이력서 다른 칸은 가지 않는다
    assert MARKER not in json.dumps(fake.calls, ensure_ascii=False)
    for exc, code in ((llm.ModelTimeout(), "model_timeout"), (llm.BadOutput("content"), "schema_invalid")):
        out = worker.compose(QUOTE, QA, SECTIONS, ComposeLLM(exc), timeout=10)
        assert (out["status"], out["error_code"], out["sentence"]) == ("failed", code, None)
    with pytest.raises(llm.ModelDown):
        worker.compose(QUOTE, QA, SECTIONS, ComposeLLM(llm.ModelDown("refused")), timeout=10)


class Scripted(ComposeLLM):
    """부를 때마다 다음 문장을 준다."""

    def chat(self, system, user, schema, timeout=None):              # noqa: ANN001, ANN201
        self.calls.append(json.loads(user))
        return llm.Reply([{"sentence": self.answer[len(self.calls) - 1]}], 80, 30, 5)


def test_thin_answers_are_asked_again_without_calling_the_model():
    assert checks.thin_answers(["추천 모델 개편 프로젝트의 주도 및 여러 부서와의 협업을 담당했습니다."])
    assert not checks.thin_answers(["Kafka 소비자의 재처리 로직을 맡아 협업"])            # 기술 이름이 있다
    assert not checks.thin_answers(["매주 2회 리뷰를 주도"])                             # 숫자가 있다
    assert not checks.thin_answers(["프론트엔드 담당으로 이미지 지연 로딩, 코드 분할을 진행"])   # 낱말 하나 + 한 일
    assert checks.thin_answers(["숫자는 없고 그냥 좋아졌어요"])                         # 사실이 없다고 말했다
    assert not checks.thin_answers(["숫자는 없고 Kafka 로 재처리를 붙였어요"])          # 기술 이름은 재료다
    fake = ComposeLLM("- 무엇이든")
    out = worker.compose(QUOTE, [{"q": QUESTIONS[0], "a": "팀원과 협업하며 일정을 관리했어요"}], SECTIONS, fake, timeout=10)
    assert out["drop_reason"] == "c8_thin" and out["sentence"] is None and fake.calls == []


def test_weak_verb_is_not_escalated():
    answers = ["레이턴시 문제를 분석해 30% 성능 향상에 기여"]
    _, why = checks.validate_compose("- 레이턴시 문제를 분석해 30% 성능 향상을 이끌었습니다.", quote=QUOTE,
                                     answers=answers, facts=FACTS)
    assert why == "c6_puff"
    assert checks.validate_compose("- 레이턴시 문제를 분석해 30% 성능 향상에 참여했습니다.", quote=QUOTE,
                                   answers=answers, facts=FACTS)[1] is None


def test_puffery_is_retried_once_with_the_words_named():
    fake = Scripted(["- 주문 조회 API 를 820ms 에서 190ms 로 성공적으로 줄였습니다.",
                     "- 주문 조회 API 를 820ms 에서 190ms 로 줄였습니다."])
    out = worker.compose(QUOTE, QA, SECTIONS, fake, timeout=10)
    assert out["sentence"].endswith("줄였습니다.") and out["drop_reason"] is None and out["redo"] is True
    assert "fix" not in fake.calls[0] and "성공적" in fake.calls[1]["fix"]
    assert out["tokens_in"] == 160 and out["dropped_text"] is None
    stubborn = Scripted(["- 책임감 있게 820ms 에서 190ms 로 줄였습니다."] * 3)
    out = worker.compose(QUOTE, QA, SECTIONS, stubborn, timeout=10)
    assert len(stubborn.calls) == 2 and out["drop_reason"] == "c6_puff" and "책임감" in out["dropped_text"]
    adverb = Scripted(["- 주문 조회 API 를 820ms 에서 190ms 로 크게 줄였습니다."] * 3)   # 두 번째에도 남으면 부사만 덜어 낸다
    out = worker.compose(QUOTE, QA, SECTIONS, adverb, timeout=10)
    assert out["sentence"] == "- 주문 조회 API 를 820ms 에서 190ms 로 줄였습니다." and len(adverb.calls) == 2
    lost = Scripted(["- 주문 조회 API 응답 시간을 줄였습니다.", "- 주문 조회 API 응답 시간을 190ms 로 줄였습니다."])
    out = worker.compose(QUOTE, QA, SECTIONS, lost, timeout=10)
    assert out["drop_reason"] is None and "820ms" in lost.calls[1]["fix"]                     # 빠진 숫자를 짚어 다시 묻는다
    once = Scripted(["- 주문 조회 API 를 95ms 로 줄였습니다."] * 3)                          # 지어낸 숫자는 다시 묻지 않는다
    assert worker.compose(QUOTE, QA, SECTIONS, once, timeout=10)["drop_reason"] == "c1_number" and len(once.calls) == 1


# ── DB: API + 워커 한 바퀴 ─────────────────────────────────────

def ask_item(member, wconn):
    """점검을 한 바퀴 돌려 사실 확인 카드 하나를 만든다. (client, uid, rid, item)."""
    if sql("SELECT 1 FROM app_review_compose WHERE status IN ('queued', 'running') LIMIT 1"):
        pytest.skip("compose 대기열에 다른 일감이 있다")
    c, uid, rid = member()
    v = save(c, rid)
    ack(c)
    ready(wconn)
    job = c.post(A + "/reviews", json={"version_id": v["id"]}).json()["job"]
    script = FakeLLM(lambda sec, text, n: [finding(1, "career", QUOTE, needs_fact=QUESTIONS)] if sec == "career" else [])
    assert worker.tick(wconn, script) == "done"
    items = c.get(f"{A}/reviews/{job['id']}").json()["job"]["items"]
    item = next(i for i in items if i["kind"] == "ask_fact" and i["quote"] == QUOTE)
    return c, uid, rid, item


@pytest.mark.db
def test_compose_flow_reuse_outcome_and_foreign(member, clean_queue, wconn):
    c, uid, rid, item = ask_item(member, wconn)
    url = f"{A}/reviews/items/{item['id']}/compose"
    assert c.post(url, json={"answers": ["820ms"]}).status_code == 400                     # 물음 수와 다르다
    assert c.post(url, json={"answers": ["820ms", "자세히는 https://x.test"]}).status_code == 400
    assert c.post(url, json={"answers": ["820ms", "가" * 201]}).json()["detail"]["code"] == "too_long"
    first = c.post(url, json={"answers": ["820ms", " 190ms "]})
    assert first.status_code == 202, first.text
    comp = first.json()["compose"]
    assert comp["status"] == "queued" and comp["poll_after_s"] == 2
    again = c.post(url, json={"answers": ["820ms", "190ms"]})                               # 공백만 다른 같은 답
    assert again.status_code == 200 and again.json()["compose"]["id"] == comp["id"]
    fake = ComposeLLM("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다.")
    assert worker.tick(wconn, fake) == "done"
    got = c.get(f"{A}/reviews/compose/{comp['id']}").json()["compose"]
    assert got["status"] == "done" and got["sentence"].startswith("- 주문 조회") and got["dropped"] is False
    assert fake.calls[0]["quote"] == QUOTE and [x["a"] for x in fake.calls[0]["qa"]] == ["820ms", "190ms"]
    assert c.post(f"{A}/reviews/compose/{comp['id']}/outcome", json={"outcome": "accepted"}).json() == {"ok": True}
    row = sql("SELECT outcome, outcome_at, model_digest, qa FROM app_review_compose WHERE id = %s", (comp["id"],))[0]
    assert row["outcome"] == "accepted" and row["outcome_at"] and row["model_digest"] == "fakedigest01"
    assert row["qa"] == [{"q": QUESTIONS[0], "a": "820ms"}, {"q": QUESTIONS[1], "a": "190ms"}]
    other, _, _ = member()
    assert other.get(f"{A}/reviews/compose/{comp['id']}").status_code == 404
    assert other.post(url, json={"answers": ["1", "2"]}).status_code == 404
    assert other.post(f"{A}/reviews/compose/{comp['id']}/outcome", json={"outcome": "rejected"}).status_code == 404


@pytest.mark.db
def test_dropped_sentence_is_hidden_but_reason_is_kept_and_rows_go_with_resume(member, clean_queue, wconn):
    c, uid, rid, item = ask_item(member, wconn)
    cid = c.post(f"{A}/reviews/items/{item['id']}/compose", json={"answers": ["820ms", "190ms"]}).json()["compose"]["id"]
    assert worker.tick(wconn, ComposeLLM("- 주문 조회 API 를 820ms 에서 95ms 로 줄였습니다.")) == "done"
    got = c.get(f"{A}/reviews/compose/{cid}").json()["compose"]
    assert got["sentence"] is None and got["dropped"] is True and got["reason"] == "c1_number"
    assert sql("SELECT drop_reason FROM app_review_compose WHERE id = %s", (cid,))[0]["drop_reason"] == "c1_number"
    assert c.post(f"{A}/reviews/compose/{cid}/outcome", json={"outcome": "fallback"}).status_code == 200
    assert c.request("DELETE", f"{A}/resumes/{rid}", json={}).status_code == 200
    assert sql("SELECT count(*) AS n FROM app_review_compose WHERE user_id = %s", (uid,))[0]["n"] == 0


@pytest.mark.db
def test_compose_that_keeps_crashing_is_closed_after_max_attempts(member, clean_queue, wconn):
    from app.core import config
    from app.features.resume_review import repository as repo
    c, uid, rid, item = ask_item(member, wconn)
    cid = c.post(f"{A}/reviews/items/{item['id']}/compose", json={"answers": ["820ms", "190ms"]}).json()["compose"]["id"]
    limit = config.settings.review_max_attempts
    for n in range(1, limit + 1):                                     # 워커가 잡고 죽는다(빌린 시간이 끝난다)
        assert repo.claim_compose(wconn, 660, limit)["id"] == cid
        sql("UPDATE app_review_compose SET lease_until = now() - interval '1 second' WHERE id = %s", (cid,))
    assert repo.claim_compose(wconn, 660, limit) is None              # 시도를 다 쓴 줄은 다시 잡지 않는다
    assert worker.process_compose(wconn, ComposeLLM("- 무엇이든")) is None
    got = c.get(f"{A}/reviews/compose/{cid}").json()["compose"]
    assert got["status"] == "failed" and got["error_code"] == "model_timeout" and got["poll_after_s"] is None

# ── 예시 문장(RAG, 040) ─────────────────────────────────────

EXAMPLE = "- 결제 승인 API 에 커넥션 풀을 다시 잡아 응답 시간을 1.4초에서 300ms 로 줄였습니다."


def test_copying_an_example_is_dropped_but_shared_words_from_the_answer_are_not():
    copy = "- 주문 조회 API 에 커넥션 풀을 다시 잡아 응답 시간을 820ms 에서 190ms 로 줄였습니다."
    assert checks.copied(copy, [EXAMPLE], QUOTE + "\n820ms\n190ms")
    _, why = checks.validate_compose(copy, quote=QUOTE, answers=["820ms", "190ms"], facts=FACTS, examples=[EXAMPLE])
    assert why == "c10_copy"
    own = "- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다."
    assert checks.validate_compose(own, quote=QUOTE, answers=["820ms", "190ms"], facts=FACTS, examples=[EXAMPLE])[1] is None
    said = ["커넥션 풀을 다시 잡아서 820ms 에서 190ms"]                   # 회원이 같은 말을 했으면 베낀 것이 아니다
    assert not checks.copied(copy, [EXAMPLE], QUOTE + "\n" + said[0])


def test_examples_go_to_the_model_and_a_copy_is_asked_again():
    fake = Scripted(["- 주문 조회 API 에 커넥션 풀을 다시 잡아 응답 시간을 820ms 에서 190ms 로 줄였습니다.",
                     "- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다."])
    out = worker.compose(QUOTE, QA, SECTIONS, fake, timeout=10, examples=[EXAMPLE])
    assert fake.calls[0]["examples"] == [EXAMPLE] and "examples" in fake.calls[1]["fix"]
    assert out["drop_reason"] is None and out["sentence"].startswith("- 주문 조회 API 의")
    plain = ComposeLLM("- 주문 조회 API 의 응답 시간을 820ms 에서 190ms 로 줄였습니다.")
    worker.compose(QUOTE, QA, SECTIONS, plain, timeout=10)
    assert "examples" not in plain.calls[0]                             # 예시가 없으면 칸도 없다


@pytest.fixture
def exemplar_rows(db, wconn, monkeypatch):
    from app.features.resume_review import exemplars
    if not sql("SELECT to_regclass('app_review_exemplar') IS NOT NULL AS ok")[0]["ok"]:
        pytest.skip("040 표 없음 — db/migrations/040_review_exemplar.sql 을 적용할 것")
    # 운영 표에는 모음 폴더가 넣은 예시가 있다 — 이 연결에서만 같은 이름의 빈 임시 표를 써서(pg_temp 가 먼저 보인다) 섯이지 않게.
    wconn.execute("CREATE TEMP TABLE app_review_exemplar (LIKE public.app_review_exemplar INCLUDING ALL)")
    vectors = {"q": 0, "near": 0, "far": 1}

    def fake_embed(text, cache=True):                                   # noqa: ANN001, ANN202 — 글마다 정해 둔 축 하나
        key = "near" if "캐시" in text else "far" if "온보딩" in text else "q"
        v = [0.0] * 1024
        v[vectors[key]] = 1.0
        return v
    monkeypatch.setattr(exemplars, "embed_query", fake_embed)
    yield exemplars
    wconn.execute("DROP TABLE IF EXISTS pg_temp.app_review_exemplar")


@pytest.mark.db
def test_exemplars_are_loaded_once_and_found_by_rubric_meaning_and_role(exemplar_rows, wconn, monkeypatch):
    ex = exemplar_rows
    rows = [{"rubric_id": "R-METRIC-01", "role_group": "백엔드", "source": "pytest", "text": "- Redis 캐시를 붙여 상품 목록 조회를 900ms 에서 120ms 로 줄였습니다."},
            {"rubric_id": "R-METRIC-01", "role_group": "프론트엔드", "source": "pytest", "text": "- 온보딩 화면 이탈률을 41% 에서 18% 로 낮췄습니다."},
            {"rubric_id": "R-ROLE-01", "source": "pytest", "text": "- 정산 재구축에서 원장 생성 배치를 맡아 하루 30만 건을 처리했습니다."},
            {"rubric_id": "R-METRIC-01", "source": "pytest", "text": "- 문의는 hong@example.test 로 주세요 응답 시간 단축"},
            {"rubric_id": "NOPE", "source": "pytest", "text": "- 아무 문장이나 길게 적었습니다."}]
    n = ex.load(wconn, rows + rows[:1])
    assert n == {"in": 6, "inserted": 3, "rejected": 2, "duplicate": 1, "no_vector": 0}
    settings = "SELECT current_setting('enable_sort') AS sort, current_setting('jit') AS jit"
    with wconn.transaction():
        before = wconn.execute(settings).fetchone()
        got = ex.find(wconn, QUOTE, "R-METRIC-01", "백엔드", k=2)
        assert wconn.execute(settings).fetchone() == before
    assert [g["text"].split()[1] for g in got] == ["Redis", "온보딩"]                  # 의미가 가까운 것이 먼저
    assert all("정산 재구축" not in g["text"] for g in got)                               # 다른 채점표는 안 섞인다
    assert ex.find(wconn, QUOTE, "R-STACK-01", "백엔드") == []                             # 그 채점표 예시가 없으면 빈 목록
    wconn.execute("UPDATE app_review_exemplar SET source = 'quarantine' WHERE role_group = '백엔드'")
    assert ex.find(wconn, QUOTE, "R-METRIC-01", "백엔드") == got[1:]
    monkeypatch.setattr(ex, "embed_query", lambda *args, **kwargs: None)
    assert ex.find(wconn, QUOTE, "R-METRIC-01", "백엔드") == got[1:]


@pytest.mark.parametrize(("sentence", "expect"), [
    ("상품 목록 쿼리에 복합 인덱스를 추가해 p95 응답 시간을 1.2초에서 180ms로 줄였습니다.", "R-METRIC-01"),
    ("4명이 진행한 결제 재구축에서 환불 API와 정산 배치를 맡아 개발했습니다.", "R-ROLE-01"),
    ("Kafka 로 주문 이벤트를 받아 정산 원장을 만드는 소비자를 구현했습니다.", "R-STACK-01"),
    ("재직 당시 IoT 센서의 펌웨어를 독자적으로 구현했습니다.", "R-ROLE-01"),
    ("JWT 기반 인증과 권한 관리 시스템 구현", "R-STACK-01"),
    ("JWT 기반 인증 시스템 구현 경험이 있는 분", None),
    ("매일 새벽 DB 백업을 직접 챙겨야 했습니다.", None),
    ("응답 시간을 1.2초에서 180ms로 성공적으로 줄였습니다.", None),                     # 꾸밈말
    ("또한, 결제 모듈의 응답 시간을 1.2초에서 180ms로 줄였습니다.", None),               # AI 말투
    ("문의는 hong@example.test 로 주시면 응답 시간 1.2초를 줄였습니다.", None),          # 연락처
    ("열심히 공부하며 많은 경험을 쌓았습니다.", None),                                  # 꼴이 안 보인다
    ("CI 파이프라인을 GitHub Actions로 옮겨 빌드 실패율을 12%에서 3%로 낮췄습니다.", "R-METRIC-01"),
    ("사용자 1,200명이 쓰는 사내 메신저를 운영했습니다.", "R-METRIC-01"),          # 규모
    ("월 3회 장애 회고를 진행했습니다.", None),
    ("팀장으로서 6명의 일정을 담당했습니다.", "R-ROLE-01"),
    ("결제 모듈 리팩터링을 담당했습니다.", "R-ROLE-01"),
    ("2023년 3월 입사하여 백엔드 개발을 담당했습니다.", None),                   # 입사 줄
    ("고객 문의 대응 업무를 맡았습니다.", None),                                # 무엇을 만들었는지 없다
    ("Java 17을 사용합니다.", None),
    ("AWS 비용을 월 400만 원에서 250만 원으로 절감했습니다.", "R-METRIC-01"),
    ("기존 웹서비스 랜딩페이지 LightHouse 점수를 2배 개선", "R-METRIC-01"),        # 개조식 끝맺음
    # 후기·블로그 문체 — 꼴이 보여도 이력서 문장이 아니다
    ("이를 해결하고자 인덱스를 설계해 요청 처리 시간을 3초에서 1초로 줄였다.", None),
    ("저는 LG UPlus 의 LTE, 5G 서비스의 유지보수를 담당하고 있습니다.", None),
    ("2025년에는 혼자 할 수 있는 프로젝트를 하려고 한다.", None),
    ("알바생 1명이 손님 100명을 처리할 수 있다.", None),
    ("| - SNS 콘텐츠를 직접 기획, 제작해 본 경험이 있는 분 |", None),
    ("Java를 주언어로 Spring 기반 프로젝트를 진행했다고 작성했다.", None),
])
def test_inbox_sentence_is_tagged_with_the_shape_it_shows(sentence, expect):
    from app.features.resume_review import exemplars
    assert exemplars.tag(sentence) == expect


def test_inbox_text_is_split_into_sentences_without_bullets_or_headings():
    from app.features.resume_review import exemplars
    line = "STS를 사용하여 주문 조회 서버 구현"
    assert exemplars.sentences(f"  <li>{line}</li>\n- **{line}**") == [line]
    assert exemplars.tag(line) == "R-STACK-01"
    text = "## 경력\n- 정산 배치를 맡아 개발했습니다. 실행 시간을 40분에서 6분으로 줄였습니다.\n1) 짧은 줄\n"
    assert exemplars.sentences(text) == ["정산 배치를 맡아 개발했습니다.", "실행 시간을 40분에서 6분으로 줄였습니다."]
    assert exemplars.sentences("항목: 웹 이탈률 38%→24% 감소\n>>- MVP 서비스 전환율 8% 달성\n(중략) 배치 시간을 40분에서 6분으로 줄였습니다.") == [
        "웹 이탈률 38%→24% 감소", "MVP 서비스 전환율 8% 달성", "배치 시간을 40분에서 6분으로 줄였습니다."]       # 후기의 꼬리표
    assert exemplars.sentences("가" * 121) == []                                                    # 이야기체 긴 문장


@pytest.mark.db
def test_inbox_files_are_loaded_with_folder_role_and_moved_out(exemplar_rows, wconn, tmp_path, monkeypatch):
    ex = exemplar_rows
    monkeypatch.setattr(ex, "INBOX", tmp_path)
    (tmp_path / "백엔드").mkdir()
    (tmp_path / "백엔드" / "pytest-a.md").write_text("- 정산 원장 배치를 맡아 혼자 개발했습니다.\n- 열심히 했습니다 정말로 열심히요.\n", "utf-8")
    (tmp_path / "pytest-b.pdf").write_bytes(b"%PDF")
    (tmp_path / "_메모.txt").write_text("이 파일은 읽지 않는 메모입니다 길게 적어도", "utf-8")
    got = {r["file"]: r for r in ex.ingest_inbox(wconn)}
    md = got[str(Path("백엔드") / "pytest-a.md")]
    assert md["sentences"] == 2 and md["tagged"] == 1 and md["inserted"] == 1
    assert "skipped" in got["pytest-b.pdf"] and "_메모.txt" not in got
    row = wconn.execute("SELECT rubric_id, role_group FROM app_review_exemplar WHERE source = 'inbox' AND source_ref = %s",
                        (str(Path("백엔드") / "pytest-a.md"),)).fetchall()      # 임시 표라 같은 연결로 읽는다
    assert [dict(r) for r in row] == [{"rubric_id": "R-ROLE-01", "role_group": "백엔드"}]
    assert (tmp_path / "done" / "백엔드" / "pytest-a.md").exists() and (tmp_path / "skipped" / "pytest-b.pdf").exists()
    assert ex.ingest_inbox(wconn) == []                                      # 읽은 파일은 다시 읽지 않는다


class ScreenLLM:
    """검수 자리의 가짜 모델 — 글에 든 낱말로 정해 둔 판정을 준다(깨진 답도 하나)."""

    def __init__(self):
        self.calls = []

    def chat(self, system, user, schema, timeout=None):                # noqa: ANN001, ANN201
        text = json.loads(user)["text"]
        self.calls.append(text)
        if "깨짐" in text:
            raise llm.BadOutput("content")
        keep = "면접" not in text
        return llm.Reply([{"keep": keep, "kind": "stack" if "Kafka" in text else "metric"}], 10, 5, 1)


def test_screen_keeps_only_model_approved_rows_and_takes_its_kind():
    from app.features.resume_review import exemplars
    rows = [{"text": "Kafka 로 정산 이벤트 소비자를 맡아 구현했습니다.", "rubric_id": "R-ROLE-01"},
            {"text": "면접관 3분 앞에서 30분 동안 발표를 담당했습니다.", "rubric_id": "R-ROLE-01"},
            {"text": "깨짐 배치 시간을 40분에서 6분으로 줄였습니다.", "rubric_id": "R-METRIC-01"}]
    fake = ScreenLLM()
    got = exemplars.screen(rows, fake)
    assert [r["rubric_id"] for r in got] == ["R-STACK-01"] and len(fake.calls) == 3    # 꼴은 모델 판정, 깨진 답은 버림


def test_mmr_skips_a_near_duplicate_for_a_different_example():
    from app.features.resume_review import exemplars
    q = [1.0, 0.0, 0.0]
    a = {"id": 1, "vec": [0.99, 0.141, 0.0]}
    a_twin = {"id": 2, "vec": [0.99, 0.141, 0.0]}                       # a 와 같은 문장 꼴
    b = {"id": 3, "vec": [0.8, 0.0, 0.6]}
    assert [c["id"] for c in exemplars.mmr(q, [a, a_twin, b], 2)] == [1, 3]
    assert [c["id"] for c in exemplars.mmr(q, [a, {"id": 4, "vec": None}], 2)] == [1, 4]   # 벡터 없는 후보는 뒤에 채운다


def test_findings_export_pairs_same_sentence_and_scores_with_the_same_key(tmp_path, monkeypatch):
    from app.features.resume_review import composejudge as cj
    monkeypatch.setattr(cj, "OUT", tmp_path)
    def run_file(name, reason):
        f = tmp_path / name
        f.write_text(json.dumps({"findings": [
            {"gold_id": "g1", "quote": "Q1", "kind": "model", "drop_reason": None, "reason": reason, "suggestion": "몇 ms 였나요?"},
            {"gold_id": "g1", "quote": "Q2", "kind": "check", "drop_reason": None, "reason": "코드 점검", "suggestion": ""},
            {"gold_id": "g1", "quote": "Q3", "kind": "model", "drop_reason": "cut", "reason": "잘림", "suggestion": ""}]}), "utf-8")
        return f
    run = cj.export_findings([run_file("a.json", "숫자가 없어요")], [run_file("b.json", "어떻게 쟀는지 없어요")], "t")
    pairs = [json.loads(x) for x in (run / "pairs.jsonl").read_text("utf-8").splitlines()]
    assert len(pairs) == 2 and {p["quote"] for p in pairs} == {"Q1"}                  # 모델 지적만, 순서 바꿔 두 번
    judged = tmp_path / "j.jsonl"
    key = json.loads((run / "key.json").read_text("utf-8"))["key"]
    judged.write_text("".join(json.dumps({"pid": p["pid"], "pick": "x" if key[p["pid"]]["x"] == "B" else "y"}) + "\n"
                              for p in pairs), "utf-8")
    assert cj.score(run, judged)["B"] == 1                                               # 두 번 다 B 를 골랐다
