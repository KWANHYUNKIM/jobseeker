# AI 검사 관리 모듈

웹 API와 분리된 내부 집계용 스택이다. 보고서를 생성하는 동안 기존 분석 요청이나 지원 기록을 변경하지 않는다.

## Windows에서 실행

기존 jobseeker-db 컨테이너가 실행 중인 환경에서 이 폴더의 start.cmd를 실행한다. 연결된 Docker 네트워크가 여러 개면 LAB_DB_NETWORK를 명시한다. 기존 DB가 기본 설정과 다른 경우 POSTGRES_PASSWORD를 실행 환경에 설정한다. 운영 시에는 DB 읽기 전용 계정을 별도로 구성한다. 브로커는 내부망 전용 단일 노드이며 호스트에 포트를 공개하지 않는다.

- 시작과 상태 확인은 start.cmd에서 수행한다.
- 상태는 docker compose -f compose.yaml ps 명령으로 확인한다.
- 로그는 docker compose -f compose.yaml logs --tail 50 collector report 명령으로 조회한다.
- 중지는 docker compose -f compose.yaml down 명령을 사용한다. 기존 PostgreSQL과 웹 서비스는 이 프로젝트에 속하지 않는다.
- 보고서는 backend/var/ai-check-lab/index.html에 저장한다. 파일을 새로고침하고 집계 시각을 확인한다. 외부 공개 디렉터리에 넣지 않는다.
- 브로커 없이 SQL만 점검할 때 backend에서 python -m ai_check_lab.worker preview 명령을 실행한다. 출력은 별도 preview/index.html이다.

## 규칙 변경

metrics.sql에서 동의, 기간, 지표별 분모와 지원 연결 조건을 관리한다. 계약 변경 시 contract.py와 report.py를 같이 검토한다. 호환되지 않는 변경은 별도 토픽과 소비자 그룹으로 분리한다. 기존 DB 마이그레이션은 필요하지 않다.

수집기는 5분마다 30일 전체를 다시 계산한다. Kafka에는 집계 시각, 스키마, 규칙 버전별 건수만 넣는다. 소비자는 이전 시각을 무시하고 새 보고서를 파일 교체로 반영한 뒤 오프셋을 커밋한다. 잘못된 메시지는 오프셋만 오류 로그에 기록하고 건너뛴다. 저장 실패 시 커밋하지 않는다. 단일 파티션, 단일 보고서 작성자를 가정한다.

동의 철회는 다음 집계에 반영한다. 이전 집계는 Kafka에 약 하루 동안 남을 수 있으며, 정지 중에는 HTML이 갱신되지 않는다. 작은 표본도 포함하므로 내부에서만 사용한다. 과거 지원의 제출 버전을 정확히 추적하지 못하므로 지원 건수는 연관 관찰용이다.

테스트는 backend에서 python -m pytest tests/test_ai_check_lab.py 명령으로 실행한다. DB 테스트는 기존 테이블의 모양을 복사한 임시 테이블만 사용한다.
