"""ASUS TUF GAMING B650M-PLUS 계열(mATX 244 × 244 mm) — 큰 VRM·M.2 방열판이 판 절반을 덮는 배치(README 9절).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/asus_tuf_b650m.py -- \\
        --out catch_capture/var/handmade/asus-tuf-b650m [--views p1,p2,p3] [--samples 96] [--glb] [--publish]

계열: TUF GAMING B650M-PLUS · B650M-PLUS WIFI(같은 판). 공식 갤러리(asus.com tuf-gaming-b650m-plus 제품 페이지) 01 정면 정사진에
10 mm 격자를 겹쳐 배치를 읽었다(x = 뒤 I/O 끝에서, d = 위 모서리에서). 좌표·원점 규약은 asus_tuf_b850m.py 와 같다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

W = H = 244.0


def part(name, x0, x1, d0, d1, h, m, y0=0.0, bevel=0.0):
    return cube(name, x0, x1, y0 - h, y0, H - d1, H - d0, m, bevel=bevel)


M = {
    "pcb": mat("pcb", (0.016, 0.017, 0.018), 0.1, 0.55),
    "sink": mat("sink", (0.035, 0.036, 0.038), 0.75, 0.4),
    "groove": mat("groove", (0.010, 0.010, 0.011), 0.4, 0.6),
    "slot": mat("slot", (0.012, 0.012, 0.013), 0.0, 0.5),
    "slotgrey": mat("slotgrey", (0.20, 0.21, 0.22), 0.0, 0.5),
    "steel": mat("steel", (0.62, 0.63, 0.64), 1.0, 0.28),
    "socket": mat("socket", (0.78, 0.79, 0.81), 0.35, 0.3),
    "ihs": mat("ihs", (0.045, 0.045, 0.048), 0.2, 0.65),
    "text": mat("text", (0.85, 0.86, 0.87), 0.2, 0.4),
    "yellow": mat("yellow", (0.75, 0.48, 0.07), 0.2, 0.4),
    "white": mat("white", (0.80, 0.80, 0.80), 0.0, 0.5),
}
UP = (90, -90, 0)

pcb = cube("pcb", 0, W, 0, 1.6, 0, H, M["pcb"])
for (x, d) in ((40, 7.6), (167, 7.6), (237, 7.6), (17, 165), (237, 165), (17, 209), (237, 209)):
    cut(pcb, cyl(f"hole{x}-{d}", x, 0.8, H - d, 2.0, 4, None, verts=24))
    ring = cyl(f"holering{x}-{d}", x, -0.05, H - d, 4.2, 0.1, M["steel"], verts=32)
    cut(ring, cyl(f"holeringcut{x}-{d}", x, -0.05, H - d, 2.0, 1, None, verts=24))

# 01: I/O 덮개(큰 TUF 로고·세로 'TUF GAMING') + 가로 홈 VRM 방열판 + 위 세로 홈 방열판
part("io-cover", 0, 30, 0, 160, 40, M["sink"], bevel=1.2)
text("tuf-gaming", "TUF GAMING", 10, M["text"], (16, -40.1, H - 72), UP, extrude=0.2, bold=0.04)
part("b650-badge", 10, 20, 125, 146, 0.4, M["yellow"], y0=-40)
part("vrm-left", 30, 79, 0, 160, 32, M["sink"], bevel=1.0)
for k in range(9):
    part(f"vrm-left-groove{k}", 32, 77, 12 + k * 16, 14 + k * 16, 0.5, M["groove"], y0=-32)
part("vrm-top", 67, 180, 0, 35, 28, M["sink"], bevel=1.0)
for k in range(10):
    part(f"vrm-top-groove{k}", 72 + k * 11, 74 + k * 11, 3, 32, 0.5, M["groove"], y0=-28)
part("eps", 53, 77, 0, 8, 14, M["slot"], bevel=0.3)

# AM5 소켓
part("socket-base", 110, 158, 56, 127, 4, M["slot"])
fr = part("socket-frame", 108, 160, 55, 128, 6.5, M["socket"], bevel=0.6)
cut(fr, cube("socket-window", 113, 155, -10, 2, H - 120, H - 63, None))
part("socket-cover", 113, 155, 63, 120, 5.5, M["ihs"])
poly_tube("socket-lever", [(162, -7, H - 126), (162, -7, H - 66), (158, -12, H - 62)], 1.1, M["socket"])
for k, (x, d) in enumerate(((107, 44), (160, 44), (107, 135), (160, 135))):
    cyl(f"socket-screw{k}", x, -2.5, H - d, 3.0, 5, M["steel"], verts=24)
for k in range(6):
    part(f"hazard{k}", 168, 170, 58 + k * 10, 64 + k * 10, 0.2, M["yellow"])

# 메모리 4개 · 24핀
for i, xc in enumerate((186.0, 194.0, 204.0, 212.0)):
    part(f"dimm{i}", xc - 3.0, xc + 3.0, 16, 164, 6.5, M["slotgrey"] if i % 2 == 0 else M["slot"])
part("atx24", 236, 244, 48, 106, 13, M["slot"], bevel=0.3)

# M.2 방열판 둘 · PCIe x16(금속 보강) · x1
part("m2-top", 79, 180, 149, 165, 9, M["sink"], bevel=0.8)
for k in range(12):
    part(f"m2-top-rib{k}", 82 + k * 8, 86 + k * 8, 151, 163, 0.4, M["groove"], y0=-9)
part("pcie16", 50, 135, 180, 188, 11, M["steel"], bevel=0.3)
part("m2-low", 77, 180, 193, 212, 8, M["sink"], bevel=0.8)
text("mission", "MISSION", 4.2, M["text"], (100, -8.05, H - 203), (90, 0, 0), extrude=0.1, bold=0.03)
part("pcie-x1", 50, 135, 219, 226, 8, M["slot"])

# 칩셋 방열판(큰 흰 TUF 로고) · 주황 원 배지
part("chipset-sink", 178, 225, 175, 231, 10, M["sink"], bevel=1.0)
part("chipset-logo", 188, 214, 190, 214, 0.4, M["white"], y0=-10)
for k, (x0, x1) in enumerate(((176, 177), (226, 227))):
    part(f"chipset-edge{k}", x0, x1, 178, 228, 0.3, M["yellow"], y0=-0.1)
cyl("tuf-badge", 38.5, -2.5, H - 167, 9.0, 3, M["yellow"], verts=48)
text("model-print", "TUF GAMING B650M-PLUS", 4.5, M["text"], (172, -0.05, H - 95), UP, extrude=0.05)
for k in range(4):
    part(f"sata{k}", 236, 244, 175 + k * 9, 182 + k * 9, 6, M["slot"])

finish()
MODEL_IDS = ["asus-tuf-b650m-plus", "asus-tuf-b650m-plus-wifi"]
if "--glb" in args:
    export_glb(OUT / "model.glb")
if "--publish" in args:
    publish("mainboard", MODEL_IDS, "asus-tuf-b650m")

CAM = {
    "p1": ((0.0, -1.0, 0.0), 120, 0.62),
    "p2": ((-0.318, -0.935, -0.154), 85, 0.85),  # fit_camera.py 1.182
    "p3": ((0.249, -0.921, 0.301), 85, 0.85),  # fit_camera.py 1.095
}
EXPOSURE = {"p1": -0.8, "p2": -0.8, "p3": 0.8}  # 뷰별 노출 보정(스톱) — round.py
if VIEWS:
    setup_render()
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_)
