from careers import jobkorea_pass as jk


def page(head: str, company: str, items: list[str]) -> str:
    lis = "".join(f"<li>{x}</li>" for x in items)
    return (f'<h2 class="hd"><strong><a href="x" title="기업 홈 이동">{company}</a><button></button></strong><em>{head}</em>합격자소서</h2>'
            f'<ul class="specLists">{lis}<li class="txViewNum">200,920<span class="stSpImg">읽음</span></li></ul>'
            '<dl class="qnaLists"><dt>Q1. 지원 동기</dt><dd>자소서 글은 받지 않는다</dd></dl>')


def test_reads_header_and_spec_items_only():
    r = jk.parse(242124, page("2022년 하반기 신입 백엔드개발자", "금융결제원",
                             ["수도권4년", "전자공학과", "학점 3.32/4.5", "토익 865", "토스 Level6", "자격증 2개", "인턴 1회",
                              "수상 1회", "동아리 2회", "해외경험 1회"]))
    assert (r["article"], r["src"], r["stage"]) == ("jk-242124", "jobkorea", "합격")
    assert (r["period"], r["hire_type"], r["role"], r["job_family"]) == ("2022년 하반기", "신입", "백엔드개발자", "IT·전산")
    assert (r["school_region"], r["school_type"], r["major"]) == ("수도권", "4년제", "전자공학과")
    assert (r["gpa"], r["gpa_max"], r["toeic"], r["speaking"]) == ("3.32", "4.5", "865", "Lv6")
    assert r["extras"] == {"cert_n": 2, "intern_n": 1, "awards": 1, "clubs": 2, "abroad_n": 1}
    assert (r["intern"], r["abroad"], r["activities"]) == (True, True, True)
    assert "자소서" not in str(r) and "200,920" not in str(r)


def test_missing_items_stay_unknown_not_false():
    r = jk.parse(1, page("2019년 상반기 인턴 회계담당자", "㈜세아제강", ["지방4년", "경영학과", "오픽 IH"]))
    assert r["company"] == "세아제강" and r["hire_type"] == "인턴" and r["speaking"] == "IH"
    assert (r["intern"], r["abroad"], r["activities"], r["gpa"]) == (None, None, None, None)


def test_grad_school_and_high_school():
    assert jk.parse(2, page("2021년 상반기 신입 연구원", "A", ["대학원"]))["school_type"] == "대학원"
    assert jk.parse(3, page("2021년 상반기 신입 생산직", "A", ["고졸"]))["school_type"] == "고졸"


def test_deleted_post_is_none():
    assert jk.parse(4, "<html><body>없는 글</body></html>") is None
