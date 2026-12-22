"""XFX Swift RX 9070 XT — 손으로 깎은 정밀 모델(3D.md L3 다음 단계: 제품별 수작업 모델).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/xfx_swift_rx9070xt.py -- \\
        --out catch_capture/var/handmade/xfx-swift-rx9070xt [--views front,b1,b2,b3] [--samples 96] [--glb]

공식 치수(325 × 129 × 65 mm — 길이·쉬라우드 높이는 공식 정면 사진에서 잰 비, 두께는 공식 표)와 공식 사진 4장을 '보고' 읽은
모양으로 깎는다. 사진은 입히지 않는다(3D.md 4절) — 모든 면은 형상 + 재질(BSDF)이다. 판독 근거는 같은 폴더의 README.

좌표(mm, 블렌더 Z 위): X = 길이(0 = 브래킷 쪽, 325 = 끝) · Z = 높이(0 = PCIe 쪽 아랫모서리, 129 = 윗모서리) · Y = 두께(앞 팬 면 0 → 뒤 65).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F403


L, H, T = 325.0, 129.0, 65.0
FAN_X = (60.0, 162.5, 265.0)  # 정면 정사진: 첫 팬 중심 60.1mm, 세 팬은 같은 간격
FAN_Z = 64.5
FAN_R = 48.5  # 날개 끝
RING_IN, RING_OUT = 49.8, 53.5
HUB_R = 19.0
BLADES = 13
SHROUD_D = 14.0  # 앞 쉬라우드 깊이(앞면 판 + 옆벽)
FIN_Y0, FIN_Y1 = 15.0, 56.0
PCB_Y = 57.5
BP_Y = 60.0  # 백플레이트 안쪽 면
POWER_X = 0.55 * L  # 8핀 두 개 — 위 사진(B-3)·뒤 사진(B-2)에서 브래킷부터 약 55%

# ── 재질 ─────────────────────────────────────────────────────────────

M = {
    "shroud": mat("shroud", (0.006, 0.006, 0.006), 0.05, 0.45, 0.0),  # 새틴 — 거친 0.6 은 위 주광을 확산으로 받아 윗부분이 밝았다(차이 지도)
    "ring": mat("ring", (0.006, 0.0055, 0.005), 0.1, 0.55, 0.0),  # 공식 정면 테 15/255 — 광택이 센 0.3 은 47 로 떴다(색 맞추기 2차)
    "band": mat("band", (0.005, 0.005, 0.005), 0.05, 0.35, 0.3),  # 위·아래 띠 — 몸판보다 어두운 광택 검정(공식 38 대 몸판 48)
    "blade": mat("blade", (0.024, 0.023, 0.022), 0.0, 0.75),  # 공식 날개는 밝은 무광 회색 — 0.008 은 차이 지도에서 파랑(너무 어두움)
    "hub": mat("hub", (0.022, 0.022, 0.022), 0.0, 0.7),  # 공식 정면 허브 밝기 27/255 — 0.010 은 8 로 너무 검었다(색 맞추기 1차)
    "logo": mat("logo", (0.55, 0.56, 0.58), 0.6, 0.35),
    "fin": mat("fin", (0.17, 0.15, 0.13), 0.9, 0.5),  # 팬 틈의 핀은 어두운 청동빛(정면 사진) — 0.62 는 흰 줄로 떴다(색 맞추기 1차)
    "pipe": mat("pipe", (0.62, 0.60, 0.56), 1.0, 0.22),
    "backplate": mat("backplate", (0.015, 0.015, 0.016), 0.65, 0.42),
    "pcb": mat("pcb", (0.02, 0.022, 0.02), 0.1, 0.6),
    "gold": mat("gold", (0.42, 0.33, 0.16), 1.0, 0.38),  # 공식 사진의 어두운 올리브빛 금 — 0.80 은 베이지로 바램다(색 맞추기 6차)
    "steel": mat("steel", (0.62, 0.63, 0.64), 1.0, 0.3),
    "plastic": mat("plastic", (0.02, 0.02, 0.021), 0.0, 0.55),
    "xfx": mat("xfx", (0.95, 0.96, 1.0), 0.0, 0.4, 0.0, 6.0),
    "radeon": mat("radeon", (0.32, 0.33, 0.35), 0.5, 0.35),
}
# 날개·허브는 무광 사출 — 기본 반사 세기(0.5)로는 얕은 날개 옆면이 주광을 반사해 흰 줄로 반짝였다(4차 비교)
for _k in ("blade", "hub"):
    M[_k].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.12


# ── 앞 쉬라우드 ──────────────────────────────────────────────────────
# 앞면 판(4mm) — 팬 구멍 셋. 모서리는 둥글게(정면 사진의 몸통 모서리 반지름 약 4mm)
front = cube("shroud-front", 0, L, 0, 4, 0, H, M["shroud"], bevel=1.2)
for i, fx in enumerate(FAN_X):
    c = cyl(f"hole{i}", fx, 2, FAN_Z, RING_IN, 10, None)
    cut(front, c)
# 옆벽 — 위·아래·끝. 위 사진(B-3): 윗벽은 두껍고(글자가 새겨진 면) 끝 쪽은 비스듬히 잘려 핀이 드러난다
cube("shroud-top", 0, L, 0, SHROUD_D, H - 3.2, H, M["shroud"], bevel=0.8)
cube("shroud-bottom", 6, L - 4, 0, SHROUD_D - 4, 0, 3.0, M["shroud"], bevel=0.8)
# 끝 옆판은 앞쪽만 — 그 뒤로 핀이 드러난다(위 사진 B-3 왼쪽 끝). 가운데 작은 관통 구멍(정면 사진 오른쪽 끝)
end = cube("shroud-end", L - 3.2, L, 0, 6, 0, H, M["shroud"], bevel=0.8)
notch = cube("end-notch", L - 14, L - 8, -2, 8, 60, 68, None)
cut(front, notch)
# 끝 쪽 윗모서리 판 — 쉬라우드에서 백플레이트 쪽으로 넓어지는 사다리꼴. 빛나는 XFX 가 여기 있다(위 사진 B-3)
me_cap = bpy.data.meshes.new("end-cap")
bm = bmesh.new()
f_cap = bm.faces.new([bm.verts.new(v) for v in ((L - 78, 0, H), (L, 0, H), (L, 50, H), (L - 40, 50, H))])
bmesh.ops.extrude_face_region(bm, geom=[f_cap])
bm.to_mesh(me_cap)
bm.free()
cap = bpy.data.objects.new("end-cap", me_cap)
link(cap, M["shroud"])
sol_cap = cap.modifiers.new("solid", "SOLIDIFY")
sol_cap.thickness = 3.0
bev(cap, 0.6)
cube("shroud-start", 0, 3.2, 0, SHROUD_D, 18, H, M["shroud"], bevel=0.8)
# 위·아래 띠 — 앞면에서 2mm 도드라지고 양 끝이 비스듬히(정면 사진 위·아래의 사다리꼴 띠)
for name, z0, z1 in (("band-top", H - 11, H - 4), ("band-bottom", 4, 9)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    x0, x1, s = 44.0, 300.0, 10.0
    vs = [bm.verts.new(v) for v in ((x0, 0, z0), (x1, 0, z0), (x1 - s, 0, z1), (x0 + s, 0, z1))] if name == "band-top" else \
         [bm.verts.new(v) for v in ((x0 + s, 0, z0), (x1 - s, 0, z0), (x1, 0, z1), (x0, 0, z1))]
    f = bm.faces.new(vs)
    bmesh.ops.extrude_face_region(bm, geom=[f])
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    link(o, M["band"])
    sol = o.modifiers.new("solid", "SOLIDIFY")
    sol.thickness = 2.0
    sol.offset = 1.0
    o.location.y = -0.01
    bev(o, 0.5)
# 가는 이음선(정면 양 끝의 가로선) — 얕은 홈
for zc in (H * 0.66, H * 0.34):
    for x0, x1 in ((2, 10), (L - 10, L - 2)):
        cube(f"seam{x0}-{zc:.0f}", x0, x1, -0.05, 0.4, zc - 0.25, zc + 0.25, M["ring"])


# ── 팬 ───────────────────────────────────────────────────────────────

def blade_mesh(name):
    """한 장 — 뿌리는 좁고 끝은 넓게, 끝으로 갈수록 휘어 넘어간다(스윕). 받음각은 뿌리 30° → 끝 18°"""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows, cols = 10, 5
    grid = []
    for i in range(rows + 1):
        t = i / rows
        r = HUB_R - 1 + (FAN_R - HUB_R + 1) * t
        width = math.radians(16 + 10 * t)  # 각폭 — 넓은 노 모양이되 날개 사이 틈로 핀이 보일 만큼(19+12 는 격쳐 보였다 — 3차 비교)
        sweep = math.radians(13 * t)  # 끝으로 갈수록 회전 방향 뒤로 — 28° 는 블로어처럼 보였다
        pitch = math.radians(34 - 10 * t)
        row = []
        for j in range(cols + 1):
            u = j / cols - 0.5
            a = sweep + u * width
            depth = -u * (r * width) * math.tan(pitch) * 0.9  # 앞전은 앞으로, 뒷전은 뒤로
            row.append(bm.verts.new((r * math.cos(a), depth, r * math.sin(a))))
        grid.append(row)
    for i in range(rows):
        for j in range(cols):
            bm.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    sol = o.modifiers.new("solid", "SOLIDIFY")
    sol.thickness = 0.8
    sol.offset = 0
    return o


# 날개 회전 위치 — 사이트에서는 돌아가는 자세 변수. 공식 정면 사진과 맞춰 세부 비교가 날개 각도에 흔들리지 않게(13장 → 27.7° 주기)
PHASE = math.radians(float(opt("--phase", "15.8")))  # 27.7° 범위 7단계 중 정면 세부 상관 최고(0.361)
for i, fx in enumerate(FAN_X):
    fy = 9.0
    # 테(광택) — 앞면에서 1.5mm 도드라진 둥근 고리
    ring = cyl(f"ring{i}", fx, 0.4, FAN_Z, RING_OUT, 4.0, M["ring"])
    cut(ring, cyl(f"ringcut{i}", fx, 0.4, FAN_Z, RING_IN, 8, None))
    bev(ring, 0.8, 3)
    hub = cyl(f"hub{i}", fx, fy, FAN_Z, HUB_R, 11, M["hub"], verts=64)
    bev(hub, 0.6, 2)  # 둥글게 크게 깎으면 광택 공처럼 보인다 — 실물은 평평한 무광 원판
    cyl(f"hubcap{i}", fx, fy - 5.6, FAN_Z, HUB_R - 1.5, 0.4, M["hub"], verts=64)
    # 'X' 로고 — 허브 앞면 오른쪽 아래(정면 사진)
    text(f"hubx{i}", "X", 6.5, M["logo"], (fx + 7.5, fy - 5.9, FAN_Z - 1.0), (90, 0, 0), extrude=0.15)
    for k in range(BLADES):
        b = blade_mesh(f"blade{i}-{k}")
        link(b, M["blade"], smooth=True)
        b.location = (fx, fy, FAN_Z)
        b.rotation_euler = (0, -2 * math.pi * k / BLADES - i * 0.4 + PHASE, 0)
    # 모터 지지대 3개 — 뒤쪽
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.5
        s = cube(f"strut{i}-{k}", -2, 2, 0, 3, 0, FAN_R, M["plastic"])
        s.location = (fx, 15.5, FAN_Z)
        s.rotation_euler = (0, a, 0)


# ── 방열판(핀·히트파이프) ─────────────────────────────────────────────
# 핀 — 0.4mm 판을 1.8mm 간격으로(정면 사진 팬 구멍 안의 세로줄, 위 사진의 드러난 핀). 전원 단자 자리는 비운다
FIN_PITCH = 1.4  # 1.8 은 뒤 창으로 앞 팬이 비쳤다 — 실물 핀은 촘촘해 안이 안 보인다(2차 비교)
for nm, x0, x1 in (("fin", 8, POWER_X - 22), ("fin2", POWER_X + 22, L - 6)):
    f_ = cube(nm, 0, 0.5, FIN_Y0, FIN_Y1, 4, H - 4, M["fin"])
    f_.location.x = x0
    a_ = f_.modifiers.new("arr", "ARRAY")
    a_.count = int((x1 - x0) / FIN_PITCH)
    a_.use_relative_offset = False
    a_.use_constant_offset = True
    a_.constant_offset_displace = (FIN_PITCH, 0, 0)
# 핀을 잇는 받침(전원 단자 자리) + 단자 쪽 막힌 블록
cube("fin-mid", POWER_X - 22, POWER_X + 22, FIN_Y0 + 2, FIN_Y1, 4, H - 16, M["fin"])
# 히트파이프 6개 — 핀을 가로지르고 브래킷 쪽 아래에서 U 자로 나온다(뒤 사진 B-2 아래)
for k in range(6):
    z = 18 + k * 17
    y = 24 + (k % 2) * 16
    cyl(f"pipe{k}", L / 2 - 6, y, z, 3.0, L - 30, M["pipe"], axis="x", verts=24)
    tor = bpy.data.meshes.new(f"bend{k}")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=False, segments=24, radius=3.0)
    bm.to_mesh(tor)
    bm.free()
    bend = bpy.data.objects.new(f"bend{k}", tor)
    link(bend, M["pipe"], smooth=True)
    scr = bend.modifiers.new("screw", "SCREW")
    scr.angle = math.pi
    scr.screw_offset = 0
    scr.axis = "Y"
    scr.steps = 24
    bend.location = (12, y, z + 8.5)
    bend.rotation_euler = (math.radians(90), 0, 0)


# ── PCB·PCIe·백플레이트 ──────────────────────────────────────────────
# PCB 는 플로스루 창 앞에서 끝난다 — 끝까지 깔면 창이 판으로 막혔다(1차 비교)
cube("pcb", 2, L - 114, PCB_Y, PCB_Y + 1.6, 2, H - 8, M["pcb"])
cube("pcie", 50.6, 50.6 + 81.2, PCB_Y, PCB_Y + 1.6, -8, 0.5, M["gold"])
cube("pcie-key", 50.6 + 11.6, 50.6 + 13.6, PCB_Y - 0.1, PCB_Y + 1.7, -8.5, -1, M["pcb"])
bp = cube("backplate", 1, L - 1, BP_Y, BP_Y + 2.2, 1, H - 1, M["backplate"], bevel=0.8)
# 플로스루 창 — 끝 쪽 약 1/3, 둥근 모서리(뒤 사진)
win = cube("bp-window", L - 112, L - 10, BP_Y - 2, BP_Y + 4, 12, H - 12, None)
bev(win, 6, 4)
cut(bp, win)
win.hide_render = True
# 통풍 슬롯 — 브래킷 쪽 아래 세로줄
for k in range(14):
    s = cube(f"bp-slot{k}", 6 + k * 3.2, 7.4 + k * 3.2, BP_Y - 2, BP_Y + 4, 4, 26, None)
    cut(bp, s)
# 회로처럼 꺾이는 홈 무늬 — 위로 0.5mm 도드라진 띠 14줄이 브래킷 쪽에서 출발해 가운데에서 비스듬히 꺾인다
for k in range(18):
    zb = 28 + k * 4.6
    pts = [(40, zb), (78 + k * 2.2, zb), (98 + k * 2.2, zb + 16 - k * 0.6), (148 + k * 1.4, zb + 16 - k * 0.6), (166 + k * 1.4, zb + 3 - k * 0.2), (L - 118, zb + 3 - k * 0.2)]
    cu = bpy.data.curves.new(f"groove{k}", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.8
    cu.bevel_resolution = 2
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, (x, z) in zip(sp.points, pts):
        p.co = (x, BP_Y + 2.3, min(z, H - 14), 1)
    link(bpy.data.objects.new(f"groove{k}", cu), M["backplate"])


# ── 브래킷·단자 ──────────────────────────────────────────────────────
slots_w = 3.5 * 20.32
br = cube("bracket", -1.0, 0, -2, slots_w - 2, -10, 110, M["steel"], bevel=0.3)
for k, (z0, z1) in enumerate(((8, 21), (26, 39), (44, 57), (62, 77))):  # DP 셋 + HDMI
    port = cube(f"port{k}", -3, 2, PCB_Y - 9, PCB_Y - 2, z0, z1, None)
    cut(br, port)
    cube(f"portin{k}", -0.6, 6, PCB_Y - 8.5, PCB_Y - 2.5, z0 + 0.6, z1 - 0.6, M["plastic"])
for k in range(7):
    for j in range(3):
        v = cube(f"vent{k}-{j}", -3, 2, 6 + j * 9, 12 + j * 9, 84 + k * 3.4, 85.6 + k * 3.4, None)
        cut(br, v)
# 8핀 두 개 — 윗모서리 가운데, 핀 사이 움푹한 자리
for k in range(2):
    x = POWER_X - 11 + k * 22.5
    box = cube(f"8pin{k}", x - 10, x + 10, 28, 44, H - 14, H - 2, M["plastic"], bevel=0.4)
    for r in range(2):
        for c in range(4):
            hole = cube(f"8pinh{k}-{r}-{c}", x - 8.4 + c * 4.2, x - 5.4 + c * 4.2, 30 + r * 6.5, 34 + r * 6.5, H - 6, H, None)
            cut(box, hole)


# ── 글자(공식 사진에서 읽은 글자 — 우리 글꼴) ─────────────────────────
# 'XFX' — 윗모서리 끝 쪽, 흰색으로 빛난다 / 'RADEON' — 윗모서리 브래킷 쪽, 어둡게 새김
text("XFX", "XFX", 15, M["xfx"], (L - 30, 24, H + 0.05), (0, 0, 0), extrude=0.3)
text("RADEON", "RADEON", 8.5, M["radeon"], (62, SHROUD_D / 2 + 1, H + 0.05), (0, 0, 0), extrude=0.2)


# ── 내보내기·렌더 ────────────────────────────────────────────────────
finish()
MODEL_ID = "xfx-swift-rx9070xt"
ORIGIN = (0.0, PCB_Y, 0.0)  # 사이트 원점 규약(README 5절) — 브래킷 면 · PCIe 쪽 아랫모서리 · PCB 의 팬 쪽 면
if "--glb" in args:
    export_glb(OUT / "model.glb", ORIGIN)
if "--publish" in args:
    publish("gpu", [MODEL_ID], MODEL_ID, ORIGIN)

POSE = {"front": (0, 0, 0), "b1": (0, -90, 0), "b2": (0, -90, 0), "b3": (-90, 0, 180)}  # 공식 사진의 놓임새 — b1·b2 는 세로(브래킷이 아래)
CAM = {  # 카메라 방향(물체 가운데에서), 화각, 거리 계수(경계 구 반지름은 두께까지 들어 있어 그대로 쓰면 절반 크기로 찍혔다)
    "front": ((0.0, -1.0, 0.0), 120, 0.62),
    "b1": ((-0.55, -1.0, 0.18), 85, 0.88),
    "b2": ((-0.45, 1.0, 0.12), 85, 0.88),
    "b3": ((-0.458, -0.702, 0.546), 85, 0.72),  # fit_camera.py: IoU 0.703 → 0.943
}
# 공식 사진은 각도마다 따로 조명해 찍었다 — 뷰별 노출 보정(스톱). b2 사진 평균 밝기 38 대 렌더 9.5(검은 금속 백플레이트)
EXPOSURE = {"b1": 0.7, "b2": 1.8, "b3": 1.1}  # b1 사진 31.6 대 19.3 · b3 30.1 대 13.8
if VIEWS:
    setup_render()
    base_exposure = scene.view_settings.exposure
    for v in VIEWS:
        d_, lens, k_ = CAM[v]
        scene.view_settings.exposure = base_exposure + EXPOSURE.get(v, 0.0)
        shoot(v, d_, lens, k_, rotation_deg=POSE[v])
