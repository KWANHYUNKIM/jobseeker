"""지원 도우미 — 칸 고르기(브라우저 없음)와 어댑터 한 바퀴(로컬 가짜 지원서 + 헤드리스 Chromium, 실제 사이트에 내지 않는다)."""
from __future__ import annotations

import functools
import http.server
import os
import threading

import pytest

from apply_agent import form, sites

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
PROFILE = {"first_name": "길동", "last_name": "홍", "full_name": "홍길동", "email": "me@example.com", "phone": "010-0000-0000",
           "github": "https://github.com/me", "linkedin": "https://linkedin.com/in/me"}


def F(label, kind="text", required=False, options=()):                # noqa: N802
    return form.Field(label=label, kind=kind, required=required, options=list(options))


def test_decide_profile_files_and_questions():
    fields = [F("First Name *", required=True), F("Email *", "email", True), F("Resume/CV *", "file", True),
              F("Cover Letter", "file"), F("Are you legally authorized to work in Korea? *", "select", True, ["Yes", "No"]),
              F("Gender", "select", False, ["Male", "Female"]), F("How did you hear about us? *", required=True), F("Phone", "tel")]
    p = form.decide(fields, PROFILE, {}, "C:/r.pdf")
    assert [(f.label, v) for f, v in p.fills] == [("First Name *", "길동"), ("Email *", "me@example.com"), ("Phone", "010-0000-0000")]
    assert [f.label for f, _ in p.files] == ["Resume/CV *"]
    assert [q["label"] for q in p.questions] == ["Are you legally authorized to work in Korea?", "How did you hear about us?"]


def test_decide_uses_saved_answers_even_for_legal_questions():
    answers = {form.q_key("Are you legally authorized to work in Korea?"): "Yes", form.q_key("How did you hear about us?"): "devgonggo"}
    p = form.decide([F("Are you legally authorized to work in Korea? *", "select", True, ["Yes", "No"]),
                     F("How did you hear about us? *", required=True)], PROFILE, answers, None)
    assert [v for _, v in p.fills] == ["Yes", "devgonggo"] and p.questions == []


def test_decide_missing_resume_file_is_a_question():
    p = form.decide([F("Resume *", "file", True)], PROFILE, {}, None)
    assert p.questions[0]["kind"] == "file"


def test_q_key_matches_backend_rule():
    assert form.q_key("Phone *") == form.q_key(" phone") == "phone"


class _Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):                                   # noqa: ANN001, ANN201
        p = super().translate_path(path)
        return p if os.path.exists(p) or not os.path.exists(p + ".html") else p + ".html"

    def log_message(self, *a):                                        # noqa: ANN002
        pass


@pytest.fixture(scope="module")
def base():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Handler, directory=FIX))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    pw_mod = pytest.importorskip("playwright.sync_api")
    pw = pw_mod.sync_playwright().start()
    b = pw.chromium.launch(headless=True)
    yield b
    b.close()
    pw.stop()


@pytest.fixture
def page(browser):
    ctx = browser.new_context()
    yield ctx.new_page()
    ctx.close()


@pytest.fixture
def resume(tmp_path):
    p = tmp_path / "resume.pdf"
    p.write_bytes(b"%PDF-1.4\n%test\n")
    return str(p)


def _ctx(tmp_path, resume, answers=None, **kw):
    return sites.Ctx(profile=PROFILE, answers=answers or {}, resume_pdf=resume, wait_human_s=0, receipts_dir=str(tmp_path), **kw)


def test_greenhouse_asks_then_submits(base, page, tmp_path, resume):
    job = {"id": 1, "url": f"{base}/greenhouse.html", "title": "Backend"}
    first = sites.greenhouse(page, job, _ctx(tmp_path, resume))
    assert first.status == "needs_answer"
    assert {q["key"] for q in first.question} == {form.q_key("Are you legally authorized to work in Korea?"),
                                                  form.q_key("How did you hear about us?")}
    answers = {q["key"]: a for q, a in zip(first.question, ["Yes", "devgonggo"])}
    done = sites.greenhouse(page, job, _ctx(tmp_path, resume, answers))
    assert done.status == "submitted", done
    assert "Thank you for applying" in done.receipt["confirm"] or "thanks" in done.receipt["url"]
    sent = page.inner_text("#echo")
    assert "first_name=%EA%B8%B8%EB%8F%99" in sent and "email=me%40example.com" in sent and "resume=resume.pdf" in sent
    assert "auth=Yes" in sent and os.path.exists(done.receipt["screenshot_local"])


def test_lever_full_name_and_submit(base, page, tmp_path, resume):
    done = sites.lever(page, {"id": 2, "url": f"{base}/lever", "title": "x"}, _ctx(tmp_path, resume))
    assert done.status == "submitted", done


def test_confirm_mode_fills_but_waits_for_person(base, page, tmp_path, resume):
    answers = {form.q_key("Are you legally authorized to work in Korea?"): "Yes", form.q_key("How did you hear about us?"): "x"}
    r = sites.greenhouse(page, {"id": 3, "url": f"{base}/greenhouse.html", "title": "x"},
                         _ctx(tmp_path, resume, answers, submit=False))
    assert r.status == "needs_human" and "제출" in r.error
    assert page.input_value("#email") == "me@example.com" and "thanks" not in page.url


def test_dry_run_never_submits(base, page, tmp_path, resume):
    answers = {form.q_key("Are you legally authorized to work in Korea?"): "Yes", form.q_key("How did you hear about us?"): "x"}
    r = sites.greenhouse(page, {"id": 4, "url": f"{base}/greenhouse.html", "title": "x"}, _ctx(tmp_path, resume, answers, dry_run=True))
    assert r.status == "dry_run" and "thanks" not in page.url


def test_login_wall_reports_at_once_without_waiting(base, page, tmp_path, resume):
    c = sites.Ctx(profile=PROFILE, answers={}, resume_pdf=resume, wait_human_s=600, receipts_dir=str(tmp_path))
    r = sites.saramin(page, {"id": 6, "url": f"{base}/login.html", "title": "x"}, c)
    assert r.status == "needs_human" and "로그인" in r.error


def test_captcha_stops_for_person(base, page, tmp_path, resume):
    r = sites.greenhouse(page, {"id": 5, "url": f"{base}/captcha.html", "title": "x"}, _ctx(tmp_path, resume))
    assert r.status == "needs_human" and "CAPTCHA" in r.error
