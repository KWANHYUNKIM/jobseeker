"""서류 첨삭 자체 모델 — 학습 데이터 만들기 · 학습 · 평가. 운영 코드(resume_review)를 그대로 불러 쓴다.

    python -m llm_train.gen_resumes 200        # 지어낸 이력서(결함을 심은 것) → var/llm_train/resumes.jsonl
    python -m llm_train.make_sft               # 검증을 통과한 답만 → var/llm_train/sft.jsonl

학습(train.py)은 저장소 밖의 학습용 환경(torch · peft)에서 돈다. 회원 글은 쓰지 않는다.
"""
