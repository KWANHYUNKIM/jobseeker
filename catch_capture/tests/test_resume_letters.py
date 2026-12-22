from resume_clinic.letters import collect, instructions


def test_collect_only_active_and_preserve_source():
    job = dict(site="test", pid="17", title="웹 개발자", status="active", company="기업",
               full_jd="자기소개서 제출\n지원 동기와 기여할 부분을 작성해 주세요.")
    rows = collect([job, job, dict(job, pid="18", status="closed")])["jobs"]
    assert len(rows) == 1 and rows[0]["id"] == "test-17"
    assert rows[0]["hints"] == ["지원 동기와 기여할 부분을 작성해 주세요."]
    assert "full_jd" not in rows[0]


def test_no_fabricated_questions_or_contacts():
    assert instructions("이력서 및 자기소개서 제출") == []
    assert instructions("지원 동기를 작성 후 test@example.com으로 제출하세요.") == []
    assert instructions("면접에서 지원동기를 설명해 주세요.") == []
