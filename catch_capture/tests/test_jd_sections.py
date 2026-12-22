"""공고 본문 → 주요업무·자격요건·우대사항 나누기(crawlers/jobs_common.split_jd_sections).

머리말을 말로 쓰는 공고("이런 업무를 해요", "You will:")가 통째로 비던 것을 고친 규칙을 지킨다.
"""
from crawlers.crawl_jobkorea import _element_inner
from crawlers.jobs_common import build_jd_sections, extract_img_urls, is_image_only, pick_ocr, split_jd_sections


def test_notices_are_not_requirements():
    keep = "마감 일정을 잘 맞출 수 있는 분\n연봉 협상 경험이 있는 분"
    lines = "※ 지원서 허위 사실 확인 시 취소\n수습기간 1개월\n1) 근무지 : 강남구\nSTEP 01\n연봉: 면접 후 결정"
    for h, key in zip(("자격요건", "우대사항", "주요업무"), ("qualifications", "preferences", "main_tasks")):
        assert build_jd_sections({h: lines + "\n" + keep}, None)[key] == keep
        assert _split(h + "\n" + keep + "\n" + lines)[key] == keep


def _split(text):
    p = split_jd_sections(text)
    return {k: p[k] for k in ("main_tasks", "qualifications", "preferences") if p[k]}


def test_conversational_korean_headers_toss_style():
    t = "# 합류하면 함께할 업무예요\n- 결제 서버 개발\n# 이런 분과 함께하고 싶어요\n- 백엔드 3년\n" \
        "# 이런 경험이 있다면 더 좋아요\n- Kafka 운영\n# 토스로의 합류 여정\n- 서류 > 면접"
    p = _split(t)
    assert p["main_tasks"] == "- 결제 서버 개발"
    assert p["qualifications"] == "- 백엔드 3년"
    assert p["preferences"] == "- Kafka 운영"          # 합류 여정에서 끊긴다


def test_english_headers_greenhouse_style():
    t = "About Acme\nWe build things.\nYou will:\nShip features\nYou have:\n5+ years of Go\n" \
        "Bonus Points\nKubernetes\nSalary Range\n$100—$200"
    p = _split(t)
    assert p == {"main_tasks": "Ship features", "qualifications": "5+ years of Go", "preferences": "Kubernetes"}


def test_bracket_headers_nhn_style():
    t = "[이런 업무를 해요 (주요 업무)]\n클라우드 개발\n[이런 분들을 찾고 있어요 (자격 요건)]\nJava\n" \
        "[이런 분이면 더 좋아요 (우대 사항)]\nK8s\n[꼭 확인해주세요]\n유의"
    assert _split(t) == {"main_tasks": "클라우드 개발", "qualifications": "Java", "preferences": "K8s"}


def test_body_lines_are_not_headers():
    # 글머리표·'항목 : 값' 줄은 '자격'·'우대' 낱말이 있어도 본문이다
    t = "우대사항\nㆍ자격증 : 정보처리기사\n- 관련 자격 보유자 우대\n"
    assert _split(t) == {"preferences": "ㆍ자격증 : 정보처리기사\n- 관련 자격 보유자 우대"}


def test_inline_and_structured_requirements_use_the_same_sections():
    q = "지원 자격\n- React, Node JS, golang, mariadb 경험이 있는 자\n우대 조건\n- 리눅스 서버의 경험이 있는 자"
    parts = build_jd_sections({"자격조건": q}, q)
    assert parts["qualifications"] == "- React, Node JS, golang, mariadb 경험이 있는 자"
    assert parts["preferences"] == "- 리눅스 서버의 경험이 있는 자"
    assert _split("자격조건: Java 개발 경험 [우대] Redis 운영 경험 [필수] Git") == {
        "qualifications": "Java 개발 경험\nGit", "preferences": "Redis 운영 경험"}


def test_preference_hint_is_not_a_heading_or_a_section_switch():
    assert _split("필요 역량\nKafka 운영 경험자 우대\nJava 개발 경험\nExperience with AWS preferred\nPython 개발 경험") == {
        "qualifications": "Java 개발 경험\nPython 개발 경험",
        "preferences": "Kafka 운영 경험자 우대\nExperience with AWS preferred"}
    assert build_jd_sections({"우대사항": "ㆍReact, Java 경험 필수\nㆍNexacro 활용 경험"}, None)["qualifications"] == "ㆍReact, Java 경험 필수"


def test_whole_line_preferences_and_local_examples_survive_crawling():
    t = ("자격요건\nJava 개발 경험(우대사항)\nSQL 운영 경험자 선호\nExperience with cloud services (AWS preferred)\n"
         "Linux expertise highly appreciated\n신입\n합류 과정\n면접 2회")
    assert _split(t) == {"qualifications": "Experience with cloud services (AWS preferred)\n신입",
                         "preferences": "Java 개발 경험(우대사항)\nSQL 운영 경험자 선호\nLinux expertise highly appreciated"}


def test_structured_field_skips_notices_not_hiring_skills():
    parts = build_jd_sections({"자격요건": "모집인원: 5명\n경력 개발자 (2명)\n근무지: 판교\n채용 시스템 개발 경험\n"
                                           "학력 무관 (석사 우대)\n접수방법\n채용 사이트 지원"}, None)
    assert parts["qualifications"] == "채용 시스템 개발 경험"
    assert parts["preferences"] == "석사 우대"


def test_about_role_fills_main_tasks_only_when_missing():
    assert _split("About the Role\nLead the platform team\nRequirements\nGo")["main_tasks"] == "Lead the platform team"
    p = _split("About the Role\nIntro\nResponsibilities\nShip\nRequirements\nGo")
    assert p["main_tasks"] == "Ship"


def test_prose_jd_split_by_paragraph_lead():
    t = "(주)엔씨, 연구원 채용\n주요 업무는 3D 에셋 자동 생성 연구를 리딩하는 일이다.\n" \
        "자격 요건은 관련 석사 이상이다.\n강화학습 경험자를 우대한다."
    p = _split(t)
    assert p["main_tasks"].startswith("주요 업무는")
    assert p["qualifications"].startswith("자격 요건은")
    assert p["preferences"].startswith("강화학습")


def test_poster_with_short_boilerplate_needs_ocr():
    html = '<img src="https://pds.saramin.co.kr/a.jpg">'
    text = "🛎️ 유의사항\n• 입사지원 서류에 허위사실이 발견될 경우, 채용확정 이후라도 채용이 취소될 수 있습니다."
    assert is_image_only(html, text)
    assert not is_image_only("<p>본문</p>", text)


def test_element_inner_balances_nested_tags():
    raw = '<div id="detail-content"><table><tr><td><div>채용분야</div></td></tr></table>' \
          '<div>담당업무</div></td><div>자격요건</div></div><p>밖</p>'
    inner = _element_inner(raw, 'id="detail-content"')
    assert "자격요건" in inner and "밖" not in inner


def test_doubled_image_url_is_repaired():
    assert extract_img_urls('<img src="https://a.kr/https://a.kr/r/x.jpg">') == ["https://a.kr/r/x.jpg"]


def test_exclaimed_header_daangn_style():
    # 당근(잡코리아) — 우대 머리말이 느낌표로 끝난다. 문장 끝(!)으로 보고 버려서 우대사항이 자격요건에 붙었다(2026-10-19)
    t = "이런 일을 해요\nㆍAPI 설계\n이런 분과 함께하고 싶어요\nㆍ서버 5년\n이런 분이면 더 좋아요!\nㆍNode.js 경험"
    p = _split(t)
    assert p["qualifications"] == "ㆍ서버 5년"
    assert p["preferences"] == "ㆍNode.js 경험"


def test_long_exclaimed_sentence_is_still_body():
    t = "자격요건\n- 서버 3년\n이런 분과 함께라면 정말 즐겁게 오래오래 성장할 수 있을 거예요!\n- Kafka"
    p = _split(t)
    assert "Kafka" in p["qualifications"] and "preferences" not in p


def test_guide_notice_header_ends_section_cj_style():
    # CJ ENM — '기타 안내사항'·'■ 지원 안내사항' 을 끊는 머리말로 몰라서 전형 절차·지원서 유의사항이
    # 우대사항·복지 칸에 붙었다(2026-10-20, 데이터 직군 묶음 판에서 보임)
    t = ("우대사항\n- Airflow 경험\n기타 안내사항\n- 상시채용\n- 이력서 제출 필수\n"
         "복지\n■ 지원 안내사항\n- 지원서 내용이 사실과 다르면 채용 취소")
    p = split_jd_sections(t)
    assert p["preferences"] == "- Airflow 경험"
    assert p["benefits"] == ""


def test_hiring_steps_header_ends_preferences_nhn_kcp_style():
    t = "자격 요건\n- Java 또는 Kotlin 기반 웹서비스 개발 경험\n우대 사항\n- OpenAPI 활용 경험\n영입 절차\nSTEP 01 서류전형\nSTEP 02 실무면접"
    p = _split(t)
    assert p["qualifications"] == "- Java 또는 Kotlin 기반 웹서비스 개발 경험"
    assert p["preferences"] == "- OpenAPI 활용 경험"                    # 영입 절차에서 끊긴다


def test_image_model_text_is_used_only_when_its_hangul_matches_tesseract():
    tess = "자격 요건 Java 또는 01100 기반 웹서비스 개발 경험 Git SHH 관리 시스템을 활용한 we 경험"
    good = "자격 요건\n- Java 또는 Kotlin 기반 웹서비스 개발 경험\n- Git 등 버전 관리 시스템을 활용한 협업 경험"
    made_up = "주요 업무\n- 결제 플랫폼 아키텍처 총괄 및 신규 사업 기획 리드\n- 해외 지사 인력 채용 담당"
    assert pick_ocr(good, tess) == good                                  # 한글이 겹친다 — 영어 낱말은 그림 모델을 믿는다
    assert pick_ocr(made_up, tess) == tess                               # 그림에 없는 글 — tesseract 로 돌아간다
    assert pick_ocr(None, tess) == tess                                  # 모델이 꺼져 있다
    assert pick_ocr("Apply now", "Apply") == "Apply now"                 # 한글이 거의 없는 조각은 견줄 게 없다
