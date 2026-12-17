"""하루 한 번 도는 청소 — 24시간 넘게 끝나지 않은 점검 줄을 failed/expired 로 닫는다(횟수는 돌려받는다).

    python -m app.features.resume_review.cleanup

줄은 지우지 않는다(점검 기록이기도 하다). 본문을 읽지 않고, 찍는 것은 닫은 줄 수뿐이다.
"""
from __future__ import annotations

from app.core import config
from app.features.resume_review import repository as repo


def main() -> int:
    conn = repo.worker_connect(config.settings.dsn)
    try:
        n = repo.expire_stuck(conn)
    finally:
        conn.close()
    print(f"[review-cleanup] expired={n}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
