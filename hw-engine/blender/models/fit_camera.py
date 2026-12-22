"""공식 사진과 같은 카메라 각도 찾기 — 방위각·높이각 후보를 작게 렌더해 실루엣이 가장 많이 겹치는 방향(README 7절).

    python hw-engine/blender/models/fit_camera.py <제품 스크립트.py> <뷰 이름> <공식 사진> [--start x,y,z] [--span 40] [--steps 2]

시작 방향 둘레를 넓게 한 번, 가장 좋은 곳 둘레를 좁게 한 번(steps 번) 훑는다. 결과 방향을 그 제품 스크립트의 CAM 표에 적는다.
렌더는 320×180·표본 8 — 실루엣만 보면 되므로 몇 초씩이다.
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score  # noqa: E402

BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"


def sph(d):
    x, y, z = d
    r = math.sqrt(x * x + y * y + z * z)
    return math.degrees(math.atan2(x, -y)), math.degrees(math.asin(z / r))


def vec(az, el):
    a, e = math.radians(az), math.radians(el)
    return (math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))


def iou_for(script: Path, view: str, photo: str, d, tmp: Path) -> float:
    """맞추는 기준 = 실루엣 IoU + 0.5 × 윤곽 상관. 실루엣만 보면 상자 같은 물체는 앞·옆 어느 쪽에서 봐도 비슷해
    엉뚱한 해를 골랐다(AG400 p1, DAVEN p2) — 안쪽 구조의 자리까지 보면 구별된다"""
    cmd = [BLENDER, "-b", "-P", str(script), "--", "--out", str(tmp), "--views", view, "--samples", "12",
           "--camdir", ",".join(f"{v:.4f}" for v in d), "--res", "480,270"]
    subprocess.run(cmd, capture_output=True, timeout=600)
    s = score.pair_score(photo, str(tmp / f"{view}.png"))
    return s["iou"] + 0.5 * s["edge_corr"]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("view")
    ap.add_argument("photo")
    ap.add_argument("--start", required=True, help="지금 CAM 표의 방향 x,y,z")
    ap.add_argument("--span", type=float, default=40)
    ap.add_argument("--steps", type=int, default=2)
    a = ap.parse_args(argv)
    az0, el0 = sph(tuple(float(v) for v in a.start.split(",")))
    tmp = Path(tempfile.mkdtemp(prefix="fitcam_"))
    best = (iou_for(Path(a.script), a.view, a.photo, vec(az0, el0), tmp), az0, el0)
    print(f"[fit] 시작 az {az0:.1f} el {el0:.1f} 기준(IoU+0.5·윤곽) {best[0]:.3f}")
    span = a.span
    for _ in range(a.steps):
        _, az_c, el_c = best
        for daz in (-span, -span / 2, 0, span / 2, span):
            for de in (-span / 2, 0, span / 2):
                if daz == 0 and de == 0:
                    continue
                az, el = az_c + daz, max(-89, min(89, el_c + de))
                v = iou_for(Path(a.script), a.view, a.photo, vec(az, el), tmp)
                if v > best[0]:
                    best = (v, az, el)
        print(f"[fit] 폭 {span:.0f}° → az {best[1]:.1f} el {best[2]:.1f} IoU {best[0]:.3f}")
        span /= 3
    d = vec(best[1], best[2])
    print(f"[fit] 결과 방향 ({d[0]:.3f}, {d[1]:.3f}, {d[2]:.3f}) IoU {best[0]:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
