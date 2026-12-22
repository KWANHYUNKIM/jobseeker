"""내 PC 지원 도우미 — 서버 대기열(/api/auto-apply/agent)에서 일감을 받아 도우미 전용 Chrome 프로필로 내고 결과를 보고한다.

    python -m apply_agent run            # 계속 돈다(일감이 없으면 poll_s 마다 묻는다)
    python -m apply_agent once           # 한 건만
    python -m apply_agent once --dry-run # 채우기까지만(제출 안 함) — 처음 써 볼 때
    python -m apply_agent login saramin  # 도우미 Chrome 으로 사이트를 열어 한 번 로그인해 둔다(사람인·잡코리아·원티드·gmail)

설정: apply-agent/config.json(config.example.json 을 복사). 토큰은 홈 › ⑤ 자동 지원 › '도우미 연결'에서 받는다.
연락처·이력서 PDF 는 이 PC 의 config.json 에만 있다 — 서버로 보내지 않는다(서버는 결과·채운 칸 이름만 받는다).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

from apply_agent import sites

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGIN_URLS = {"saramin": "https://www.saramin.co.kr/zf_user/auth", "jobkorea": "https://www.jobkorea.co.kr/Login/Login_Tot.asp",
              "wanted": "https://www.wanted.co.kr/", "gmail": "https://mail.google.com/"}


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg.setdefault("server", "http://127.0.0.1:8771")
    cfg.setdefault("poll_s", 30)
    cfg.setdefault("wait_human_s", 600)
    cfg.setdefault("chrome_profile", os.path.join(os.environ.get("LOCALAPPDATA", HERE), "jobseeker-apply", "profile"))
    cfg.setdefault("receipts_dir", os.path.join(HERE, "receipts"))
    if cfg.get("resume_pdf") and not os.path.isfile(cfg["resume_pdf"]):
        raise SystemExit(f"config.json 의 resume_pdf 파일이 없어요: {cfg['resume_pdf']}")
    return cfg


class Server:
    def __init__(self, base: str, token: str) -> None:
        self.base, self.token = base.rstrip("/"), token

    def post(self, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)

    def claim(self) -> dict:
        return self.post("/api/auto-apply/agent/claim")

    def report(self, jid: int, result: sites.Result) -> dict:
        return self.post(f"/api/auto-apply/agent/jobs/{jid}/report",
                         {"status": result.status, "error": result.error, "question": result.question,
                          "receipt": result.receipt, "steps": result.steps[-50:]})


def open_browser(cfg: dict):                                          # noqa: ANN201
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    os.makedirs(cfg["chrome_profile"], exist_ok=True)
    kw = {"headless": bool(cfg.get("headless", False)), "accept_downloads": False, "viewport": {"width": 1280, "height": 900}}
    try:
        ctx = pw.chromium.launch_persistent_context(cfg["chrome_profile"], channel="chrome", **kw)
    except Exception:                                                 # noqa: BLE001 — 설치된 Chrome 이 없으면 Playwright Chromium
        ctx = pw.chromium.launch_persistent_context(cfg["chrome_profile"], **kw)
    return pw, ctx


def run_one(server: Server, ctx, cfg: dict, *, dry_run: bool) -> str | None:  # noqa: ANN001
    got = server.claim()
    job = got.get("job")
    if not job:
        return "paused" if got.get("paused") else None
    adapter = sites.ADAPTERS.get(job["adapter"])
    c = sites.Ctx(profile=cfg.get("profile") or {}, answers=got.get("answers") or {}, resume_pdf=cfg.get("resume_pdf"),
                  submit=bool(job.get("submit", True)), dry_run=dry_run, wait_human_s=int(cfg["wait_human_s"]),
                  receipts_dir=cfg["receipts_dir"])
    page = None
    try:
        page = ctx.new_page()
        result = adapter(page, job, c) if adapter else sites.Result("failed", error=f"모르는 방식: {job['adapter']}")
    except Exception as e:                                            # noqa: BLE001 — 한 공고의 실패가 도우미를 죽이지 않게
        result = sites.Result("failed", error=f"{type(e).__name__}: {str(e)[:200]}", steps=c.steps)
    if result.status == "dry_run":
        result = sites.Result("needs_human", error="시험 실행(--dry-run) — 채우기까지만 했어요", receipt=result.receipt,
                              steps=result.steps)
    server.report(job["id"], result)
    print(f"[apply-agent] job={job['id']} adapter={job['adapter']} status={result.status} {result.error or ''}", flush=True)
    if page is not None and result.status != "needs_human":
        try:
            page.close()
        except Exception:                                             # noqa: BLE001 — 창이 이미 닫혔다
            pass
    return result.status


def alive(ctx) -> bool:                                               # noqa: ANN001
    """도우미 Chrome 이 아직 살아 있나 — 회원이 창을 닫으면 다음 바퀴에 다시 뛄운다."""
    try:
        _ = ctx.pages
        return ctx.browser is None or ctx.browser.is_connected()
    except Exception:                                                 # noqa: BLE001
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="apply_agent")
    ap.add_argument("cmd", choices=["run", "once", "login"])
    ap.add_argument("site", nargs="?")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    pw, ctx = open_browser(cfg)
    try:
        if a.cmd == "login":
            page = ctx.new_page()
            page.goto(LOGIN_URLS.get(a.site or "", a.site or "about:blank"))
            input("도우미 Chrome 창에서 로그인한 뒤 여기서 Enter 를 누르세요… ")
            return 0
        server = Server(cfg["server"], cfg["token"])
        while True:
            try:
                if not alive(ctx):
                    print("[apply-agent] 도우미 Chrome 이 닫혀 다시 뛄워요", flush=True)
                    try:
                        ctx.close()
                    except Exception:                                 # noqa: BLE001
                        pass
                    pw.stop()
                    pw, ctx = open_browser(cfg)
                did = run_one(server, ctx, cfg, dry_run=a.dry_run)
            except urllib.error.HTTPError as e:
                print(f"[apply-agent] 서버가 거절했어요({e.code}) — 토큰을 확인하세요", file=sys.stderr, flush=True)
                return 2
            except urllib.error.URLError as e:
                print(f"[apply-agent] 서버에 못 붙었어요({e.reason}) — {cfg['poll_s']}초 뒤 다시", file=sys.stderr, flush=True)
                did = None
            except Exception as e:                                    # noqa: BLE001 — 한 바퀴의 오류가 도우미를 죽이지 않게
                print(f"[apply-agent] 이번 바퀴 실패: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr, flush=True)
                did = None
            if a.cmd == "once":
                return 0
            if not did or did == "paused":
                time.sleep(int(cfg["poll_s"]))
    finally:
        try:
            ctx.close()
            pw.stop()
        except Exception:                                             # noqa: BLE001 — 이미 닫혔다
            pass


if __name__ == "__main__":
    raise SystemExit(main())
