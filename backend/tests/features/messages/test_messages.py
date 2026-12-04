"""메시지함 — 붙여넣기 판단(DB 없이)."""
import pytest

from app.core.exceptions import BadRequest
from app.features.messages import service


def test_guess_sender():
    assert service.guess_sender("[당근알바] 사장님이 채팅을 보냈어요") == "당근"
    assert service.guess_sender("알바몬 이력서 열람 알림") == "알바몬"
    assert service.guess_sender("[Web발신]\n내일 면접 가능하세요?") == "문자"
    assert service.guess_sender("안녕하세요 010-1234-5678 로 연락 주세요") == "문자"
    assert service.guess_sender("그냥 글") is None


def test_title_of_skips_web_balsin_and_trims():
    assert service.title_of("[Web발신]\n내일 2시에 면접 보러 오실 수 있나요?") == "내일 2시에 면접 보러 오실 수 있나요?"
    assert service.title_of("가" * 70).endswith("…") and len(service.title_of("가" * 70)) == 61


def test_paste_rejects_empty_and_long(monkeypatch):
    with pytest.raises(BadRequest):
        service.paste(1, "   ", None, None, None)
    with pytest.raises(BadRequest):
        service.paste(1, "가" * (service.MAX_BODY + 1), None, None, None)


def test_paste_guesses_sender_and_checks_owner(monkeypatch):
    saved = {}
    monkeypatch.setattr(service.repository, "owns_application", lambda u, a: a == 7)
    monkeypatch.setattr(service.repository, "insert", lambda u, **kw: saved.update(kw))
    monkeypatch.setattr(service.repository, "my_applications", lambda u: [])
    monkeypatch.setattr(service, "_alba_posts", lambda: [])
    monkeypatch.setattr(service, "inbox", lambda u: {"ok": True})
    service.paste(1, "[당근] 내일 출근 가능하세요?", None, 7, None)
    assert saved["sender"] == "당근" and saved["application_id"] == 7 and saved["source"] == "paste"
    from app.core.exceptions import NotFound
    with pytest.raises(NotFound):
        service.paste(1, "남의 지원", None, 8, None)


def test_title_of_drops_links_and_tags():
    assert service.title_of("[당근알바] 사장님: 내일 2시 가능하세요? https://jobs.daangn.com/x") == "사장님: 내일 2시 가능하세요?"
    assert service.title_of("https://a.b/c") == "받은 연락"
