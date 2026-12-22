"""DEEPCOOL AG400 G2 — 손으로 깎은 정밀 모델(README 순서).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/deepcool_ag400_g2.py -- \\
        --out catch_capture/var/handmade/deepcool-ag400-g2 [--views p1,p2,p3,p4] [--samples 96] [--glb] [--publish]

공식 치수 125(폭) × 92(깊이) × 152(높이) mm, 히트파이프 4개, 120 mm 팬(models/cooler-air-single.json).
공식 갤러리(cdn.deepcool.com …/AG400_G2/Gallery/800X800/01~04.jpg)를 보고 읽은 숫자 — 사진은 입히지 않는다.
  01 앞 왼쪽 3/4 · 02 앞 오른쪽 3/4 · 03 바닥(뒤집어 찍음) · 04 뒤 왼쪽 3/4

좌표(mm, 블렌더 Z 위): X = 폭(가운데 0) · Y = 깊이(CPU 가운데 0, 앞 팬 쪽이 −Y) · Z = 높이(CPU 에 닿는 바닥 면 0).
사이트 원점 규약(README 5절)도 같다 — CPU 가운데 · 바닥 면.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403

W, D, HT = 125.0, 92.0, 152.0
FAN = 120.0
FAN_T = 25.0
STACK_W = 120.0
STACK_D = 62.5  # 공식 깊이 92 = 클립 앞끝 ~ 덮개 뒤끝(check_dims 1차: 52 로는 81.5 mm)
STACK_Y = 6.0  # 핀 묶음 가운데 — 팬이 앞에 붙어 무게중심이 CPU 앞쪽이 되지 않게 조금 뒤로(01·02 사진의 바닥 블록 위치)
STACK_Z0, STACK_Z1 = 32.0, 148.0
COVER_T = 4.0
FIN_T, FIN_PITCH = 0.4, 1.9  # 04: 핀이 촘촘 — 2.3 은 간격이 넓어 보였다(채점 1차)
FAN_Y1 = STACK_Y - STACK_D / 2 - 2.0  # 팬 뒷면
FAN_Y0 = FAN_Y1 - FAN_T  # 팬 앞면
FAN_Z = STACK_Z1 - 4.0 - FAN / 2  # 04: 위에서 본 뒤 사진에 팬이 덮개 위로 안 보인다 — 핀 위끝보다 4 mm 낮다. 정면(02): 팬 위끝 = 덮개 아래 모서리(핀 위끝 148). 150 이면 뒤 사진(04)에서 덮개 위로 팬이 보였다
HUB_R = 14.5  # 02: 허브 지름 ≈ 팬 폭의 24%
BLADES = 7
PIPE_R = 3.0
PIPE_TOP_X = (-42.0, -14.0, 14.0, 42.0)  # 핀 안에서 퍼진 자리(02·04)
PIPE_BASE_X = (-12.0, -4.0, 4.0, 12.0)  # 바닥에서 모인 자리 — 8 mm 간격(03)

M = {
    # 밝은 스튜디오(핀이 은색으로 비치게)에서 사진 밝기가 나오는 값 — compare.py 2차: 평균색 사진 70 대 렌더 111~115(푸름)
    "fan": mat("fan", (0.024, 0.024, 0.024), 0.0, 0.55, spec=0.25),
    "blade": mat("blade", (0.012, 0.012, 0.012), 0.0, 0.5, spec=0.2),
    "pad": mat("pad", (0.030, 0.030, 0.030), 0.0, 0.7),
    "hub": mat("hub", (0.012, 0.012, 0.013), 0.0, 0.6, spec=0.15),  # 무광 검정 — 광택(coat 0.4)은 큰 조명판을 비춰 회색 원판처럼 보였다(02 윤곽 비교)
    "fin": mat("fin", (0.62, 0.63, 0.64), 1.0, 0.32),
    "cover": mat("cover", (0.020, 0.020, 0.020), 0.1, 0.62),
    "pipe": mat("pipe", (0.66, 0.65, 0.63), 1.0, 0.22),
    "alu": mat("alu", (0.58, 0.59, 0.60), 1.0, 0.36),
    "copper": mat("copper", (0.62, 0.36, 0.20), 1.0, 0.3),
    "steel": mat("steel", (0.45, 0.46, 0.47), 1.0, 0.3),
    "spring": mat("spring", (0.18, 0.18, 0.19), 1.0, 0.4),
    "logo": mat("logo", (0.30, 0.31, 0.32), 0.3, 0.45),
}


# ── 바닥: 구리 면 + 알루미늄 블록(위에 작은 핀) + 고정 막대·스프링 나사 ──────────
for x in PIPE_BASE_X:
    cube(f"contact{x:+.0f}", x - 3.6, x + 3.6, -19, 19, 0, 1.2, M["copper"])  # 히트파이프를 눌러 편 면(03)
cube("base-block", -20, 20, -20, 20, 1.2, 12, M["alu"], bevel=0.6)
for k in range(9):  # 블록 위 작은 핀(04)
    cube(f"base-fin{k}", -18, 18, -18 + k * 4.4, -17 + k * 4.4, 12, 20, M["alu"])
# 고정 막대 — 양쪽이 넓은 판(나사 구멍)으로 펼쳐진다(03: 폭 12 mm 막대로는 너무 가늘었다)
cube("mount-bar", -20, 20, -8, 8, 12, 15, M["alu"], bevel=0.5)
for s in (-1, 1):
    cube(f"mount-plate{s}", s * 20 if s > 0 else -54, 54 if s > 0 else -20, -14, 14, 12, 14.5, M["alu"], bevel=0.5)
for s in (-1, 1):
    cyl(f"screw{s}", s * 47, 0, 22, 2.2, 20, M["steel"], axis="z", verts=24)
    cyl(f"screwhead{s}", s * 47, 0, 31.5, 3.6, 2.0, M["steel"], axis="z", verts=32)
    coil = []
    for t in range(0, 7 * 24 + 1):
        a = t / 24 * 2 * math.pi
        coil.append((s * 47 + 3.8 * math.cos(a), 3.8 * math.sin(a), 16 + t / 24 * 2.0))
    poly_tube(f"spring{s}", coil, 0.6, M["spring"])


# ── 히트파이프 4개 — 바닥에서 모여 앞·뒤 다리로 올라가 핀 안에서 퍼진다 ─────────
for i, (xb, xt) in enumerate(zip(PIPE_BASE_X, PIPE_TOP_X)):
    for side in (-1, 1):
        y_leg = STACK_Y + side * 14.0
        pts = [(xb, side * 4.0, 3.0), (xb, side * 12.0, 4.0)]
        for t in range(1, 11):  # 바닥 → 다리로 휘어 오르며 벌어진다
            u = t / 10
            pts.append((xb + (xt - xb) * (u * u), side * 12.0 + (y_leg - side * 12.0) * math.sin(u * math.pi / 2), 4.0 + 30.0 * (1 - math.cos(u * math.pi / 2))))
        pts.append((xt, y_leg, STACK_Z1 - 1))
        poly_tube(f"pipe{i}{'f' if side < 0 else 'b'}", pts, PIPE_R, M["pipe"], res=3)


# ── 핀 묶음 — 넓은 판과 조금 좁은 판을 섞어 옆 가장자리가 계단(01·04) ───────────
n = int((STACK_Z1 - STACK_Z0) / FIN_PITCH)
# 03: 핀 묶음 넓은 면이 바둑판 무늬 — 칸(폭 30 × 높이 8장)마다 핀 가장자리가 번갈아 2 mm 들어간다(한 판으로 깎으면 바닥 사진 세부가 −0.10)
BLOCK, COLS = 8, 4
for row in range((n // 2 + BLOCK - 1) // BLOCK):
    cnt = min(BLOCK, n // 2 - row * BLOCK)
    for col in range(COLS):
        x0 = -STACK_W / 2 + col * STACK_W / COLS
        inset = 2.0 if (row + col) % 2 else 0.0
        f_ = cube(f"fin-a{row}-{col}", x0, x0 + STACK_W / COLS, STACK_Y - STACK_D / 2 + inset, STACK_Y + STACK_D / 2 - inset, 0, FIN_T, M["fin"])
        f_.location.z = STACK_Z0 + row * BLOCK * 2 * FIN_PITCH
        a_ = f_.modifiers.new("arr", "ARRAY")
        a_.count = cnt
        a_.use_relative_offset = False
        a_.use_constant_offset = True
        a_.constant_offset_displace = (0, 0, 2 * FIN_PITCH)
for nm, w_, d_, phase in (("fin-b", STACK_W - 5, STACK_D - 3, FIN_PITCH),):
    f_ = cube(nm, -w_ / 2, w_ / 2, STACK_Y - d_ / 2, STACK_Y + d_ / 2, 0, FIN_T, M["fin"])
    f_.location.z = STACK_Z0 + phase
    a_ = f_.modifiers.new("arr", "ARRAY")
    a_.count = n // 2
    a_.use_relative_offset = False
    a_.use_constant_offset = True
    a_.constant_offset_displace = (0, 0, 2 * FIN_PITCH)
# 덮개 — 검은 판, 네 모서리가 살짝 내려와 핀을 감싼다(01·04)
cov = cube("cover", -STACK_W / 2 - 1, STACK_W / 2 + 1, STACK_Y - STACK_D / 2 - 1, STACK_Y + STACK_D / 2 + 1, STACK_Z1, STACK_Z1 + COVER_T, M["cover"], bevel=0.8)
for sx in (-1, 1):
    for sy in (-1, 1):
        cube(f"cover-corner{sx}{sy}", sx * (STACK_W / 2 - 6) - 7, sx * (STACK_W / 2 - 6) + 7, STACK_Y + sy * (STACK_D / 2 - 3) - 4, STACK_Y + sy * (STACK_D / 2 - 3) + 4,
             STACK_Z1 - 2.5, STACK_Z1, M["cover"], bevel=0.5)  # 04: 모서리는 살짝만 내려온다
text("DEEPCOOL", "DEEPCOOL", 5.2, M["logo"], (-30, STACK_Y - STACK_D / 2 + 6, STACK_Z1 + COVER_T + 0.05), (0, 0, 0), extrude=0.1)


# ── 팬(앞) — 회색 사각 틀 + 모서리 패드 + 넓게 휘어 넘어가는 날개 7장 ───────────
# 틀은 앞뒤 판 + 네 모서리 기둥 — 옆이 뚫려 있다(01: 꽉 막힌 상자로 깎으면 두꺼운 상자처럼 보였다)
for nm, y0, y1 in (("fan-front", FAN_Y0, FAN_Y0 + 3.0), ("fan-back", FAN_Y1 - 2.4, FAN_Y1)):
    pl = cube(nm, -FAN / 2, FAN / 2, y0, y1, FAN_Z - FAN / 2, FAN_Z + FAN / 2, M["fan"])
    cut(pl, cyl(f"{nm}-hole", 0, (y0 + y1) / 2, FAN_Z, 57.5, 8, None))
    bev(pl, 0.6)
for sx in (-1, 1):
    for sz in (-1, 1):
        cx_, cz_ = sx * (FAN / 2 - 4.5), FAN_Z + sz * (FAN / 2 - 4.5)
        cube(f"fan-post{sx}{sz}", cx_ - 4.5, cx_ + 4.5, FAN_Y0, FAN_Y1, cz_ - 4.5, cz_ + 4.5, M["fan"], bevel=0.5)
cyl("fan-shell", 0, (FAN_Y0 + FAN_Y1) / 2, FAN_Z, 59.6, FAN_T - 6, M["fan"], verts=96)
cut(bpy.data.objects["fan-shell"], cyl("fan-shellcut", 0, (FAN_Y0 + FAN_Y1) / 2, FAN_Z, 58.4, FAN_T + 4, None))
lip = cyl("fan-lip", 0, FAN_Y0 - 0.6, FAN_Z, 59.0, 1.6, M["fan"])
cut(lip, cyl("fan-lipcut", 0, FAN_Y0 - 0.6, FAN_Z, 57.5, 4, None))
for sx in (-1, 1):
    for sz in (-1, 1):
        px, pz = sx * (FAN / 2 - 7.5), FAN_Z + sz * (FAN / 2 - 7.5)
        pad = cube(f"pad{sx}{sz}", px - 7.5, px + 7.5, FAN_Y0 - 1.2, FAN_Y1 + 1.2, pz - 7.5, pz + 7.5, M["pad"])
        cut(pad, cyl(f"padhole{sx}{sz}", px, (FAN_Y0 + FAN_Y1) / 2, pz, 2.4, FAN_T + 6, None, verts=24))
        bev(pad, 0.6)
hub = cyl("hub", 0, FAN_Y0 + 6, FAN_Z, HUB_R, 12, M["hub"], verts=64)
bev(hub, 0.8, 3)


def blade_mesh(name):
    """한 장 — 뿌리가 좁고 끝이 넓으며 회전 방향 뒤로 크게 휘어 넘어간다(01·02 사진의 넓은 날개 7장)"""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows, cols = 12, 6
    r_tip = 56.5
    grid = []
    for i in range(rows + 1):
        t = i / rows
        r = HUB_R - 1 + (r_tip - HUB_R + 1) * t
        width = math.radians(26 + 22 * t)
        sweep = math.radians(38 * t ** 1.3)
        pitch = math.radians(34 - 10 * t)
        row = []
        for j in range(cols + 1):
            u = j / cols - 0.5
            a = sweep + u * width
            depth = -u * (r * width) * math.tan(pitch) * 0.7
            row.append(bm.verts.new((r * math.cos(a), depth, r * math.sin(a))))
        grid.append(row)
    for i in range(rows):
        for j in range(cols):
            bm.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    sol = o.modifiers.new("solid", "SOLIDIFY")
    sol.thickness = 1.0
    sol.offset = 0
    return o


# 날개 회전 위치 — 팬은 사이트에서 돌아가므로 자세 변수다. 공식 정면 사진(02)과 같은 위치로 두면 세부 비교가 날개 각도에 흔들리지 않는다
PHASE = math.radians(float(opt("--phase", "12.9")))  # 정면(02) 세부 비교 — 0·12.9·25.7·38.6° 중 최고(허브 반지름 10·12·14.5 모두 같은 순위)
for k in range(BLADES):
    b = blade_mesh(f"blade{k}")
    link(b, M["blade"], smooth=True)
    b.location = (0, (FAN_Y0 + FAN_Y1) / 2, FAN_Z)
    b.rotation_euler = (0, -2 * math.pi * k / BLADES + PHASE, 0)
for k in range(4):  # 모터 지지대(뒤)
    s_ = cube(f"strut{k}", -1.8, 1.8, 0, 2.4, 0, FAN / 2, M["fan"])
    s_.location = (0, FAN_Y1 - 2.4, FAN_Z)
    s_.rotation_euler = (0, math.pi / 4 + k * math.pi / 2, 0)

# 철사 클립 — 모서리 구멍에서 옆으로 나와 핀 묶음 옆 홈에 걸린다(01·02)
for sx in (-1, 1):
    for sz in (-1, 1):
        px, pz = sx * (FAN / 2 - 7.5), FAN_Z + sz * (FAN / 2 - 7.5)
        # 클립은 공식 폭 125 안에서 꺾인다(check_dims 1차: 팬 바깥 3 mm 에서 꺾으면 127.4 mm)
        poly_tube(f"clip{sx}{sz}", [(px, FAN_Y0 - 0.8, pz), (sx * (W / 2 - 0.8), FAN_Y0 - 0.8, pz), (sx * (W / 2 - 0.8), FAN_Y1 + 4, pz - sz * 6),
                                    (sx * (STACK_W / 2 + 0.8), FAN_Y1 + 14, pz - sz * 10)], 0.7, M["steel"])


# ── 마무리 ───────────────────────────────────────────────────────────
finish()
MODEL_IDS = ["deepcool-ag400-g2"]
if "--glb" in args:
    export_glb(OUT / "model.glb")
if "--publish" in args:
    publish("cooler", MODEL_IDS, "deepcool-ag400-g2")

CAM = {  # 공식 갤러리 01~04 와 같은 방향(물체 가운데에서 본 카메라), 화각, 거리 계수
    "p1": ((-0.766, -0.500, 0.405), 85, 0.95),  # fit_camera.py IoU 0.908 (팬 높이 148 수정 뒤)
    "p2": ((0.304, -0.949, -0.079), 85, 0.95),  # fit_camera.py: IoU 0.878 → 0.908
    "p3": ((-0.490, -0.371, 0.789), 85, 0.95),  # 팬 숨김(HIDE) 뒤 fit_camera IoU 0.830 → 0.866  # 뒤집어 놓고 위에서(POSE, 03 의 촬영 방식) — fit_camera IoU 0.826(각도가 아니라 모양 차이)
    "p4": ((-0.186, 0.875, 0.446), 35, 0.95),  # fit_camera.py(IoU+0.5·윤곽) 1.185 — 더 낮게
}
# 공식 사진은 각도마다 따로 조명해 찍었다 — 뷰별 노출 보정(스톱)
EXPOSURE = {"p1": 0.6, "p2": 0.6, "p3": 0, "p4": -0.6}
POSE = {"p3": (180, 0, 0)}  # 03 은 쿨러를 뒤집어(바닥이 위) 놓고 찍었다
# 03 은 팬을 떼고 방열판만 찍었다 — 사진에 없는 부품은 그 뷰에서만 숨긴다(모델은 그대로)
HIDE = {"p3": ("fan-", "pad", "hub", "blade", "strut", "clip")}
if VIEWS:
    # 흰 배경 제품 사진 — 밝은 환경광이어야 알루미늄 핀이 은색으로 비친다(1차: 검은 제품용 어두운 조명에서 핀이 까맣다)
    setup_render(exposure=0.0, env_strength=1.1)
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        hidden = [o for o in root.children_recursive if o.name.startswith(HIDE.get(v, ())) and not o.hide_render] if v in HIDE else []
        for o in hidden:
            o.hide_render = True
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_, rotation_deg=POSE.get(v, (0, 0, 0)))
        for o in hidden:
            o.hide_render = False
