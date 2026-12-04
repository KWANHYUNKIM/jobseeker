"""추천 품질 콘솔(8773) — '비슷한 공고' 가 한 바퀴 돌 때마다 잘 돌았는지, 왜 그 점수인지 보는 화면.

ML·데이터 담당이 보는 곳이다. 지표는 `store.vectors.quality`, 한 쌍 풀이는 `store.vectors.explain`.
일을 하는 버튼(지금 다시 재기·이번 회차 기록·다시 계산해서 보기)은 서버 스레드의 **작업**으로 돌고
화면은 단계별 진행을 폴링한다(`servers/recsys/jobs.py`).

  GET  /api/summary              지금 스냅샷(60초 캐시 — 낡으면 옛 값을 주고 뒤에서 다시 잰다)
  GET  /api/history              회차별 기록 + 같은 설정의 직전 auto 기록
  GET  /api/inspect?q=…          공고 한 건 — 저장 추천 + 후보 100개를 SQL 순서로 다시 거른 이유 + 감지기
  GET  /api/explain?a=…&b=…      한 쌍의 '왜 이 점수?' 싼 층(b 없으면 추천 1위)
  POST /api/explain/run          {a, b} 다시 계산해서 보기 — 작업 id 또는 캐시 결과
  GET  /api/ollama               Ollama 상태(꺼짐·다른 작업이 쓰는 중)
  GET  /api/jobs                 진행 중·최근 작업     GET /api/jobs/<id>    POST /api/jobs/<id>/cancel
  POST /api/refresh              지금 다시 재기(작업)   POST /api/record     이번 회차 기록(작업, trigger=manual)
  GET  /api/rules/companies      감지기가 잡은 회사 쌍(사람이 같음/다름 판정)
  GET  /api/labels               판정 요약 + 최근 판정  POST /api/label      판정 한 줄(append-only, judge 필수)
  GET  /api/rating/next?judge=   다음 블라인드 판정 쌍(점수·순위 없음)
  GET  /api/sample?n=5           고정 세트의 출발 공고 n 개(블라인드)
  GET  /api/set                  고정 판정 세트 요약     GET /guideline       판정 가이드 v0.1

판정을 쓰는 곳이 있어서 **기본 바인드는 127.0.0.1** 이다. 터널로 공개하지 않는다.

사용(catch_capture 에서):
    python -m servers.recsys.server               # 127.0.0.1:8773
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent.parent))  # catch_capture 루트

import argparse
import json
import mimetypes
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from servers.recsys import jobs  # noqa: E402
from store.vectors import explain as X  # noqa: E402
from store.vectors import quality  # noqa: E402

DEFAULT_PORT = 8773
HERE = _Path(__file__).resolve().parent
STATIC = HERE / "static"
GUIDELINE = HERE / "guideline_v0_1.md"
CACHE_S = 60
MAX_BODY = 16 * 1024

_cache: dict = {"at": 0.0, "data": None, "refreshing": False}
_lock = threading.Lock()
_oll: dict = {"at": 0.0, "data": None}


def _set_cache(s: dict) -> None:
    with _lock:
        _cache.update(at=time.time(), data=s)


def _bg_refresh() -> None:
    try:
        _set_cache(quality.snapshot())
    except Exception:                                   # noqa: BLE001
        traceback.print_exc()
    finally:
        _cache["refreshing"] = False


def summary() -> dict:
    with _lock:
        data, age = _cache["data"], time.time() - _cache["at"]
    if data is None:
        _set_cache(quality.snapshot())
        data, age = _cache["data"], 0.0
    elif age > CACHE_S and not _cache["refreshing"] and not jobs.running("snapshot"):
        _cache["refreshing"] = True                     # 옛 값을 바로 주고 뒤에서 다시 잰다
        threading.Thread(target=_bg_refresh, daemon=True).start()
    return dict(data, server={"cache_age_s": round(age), "cache_s": CACHE_S})


def ollama() -> dict:
    if _oll["data"] is None or time.time() - _oll["at"] > 15:
        _oll.update(at=time.time(), data=X.ollama_state())
    return _oll["data"]


# ── 작업: 지금 다시 재기 · 이번 회차 기록 ─────────────────────────────
def _brief(key: str, d: dict) -> str:
    try:
        if key == "pipeline":
            j = d["job"]
            return f"임베딩 {j['embedded']:,} · 대기 {j['embed_pending']} · {j['pairs']:,}쌍"
        if key == "coverage":
            return f"화면 채움 {d['shown_fill'] * 100:.1f}% · 저장 {d['stored_fill'] * 100:.1f}%"
        if key == "scores":
            return f"1위 중앙값 {d['top1_p50']:.3f}"
        if key == "rules":
            return f"불변 위반 {sum(d['invariants'].values())} · 감지기 {d['detectors']['same_name_pairs']}쌍"
        if key == "concentration":
            return f"최대 {d['max_hits']}회 · 지니 {d['gini']:.3f}"
        if key == "role_match":
            return f"직군 일치 {d['rate'] * 100:.1f}%" + (f" · 기준선의 {d['lift']}배" if d.get("lift") else "")
        if key == "online":
            return f"최근 {d['days']}일 클릭 {d['clicks']}건 · 클릭률 계산 불가"
        if key == "labels":
            return f"판정 {d['main_full']}/{d['main_sources'] or 30} 출발 공고"
    except Exception:                                   # noqa: BLE001
        pass
    return ""


def start_snapshot(record: bool) -> jobs.Job:
    run = jobs.running("snapshot")
    if run:
        return run[0]
    steps = list(quality.SNAPSHOT_STEPS) + [("status", "상태 판정")] + ([("save", "기록 저장")] if record else [])
    job = jobs.Job("snapshot", "이번 회차 기록" if record else "지금 다시 재기", steps, {"record": record})

    def fn(job: jobs.Job) -> dict:
        def prog(key, phase, data):
            if phase == "start":
                job.start(key)
            elif phase == "done":
                job.done(key, None, _brief(key, data))
            else:
                job.fail(key, f"{type(data).__name__}: {data}", "DB(5433) 가 떠 있는지 확인")
        s = quality.snapshot(prog)
        job.start("status")
        job.done("status", None, s["status"]["title"])
        if record:
            job.start("save")
            row = quality.append_history(s, "manual")
            job.done("save", None, f"history.jsonl 에 1줄 · 회차 {(row.get('cycle_id') or '')[:16]}")
        _set_cache(s)
        return {"at": s["at"], "title": s["status"]["title"]}

    return jobs.submit(job, fn)


# ── 작업: 다시 계산해서 보기 ─────────────────────────────────────────
def start_ablation(a_id: int, b_id: int) -> dict:
    rs = X.rows([a_id, b_id])
    A, B = rs.get(a_id), rs.get(b_id)
    if not A or not B:
        raise ValueError("없는 공고")
    if not A["emb"] or not B["emb"]:
        raise ValueError("벡터가 없는 공고 — 임베딩 뒤에 다시")
    c = X.cached(A, B)
    if c:
        return {"cached": c}
    key = X.cache_key(A, B)
    for j in jobs.running("ablation"):
        if j.meta.get("key") == key:
            return {"job": j.public()}
        return {"busy": j.public(), "error": "다른 쌍을 계산 중입니다 — 끝나거나 멈춘 뒤 다시"}
    seg_a, seg_b = X.segments(A), X.segments(B)
    texts, steps = X.plan_texts(A, B, seg_a, seg_b)
    diag_fields = [(f, lab) for f, lab in X.FIELDS if X.field_text(seg_a, f) and X.field_text(seg_b, f)]
    n_embed = len(texts) + 2 * len(diag_fields)
    job = jobs.Job("ablation", f"다시 계산 · {A['key']} → {B['key']}",
                   [(k, lab) for k, lab, _, _ in steps] + [("diag", "진단 — 항목끼리 비슷한 정도")],
                   {"key": key, "a": A["key"], "b": B["key"], "n_embed": n_embed})

    def fn(job: jobs.Job) -> dict:
        t0 = time.time()
        vec: dict[str, list[float]] = {}

        def emb(ts):
            need = [t for t in dict.fromkeys(ts) if t not in vec]
            if need:
                for t, v in zip(need, X.embed(need)):
                    vec[t] = v

        job.start("fidelity")
        st = X.ollama_state()
        if not st.get("up") or st.get("busy"):
            job.fail("fidelity", st["reason"], st.get("next", ""))
            job.skip_rest("Ollama 를 못 써서 멈춤 — 다른 단계는 돌지 않았습니다")
            return {"state": "refused", "reason": st["reason"], "next": st.get("next", "")}
        stored = round(X._cos(A["emb"], B["emb"]), 4)
        _, _, ta, tb = steps[0]
        try:
            emb([ta, tb])
        except Exception as e:                          # noqa: BLE001
            job.fail("fidelity", f"임베딩 실패: {str(e)[:120]}", "Ollama 상태 확인 후 다시")
            job.skip_rest("앞 단계 실패로 멈춤")
            return {"state": "failed"}
        base = X._cos(vec[ta], vec[tb])
        fid = {"recomputed": round(base, 4), "stored": stored, "diff": round(base - stored, 4),
               "self_a": round(X._cos(vec[ta], A["emb"]), 4), "self_b": round(X._cos(vec[tb], B["emb"]), 4)}
        if abs(base - stored) > X.FIDELITY_TOL:
            job.fail("fidelity", f"다시 계산 {base:.3f} · 저장값 {stored:.3f} · 차이 {abs(base - stored):.3f} > {X.FIDELITY_TOL}",
                     "저장 벡터가 지금 글과 다릅니다(낡은 벡터) — 다음 임베딩 뒤에 다시")
            job.step("fidelity")["result"] = fid
            job.skip_rest("확인 실패라 멈춤 — 설명이 유효하지 않음")
            return {"state": "fidelity_fail", "fidelity": fid}
        job.done("fidelity", fid, f"차이 {abs(base - stored):.3f} ✓ 설명 유효")
        out = []
        for k, lab, ta, tb in steps[1:]:
            job.start(k)
            if ta == steps[0][2] and tb == steps[0][3]:
                r = {"key": k, "label": lab, "score": round(base, 4), "delta": 0.0, "absent": True}
                job.done(k, r, "두 공고 모두 이 항목 없음")
                out.append(r)
                continue
            try:
                emb([ta, tb])
            except Exception as e:                      # noqa: BLE001
                job.fail(k, f"임베딩 실패: {str(e)[:120]}", "Ollama 상태 확인 후 다시")
                job.skip_rest("앞 단계 실패로 멈춤")
                return {"state": "failed", "fidelity": fid, "rows": out}
            s = X._cos(vec[ta], vec[tb])
            r = {"key": k, "label": lab, "score": round(s, 4), "delta": round(s - base, 4)}
            out.append(r)
            job.done(k, r)
        job.start("diag")
        solo = []
        try:
            ts = [X.field_text(seg, f) for f, _ in diag_fields for seg in (seg_a, seg_b)]
            emb(ts)
            for f, lab in diag_fields:
                solo.append({"f": f, "label": lab,
                             "cos": round(X._cos(vec[X.field_text(seg_a, f)], vec[X.field_text(seg_b, f)]), 4)})
            job.done("diag", solo, f"{len(solo)}개 항목")
        except Exception as e:                          # noqa: BLE001
            job.fail("diag", f"임베딩 실패: {str(e)[:120]}", "진단만 빠졌습니다 — 위 결과는 유효")
        res = {"key": key, "a": a_id, "b": b_id, "fidelity": fid, "rows": out, "solo": solo,
               "n_embed": len(vec), "took_s": round(time.time() - t0, 1), "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "model": X.EMBED_MODEL}
        X.save_cache(res)
        return {"state": "done", **res}

    return {"job": jobs.submit(job, fn).public()}


class Handler(BaseHTTPRequestHandler):
    server_version = "recsys/2"

    def log_message(self, fmt, *args):  # noqa: D102 — 조용히
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _guard(self, fn) -> None:
        try:
            fn()
        except (ValueError, KeyError) as e:
            self._json({"error": str(e)}, 400)
        except Exception as e:                                  # noqa: BLE001
            traceback.print_exc()
            # DB 가 꺼져 있어도 서버는 산다 — 화면이 사유를 보여 준다.
            self._json({"error": f"{type(e).__name__}: {e}"}, 503)

    def _job_id(self, q: dict, name: str) -> int:
        jid = quality.find_job(q.get(name) or "")
        if jid is None:
            raise ValueError("공고를 못 찾았다 — id, site-pid(예: wanted-291584), 공고 url 중 하나")
        return jid

    def do_GET(self) -> None:  # noqa: D102
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = u.path
        if p == "/api/summary":
            return self._guard(lambda: self._json(summary()))
        if p == "/api/history":
            def run():
                items = quality.history()
                cur = _cache["data"]
                prev, why = quality.previous_like(cur, items) if cur else (None, "지난 회차 없음")
                self._json({"items": items, "prev": prev, "compare": why or "같은 설정"})
            return self._guard(run)
        if p == "/api/inspect":
            return self._guard(lambda: self._json(quality.inspect(self._job_id(q, "q"))))
        if p == "/api/explain":
            def run():
                a = self._job_id(q, "a")
                if q.get("b"):
                    b = self._job_id(q, "b")
                else:
                    recs = quality.inspect(a, neighbors=False)["recs"]
                    if not recs:
                        raise ValueError("이 공고에는 저장된 추천이 없다 — 규칙을 통과한 후보가 없었다")
                    b = recs[0]["id"]
                self._json(X.pair(a, b))
            return self._guard(run)
        if p == "/api/ollama":
            return self._guard(lambda: self._json(ollama()))
        if p == "/api/jobs":
            return self._json({"items": jobs.listing()})
        if p.startswith("/api/jobs/"):
            j = jobs.get(p.rsplit("/", 1)[-1])
            return self._json(j.public()) if j else self._json({"error": "없는 작업"}, 404)
        if p == "/api/rules/companies":
            return self._guard(lambda: self._json({"items": quality.detector_companies()}))
        if p == "/api/labels":
            def run():
                items = sorted(quality.read_labels(), key=lambda x: x.get("judged_at") or "", reverse=True)[:100]
                self._json({"summary": quality.labels_summary(), "recent": items,
                            "grades": quality.GRADES, "flags": quality.FLAGS, "reasons": quality.REASONS})
            return self._guard(run)
        if p == "/api/rating/next":
            return self._guard(lambda: self._json(quality.rating_next(q.get("judge") or "", q.get("skip") or "")))
        if p == "/api/set":
            def run():
                st = quality.build_set()
                self._json({k: v for k, v in st.items() if k != "sources"} |
                           {"n_main": sum(1 for s in st["sources"] if s["main"]),
                            "n_report": sum(1 for s in st["sources"] if not s["main"]),
                            "n_held_out": sum(1 for s in st["sources"] if s.get("held_out"))})
            return self._guard(run)
        if p == "/api/sample":
            def run():
                n = max(1, min(int(q.get("n") or 5), 20))
                st = quality.build_set()
                srcs = st["sources"][:n]
                f = quality.original_fields([s["source_job"] for s in srcs] +
                                            [c["cand_job"] for s in srcs for c in s["cands"]])
                self._json({"set_version": st["set_version"], "items": [
                    {"source": quality._blind(f[s["source_job"]]),
                     "cands": [quality._blind(f[c["cand_job"]]) for c in s["cands"] if c["cand_job"] in f]}
                    for s in srcs if s["source_job"] in f]})
            return self._guard(run)
        if p == "/guideline":
            return self._send(200, GUIDELINE.read_bytes(), "text/markdown; charset=utf-8")
        # 정적 파일
        name = "index.html" if p in ("/", "") else p.lstrip("/")
        f = (STATIC / name).resolve()
        if STATIC not in f.parents or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    def do_POST(self) -> None:  # noqa: D102
        p = urlparse(self.path).path
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json({"error": "too large"}, 413)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._json({"error": "bad json"}, 400)
        if p == "/api/label":
            return self._guard(lambda: self._json(quality.add_label(body)))
        if p == "/api/record":
            return self._guard(lambda: self._json(start_snapshot(True).public()))
        if p == "/api/refresh":
            return self._guard(lambda: self._json(start_snapshot(False).public()))
        if p == "/api/explain/run":
            def run():
                a = quality.find_job(str(body.get("a") or ""))
                b = quality.find_job(str(body.get("b") or ""))
                if a is None or b is None:
                    raise ValueError("공고를 못 찾았다")
                r = start_ablation(a, b)
                self._json(r, 409 if r.get("busy") else 200)
            return self._guard(run)
        if p.startswith("/api/jobs/") and p.endswith("/cancel"):
            j = jobs.get(p.split("/")[3])
            if not j:
                return self._json({"error": "없는 작업"}, 404)
            j.cancel_flag = True
            return self._json(j.public())
        self._json({"error": "not found"}, 404)


def main() -> None:
    ap = argparse.ArgumentParser(description="추천 품질 콘솔")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"추천 품질 콘솔 http://{args.host}:{args.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
