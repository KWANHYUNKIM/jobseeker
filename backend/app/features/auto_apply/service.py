"""자동 지원 규칙 — 설정·대기열·도우미 짝짓기·'조건 맞으면 바로 제출'의 큐 채우기·도우미 보고.

흐름: 회원이 공고의 '자동으로 내기'를 누르거나(manual), 모드가 auto 면 도우미가 일감을 달라고 할 때 홈 플랜의 지원 큐에서
조건(판정 등급·켠 사이트·하루 한도·같은 회사 간격·시간)에 맞는 공고를 채운다(auto) → 도우미가 하나 빌려 가(lease) 자기 PC 의
도우미 전용 Chrome 으로 채우고 낸다 → 결과를 보고한다(제출·물음 필요·사람 필요·실패). 제출되면 지원 기록에도 담는다.
모든 변화는 app_auto_apply_event 에 남는다(감사 기록).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import secrets
import sys
import unicodedata

from app.core.exceptions import BadRequest, NotFound
from app.features.auto_apply import adapters
from app.features.auto_apply import repository as repo

LEASE_S = 15 * 60
PLAN_EVERY_S = 10 * 60
DEFAULT = {"mode": "confirm", "sites": {"ats": True, "email": False, "saramin": False, "jobkorea": False, "portal": False,
                                       "wanted": False},
           "min_band": "high", "daily_max": 5, "company_gap_days": 30, "hour_from": 9, "hour_to": 21, "paused": False,
           "planned_at": None, "updated_at": None}
BANDS = {"high": ("high",), "mid": ("high", "mid")}
REPORT_STATUS = ("submitted", "needs_answer", "needs_human", "failed")
_KEY = re.compile(r"[^0-9a-z가-힣]+")


def _log(event: str, **kv) -> None:                                  # noqa: ANN003
    print(f"[auto-apply] {event} " + " ".join(f"{k}={v}" for k, v in kv.items()), file=sys.stderr, flush=True)


def q_key(label: str) -> str:
    """문항 라벨 → 저장 열쇠(대소문자·공백·기호·별표를 지운 것). 'Phone *' 와 'phone' 은 같은 문항이다."""
    return _KEY.sub("", unicodedata.normalize("NFKC", label or "").lower())[:120]


def token_sha(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ── 설정 ────────────────────────────────────────────────

def settings(uid: int) -> dict:
    s = repo.settings(uid) or dict(DEFAULT)
    return {**s, "sites": {g: bool((s["sites"] or {}).get(g, DEFAULT["sites"][g])) for g in adapters.GROUPS}}


def clean_settings(b: dict) -> dict:
    sites = {g: bool((b.get("sites") or {}).get(g, False)) for g in adapters.GROUPS}
    hf, ht = int(b["hour_from"]), int(b["hour_to"])
    if hf >= ht:
        raise BadRequest("시작 시각이 끝 시각보다 빨라야 해요")
    return {"mode": b["mode"], "sites": sites, "min_band": b["min_band"], "daily_max": int(b["daily_max"]),
            "company_gap_days": int(b["company_gap_days"]), "hour_from": hf, "hour_to": ht, "paused": bool(b["paused"])}


def save_settings(uid: int, b: dict) -> dict:
    out = repo.save_settings(uid, clean_settings(b))
    _log("settings", mode=out["mode"], paused=out["paused"], on=",".join(g for g, v in out["sites"].items() if v))
    return settings(uid)


def overview(uid: int) -> dict:
    """⑤ 자동 지원 구역 한 장 — 설정·사이트 설명·도우미·대기열·오늘 숫자·저장한 답."""
    return {"settings": settings(uid),
            "sites": [{"group": g, "label": adapters.LABEL[g], "how": adapters.HOW[g], "risk": adapters.RISK[g]}
                      for g in adapters.GROUPS],
            "agents": repo.agents(uid), "jobs": repo.jobs(uid), "today": repo.count_today(uid),
            "answers": repo.answers(uid)}


# ── 도우미 짝짓기 ─────────────────────────────────────────

def issue_token(uid: int, name: str) -> dict:
    """도우미 토큰 — 여기서 한 번만 보여 주고 해시만 남긴다. 도우미 설정 파일(config.json)에 넣는다."""
    token = "jsa_" + secrets.token_urlsafe(32)
    agent = repo.add_agent(uid, token_sha(token), (name or "내 PC").strip()[:40] or "내 PC")
    _log("agent_added", agent=agent["id"])
    return {"agent": agent, "token": token}


def revoke(uid: int, aid: int) -> dict:
    if not repo.revoke_agent(uid, aid):
        raise NotFound("도우미를 찾을 수 없어요")
    return {"ok": True}


def agent_from_header(authorization: str | None) -> dict:
    tok = (authorization or "").removeprefix("Bearer ").strip()
    agent = repo.agent_by_token(token_sha(tok)) if tok.startswith("jsa_") else None
    if not agent:
        raise NotFound("도우미 토큰이 맞지 않아요")
    return agent


# ── 대기열 ───────────────────────────────────────────────

def enqueue(uid: int, job_key: str, *, submit: bool, source: str = "manual") -> dict:
    from app.features.mypage import repository as mypage_repo
    brief = next(iter(mypage_repo.jobs_by_keys([job_key])), None)
    if not brief:
        raise NotFound("공고를 찾을 수 없어요")
    if brief["status"] != "active":
        raise BadRequest("마감된 공고예요")
    desc = adapters.describe(brief["url"])
    if not settings(uid)["sites"].get(desc["group"]):
        raise BadRequest(f"'{desc['label']}' 자동 지원이 꺼져 있어요. 자동 지원 설정에서 켜 주세요.")
    row = repo.enqueue(uid, {"key": job_key, "adapter": desc["adapter"], "url": brief["url"], "title": brief["title"],
                             "company": brief["company"], "source": source, "submit": submit})
    repo.log(uid, row["id"], "queued", {"source": source, "submit": submit, "adapter": desc["adapter"]})
    _log("queued", job=row["id"], adapter=desc["adapter"], source=source)
    return row


def cancel(uid: int, jid: int) -> dict:
    row = repo.set_status(uid, jid, "cancelled", allowed_from=("queued", "needs_answer", "needs_human", "failed"))
    if not row:
        raise NotFound("멈출 수 있는 일감이 아니에요")
    repo.log(uid, jid, "cancelled")
    return row


def resume(uid: int, jid: int) -> dict:
    """사람 필요(CAPTCHA·로그인)·실패 → 다시 대기열. 도우미가 다음 바퀴에 이어서 한다."""
    row = repo.set_status(uid, jid, "queued", allowed_from=("needs_human", "failed"))
    if not row:
        raise NotFound("다시 할 수 있는 일감이 아니에요")
    repo.log(uid, jid, "resumed")
    return row


def answer(uid: int, jid: int, items: list[dict]) -> dict:
    """물음 필요(처음 보는 문항)에 단 답 — 저장해 다음 회사의 같은 문항에도 쓰고, 일감은 다시 대기열로."""
    j = repo.job(uid, jid)
    if not j or j["status"] != "needs_answer":
        raise NotFound("답을 기다리는 일감이 아니에요")
    rows = [{"key": q_key(x["label"]), "label": x["label"].strip()[:200], "answer": x["answer"].strip()[:4000]}
            for x in items if x["answer"].strip()]
    if not rows:
        raise BadRequest("답을 적어 주세요")
    repo.save_answers(uid, rows)
    row = repo.set_status(uid, jid, "queued", allowed_from=("needs_answer",))
    repo.log(uid, jid, "answered", {"keys": [r["key"] for r in rows]})
    return row


def forget_answer(uid: int, key: str) -> dict:
    if not repo.delete_answer(uid, key):
        raise NotFound("저장한 답이 없어요")
    return {"ok": True}


# ── '조건 맞으면 바로 제출' — 큐 채우기 ─────────────────────────

def in_hours(s: dict, now: dt.datetime) -> bool:
    return s["hour_from"] <= now.hour < s["hour_to"]


def pick(queue: list[dict], s: dict, *, room: int, taken: set[str], recent: set[str]) -> list[dict]:
    """홈 플랜 지원 큐 → 자동으로 낼 공고. 판정 등급·켠 사이트·같은 회사 간격·이미 넣은 공고를 거른다. 순수 함수."""
    ok_bands = BANDS[s["min_band"]]
    out, companies = [], set(recent)
    for q in queue:
        if len(out) >= room:
            break
        band = (q.get("verdict") or {}).get("band")
        group = adapters.describe(q["url"])["group"]
        if band not in ok_bands or not s["sites"].get(group) or q["key"] in taken or q["company"] in companies:
            continue
        companies.add(q["company"])
        out.append(q)
    return out


def top_up(uid: int, s: dict, now: dt.datetime) -> int:
    if s["mode"] != "auto" or s["paused"] or not in_hours(s, now):
        return 0
    if s["planned_at"] and (now - s["planned_at"]).total_seconds() < PLAN_EVERY_S:
        return 0
    repo.mark_planned(uid)
    room = s["daily_max"] - int(repo.count_today(uid)["auto_added"])
    if room <= 0:
        return 0
    queue = repo.verdict_candidates(uid, BANDS[s["min_band"]])        # 모든 공고 판정(044) — 비어 있으면 홈 플랜의 지원 큐
    if not queue:
        from app.features.mypage import plan
        queue = plan.build(uid)["queue"]
    taken = {j["job_key"] for j in repo.jobs(uid, 500)}
    added = 0
    for q in pick(queue, s, room=room, taken=taken, recent=repo.recent_companies(uid, s["company_gap_days"])):
        try:
            enqueue(uid, q["key"], submit=True, source="auto")
            added += 1
        except (BadRequest, NotFound):
            continue
    _log("planned", added=added, room=room)
    return added


# ── 도우미 쪽 ────────────────────────────────────────────

def claim(agent: dict, now: dt.datetime | None = None) -> dict:
    uid = agent["user_id"]
    s = settings(uid)
    if s["paused"]:
        return {"job": None, "paused": True}
    now = now or dt.datetime.now(dt.timezone.utc).astimezone()
    repo.fail_exhausted(uid)
    try:
        top_up(uid, s, now)
    except Exception as e:                                              # noqa: BLE001 — 채우기가 실패해도 넣어 둔 일은 한다
        _log("plan_off", why=type(e).__name__)
    auto_ok = in_hours(s, now) and int(repo.count_today(uid)["submitted"]) < s["daily_max"]
    j = repo.claim(uid, agent["id"], LEASE_S, auto_ok=auto_ok)
    if not j:
        return {"job": None, "paused": False}
    repo.log(uid, j["id"], "claimed", {"agent": agent["id"], "attempt": j["attempt"]})
    extra = {}
    if j["adapter"] == "email":
        from app.features.jobs import repository as jobs_repo
        site, _, pid = j["job_key"].partition("-")
        row = jobs_repo.find_by_key(site, pid) or {}
        extra["email_to"] = adapters.apply_email(row.get("full_jd"))
    return {"job": {**j, **extra}, "answers": {a["q_key"]: a["answer"] for a in repo.answers(uid)}, "paused": False}


def report(agent: dict, jid: int, b: dict) -> dict:
    uid = agent["user_id"]
    if b["status"] not in REPORT_STATUS:
        raise BadRequest("알 수 없는 상태예요")
    row = repo.finish(uid, jid, agent["id"], b)
    if not row:
        raise NotFound("이 도우미가 맡은 일감이 아니에요")
    repo.log(uid, jid, b["status"], {"error": b.get("error"), "question": bool(b.get("question")),
                                      "receipt": bool(b.get("receipt")), "steps": b.get("steps")})
    if b["status"] == "submitted":
        _record_application(uid, row)
    _log("report", job=jid, status=b["status"])
    return row


def _record_application(uid: int, row: dict) -> None:
    """제출 → 지원 기록(이미 있으면 그대로). 지원 기록이 홈 플랜의 '이번 주 n곳'과 지원 큐 빼기의 근거다."""
    from app.features.mypage import service as mypage_service
    from app.features.mypage.schemas import ApplicationIn
    try:
        mypage_service.add_application(uid, ApplicationIn(ref_kind="job", ref_id=row["job_key"], title=row["title"],
                                                          company=row["company"], url=row["url"],
                                                          note="자동 지원(도우미)로 제출"))
    except BadRequest:
        pass
