"""COLORFUL iGame RTX 50 Ultra DUO 계열(2팬 231 mm) — 손으로 깎은 정밀 모델(README 순서).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/colorful_igame_ultra_duo.py -- \\
        --out catch_capture/var/handmade/colorful-igame-ultra-duo [--white] [--views front,top,back] [--samples 96] [--glb] [--publish]

계열: RTX 5050 Ultra W DUO OC · 5060 Ti Ultra DUO OC 8/16GB · 5060 Ti Ultra DUO OC White 8/16GB(--white).
공식 치수 231 × 120 × 49 mm(models/gpu-*.json). 공식 갤러리(colorfulgroup.com 제품 페이지 /content/upload/form/102/…)
02 정면 · 03 윗모서리 3/4 · 04 브래킷 끝 · 05 백플레이트 를 보고 읽은 숫자 — 사진·그래피티 도안은 입히지 않는다.

좌표(mm, 블렌더 Z 위)·사이트 원점 규약은 XFX 와 같다: X = 길이(0 = 브래킷) · Z = 높이(0 = PCIe 쪽 아랫모서리) · Y = 두께(앞 팬 면 0 → 뒤).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

L, H, T = 231.0, 120.0, 49.0
WHITE = "--white" in args
FAN_X = (64.0, 162.0)  # 02: 두 팬 중심 — 길이의 0.28 · 0.70
FAN_Z = 62.0
FAN_R = 46.0
HUB_R = 15.0 if "--white" in args else 11.0  # W 판 허브는 흰 원판이 크다(W 02: 팬 지름의 약 1/3) — 02: 허브(iGame 로고)는 작다 — 15 는 크게 보였다(1차)
RING_R = 53.0  # 02: 두 팬을 감싼 검은 8자 테 — 중심 간격 98 보다 넓어 가운데서 이어진다
BLADES = 11
SHROUD_D = 12.0
PCB_Y = 41.0
BP_Y = 45.0
FIN_Y0, FIN_Y1 = SHROUD_D + 1, PCB_Y - 1.5

dark = (0.70, 0.71, 0.74) if WHITE else (0.018, 0.018, 0.024)
M = {
    "shroud": mat("shroud", (0.75, 0.75, 0.80) if WHITE else (0.030, 0.028, 0.075), 0.2, 0.45),  # 02: 보랏빛 남색 판
    "shroud2": mat("shroud2", dark, 0.1, 0.5),  # 아래·가운데 검은 띠
    "accent": mat("accent", (0.80, 0.10, 0.45), 0.0, 0.4, emit=0.6),  # 03: 테두리 분홍 띠
    # W 판(공식 갤러리 7232505c… 02): 날개·허브도 흰색, 8자 테와 판 테두리는 분홍
    "blade": mat("blade", (0.78, 0.78, 0.80) if WHITE else (0.02, 0.02, 0.025), 0.0, 0.55, spec=0.15),
    "hub": mat("hub", (0.80, 0.80, 0.82) if WHITE else (0.02, 0.02, 0.025), 0.0, 0.5),
    "ring": mat("ring", (0.80, 0.10, 0.45) if WHITE else dark, 0.0, 0.45),
    "fin": mat("fin", (0.55, 0.56, 0.58), 1.0, 0.35),
    "pcb": mat("pcb", (0.02, 0.02, 0.022), 0.1, 0.6),
    "back": mat("back", dark, 0.6, 0.45),
    "gold": mat("gold", (0.75, 0.55, 0.20), 1.0, 0.25),
    "steel": mat("steel", (0.60, 0.61, 0.62), 1.0, 0.35),
    "port": mat("port", (0.05, 0.05, 0.05), 0.2, 0.5),
    "text": mat("text", (0.85, 0.85, 0.88), 0.2, 0.4),
}

# ── 앞 쉬라우드 — 팬 구멍 둘 + 윗모서리 띠(03) ─────────────────────────
sh = cube("shroud-front", 0, L, 0, 3, 0, H, M["shroud"], bevel=1.5)
for i, fx in enumerate(FAN_X):
    cut(sh, cyl(f"fanhole{i}", fx, 1.5, FAN_Z, FAN_R + 1.5, 8, None))
cube("shroud-top", 0, L, 0, SHROUD_D, H - 4, H, M["shroud"], bevel=1.0)
cube("shroud-bottom", 0, L, 0, SHROUD_D, 0, 4, M["shroud2"], bevel=0.8)
cube("shroud-end", L - 4, L, 0, SHROUD_D, 0, H, M["shroud2"], bevel=0.8)
cube("accent-top", 8, L - 8, -0.1, 0.4, H - 3, H - 1.8, M["accent"])
if WHITE:  # W 판은 판 둘레 전체가 두꺼운 분홍 테(02)
    for nm, a, b_, c, d in (("pink-l", 2, 5, 3, H - 3), ("pink-r", L - 5, L - 2, 3, H - 3), ("pink-b", 2, L - 2, 3, 6), ("pink-t", 2, L - 2, H - 6, H - 3)):
        cube(nm, a, b_, -0.3, 0.2, c, d, M["accent"])
    for i, fx in enumerate(FAN_X):  # 02(W): 8자 테 바깥을 둘러싼 가는 분홍 선
        o_ = cyl(f"pink-ring{i}", fx, -0.05, FAN_Z, RING_R + 2.5, 0.5, M["accent"])
        for j, ox in enumerate(FAN_X):
            cut(o_, cyl(f"pink-ringcut{i}-{j}", ox, -0.05, FAN_Z, RING_R + 1.2, 4, None))
cube("accent-end", L - 3, L - 1.8, -0.1, 0.4, 10, H - 10, M["accent"])
# 02: 두 팬 사이 아래 검은 V 자 쪽과 오른쪽 아래 분홍 띠, 판 경계선
wedge = cube("wedge", (FAN_X[0] + FAN_X[1]) / 2 - 14, (FAN_X[0] + FAN_X[1]) / 2 + 14, -0.3, 0.2, 2, 30, M["shroud2"])
cube("accent-low", L - 70, L - 6, -0.3, 0.2, 4, 9, M["accent"])
for x0 in (14, L - 16):
    cube(f"seam{x0}", x0, x0 + 0.8, -0.3, 0.1, 8, H - 8, M["shroud2"])
text("geforce", "GEFORCE RTX", 7, M["text"], (L / 2, SHROUD_D / 2, H + 0.05), (0, 0, 180), extrude=0.2)
text("igame", "iGame", 4.5, M["text"], (FAN_X[0], 1.9, FAN_Z), (90, 0, 0), extrude=0.1)  # 허브 앞면(y 2) 위


def blade_mesh(name):
    """한 장 — 넓게 휘어 넘어가는 11장(02)"""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows, cols = 10, 5
    grid = []
    for i in range(rows + 1):
        t = i / rows
        r = HUB_R - 1 + (FAN_R - HUB_R + 1) * t
        width = math.radians(20 + 12 * t)
        sweep = math.radians(30 * t ** 1.2)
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


PHASE = math.radians(float(opt("--phase", "18.7" if WHITE else "9.3")))  # 검정 판 정면 최고 9.3° · W 판 18.7°(0.176) — 판마다 사진 속 날개 위치가 다르다
for i, fx in enumerate(FAN_X):
    fy = 7.0
    hub = cyl(f"hub{i}", fx, fy, FAN_Z, HUB_R, 10, M["hub"], verts=64)
    bev(hub, 0.6, 2)
    for k in range(BLADES):
        b = blade_mesh(f"blade{i}-{k}")
        link(b, M["blade"], smooth=True)
        b.location = (fx, fy, FAN_Z)
        b.rotation_euler = (0, -2 * math.pi * k / BLADES + PHASE + i * 0.3, 0)
    # 공식 두께 49 는 앞면 0 부터 — 테는 앞면 안쪽(y 0~1.6)에 둔다(1차 check_dims: 앞으로 튀어나와 50.6 mm)
    ring = cyl(f"fanring{i}", fx, 0.8, FAN_Z, RING_R, 1.6, M["ring"])
    cut(ring, cyl(f"fanringcut{i}", fx, 0.8, FAN_Z, FAN_R + 0.5, 6, None))
    for j, ox in enumerate(FAN_X):
        if j != i:
            cut(ring, cyl(f"fanringcut{i}-{j}", ox, 0.8, FAN_Z, FAN_R + 0.5, 6, None))

# ── 방열판·PCB·백플레이트 ─────────────────────────────────────────────
for nm, x0, x1 in (("fin", 6, L - 6),):
    f_ = cube(nm, x0, x0 + 0.4, FIN_Y0, FIN_Y1, 6, H - 6, M["fin"])
    a_ = f_.modifiers.new("arr", "ARRAY")
    a_.count = int((x1 - x0) / 1.6)
    a_.use_relative_offset = False
    a_.use_constant_offset = True
    a_.constant_offset_displace = (1.6, 0, 0)
cube("pcb", 0, L - 40, PCB_Y, PCB_Y + 1.6, 0, H - 8, M["pcb"])  # 05: 짧은 PCB — 끝 40 mm 는 백플레이트 슬릿으로 바람이 지난다
cube("pcie", 30, 119, PCB_Y, PCB_Y + 1.6, -8, 0, M["gold"])
bp = cube("backplate", 0, L, BP_Y, T, 0, H, M["back"], bevel=1.0)
if WHITE:  # 05(W): 흰 판의 슬릿 사이로 어두운 속이 보인다(검정 판에 넣으면 뒤 세부가 0.146 → 0.100 으로 떨어졌다)
    cube("bp-slit-shadow", L - 46, L - 3, BP_Y - 1.2, BP_Y - 0.6, 16, H - 16, mat("slitdark", (0.01, 0.01, 0.012), 0.0, 0.8))
for k in range(10):  # 05: 끝쪽 통풍 슬릿
    cut(bp, cube(f"bp-slit{k}", L - 44 + k * 4, L - 41.5 + k * 4, BP_Y - 1, T + 1, 18, H - 18, None))
text("bp-geforce", "GEFORCE RTX", 11, M["text"], (70, T + 0.05, H - 30), (-90, 0, 0), extrude=0.15, bold=0.04)  # 05: 뒤집힌 채 위쪽
# 05: GPU 자리 네 나사와 가운데 도드라진 그림 판(도안은 입히지 않고 판의 경계만)
for sx, sz in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
    cyl(f"bp-screw{sx}{sz}", 112 + sx * 19, T + 0.25, 60 + sz * 19, 3.2, 0.5, M["steel"], verts=24)  # 두께 관문(±1 mm) 안에서만 도드라진다
cube("bp-panel", 60, 160, T, T + 0.5, 12, H - 12, M["back"], bevel=0.3)
for k in range(6):  # 뒤판 끝쪽 빗금 리브(05 왼쪽 위)
    cube(f"bp-rib{k}", L - 46 + k * 5, L - 44.5 + k * 5, T, T + 0.6, H - 30, H - 8, M["back"])

# ── 브래킷·단자(04: DP 3 + HDMI) ─────────────────────────────────────
cube("bracket", -1.5, 0, -2, T, -12, H, M["steel"])
for k in range(4):
    cube(f"port{k}", -2.5, 0, 14, 26, 18 + k * 18, 30 + k * 18, M["port"])
cube("power", L - 70, L - 50, SHROUD_D, PCB_Y, H - 7, H - 0.5, M["port"])  # 03: 단자는 윗모서리 홈 안 — 공식 높이 120 밖으로 안 나온다

finish()
MODEL_IDS = (["colorful-igame-rtx5060ti-ultra-w-duo-oc-16g", "colorful-igame-rtx5060ti-ultra-w-duo-oc-8g", "colorful-igame-ultra-w-duo-oc-rtx5050"]
             if WHITE else ["colorful-igame-rtx5060ti-ultra-duo-oc-16g", "colorful-igame-rtx5060ti-ultra-duo-oc-8g"])
FILE_ID = "colorful-igame-ultra-duo-white" if WHITE else "colorful-igame-ultra-duo"
ORIGIN = (0.0, PCB_Y, 0.0)
if "--glb" in args:
    export_glb(OUT / "model.glb", ORIGIN)
if "--publish" in args:
    publish("gpu", MODEL_IDS, FILE_ID, ORIGIN)

CAM = {  # 공식 갤러리 02 정면 · 03 윗모서리 3/4 · 05 백플레이트
    "front": ((0.0, -1.0, 0.0), 120, 0.62),
    "top": ((-0.557, -0.530, 0.639), 85, 0.72),  # fit_camera.py 1.123
    "back": ((0.0, 1.0, 0.0), 120, 0.62),
}
POSE = {"top": (-90, 0, 180)}  # 03: 눈혈 놓고 윗모서리를 앞으로(XFX b3 와 같은 놓임새)
EXPOSURE = {"top": 1.6, "back": 0.8, "front": 0.0}  # 뷰별 노출 보정(스톱) — 공식 사진은 각도마다 따로 조명했다
EXPOSURE_W = {"front": 0.8, "top": 1.6, "back": 0.0}  # W 판은 흰 판이라 같은 조명에서 밝기가 다르다 — 따로 찾는다
if WHITE:
    EXPOSURE = EXPOSURE_W
if VIEWS:
    setup_render()
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_, rotation_deg=POSE.get(v, (0, 0, 0)))
