"""GALAX RTX 50 1-Click OC 2X 계열(국내 'BLACK OC'·'WHITE OC') — 손으로 깎은 정밀 모델(README 순서).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/galax_1click_2x.py -- \\
        --out catch_capture/var/handmade/galax-2x --size 222 [--white] [--views top,back,f3] [--samples 96] [--glb] [--publish]

--size 222: RTX 5050·5060 판 222 × 114 × 39.6 mm · --size 235: RTX 5060 Ti 판 235 × 115.5 × 39.6 mm(models/gpu-*.json).
공식 갤러리(galax.com 제품 페이지 geforce-rtx-5060-1-click-oc-2x-v2, wp-content/uploads/2025/09/5060v2_1~5)
01 윗모서리 3/4 · 02 백플레이트 정면 · 03 앞 3/4 · 04 브래킷 끝 · 05 윗모서리 정면 을 보고 읽은 숫자 — 사진·도안은 입히지 않는다.

좌표(mm)·사이트 원점 규약은 XFX 와 같다: X = 길이(0 = 브래킷) · Z = 높이(0 = PCIe 쪽 아랫모서리) · Y = 두께(앞 팬 면 0 → 뒤).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

SIZES = {  # 길이, 높이 — 두께는 둘 다 39.6
    "222": (222.0, 114.0, ["galax-black-oc-v2-rtx5060", "galax-black-oc-rtx5050", "galax-black-oc-v2-rtx5050"],
            ["galax-white-oc-v2-rtx5060", "galax-white-oc-rtx5050"]),
    "235": (235.0, 115.5, ["galax-black-oc-rtx5060ti-16g", "galax-black-oc-v2-rtx5060ti-8g"], ["galax-white-oc-rtx5060ti-8g"]),
}
SIZE = opt("--size", "222")
L, H, ids_black, ids_white = SIZES[SIZE]
T = 39.6
WHITE = "--white" in args
FAN_X = (0.27 * L, 0.70 * L)  # 02·03: 두 팬 중심
FAN_Z = H / 2 + 1.0
FAN_R = 48.5  # 01·03: 팬이 판 높이를 거의 채운다(44 는 작았다)
HUB_R = 14.0  # 01·03: 검은 허브(GALAX 글자)는 팬 지름의 약 1/3
BLADES = 9
SHROUD_D = 9.0
PCB_Y = 33.0
BP_Y = 37.0
FLOW_X0 = L - 78.0  # 02: 끝쪽 플로스루 창(백플레이트·PCB 없음)

body = (0.82, 0.82, 0.84) if WHITE else (0.020, 0.020, 0.022)
M = {
    "shroud": mat("shroud", body, 0.2, 0.42),
    "line": mat("line", (0.020, 0.020, 0.022) if WHITE else (0.80, 0.80, 0.82), 0.1, 0.45),  # 01·02: 흰 선 장식
    "blade": mat("blade", (0.85, 0.86, 0.90), 0.0, 0.45, spec=0.2, emit=0.9),  # 반투명 흰 날개 — LED 를 품어 고르게 빛난다(01·03)
    "ledring": mat("ledring", (0.95, 0.95, 1.0), 0.0, 0.4, emit=2.5),
    "hub": mat("hub", (0.03, 0.03, 0.035), 0.1, 0.4),
    "fin": mat("fin", (0.60, 0.61, 0.62), 1.0, 0.35),
    "copper": mat("copper", (0.62, 0.38, 0.22), 1.0, 0.3),
    "pcb": mat("pcb", (0.02, 0.02, 0.022), 0.1, 0.6),
    "back": mat("back", body, 0.6, 0.45),
    "gold": mat("gold", (0.75, 0.55, 0.20), 1.0, 0.25),
    "steel": mat("steel", (0.60, 0.61, 0.62), 1.0, 0.35),
    "port": mat("port", (0.05, 0.05, 0.05), 0.2, 0.5),
    "text": mat("text", (0.85, 0.85, 0.88), 0.2, 0.4),
}

# ── 앞 쉬라우드 ───────────────────────────────────────────────────────
sh = cube("shroud-front", 0, L, 0, 3, 0, H, M["shroud"], bevel=1.5)
for i, fx in enumerate(FAN_X):
    cut(sh, cyl(f"fanhole{i}", fx, 1.5, FAN_Z, FAN_R + 1.0, 8, None))
cube("shroud-top", 0, L, 0, SHROUD_D, H - 3, H, M["shroud"], bevel=0.8)
cube("shroud-bottom", 0, L, 0, SHROUD_D, 0, 3, M["shroud"], bevel=0.8)
cube("shroud-end", L - 3, L, 0, SHROUD_D, 0, H, M["shroud"], bevel=0.8)
text("geforce", "GEFORCE RTX", 7.5, M["text"], (0.32 * L, SHROUD_D / 2, H + 0.05), (0, 0, 0), extrude=0.15, bold=0.03)
# 05: 윗모서리 끝쪽 회로 같은 흰 선 — 선 몇 줄만(도안은 옮기지 않는다)
for k, (x0, x1, z) in enumerate(((0.62, 0.95, 0.35), (0.66, 0.9, 0.55), (0.6, 0.85, 0.75), (0.45, 0.6, 0.45), (0.5, 0.58, 0.65), (0.72, 0.8, 0.2))):
    cube(f"top-line{k}", x0 * L, x1 * L, z * SHROUD_D - 0.4, z * SHROUD_D + 0.4, H, H + 0.15, M["line"])


# 01·03: 앞면 끝쪽(팬 오른쪽)에 세로 회로 같은 흰 선 — 선 몇 줄만, 도안은 옮기지 않는다
for k, (x, z0, z1) in enumerate(((0.93, 0.15, 0.85), (0.955, 0.25, 0.75), (0.975, 0.35, 0.9))):
    cube(f"front-line{k}", x * L, x * L + 1.0, -0.2, 0.2, z0 * H, z1 * H, M["line"])
for k, z in enumerate((0.3, 0.5, 0.7)):
    cube(f"front-tick{k}", 0.93 * L, 0.985 * L, -0.2, 0.2, z * H, z * H + 0.9, M["line"])
for k, (y0, y1, z0, z1) in enumerate(((1, 2, 10, 100), (3, 4, 20, 90), (5, 6, 15, 70), (1, 6, 50, 51))):  # 01: 끝 면의 흰 선
    cube(f"end-line{k}", L, L + 0.15, y0, y1, z0, z1, M["line"])


def blade_mesh(name):
    """한 장 — 반투명 흰 날개 9장(03)"""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows, cols = 10, 5
    grid = []
    for i in range(rows + 1):
        t = i / rows
        r = HUB_R - 1 + (FAN_R - HUB_R + 1) * t
        width = math.radians(24 + 14 * t)
        sweep = math.radians(26 * t ** 1.2)
        pitch = math.radians(32 - 10 * t)
        row = []
        for j in range(cols + 1):
            u = j / cols - 0.5
            a = sweep + u * width
            row.append(bm.verts.new((r * math.cos(a), -u * (r * width) * math.tan(pitch) * 0.8, r * math.sin(a))))
        grid.append(row)
    for i in range(rows):
        for j in range(cols):
            bm.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    s = o.modifiers.new("solid", "SOLIDIFY")
    s.thickness = 0.8
    s.offset = 0
    return o


PHASE = math.radians(float(opt("--phase", "30")))  # 9장 → 40° 주기 중 앞 3/4(03) 세부 최고(0.195)
for i, fx in enumerate(FAN_X):
    fy = 6.0
    hub = cyl(f"hub{i}", fx, fy, FAN_Z, HUB_R, 9, M["hub"], verts=64)
    bev(hub, 0.6, 2)
    text(f"hublogo{i}", "GALAX", 3.2, M["text"], (fx, fy - 4.6, FAN_Z), (90, 0, 0), extrude=0.1)
    for k in range(BLADES):
        b = blade_mesh(f"blade{i}-{k}")
        link(b, M["blade"], smooth=True)
        b.location = (fx, fy, FAN_Z)
        b.rotation_euler = (0, -2 * math.pi * k / BLADES + PHASE + i * 0.35, 0)
    bezel = cyl(f"bezel{i}", fx, 0.1, FAN_Z, FAN_R + 4.0, 0.6, M["hub"])  # 01·03: 팬을 두른 굵은 검은 테(윤곽 지도의 가장 강한 원)
    cut(bezel, cyl(f"bezelcut{i}", fx, 0.1, FAN_Z, FAN_R + 0.6, 4, None))
    ring = cyl(f"ledring{i}", fx, 2.0, FAN_Z, FAN_R + 0.8, 1.2, M["ledring"])  # 01·03: 팬 둘레 흰 빛
    cut(ring, cyl(f"ledringcut{i}", fx, 2.0, FAN_Z, FAN_R - 0.4, 6, None))

# ── 방열판·히트파이프 — 끝쪽 플로스루 창으로 보인다(02) ──────────────────────
f_ = cube("fin", 6, 6.4, SHROUD_D + 1, PCB_Y - 1.2, 6, H - 5, M["fin"])
a_ = f_.modifiers.new("arr", "ARRAY")
a_.count = int((L - 12) / 1.7)
a_.use_relative_offset = False
a_.use_constant_offset = True
a_.constant_offset_displace = (1.7, 0, 0)
for k, z in enumerate((30.0, 52.0, 74.0)):
    poly_tube(f"pipe{k}", [(20, SHROUD_D + 4, z), (L - 8, SHROUD_D + 4, z)], 3.0, M["copper"])  # 핀 앞쪽 — 뒤 창으로 구리 파이프가 드러나지 않는다(02)
cube("pcb", 0, FLOW_X0, PCB_Y, PCB_Y + 1.6, 0, H - 6, M["pcb"])
cube("pcie", 32, 121, PCB_Y, PCB_Y + 1.6, -8, 0, M["gold"])
bp = cube("backplate", 0, L, BP_Y, T, 0, H, M["back"], bevel=1.0)
cut(bp, cube("bp-flow", FLOW_X0 + 4, L - 6, BP_Y - 1, T + 1, 10, H - 10, None))
text("bp-geforce", "GEFORCE", 10, M["text"], (0.36 * L, T + 0.05, H * 0.38), (-90, 0, 0), extrude=0.12, bold=0.04)
text("bp-rtx", "RTX", 10, M["text"], (0.36 * L, T + 0.05, H * 0.52), (-90, 0, 0), extrude=0.12, bold=0.04)
# 02(뒤집은 사진 좌표 u = x/L, v = z/H): 가로 띠 둘과 빗금 띠 세 줄 — 도안을 옮기지 않고 띠의 자리·굵기만
for k, (u0, u1, v0, v1) in enumerate(((0.12, 0.50, 0.22, 0.27), (0.15, 0.45, 0.60, 0.65), (0.05, 0.10, 0.25, 0.55))):
    cube(f"bp-line{k}", u0 * L, u1 * L, T, T + 0.15, v0 * H, v1 * H, M["line"])
for k in range(3):
    poly_tube(f"bp-slash{k}", [((0.26 + k * 0.08) * L, T - 0.45, 0.82 * H), ((0.33 + k * 0.08) * L, T - 0.45, 0.68 * H)], 0.6, M["line"])  # 두께 관문 안(반지름 1.6 은 +1.9 mm)
# 02: 플로스루 창을 가로지르는 빗금 살 둘(< 자)
for k, (a, b_) in enumerate((((FLOW_X0 + 6, 0.15 * H), (L - 8, 0.55 * H)), ((FLOW_X0 + 6, 0.85 * H), (L - 8, 0.55 * H)))):
    poly_tube(f"bp-strut{k}", [(a[0], T - 2.4, a[1]), (b_[0], T - 2.4, b_[1])], 2.2, M["back"])

# ── 브래킷·단자(04: DP 3 + HDMI) ─────────────────────────────────────
cube("bracket", -1.5, 0, -2, T, -12, H, M["steel"])
for k in range(4):
    cube(f"port{k}", -2.5, 0, 12, 24, 16 + k * 18, 28 + k * 18, M["port"])
cube("power", FLOW_X0 - 22, FLOW_X0 - 4, SHROUD_D, PCB_Y, H - 7, H - 0.5, M["port"])

finish()
FILE_ID = f"galax-2x-{SIZE}" + ("-white" if WHITE else "")
ORIGIN = (0.0, PCB_Y, 0.0)
if "--glb" in args:
    export_glb(OUT / "model.glb", ORIGIN)
if "--publish" in args:
    publish("gpu", ids_white if WHITE else ids_black, FILE_ID, ORIGIN)

CAM = {  # 공식 갤러리 01 윗모서리 3/4 · 02 백플레이트 · 03 앞 3/4
    "top": ((0.260, -0.778, 0.572), 85, 0.72),  # fit_camera.py 0.973
    "back": ((0.0, 1.0, 0.0), 120, 0.62),
    "f3": ((-0.601, -0.590, 0.539), 85, 0.8),  # fit_camera.py 1.075
}
POSE = {"back": (0, 180, 0)}  # 01·03 은 그대로(윗모서리가 위) — 눈혀 놓으면 실루엣은 맞아도 윗모서리가 아래로 갔다(1차)  # 02: 뒤집어 찍었다(PCIe 가 위, 플로스루 창이 오른쪽)
EXPOSURE = {"top": 1.0, "back": 0.4, "f3": 1.6}  # 뷰별 노출 보정(스톱) — 공식 사진은 팬 LED 를 켜고 밝게 찍었다
if VIEWS:
    setup_render()
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_, rotation_deg=POSE.get(v, (0, 0, 0)))
