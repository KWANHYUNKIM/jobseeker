import json

import pytest

from careers import dokchi

NEW = """✍ 1. 지원시기는? (예: 2022년 하반기)
☞ 2025년 상반기
✍ 2. 합격한 회사 & 부서(직무)
☞ (예: 현대자동차 연구개발직)
가나전자 품질관리
✍ 3. 합격 스펙을 알려주세요 : )
★ 학교 : 어느국립대학교
★ 전공 : 기계공학
★ 학점 : 3.71
★ 토익 : x
★ 토스/오픽 : 토스 IH
★ 자격증 : 일반기계기사, 컴퓨터활용능력1급
★ 인턴경험 : X
★ 대외활동 : 동아리
"""

OLD = """※ 해당 게시판은 합격스펙을 공유하는 게시판입니다.
01. 지원시기는? ( 예 : 2017년 하반기)
 18년 상반기
02. 합격한 회사 & 부서(직무) ( 예 : 현대자동차 연구개발직 )
 한국전력공사 송배전
03. 합격 스펙을 상세히 알려주세요 :)
★ 학교 : 지방사립대
★ 전공 : 전기공학
★ 학점 : 3.9
★ 토익 : 805
★ 자격증 : 전기기사
"""


def test_new_template_skips_the_example_line_and_keeps_only_fields():
    r = dokchi.parse("1", 481, "[대졸이공계] 품질 서류 합격 스펙", NEW)
    assert r["stage"] == "서류" and r["period"] == "2025년 상반기" and r["role"] == "품질관리"
    assert r["company"] is None                                     # 모르는 회사 이름은 짐작해 넣지 않는다
    assert r["school_type"] == "4년제" and r["national"] is True and "school" not in r   # 학교 이름은 남기지 않는다
    assert (r["gpa"], r["toeic"], r["speaking"]) == ("3.71", None, "IH")
    assert r["certs"] == ["일반기계기사", "컴퓨터활용능력1급"] and r["intern"] is False and r["activities"] is True


def test_old_public_template_reads_the_line_after_the_question():
    r = dokchi.parse("2", 3288, "[한국전력공사 합격스펙] 송배전 서류 합격스펙입니다", OLD)
    assert r["company"] == "한국전력공사" and r["role"] == "송배전" and r["period"] == "18년 상반기"
    assert (r["gpa"], r["toeic"], r["template"]) == ("3.9", "805", True)


def test_free_form_rejection_post_is_kept_as_a_rejection():
    r = dokchi.parse("3", 6071, "자꾸 서탈 하네요 뭐가 문제일까요?", "4년제 졸업, 학점 4.16 이고 전기기사 있습니다.")
    assert r["stage"] == "서류탈락" and r["gpa"] == "4.16" and r["certs"] == ["전기기사"] and r["template"] is False


def test_free_form_shorthand_spec_is_read():
    r = dokchi.parse("7", 6071, "보전직 스펙 공유", "4년재 3.4/4.5\n전기 쌍기사 + 산안기\n생산 1년")
    assert r["school_type"] == "4년제" and r["gpa"] == "3.4" and r["certs"] == ["쌍기사", "산안기"]
    assert r["gpa_max"] == "4.5"


def test_gpa_scale_is_kept_only_when_written():
    r = dokchi.parse("8", 481, "[서류합격] 스펙", "★ 학교 : 인서울 4년제\n★ 학점 : 3.8/4.3\n★ 토익 : 850\n★ 자격증 : 정보처리기사")
    assert (r["gpa"], r["gpa_max"]) == ("3.8", "4.3")
    r = dokchi.parse("1", 481, "[대졸이공계] 품질 서류 합격 스펙", NEW)
    assert r["gpa_max"] is None                                    # '3.71' 만 있으면 만점을 짐작하지 않는다


def test_ads_and_posts_without_any_spec_are_dropped():
    assert dokchi.parse("4", 481, "취업가산점 올인원패스", NEW) is None
    assert dokchi.parse("5", 6071, "안녕하세요", "가입 인사드립니다") is None


def test_job_family_groups_competitors_by_role():
    f = dokchi.job_family
    assert f("KDN 통신일반") == "IT·전산" and f("QA QC") == "품질" and f("디스플레이 연구개발직") == "연구개발"
    assert f("생산기술직 정비(기계)") == "생산·정비" and f("엔지니어 생산직") == "생산·정비"
    assert f("생산기술원 기계직무") == "설계·공정" and f("일반관리직 6급") == "사무·경영지원"
    assert f("여객서비스운영직무") == "서비스" and f("안녕하세요") is None


def test_hire_type_separates_new_grad_experienced_intern_and_school_track():
    h = dokchi.hire_type
    assert h(481, "포스코 생산기술직 인턴 서류합격") == "인턴" and h(6071, "경력 3년차 이직 스펙") == "경력"
    assert h(1368, "삼성 생산직 합격") == "고졸·초대졸" and h(481, "[대졸이공계] 삼성디스플레이 서합") == "신입"
    assert h(481, "라인, 문과 직무") is None
    r = dokchi.parse("10", 481, "[대졸이공계] 품질 서류 합격 스펙", NEW)      # 양식의 '★ 인턴경험' 질문은 인턴 채용이 아니다
    assert r["hire_type"] == "신입" and r["title"].startswith("[대졸이공계]")


def test_reclass_uses_stored_title_and_marks_season_hires_as_guessed_new_grad():
    r = dokchi.reclass({"menu": 481, "title": "삼성 sdi 서류합격", "role": "sdi 5급 제조", "period": "2021년 하반기", "company": "삼성전자"})
    assert (r["company"], r["job_family"], r["hire_type"], r["hire_guess"]) == ("삼성SDI", "생산·정비", "신입", True)
    r = dokchi.reclass({"menu": 481, "title": "삼성전자 회로개발 경력", "role": "회로개발", "period": "2023년 상반기"})
    assert (r["job_family"], r["hire_type"], "hire_guess" in r) == ("연구개발", "경력", False)
    r = dokchi.reclass({"menu": 6071, "title": "스펙 공유합니다", "role": None, "hire_type": "경력"})   # 본문에서 읽은 값은 지킨다
    assert r["hire_type"] == "경력"


def test_spec_review_comments_become_counts_not_text():
    o = dokchi.opinions(["이 정도면 서류는 충분해요", "토익은 조금 더 올리세요", "자격증 하나 더 챙기면 좋아요"])
    assert (o["n"], o["pos"], o["neg"]) == (3, 2, 1)
    assert o["advice"] == {"자격증": 1, "어학": 1}


def test_cert_story_keeps_cert_result_prep_and_methods():
    r = dokchi.parse_cert("8", 187, "정보처리기사 필기 합격 후기", "독학으로 3주 동안 기출만 돌렸어요")
    assert (r["cert"], r["result"], r["prep_weeks"]) == ("정보처리기사", "필기합격", 3)
    assert r["methods"] == ["독학", "기출"]
    assert dokchi.parse_cert("9", 187, "오늘 너무 추워요", "공부하기 싫다") is None


def test_api_html_becomes_lines_the_template_parser_reads():
    h = '<p class="se-text-paragraph">★ 학교 : 지방사립대</p><p>★ 학점 : 3.9<br>★ 토익 : 805 &amp; 별도</p>'
    assert dokchi.html_text(h).splitlines() == ["★ 학교 : 지방사립대", "★ 학점 : 3.9", "★ 토익 : 805 & 별도"]


def test_title_filter_opens_spec_posts_and_skips_questions_ads_and_test_reviews():
    w = dokchi.worth
    assert w(481, "현대자동차 생산직 인적성 합격 스펙") and w(1293, "sk하이닉스 서류, 인적성 합")   # 인적성은 단계다
    assert w(6071, "자꾸 서탈 하네요 뭐가 문제일까요?") and w(218, "97년생 남자 스펙 평가 해주십쇼")
    assert not w(1321, "[2018 하반기] 삼성전자 GSAT 후기") and not w(1362, "[KT그룹] 2017 채용 대비! 최신 합격스펙 분석자료")
    assert not w(1368, "기아자동차 생산직 4년제 대졸 가능할까요?.")
    assert w(193, "맞춤형화장품조제관리사 1주일 합격후기") and not w(187, "산업안전기사 교재 추천")
    assert not w(193, "품질경영산업기사 스터디 모임") and not w(187, "산업안전기사")       # 결과·기간이 제목에 없다


def test_local_model_fill_keeps_only_values_written_in_the_post():
    rec = dokchi.parse("11", 6071, "스펙 공유합니다", "작년 하반기에 대한항공 정비직 지원했어요\n학점 3.5 / 4.5")
    assert rec["company"] is None and rec["role"] is None
    ask = lambda _p: {"company": "대한항공", "role": "정비직", "period": "2025년 하반기"}   # 시기는 글에 없는 값
    assert dokchi.fill_llm(rec, "스펙 공유합니다", "작년 하반기에 대한항공 정비직 지원했어요", ask) == ["company", "role"]
    assert (rec["company"], rec["role"], rec["period"], rec["job_family"], rec["llm"]) == (
        "대한항공", "정비직", None, "생산·정비", ["company", "role"])


def test_local_model_fill_drops_generic_companies_and_template_examples():
    rec = {"menu": 481, "company": None, "role": None, "period": "25년 상반기"}
    text = "✍ 2. 합격한 회사 (예: 현대자동차 연구개발직)\n중견기업 생산관리"
    ask = lambda _p: {"company": "중견기업", "role": "(예: 현대자동차 연구개발직)", "period": None}
    assert dokchi.fill_llm(rec, "서류 합격", text, ask) == [] and "llm" not in rec


def test_poll_keeps_only_option_counts():
    text = "무기명 투표 중\n[가나] 최종발표 합/불 조사\n합격\n91표, 33.6%\n불합격\n180표, 66.4%\n투표하기"
    (p,) = dokchi.parse_polls("6", "합/불 조사", text)
    assert p["question"].startswith("[가나]")
    assert [(o["label"], o["votes"], o["pct"]) for o in p["options"]] == [("합격", 91, 33.6), ("불합격", 180, 66.4)]


REVIEW = """※ 제목은 자유롭게 쓰실 수 있으나, 합격년도/기업명은 반드시 넣어주세요^^
예) 2018년 상반기 XX기업  인턴활동수기입니다.
- 합격기업 : KEB하나은행
- 직무/부서 : 행원
- 응시 지원 자격(신입/경력) : 신입
학점 3.8
"""


def test_review_template_example_and_labels_do_not_make_an_intern_hire():
    r = dokchi.parse("12", 409, "최종 하나은행 합격 후기", REVIEW)
    assert r["hire_type"] == "신입"                                  # 양식 예시 '인턴활동수기'·'(신입/경력)' 은 답이 아니다
    r = dokchi.parse("13", 1362, "kt m&s 합격스펙", "기업명 kt m&s 지원직무 영업관리 학점 4.2 인턴/대외활동 자격증")
    assert r["hire_type"] is None


def test_ampersand_inside_a_company_name_is_not_a_separator():
    text = "✍ 2. 합격한 회사 & 부서(직무)\n☞ LG D&O 총무\n★ 학점 : 3.5"
    r = dokchi.parse("14", 481, "[LG D&O] 서류 합격 스펙", text)
    assert r["role"] == "D&O 총무"
    dokchi.fill_llm(r, "[LG D&O] 서류 합격 스펙", text, lambda _p: {"company": "LG D&O", "role": None, "period": None})
    assert (r["company"], r["role"]) == ("LG D&O", "총무")


def test_template_example_echo_and_non_season_periods_are_rejected():
    text = "01. 지원시기는? ( 예 : 2016년 상반기/2015년 하반기)\n\n02. 합격한 회사 & 부서(직무) ( 예 : 현대자동차 연구개발직 )\n\n97년생 남자입니다\n작성일 2024년 12월 17일"
    rec = {"menu": 481, "company": None, "role": None, "period": None}
    echo = lambda _p: {"company": "현대자동차", "role": "연구개발직", "period": "2016년 상반기"}   # 모델이 예시를 베낀 경우
    assert dokchi.fill_llm(rec, "아모레 서류합격", text, echo) == []
    for p in ("97년생", "2024년 12월 17일"):
        rec = {"menu": 481, "company": "x", "role": "y", "period": None}
        assert dokchi.fill_llm(rec, "t", text, lambda _p, p=p: {"company": None, "role": None, "period": p}) == []


def test_company_alias_applies_only_to_the_whole_value():
    for co in ("NH농협은행", "한전KPS", "현대차증권", "한화손해보험"):
        rec = {"menu": 481, "company": None, "role": "x", "period": "2024 하반기"}
        dokchi.fill_llm(rec, "t", f"합격 회사 {co}", lambda _p, co=co: {"company": co, "role": None, "period": None})
        assert rec["company"] == co
    rec = {"menu": 481, "company": None, "role": "x", "period": "2024 하반기"}
    dokchi.fill_llm(rec, "t", "현대차 합격", lambda _p: {"company": "현대차", "role": None, "period": None})
    assert rec["company"] == "현대자동차"


def test_model_answer_that_is_not_an_object_raises_a_caught_error():
    rec = {"menu": 481, "company": None, "role": None, "period": None}
    with pytest.raises(dokchi.FILL_ERRORS):
        dokchi.fill_llm(rec, "t", "본문", lambda _p: ["현대자동차"])


def test_answer_on_the_same_line_as_the_example_is_read():
    assert dokchi.answer_after("01. 지원시기는? ( 예 : 2017년 하반기) 2019하반기\n02. 합격한 회사", r"지원시기") == "2019하반기"


def test_title_filter_v2_keeps_attached_pass_marks_and_review_advice():
    assert dokchi.worth(1293, "SK하이닉스 인적성합") and dokchi.worth(409, "KB금융 입사후 인사부6년차 후기 및 조언")
    assert dokchi.worth(193, "해커스로 ADsP 1개월만에 합격!") and not dokchi.worth(1316, "해커스 CJ 인적성 대비")


def test_backfill_rotates_from_the_board_after_the_last_one_and_covers_every_board():
    order = dokchi._order({"rr": 481, "api:1296": "done"})
    assert order[0] == 1293 and 1296 not in order and order[-1] == 481
    assert set(dokchi._order({})) == set(dokchi.BOARDS)


class _Page:
    def on(self, *_a): pass
    def close(self): pass


class _PW:
    def __enter__(self):
        ctx = type("Ctx", (), {"new_page": lambda self: _Page()})()
        browser = type("B", (), {"contexts": [ctx]})()
        return type("PW", (), {"chromium": type("C", (), {"connect_over_cdp": lambda self, _u: browser})()})()
    def __exit__(self, *_a): return False


@pytest.fixture
def cafe(tmp_path, monkeypatch):
    """카페·크롬 없이 run() 을 돌린다 — 481 의 2쪽에 스펙 제목 50개, 나머지는 비어 있다."""
    import playwright.sync_api
    from careers import extract
    for name in ("SEEN", "SPECS", "POLLS", "CERTS", "BACKFILL", "QUEUE", "SKIPS", "LOCK"):
        monkeypatch.setattr(dokchi, name, tmp_path / name.lower())
    monkeypatch.setattr(dokchi.store, "ensure", lambda: None)
    monkeypatch.setattr(dokchi, "_ensure_chrome", lambda: None)
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", lambda: _PW())
    monkeypatch.setattr(dokchi, "_logged_in", lambda _p: True)
    monkeypatch.setattr(dokchi, "_list", lambda *_a: [])
    monkeypatch.setattr(dokchi, "_pause", lambda *_a: None)
    monkeypatch.setattr(extract, "_ollama_up", lambda: False)
    rows = [(str(1000 + k), f"삼성전자 서류 합격 스펙 {k}") for k in range(50)]
    monkeypatch.setattr(dokchi, "api_list", lambda _c, menu, n: (rows, True) if (menu, n) == (481, 2) else ([], False))
    reads = []
    def article(_c, a):
        if a in state["die_at"]:
            raise TimeoutError("로그인 풀림 흉내")
        if a in state["status"]:
            raise dokchi.CafeApiError(state["status"][a])
        reads.append(a)
        return "", "★ 학교 : 4년제\n★ 학점 : 3.5", []
    state = {"die_at": set(), "status": {}}
    monkeypatch.setattr(dokchi, "api_article", article)
    return tmp_path, reads, state


def test_posts_left_over_from_a_backfilled_page_are_read_next_run(cafe):
    tmp, reads, _ = cafe
    assert dokchi.run(15) == 15
    assert len(json.loads((tmp / "queue").read_text("utf-8"))) == 35
    assert dokchi.run(15) == 15 and len(set(reads)) == 30            # 둘째 회차는 남은 글부터 읽는다
    assert json.loads((tmp / "backfill").read_text("utf-8"))["api:481"] == 3


def test_a_run_that_dies_mid_read_keeps_what_it_read_and_what_it_did_not(cafe):
    tmp, reads, state = cafe
    state["die_at"] = {"1005"}
    with pytest.raises(TimeoutError):
        dokchi.run(15)
    assert len(json.loads((tmp / "seen").read_text("utf-8"))) == 5
    assert len(json.loads((tmp / "queue").read_text("utf-8"))) == 45


def test_a_rescored_title_skip_is_read_once_even_if_it_is_also_queued(cafe, monkeypatch):
    tmp, reads, _ = cafe
    monkeypatch.setattr(dokchi, "api_list", lambda *_a: ([], False))
    (tmp / "queue").write_text(json.dumps([[481, "77", "삼성 서류 합격 스펙"]]), "utf-8")
    (tmp / "skips").write_text(json.dumps({"menu": 481, "article": "77", "title": "삼성 서류 합격 스펙", "v": 1}) + "\n"
                               + json.dumps({"menu": 481, "article": "78", "title": "질문 있어요?", "v": 1}) + "\n", "utf-8")
    assert dokchi.run(15) == 1 and reads == ["77"]
    assert len((tmp / "specs").read_text("utf-8").splitlines()) == 1
    left = [json.loads(ln) for ln in (tmp / "skips").read_text("utf-8").splitlines()]
    assert [(r["article"], r["v"]) for r in left] == [("78", dokchi.TITLE_V)]   # 다시 채점한 거름은 새 판으로 남는다


def test_other_example_forms_are_removed_before_the_verbatim_check():
    text = "합격 회사 (예시: 현대자동차 연구개발직)\n[예 : 삼성전자]\nex) LG전자 마케팅\n본문"
    assert all(co not in dokchi._no_examples(text) for co in ("현대자동차", "삼성전자", "LG전자"))


def test_a_deleted_or_failing_queued_post_does_not_stall_later_runs(cafe):
    tmp, reads, state = cafe
    state["status"] = {"1000": 404, "1001": 503}
    assert dokchi.run(15) == 15 and "1000" not in reads          # 못 읽은 글은 읽기 몫을 쓰지 않는다
    queue = [e[1] for e in json.loads((tmp / "queue").read_text("utf-8"))]
    assert "1000" not in queue and queue[-1] == "1001"          # 지운 글은 버리고, 일시 오류는 맨 뒤에서 다시 묻는다
    assert dokchi.run(15) == 15


def test_posts_that_keep_failing_do_not_take_every_read_slot_and_retire_after_three(cafe):
    tmp, reads, state = cafe
    state["status"] = {str(1000 + k): 403 for k in range(15)}     # 앞의 15개가 늘 403(숨김·제한 글 흉내)
    outages = 0
    for _ in range(14):                       # 앞의 실패는 장애와 구별할 수 없어 멈추고, 읽은 글이 생기면 건강 확인으로 가린다
        try:
            dokchi.run(15)
        except dokchi.CafeOutage:
            outages += 1
    queue = json.loads((tmp / "queue").read_text("utf-8"))
    assert len(set(reads)) == 35 and outages == 5                 # 좋은 글은 전부 읽었다
    assert not any(e[1] in state["status"] for e in queue)        # 나쁜 글은 카페가 멀쩡할 때 세 번 실패해 은퇴했다


def test_when_every_article_read_fails_the_run_stops_and_retires_nothing(cafe):
    tmp, reads, state = cafe
    state["status"] = {str(1000 + k): 503 for k in range(50)}     # 글 읽기 전체가 막힌 경우(조절·장애)
    for _ in range(3):
        with pytest.raises(dokchi.CafeOutage):
            dokchi.run(200)
    queue = json.loads((tmp / "queue").read_text("utf-8"))
    assert len(queue) == 50 and all(len(e) == 3 or e[3] == 0 for e in queue)   # 아무것도 버리지 않고 실패 횟수도 늘리지 않는다
    assert not (tmp / "seen").exists() or json.loads((tmp / "seen").read_text("utf-8")) == []
    state["status"] = {}
    assert dokchi.run(200) == 50                                   # 풀리면 전부 읽는다


def test_a_throttle_that_starts_after_a_good_probe_still_trips_the_breaker(cafe, monkeypatch):
    tmp, reads, state = cafe
    (tmp / "specs").write_text(json.dumps({"article": "900"}) + "\n" + json.dumps({"article": "901"}) + "\n", "utf-8")
    calls = {"n": 0}
    real = dokchi.api_article
    def article(c, a):
        calls["n"] += 1
        if a == "901":
            raise dokchi.CafeApiError(404)          # 맨 끝 확인용 글은 지워졌다 — 그 앞 글로 확인한다
        if a in {"1000", "1001", "1002"} or (calls["n"] > 8 and a != "900"):
            raise dokchi.CafeApiError(503)          # 첫 확인 뒤에 조절이 시작된다
        if calls["n"] > 8:
            raise dokchi.CafeApiError(503)
        return real(c, a)
    monkeypatch.setattr(dokchi, "api_article", article)
    with pytest.raises(dokchi.CafeOutage):
        dokchi.run(200)
    queue = json.loads((tmp / "queue").read_text("utf-8"))
    assert sum(1 for e in queue if len(e) > 3 and e[3] > 0) <= 3   # 조절 중 실패는 은퇴 횟수에 거의 넣지 않는다


def test_intern_experience_in_tips_or_ads_is_not_an_intern_hire():
    tips = "✍ 2. 합격한 회사 & 부서(직무)\n☞ LG전자 생산기술원 기계직무\n★ 인턴경험 : O\n✍ 4. 팁\n☞ 직무 관련 인턴 및 연구경험이 도움이 된 것 같습니다."
    assert dokchi.parse("15", 481, "LG전자 생산기술원 서류 합격 스펙", tips)["hire_type"] is None
    real = "✍ 2. 합격한 회사 & 부서(직무)\n☞ 포스코 생산기술직 체험형 인턴 & 기계(정비)\n★ 학점 : 3.5"
    r = dokchi.parse("16", 481, "포스코 서류합격스펙", real)
    assert (r["hire_type"], r["role"]) == ("인턴", "기계(정비)")
    free = "학점 3.6 토익 800\n인턴 경험 6개월 있고 하계 인턴 최종 합격했습니다"
    assert dokchi.parse("17", 6071, "스펙 공유", free)["hire_type"] == "인턴"
    assert dokchi.parse("18", 6071, "스펙 공유", "학점 3.6 토익 800\n인턴 경험 6개월")["hire_type"] is None


def test_a_template_squashed_onto_one_line_is_cut_at_the_next_question():
    line = "02. 합격한 회사 & 부서(직무) ( 예 : 현대자동차 연구개발직 )한미글로벌 건축 03. 합격 스펙 ★ 학교 : 인서울★ 학점 : 3.54/4.5★ 인턴경험 : X"
    r = dokchi.parse("19", 481, "한미글로벌 AI인적성 합", line)
    assert r["role"] == "건축" and r["hire_type"] is None


def test_intern_review_board_is_intern_even_without_the_word_in_the_title():
    text = "✍ 2. 합격한 회사 & 부서(직무)\n☞ 한국전력공사 사무\n★ 학점 : 3.5"
    assert dokchi.parse("20", 3856, "한국전력공사 사무 합격 후기", text)["hire_type"] == "인턴"
    assert not dokchi.suspect_intern({"menu": 3856, "hire_type": "인턴", "title": "딜로이트"})
    assert dokchi.suspect_intern({"menu": 660, "hire_type": "인턴", "title": "딜로이트"})


def test_common_free_form_intern_hire_phrasings_count():
    for body in ("인턴십 합격했습니다", "인턴 최합", "청년인턴 최합했습니다", "행정인턴 붙었어요"):
        assert dokchi.parse("21", 6071, "스펙 공유", f"학점 3.6\n{body}")["hire_type"] == "인턴", body
    r = dokchi.parse("22", 481, "LG 서류 합격", "✍ 2. 합격한 회사 & 부서(직무)\n☞ LG전자 H&A 3.0 플랫폼\n★ 학점 : 3.5")
    assert r["role"] == "H&A 3.0 플랫폼"


def test_junk_role_left_by_a_squashed_template_is_not_intern_evidence():
    assert dokchi.suspect_intern({"menu": 481, "hire_type": "인턴", "title": "CJ 제일제당 최종합격", "role": "식품 ★ 학점 : 3.5 ★ 인턴경험 : X"})


def test_alias_does_not_swallow_a_longer_different_company_name():
    c = dokchi.company
    for title, co in (("NH농협은행 서류 합격", "농협은행"), ("한전KPS 합격스펙", "한전KPS"), ("현대차증권 최종", "현대차증권"),
                      ("한화손해보험 서류", "한화손해보험"), ("롯데정보통신 합격", "롯데정보통신")):
        assert c(title) == co, title                                 # 다른 회사는 글에 적힌 그대로
    assert c("한전KDN 합격") == "한전KDN" and c("현대차 생산직") == "현대자동차" and c("롯데 공채 합격") == "롯데"
    assert c("지역농협 6급 합격") == "지역농축협" and c("한화 합격, 한화손해보험 불합") == "한화"
    assert c("삼성전자에서 서류 합격") == "삼성전자" and c("LG전자 H&A") == "LG전자"


def test_company_spans_skip_particles_normalize_case_and_know_power_and_rail_subsidiaries():
    c = dokchi.company
    assert c("롯데에서건설 일 해요") == "롯데" and c("한전kps 서류합격") == "한전KPS"
    assert c("한국전력기술 합격") == "한국전력기술" and c("한전기술 서류") == "한국전력기술" and c("코레일유통 최종") == "코레일유통"
    assert c("한국전력공사 송배전") == "한국전력공사" and c("코레일 합격") == "한국철도공사"
