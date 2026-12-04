"""블렌더 실사 렌더 — export_glb.py 가 내보낸 3D 파일을 사진처럼 그린다.

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/render.py -- \\
        --glb catch_capture/var/renders/glb/gpu.glb --kind gpu --out jd-viewer/public/hardware/renders/x --views hero,side,detail

무엇을 더하나(뷰어의 실시간 3D 에는 없는 것):
  · 빛 따라 그리기(Cycles 경로 추적) — 튕기는 빛·부드러운 그림자·유리 반사. RTX 그래픽카드(OptiX)로 그리고 잡티를 지운다(디노이즈)
  · 모서리 둥글리기 — 모든 재질에 Bevel 셰이더(반지름 1.2mm)를 걸어 '상자 모서리'를 실제 접은 철판·사출 플라스틱처럼
  · 재질 바꾸기 — 뷰어가 붙인 재질 이름으로 찾아 실사 재질로: glass(진짜 유리) · perforated(구멍 뚫린 판) · rgb-ring/light(발광) ·
    lit-blade(빛이 비치는 반투명 날개)
  · 스튜디오 조명 — 블렌더에 들어 있는 studio.exr(환경광) + 큰 소프트박스 둘 + 바닥 그림자만 받는 판(배경은 투명)
보는 방향은 '사진에 찍히는 면'이 앞(-Y)을 보게 부품을 돌린 뒤 정한다(뷰어 HardwarePartView3D 의 POSE 와 같은 뜻).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name: str, default: str | None = None) -> str | None:
    return args[args.index(name) + 1] if name in args else default


GLB = str(Path(opt("--glb", "")).resolve())
import time
T0 = time.time()
def tick(what: str):
    print(f"[render] {time.time() - T0:6.1f}s {what}")
KIND = opt("--kind", "build")
OUT = Path(opt("--out", ".")).resolve()  # 상대 경로는 블렌더가 설치 폴더 기준으로 풀어 버린다(쓰기 실패)
VIEWS = (opt("--views", "hero,side,detail") or "hero").split(",")
SAMPLES = int(opt("--samples", "160"))
RES = (int(opt("--w", "1400")), int(opt("--h", "1000")))
MOOD = opt("--mood", "studio")  # studio | rgb
TURN = int(opt("--turn", "0"))  # 360° 돌려보기 장 수(0 = 안 그림). 36 이면 10° 마다
# AI(사진 → 3D) 결과처럼 크기가 제멋대로인 모델 — 가장 긴 변을 공식 치수(mm)에 맞춘다. 이때는 mm→m 축소를 하지 않는다
FIT_MM = float(opt("--fit", "0"))
# 공식 치수 세 축(가로 L · 세로 H · 두께 T, mm) — AI 3D 는 앞·뒤 사진만 보면 두께를 몰라(성능 재기: 65mm 를 285mm 로 만들었다)
# 축마다 공식 숫자에 맞춘다. 추측이 아니라 제조사가 낸 치수다. 블렌더 축: X = 길이, Z = 높이, Y = 두께(정면이 -Y)
DIMS = [float(v) for v in opt("--dims", "").split(",") if v] if opt("--dims") else []


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def gpu_setup(scene):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == kind]
            if devs:
                for d in prefs.devices:
                    d.use = d.type == kind
                scene.cycles.device = "GPU"
                print(f"[render] GPU {kind}: {', '.join(d.name for d in devs)}")
                break
        except TypeError:
            continue
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.render.resolution_x, scene.render.resolution_y = RES
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.quality = 88
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - High Contrast"
    # 비교(공식 사진 옆)에서 검은 쉬라우드·팬이 회색으로 떴다 — 노출을 내려 검은 플라스틱이 검게
    scene.view_settings.exposure = -0.8


# ── 재질 ─────────────────────────────────────────────────────────────

def principled(mat):
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def add_bevel(mat, radius=0.0012):
    """모서리 둥글리기 — 셰이더의 Bevel 노드를 법선에. 기하는 그대로라 무겁지 않다"""
    p = principled(mat)
    if not p or p.inputs["Normal"].is_linked:
        return
    nt = mat.node_tree
    bev = nt.nodes.new("ShaderNodeBevel")
    bev.inputs["Radius"].default_value = radius
    bev.samples = 6
    nt.links.new(bev.outputs["Normal"], p.inputs["Normal"])


def make_glass(mat):
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    g = nt.nodes.new("ShaderNodeBsdfPrincipled")
    g.inputs["Base Color"].default_value = (0.55, 0.6, 0.65, 1)
    g.inputs["Roughness"].default_value = 0.02
    g.inputs["IOR"].default_value = 1.52
    g.inputs["Transmission Weight"].default_value = 1.0
    nt.links.new(g.outputs["BSDF"], out.inputs["Surface"])


def make_perforated(mat):
    """구멍 뚫린 판 — 4mm 구멍, 7mm 간격. 물체 좌표(미터)의 3D 보로노이로 구멍 자리를 찍어 투명하게"""
    nt = mat.node_tree
    p = principled(mat)
    base = p.inputs["Base Color"].default_value[:] if p else (0.02, 0.02, 0.025, 1)
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 140.0
    vor.inputs["Randomness"].default_value = 0.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)  # 구멍(가운데 가까움) → 투명
    ramp.color_ramp.elements[1].position = 0.30
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    metal = nt.nodes.new("ShaderNodeBsdfPrincipled")
    metal.inputs["Base Color"].default_value = base
    metal.inputs["Metallic"].default_value = 0.2
    metal.inputs["Roughness"].default_value = 0.55
    hole = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ramp.outputs["Color"], mix.inputs["Fac"])
    nt.links.new(hole.outputs["BSDF"], mix.inputs[1])
    nt.links.new(metal.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def make_emission(mat, strength, use_vertex_color=False):
    nt = mat.node_tree
    p = principled(mat)
    col = p.inputs["Base Color"].default_value[:] if p else (1, 1, 1, 1)
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    if use_vertex_color:
        attr = nt.nodes.new("ShaderNodeVertexColor")
        nt.links.new(attr.outputs["Color"], em.inputs["Color"])
    else:
        em.inputs["Color"].default_value = col
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def make_lit_blade(mat):
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (0.9, 0.92, 0.97, 1)
    p.inputs["Roughness"].default_value = 0.35
    p.inputs["Transmission Weight"].default_value = 0.6
    p.inputs["Emission Color"].default_value = (0.7, 0.75, 1.0, 1)
    p.inputs["Emission Strength"].default_value = 0.6 if MOOD == "rgb" else 0.15
    nt.links.new(p.outputs["BSDF"], out.inputs["Surface"])


def round_edges(objs):
    """실루엣까지 둥글게 — 셰이더 Bevel 은 빛만 둥글게 보이게 해서 윤곽선은 여전히 각졌다(비교에서 '상자'로 보였다).
    면이 적은 물체(판·상자)에 기하 Bevel 을 건다. 단위는 물체 안 좌표(mm) — 피벗이 0.001 로 줄인다."""
    for o in objs:
        if o.type != "MESH" or len(o.data.polygons) > 4000 or len(o.data.polygons) < 6:
            continue
        if any(s.material and s.material.name.split(".")[0] in ("rgb-ring", "mark-text", "perforated", "glass") for s in o.material_slots):
            continue
        m = o.modifiers.new("round", "BEVEL")
        m.width = 0.9
        m.segments = 3
        m.limit_method = "ANGLE"
        m.angle_limit = math.radians(40)
        m.harden_normals = True
        m.use_clamp_overlap = True


def fix_materials():
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        name = mat.name.split(".")[0]
        if name == "glass":
            make_glass(mat)
        elif name == "perforated":
            make_perforated(mat)
        elif name == "rgb-ring":
            make_emission(mat, 12 if MOOD == "rgb" else 4, use_vertex_color=True)
        elif name == "light":
            make_emission(mat, 10 if MOOD == "rgb" else 3)
        elif name == "lit-blade":
            make_lit_blade(mat)
        elif name == "mark-text":
            mat.blend_method = "BLEND" if hasattr(mat, "blend_method") else None
        else:
            add_bevel(mat)


# ── 장면 ─────────────────────────────────────────────────────────────

# 사진에 찍히는 면이 앞(-Y)을 보게 — glTF(y 위) → 블렌더(z 위)로 바뀐 뒤의 축 기준
POSE = {
    "gpu": (-90, 0, 0),  # 팬 면(아래 -Z) → -Y. 제조사 사진처럼 세워(길이가 세로) 찍는다
    "mainboard": (0, 0, 90),  # 부품 면(-X) → -Y
    "ram": (0, 0, 90),
    "cpu": (0, 0, 90),
    "ssd": (0, 0, 90),
    "case": (0, 0, 40),  # 유리 옆판 + 앞판 3/4
    "build": (0, 0, 40),
    "cooler": (0, 90, 0),  # 베이스(보드 쪽 +X)를 아래로 — 제조사 사진은 쿨러를 세워(베이스가 바닥) 찍는다. 앞 팬은 -Y 그대로
    "psu": (0, 0, 30),
}


def import_glb(path: str):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new("pivot", None)
    bpy.context.scene.collection.objects.link(root)
    for o in new:
        if o.parent is None:
            o.parent = root
    root.scale = (0.001, 0.001, 0.001)  # 뷰어는 1 = 1mm, glTF 는 1 = 1m
    if FIT_MM:
        root.scale = (1, 1, 1)
        bpy.context.view_layer.update()
        lo0, hi0 = bbox(new)
        k = (FIT_MM / 1000) / max(hi0 - lo0)
        root.scale = (k, k, k)
    if DIMS:
        root.scale = (1, 1, 1)
        bpy.context.view_layer.update()
        lo0, hi0 = bbox(new)
        ext = hi0 - lo0
        root.scale = (DIMS[0] / 1000 / ext.x, DIMS[2] / 1000 / ext.y, DIMS[1] / 1000 / ext.z)
    r = POSE.get(KIND, (0, 0, 0))
    root.rotation_euler = tuple(math.radians(v) for v in r)
    bpy.context.view_layer.update()
    # 가운데로, 바닥에 놓기
    lo, hi = bbox(new)
    c = (lo + hi) / 2
    root.location = Vector((-c.x, -c.y, -lo.z))
    bpy.context.view_layer.update()
    return new


def bbox(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def studio(scene, size: float):
    world = bpy.data.worlds.new("studio")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    exr = Path(bpy.utils.system_resource("DATAFILES")) / "studiolights" / "world" / ("night.exr" if MOOD == "rgb" else "studio.exr")
    env.image = bpy.data.images.load(str(exr))
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = 0.08 if MOOD == "rgb" else 0.3
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    # 소프트박스 — 왼쪽 위 큰 것(주광) + 오른쪽 뒤 가는 것(윤곽광)
    def area(name, loc, energy, sx, sy):
        light = bpy.data.lights.new(name, "AREA")
        light.energy = energy
        light.shape = "RECTANGLE"
        light.size, light.size_y = sx, sy
        o = bpy.data.objects.new(name, light)
        o.location = loc
        scene.collection.objects.link(o)
        tr = o.constraints.new("TRACK_TO")
        tr.target = target
        tr.track_axis = "TRACK_NEGATIVE_Z"
        tr.up_axis = "UP_Y"
    k = 0.15 if MOOD == "rgb" else 1.0
    # 1차 렌더에서 검은 쉬라우드가 회색으로 떴다(빛이 4배쯤 셌다) — 검은 플라스틱이 검게 남는 세기로
    area("key", (-size * 1.6, -size * 1.8, size * 1.9), 220 * size * size * k, size * 1.6, size * 1.2)
    area("rim", (size * 1.8, size * 1.2, size * 1.4), 160 * size * size * k, size * 0.4, size * 1.8)
    area("fill", (size * 1.5, -size * 1.6, size * 0.6), 50 * size * size * k, size, size)
    # 바닥 — 그림자만 받는다(배경은 투명이라 화면 바탕 위에 얹힌다)
    bpy.ops.mesh.primitive_plane_add(size=size * 12, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.is_shadow_catcher = True


def rgb_lights(scene):
    """RGB 모드 — 발광 재질이 붙은 물체 자리에 색 점광을 둔다(케이스 안을 물들인다)"""
    seen: list[Vector] = []
    for o in scene.objects:
        if o.type != "MESH" or not o.material_slots:
            continue
        if not any(s.material and s.material.name.split(".")[0] == "rgb-ring" for s in o.material_slots):
            continue
        p = o.matrix_world.translation.copy()
        if any((p - q).length < 0.05 for q in seen):
            continue
        seen.append(p)
    for i, p in enumerate(seen[:10]):
        light = bpy.data.lights.new(f"rgb{i}", "POINT")
        h = i / max(1, len(seen[:10]))
        import colorsys
        light.color = colorsys.hsv_to_rgb(h, 0.8, 1.0)
        light.energy = 6
        light.shadow_soft_size = 0.0  # 크기가 있으면 카메라에 공으로 찍힌다(1·2차 RGB 렌더)
        o = bpy.data.objects.new(f"rgb{i}", light)
        o.location = p * 0.92
        o.visible_camera = False  # 1차 RGB 렌더에서 빛 자체가 흰 공으로 찍혔다 — 빛은 비추기만 한다
        scene.collection.objects.link(o)


VIEW_DIR = {
    "hero": (-0.45, -1.0, 0.35),  # 앞 왼쪽 살짝 위 — 제품 사진의 흔한 각
    "side": (-1.0, -0.25, 0.2),
    "top": (-0.3, -0.6, 1.0),
    "detail": (-0.35, -1.0, 0.25),  # 가까이(거리 0.55배)
    "front": (0.0, -1.0, 0.08),
    # 공식 사진과 같은 각도로 견줄 때(성능 재기) — 정면·뒤·정측면은 원근을 줄인 똑바른 방향
    "ortho_front": (0.0, -1.0, 0.0),
    "ortho_back": (0.0, 1.0, 0.0),
    "ortho_left": (-1.0, 0.0, 0.0),
    "ortho_right": (1.0, 0.0, 0.0),
    "ortho_top": (0.0, -0.02, 1.0),
}


def shoot(scene, objs, view: str, out: Path):
    lo, hi = bbox(objs)
    c = (lo + hi) / 2
    radius = (hi - lo).length / 2
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 70
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    d = Vector(VIEW_DIR.get(view, VIEW_DIR["hero"])).normalized()
    # 세로 화각 기준(가로가 긴 그림이라 세로가 더 좁다) — 1차 렌더에서 위가 잘렸다
    aspect = RES[0] / RES[1]
    fov = 2 * math.atan(36 / aspect / 2 / cam_data.lens)
    dist = radius / math.sin(fov / 2) * (0.6 if view == "detail" else 1.15)
    cam.location = c + d * dist
    tr = cam.constraints.new("TRACK_TO")
    tr.target = target
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"
    if view == "detail":
        # 가까이 — 얕은 초점(배경 흐림)
        cam_data.dof.use_dof = True
        cam_data.dof.focus_object = target
        cam_data.dof.aperture_fstop = 2.8
    scene.render.filepath = str(out / f"{view}{'' if MOOD == 'studio' else '-' + MOOD}.webp")
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam)
    print(f"[render] {scene.render.filepath}")


reset()
scene = bpy.context.scene
gpu_setup(scene)
objs = import_glb(GLB)
tick("불러옴")
round_edges(objs)
fix_materials()
lo, hi = bbox(objs)
target = bpy.data.objects.new("target", None)
target.location = (lo + hi) / 2
scene.collection.objects.link(target)
studio(scene, max((hi - lo).length, 0.2))
if MOOD == "rgb":
    rgb_lights(scene)
OUT.mkdir(parents=True, exist_ok=True)
tick("준비 끝")


def turntable(scene, objs, n: int, out: Path):
    """360° 돌려보기 — 대표 방향과 같은 높이에서 카메라가 한 바퀴 돈다. 화면은 끌면 이 그림들을 넘긴다(실사로 3D 처럼 돌린다)"""
    lo, hi = bbox(objs)
    c = (lo + hi) / 2
    radius = (hi - lo).length / 2
    cam_data = bpy.data.cameras.new("turn")
    cam_data.lens = 70
    cam = bpy.data.objects.new("turn", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    tr = cam.constraints.new("TRACK_TO")
    tr.target = target
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"
    aspect = RES[0] / RES[1]
    fov = 2 * math.atan(36 / aspect / 2 / cam_data.lens)
    dist = radius / math.sin(fov / 2) * 1.15
    h0 = Vector(VIEW_DIR["hero"]).normalized()
    elev = math.asin(h0.z)
    az0 = math.atan2(h0.y, h0.x)
    (out / "turn").mkdir(parents=True, exist_ok=True)
    for i in range(n):
        az = az0 + 2 * math.pi * i / n
        d = Vector((math.cos(elev) * math.cos(az), math.cos(elev) * math.sin(az), math.sin(elev)))
        cam.location = c + d * dist
        scene.render.filepath = str(out / "turn" / f"{i:03d}{'' if MOOD == 'studio' else '-' + MOOD}.webp")
        bpy.ops.render.render(write_still=True)
    tick(f"360° {n}장")


if TURN:
    OUT.mkdir(parents=True, exist_ok=True)
    turntable(scene, objs, TURN, OUT)
    raise SystemExit(0)
for v in VIEWS:
    shoot(scene, objs, v, OUT)
    tick(f"{v} 그림")
