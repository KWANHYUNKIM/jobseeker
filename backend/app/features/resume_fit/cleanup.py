"""하루 한 번 — 1년(D-20) 지난 맞는 회사 목록(노출 기록)과 그 카드 줄을 지운다. 찍는 것은 지운 목록 수뿐이다.

    python -m app.features.resume_fit.cleanup
"""
from __future__ import annotations

from app.features.resume_fit import service


def main() -> int:
    n = service.cleanup()
    print(f"[fit-cleanup] deleted_lists={n} days={service.RETENTION_DAYS}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
