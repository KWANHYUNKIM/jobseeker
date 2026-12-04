"""제품 사진 모으기 — 추측 대신 실제 사진을 계속 쌓는다(AI 3D·비교의 재료).

    python hw-engine/ai3d/collect.py add   <제품 id> <사진 url> --source "XFX 공식 제품 페이지" [--page <글 주소>]
    python hw-engine/ai3d/collect.py sheet <제품 id>                       # 모은 사진 한 장으로(번호·출처) → candidates/sheet.jpg
    python hw-engine/ai3d/collect.py angle <제품 id> <번호> <방향> [회전]   # 방향: front·back·left·right·top·bottom·diag·box·other, 회전: 뒤집혀 찍혔으면 90·180·270
    python hw-engine/ai3d/collect.py pick  <제품 id>                       # 방향마다 가장 큰 사진을 photos/ 로(AI 입력)
    python hw-engine/ai3d/collect.py status [<제품 id>]                    # 방향별 몇 장, 빈 방향

자리: catch_capture/var/ai3d/<제품 id>/candidates/ (사진 + index.json — url·출처·sha1·방향·모은 날).
같은 그림(내용이 같으면 sha1 이 같다)은 다시 받지 않는다. 받기를 막은 곳(403·봇 차단)은 우회하지 않고 '막힘'으로 적는다.
권리: 제조사·판매처·리뷰 사진은 내부 재료다 — catch_capture/var/ 밖으로, 공개 폴더로 옮기지 않는다(hw-engine/3D.md 4절).
'추측'으로 채우지 않는다: 사진이 없는 방향은 비워 두고 status 가 빈 방향으로 보인다.
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANGLES = ["front", "back", "left", "right", "top", "bottom", "diag", "box", "other"]
AI_VIEWS = ["front", "back", "left", "right"]  # Pixal3D 가 받는 방향


def base(mid: str) -> Path:
    p = ROOT / "catch_capture" / "var" / "ai3d" / mid / "candidates"
    p.mkdir(parents=True, exist_ok=True)
    return p


def load(mid: str) -> list[dict]:
    f = base(mid) / "index.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def save(mid: str, idx: list[dict]) -> None:
    (base(mid) / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")


def add(mid: str, url: str, source: str, page: str | None) -> None:
    idx = load(mid)
    if any(x["url"] == url for x in idx):
        print("이미 있다")
        return
    try:
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
    except urllib.error.HTTPError as e:
        idx.append({"file": None, "url": url, "source": source, "page": page, "blocked": e.code, "collected": date.today().isoformat()})
        save(mid, idx)
        print(f"막힘 {e.code} — 우회하지 않고 적어 둔다")
        return
    h = hashlib.sha1(data).hexdigest()[:12]
    dup = any(x.get("sha1") == h for x in idx)
    ext = ".png" if data[:4] == b"\x89PNG" else ".webp" if data[8:12] == b"WEBP" else ".jpg"
    name = None if dup else f"{len([x for x in idx if x.get('file')]) + 1:02d}_{h}{ext}"
    if name:
        (base(mid) / name).write_bytes(data)
    idx.append({"file": name, "url": url, "source": source, "page": page, "sha1": h, "angle": None, "dup": dup, "collected": date.today().isoformat()})
    save(mid, idx)
    print("같은 그림이 이미 있다(기록만)" if dup else f"받음 {name}")


def sheet(mid: str) -> None:
    from PIL import Image, ImageDraw

    idx = [x for x in load(mid) if x.get("file")]
    cols = 4
    W = Image.new("RGB", (cols * 360, max(1, (len(idx) + cols - 1) // cols) * 240), "white")
    d = ImageDraw.Draw(W)
    for i, x in enumerate(idx):
        im = Image.open(base(mid) / x["file"]).convert("RGB")
        im.thumbnail((350, 200))
        W.paste(im, ((i % cols) * 360 + 5, (i // cols) * 240 + 5))
        d.text(((i % cols) * 360 + 8, (i // cols) * 240 + 210), f"{x['file'][:2]} {x.get('angle') or '?'} · {x['source'][:28]}", fill="red")
    W.save(base(mid) / "sheet.jpg")
    print(base(mid) / "sheet.jpg")


def angle(mid: str, no: str, a: str) -> None:
    if a not in ANGLES:
        raise SystemExit(f"방향은 {ANGLES}")
    idx = load(mid)
    hit = [x for x in idx if x.get("file", "") and x["file"].startswith(f"{int(no):02d}_")]
    if not hit:
        raise SystemExit("그 번호가 없다")
    hit[0]["angle"] = a
    if len(sys.argv) > 5:  # angle <id> <번호> <방향> <회전 도>
        hit[0]["rotate"] = int(sys.argv[5])
    save(mid, idx)


def pick(mid: str) -> None:
    """AI 입력 — 방향마다 가장 큰(해상도) 사진 한 장. 사진이 없는 방향은 넣지 않는다(추측 금지)"""
    from PIL import Image

    idx = [x for x in load(mid) if x.get("file") and x.get("angle") in AI_VIEWS]
    out = base(mid).parent / "photos"
    out.mkdir(exist_ok=True)
    for f in out.glob("*"):
        f.unlink()
    chosen = {}
    for v in AI_VIEWS:
        xs = [x for x in idx if x["angle"] == v]
        if not xs:
            continue
        def score(x):
            im = Image.open(base(mid) / x["file"]).convert("L")
            w, h = im.size
            # 가장자리(바탕) 밝기 — 검은 제품을 검은 바탕에 찍은 사진은 배경 지우기가 윤곽을 놓친다(2026-11-23 성능 재기:
            # 흰 바탕 1920px 가 검은 바탕 2600px 보다 정면 무늬 일치 56% 대 25%). 같은 방향이면 밝은 바탕을 먼저, 그다음 해상도
            edge = [im.getpixel((x0, y0)) for x0 in (2, w // 2, w - 3) for y0 in (2, h - 3)]
            bright = sum(edge) / len(edge) > 200
            return (bright, w * h)
        best = max(xs, key=score)
        im = Image.open(base(mid) / best["file"]).convert("RGB")
        if best.get("rotate"):  # 사진이 뒤집혀 찍힌 것 — 그 방향에서 본 모습으로 돌린다(index.json 의 rotate, 도)
            im = im.rotate(int(best["rotate"]), expand=True)
        im.save(out / f"{v}.jpg", quality=95)
        chosen[v] = best["file"]
    (out / "chosen.json").write_text(json.dumps(chosen, ensure_ascii=False, indent=1), encoding="utf-8")
    print("AI 입력:", chosen or "없음", "· 빈 방향:", [v for v in AI_VIEWS if v not in chosen])


def status(mid: str | None) -> None:
    root = ROOT / "catch_capture" / "var" / "ai3d"
    mids = [mid] if mid else sorted(p.name for p in root.iterdir() if (p / "candidates" / "index.json").exists()) if root.exists() else []
    for m in mids:
        idx = load(m)
        got = {a: sum(1 for x in idx if x.get("file") and x.get("angle") == a) for a in ANGLES}
        empty = [v for v in AI_VIEWS if not got[v]]
        print(f"{m}: 사진 {sum(1 for x in idx if x.get('file'))} · 막힘 {sum(1 for x in idx if x.get('blocked'))} · "
              + " ".join(f"{a} {n}" for a, n in got.items() if n) + f" · 빈 방향 {empty or '-'} · 방향 안 정함 {sum(1 for x in idx if x.get('file') and not x.get('angle'))}")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    cmd, rest = argv[0], argv[1:]
    if cmd == "add":
        src = rest[rest.index("--source") + 1] if "--source" in rest else "?"
        page = rest[rest.index("--page") + 1] if "--page" in rest else None
        add(rest[0], rest[1], src, page)
    elif cmd == "sheet":
        sheet(rest[0])
    elif cmd == "angle":
        angle(rest[0], rest[1], rest[2])
    elif cmd == "pick":
        pick(rest[0])
    elif cmd == "status":
        status(rest[0] if rest else None)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
