"""3RSYS Socoool 쌍철봉(듀얼 타워·듀얼 팬) 계열 — 손으로 깎은 정밀 모델(README 순서).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/3rsys_socoool_dual.py -- \\
        --out catch_capture/var/handmade/3rsys-rc980n --model rc980n [--white] [--views p2,p3,p4] [--samples 96] [--glb] [--publish]

--model rc980n: 100(폭) × 118(깊이) × 137(높이) mm, 100 mm 팬 2개(공식 상품 페이지 3rsys.com it_id=1751344194 '가로 100 / 세로 118 / 높이 137').
공식 상품 사진(같은 페이지 rc980n_pwm_black_img_01~04) 02 앞 3/4 · 03 정면 · 04 옆면을 보고 읽은 숫자 — 사진은 입히지 않는다.
좌표·사이트 원점 규약은 deepcool_ag400_g2.py 와 같다: X = 폭(가운데 0) · Y = 깊이(앞 팬 쪽이 −Y) · Z = 높이(CPU 바닥 면 0).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

MODELS = {  # 폭, 깊이, 높이, 팬, 히트파이프 수, 제품 id(검정, 흰색)
    "rc980n": (100.0, 118.0, 137.0, 100.0, 6, ["3rsys-rc980n"], []),
}
KEY = opt("--model", "rc980n")
W, D, HT, FAN, PIPES, IDS, IDS_W = MODELS[KEY]
WHITE = "--white" in args
FAN_T = 25.0
TOWER_D = (D - 2 * FAN_T) / 2  # 04: 앞 팬 · 탑 · 가운데 팬 · 탑
COVER_T = 4.0
STACK_Z1 = HT - COVER_T
STACK_Z0 = HT - FAN - 2.0  # 03: 팬 아래끝 = 핀 아래끝
FAN_Z = STACK_Z1 - FAN / 2
Y_FAN1 = -D / 2  # 앞 팬 앞면
Y_T1 = Y_FAN1 + FAN_T
Y_FAN2 = Y_T1 + TOWER_D
Y_T2 = Y_FAN2 + FAN_T

body = (0.75, 0.75, 0.77) if WHITE else (0.015, 0.015, 0.016)
M = {
    "fan": mat("fan", body, 0.0, 0.55),
    "blade": mat("blade", body, 0.0, 0.5, spec=0.2),
    "fin": mat("fin", (0.70, 0.70, 0.72) if WHITE else (0.025, 0.025, 0.027), 0.6, 0.4),
    "cover": mat("cover", body, 0.3, 0.45),
    "pipe": mat("pipe", (0.70, 0.70, 0.72) if WHITE else (0.03, 0.03, 0.032), 0.8, 0.35),
    "base": mat("base", (0.6, 0.6, 0.62) if WHITE else (0.03, 0.03, 0.032), 0.8, 0.4),
    "logo": mat("logo", (0.9, 0.9, 0.92), 0.2, 0.4),
    "steel": mat("steel", (0.45, 0.46, 0.47), 1.0, 0.3),
}

# 핀 탑 두 개 — 촘촘한 핀 + 검은 덮개(02: 덮개 위 은색 띠·SOCOOOL 글자)
for t, y0 in enumerate((Y_T1, Y_T2)):
    f_ = cube(f"fin{t}", -W / 2, W / 2, y0, y0 + TOWER_D, 0, 0.4, M["fin"])
    f_.location.z = STACK_Z0
    a_ = f_.modifiers.new("arr", "ARRAY")
    a_.count = int((STACK_Z1 - STACK_Z0) / 1.8)
    a_.use_relative_offset = False
    a_.use_constant_offset = True
    a_.constant_offset_displace = (0, 0, 1.8)
    cube(f"cover{t}", -W / 2, W / 2, y0, y0 + TOWER_D, STACK_Z1, HT, M["cover"], bevel=0.8)
    cube(f"cover-strip{t}", -W / 2 + 2, W / 2 - 2, y0 + TOWER_D / 2 - 1.2, y0 + TOWER_D / 2 + 1.2, HT, HT + 0.05, M["steel"])
    text(f"cover-logo{t}", "SOCOOOL", 3.5, M["logo"], (-W / 2 + 18, y0 + 5, HT + 0.06), (0, 0, 0), extrude=0.05)

# 팬 두 개 — 사각 틀(모서리 구멍) + 날개 7장 + 둥근 허브 로고
def fan(name, y0):
    fr = cube(f"{name}-frame", -FAN / 2, FAN / 2, y0, y0 + FAN_T, FAN_Z - FAN / 2, FAN_Z + FAN / 2, M["fan"], bevel=1.0)
    cut(fr, cyl(f"{name}-hole", 0, y0 + FAN_T / 2, FAN_Z, FAN / 2 - 3, FAN_T + 4, None))
    hub = cyl(f"{name}-hub", 0, y0 + 6, FAN_Z, 14, 10, M["fan"], verts=64)
    bev(hub, 0.6, 2)
    ring = cyl(f"{name}-logo", 0, y0 + 0.9, FAN_Z, 6.5, 0.3, M["logo"], verts=48)
    cut(ring, cyl(f"{name}-logocut", 0, y0 + 0.9, FAN_Z, 5.0, 1, None, verts=48))
    for k in range(7):
        b = cube(f"{name}-blade{k}", 14, FAN / 2 - 4, -1, 1, -9, 9, M["blade"])
        b.location = (0, y0 + FAN_T / 2, FAN_Z)
        b.rotation_euler = (0, -2 * math.pi * k / 7, 0)
        b.data.transform(__import__("mathutils").Matrix.Rotation(math.radians(28), 4, "X"))


fan("fan1", Y_FAN1)
fan("fan2", Y_FAN2)

# 히트파이프 U 자 여섯 개(03) · 바닥 블록 · 고정 막대
for i in range(PIPES):
    xb = -12.5 + i * 5
    xt = -W / 2 + 10 + i * (W - 20) / (PIPES - 1)
    for t, yc in enumerate((Y_T1 + TOWER_D / 2, Y_T2 + TOWER_D / 2)):
        pts = [(xb, 0, 4), (xb + (xt - xb) * 0.3, yc * 0.4, 14), (xt, yc, STACK_Z0 - 2), (xt, yc, STACK_Z1 - 1)]
        poly_tube(f"pipe{i}-{t}", pts, 3.0, M["pipe"], res=3)
cube("base", -20, 20, -20, 20, 0, 10, M["base"], bevel=1.0)
cube("base-top", -16, 16, -16, 16, 10, 16, M["base"], bevel=0.8)
cube("mount-bar", -40, 40, -5, 5, 10, 13, M["steel"], bevel=0.5)
for s in (-1, 1):
    cyl(f"screw{s}", s * 36, 0, 20, 2.2, 16, M["steel"], axis="z", verts=24)

finish()
if "--glb" in args:
    export_glb(OUT / "model.glb")
if "--publish" in args:
    publish("cooler", IDS_W if WHITE else IDS, f"3rsys-{KEY}" + ("-white" if WHITE else ""))

CAM = {
    "p2": ((-0.6, -0.75, 0.35), 85, 0.95),
    "p3": ((0.0, -1.0, 0.05), 120, 0.7),
    "p4": ((1.0, 0.0, 0.0), 120, 0.7),
}
EXPOSURE = {}
if VIEWS:
    setup_render(exposure=0.0, env_strength=1.1)
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_)
