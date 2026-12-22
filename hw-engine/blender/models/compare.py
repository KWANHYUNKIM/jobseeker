"""공식 사진 ↔ 직접 깎은 모델 렌더를 같은 크기로 정렬해 색·밝기 차이를 숫자로 잰다(README 6·7단계).

    python hw-engine/blender/models/compare.py --photo <공식 사진 url|경로> --render <렌더 png> --out <폴더> [--name front]

· 공식 사진: 흰 배경 위 제품 — 배경보다 어두운 픽셀의 큰 덩어리(열·행의 60% 이상)를 몸통으로 잡는다.
· 렌더: 투명 배경 PNG — 알파가 있는 열·행의 60% 이상을 몸통으로 잡는다(가는 브래킷·PCIe 단자는 빠진다).
· 렌더 몸통을 사진 몸통 크기로 늘려 같은 자리끼리 비교한다.

출력: <name>_side.png(나란히) · <name>_diff.png(빨강 = 렌더가 밝음, 파랑 = 어두움) · 표준 출력에 전체 평균색, 3×4 칸별 평균 밝기 차이.
사진은 내려받아 비교만 하고 저장소에 남기지 않는다 — 출력 폴더는 catch_capture/var/ 아래에 둔다(3D.md 4절).
"""
from __future__ import annotations

import argparse
import io
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def load_photo(src: str) -> Image.Image:
    if src.startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=30).read()))
    else:
        im = Image.open(src)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, "white")
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def body_box(mask: np.ndarray) -> tuple[int, int, int, int]:
    cols, rows = mask.sum(axis=0), mask.sum(axis=1)
    xs = np.where(cols > cols.max() * 0.6)[0]
    ys = np.where(rows > rows.max() * 0.6)[0]
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def photo_body(im: Image.Image) -> Image.Image:
    a = np.asarray(im).astype(int)
    return im.crop(body_box(a.max(axis=2) < 200))


def render_body(path: Path) -> Image.Image:
    im = Image.open(path).convert("RGBA")
    box = body_box(np.asarray(im)[:, :, 3] > 20)
    crop = im.crop(box)
    bg = Image.new("RGBA", crop.size, "white")
    bg.alpha_composite(crop)
    return bg.convert("RGB")


def side_by_side(a: Image.Image, b: Image.Image, h: int = 520) -> Image.Image:
    a, b = a.copy(), b.copy()
    for x in (a, b):
        x.thumbnail((900, h))
    c = Image.new("RGB", (a.width + b.width + 16, max(a.height, b.height)), "white")
    c.paste(a, (0, 0))
    c.paste(b, (a.width + 16, 0))
    return c


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--photo", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="front")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    ph = photo_body(load_photo(a.photo))
    rd = render_body(Path(a.render)).resize(ph.size)
    print(f"몸통 비(세로/가로) 사진 {ph.height / ph.width:.4f} · 렌더 {rd.height / rd.width:.4f}")

    mp = np.asarray(ph).reshape(-1, 3).mean(0)
    mr = np.asarray(rd).reshape(-1, 3).mean(0)
    print(f"전체 평균색 사진 {mp.round(1).tolist()} · 렌더 {mr.round(1).tolist()}")

    g1 = np.asarray(ph.convert("L").filter(ImageFilter.GaussianBlur(3))).astype(float)
    g2 = np.asarray(rd.convert("L").filter(ImageFilter.GaussianBlur(3))).astype(float)
    d = g2 - g1
    hh, ww = d.shape
    grid = [[round(float(d[i * hh // 3:(i + 1) * hh // 3, j * ww // 4:(j + 1) * ww // 4].mean()), 1) for j in range(4)] for i in range(3)]
    print("칸별 평균 밝기 차이(렌더 - 사진, 위→아래 · 왼→오른):")
    for r in grid:
        print("  ", r)
    print(f"칸별 |차이| 합 {sum(abs(x) for r in grid for x in r):.1f} · 픽셀 평균 |차이| {np.abs(d).mean():.2f}")

    v = np.clip(d / 60, -1, 1)
    rgb = np.zeros(d.shape + (3,), dtype=np.uint8)
    rgb[..., 0] = (np.clip(v, 0, 1) * 255).astype(np.uint8)
    rgb[..., 2] = (np.clip(-v, 0, 1) * 255).astype(np.uint8)
    rgb[..., 1] = (np.asarray(ph.convert("L")) * 0.35).astype(np.uint8)
    Image.fromarray(rgb).save(out / f"{a.name}_diff.png")
    side_by_side(ph, rd).save(out / f"{a.name}_side.png")
    print(f"그림 {out / (a.name + '_side.png')} · {out / (a.name + '_diff.png')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
