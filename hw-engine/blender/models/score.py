"""직접 깎은 모델 채점 — 기준을 넘으면 통과(README 7절). 치수는 관문, 모양·세부·색은 사진과 견준 점수.

    python hw-engine/blender/models/score.py <분류|제품 id> --pair <공식 사진>=<렌더 png> [--pair …]

치수(40, 관문): check_dims.py 가 쓴 catch_capture/var/handmade/dims.json — 축마다 공식 값과 ±1 mm 안이면 통과.
  공식 값끼리 모순인 축(예: 공식 표와 공식 정사진의 비율이 어긋남)은 dims_overrides.json 에 근거와 함께 적은 값으로 잰다.
실루엣(25): 공식 사진의 제품 영역(흰 배경이 아닌 곳)과 렌더의 알파를 같은 상자로 맞춰 겹침(IoU). 0.70 → 0점, 0.95 → 만점.
세부(20): 두 그림의 윤곽선 세기(Sobel) 밀도 지도를 겹친 영역에서 상관. 0.07 → 0점, 0.65 → 만점.
  경계는 재서 정했다(2026-12-15): 같은 사진끼리 1.0 · 같은 사진 1 % 밀고 흐림 0.64~0.98 · 전혀 다른 제품끼리 −0.06~0.07.
  0 점 = 다른 제품의 최댓값, 만점 = 거의 완벽한 복사본의 최솟값.
색(15): 겹친 영역 평균색 차이(sRGB 0~255). 40 → 0점, 5 → 만점.
통과 = 치수 관문 + 총점 85 이상. 결과는 catch_capture/var/handmade/scores.json 에 쌓는다.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO = Path(__file__).resolve().parents[3]
VAR = REPO / "catch_capture" / "var" / "handmade"
OVR = Path(__file__).resolve().parent / "dims_overrides.json"
TOL_MM = 1.0
PASS = 85.0


def clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def load(src: str) -> Image.Image:
    if src.startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        return Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=30).read()))
    return Image.open(src)


def masked(im: Image.Image, photo: bool) -> tuple[np.ndarray, np.ndarray]:
    """(RGB 흰 바탕 합성, 제품 마스크) — 사진은 흰 배경이 아닌 곳, 렌더는 알파"""
    rgba = im.convert("RGBA")
    bg = Image.new("RGBA", rgba.size, "white")
    bg.alpha_composite(rgba)
    rgb = np.asarray(bg.convert("RGB")).astype(float)
    if photo:
        # 가장자리에 이어진 흰 배경만 배경이다 — 흰 제품(COLORFUL W) 의 흰 판을 배경으로 빼면 제품 상자가 어긋났다
        a = np.asarray(rgba)[:, :, 3]
        cand = (rgb.min(axis=2) >= 235) | (a <= 20)
        fill = Image.fromarray((cand * 255).astype(np.uint8)).copy()  # fromarray 는 배열을 읽기 전용으로 공유해 floodfill 이 조용히 안 먹혔다
        w, h = fill.size
        for x, y in [(x, 0) for x in range(0, w, 16)] + [(x, h - 1) for x in range(0, w, 16)] + [(0, y) for y in range(0, h, 16)] + [(w - 1, y) for y in range(0, h, 16)]:
            if fill.getpixel((x, y)) == 255:
                ImageDraw.floodfill(fill, (x, y), 128)
        mask = np.asarray(fill) != 128
    else:
        mask = np.asarray(rgba)[:, :, 3] > 20
    return rgb, mask


def body_box(mask: np.ndarray) -> tuple[int, int, int, int]:
    """본체 상자 — 열·행의 35 % 넘게 채워진 구간. 브래킷 귀·단자 같은 가는 돌출이 정렬을 흔들었다(XFX 정면 1차 채점)"""
    cols, rows = mask.sum(axis=0), mask.sum(axis=1)
    xs = np.where(cols > cols.max() * 0.35)[0]
    ys = np.where(rows > rows.max() * 0.35)[0]
    return int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1


def crop_to(rgb: np.ndarray, mask: np.ndarray, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    y0, y1, x0, x1 = body_box(mask)
    r = Image.fromarray(rgb[y0:y1, x0:x1].astype(np.uint8)).resize(size)
    m = Image.fromarray((mask[y0:y1, x0:x1] * 255).astype(np.uint8)).resize(size)
    return np.asarray(r).astype(float), np.asarray(m) > 127


def edges(rgb: np.ndarray) -> np.ndarray:
    """윤곽 세기의 밀도 지도 — 윤곽을 구한 뒤 넓게 흐린다(600 px 기준 반경 6 px).
    픽셀 단위로 겹치면 팬 날개의 회전 각도·1~2 px 어긋남만으로 상관이 0 이 됐다(1차 채점) — '같은 자리에 같은 세부가 있나'를 잰다"""
    g = Image.fromarray(rgb.astype(np.uint8)).convert("L").filter(ImageFilter.GaussianBlur(1.0))
    a = np.asarray(g).astype(float)
    gx = np.zeros_like(a)
    gy = np.zeros_like(a)
    gx[:, 1:-1] = a[:, 2:] - a[:, :-2]
    gy[1:-1, :] = a[2:, :] - a[:-2, :]
    mag = np.hypot(gx, gy)
    return np.asarray(Image.fromarray(np.clip(mag, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6))).astype(float)


def pair_score(photo_src: str, render_path: str) -> dict:
    pr, pm = masked(load(photo_src), photo=True)
    rr, rm = masked(load(render_path), photo=False)
    y0, y1, x0, x1 = body_box(pm)
    size = (x1 - x0, y1 - y0)
    scale = 600 / max(size)
    size = (max(8, int(size[0] * scale)), max(8, int(size[1] * scale)))
    p_rgb, p_m = crop_to(pr, pm, size)
    r_rgb, r_m = crop_to(rr, rm, size)
    inter, union = p_m & r_m, p_m | r_m
    iou = inter.sum() / max(1, union.sum())
    e1, e2 = edges(p_rgb)[union], edges(r_rgb)[union]
    corr = float(np.corrcoef(e1, e2)[0, 1]) if e1.std() > 0 and e2.std() > 0 else 0.0
    color = float(np.abs(p_rgb[inter].mean(0) - r_rgb[inter].mean(0)).mean()) if inter.any() else 255.0
    return {"photo": photo_src, "render": render_path, "iou": round(float(iou), 3), "edge_corr": round(corr, 3), "color_diff": round(color, 1)}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("key", help="<분류>|<제품 id> — handmade.json 의 키")
    ap.add_argument("--pair", action="append", required=True, help="<공식 사진 url|경로>=<렌더 png>")
    a = ap.parse_args(argv)

    dims = json.loads((VAR / "dims.json").read_text(encoding="utf-8")).get(a.key, {})
    ovr = json.loads(OVR.read_text(encoding="utf-8")).get(a.key, {}) if OVR.exists() else {}
    worst, gate, dim_rows = 0.0, True, []
    for axis, v in dims.items():
        want, why = v["official"], None
        if axis in ovr:
            want, why = ovr[axis]["value"], ovr[axis]["why"]
        if want is None:
            dim_rows.append(f"  {axis}: 모델 {v['model']} · 공식 값 없음")
            continue
        d = v["model"] - want
        worst = max(worst, abs(d))
        ok = abs(d) <= TOL_MM
        gate &= ok
        dim_rows.append(f"  {axis}: 모델 {v['model']} · 기준 {want}{' (' + why + ')' if why else ''} · 차이 {d:+.1f} {'✓' if ok else '✗'}")
    if not dims:
        gate = False
        dim_rows.append("  dims.json 에 이 제품이 없다 — check_dims.py 를 먼저 돌린다")
    elif all(v["official"] is None and axis not in ovr for axis, v in dims.items()):
        # 비교할 공식 값이 하나도 없으면 관문을 닫는다 — 재지 않은 것을 통과로 치면 안 된다(케이스 1차)
        gate, worst = False, 10.0 + TOL_MM
        dim_rows.append("  공식 치수 값이 없다 — check_dims.py 에 이 분류의 축을 더한다")
    s_dim = 40.0 if gate else 40.0 * clamp01(1 - (worst - TOL_MM) / 10)

    pairs = [pair_score(*p.split("=", 1)) for p in a.pair]
    iou = float(np.mean([p["iou"] for p in pairs]))
    corr = float(np.mean([p["edge_corr"] for p in pairs]))
    col = float(np.mean([p["color_diff"] for p in pairs]))
    s_sil = 25 * clamp01((iou - 0.70) / 0.25)
    s_det = 20 * clamp01((corr - 0.07) / 0.58)
    s_col = 15 * clamp01((40 - col) / 35)
    total = round(s_dim + s_sil + s_det + s_col, 1)
    passed = gate and total >= PASS

    print(f"[score] {a.key}  총점 {total} / 100  →  {'통과' if passed else '다시'}")
    print(f"[score] 치수 {s_dim:.1f}/40 (관문 {'통과' if gate else '실패'})")
    for r in dim_rows:
        print("[score]" + r)
    print(f"[score] 실루엣 {s_sil:.1f}/25 (IoU {iou:.3f}) · 세부 {s_det:.1f}/20 (윤곽 상관 {corr:.3f}) · 색 {s_col:.1f}/15 (평균색 차이 {col:.1f})")
    for p in pairs:
        print(f"[score]   {Path(p['render']).name}: IoU {p['iou']} · 윤곽 {p['edge_corr']} · 색 {p['color_diff']}")

    VAR.mkdir(parents=True, exist_ok=True)
    out = VAR / "scores.json"
    allv = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    allv.setdefault(a.key, []).append({"at": datetime.now().isoformat(timespec="seconds"), "total": total, "passed": passed, "dims_gate": gate,
                                       "dim": round(s_dim, 1), "silhouette": round(s_sil, 1), "detail": round(s_det, 1), "color": round(s_col, 1), "pairs": pairs})
    out.write_text(json.dumps(allv, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
