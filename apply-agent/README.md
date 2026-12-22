# 내 PC 지원 도우미 (apply-agent)

홈 › ⑤ 자동 지원의 대기열을 받아, 도우미 전용 Chrome 창으로 지원서를 채우고 제출합니다.
서버에는 결과와 채운 칸 이름만 올라가고, 연락처·이력서 PDF·사이트 비밀번호는 이 PC의 `config.json`과 도우미 Chrome 프로필에만 있습니다.

## 처음 한 번

1. 홈 › ⑤ 자동 지원 › **도우미 연결**에서 토큰을 받습니다(한 번만 보입니다).
2. `config.example.json`을 `config.json`으로 복사해 `token`, `resume_pdf`(이력서 PDF 경로), `profile`(이름·이메일·전화·링크)을 채웁니다.
3. 계정이 필요한 곳(사람인·잡코리아·Gmail·원티드)은 도우미 창에 한 번 로그인해 둡니다.

```
cd jobseeker\apply-agent
..\catch_capture\.venv\Scripts\python.exe -m apply_agent login saramin
```

## 실행

```
..\catch_capture\.venv\Scripts\python.exe -m apply_agent once --dry-run   # 채우기까지만(제출 안 함) — 처음 써 볼 때
..\catch_capture\.venv\Scripts\python.exe -m apply_agent run              # 계속 돌면서 대기열을 처리
```

## 멈추는 때

- **처음 보는 필수 문항**(희망 연봉·근로 자격·비자 등): 제출하지 않고 ⑤의 대기열에 '확인 대기'로 올립니다. 답하면 저장해 다음 회사에도 씁니다.
- **CAPTCHA·로그인**: 도우미 창을 열어 둔 채 '사람 필요'로 올립니다. 창에서 풀고 제출하면 10분 안에는 자동으로 '제출 완료'가 됩니다.
- **채워만 두기**를 고른 공고와 회사 자체 포털: 채운 뒤 회원이 제출 버튼을 누를 때까지 기다립니다.

원티드는 약관이 봇 로그인·매크로를 금지해 기본으로 꺼져 있습니다(켜면 계정 정지 위험).

## 시험

```
..\catch_capture\.venv\Scripts\python.exe -m pytest tests -q
```

로컬 가짜 지원서(tests/fixtures)로 채우기·제출·CAPTCHA 멈춤·dry-run 을 확인합니다. 실제 사이트에는 내지 않습니다.
