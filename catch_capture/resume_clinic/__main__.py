"""이력서 첨삭 — 명령줄.

    python -m resume_clinic seed            # 사람이 고른 시드·정답셋 들이기(유튜브 영상 페이지를 천천히 다시 읽는다)
    python -m resume_clinic eval [--limit N] # 정답셋으로 시험 → 통과한 출처만 자동 공개
    python -m resume_clinic run [--source youtube|instagram]
    python -m resume_clinic edition [--year 2026] [--freeze]
    python -m resume_clinic publish [--force]
    python -m resume_clinic hold on|off      # 멈춤 스위치
    python -m resume_clinic experts          # 첨삭 자료 순환(자막 → 전문가 짝, 주 1회 공개 이력서) — 작업 스케줄러가 하루 한 번
"""
from __future__ import annotations

import argparse
import json

from . import edition, evaluate, publish, run, seed, store


def main() -> None:
    ap = argparse.ArgumentParser(prog="resume_clinic")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed")
    s.add_argument("--no-watch", action="store_true")
    e = sub.add_parser("eval")
    e.add_argument("--limit", type=int)
    r = sub.add_parser("run")
    r.add_argument("--source", choices=["youtube", "instagram"])
    ed = sub.add_parser("edition")
    ed.add_argument("--year", type=int, default=store.today().year)
    ed.add_argument("--freeze", action="store_true")
    p = sub.add_parser("publish")
    p.add_argument("--force", action="store_true")
    sub.add_parser("experts")
    h = sub.add_parser("hold")
    h.add_argument("state", choices=["on", "off"])
    a = ap.parse_args()

    if a.cmd == "seed":
        seed.run(refresh_watch=not a.no_watch)
    elif a.cmd == "eval":
        out = evaluate.run(a.limit)
        print(json.dumps(out["sources"], ensure_ascii=False, indent=1))
    elif a.cmd == "run":
        run.once((a.source,) if a.source else ("youtube", "instagram"))
    elif a.cmd == "edition":
        if a.freeze:
            edition.freeze(a.year)
        ed = edition.build(a.year)
        print({g: len(v) for g, v in ed["groups"].items()})
    elif a.cmd == "publish":
        print(publish.write(force=a.force))
    elif a.cmd == "experts":
        print(json.dumps(run.experts(), ensure_ascii=False))
    elif a.cmd == "hold":
        store.DIR.mkdir(parents=True, exist_ok=True)
        if a.state == "on":
            store.HOLD.write_text(store.now())
        else:
            store.HOLD.unlink(missing_ok=True)
        print("HOLD", a.state)


if __name__ == "__main__":
    main()
