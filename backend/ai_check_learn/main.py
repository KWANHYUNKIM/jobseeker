"""AI 검사 학습 루프 — 실행: backend 에서

    python -m ai_check_learn.main cycle            # 한 회차(라벨 → 학습 → 시험 → 교체 판단 → 화면)
    python -m ai_check_learn.main loop 30          # 30분마다 계속(잠금으로 겹치지 않게)
    python -m ai_check_learn.main serve            # 관리 화면 127.0.0.1:8777
    python -m ai_check_learn.main export-human 100
    python -m ai_check_learn.main export-human 200 --eval  # 고정 시험 → human_todo.csv
    python -m ai_check_learn.main import-human 검수.csv  # h, t 두 칸 또는 JSONL
"""
from __future__ import annotations

import html
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import learning, passrate
from .data import OUT
from .model import TYPES

PORT = 8777
LOCK = OUT / "cycle.lock"
NAMES = {"hard": "확인 가능 요건", "soft": "면접에서 확인", "info": "요건 아님"}


def render() -> str:
    rounds = sorted((OUT / "rounds").glob("*.json"), reverse=True) if (OUT / "rounds").exists() else []
    reps = [json.loads(p.read_text("utf-8")) for p in rounds[:40]]
    act = json.loads((OUT / "active.json").read_text("utf-8")) if (OUT / "active.json").exists() else None
    pr = passrate.outcome_counts()
    try:
        gate = passrate.evaluate(passrate.rows())  # 지원할 때의 판정 사진(036) ↔ 서류 결과(지금 판만)
    except Exception as e:                                             # noqa: BLE001 — 표는 그려야 하고, 못 읽은 것은 이유로 남긴다
        gate = {**passrate.evaluate([]), "reason": f"지원 결과를 읽지 못함({type(e).__name__})"}
    n_out = (pr.get("passed") or 0) + (pr.get("failed") or 0)

    def f(x):                                                          # noqa: ANN001
        return "—" if x is None else f"{x:.3f}"
    rows = "".join(
        f"<tr><td>{html.escape(r['when'])}</td><td>{r['added']}</td><td>{r['labeled']}</td><td>{r['test']}</td>"
        f"<td>{f(r.get('f1_rule'))}</td><td>{f(r.get('f1_active'))}</td><td><b>{f(r.get('f1_candidate'))}</b></td>"
        f"<td>{'✅ 교체' if r['promote'] else '유지'} · {html.escape(r.get('reason', ''))}</td></tr>" for r in reps)
    last = reps[0] if reps else {}
    conf = ""
    if last.get("confusion"):
        conf = "<table><tr><th>정답 \\ 예측</th>" + "".join(f"<th>{NAMES[t]}</th>" for t in TYPES) + "</tr>" + "".join(
            f"<tr><th>{NAMES[t]}</th>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>"
            for t, row in zip(TYPES, last["confusion"])) + "</table>"
    corpus = ""
    if last.get("corpus"):
        c = last["corpus"]
        pref = sum(v for k, v in c.items() if k.startswith("pref:"))
        info = c.get("pref:info", 0)
        corpus = (f"<p>공고 전체 우대 칸 {pref:,}줄 가운데 <b>{info:,}줄({100 * info / max(pref, 1):.1f}%)</b>이 안내문(요건 아님)으로 "
                  f"분류돼 점수에서 빠집니다. 자격요건 칸 태도 문장(면접에서 확인): {c.get('req:soft', 0):,}줄.</p>")
    dist = last.get("dist", {})
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI 검사 학습</title><meta http-equiv="refresh" content="120">
<style>body{{background:#f6f7fb;color:#202038;font:16px/1.65 'Noto Sans KR','Malgun Gothic',sans-serif;max-width:1080px;margin:auto;padding:24px 16px}}
section{{background:#fff;border:1px solid #e0e2ec;border-radius:14px;padding:18px 20px;margin:14px 0;overflow:auto}}
h1{{font-size:26px;margin:0}}h2{{font-size:18px;margin:0 0 8px}}table{{border-collapse:collapse;width:100%;font-size:14px}}
td,th{{padding:8px 10px;border-bottom:1px solid #eceef4;text-align:left;white-space:nowrap}}p,small{{color:#55576e}}
.k{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}}.k div{{background:#f6f6fa;border-radius:10px;padding:12px}}
.k b{{display:block;font-size:22px;color:#3c377a}}</style>
<h1>AI 검사 학습</h1><p>공고 줄을 '확인 가능 요건 · 면접에서 확인 · 요건 아님'으로 나누는 모델을 회차마다 다시 학습합니다. 선생은 로컬 {html.escape(last.get('teacher', 'qwen3:14b'))}, 사람 판정이 있으면 그게 이깁니다. 2분마다 새로고침.</p>
<section><h2>지금 쓰는 모델</h2><div class="k">
<div>채택된 모델<b>{html.escape(act['when']) if act else '아직 없음 (규칙 사용)'}</b></div>
<div>macro-F1 (회사 묶음 시험)<b>{f(act.get('f1_candidate')) if act else '—'}</b></div>
<div>라벨 줄<b>{last.get('labeled', 0):,}</b>사람 판정 {last.get('human', 0)}</div>
<div>종류 분포<b style="font-size:15px">{' · '.join(f"{NAMES[t]} {dist.get(t, 0)}" for t in TYPES)}</b></div></div>{corpus}</section>
<section><h2>예상 서류 통과율 — 잠김</h2><div class="k">
<div>서류 통과<b>{pr.get('passed') if pr.get('passed') is not None else '—'}</b></div>
<div>서류 탈락<b>{pr.get('failed') if pr.get('failed') is not None else '—'}</b></div>
<div>결과 대기<b>{pr.get('waiting') if pr.get('waiting') is not None else '—'}</b></div>
<div>열림 조건<b style="font-size:15px">{n_out}/{passrate.MIN_N}건 · 각 {passrate.MIN_CLASS}건</b></div></div>
<p>{html.escape(gate['reason'])}. 선택 동의한 회원의 지원 결과만 셉니다. 조건을 채우고 시험에서 기본 통과율보다 잘 맞힐 때만 화면에 %를 엽니다.
{('<br>DB 연결 안 됨: ' + html.escape(pr['error'])) if pr.get('error') else ''}</p></section>
{strict_html()}
<section><h2>마지막 회차 혼동표</h2><p>시험 정답은 선생(LLM) 라벨이며 사람 판정 {last.get('eval_human', 0)}줄이 우선합니다.</p>{conf or '<p>시험 줄이 모이면 나옵니다.</p>'}</section>
<section><h2>회차 기록</h2><table><tr><th>시각</th><th>새 라벨</th><th>라벨 합</th><th>시험 줄</th><th>규칙 F1</th><th>현재 F1</th><th>후보 F1</th><th>판단</th></tr>{rows}</table></section>
</html>"""


def strict_html() -> str:
    p = OUT / "strictness.json"
    if not p.exists():
        return "<section><h2>합격 사례로 본 경력 엄격도</h2><p>첫 사례 수집 전입니다.</p></section>"
    st = json.loads(p.read_text("utf-8"))
    rows = sorted(((k, v) for k, v in st["table"].items() if k != "*"), key=lambda kv: (-kv[1]["n"], -kv[1]["rate"]))[:25]
    body = "".join(f"<tr><td>{'회사' if k.startswith('c:') else '회사 유형'}</td><td>{html.escape(k[2:])}</td><td>{v['n']}</td>"
                   f"<td><b>{v['rate'] * 100:.0f}%</b></td></tr>" for k, v in rows)
    return (f"<section><h2>합격 사례로 본 경력 엄격도</h2><div class='k'><div>읽은 후기<b>{st['posts']}</b></div>"
            f"<div>지원 사례<b>{st['cases']}</b></div><div>연차·결과가 다 있는 사례<b>{st['with_years']}</b></div>"
            f"<div>연차 미달 → 탈락 (전체)<b>{st['global'] * 100:.0f}%</b></div></div>"
            "<p>후기를 남긴 사람만 집계해 생존자 편향이 있습니다. 회사 사례가 3건 미만이면 유형, 전체 순으로 봅니다. "
            "서류 준비 점수의 '지원 조건' 칸이 이 값을 씁니다(엄격한 회사일수록 연차 미달 점수가 0 에 가깝다).</p>"
            f"<table><tr><th>단위</th><th>이름</th><th>연차 미달 사례</th><th>탈락 비율</th></tr>{body}</table></section>")


def build() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "index.tmp.html"
    tmp.write_text(render(), "utf-8")
    tmp.replace(OUT / "index.html")


def cycle() -> dict | None:
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        if time.time() - LOCK.stat().st_mtime < 3 * 3600:
            print("다른 회차가 돌고 있어 건너뜀", flush=True)
            return None
        LOCK.unlink(missing_ok=True)
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, str(os.getpid()).encode())
        rep = learning.run_cycle()
        print(rep["when"], rep.get("reason"), "labeled", rep["labeled"], "F1", rep.get("f1_candidate"), flush=True)
        return rep
    finally:
        os.close(fd)
        LOCK.unlink(missing_ok=True)
        build()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:                                          # noqa: N802
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") or self.path != "/":
            return self.send_error(404)
        if not (OUT / "index.html").exists():
            build()
        data = (OUT / "index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a) -> None:                                 # noqa: ANN002
        pass


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "cycle"
    if cmd == "cycle":
        cycle()
    elif cmd in ("export-human", "import-human"):
        from . import console
        try:
            if cmd == "export-human":
                print(console.export_human(int(sys.argv[2]) if len(sys.argv) > 2 else 100, fixed="--eval" in sys.argv))
                print("t에 hard, soft, info 중 하나를 적어 가져오세요.")
            elif len(sys.argv) > 2:
                print("사람 판정 저장:", console.import_human(Path(sys.argv[2])))
                print("사람 대 선생:", learning.agreement()["text"])
            else:
                raise ValueError("CSV 또는 JSONL 경로가 필요합니다")
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
    elif cmd == "build":
        build()
    elif cmd == "loop":
        every = float(sys.argv[2]) if len(sys.argv) > 2 else 30
        if "--serve" in sys.argv:
            threading.Thread(target=lambda: ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever(),
                             daemon=True).start()
        while True:
            try:
                cycle()
            except Exception as e:                                     # noqa: BLE001
                print("cycle failed", type(e).__name__, e, flush=True)
            nxt = time.time() + every * 60
            (OUT / "next.json").write_text(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M", time.localtime(nxt)),
                                                       "every_min": every}), "utf-8")
            time.sleep(every * 60)
    elif cmd == "serve":
        from .console import make_handler
        build()
        ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(PORT, render)).serve_forever()
