"""뷰어 API(8771) — 앱 실행과 라우터 등록.

정본 DB(PostgreSQL)를 읽어 뷰어에 답한다. 쓰는 쪽은 크롤 파이프라인(catch_capture)이고
여기는 읽기만 한다. 기능별 코드는 `app/features/<기능>/` 에 있다.

실행:
    python -m app.main                       # 127.0.0.1:8771
    python -m app.main --host 0.0.0.0
    (문서: http://127.0.0.1:8771/api/docs)
"""
from __future__ import annotations

import argparse
import sys
import threading
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.core import exceptions
from app.core.config import settings
from app.features.account import middleware as account_middleware
from app.features.account import router as account
from app.features.mypage import router as mypage   # 내 지원 기록·이력서·관심 분야 — /api/account 아래
from app.features.messages import router as messages   # 메시지함 — 받은 연락·알림 모음
from app.features.integrations import router as integrations   # 회원 연동(Gmail·카카오톡 알림) — 켜기/끄기/해제
from app.features.careers.router import router as careers_router
from app.features.companies.router import router as companies_router
from app.features.company_facts.router import router as company_facts_router
from app.features.docs.router import router as docs_router
from app.features.freelance.router import router as freelance_router
from app.features.hardware.router import router as hardware_router
from app.features.health.router import router as health_router
from app.features.jobs.router import router as jobs_router
from app.features.living.router import router as living_router
from app.features.posts.router import router as posts_router
from app.features.search.router import router as search_router
from app.features.home.router import router as home_router
from app.features.similar.router import router as similar_router
from app.features.resume_review import router as resume_review   # 내 이력서 본문·AI 점검(026) — /api/account 아래
from app.features.resume_fit import router as resume_fit         # 이력서로 맞는 회사 카드·권유(028) — /api/account/fit/*
from app.features.resume_gap import router as resume_gap         # 빈칸 화면 — 공고 줄·배울 것·프로젝트·표시(029) — /api/account/gap/*
from app.features.auto_apply import router as auto_apply         # 자동 지원(043) — /api/account/auto-apply/* · 도우미 /api/auto-apply/agent/*

ROUTERS = [health_router, jobs_router, search_router, similar_router, companies_router,
           posts_router, freelance_router, hardware_router, docs_router, home_router, careers_router,
           company_facts_router, living_router, account.router, mypage.router, integrations.router, messages.router,
           resume_review.router, resume_fit.router, resume_gap.router, auto_apply.router]


def create_app() -> FastAPI:
    app = FastAPI(
        title="jobseeker 뷰어 API",
        description="정본 DB(PostgreSQL)를 읽어 뷰어에 답한다.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    # 개발 중에는 뷰어(5173)와 API(8771)의 오리진이 다르다. 운영은 nginx 가 /api/ 를
    # 같은 오리진으로 프록시한다. 읽기 전용 API 라 자격 증명은 받지 않는다.
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"],
                       allow_headers=["X-Careers-Key"])   # 커리어 후기 원문 열쇠(features/careers)
    app.add_middleware(GZipMiddleware, minimum_size=2048)
    exceptions.install(app)
    account_middleware.install(app)        # 401/403/429 + /api/account/* CSRF·no-store 미들웨어 — 회원 기능만 쓴다
    integrations.install(app)   # 키가 없는 연동을 열면 503
    resume_review.install(app)  # 이력서 경로의 형식 오류(422)가 입력을 되돌려 보내지 않게
    for r in ROUTERS:
        app.include_router(r)

    @app.get("/", include_in_schema=False)
    @app.get("/api", include_in_schema=False)
    @app.get("/api/", include_in_schema=False)
    def root() -> dict:
        # setup-dashboards.sh 의 기동 확인이 / 를 찌른다.
        paths = sorted({route.path for r in ROUTERS for route in r.routes})
        return {"ok": True, "service": "jobseeker-api", "endpoints": paths + ["/api/docs"]}

    return app


app = create_app()


WARM_EVERY_S = 5 * 3600 + 1800                                       # resume_gap.SCREEN_MANY_TTL_S(6시간)보다 조금 짧게


def _warm_plans() -> None:
    """로그인 직후 첫 플랜이 지원 큐 20곳을 정밀 판정하느라 4초 멈추지 않게, 이력서 기능 회원의 플랜을 기동 때·캐시가
    능기 전에 미리 만든다(같은 프로세스의 screen_many 캐시를 채운다)."""
    from app.features.mypage import goal, plan
    from app.features.mypage import repository as mypage_repo
    time.sleep(3)
    while True:
        for uid in sorted(settings.review_allowed_ids or ()):
            try:
                plan.build(uid)
                roles = list((mypage_repo.preferences(uid) or {}).get("roles") or [])
                for size in goal.SIZES:                                  # 목표를 처음 누를 때의 비율 계산(중소 2.3초)을 미리
                    goal.asks_of(size, roles)
            except Exception as e:                                      # noqa: BLE001 — 데우기는 더하기일 뿐
                print(f"[warm] plan user={uid} {type(e).__name__}", file=sys.stderr, flush=True)
        time.sleep(WARM_EVERY_S)


def _warm_map() -> None:
    """채용 지도 첫 화면(전국, 뷰어 기본 조건 closed=hide·unverified=hide)을 기동 때 미리 만든다 — 기동 뒤 첫 손님이
    DB 질의(약 1초)를 기다리지 않게. 그 뒤로는 지도 캐시가 묵은 값을 주며 스스로 새로 만든다(utils.cache stale)."""
    from app.features.jobs import service as jobs
    from app.features.jobs.schemas import JobsQuery
    try:
        jobs.map_points(JobsQuery([], [], [], [], [], [], [], "", False, "hide", "hide", 1, 20))
    except Exception as e:                                              # noqa: BLE001 — 데우기는 더하기일 뿐
        print(f"[warm] map {type(e).__name__}: {e}", file=sys.stderr, flush=True)


def run() -> int:
    ap = argparse.ArgumentParser(description="jobseeker 뷰어 API")
    ap.add_argument("--host", default=settings.host)
    ap.add_argument("--port", type=int, default=settings.port)
    ap.add_argument("--workers", type=int, default=settings.workers)
    args = ap.parse_args()

    import uvicorn

    from app.db.session import redacted_dsn
    from app.features.health.service import stats

    print(f"[*] 정본 DB: {redacted_dsn()}", flush=True)
    try:
        st = stats()
        print(f"[*] 공고 {st['jobs']:,}건(모집중 {st['active']:,}) · 글 {st['posts']:,}건 · "
              f"벡터 {st['job_vectors']:,}개(대기 {st['job_pending']:,}) · 필터 축 {st['job_facets']:,}건",
              flush=True)
        if not st["vector_search"]:
            print("[!] 임베딩이 0건이라 검색이 FTS 로만 돈다.", flush=True)
        if not st["job_facets"]:
            print("[!] job_facet 이 비어 있어 공고 목록이 0건이다. "
                  "catch_capture 에서 `python -m store.jobs.facets` 로 채울 것.", flush=True)
    except Exception as e:                                          # noqa: BLE001
        # 죽지 않는다 — DB 가 살아나면 그대로 답한다. 그동안 뷰어는 정적 파일로 물러선다.
        print(f"[!] 정본 DB 에 못 붙음({e}). 떠 있되 /api/* 는 503 을 돌려준다.", file=sys.stderr, flush=True)
    # 간편로그인은 켜짐/꺼짐만 찍는다 — 키·비밀값은 로그에 남기지 않는다(AppSec spec §7.1).
    from app.features.account import oauth
    on = set(oauth.enabled())
    print("[*] 간편로그인: " + " · ".join(f"{oauth.LABELS[p]}: {'켜짐' if p in on else '꺼짐'}"
                                       for p in oauth.PROVIDERS), flush=True)
    if args.host not in ("127.0.0.1", "localhost", "::1") and not settings.auth_proxy_secret:
        # 0.0.0.0 이면 같은 호스트의 아무 프로세스나 127.0.0.1 로 붙어 X-Real-IP 를 꾸밀 수 있다(펜테스트 P1-P2).
        print("[!] 회원 실패 제한: 8771 이 루프백 밖에도 열려 있다. nginx·serve_viewer 말고는 닿지 않게 하거나 "
              "AUTH_PROXY_SECRET 을 둘 것", flush=True)
    print(f"[*] 뷰어 API: http://{args.host}:{args.port}/api/jobs  (문서 /api/docs)", flush=True)
    if args.workers <= 1:                                           # 일꾼이 여럿이면 캐시가 프로세스마다라 데워 도 소용없다
        threading.Thread(target=_warm_plans, daemon=True, name="warm-plans").start()
        threading.Thread(target=_warm_map, daemon=True, name="warm-map").start()
    uvicorn.run("app.main:app", host=args.host, port=args.port, workers=args.workers,
                log_level="warning", access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
