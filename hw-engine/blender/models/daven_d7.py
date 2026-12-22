"""DAVEN D7 Mesh 세븐팬 계열(미들타워) — 손으로 깎은 정밀 모델(README 순서).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/daven_d7.py -- \\
        --out catch_capture/var/handmade/daven-d7 [--white] [--views p2,p3,p4] [--samples 96] [--glb] [--publish]

계열: DAVEN D7 Mesh 세븐팬 · D7 Mesh 세븐팬 ARGB PWM(같은 몸체). 공식 치수 218(폭) × 441(깊이) × 473(높이, 발 포함) mm,
기본 팬 앞 120 × 3 · 위 120 × 3 · 뒤 120 × 1(models/case-atx-mid.json).
공식 제품 사진(공식 사이트 접속 불가 — 같은 공식 이미지를 쓰는 컴퓨존 판매 페이지 1307174_*.jpg):
  _2 앞 왼쪽 3/4(빈 케이스) · _3 유리 옆면 정면(부품 장착) · _4 뒤 왼쪽 3/4(빈 케이스). _3 에 10 mm 격자를 겹쳐 구역을 읽었다.
사진은 입히지 않는다 — 메시·유리는 우리 재질(반투명·투과)이다.

좌표(mm, 블렌더 Z 위): X = 깊이(가운데 0, 앞판이 +) · Y = 폭(가운데 0, 유리 옆판이 −Y) · Z = 높이(가운데 0, 발 포함).
사이트 원점 규약(README 5절)도 같다 — 케이스 가운데.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

W, D, H = 218.0, 441.0, 473.0
FEET = 19.0
X0, X1 = -D / 2, D / 2
Y0, Y1 = -W / 2, W / 2
Z0, Z1 = -H / 2, H / 2
ZB = Z0 + FEET  # 몸통 바닥
TOP_T = 15.0  # 윗판(_3: 위 띠)
REAR_T = 15.0  # 뒤판
FRONT_T = 41.0  # 앞판(메시 + 테 + 팬 자리) — _3: 앞 41 mm
SHROUD_TOP = ZB + 85.0  # 파워 덮개 위(_3: 위끝에서 355 → 바닥에서 85+발)
WHITE = "--white" in args

steel_c = (0.62, 0.63, 0.64) if WHITE else (0.012, 0.012, 0.013)
M = {
    "steel": mat("steel", steel_c, 0.3, 0.45),
    "steel_in": mat("steel_in", (0.62, 0.63, 0.64) if WHITE else (0.035, 0.036, 0.038), 0.3, 0.5),  # 안쪽 강판 — 빈 케이스 사진(_2·_4)에서 조명을 받아 회색 구조가 보인다
    "mesh": mat("mesh", (0.02, 0.02, 0.022) if not WHITE else (0.7, 0.7, 0.72), 0.2, 0.6),
    "glass": mat("glass", (0.10, 0.105, 0.11), 0.0, 0.03),  # 맑은 어두운 틴트(_2·_4: 유리가 거의 안 보인다)
    "fanframe": mat("fanframe", (0.015, 0.015, 0.016) if not WHITE else (0.75, 0.75, 0.77), 0.0, 0.55),
    "blade": mat("blade", (0.80, 0.80, 0.82), 0.0, 0.45, emit=0.2),  # ARGB 팬 — 흰 날개가 은은하게 빛난다(_1·_2)
    "ring": mat("ring", (0.85, 0.80, 1.0), 0.0, 0.4, emit=2.5),  # 낮추면 사진보다 크게 어두워졌다(6차: 색 차이 42)
    "rubber": mat("rubber", (0.01, 0.01, 0.01), 0.0, 0.8),
}
# 유리는 반투명 판(알파) — 굴절 투과로 두면 닫힌 몸통 안으로 빛이 안 들어 안이 검게 막혔다(1차: 색 차이 75). three 에서도 가볍다
g = M["glass"].node_tree.nodes["Principled BSDF"]
g.inputs["Alpha"].default_value = 0.05
g.inputs["Specular IOR Level"].default_value = 0.15  # 매끈한 유리가 큰 조명판을 비춰 회색 막처럼 안을 가렸다(2차)
M["glass"].blend_method = "BLEND" if hasattr(M["glass"], "blend_method") else None
# 메시 판은 반투명 — 사진처럼 뒤의 팬 빛이 비친다(사진 무늬를 입히지 않는다)
mp = M["mesh"].node_tree.nodes["Principled BSDF"]
mp.inputs["Alpha"].default_value = 0.85  # 0.78 은 팬이 그대로 드러났고(5차) 0.92 는 너무 어두웠다(6차)
M["mesh"].blend_method = "BLEND" if hasattr(M["mesh"], "blend_method") else None


# ── 몸통 겉판 ─────────────────────────────────────────────────────────
cube("top", X0, X1 - FRONT_T + 6, Y0, Y1, Z1 - TOP_T, Z1, M["steel"], bevel=1.5)
cube("rear", X0, X0 + REAR_T, Y0, Y1, ZB, Z1 - TOP_T, M["steel"], bevel=1.0)
cube("bottom", X0, X1 - FRONT_T + 6, Y0, Y1, ZB, ZB + 3, M["steel"])
cube("right", X0, X1 - FRONT_T + 6, Y1 - 2, Y1, ZB, Z1 - TOP_T, M["steel"], bevel=0.8)
# 유리 옆판 — 위·뒤에 검은 테(프릿)
cube("glass", X0 + REAR_T, X1 - FRONT_T, Y0, Y0 + 4, SHROUD_TOP, Z1 - TOP_T, M["glass"])
for nm, a, b_, c, d in (("frit-top", X0 + REAR_T, X1 - FRONT_T, Z1 - TOP_T - 10, Z1 - TOP_T), ("frit-rear", X0 + REAR_T, X0 + REAR_T + 10, SHROUD_TOP, Z1 - TOP_T)):
    cube(nm, a, b_, Y0 - 0.1, Y0 + 0.3, c, d, M["steel"])
# 파워 덮개 — 유리 쪽 면이 메시(_1·_2 아래 띠)
cube("shroud-top", X0 + REAR_T, X1 - FRONT_T, Y0 + 6, Y1 - 30, SHROUD_TOP - 2, SHROUD_TOP, M["steel_in"])
perforate(cube("shroud-side", X0 + REAR_T, X1 - FRONT_T, Y0, Y0 + 2, ZB + 3, SHROUD_TOP, M["mesh"]), M["steel"], pitch=2.6, hole=0.6)
# 발 두 줄
for s in (-1, 1):
    cube(f"foot{s}", X0 + 20, X1 - 30, s * 78 - 12, s * 78 + 12, Z0, ZB, M["rubber"], bevel=1.5)

# ── 앞판 — 메시 판 + 둘레 테(앞으로 살짝 나온다) ──────────────────────────
cube("front-frame-l", X1 - 22, X1, Y0, Y0 + 12, ZB, Z1, M["steel"], bevel=1.0)
cube("front-frame-r", X1 - 22, X1, Y1 - 12, Y1, ZB, Z1, M["steel"], bevel=1.0)
cube("front-frame-t", X1 - 22, X1, Y0, Y1, Z1 - 12, Z1, M["steel"], bevel=1.0)
cube("front-frame-b", X1 - 22, X1, Y0, Y1, ZB, ZB + 18, M["steel"], bevel=1.0)
perforate(cube("front-mesh", X1 - 5, X1 - 2, Y0 + 12, Y1 - 12, ZB + 18, Z1 - 12, M["mesh"]), M["steel"], pitch=2.2, hole=0.62)
cube("front-bracket", X1 - FRONT_T, X1 - 22, Y0, Y1, ZB, Z1, M["steel_in"])
cut(bpy.data.objects["front-bracket"], cube("front-bracket-win", X1 - FRONT_T - 2, X1 - 20, Y0 + 14, Y1 - 14, ZB + 22, Z1 - 16, None))


# ── 팬 — 흰 날개 + 빛나는 고리(_1·_2: 무지개 ARGB) ─────────────────────────
def fan(name, cx, cy, cz, axis):
    """120 mm 팬 — axis 'x'(앞·뒤판) 또는 'z'(윗판)"""
    rot = (0, math.radians(90), 0) if axis == "x" else (0, 0, 0)
    parts = []
    fr = cube(f"{name}-frame", -60, 60, -60, 60, -12.5, 12.5, M["fanframe"])
    cut(fr, cyl(f"{name}-hole", 0, 0, 0, 58, 30, None, axis="z"))
    parts.append(fr)
    parts.append(cyl(f"{name}-ring", 0, 0, 10, 57.5, 2.0, M["ring"], axis="z"))
    cut(parts[-1], cyl(f"{name}-ringcut", 0, 0, 10, 48, 6, None, axis="z"))  # 넓은 빛 고리(_1: 고리 폭이 팬의 약 1/6)
    parts.append(cyl(f"{name}-hub", 0, 0, 0, 20, 20, M["fanframe"], axis="z"))
    for k in range(9):
        b = cube(f"{name}-blade{k}", 20, 55, -9, 9, -1, 1, M["blade"])
        b.rotation_euler = (math.radians(25), 0, 2 * math.pi * k / 9)
        parts.append(b)
    pivot = bpy.data.objects.new(name, None)
    link(pivot)
    # 불리언 절단용 원기둥도 같이 옮긴다 — 원점에 남으면 틀에 구멍이 안 뚫려 꽉 찬 상자가 날개·고리를 가둬다(3차)
    for p in [o for o in bpy.data.objects if o.name.startswith(name + "-")]:
        p.parent = pivot
    pivot.rotation_euler = rot
    pivot.location = (cx, cy, cz)


for i, zc in enumerate((ZB + 18 + 62, ZB + 18 + 62 + 124, ZB + 18 + 62 + 248)):  # 앞 3개(위·아래 테 사이)
    fan(f"front-fan{i}", X1 - FRONT_T + 6, 0, zc, "x")
for i, xc in enumerate((-120.5, -20.5, 89.5)):  # 위 3개 — _3: 뒤에서 100·200·310 mm
    fan(f"top-fan{i}", xc, 8, Z1 - TOP_T - 14, "z")
fan("rear-fan", X0 + REAR_T + 13, 8, Z1 - 90, "x")  # 뒤 1개 — _3: 위끝에서 약 90 mm

# ── 뒤판 세부 — PCI 슬롯 7·I/O 구멍·파워 구멍(_4) ───────────────────────
rear = bpy.data.objects["rear"]
cut(rear, cube("io-cut", X0 - 2, X0 + 20, -20, 40, Z1 - 70, Z1 - 20, None))
for k in range(7):
    z = ZB + 105 + k * 20.32
    cube(f"slot{k}", X0 - 0.5, X0 + 1, -38, 50, z, z + 14, M["steel_in"])
cut(rear, cube("psu-cut", X0 - 2, X0 + 20, -100, 50, ZB + 8, ZB + 80, None))
# 안쪽 — 보드 받침판(유리 반대쪽 강판 안쪽 25 mm). 빈 케이스 사진(_2·_4)의 구멍·덮개
t_ = cube("tray", X0 + REAR_T, X1 - FRONT_T, Y1 - 27, Y1 - 25, SHROUD_TOP, Z1 - TOP_T, M["steel_in"])
# _4 빈 케이스: 위쪽 가운데 큰 CPU 뒷판 구멍, 아래 작은 네모 구멍 4개(두 줄), 앞쪽 세로 기둥판에 긴 배선 슬롯 2개
cut(t_, cube("tray-cpu", -150, -15, Y1 - 30, Y1 - 22, 20, 160, None))
for k, (x0, x1, z0, z1) in enumerate(((-115, -103, -60, -50), (-60, -48, -60, -50), (-115, -103, -95, -85), (-60, -48, -95, -85))):
    cut(t_, cube(f"tray-hole{k}", x0, x1, Y1 - 30, Y1 - 22, z0, z1, None))
col = cube("cable-column", 70, 112, Y1 - 40, Y1 - 27, SHROUD_TOP, Z1 - TOP_T - 22, M["steel_in"], bevel=0.6)
for k, (z0, z1) in enumerate(((SHROUD_TOP + 30, SHROUD_TOP + 150), (SHROUD_TOP + 170, Z1 - TOP_T - 40))):
    cut(col, cube(f"cable-slot{k}", 85, 97, Y1 - 45, Y1 - 20, z0, z1, None))
cube("tray-step", -150, 60, Y1 - 31, Y1 - 27, -110, -40, M["steel_in"], bevel=0.5)  # 아래 두꺼운 덮개판(구멍 4개 자리)
perforate(cube("rear-vent", X0 + REAR_T, X0 + REAR_T + 1.5, Y0 + 20, Y1 - 30, Z1 - TOP_T - 40, Z1 - TOP_T - 5, M["mesh"]), M["steel_in"], pitch=4.0, hole=0.5)  # 뒤 위 타공 띠
for k in range(7):  # 안쪽에서 보이는 PCI 슬롯 덮개
    z = ZB + 105 + k * 20.32
    cube(f"slot-in{k}", X0 + REAR_T, X0 + REAR_T + 2, -38, 50, z + 1, z + 15, M["steel_in"], bevel=0.3)

# ── 마무리 ───────────────────────────────────────────────────────────
finish()
MODEL_IDS = ["daven-d7-mesh-sevenfan", "daven-d7-mesh-sevenfan-argb-pwm"]
FILE_ID = "daven-d7-white" if WHITE else "daven-d7"
if "--glb" in args:
    export_glb(OUT / "model.glb")
if "--publish" in args:
    publish("case", MODEL_IDS, FILE_ID)

CAM = {  # 공식 사진 _2(앞 왼쪽 3/4) · _3(유리 옆면) · _4(뒤 왼쪽 3/4)
    "p2": ((0.759, -0.637, -0.139), 35, 0.9),  # 아래에서 올려다본 넓은 렌즈(_2: 윗선이 앞으로 올라가고 유리 너머 천장 팬) — IoU 0.931
    "p3": ((0.0, -1.0, 0.0), 120, 0.62),
    "p4": ((0.207, -0.971, -0.121), 85, 0.9),  # fit_camera.py(IoU+0.5·윤곽) 1.121
}
# 공식 사진은 각도마다 따로 조명해 찍었다 — 뷰별 노출 보정. p2 사진 87 대 렌더 26 · p3 69 대 53
EXPOSURE = {"p2": 2.4, "p4": 1.6, "p3": 0.4}
if VIEWS:
    setup_render()
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_)
