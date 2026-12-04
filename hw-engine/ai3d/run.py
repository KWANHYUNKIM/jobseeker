"""사진 → AI 3D(Pixal3D 여러 방향) → 블렌더 실사 렌더 — 사진을 더 넣을수록 다시 돌려 더 섬세하게.

    python hw-engine/ai3d/run.py xfx-swift-rx9070xt --fit 325
    python hw-engine/ai3d/run.py xfx-swift-rx9070xt --fit 325 --seed 7      # 같은 사진, 다른 씨앗으로 한 번 더

사진 자리: catch_capture/var/ai3d/<제품 id>/photos/ 에 front.* · back.* · left.* · right.* (있는 것만).
  · 각 사진은 그 방향에서 '똑바로' 본 것이 좋다(비스듬하면 AI 가 모양을 비틀어 읽는다). 배경은 아무 색이나 — AI 가 지운다.
  · 사진이 늘면(특히 왼·오른 옆모습) 추측이 줄어 모양이 정확해진다. 같은 명령을 다시 돌리면 된다.
  · 회차마다 결과는 catch_capture/var/ai3d/<제품 id>/runs/<날짜시각>/ 에 남는다(3D 파일·렌더·쓴 사진 목록) — 회차끼리 견줄 수 있다.

권리: 제조사 사진으로 만든 3D·렌더는 내부 확인용이다(사진의 2차 저작물) — catch_capture/var/ 에만 두고 공개 폴더(jd-viewer/public)에
옮기지 않는다. 직접 찍은 사진·허락받은 사진으로 만든 것만 공개한다(hw-engine/3D.md 4절).

필요: 로컬 ComfyUI(127.0.0.1:8188)와 Pixal3D 모델들(hw-engine/3D.md), 블렌더 5.3. RTX 5070 Ti(16GB)에서 모양 해상도 1024 —
1536 은 모양 풀기 단계에서 메모리를 넘었다(2026-11-23).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
COMFY = "http://127.0.0.1:8188"
COMFY_DIR = Path.home() / "comfy" / "ComfyUI"
BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")

# 방향 → (자르기 노드, 저장 노드). 시트는 1600 폭 칸 넷(앞·왼·뒤·오른), 높이 2688
VIEWS = {"front": ("338", "340"), "left": ("341", "344"), "back": ("342", "343"), "right": ("345", "346")}
PANEL_W, SHEET_H = 1600, 2688


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(COMFY + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    raw = urllib.request.urlopen(req).read()
    return json.loads(raw) if raw.strip() else {}  # /free 는 빈 응답이다


def get(path: str) -> dict:
    return json.load(urllib.request.urlopen(COMFY + path))


def build_sheet(photos: dict[str, Path], out: Path) -> None:
    """방향별 사진을 시트 한 장(칸 넷)에 — 없는 칸은 앞 사진으로 채워 둔다(연결을 끊으니 AI 에는 안 들어간다)"""
    from PIL import Image

    sheet = Image.new("RGB", (PANEL_W * 4, SHEET_H), "white")
    order = ["front", "left", "back", "right"]
    filler = photos.get("front") or next(iter(photos.values()))
    for i, v in enumerate(order):
        img = Image.open(photos.get(v, filler)).convert("RGB")
        s = min((PANEL_W - 60) / img.width, (SHEET_H * 0.6) / img.height)
        im = img.resize((int(img.width * s), int(img.height * s)))
        sheet.paste(im, (i * PANEL_W + (PANEL_W - im.width) // 2, (SHEET_H - im.height) // 2))
    sheet.save(out)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("model_id")
    ap.add_argument("--fit", type=float, required=True, help="가장 긴 변의 공식 치수(mm)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--kind", default="ai")
    a = ap.parse_args(argv)

    base = ROOT / "catch_capture" / "var" / "ai3d" / a.model_id
    pdir = base / "photos"
    photos = {v: f for v in VIEWS for f in sorted(pdir.glob(f"{v}.*"))}
    if "front" not in photos:
        raise SystemExit(f"앞 사진이 없다 — {pdir}/front.jpg 를 넣는다")
    run = base / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S")
    run.mkdir(parents=True)
    print(f"사진 {len(photos)}장: {', '.join(photos)} → {run.relative_to(ROOT)}")

    # 1) 시트 → ComfyUI 입력 폴더
    sheet_name = f"ai3d_{a.model_id}.png"
    build_sheet(photos, COMFY_DIR / "input" / sheet_name)
    shutil.copy(COMFY_DIR / "input" / sheet_name, run / "sheet.png")

    # 2) 작업 — 자르기 칸을 숫자로 직접 넣는다(UI 형식을 거치면 자르기 칸이 기본값 512 로 바뀌어 빈 그림이 들어갔다)
    p = json.loads((HERE / "pixal3d_mv_api.json").read_text(encoding="utf-8"))
    p["364"]["inputs"]["image"] = sheet_name
    for i, (v, (crop, _)) in enumerate([(v, VIEWS[v]) for v in ["front", "left", "back", "right"]]):
        p[crop]["inputs"]["crop_region"] = {"x": i * PANEL_W, "y": 0, "width": PANEL_W, "height": SHEET_H}
    cond = p["324"]["inputs"]
    for v, (_, save) in VIEWS.items():
        if v in photos:
            cond[v] = [save, 0]
        else:
            cond.pop(v, None)
    if a.seed:
        for k in ("3", "12", "18", "23"):
            p[k]["inputs"]["seed"] = int(p[k]["inputs"]["seed"]) + a.seed
    p["372"]["inputs"]["filename_prefix"] = f"3d/ai3d_{a.model_id}"
    post("/free", {"unload_models": True, "free_memory": True})
    pid = post("/prompt", {"prompt": p, "client_id": "hw-ai3d"})["prompt_id"]
    print(f"ComfyUI 작업 {pid} — 10분 안팎")
    t0 = time.time()
    while True:
        h = get(f"/history/{pid}").get(pid)
        if h and h["status"].get("status_str"):
            break
        time.sleep(10)
    if h["status"]["status_str"] != "success":
        err = [m for m in h["status"].get("messages", []) if m[0] == "execution_error"]
        raise SystemExit(f"실패: {err[0][1]['node_type'] if err else ''} {err[0][1]['exception_message'][:300] if err else ''}")
    glb = next(x for o in h["outputs"].values() for x in o.get("3d", []) if x.get("type") == "output")
    src = COMFY_DIR / "output" / glb.get("subfolder", "") / glb["filename"]
    shutil.copy(src, run / "model.glb")
    print(f"3D {time.time() - t0:.0f}초 — {src.name}")

    # 3) 블렌더 실사 렌더(공식 치수로 맞춘다)
    r = subprocess.run([str(BLENDER), "-b", "-P", str(ROOT / "hw-engine" / "blender" / "render.py"), "--", "--glb", str(run / "model.glb"),
                        "--kind", a.kind, "--fit", str(a.fit), "--out", str(run), "--views", "hero,front,side,detail", "--samples", "128"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or "Traceback" in r.stdout:
        print(r.stdout[-1500:], r.stderr[-1500:])
        raise SystemExit("블렌더 실패")
    (run / "run.json").write_text(json.dumps({"photos": {v: str(f.name) for v, f in photos.items()}, "seed": a.seed, "fit_mm": a.fit,
                                              "prompt_id": pid}, ensure_ascii=False, indent=1), encoding="utf-8")
    # 비교 페이지가 늘 '가장 최근 회차'를 보게
    latest = base / "latest"
    if latest.exists():
        shutil.rmtree(latest)
    shutil.copytree(run, latest)
    print(f"끝 — 렌더 {run.relative_to(ROOT)} (최근 회차는 latest/)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
