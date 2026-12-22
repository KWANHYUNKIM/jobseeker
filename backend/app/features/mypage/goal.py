"""⑤ 목표까지 남은 길(시안 v5) — 목표 규모(대기업·중견·중소)의 모집중 공고만 모아
지금 위치(판정 분포) · 무엇이 막나(어려움의 첫 이유) · 자주 비는 기술(내 직군 공고의 빈칸) · 요즘 무엇을 묻나(공고 글 비율)를
판정 표(044)에서 바로 세고, '무엇을 하면 몇 곳이 바뀌나'는 이력서에 한 줄을 더한 가정으로 그 공고들을 judge_fast 로 다시
판정한다(대기업 1,339곳 약 5초 — 요청 밖 스레드, app_goal 에 이 판·이 목표로 둔다).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter

from app.features.mypage import repository as repo

SIZES = ("대기업", "중견기업", "중소기업")
REASON_TEXT = {"years": "경력 연수", "role": "다른 직군", "req": "필수 요건", "enroll": "재학·졸업 조건", "edge": "경계",
               "domain": "도메인 경험", "cond": "근무 조건"}
FIXED = {"years", "role", "enroll", "cond"}                          # 이력서·프로젝트로 바꿀 수 없는 이유
ASKS = [("대용량·트래픽", r"대용량|대규모|트래픽|TPS|high[- ]traffic"),
        ("AI·LLM 활용", r"LLM|생성형|GenAI|RAG|AI Agent|에이전트|LangChain|프롬프트"),
        ("모니터링", r"모니터링|Observability|Prometheus|Grafana|Datadog"),
        ("코딩테스트·과제", r"코딩\s*테스트|과제|Coding Test"),
        ("테스트 코드", r"테스트 코드|TDD|단위 테스트|unit test"),
        ("자격증", r"정보처리기사|SQLD|자격증")]
# 비는 기술 → 프로젝트 문장 조각(요즘 대기업 공고가 묻는 꼴: 수치·운영·비동기·관측)
PIECES = {
    "AWS": "AWS(EC2·RDS·S3)에 배포하고 IaC(Terraform)로 관리", "Kubernetes": "Kubernetes(EKS)로 배포·오토스케일링",
    "MSA": "서비스를 MSA 3개로 나누고 API Gateway 로 묶음", "Kafka": "Kafka 로 이벤트를 비동기 처리(재시도·DLQ)",
    "Linux": "Linux 서버를 직접 운영(쉘 스크립트·로그 분석)", "Kotlin": "Kotlin + Spring Boot 로 API 작성",
    "Redis": "Redis 캐시로 조회 응답 시간 단축", "Docker": "Docker 로 컨테이너화", "Go": "Go 로 고성능 워커 작성",
    "GCP": "GCP(GKE·Cloud SQL)에 배포", "MongoDB": "MongoDB 로 로그성 데이터 저장", "Elasticsearch": "Elasticsearch 로 검색 구현",
    "GraphQL": "GraphQL API 제공", "Spark": "Spark 로 배치 집계", "Airflow": "Airflow 로 파이프라인 스케줄링",
    "SQL": "SQL 실행 계획을 보고 인덱스 튜닝", "JPA": "JPA N+1 문제를 찾아 해결", "Python": "Python(FastAPI)으로 API 작성",
    "Java": "Java·Spring Boot 로 API 작성", "Spring": "Spring Boot 로 API 작성", "MySQL": "MySQL 쿼리 튜닝",
}
TAIL = "Prometheus·Grafana 로 모니터링하고 nGrinder 부하 테스트로 TPS 를 2배 이상 개선"
LLM = "OpenAI API 와 pgvector 로 RAG 검색(LLM) 기능 추가"
CLOUD = {"AWS", "Kubernetes", "MSA", "Kafka", "GCP", "Docker"}
SIMS_STALE_S = 120                                                  # 'running' 인데 이만큼 지나면 죽은 것으로 보고 다시 띄운다
BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _log(event: str, **kv) -> None:                                  # noqa: ANN003
    print(f"[goal] {event} " + " ".join(f"{k}={v}" for k, v in kv.items()), file=sys.stderr, flush=True)


ASKS_TTL_S = 6 * 3600                                                # API 기동 데우기(main._warm_plans)가 5시간 반마다 다시 셈다
_ASKS: dict[tuple, tuple[float, list, int]] = {}                      # (규모, 직군) → (셈 시각, 비율, 글 수)
_ASK_RX = [(lab, re.compile(rx, re.I)) for lab, rx in ASKS]


def asks_of(size: str, roles: list[str]) -> tuple[list[dict], int]:
    """'요즘 무엇을 묻나' 비율 — 중소기업은 공고 글 14,553건을 정규식 6개로 훑는 데 2.3초라, 규모·직군마다 한 시간 기억한다
    (다시 판정이 도는 동안 화면이 3초마다 물어도 다시 세지 않는다)."""
    key = (size, tuple(sorted(roles)))
    hit = _ASKS.get(key)
    if hit and time.time() - hit[0] < ASKS_TTL_S:
        return hit[1], hit[2]
    texts = repo.posting_texts(size, roles)
    asks = [{"label": lab, "share": round(100 * sum(1 for t in texts if rx.search(t)) / len(texts)) if texts else None}
            for lab, rx in _ASK_RX]
    _ASKS[key] = (time.time(), asks, len(texts))
    return asks, len(texts)


def report(uid: int) -> dict:
    from app.features.mypage.browse import _rows
    g = repo.goal(uid) or {}
    size = g.get("size")
    if size not in SIZES:
        return {"size": None}
    run = repo.verdict_run(uid) or {}
    rows = _rows(uid, size, run)                                        # 판정이 새로 돌 때만 다시 읽는다(③ 목록과 같은 기억)
    pos = Counter(r["v_band"] for r in rows)
    blockers = Counter(r["v_reason"] or "req" for r in rows if r["v_band"] == "low")
    prefs = repo.preferences(uid) or {}
    roles = list(prefs.get("roles") or [])
    def is_mine(r: dict) -> bool:                                     # 관심 직군이 없으면 판정기가 '다른 직군'으로 본 공고를 뺀다
        return bool(set(r["roles"] or []) & set(roles)) if roles else r["v_reason"] != "role"

    mine = [r for r in rows if is_mine(r)]
    gaps = Counter(g2["stacks"][0] for r in mine for g2 in (r["v_gaps"] or []) if g2.get("stacks"))
    asks, n_texts = asks_of(size, roles)
    top = [{"stack": s, "n": n} for s, n in gaps.most_common(5)]
    status, sims = g.get("sims_status"), g.get("sims")
    age = (dt.datetime.now(dt.timezone.utc) - g["updated_at"]).total_seconds() if g.get("updated_at") else 1e9
    alive = status == "running" and age < SIMS_STALE_S
    fresh = status == "done" and sims and sims.get("version_seq") == run.get("version_seq")
    if not fresh and not alive and status != "failed":
        start_sims(uid, size, [t["stack"] for t in top])
        status = "running"
    if not fresh:
        sims = None
    return {"size": size, "roles": roles, "n": len(rows), "n_mine": len(mine), "position": {b: pos.get(b, 0) for b in ("high", "mid", "low", "none")},
            "blockers": [{"code": c, "label": REASON_TEXT.get(c, c), "n": n, "fixed": c in FIXED} for c, n in blockers.most_common(5)],
            "gaps": top, "asks": asks, "n_texts": n_texts, "sims": sims, "sims_status": status}


def project_text(stacks: list[str]) -> tuple[str, str]:
    picked = [s for s in stacks if s in PIECES][:4]
    if not picked:
        return "실전 백엔드 프로젝트", f"주문 API 를 만들어 배포하고 {TAIL}"
    name = "클라우드 주문 서비스" if CLOUD & set(picked) else f"{' · '.join(picked[:2])} 실전 프로젝트"
    return name, "주문 서비스를 만들며 " + ", ".join(PIECES[s] for s in picked) + f". {TAIL}."


def certs_for(stacks: list[str], have: str) -> list[str]:
    out = [c for c in ("SQLD", "정보처리기사") if c not in have]
    if "AWS" in stacks and "AWS Certified" not in have:
        out.append("AWS Certified Solutions Architect - Associate")
    return out[:2]


def simulate(uid: int, size: str, top: list[str]) -> dict:
    """이력서에 한 줄을 더한 가정 3가지로 그 규모 공고를 다시 판정한다. 기준은 판정 표(같은 판정기로 이미 매긴 값)이고,
    다시 판정은 판정 워커의 프로세스 풀로 나눈다(중소기업 14,553곳 × 3 을 한 프로세스로 하면 몇 분)."""
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_fit import service as fit_service
    from app.features.resume_gap import repository as gap_repo
    from app.features.resume_gap import service as g
    from app.features.resume_gap import verdicts as V
    rid = gap_repo.latest_resume_with_body(uid)
    v = fit_repo.latest_version(uid, rid)
    p, secs, _ = g._profile(uid, v)
    rows = repo.verdict_rows(uid, size)
    ids = [r["v_job_id"] for r in rows]
    vocab = fit_repo.stack_vocab()
    pool = V.make_pool() if len(ids) >= V.CHUNK else None

    def count(secs2: dict) -> dict:
        if (repo.goal(uid) or {}).get("size") != size:                  # 그사이 목표를 바꿨다 — 버릴 계산에 CPU 를 쓰지 않는다
            raise GoalChanged(size)
        p2 = fit_service.build_profile(secs2, None, vocab)
        chunks = [(ids[i:i + V.CHUNK], p2, secs2) for i in range(0, len(ids), V.CHUNK)]
        c: Counter = Counter()
        for got in (pool.map(V._judge_chunk, chunks) if pool else map(V._judge_chunk, chunks)):
            c.update(b["band"] for _, b in got)
        return {b: c.get(b, 0) for b in ("high", "mid", "low", "none")}

    base = {b: 0 for b in ("high", "mid", "low", "none")}
    base.update(Counter(r["v_band"] for r in rows))
    name, text = project_text(top)
    proj = dict(secs, project=(secs.get("project") or "") + "\n" + text)
    with_llm = dict(proj, project=proj["project"] + " " + LLM + ".")
    certs = certs_for(top, " ".join(secs.values()))
    cert_secs = dict(secs, edu=(secs.get("edu") or "") + "\n" + ", ".join(certs))
    out = []
    try:
        for key, title, body, s2 in [("project", name, text, proj), ("llm", "+ LLM 기능 하나", LLM, with_llm),
                                     ("certs", "자격증만(" + " · ".join(c.split(" - ")[0] for c in certs) + ")", ", ".join(certs), cert_secs)]:
            c = count(s2)
            out.append({"key": key, "title": title, "body": body, "bands": c,
                        "delta": {"high": c["high"] - base["high"], "mid": c["mid"] - base["mid"]}})
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)
    out[1]["delta"] = {"high": out[1]["bands"]["high"] - out[0]["bands"]["high"], "mid": out[1]["bands"]["mid"] - out[0]["bands"]["mid"]}
    return {"version_seq": v["seq"], "version_id": v["id"], "base": base, "n": len(ids), "options": out}


def start_sims(uid: int, size: str, top: list[str]) -> None:
    """다시 판정은 약 5초 CPU — API 프로세스의 스레드로 돌리면 GIL 때문에 그동안 다른 요청(플랜·목록)이 다 느려진다.
    따로 띄운 파이썬 프로세스가 계산해 app_goal 에 쓴다(화면은 sims_status 를 보고 3초마다 다시 묻는다)."""
    repo.save_sims(uid, size, None, "running", None)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([sys.executable, "-m", "app.features.mypage.goal", str(uid), size, json.dumps(top)], cwd=BACKEND,
                     stdout=subprocess.DEVNULL, stderr=None, creationflags=flags)


class GoalChanged(Exception):
    pass


def run_sims(uid: int, size: str, top: list[str]) -> None:
    try:
        sims = simulate(uid, size, top)
        repo.save_sims(uid, size, sims["version_id"], "done", sims)
        _log("sims_done", user=uid, size=size, n=sims["n"])
    except GoalChanged:
        _log("sims_dropped", user=uid, size=size)
    except Exception as e:                                              # noqa: BLE001 — 실패는 화면에 '계산 못 함'으로
        repo.save_sims(uid, size, None, "failed", None)
        _log("sims_failed", user=uid, why=f"{type(e).__name__}: {str(e)[:200]}")


def set_goal(uid: int, size: str | None) -> dict:
    repo.save_goal(uid, size if size in SIZES else None)      # 목표를 다시 고르면 실패한 계산도 다시 한다(status none)
    return report(uid)


if __name__ == "__main__":
    run_sims(int(sys.argv[1]), sys.argv[2], json.loads(sys.argv[3]))
