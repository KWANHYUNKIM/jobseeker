"""직접 깎은 정밀 모델 스크립트들이 같이 쓰는 도구(README 5~7절) — 깎기·재질·렌더·내보내기·사이트 반영.

제품 스크립트는 맨 위에서 `from common import *` 로 불러 쓴다(블렌더 -P 로 돌 때 이 폴더를 sys.path 에 넣는다).
단위는 mm 로 깎고 `finish()` 가 0.001 배로 줄인다(블렌더 1 = 1 m).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name: str, default: str | None = None) -> str | None:
    return args[args.index(name) + 1] if name in args else default


OUT = Path(opt("--out", ".")).resolve()
VIEWS = [v for v in (opt("--views", "front,b1,b2,b3") or "").split(",") if v]
SAMPLES = int(opt("--samples", "96"))
PUBLIC = Path(__file__).resolve().parents[3] / "jd-viewer" / "public" / "hardware" / "meshes"

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
root = bpy.data.objects.new("model", None)
scene.collection.objects.link(root)


# ── 재질 ─────────────────────────────────────────────────────────────

def mat(name: str, color, metal=0.0, rough=0.5, coat=0.0, emit=0.0, spec=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    p.inputs["Coat Weight"].default_value = coat
    if spec is not None:
        p.inputs["Specular IOR Level"].default_value = spec
    if emit:
        p.inputs["Emission Color"].default_value = (*color, 1)
        p.inputs["Emission Strength"].default_value = emit
    return m


# ── 깎기 ─────────────────────────────────────────────────────────────

def link(o, m=None, smooth=False):
    scene.collection.objects.link(o)
    o.parent = root
    if m is not None:
        o.data.materials.append(m)
    if smooth and o.type == "MESH":
        for f in o.data.polygons:
            f.use_smooth = True
    return o


def apply_scale(o):
    o.data.transform(Matrix.Diagonal((*o.scale, 1.0)))
    o.scale = (1, 1, 1)


def bev(o, w, seg=2):
    b = o.modifiers.new("bev", "BEVEL")
    b.width = w
    b.segments = seg
    b.limit_method = "ANGLE"
    b.harden_normals = True


def cube(name, x0, x1, y0, y1, z0, z1, m, bevel=0.0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.scale = (x1 - x0, y1 - y0, z1 - z0)
    o.location = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    link(o, m)
    apply_scale(o)
    if bevel:
        bev(o, bevel)
    return o


def cyl(name, x, y, z, r, depth, m, axis="y", verts=96, r2=None):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r if r2 is None else r2, depth=depth)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    if axis == "y":
        o.rotation_euler = (math.radians(90), 0, 0)
    elif axis == "x":
        o.rotation_euler = (0, math.radians(90), 0)
    o.location = (x, y, z)
    return link(o, m, smooth=True)


def cut(target, cutter):
    b = target.modifiers.new("cut", "BOOLEAN")
    b.operation = "DIFFERENCE"
    b.object = cutter
    b.solver = "EXACT"
    cutter.hide_render = True
    cutter.hide_viewport = True


def text(name, s, size, m, loc, rot, extrude=0.6, align="CENTER", bold=0.0):
    """글자 — 블렌더 기본 글꼴(라이선스 걱정 없음). bold 는 외곽을 두껍게(글자 크기의 비율, 0.04 안팎이면 굵은 글씨)"""
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = s
    cu.size = size
    cu.offset = bold * size
    cu.extrude = extrude
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.space_character = 1.1
    o = bpy.data.objects.new(name, cu)
    o.location = loc
    o.rotation_euler = tuple(math.radians(v) for v in rot)
    return link(o, m)


def poly_tube(name, pts, radius, m, res=2):
    """꺾인 선을 따라가는 관(히트파이프·철사 클립) — 점은 mm"""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = res
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, (x, y, z) in zip(sp.points, pts):
        p.co = (x, y, z, 1)
    return link(bpy.data.objects.new(name, cu), m)


_PERF_IMG = {}


def perforate(o, base_mat, pitch=3.0, hole=0.62, name="perf"):
    """타공 판 — 우리가 만든 점 구멍 반복 그림(엇갈린 배열, 알파)을 재질에 넣고, UV 를 실제 크기(mm / pitch)로 다시 편다.
    사진 무늬가 아니다 — GLB 에 같이 들어가 사이트에서도 같은 구멍이 보인다. hole 은 구멍 지름 / pitch"""
    key = round(hole, 3)
    if key not in _PERF_IMG:
        n = 64
        img = bpy.data.images.new(f"{name}-{key}", n, n, alpha=True)
        px = []
        r = hole / 2
        for yy in range(n):
            for xx in range(n):
                u, v = (xx + 0.5) / n, (yy + 0.5) / n
                # 한 칸에 구멍 둘(가운데 + 모서리) — 엇갈린 육각 배열
                d = min(math.hypot(u - 0.5, v - 0.5), *(math.hypot(u - a, v - b) for a in (0, 1) for b in (0, 1)))
                inside = d < r / 2 ** 0.5
                px += [0, 0, 0, 0.0 if inside else 1.0]
        img.pixels = px
        img.pack()
        _PERF_IMG[key] = img
    m = base_mat.copy()
    m.name = f"{base_mat.name}-{name}"
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _PERF_IMG[key]
    tex.interpolation = "Closest"
    nt.links.new(tex.outputs["Alpha"], p.inputs["Alpha"])
    if hasattr(m, "blend_method"):
        m.blend_method = "CLIP"
    o.data.materials.clear()
    o.data.materials.append(m)
    # UV — 면마다 가장 큰 축을 빼고 평면에 투영, mm / pitch(타일 하나 = 구멍 간격 하나)
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new()
    uv = me.uv_layers.active.data
    for poly in me.polygons:
        nrm = poly.normal
        ax = max(range(3), key=lambda i: abs(nrm[i]))
        a_, b_ = [i for i in range(3) if i != ax]
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv[li].uv = (co[a_] / pitch, co[b_] / pitch * 0.5774)
    return m


# ── 마무리·내보내기 ───────────────────────────────────────────────────

def finish():
    root.scale = (0.001, 0.001, 0.001)
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.context.view_layer.update()


def export_glb(path: Path, origin_mm=(0.0, 0.0, 0.0)):
    """원점 규약(README 5절)에 맞춰 내보낸다 — origin_mm 은 블렌더 좌표(mm)에서 원점이 될 점"""
    root.location = tuple(-v * 0.001 for v in origin_mm)
    bpy.context.view_layer.update()
    for o in root.children_recursive:
        o.select_set(not o.hide_render)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_apply=True,
                              export_draco_mesh_compression_enable=True)
    root.location = (0, 0, 0)
    bpy.context.view_layer.update()
    print("[model] glb", path)


def publish(cat: str, model_ids: list[str], file_id: str, origin_mm=(0.0, 0.0, 0.0)):
    """사이트 반영 — public/hardware/meshes/handmade/<분류>/<file_id>.glb + 색인 handmade.json(같은 파일을 여러 제품이 가리킨다)"""
    rel = f"handmade/{cat}/{file_id}.glb"
    export_glb(PUBLIC / rel, origin_mm)
    idx_path = PUBLIC / "handmade.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {}
    for mid in model_ids:
        idx[f"{cat}|{mid}"] = rel
    idx_path.write_text(json.dumps(dict(sorted(idx.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("[model] publish", rel, model_ids)
    # 뷰어는 색인을 API(viewer_doc 사본)에서 먼저 읽는다 — 사본을 갱신하지 않으면 새 제품이 화면에 안 나온다(AG400 G2 연결 때)
    import subprocess
    cc = Path(__file__).resolve().parents[3] / "catch_capture"
    r = subprocess.run([str(cc / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "store.ingest.docs"], cwd=cc, capture_output=True, text=True, encoding="utf-8")
    print("[model] docs sync", r.returncode, (r.stdout + r.stderr).strip()[-200:])


# ── 렌더 ─────────────────────────────────────────────────────────────

def setup_render(exposure=-1.15, env_strength=0.35):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                scene.cycles.device = "GPU"
                break
        except TypeError:
            continue
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1600, 900
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - High Contrast"
    scene.view_settings.exposure = exposure
    world = bpy.data.worlds.new("studio")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(Path(bpy.utils.system_resource("DATAFILES")) / "studiolights" / "world" / "studio.exr"))
    # 환경광은 채도를 뺀다 — studio.exr 의 푸른빛이 검정을 푸르게 물들였다(README 8절)
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.0
    nt.links.new(env.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = env_strength


def shoot(view: str, direction, lens: float, dist_k: float, rotation_deg=(0, 0, 0),
          lights=((Vector((0.0, 0.15, 0.75)), 20, 1.2), (Vector((0.15, 0.1, -0.45)), 10, 1.0), (Vector((-0.5, 0.2, 0.3)), 6, 0.4))):
    """공식 사진과 같은 각도로 한 장 — rotation_deg 는 사진의 놓임새(물체를 돌린다), direction 은 물체 가운데에서 본 카메라 방향.
    --camdir x,y,z 는 방향을, --res w,h 는 해상도를 덮어쓴다(fit_camera.py 가 각도를 찾을 때)"""
    if opt("--camdir"):
        direction = tuple(float(v) for v in opt("--camdir").split(","))
    if opt("--res"):
        scene.render.resolution_x, scene.render.resolution_y = (int(v) for v in opt("--res").split(","))
    root.rotation_euler = tuple(math.radians(v) for v in rotation_deg)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in root.children_recursive if o.type in ("MESH", "FONT", "CURVE") and not o.hide_render for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c = (lo + hi) / 2
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = lens
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    radius = (hi - lo).length / 2
    fov = 2 * math.atan(36 / (16 / 9) / 2 / lens)
    cam.location = c + Vector(direction).normalized() * (radius / math.sin(fov / 2) * dist_k)
    tgt = bpy.data.objects.new("tgt", None)
    tgt.location = c
    scene.collection.objects.link(tgt)
    tr = cam.constraints.new("TRACK_TO")
    tr.target = tgt
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"
    made = [cam, tgt]
    for i, (off, e, sz) in enumerate(lights):
        lt = bpy.data.lights.new(f"l{i}", "AREA")
        lt.energy = e
        lt.size = sz
        lo_ = bpy.data.objects.new(f"l{i}", lt)
        lo_.location = cam.location + off
        scene.collection.objects.link(lo_)
        t2 = lo_.constraints.new("TRACK_TO")
        t2.target = tgt
        t2.track_axis = "TRACK_NEGATIVE_Z"
        t2.up_axis = "UP_Y"
        made.append(lo_)
    scene.render.filepath = str(OUT / f"{view}.png")
    bpy.ops.render.render(write_still=True)
    for o in made:
        bpy.data.objects.remove(o)
    root.rotation_euler = (0, 0, 0)
    print("[model] render", scene.render.filepath)
