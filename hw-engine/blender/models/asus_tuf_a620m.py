"""ASUS TUF GAMING A620M-PLUS 계열(mATX 244 × 244 mm) — B850M 과 배치가 달라 따로 깎는다(README 9절).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/asus_tuf_a620m.py -- \\
        --out catch_capture/var/handmade/asus-tuf-a620m [--views p1,p2,p3] [--samples 96] [--glb] [--publish]

계열: TUF GAMING A620M-PLUS · A620M-PLUS WIFI(같은 판, WIFI 는 안테나 단자만 더 있다).
공식 갤러리(asus.com tuf-gaming-a620m-plus 제품 페이지 dlcdnwebimgs.asus.com/gain/…) 01 정면 정사진에 10 mm 격자를 겹쳐
배치를 읽었다(x = 뒤 I/O 끝에서, d = 위 모서리에서). B850M 과 달리 큰 I/O 덮개가 없고 방열판 두 개가 비스듬한 줄무늬다.

좌표·사이트 원점 규약은 asus_tuf_b850m.py 와 같다: X = 뒤(I/O) 끝 0 → 앞 244 · Z = 아래 모서리 0 → 위 244 · −Y = 부품 쪽.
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
    "stripe": mat("stripe", (0.012, 0.012, 0.013), 0.4, 0.5),
    "slot": mat("slot", (0.012, 0.012, 0.013), 0.0, 0.5),
    "slotgrey": mat("slotgrey", (0.20, 0.21, 0.22), 0.0, 0.5),
    "steel": mat("steel", (0.62, 0.63, 0.64), 1.0, 0.28),
    "socket": mat("socket", (0.78, 0.79, 0.81), 0.35, 0.3),
    "ihs": mat("ihs", (0.045, 0.045, 0.048), 0.2, 0.65),  # 01: 소켓 덮개는 어두운 망(0.10 은 밝게 떴다)
    "gold": mat("gold", (0.55, 0.42, 0.18), 1.0, 0.3),
    "text": mat("text", (0.85, 0.86, 0.87), 0.2, 0.4),
    "yellow": mat("yellow", (0.75, 0.48, 0.07), 0.2, 0.4),
    "choke": mat("choke", (0.05, 0.05, 0.055), 0.3, 0.5),
    "io": mat("io", (0.55, 0.56, 0.58), 1.0, 0.35),
}
UP = (90, -90, 0)

# PCB + 나사 구멍
pcb = cube("pcb", 0, W, 0, 1.6, 0, H, M["pcb"])
for (x, d) in ((40, 7.6), (167, 7.6), (237, 7.6), (17, 165), (237, 165), (17, 209), (237, 209)):
    cut(pcb, cyl(f"hole{x}-{d}", x, 0.8, H - d, 2.0, 4, None, verts=24))
    ring = cyl(f"holering{x}-{d}", x, -0.05, H - d, 4.2, 0.1, M["steel"], verts=32)  # 01: 나사 구멍 둘레 은색 고리(흰 점)
    cut(ring, cyl(f"holeringcut{x}-{d}", x, -0.05, H - d, 2.0, 1, None, verts=24))
for k, (x, d) in enumerate(((106, 33), (168, 33), (106, 116), (168, 116))):  # 소켓 둘레 나사
    cyl(f"socket-screw{k}", x, -2.5, H - d, 3.0, 5, M["steel"], verts=24)

# 뒤 I/O 단자 줄(덮개 없음 — 단자가 그대로 보인다)
for k, (d0, d1) in enumerate(((6, 20), (24, 40), (44, 60), (64, 82), (86, 104), (108, 124), (128, 140))):
    part(f"io{k}", -2, 9, d0, d1, 14, M["io"], bevel=0.3)
# 방열판 두 개 — 비스듬한 노란·검은 줄무늬(01)
part("vrm-left", 9, 32, 0, 130, 28, M["sink"], bevel=0.8)
part("vrm-left2", 48, 69, 13, 130, 24, M["sink"], bevel=0.8)
for k in range(4):
    poly_tube(f"stripe{k}", [(48, -24.2, H - (38 + k * 7)), (69, -24.2, H - (52 + k * 7))], 1.0, M["stripe"])
for k in range(3):
    poly_tube(f"ystripe{k}", [(12, -28.2, H - (30 + k * 6)), (20, -28.2, H - (38 + k * 6))], 1.0, M["yellow"])
text("tuf-gaming", "TUF GAMING", 7, M["text"], (25, -28.1, H - 95), UP, extrude=0.15, bold=0.04)
for k in range(10):  # 01: 방열판 옆 작은 네모 초크
    cube(f"choke{k}", 72, 78, -4, 0, H - (28 + k * 9.5), H - (22 + k * 9.5), M["choke"], bevel=0.3)
part("eps", 70, 87, 1, 11, 14, M["slot"], bevel=0.3)

# AM5 소켓
part("socket-base", 108, 166, 38, 111, 4, M["slot"])
fr = part("socket-frame", 106, 168, 37, 112, 6.5, M["socket"], bevel=0.6)
cut(fr, cube("socket-window", 112, 162, -10, 2, H - 104, H - 45, None))
part("socket-cover", 112, 162, 45, 104, 5.5, M["ihs"])
poly_tube("socket-lever", [(170, -7, H - 110), (170, -7, H - 48), (166, -12, H - 44)], 1.1, M["socket"])

# 메모리 4개 · 24핀
for i, xc in enumerate((194.5, 201.5, 210.5, 217.5)):
    part(f"dimm{i}", xc - 3.0, xc + 3.0, 4, 145, 6.5, M["slot"] if i % 2 == 0 else M["slotgrey"])
part("atx24", 236, 244, 45, 106, 13, M["slot"], bevel=0.3)

# PCIe x16 · 아래 슬롯 · M.2
part("pcie16", 42, 132, 158, 166, 11, M["steel"], bevel=0.3)  # 03: 금속 보강(은색)
part("pcie16-key", 44, 130, 161, 163, 0.4, M["gold"], y0=-11)
part("pcie-x1", 42, 75, 222, 230, 8, M["slot"])
part("m2-slot", 118, 128, 131, 150, 4, M["slot"])

# 칩셋 방열판(TUF 로고 판) · 번개 배지
part("chipset-sink", 178, 226, 168, 205, 9, M["sink"], bevel=0.8)
text("chipset-tuf", "TUF GAMING", 4.2, M["yellow"], (202, -9.05, H - 196), (90, 0, 0), extrude=0.1)
cyl("badge", 162, -2.5, H - 188, 9.0, 3, M["io"], verts=48)
cyl("badge-in", 162, -4.1, H - 188, 7.0, 0.4, M["slot"], verts=48)
text("model-print", "TUF GAMING A620M-PLUS", 4.5, M["text"], (98, -0.05, H - 182), (90, 0, 0), extrude=0.05)
text("asus-print", "ASUS", 6, M["text"], (82, -0.05, H - 192), (90, 0, 0), extrude=0.05, bold=0.03)
for k in range(4):
    part(f"sata{k}", 163 + k * 18, 178 + k * 18, 236, 244, 6, M["slot"])
for k in range(6):
    part(f"header{k}", 40 + k * 20, 52 + k * 20, 234, 241, 7, M["slot"])

finish()
MODEL_IDS = ["asus-tuf-a620m-plus", "asus-tuf-a620m-plus-wifi"]
if "--glb" in args:
    export_glb(OUT / "model.glb")
if "--publish" in args:
    publish("mainboard", MODEL_IDS, "asus-tuf-a620m")

CAM = {
    "p1": ((0.0, -1.0, 0.0), 120, 0.62),
    "p2": ((-0.403, -0.914, -0.047), 85, 0.85),  # fit_camera.py 1.170
    "p3": ((0.265, -0.913, -0.309), 85, 0.85),  # fit_camera.py 1.022
}
EXPOSURE = {"p1": 0.0, "p2": 0.0, "p3": 0.0}  # 뷰별 노출 보정(스톱) — round.py
if VIEWS:
    setup_render()
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_)
