"""사이트에 올린 직접 깎은 모델의 실제 크기(mm)를 공식 치수와 대조한다(README 7절).

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b -P hw-engine/blender/models/check_dims.py

handmade.json 의 제품마다 GLB 를 불러 경계 상자를 재고, models/<부품>.json 의 공식 치수와 견줘 차이를 mm 로 찍는다.
그래픽카드는 '본체'(브래킷·단자 구멍·PCIe 금도금 제외)와 '전체' 두 가지로 잰다 — 제조사마다 어디까지 재는지가 다르다.
"""
import json
import re
from pathlib import Path

import bpy
from mathutils import Vector

REPO = Path(__file__).resolve().parents[3]
PUB = REPO / "jd-viewer" / "public" / "hardware"
OUTSIDE_BODY = ("bracket", "port", "vent", "pcie")


def official(cat: str, model_id: str) -> tuple[dict, dict]:
    for f in (PUB / "models").glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for m in d.get("models", []):
            if m["id"] == model_id:
                return m.get("specs", {}), m
    return {}, {}


def bbox(objs) -> Vector:
    # 꼭짓점으로 잔다 — 돌려 놓은 물체(팬 날개)의 bound_box 는 돌린 상자라 실제보다 크게 잡혔다(AG400 G2 폭 +16 mm)
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (hi - lo) * 1000


def num(v) -> float | None:
    if v is None:
        return None
    m = re.search(r"[\d.]+", str(v))
    return float(m.group()) if m else None


idx = json.loads((PUB / "meshes" / "handmade.json").read_text(encoding="utf-8"))
rows = []
results: dict[str, dict] = {}  # score.py 가 읽는다 — 제품마다 축별 (모델 본체, 공식) mm
for key, rel in idx.items():
    cat, mid = key.split("|", 1)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(PUB / "meshes" / rel))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    specs, _ = official(cat, mid)
    # 블렌더로 다시 불러오면 축이 원래대로 — X·Y·Z 는 각 스크립트의 좌표(README 5절 표)
    whole = bbox(meshes)
    if cat == "gpu":
        body = bbox([o for o in meshes if not o.name.startswith(OUTSIDE_BODY)])
        got = {"길이(X)": (body.x, whole.x), "높이(Z)": (body.z, whole.z), "두께(Y)": (body.y, whole.y)}
        want = {"길이(X)": num(specs.get("length_mm")), "높이(Z)": num(specs.get("width_mm")), "두께(Y)": num(specs.get("thickness_mm"))}
    elif cat == "cooler":
        got = {"폭(X)": (whole.x,), "깊이(Y)": (whole.y,), "높이(Z)": (whole.z,)}
        want = {"폭(X)": num(specs.get("width_mm")), "깊이(Y)": num(specs.get("depth_mm")), "높이(Z)": num(specs.get("height_mm"))}
    elif cat == "mainboard":
        pcb = bbox([o for o in meshes if o.name == "pcb"])
        cm = re.findall(r"([\d.]+)", str(specs.get("form", "")))
        got = {"가로(X)": (pcb.x,), "세로(Z)": (pcb.z,)}
        want = {"가로(X)": float(cm[1]) * 10 if len(cm) > 1 else None, "세로(Z)": float(cm[0]) * 10 if cm else None}
    elif cat == "case":
        got = {"깊이(X)": (whole.x,), "폭(Y)": (whole.y,), "높이(Z)": (whole.z,)}
        want = {"깊이(X)": num(specs.get("depth_mm")), "폭(Y)": num(specs.get("width_mm")), "높이(Z)": num(specs.get("height_mm"))}
    else:
        got = {"X": (whole.x,), "Y": (whole.y,), "Z": (whole.z,)}
        want = {}
    results[key] = {k: {"model": round(vals[0], 2), "official": want.get(k)} for k, vals in got.items()}
    for k, vals in got.items():
        w = want.get(k)
        diffs = " / ".join(f"{v:.1f}" for v in vals)
        delta = " / ".join(f"{v - w:+.1f}" for v in vals) if w else "공식 값 없음"
        rows.append(f"{key:<40} {k:<8} 모델 {diffs:<14} 공식 {w if w else '-':<6} 차이 {delta}")
print("[dims] " + "\n[dims] ".join(rows))
(REPO / "catch_capture" / "var" / "handmade").mkdir(parents=True, exist_ok=True)
(REPO / "catch_capture" / "var" / "handmade" / "dims.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
