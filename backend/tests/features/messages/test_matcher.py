from app.features.messages import matcher

POSTS = [
    {"id": "daangn-abc123", "source": "daangn", "url": "https://www.daangn.com/kr/jobs/abc123", "title": "쇼핑몰 상세페이지 디자인 편집",
     "status": "open", "sido": "서울", "sigungu": "마포구", "pay": {"text": "시급 15,000원"}},
    {"id": "albamon-99887766", "source": "albamon", "url": "https://www.albamon.com/jobs/detail/99887766", "title": "엑셀 데이터 입력 사무보조",
     "status": "open", "sido": "경기", "sigungu": "성남시"},
]
APPS = [
    {"id": 11, "ref_id": "daangn-abc123", "title": "쇼핑몰 상세페이지 디자인 편집", "company": None},
    {"id": 12, "ref_id": None, "title": "프론트엔드 개발자 (React)", "company": "키즈노트"},
]


def test_link_finds_site_post_and_application():
    r = matcher.match("사장님: 내일 면접 가능하세요? https://www.daangn.com/kr/jobs/abc123?in=x", APPS, POSTS)
    assert r["site"] == "당근" and r["post"]["id"] == "daangn-abc123" and r["application_id"] == 11
    assert r["post"]["pay"] == "시급 15,000원"


def test_same_number_other_path():
    r = matcher.match("알바몬 이력서 열람 https://m.albamon.com/recruit/view?no=99887766", [], POSTS)
    assert r["site"] == "알바몬" and r["post"]["id"] == "albamon-99887766"


def test_title_words_without_link():
    r = matcher.match("[Web발신] 엑셀 데이터 입력 사무보조 지원하신 분 맞으시죠?", [], POSTS)
    assert r["post"]["id"] == "albamon-99887766" and r["site"] == "알바몬"


def test_company_name_links_application():
    r = matcher.match("키즈노트 채용팀입니다. 서류 합격을 축하드립니다.", APPS, POSTS)
    assert r["application_id"] == 12 and r["post"] is None


def test_no_match_stays_empty():
    r = matcher.match("안녕하세요 감사합니다", APPS, POSTS)
    assert r == {"site": None, "post": None, "application_id": None, "score": 0.0, "why": []}


def test_daangn_apply_page_url_matches_post():
    posts = [{"id": "daangn-7novieaiynx7", "source": "daangn", "status": "open", "title": "엑셀 도와 주실분", "sido": "대전", "sigungu": "서구",
              "url": "https://jobs.daangn.com/job-posts/%EC%97%91%EC%85%80-%EB%8F%84%EC%99%80-%EC%A3%BC%EC%8B%A4%EB%B6%84-7novieaiynx7"}]
    u = "https://jobs.daangn.com/job-posts/%EC%97%91%EC%85%80-%EB%8F%84%EC%99%80-%EC%A3%BC%EC%8B%A4%EB%B6%84-7novieaiynx7/apply"
    r = matcher.match(u, [], posts)
    assert r["site"] == "당근" and r["post"]["id"] == "daangn-7novieaiynx7"
    # 한글 슬러그를 푼 꼴로 붙여 넣어도
    assert matcher.match("https://jobs.daangn.com/job-posts/엑셀-도와-주실분-7novieaiynx7/apply", [], posts)["post"]["title"] == "엑셀 도와 주실분"
