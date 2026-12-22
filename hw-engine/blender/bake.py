"""정밀 메시 굽기(3D.md L3) — 뷰어 절차 모델(export_glb.py 가 내보낸 GLB)에 진짜 모서리 깎기를 넣어 다시 GLB 로.

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/bake.py -- --in gpu.glb --out x.glb

render.py 의 Bevel '셰이더'는 그림에서만 모서리를 둥글게 보이게 한다. 여기서는 형상 자체를 깎아(Bevel 모디파이어) 뷰어가
실시간으로 같은 모서리를 그린다. 메시 이름('gpu-12')·재질 이름·위치는 그대로 두어 뷰어(baked.ts)가 이름으로 형상만 바꿔 낀다.
입력이 우리 절차 모델이라 결과도 공개해도 된다(제조사 사진·도면에서 온 형상이 아니다).
"""
from __future__ import annotations

import math
import re
import sys

import bpy

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC = args[args.index("--in") + 1]
DST = args[args.index("--out") + 1]
# 실물 부품의 모서리 — 접은 철판·사출 플라스틱·알루미늄 압출의 모서리 반지름이 대개 0.5~1mm
BEVEL_MM = 0.8
# 곡면이 많은 메시(선·날개·글자판·팬 틀)는 이미 둥글거나 깎을 모서리가 없다 — 꼭짓점 수로 거른다
MAX_VERTS = 6000

bpy.ops.wm.read_factory_settings(use_empty=True)
# three 의 상자는 면마다 꼭짓점을 따로 둔다 — 합쳐야 모서리가 이어져 깎인다
bpy.ops.import_scene.gltf(filepath=SRC, merge_vertices=True)
# 뷰어가 이름('gpu-12')으로만 찾는다 — 같은 판 여러 장(InstancedMesh, 방열 핀)은 블렌더가 'Mesh_3.001' 같은 낱장으로 풀어
# 이름이 맞지 않는다. 쓰이지 않는 사본이라 파일에서 뺀다(뷰어는 그 핀을 절차 모델 그대로 그린다)
for ob in [o for o in bpy.context.scene.objects if o.type == "MESH" and not re.fullmatch(r"[a-z0-9]+-\d+", o.name)]:
    bpy.data.objects.remove(ob, do_unlink=True)

beveled = skipped = 0
for ob in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
    me = ob.data
    if len(me.vertices) > MAX_VERTS or len(me.vertices) < 8:
        skipped += 1
        continue
    xs = [v.co for v in me.vertices]
    thin = min(max(c[i] for c in xs) - min(c[i] for c in xs) for i in range(3))
    width = min(BEVEL_MM, thin * 0.25)  # 얇은 판(핀 0.4mm)은 두께의 1/4 까지만
    if width < 0.05:
        skipped += 1
        continue
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = width
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    mod.use_clamp_overlap = True
    mod.harden_normals = True
    mod.miter_outer = "MITER_ARC"
    for p in me.polygons:
        p.use_smooth = True
    beveled += 1

bpy.ops.export_scene.gltf(
    filepath=DST,
    export_format="GLB",
    export_apply=True,
    export_materials="EXPORT",
    export_image_format="NONE",  # 재질은 뷰어가 이름으로 다시 단다 — 그림 파일을 싣지 않는다
    export_texcoords=True,
    export_normals=True,
    export_yup=True,
    export_draco_mesh_compression_enable=True,  # 뷰어는 DRACOLoader(public/hardware/draco)로 퐼다
    export_draco_mesh_compression_level=6,
)
print(f"[bake] beveled {beveled} skipped {skipped} -> {DST}")
