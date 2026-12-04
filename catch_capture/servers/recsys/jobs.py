"""콘솔에서 누른 일(다시 재기·기록·다시 계산해서 보기)을 서버 스레드에서 단계별로 돌린다.

화면은 `GET /api/jobs/<id>` 를 짧게 폴링해 단계 목록(대기 → 진행 → 끝/실패/건너뜀), 단계마다 걸린 초,
끝난 단계의 결과 숫자, 전체 n/N 과 남은 시간 추정을 그린다. 작업은 페이지를 옮겨도 서버에 남는다(최근 30개).
"""
from __future__ import annotations

import itertools
import threading
import time
import traceback

_jobs: dict[str, "Job"] = {}
_lock = threading.Lock()
_ids = itertools.count(1)
KEEP = 30


class Cancelled(Exception):
    pass


class Job:
    def __init__(self, kind: str, title: str, steps: list[tuple[str, str]], meta: dict | None = None):
        self.id = f"{kind}-{next(_ids)}"
        self.kind, self.title, self.meta = kind, title, meta or {}
        self.steps = [{"key": k, "label": lab, "status": "queued", "elapsed": None, "result": None,
                       "note": "", "next": ""} for k, lab in steps]
        self.state = "running"
        self.created = time.time()
        self.ended: float | None = None
        self.error = ""
        self.result: dict | None = None
        self.cancel_flag = False
        self._t: dict[str, float] = {}

    # 단계 조작 — 러너가 부른다
    def step(self, key: str) -> dict:
        return next(s for s in self.steps if s["key"] == key)

    def start(self, key: str) -> None:
        if self.cancel_flag:
            raise Cancelled()
        s = self.step(key)
        s["status"] = "running"
        self._t[key] = time.time()

    def done(self, key: str, result=None, note: str = "", status: str = "done") -> None:
        s = self.step(key)
        s["status"] = status
        s["elapsed"] = round(time.time() - self._t.get(key, time.time()), 2)
        s["result"], s["note"] = result, note

    def fail(self, key: str, note: str, nxt: str = "") -> None:
        s = self.step(key)
        s["status"] = "failed"
        s["elapsed"] = round(time.time() - self._t.get(key, time.time()), 2)
        s["note"], s["next"] = note, nxt

    def skip_rest(self, note: str) -> None:
        for s in self.steps:
            if s["status"] in ("queued", "running"):
                s["status"], s["note"] = "skipped", note

    def public(self) -> dict:
        n = len(self.steps)
        fin = [s for s in self.steps if s["status"] in ("done", "failed", "skipped")]
        times = [s["elapsed"] for s in self.steps if s["status"] == "done" and s["elapsed"] is not None]
        left = n - len(fin)
        eta = round(sum(times) / len(times) * left, 1) if times and self.state == "running" else None
        return {"id": self.id, "kind": self.kind, "title": self.title, "meta": self.meta, "state": self.state,
                "steps": self.steps, "n": n, "finished": len(fin), "eta_s": eta, "error": self.error,
                "created": time.strftime("%H:%M:%S", time.localtime(self.created)),
                "elapsed": round((self.ended or time.time()) - self.created, 1),
                "result": self.result if self.state != "running" else None}


def submit(job: Job, fn) -> Job:
    """fn(job) 을 스레드에서 돌린다. fn 은 job.start/done/fail 로 단계를 채우고 결과 dict 를 돌려준다."""
    with _lock:
        _jobs[job.id] = job
        old = sorted(_jobs.values(), key=lambda j: j.created)[:-KEEP]
        for j in old:
            if j.state != "running":
                _jobs.pop(j.id, None)

    def run():
        try:
            job.result = fn(job)
            if job.state == "running":
                job.state = "failed" if any(s["status"] == "failed" for s in job.steps) else "done"
        except Cancelled:
            job.state = "cancelled"
            job.skip_rest("멈춤 — 사용자가 멈추기를 눌렀음")
        except Exception as e:                              # noqa: BLE001
            traceback.print_exc()
            job.state = "failed"
            job.error = f"{type(e).__name__}: {e}"
            for s in job.steps:
                if s["status"] == "running":
                    s["status"], s["note"] = "failed", job.error
            job.skip_rest("앞 단계가 실패해 멈춤")
        finally:
            job.ended = time.time()

    threading.Thread(target=run, daemon=True, name=job.id).start()
    return job


def get(job_id: str) -> Job | None:
    return _jobs.get(job_id)


def running(kind: str | None = None) -> list[Job]:
    return [j for j in _jobs.values() if j.state == "running" and (kind is None or j.kind == kind)]


def listing() -> list[dict]:
    js = sorted(_jobs.values(), key=lambda j: j.created, reverse=True)
    return [j.public() for j in js]
