"""ASUS TUF GAMING B760M-PLUS II(mATX 244 × 244 mm, LGA1700) — 좁은 검은 I/O 덮개 + 가로 홈 VRM 방열판(README 9절).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/asus_tuf_b760m.py -- \\
        --out catch_capture/var/handmade/asus-tuf-b760m [--views p1,p2,p3] [--samples 96] [--glb] [--publish]

공식 갤러리(asus.com tuf-gaming-b760m-plus-ii 제품 페이지) 01 정면 정사진에
10 mm 격자를 겹쳐 배치를 읽었다(x = 뒤 I/O 끝에서, d = 위 모서리에서). 좌표·원점 규약은 asus_tuf_b850m.py 와 같다.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

W = H = 244.0


def part(name, x0, x1, d0, d1, h, m, y0=0.0, bevel=0.0):
    return cube(name, x0, x1, y0 - h, y0, H - d1, H - d0, m, bevel=bevel)


M = {
    "pcb": mat("pcb", (0.016, 0.017, 0.018), 0.1, 0.55),
    "cover": mat("cover", (0.03, 0.031, 0.033), 0.8, 0.4),
    "sink": mat("sink", (0.035, 0.036, 0.038), 0.75, 0.4),
    "groove": mat("groove", (0.010, 0.010, 0.011), 0.4, 0.6),
    "slot": mat("slot", (0.012, 0.012, 0.013), 0.0, 0.5),
    "slotgrey": mat("slotgrey", (0.20, 0.21, 0.22), 0.0, 0.5),
    "steel": mat("steel", (0.62, 0.63, 0.64), 1.0, 0.28),
    "socket": mat("socket", (0.78, 0.79, 0.81), 0.35, 0.3),
    "lga": mat("lga", (0.30, 0.31, 0.32), 0.6, 0.45),
    "text": mat("text", (0.80, 0.81, 0.82), 0.2, 0.4),
    "yellow": mat("yellow", (0.75, 0.48, 0.07), 0.2, 0.4),
    "logo": mat("logo", (0.55, 0.56, 0.58), 0.8, 0.3),
    "choke": mat("choke", (0.04, 0.04, 0.045), 0.3, 0.5),
}
UP = (90, -90, 0)

pcb = cube("pcb", 0, W, 0, 1.6, 0, H, M["pcb"])
for (x, d) in ((40, 7.6), (167, 7.6), (237, 7.6), (17, 165), (237, 165), (17, 209), (237, 209)):
    cut(pcb, cyl(f"hole{x}-{d}", x, 0.8, H - d, 2.0, 4, None, verts=24))
    ring = cyl(f"holering{x}-{d}", x, -0.05, H - d, 4.2, 0.1, M["steel"], verts=32)
    cut(ring, cyl(f"holeringcut{x}-{d}", x, -0.05, H - d, 2.0, 1, None, verts=24))

# 01: 좁은 검은 I/O 덮개(TUF 로고·세로 'TUF GAMING'·노란 MISSION) · 가로 홈 VRM 방열판 · 위 세로 홈 방열판
part("io-cover", 0, 29, 0, 149, 40, M["cover"], bevel=1.2)
text("tuf-gaming", "TUF GAMING", 9, M["logo"], (15, -40.1, H - 85), UP, extrude=0.2, bold=0.05)
part("cover-logo", 5, 25, 38, 52, 0.4, M["logo"], y0=-40)
part("mission", 10, 18, 120, 149, 0.4, M["yellow"], y0=-40)
part("vrm-left", 29, 81, 9, 128, 30, M["sink"], bevel=1.0)
for k in range(9):
    part(f"vrm-left-groove{k}", 40, 79, 14 + k * 12.5, 15.4 + k * 12.5, 0.5, M["groove"], y0=-30)
part("vrm-top", 81, 169, 0, 30, 28, M["sink"], bevel=1.0)
for k in range(8):
    part(f"vrm-top-groove{k}", 86 + k * 11, 88 + k * 11, 3, 27, 0.5, M["groove"], y0=-28)
part("eps", 43, 81, 0, 9, 14, M["slot"], bevel=0.3)
for k in range(7):
    cube(f"choke-l{k}", 82, 88, -5, 0, H - (52 + k * 10), H - (44 + k * 10), M["choke"], bevel=0.4)
for k in range(6):
    cube(f"choke-t{k}", 102 + k * 10, 110 + k * 10, -5, 0, H - 40, H - 33, M["choke"], bevel=0.4)

# LGA1700 소켓 — 은색 고정틀 + 핀 판 + 흰 레버 고리
part("socket-base", 104, 156, 48, 117, 3, M["slot"])
fr = part("socket-frame", 102, 158, 46, 119, 6.0, M["socket"], bevel=0.6)
cut(fr, cube("socket-window", 108, 152, -10, 2, H - 112, H - 53, None))
part("socket-lga", 108, 152, 53, 112, 2.0, M["lga"])
poly_tube("socket-lever", [(156, -6, H - 120), (156, -6, H - 130), (146, -6, H - 132)], 1.2, M["text"])

# 메모리 4개 · 24핀
for i, xc in enumerate((183.0, 193.0, 200.0, 210.0)):
    part(f"dimm{i}", xc - 3.0, xc + 3.0, 8, 152, 6.5, M["slot"])
    part(f"dimm-latch{i}", xc - 3.0, xc + 3.0, 83, 85, 7.0, M["slotgrey"])
part("atx24", 232, 241, 55, 100, 13, M["slot"], bevel=0.3)

# M.2 방열판(위) · PCIe x16(금속 보강) · 아래 큰 방열판 · 칩셋 방열판(은색 TUF 로고)
part("m2-top", 41, 140, 130, 149, 9, M["sink"], bevel=0.8)
part("pcie16", 46, 134, 157, 166, 11, M["steel"], bevel=0.3)
for k in range(3):
    part(f"pcie-x1-{k}", 46, 82, 190 + k * 14, 196 + k * 14, 8, M["slot"])
part("chipset-sink", 180, 215, 172, 218, 9, M["sink"], bevel=1.0)
part("chipset-logo", 186, 209, 180, 198, 0.4, M["logo"], y0=-9)
part("edge-yellow", 0, 2, 158, 244, 0.3, M["yellow"], y0=-0.1)
text("asus-print", "ASUS", 6, M["text"], (112, -0.05, H - 225), (90, 0, 0), extrude=0.05, bold=0.03)

# 은색 번개 배지(톱니 테)
cyl("badge", 30, -2.0, H - 190, 10.5, 3.0, M["slot"], verts=48)
ring_ = cyl("badge-ring", 30, -3.6, H - 190, 10.5, 0.4, M["socket"], verts=48)
cut(ring_, cyl("badge-ringcut", 30, -3.6, H - 190, 9.0, 2, None, verts=48))
poly_tube("badge-bolt", [(32, -3.7, H - 184), (28, -3.7, H - 190), (32, -3.7, H - 190), (28, -3.7, H - 196)], 0.9, M["text"])
text("model-print", "TUF GAMING B760M-PLUS II", 4.5, M["text"], (166, -0.05, H - 85), UP, extrude=0.05)
for k in range(4):
    part(f"sata{k}", 200 + k * 11, 210 + k * 11, 234, 244, 6, M["slot"])

finish()
MODEL_IDS = ["asus-tuf-b760m-plus-ii"]
if "--glb" in args:
    export_glb(OUT / "model.glb")
if "--publish" in args:
    publish("mainboard", MODEL_IDS, "asus-tuf-b760m")

CAM = {
    "p1": ((0.0, -1.0, 0.0), 120, 0.62),
    "p2": ((-0.660, -0.751, -0.033), 85, 0.85),  # fit_camera.py 1.200
    "p3": ((0.199, -0.917, 0.347), 85, 0.85),  # fit_camera.py 1.079
}
EXPOSURE = {}
if VIEWS:
    setup_render()
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_)
