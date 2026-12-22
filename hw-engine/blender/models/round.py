"""한 계열 한 바퀴: 각도 찾기(선택) → 뷰별 노출 찾기 → 렌더·내보내기 → 치수 → 채점. 85 미만이면 색인에서 뺀다(--keep 이면 둔다).
python round.py <script.py> <key> <out> --pair v=photo [--pair ...] [--fit v,v] [--extra "--size 222"] [--keep] [--no-exp]"""
import argparse, json, os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(r"C:\Users\farmin\jobseeker"); M_ = ROOT / "hw-engine" / "blender" / "models"
BL = r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"; PY = str(ROOT / "catch_capture" / ".venv" / "Scripts" / "python.exe")
sys.path.insert(0, str(M_)); import score as S  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("script"); ap.add_argument("key"); ap.add_argument("out")
ap.add_argument("--pair", action="append", required=True); ap.add_argument("--fit", default=""); ap.add_argument("--extra", default="")
ap.add_argument("--keep", action="store_true"); ap.add_argument("--no-exp", action="store_true")
a = ap.parse_args(); script = Path(a.script); extra = a.extra.split() if a.extra else []
pairs = dict(p.split("=", 1) for p in a.pair)


def run(cmd, t=2400, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=t, cwd=cwd)
    return p.stdout + p.stderr


src = script.read_text(encoding="utf-8")
for v in [x for x in a.fit.split(",") if x]:
    m = re.search(rf'    "{v}": \(\(([-\d., ]+)\), (\d+), ([\d.]+)\)', src)
    st = m.group(1).replace(" ", "")
    o = run([PY, "-X", "utf8", str(M_ / "fit_camera.py"), str(script), v, pairs[v], f"--start={st}", "--span", "35", "--steps", "2"] + (["--"] if False else []), t=4000)
    ls = [l for l in o.splitlines() if l.startswith("[fit]")]
    print(v, ls[-1] if ls else o[-300:])
    if ls:
        x, y, z, iou = re.search(r"\(([-\d.]+), ([-\d.]+), ([-\d.]+)\) IoU ([\d.]+)", ls[-1]).groups()
        src = re.sub(rf'    "{v}": \(\([^)]*\), (\d+), ([\d.]+)\),[^\n]*', lambda mm: f'    "{v}": (({x}, {y}, {z}), {mm.group(1)}, {mm.group(2)}),  # fit_camera.py {iou}', src)
script.write_text(src, encoding="utf-8")

if not a.no_exp:
    base = re.sub(r"EXPOSURE = \{[^}]*\}[^\n]*", "EXPOSURE = {}", src); best = {}
    tmp = M_ / "_tmp_round.py"
    for v, ph in pairs.items():
        res = []
        for e in (-0.8, 0.0, 0.8, 1.6, 2.4):
            tmp.write_text(base.replace("EXPOSURE = {}", f'EXPOSURE = {{"{v}": {e}}}'), encoding="utf-8")
            td = tempfile.mkdtemp(prefix="rd_")
            run([BL, "-b", "-P", str(tmp), "--", "--out", td, "--views", v, "--samples", "16"] + extra, t=900)
            res.append((e, S.pair_score(ph, os.path.join(td, v + ".png"))["color_diff"]))
        best[v] = min(res, key=lambda r: r[1])[0]
        print("exp", v, res)
    tmp.unlink()
    src = base.replace("EXPOSURE = {}", "EXPOSURE = " + json.dumps(best) + "  # 뷰별 노출 보정(스톱) — round.py")
    script.write_text(src, encoding="utf-8")

o = run([BL, "-b", "-P", str(script), "--", "--out", a.out, "--views", ",".join(pairs), "--samples", "64", "--publish"] + extra)
print("render", [l for l in o.splitlines() if "publish" in l or "Traceback" in l][:3])
o = run([BL, "-b", "-P", str(M_ / "check_dims.py")], t=900)
print("\n".join(l for l in o.splitlines() if a.key.split("|")[1] + " " in l))
o = run([PY, "-X", "utf8", str(M_ / "score.py"), a.key] + sum([["--pair", f"{ph}={a.out}\\{v}.png"] for v, ph in pairs.items()], []), t=600)
print("\n".join(l for l in o.splitlines() if "총점" in l or "실루엣" in l or ".png:" in l))
passed = "→  통과" in o
idx_p = ROOT / "jd-viewer" / "public" / "hardware" / "meshes" / "handmade.json"
if not passed and not a.keep:
    ix = json.loads(idx_p.read_text(encoding="utf-8")); fid = None
    ix_key = ix.get(a.key); ix = {k: v for k, v in ix.items() if v != ix_key}
    idx_p.write_text(json.dumps(dict(sorted(ix.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("unindexed", ix_key)
print(run([PY, "-X", "utf8", "-m", "store.ingest.docs"], t=300, cwd=str(ROOT / "catch_capture"))[-60:])
print("RESULT", "PASS" if passed else "FAIL")
