"""실사 렌더 한 번에 — 3D 파일 내보내기(export_glb.py) → 블렌더 렌더(render.py) → 뷰어가 읽는 목록(index.json).

    python hw-engine/blender/render_all.py                 # 기본 조합: 부품 넷 + 조립(선 정리 함·안 함·RGB)
    python hw-engine/blender/render_all.py --skip-export   # 이미 내보낸 3D 파일로 렌더만
    python hw-engine/blender/render_all.py --samples 256   # 더 곱게(느리다)

결과는 jd-viewer/public/hardware/renders/ — 부품은 parts/<부품 id>/<제품 id>/<보기>.webp, 조립은 builds/<이름>/<보기>.webp.
그림은 우리 3D 모델을 우리가 그린 것이라 공개해도 된다(제조사 사진을 쓰지 않는다). RTX 5070 Ti 로 한 장 10초 안팎.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
GLB = ROOT / "catch_capture" / "var" / "renders" / "glb"
OUT = ROOT / "jd-viewer" / "public" / "hardware" / "renders"
BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")

PART_VIEWS = "hero,side,detail"
BUILD_VIEWS = "hero,side,detail"


def blender(glb: Path, kind: str, out: Path, views: str, samples: int, mood: str = "studio") -> None:
    cmd = [str(BLENDER), "-b", "-P", str(HERE / "render.py"), "--", "--glb", str(glb), "--kind", kind,
           "--out", str(out), "--views", views, "--samples", str(samples), "--mood", mood]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in r.stdout.splitlines():
        if line.startswith("[render]") and "그림" in line:
            print("   ", line)
    if r.returncode != 0 or "Traceback" in r.stdout + r.stderr:
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise SystemExit(f"블렌더 실패: {glb.name}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-export", action="store_true")
    ap.add_argument("--samples", type=int, default=160)
    a = ap.parse_args(argv)
    if not a.skip_export:
        subprocess.run([sys.executable, "-X", "utf8", str(HERE / "export_glb.py")], check=True)
    idx_path = OUT / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {"schema": 1, "parts": {}, "builds": {}}
    for meta_path in sorted(GLB.glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        glb = meta_path.with_suffix(".glb")
        if meta["target"] == "build":
            name = f"default-{meta['cables']}"
            out = OUT / "builds" / name
            print(f"조립 {name}")
            blender(glb, "build", out, BUILD_VIEWS, a.samples)
            moods = ["studio"]
            if meta["cables"] == "tidy":
                blender(glb, "build", out, "hero", a.samples, "rgb")
                moods.append("rgb")
            idx["builds"][name] = {"views": BUILD_VIEWS.split(","), "moods": moods, "cables": meta["cables"],
                                   "parts": meta["parts"], "rendered_at": date.today().isoformat()}
        else:
            cat = meta["target"]
            p = meta["parts"].get(cat) or {}
            if not p.get("part"):
                continue
            model = p.get("model") or "_class"
            out = OUT / "parts" / p["part"] / model
            print(f"부품 {cat}: {p.get('modelName') or p.get('name')}")
            blender(glb, cat, out, PART_VIEWS, a.samples)
            idx["parts"][f"{p['part']}/{model}"] = {"views": PART_VIEWS.split(","), "name": p.get("modelName") or p.get("name"),
                                                     "rendered_at": date.today().isoformat()}
    idx_path.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"목록 {idx_path.relative_to(ROOT)} — 부품 {len(idx['parts'])} · 조립 {len(idx['builds'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
