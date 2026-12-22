"""조립 화면의 3D 를 3D 파일(GLB)로 내보낸다 — 블렌더 실사 렌더(render.py)의 입력.

    python hw-engine/blender/export_glb.py                       # 기본 조합: 조립 전체(선 정리 함·안 함) + 부품 넷
    python hw-engine/blender/export_glb.py --cats gpu,cooler      # 부품만 골라서
    python hw-engine/blender/export_glb.py --url http://localhost:5173/hardware

모양은 뷰어(three.js)의 깎는 코드 하나가 원본이다 — 블렌더에서 따로 깎으면 화면과 렌더가 어긋난다. 그래서 개발 서버의
조립 화면을 헤드리스 브라우저로 열고, 개발 모드에서만 열리는 창구(window.__hwExport)로 지금 장면을 받아 온다.
결과는 catch_capture/var/renders/glb/<이름>.glb 와 같은 이름의 .json(어느 부품·제품인지) — 커밋하지 않는다.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "catch_capture" / "var" / "renders" / "glb"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:5173/hardware")
    ap.add_argument("--cats", default="gpu,case,cooler,mainboard")
    ap.add_argument("--no-build", action="store_true", help="조립 전체는 건너뛴다")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--pick", action="append", default=[],
                    help="내보내기 전에 화면에서 부품을 바꾼다 — '이름표=등급 단추 글자'(예: '그래픽카드=Radeon RX 9070 XT'). 기본 조합에 없는 제품을 굽기·렌더할 때")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # 헤드리스에서도 WebGL 이 켜지게(SwiftShader) — 3D 무대가 WebGL 이 없으면 상자 모형으로 물러서 창구가 안 열린다
        # 설치된 크롬을 쓴다(플레이라이트 전용 브라우저를 따로 받지 않는다)
        b = p.chromium.launch(channel="chrome", headless=True, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        page = b.new_page(viewport={"width": 1500, "height": 1000})
        page.goto(a.url, wait_until="networkidle")
        page.wait_for_function("typeof window.__hwExport === 'function'", timeout=60_000)
        page.wait_for_timeout(2500)  # 모양 사양(shapes/)을 다 받을 때까지
        for pick in a.pick:
            # 이름표를 눌러 그 분류 칸을 열고 등급 단추를 누른다 — 장면이 그 등급의 대표 제품으로 바뀐다(화면의 '보는 중')
            label, part = pick.split("=", 1)
            page.get_by_role("button", name=label, exact=True).first.click(force=True)
            page.wait_for_timeout(1500)
            page.locator("button", has_text=part).first.click(force=True)
            page.wait_for_timeout(3000)
            print(f"  고름 {label} → {part}")

        jobs: list[tuple[str, str, str]] = []
        if not a.no_build:
            jobs += [("build", "tidy", "build-tidy"), ("build", "messy", "build-messy")]
        jobs += [(c, "tidy", c) for c in a.cats.split(",") if c]
        for target, cables, name in jobs:
            # 화면이 다시 그려지는 동안 창구가 잠깐 비는 때가 있다 — 열릴 때까지 기다렸다 부른다
            page.wait_for_function("typeof window.__hwExport === 'function'", timeout=60_000)
            r = page.evaluate("([t, c]) => window.__hwExport(t, c)", [target, cables])
            if not r:
                print(f"  {name}: 이 조합에 없는 부품 — 건너뜀")
                continue
            data = base64.b64decode(r["glb"])
            (out / f"{name}.glb").write_bytes(data)
            meta = {"target": target, "cables": cables, "parts": r["parts"], "frame": r["frame"]}
            (out / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  {name}.glb {len(data) / 1e6:.1f}MB")
        b.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
