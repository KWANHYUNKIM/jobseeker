"""이력서 첨삭 재료 — 첨삭 영상의 전→후 짝 거르기(clinic_pairs)와 공개 이력서 수집(resumes)의 규칙을 고정한다."""
from __future__ import annotations

from resume_clinic import clinic_pairs, resumes

VTT = """WEBVTT
Kind: captions
Language: ko

00:00:00.160 --> 00:00:02.830 align:start position:0%

저는<00:00:00.599><c> 지금까지</c>
00:00:02.830 --> 00:00:02.840 align:start position:0%
저는 지금까지 수백 개의 이력서를
 00:00:02.840 --> 00:00:05.030 align:start position:0%
저는 지금까지 수백 개의 이력서를
봤습니다
"""


def test_vtt_keeps_each_caption_line_once(tmp_path):
    p = tmp_path / "a.ko.vtt"
    p.write_text(VTT, "utf-8")
    assert clinic_pairs.vtt_text(p) == "저는 지금까지 수백 개의 이력서를 봤습니다"      # 단어 시각 태그 줄·겹친 줄 없이


def test_expert_pair_must_be_a_resume_sentence_not_speech_or_typo_fix():
    before = "더 나은 사용자 경험을 위해 깊이 고민하며 매일 성장하는 프론트엔드 개발자입니다."
    after = "비즈니스 지표를 개선하고 사용자 경험의 기술적 병목을 해결하는 2년 6개월차 프론트엔드 엔지니어입니다."
    assert clinic_pairs.usable(before, after)
    assert not clinic_pairs.usable("게시판 기능을 담당했습니다", "목록을 불러오는 속도가 점점 느려졌대요")      # 화자의 말
    assert not clinic_pairs.usable("순수 UIUX 개손 효과로 18% 상승을 실측했습니다",
                                   "순수 UIUX 개선 효과로 18% 상승을 실측했습니다")                  # 자막 오타 고침
    assert clinic_pairs.grounded("사용자 조회 API를 개발했습니다", "그래서 사용자 조회 API 를 개발했습니다 라고 쓰면")
    assert not clinic_pairs.grounded("주문 서버를 Kafka 로 바꿨습니다", "사용자 조회 API를 개발했습니다")   # 자막에 없는 문장


def test_level_guess_and_inbox_path():
    assert resumes._level("컴퓨터공학과 재학 중이며 졸업 예정입니다") == "신입"
    assert resumes._level("백엔드 개발 경력 7년 차입니다") == "시니어"
    assert resumes._level("2년 경력 백엔드 개발자") == "주니어"
    path = resumes.target("https://github.com/a/b/blob/main/resume.md", "AI/ML")
    assert path.parent.name == "AI_ML" and path.parent.parent == resumes.INBOX                   # '/' 는 폴더 이름에 못 쓴다
