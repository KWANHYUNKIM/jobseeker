"""정밀 메시 한 번에 — 3D 파일 내보내기(export_glb.py, 부품만) → 블렌더 굽기(bake.py) → 뷰어가 읽는 목록(index.json).

    python hw-engine/blender/bake_all.py                  # 개발 서버(5173)의 지금 조합 부품 넷
    python hw-engine/blender/bake_all.py --cats gpu,case
    python hw-engine/blender/bake_all.py --skip-export    # 이미 내보낸 3D 파일로 굽기만

결과는 jd-viewer/public/hardware/meshes/<분류>/<부품 id>/<제품 id 또는 _>.glb 와 index.json.
뷰어(utils/three/baked.ts)는 목록에 있는 부품이면 메시 이름과 크기가 맞는 것만 형상을 바꿔 끼고, 없으면 절차 모델 그대로다.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
GLB = ROOT / "catch_capture" / "var" / "renders" / "glb"
OUT = ROOT / "jd-viewer" / "public" / "hardware" / "meshes"
BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cats", default="gpu,case,cooler,mainboard")
    ap.add_argument("--skip-export", action="store_true")
    a = ap.parse_args(argv)
    cats = [c for c in a.cats.split(",") if c]
    if not a.skip_export:
        subprocess.run([sys.executable, "-X", "utf8", str(HERE / "export_glb.py"), "--no-build", "--cats", ",".join(cats)], check=True)
    idx_path = OUT / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {}
    for cat in cats:
        meta_path = GLB / f"{cat}.json"
        if not meta_path.exists():
            print(f"  {cat}: 내보낸 파일 없음 — 건너뜀")
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        slot = meta["parts"].get(cat) or {}
        part, model = slot.get("part"), slot.get("model")
        if not part:
            continue
        rel = f"{cat}/{part}/{model or '_'}.glb"
        dst = OUT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([str(BLENDER), "-b", "--factory-startup", "-P", str(HERE / "bake.py"), "--", "--in", str(meta_path.with_suffix(".glb")), "--out", str(dst)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        line = next((x for x in r.stdout.splitlines() if x.startswith("[bake]")), "")
        if r.returncode != 0 or not dst.exists() or "Traceback" in r.stdout + r.stderr:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise SystemExit(f"굽기 실패: {cat}")
        idx[f"{cat}|{part}|{model or ''}"] = rel
        print(f"  {cat} {rel} {dst.stat().st_size / 1e6:.1f}MB {line}")
    idx_path.write_text(json.dumps(dict(sorted(idx.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
