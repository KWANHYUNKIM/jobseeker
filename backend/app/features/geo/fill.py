"""전국 모집중 공고의 지도 주소를 미리 좌표로 — `python -m app.features.geo.fill`.

평소에는 지도 API 가 처음 보는 주소를 뒤에서 채우지만, 처음 한 번(또는 크롤 뒤)에 돌려 두면 누구도 기다리지 않는다.
이미 있는 주소는 건너뛰므로 여러 번 돌려도 된다.
"""
from __future__ import annotations

from app.db.session import fetch_all
from app.features.geo.service import fill, key
from app.features.jobs.schemas import JobsQuery
from app.features.jobs.service import _map_points

BATCH = 100


def main() -> None:
    q = JobsQuery(site=[], career=[], stack=[], role=[], region=[], district=[], size=[], q="", semantic=False,
                  closed="hide", unverified="show", page=1, limit=20)
    addrs = {key(c["addr"]) for c in _map_points(q)["companies"] if c["addr"]}
    have = {r["address"] for r in fetch_all("SELECT address FROM geo_point WHERE address = ANY(%s)", (list(addrs),))}
    todo = sorted(addrs - have)
    print(f"[geo] 지도 주소 {len(addrs)}곳 — 새로 물을 곳 {len(todo)}", flush=True)
    done = 0
    for i in range(0, len(todo), BATCH):
        done += fill(todo[i:i + BATCH])
        print(f"[geo] {min(i + BATCH, len(todo))}/{len(todo)} 물음 · {done}곳 저장", flush=True)


if __name__ == "__main__":
    main()
