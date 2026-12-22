"""ASUS TUF GAMING B850M 계열(mATX 244 × 244 mm) — 손으로 깎은 정밀 모델(README 순서).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/asus_tuf_b850m.py -- \\
        --out catch_capture/var/handmade/asus-tuf-b850m [--white] [--views p1,p2,p3] [--samples 96] [--glb] [--publish]

계열: TUF GAMING B850M-PLUS WIFI7 · B850M-PLUS II(같은 판) · B850M-PLUS WIFI7 W(--white, 방열판이 흰색).
공식 갤러리(asus.com 제품 페이지 dlcdnwebimgs.asus.com/gain/…) 01 정면 정사진 · 02 왼쪽 3/4 · 03 오른쪽 3/4 를 보고 읽은 숫자.
배치는 정면 정사진에 10 mm 격자를 겹쳐 읽었다(x = 뒤 I/O 끝에서, d = 위 모서리에서). 사진은 입히지 않는다.

좌표(mm, 블렌더 Z 위): X = 뒤(I/O) 끝 0 → 앞 244 · Z = 아래 모서리 0 → 위 244 · Y = 부품 쪽이 −Y(PCB 앞면 0).
사이트 원점 규약(README 5절)도 같다.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

W = H = 244.0
WHITE = "--white" in args
# --b650em: TUF GAMING B650EM-E WIFI — 배치가 같고(공식 정면에 10 mm 격자를 격쳐 대조) 배지·M.2 판 글자·인쇄 글자만 다르다
EM = "--b650em" in args


def zb(d0, d1):
    """위 모서리에서 잰 d 를 블렌더 Z 로"""
    return H - d1, H - d0


def part(name, x0, x1, d0, d1, h, m, y0=0.0, bevel=0.0):
    z0, z1 = zb(d0, d1)
    return cube(name, x0, x1, y0 - h, y0, z0, z1, m, bevel=bevel)


sink_col = (0.62, 0.63, 0.64) if WHITE else (0.035, 0.036, 0.038)
M = {
    "pcb": mat("pcb", (0.016, 0.017, 0.018), 0.1, 0.55),
    "sink": mat("sink", sink_col, 0.75, 0.4),
    "sinkdark": mat("sinkdark", (0.018, 0.018, 0.019), 0.6, 0.45),
    "cover": mat("cover", (0.62, 0.63, 0.64) if WHITE else (0.075, 0.076, 0.079), 0.8, 0.38),  # 어두운 헤어라인(색 차이 2차 0.10 → 2.4, 3차 0.045 → 9.1 어두움)
    "slot": mat("slot", (0.012, 0.012, 0.013), 0.0, 0.5),
    "slotgrey": mat("slotgrey", (0.20, 0.21, 0.22), 0.0, 0.5),
    "steel": mat("steel", (0.62, 0.63, 0.64), 1.0, 0.28),
    "gold": mat("gold", (0.55, 0.42, 0.18), 1.0, 0.3),
    "text": mat("text", (0.85, 0.86, 0.87), 0.2, 0.4),
    "yellow": mat("yellow", (0.75, 0.48, 0.07), 0.2, 0.4),
    "choke": mat("choke", (0.05, 0.05, 0.055), 0.3, 0.5),
    "cap": mat("cap", (0.55, 0.56, 0.58), 1.0, 0.3),
    "socket": mat("socket", (0.78, 0.79, 0.81), 0.35, 0.3),  # 밝은 은색 — 금속 1 은 어두운 스튜디오에서 검게 보였다(p3 비교)
    "ihs": mat("ihs", (0.10, 0.10, 0.105), 0.3, 0.6),  # 소켓 덮개는 어두운 회색 망 — 금속 1 은 큰 조명판을 비춰 하얗게 떴다(2·3차)
    "battery": mat("battery", (0.70, 0.71, 0.73), 1.0, 0.25),
}

# ── PCB + 나사 구멍(규격 자리) ─────────────────────────────────────────
pcb = cube("pcb", 0, W, 0, 1.6, 0, H, M["pcb"])
for (x, d) in ((40, 7.6), (167, 7.6), (237, 7.6), (17, 165), (237, 165), (17, 209), (237, 209)):
    zc = H - d
    cut(pcb, cyl(f"hole{x}-{d}", x, 0.8, zc, 2.0, 4, None, verts=24))
    ring = cyl(f"holering{x}-{d}", x, -0.05, zc, 3.6, 0.1, M["gold"], verts=32)

# ── 뒤 I/O 덮개 — 큰 판에 세로 'TUF GAMING', 옆에 세로 핀 VRM 방열판(01·02) ─────────
part("io-cover", 0, 51, 0, 150, 38, M["cover"], bevel=1.2)
part("io-cover-top", 0, 51, 0, 28, 46, M["cover"], bevel=1.5)  # 위쪽(로고 자리)은 앞으로 더 튀어나온다(03)
part("io-cover-bevel", 2, 49, 150, 152, 30, M["cover"], bevel=0.8)
# 글자는 아래에서 위로 읽힌다 — X 90° 로 세워 앞(−Y)을 보게 한 뒤 Y −90° 로 글자 줄을 위(+Z)로(1차: (90, 0, 90) 은 옆면을 봤다)
UP = (90, -90, 0)
text("tuf-gaming", "TUF GAMING", 16, M["text"], (26, -38.1, H - 98), UP, extrude=0.25, bold=0.045)
# 뒤 I/O 단자 줄 — 덮개 아래 보드 뒤 가장자리(02·05·09): USB·LAN·안테나·HDMI/DP·오디오
for k, (d0, d1, h, m_) in enumerate(((6, 20, 30, "slot"), (24, 40, 30, "steel"), (44, 62, 33, "steel"), (66, 84, 33, "steel"), (88, 104, 30, "steel"),
                                      (108, 124, 30, "steel"), (128, 136, 26, "steel"), (138, 150, 26, "slot"))):
    part(f"io-port{k}", -2, 34, d0, d1, h, M[m_], bevel=0.3)
for k, col in enumerate(((0.05, 0.25, 0.65), (0.10, 0.45, 0.12), (0.65, 0.12, 0.18))):  # 오디오 잭 색(02 아래 왼쪽)
    cyl(f"audio-jack{k}", -1.5, -10, H - (126 + k * 0.0) - k * 9, 3.4, 4, mat(f"jack{k}", col, 0.0, 0.4), axis="x", verts=24)
for k in range(9):  # 세로 핀 묶음
    part(f"vrm-left-fin{k}", 52 + k * 3.5, 54.2 + k * 3.5, 4, 148, 34, M["sink"])
part("vrm-left-base", 51, 84, 4, 148, 10, M["sink"])
# 소켓 위 가로 VRM 방열판 — 가로 홈
part("vrm-top", 84, 162, 0, 26, 30, M["sink"], bevel=0.8)
for k in range(6):
    part(f"vrm-top-groove{k}", 86, 160, 3 + k * 3.8, 4.4 + k * 3.8, 0.6, M["sinkdark"], y0=-30)
# VRM 초크 — 방열판 가장자리를 따라(01)
# 원통형 초크·고체 콘덴서 — 소켓 왼쪽 세로 12개(x ≈ 90, d 40~132)·위 가로 8개(d ≈ 29) — 격자에서 잰 자리(01)
for k in range(12):
    cyl(f"choke-l{k}", 90, -3, H - (40 + k * 8.3), 3.6, 6, M["choke"], verts=24)
for k in range(8):
    cyl(f"choke-t{k}", 99 + k * 8.0, -3, H - 29, 3.6, 6, M["choke"], verts=24)
text("asus-print", "ASUS", 6, M["text"], (172, -0.05, H - 141), (90, 0, 0), extrude=0.05, bold=0.03)
# 오른쪽 가장자리 커넥터(01): USB 3 앞판 헤더·USB-C 헤더·작은 헤더
for (x0, x1, d0, d1, h) in ((236, 244, 112, 132, 9), (238, 244, 140, 148, 7), (226, 234, 20, 34, 6), (226, 234, 40, 52, 6)):
    part(f"edge-conn{d0}", x0, x1, d0, d1, h, M["slot"])

# ── 전원 커넥터 ──────────────────────────────────────────────────────
for x0 in (46, 64):
    b_ = part(f"eps{x0}", x0, x0 + 17, 1, 11, 14, M["slot"], bevel=0.3)
    for r in range(2):
        for c in range(4):
            hole = cube(f"epsh{x0}{r}{c}", x0 + 1.5 + c * 3.9, x0 + 4.5 + c * 3.9, -16, -10, H - 4.5 - r * 4.6, H - 1.5 - r * 4.6, None)
            cut(b_, hole)
part("atx24", 235, 244, 57, 107, 13, M["slot"], bevel=0.3)

# ── AM5 소켓 — 은색 고정틀 + 덮개 판 + 레버(01) ────────────────────────
part("socket-base", 106, 158, 50, 120, 4, M["slot"])
frame = part("socket-frame", 104, 160, 49, 122, 6.5, M["socket"], bevel=0.6)
cut(frame, cube("socket-window", 110, 154, -10, 2, H - 112, H - 58, None))
part("socket-cover", 110, 154, 58, 112, 5.5, M["ihs"])
for k in range(4):
    part(f"socket-ridge{k}", 112, 152, 64 + k * 11, 66 + k * 11, 0.4, M["socket"], y0=-5.5)
poly_tube("socket-lever", [(161.5, -7, H - 118), (161.5, -7, H - 60), (158, -12, H - 56)], 1.1, M["socket"])
for (x, d) in ((105, 40), (158, 40), (105, 129), (158, 129)):
    cyl(f"socket-screw{x}{d}", x, -3, H - d, 3.6, 6, M["socket"], verts=24)

# ── 메모리 슬롯 4개 — 검정·회색 번갈아(A1·A2·B1·B2) ─────────────────────
for i, xc in enumerate((185.5, 194.5, 203.5, 213.0)):
    m_ = M["slot"] if i % 2 == 0 else M["slotgrey"]
    part(f"dimm{i}", xc - 3.2, xc + 3.2, 10, 155, 6.5, m_)
    part(f"dimm-latch{i}", xc - 3.0, xc + 3.0, 150, 158, 9, M["slotgrey"])
    part(f"dimm-key{i}", xc - 3.0, xc + 3.0, 8, 12, 8, M["slotgrey"])

# ── PCIe x16(금속 보강) + 아래 x1·x4 ───────────────────────────────────
part("pcie16", 49, 136, 156, 167, 11, M["steel"], bevel=0.4)
part("pcie16-slot", 51, 134, 159.5, 163.5, 0.4, M["slot"], y0=-11)
part("pcie-x4", 49, 136, 214, 222, 8.5, M["slot"])

# ── M.2 방열판(큰 것) + 칩셋 방열판(노란 'TUF GAMING') ──────────────────
part("m2-sink", 49, 152, 172, 212, 8, M["sink"], bevel=0.8)
for k in range(5):
    part(f"m2-groove{k}", 52, 149, 176 + k * 7.5, 177.2 + k * 7.5, 0.4, M["sinkdark"], y0=-8)
text("m2-text", "M.2" if EM else "GET THE GAME TOUCH.", 4.5 if EM else 3.2, M["text"], (75, -8.05, H - 185 if EM else H - 202), (90, 0, 0), extrude=0.1)
part("chipset-sink", 155, 217, 172, 216, 10, M["sink"], bevel=1.0)
for (x0, x1, d0, d1) in ((157, 215, 174, 175), (157, 215, 213, 214), (157, 158, 174, 214), (214, 215, 174, 214)):
    part(f"chipset-frame{x0}{d0}", x0, x1, d0, d1, 0.4, M["yellow"] if (d0 == 174 or d0 == 213) and False else M["text"], y0=-10)
text("chipset-tuf", "TUF GAMING", 4.2, M["yellow"], (186, -10.05, H - 208), (90, 0, 0), extrude=0.1)

# ── 오디오·배터리·아래 가장자리 헤더 ───────────────────────────────────
cyl("battery", 32, -1.6, H - 191, 10, 3.2, M["battery"], verts=48)
if EM:  # B650EM-E 01: 배터리 자리에 은색 번개 배지(톱니 테)
    for k in range(24):
        a_ = 2 * math.pi * k / 24
        cyl(f"badge-tooth{k}", 32 + 10.5 * math.cos(a_), -2.4, H - 191 + 10.5 * math.sin(a_), 0.9, 1.6, M["battery"], verts=8)
    poly_tube("badge-bolt", [(34, -3.3, H - 185), (30, -3.3, H - 191), (34, -3.3, H - 191), (30, -3.3, H - 197)], 0.9, M["slot"])
part("audio-shield", 4, 45, 160, 236, 1.2, M["sinkdark"])
text("we-got", "WE GOT YOUR BACK", 3.6, M["text"], (14, -1.25, H - 196), UP, extrude=0.1)
for k in range(9):
    part(f"header{k}", 50 + k * 20, 63 + k * 20, 234, 241, 8, M["slot"])
for k in range(4):
    part(f"sata{k}", 236, 244, 175 + k * 9, 182 + k * 9, 6, M["slot"])
for k in range(4):
    part(f"fan-hdr{k}", 180 + k * 10, 187 + k * 10, 12, 18, 6, M["slot"])
part("m2-socket-low", 152, 160, 218, 240, 4, M["slot"])
# 보드 글자(인쇄)
text("model-print", "TUF GAMING B650EM-E WIFI" if EM else "TUF GAMING B850M-PLUS WIFI7", 4.8, M["text"], (176, -0.05, H - 105), UP, extrude=0.05)

# ── 마무리 ───────────────────────────────────────────────────────────
finish()
MODEL_IDS = ["asus-tuf-b650em-e-wifi"] if EM else ["asus-tuf-b850m-plus-wifi7-w"] if WHITE else ["asus-tuf-b850m-plus-wifi7", "asus-tuf-b850m-plus-ii"]
FILE_ID = "asus-tuf-b650em" if EM else "asus-tuf-b850m-white" if WHITE else "asus-tuf-b850m"
if "--glb" in args:
    export_glb(OUT / "model.glb")
if "--publish" in args:
    publish("mainboard", MODEL_IDS, FILE_ID)

CAM = {  # 공식 갤러리 01(정면) · 02(왼쪽 3/4) · 03(오른쪽 3/4)
    "p1": ((0.0, -1.0, 0.0), 120, 0.62),
    "p2": ((-0.403, -0.913, 0.069), 85, 0.85),  # fit_camera.py: IoU 0.957 → 0.968
    "p3": ((0.447, -0.894, -0.015), 85, 0.85),  # fit_camera.py: IoU 0.936 → 0.967
}
# 공식 사진은 각도마다 따로 조명해 찍었다 — 뷰별 노출 보정(스톱). p3 사진 평균 밝기 62 대 렌더 34
EXPOSURE = {"p3": 1.2}
if VIEWS:
    setup_render()  # 검은 보드는 XFX 와 같은 어두운 스튜디오(1차: 밝은 조명에서 회색으로 떴 색 차이 49~55)
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_)
