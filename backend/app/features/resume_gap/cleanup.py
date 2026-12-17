"""하루 한 번 — 1년 지난 빈칸 화면 기록(app_gap_event), 표시 없이 180일 안 본 목표, 90일 아무도 안 찾은 AI 초안을 지운다.
표시가 있는 목표는 회원이 지울 때까지 남는다.

    python -m app.features.resume_gap.cleanup

확인 쿼리(기대 0): SELECT count(*) FROM app_gap_event WHERE created_at < now() - interval '365 days';
"""
from __future__ import annotations

from app.features.resume_gap import service


def main() -> int:
    n = service.cleanup()
    print(f"[gap-cleanup] deleted_events={n['events']} deleted_targets={n['targets']} deleted_ideas={n.get('ideas', 0)} "
          f"days={service.RETENTION_DAYS}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
