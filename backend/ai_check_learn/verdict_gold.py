"""서류 판정 검증셋 — 이력서 × 공고 쌍에 사람이 정답 등급(high|mid|low)을 달고, 지금 판정과 얼마나 맞는지 잰다.

실제 지원 결과(passrate)가 모이기 전까지 판정 규칙(resume_gap.screen)을 고칠 때마다 이 일치율로 비교한다.
  python -m ai_check_learn.verdict_gold export      # var/ai_check_learn/verdict_gold.csv (human_band 칸은 비워 둔다)
  python -m ai_check_learn.verdict_gold score       # 사람이 채운 줄만 다시 판정해 일치율·혼동표를 낸다
  python -m ai_check_learn.verdict_gold packets     # 쌍마다 이력서 전문·공고 전문(지금 판정 빼고) → verdict_packets.jsonl
  python -m ai_check_learn.verdict_gold score-ai    # AI 채점자(verdict_ai.jsonl) 등급과의 일치율

AI 채점자: 판정을 만드는 쪽(규칙·qwen3)과 다른, 더 강한 모델이 회사를 인터넷으로 조사해 단 등급. 사람 정답과 섞지 않는다 —
같은 모델이 만들고 채점하면 점수만 오르기 때문이다(예전 0.676 부풀림).

이력서: DB 의 이력서(가장 새 판) + GOLD_RESUMES 의 예시 이력서(DB 에 넣지 않는다). 공고: 이력서마다 같은 직군 5 · 다른 직군 5,
시드 고정. CSV 에는 회사·공고명·판정만 남기고 이력서 글은 남기지 않는다.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
import functools
import json
import random
import sys
from collections import Counter

from .data import OUT

CSV = OUT / "verdict_gold.csv"
PACKETS = OUT / "verdict_packets.jsonl"
POOL = OUT / "verdict_pool.jsonl"         # 자율 학습(verdict_learn)이 회차마다 더하는 쌍 — CSV(사람이 엑셀로 열 수 있다)는 건드리지 않는다
AI = OUT / "verdict_ai.jsonl"             # {key, band, reasons, sources, judge}
HUMAN = OUT / "verdict_human.jsonl"   # 콘솔(8777)에서 고른 등급 — CSV 칸보다 우선(엑셀로 열어 둔 CSV 를 같이 쓰지 않게)
BANDS = ("high", "mid", "low")
MIN_LABELED = 30
PASS_RATE = 0.8
SCAN = 200
QUOTA = 4                        # 이력서마다 등급별 — 한 이력서가 칸을 다 채우지 않게
NONE_MAX = 2
OTHER = 3
SEED = 20261215
FIELDS = ["pair", "resume", "resume_summary", "job_key", "company", "title", "roles", "posting_summary", "human_band", "note",
          "model_band", "model_reasons"]                 # 판정 열은 맨 뒤 — 정답을 매길 때 앞에 보이지 않게(앵커링)

GOLD_RESUMES: dict[str, dict] = {
    "ex-backend-4y": {"roles": ["백엔드"], "secs": {
        "intro": "결제·주문 백엔드를 만드는 4년 차 서버 개발자입니다",
        "career": "가나다페이 · 백엔드 개발자 · 2021.03 ~ 2025.06\n- Java, Spring Boot 로 결제 승인 API 를 설계·개발해 하루 120만 건을 처리했습니다\n"
                  "- MySQL 인덱스와 쿼리를 튜닝해 정산 배치 시간을 40분에서 9분으로 줄였습니다\n"
                  "- Redis 캐시를 도입해 주문 조회 응답 시간을 230ms 에서 60ms 로 낮췄습니다\n"
                  "- Kafka 로 주문 이벤트를 비동기 처리하고 GitHub Actions 로 배포 파이프라인을 만들었습니다\n"
                  "- AWS EC2·RDS 위에서 Docker 로 서비스를 운영하며 JUnit 테스트 커버리지를 75% 로 올렸습니다",
        "project": "",
        "skill": "Java, Spring Boot, JPA, MySQL, Redis, Kafka, AWS, Docker, Git, JUnit",
        "edu": "한국대학교 컴퓨터공학 학사 · 2015.03 ~ 2021.02"}},
    "ex-frontend-new": {"roles": ["프론트엔드"], "secs": {
        "intro": "사용자 화면을 만드는 신입 프론트엔드 개발자입니다",
        "career": "",
        "project": "모임 관리 웹 · 2025.03 ~ 2025.08\n- React, TypeScript 로 일정·참석 화면을 만들었습니다\n- Next.js 로 첫 화면 렌더링 시간을 줄였습니다",
        "skill": "React, TypeScript, JavaScript, Next.js, Tailwind CSS",
        "edu": "한국대학교 컴퓨터공학 학사 · 2021.03 ~ 2026.02"}},
    "ex-data-5y": {"roles": ["데이터"], "secs": {
        "intro": "데이터 파이프라인을 만드는 5년 차 데이터 엔지니어입니다",
        "career": "가나다커머스 · 데이터 엔지니어 · 2021.01 ~ 2026.01\n- Airflow 와 Spark 로 주문 집계 파이프라인을 만들었습니다\n- Kafka 로 실시간 이벤트를 BigQuery 에 적재했습니다",
        "project": "",
        "skill": "Python, SQL, Spark, Airflow, Kafka, BigQuery",
        "edu": "한국대학교 통계학 학사 · 2014.03 ~ 2020.02"}},
    "ex-embedded-student": {"roles": ["펌웨어/임베디드"], "secs": {
        "intro": "임베디드 시스템을 공부하는 전자공학과 학생입니다",
        "career": "",
        "project": "드론 자세 제어 · 2025.03 ~ 2025.12\n- STM32 와 FreeRTOS 로 센서 읽기·모터 제어 펌웨어를 C 로 짰습니다\n- 저전력 모드로 배터리 시간을 늘렸습니다",
        "skill": "C, C++, FreeRTOS, STM32, Python",
        "edu": "한국대학교 전자공학 재학 중 · 2022.03 ~ 2027.02 졸업예정"}},
}

# 같은 직군 후보는 이력서 기술과 많이 겹치는 공고부터(무작위로만 고르면 '높음' 이 거의 안 나와 높음 정밀도를 잴 수 없다).
_JOBS = """
SELECT j.site::text AS site, j.pid FROM job j JOIN job_facet f ON f.job_id = j.id JOIN job_state s ON s.job_id = j.id
 WHERE s.status = 'active' AND coalesce(j.qualifications, '') <> '' AND %s {op} ANY(f.roles)
 ORDER BY cardinality(ARRAY(SELECT unnest(f.stacks_lc) INTERSECT SELECT unnest(%s::text[]))) DESC,
          md5(j.site::text || j.pid || %s) LIMIT %s
"""


def _resumes() -> list[tuple[str, dict, dict | None]]:
    from app.db.session import fetch_all
    from app.features.account import repository as account_repo
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_gap.service import _sections
    out = []
    for r in fetch_all("SELECT id, user_id FROM app_resume ORDER BY id"):
        v = fit_repo.latest_version(r["user_id"], r["id"])
        if v:
            out.append((f"db-{r['id']}", _sections(v), account_repo.preferences(r["user_id"])))
    out += [(k, ex["secs"], {"roles": ex["roles"]}) for k, ex in GOLD_RESUMES.items()]
    return out


def _checked(key: str) -> list[dict]:
    """실제 회원 이력서(db-N)면 그 회원이 검사한 공고 — 사용자가 실제로 보는 조합이라 '높음' 표본이 여기서 나온다."""
    if not key.startswith("db-"):
        return []
    from app.db.session import fetch_all
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_gap import compute
    from app.features.resume_gap import repository as repo
    r = fetch_all("SELECT id, user_id FROM app_resume WHERE id = %s", (int(key[3:]),))
    v = fit_repo.latest_version(r[0]["user_id"], r[0]["id"]) if r else None
    keys = [x["key"] for x in repo.checked_jobs(r[0]["user_id"], v["id"], compute.GAP_VER)] if v else []
    return [{"site": s, "pid": p} for s, _, p in (k.partition("-") for k in keys)]


def _judge(secs: dict, prefs: dict | None, site: str, pid: str) -> tuple[dict, dict, list[dict], dict] | None:
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_fit import service as fit_service
    from app.features.resume_gap import repository as repo
    from app.features.resume_gap import service as gap_service
    row = repo.job_by_key(site, pid)
    if not row:
        return None
    p = fit_service.build_profile(secs, prefs, fit_repo.stack_vocab())
    body = gap_service.evaluate(row, p, secs, prefs, gap_service._names(row))
    return row, body["verdict"], body["lines"], p


def export() -> int:
    """같은 직군 공고를 SCAN 개까지 판정해 등급마다 QUOTA 쌍씩(높음이 드물어 거짓 '높음'을 따로 재려면 층화가 필요),
    다른 직군은 이력서마다 OTHER 쌍."""
    from app.db.session import fetch_all
    from app.features.resume_gap.screen import resume_roles
    from app.features.resume_fit import repository as fit_repo
    from app.features.resume_fit import service as fit_service
    rows: list[dict] = []
    for key, secs, prefs in _resumes():
        picked: dict[str, list[dict]] = {b: [] for b in (*BANDS, "none", "other")}
        prof = fit_service.build_profile(secs, prefs, fit_repo.stack_vocab())
        roles = resume_roles(prof) or ["백엔드"]
        rsum = f"{'·'.join(roles)} · 경력 {prof['years'] if prof['years'] is not None else '?'}년 · {', '.join(prof['stacks'][:6])}"
        mine = [s.lower() for s in prof["stacks"]]
        same = fetch_all(_JOBS.format(op="="), (roles[0], mine, f"{SEED}{key}", SCAN))
        other = fetch_all(_JOBS.format(op="<>"), (roles[0], [], f"{SEED}{key}x", OTHER))
        for j, bucket in [(j, "other") for j in other] + [(j, None) for j in _checked(key) + same]:
            got = _judge(secs, prefs, j["site"], j["pid"])
            if not got:
                continue
            row, v, lines, _ = got
            slot = bucket or v["band"]
            cap = QUOTA if slot in BANDS else (NONE_MAX if slot == "none" else OTHER)
            if len(picked[slot]) >= cap:
                if all(len(picked[b]) >= QUOTA for b in BANDS) and bucket is None:
                    break
                continue
            req = [it["text"] for it in lines if it["kind"] == "required"][:3]
            picked[slot].append({"resume": key, "resume_summary": rsum, "posting_summary": " / ".join(req)[:240],
                                 "job_key": f"{j['site']}-{j['pid']}", "company": row["company_name"],
                                 "title": row["title"], "roles": "·".join(row.get("roles") or []), "model_band": v["band"],
                                 "model_reasons": " / ".join(r["text"] for r in v["reasons"]), "human_band": "", "note": ""})
        rows += [r for rs in picked.values() for r in rs]
    random.Random(SEED).shuffle(rows)
    for n, r in enumerate(rows, 1):
        r["pair"] = n
    OUT.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def key(r: dict) -> str:
    """쌍의 이름 — pair 번호는 export 를 다시 돌리면 바뀌므로 이력서·공고로 부른다."""
    return f"{r['resume']}|{r['job_key']}"


def rows() -> list[dict]:
    out: list[dict] = []
    if CSV.exists():
        with CSV.open(encoding="utf-8-sig", newline="") as f:
            out = list(csv.DictReader(f))
    if POOL.exists():
        out += [json.loads(ln) for ln in POOL.read_text("utf-8").splitlines() if ln.strip()]
    return out


def _bands(path) -> dict[str, str]:                                   # noqa: ANN001
    """고른 등급 — 같은 쌍을 다시 고르면 나중 것이 이긴다(되돌리기·다시 채점)."""
    out: dict[str, str] = {}
    if path.exists():
        for ln in path.read_text("utf-8").splitlines():
            try:
                x = json.loads(ln)
            except ValueError:
                continue
            if x.get("band") in BANDS:
                out[x["key"]] = x["band"]
    return out


def ai_labeled() -> list[dict]:
    ai = _bands(AI)
    return [{**r, "human_band": ai[key(r)]} for r in rows() if key(r) in ai]


_PII = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|(?:\+?82[-\s]?)?0\d{1,2}[-\s.]?\d{3,4}[-\s.]?\d{4}")


def packets(keys: set[str] | None = None, path=PACKETS) -> int:  # noqa: ANN001
    """AI 채점자가 읽을 재료 — 이력서 전문과 공고 전문. 지금 판정(model_band·이유)은 넣지 않는다(보고 따라가지 않게).
    keys 를 주면 그 쌍만."""
    from app.features.resume_gap import repository as repo
    resumes = _resume_map()
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for r in rows():
            if keys is not None and key(r) not in keys:
                continue
            secs = resumes.get(r["resume"], ({}, None))[0]
            site, _, pid = r["job_key"].partition("-")
            job = repo.job_by_key(site, pid) or {}
            f.write(json.dumps({
                "key": key(r), "resume": {k: _PII.sub("[가림]", v) for k, v in secs.items() if v},   # 채점자에게 연락처는 보내지 않는다
                "job": {k: job.get(k) for k in ("company_name", "title", "url", "career_min", "accepts_entry", "roles",
                                                "qualifications", "preferences")}},
                ensure_ascii=False, default=str) + "\n")
            n += 1
    return n


def labeled() -> list[dict]:
    human = _bands(HUMAN)
    out = []
    for r in rows():
        band = human.get(key(r)) or (r.get("human_band") or "").strip()
        if band in BANDS:
            out.append({**r, "human_band": band})
    return out


def save(k: str, band: str) -> bool:
    if band not in BANDS or k not in {key(r) for r in rows()}:
        return False
    with HUMAN.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"key": k, "band": band, "at": dt.datetime.now().isoformat(timespec="seconds")},
                           ensure_ascii=False) + "\n")
    return True


def agreement(rows: list[dict], predict) -> dict:                     # noqa: ANN001
    """rows(사람 정답이 있는 줄) · predict(row) → 지금 판정 등급. 일치율과 혼동표(정답 → 예측)."""
    pairs = [(r["human_band"].strip(), predict(r)) for r in rows]
    pairs = [(h, m) for h, m in pairs if m in BANDS]
    hit = sum(h == m for h, m in pairs)
    def prec(b: str) -> float | None:                                    # 모델이 b 라고 한 것 중 사람도 b — 거짓 '높음'을 따로 본다
        said = [h for h, m in pairs if m == b]
        return sum(h == b for h in said) / len(said) if said else None
    return {"n": len(pairs), "rate": hit / len(pairs) if pairs else None,
            "precision": {b: prec(b) for b in BANDS},
            "confusion": {h: dict(Counter(m for hh, m in pairs if hh == h)) for h in BANDS},
            "ok": len(pairs) >= MIN_LABELED and hit / len(pairs) >= PASS_RATE}


@functools.cache
def _resume_map() -> dict[str, tuple[dict, dict | None]]:
    return {k: (s, p) for k, s, p in _resumes()}


def predict_now(r: dict) -> str | None:
    secs, prefs = _resume_map().get(r["resume"], (None, None))
    site, _, pid = r["job_key"].partition("-")
    got = _judge(secs, prefs, site, pid) if secs is not None else None
    return got[1]["band"] if got else None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "score"
    if cmd == "export":
        print("pairs", export(), "→", CSV)
    elif cmd == "packets":
        print("packets", packets(), "→", PACKETS)
    elif cmd == "score-ai":
        print(agreement(ai_labeled(), predict_now))
    else:
        rep = agreement(labeled(), predict_now)
        print(rep if rep["n"] else f"사람 정답이 아직 없어요 — {CSV} 의 human_band 칸을 high|mid|low 로 채우세요")
