"""한 항목의 운명을 정한다 — 규칙 → 직군 → 모델 → 공개 관문(G1~G8). 모든 갈림길이 결정 기록을 남긴다.

결과 status: published · rejected · quarantined(보류, 사람이 주간에 본다) · shadow(출처의 시험 관문을 아직 못 넘음)
"""
from __future__ import annotations

import re

from . import judge, rules, store

_PII = re.compile(r"01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}|[\w.+-]+@[\w-]+\.[\w.]+|\d{6}-\d{7}")
_SENSITIVE = re.compile(r"장애\s*등급|병력|우울증|종교|전과|임신")
_MINOR = re.compile(r"고등학생|중학생|고딩|중딩|고[123]\b|특성화고|마이스터고\s*재학")


def gate_ok(source: str) -> bool:
    """그 출처가 시험(eval/latest.json)을 통과했나 — 통과 전에는 자동 공개하지 않고 shadow 로 둔다."""
    ev = store.load_json(store.EVAL / "latest.json", {})
    return bool(ev.get("sources", {}).get(source, {}).get("passed"))


def decide(item: dict, use_llm: bool = True, publish_gate: bool | None = None) -> dict:
    iid = item["id"]
    code, hits, topic = rules.check(item)
    item["rule_hits"] = hits
    item["decided_at"] = store.now()
    if code:
        store.trace(iid, "rules", "reject", hits, f"규칙 제외 {code}")
        return {**item, "status": "rejected", "reason_code": code, "reason": f"규칙: {code}", "topic": topic}
    store.trace(iid, "rules", "pass", hits, f"주제 {topic}")
    groups = rules.groups_of(item.get("title") or "", item.get("caption") or "")
    store.trace(iid, "classify", "pass", groups, "facets 직군 규칙")
    item.update({"topic": topic, "groups": groups})

    if not use_llm:
        return {**item, "status": "quarantined", "reason_code": "Q-NO-LLM", "reason": "모델 없이 돈 회차 — 판정 보류"}
    try:
        v = judge.ask(item)
    except Exception as e:  # noqa: BLE001 — 닫힌 쪽으로 실패한다
        store.trace(iid, "judge", "quarantine", ["Q-LLM-FAIL"], f"{type(e).__name__}")
        return {**item, "status": "quarantined", "reason_code": "Q-LLM-FAIL", "reason": "모델 판정 실패 — 보류"}
    item["llm"] = {"model": judge.MODEL, "digest": judge.digest(), "prompt_ver": judge.PROMPT_VER,
                   "verdict": "publish" if v["relevant"] else "reject", "confidence": v["confidence"],
                   "reason": (v.get("reason") or "")[:60], "groups": v["groups"], "topic": v["topic"]}
    store.trace(iid, "judge", "pass" if v["relevant"] else "fail", [f"conf={v['confidence']:.2f}", v["topic"]], (v.get("reason") or "")[:80])

    if v.get("contains_instructions"):
        return _q(item, "Q-INJECTION", "텍스트에 지시문 — 보류")
    if not v["relevant"]:
        return _q(item, "Q-DISAGREE", "규칙은 통과, 모델은 제외 — 보류")
    if v["confidence"] < 0.6:
        return _q(item, "Q-LOWCONF", "모델 확신 낮음 — 보류")
    # 직군은 규칙과 모델이 겹치는 쪽, 규칙이 '공통'이면 모델 것을 쓴다
    if groups == [store.COMMON] and v["groups"] != [store.COMMON]:
        item["groups"] = v["groups"]
    item["takeaway"] = judge.grounded_takeaway(item, v)
    item["takeaway_basis"] = ("caption" if item["source"] == "instagram" else "title") if item["takeaway"] else None
    item["ad"] = bool(v["ad"])

    # 공개 관문 G1~G8 — 하나라도 걸리면 닫힌다
    text = f"{item.get('title') or ''}\n{item.get('caption') or ''}\n{item.get('takeaway') or ''}"
    if item["ad"]:                 # 굳은 광고 표시는 규칙이 이미 뺐다 — 모델만 광고라고 본 것은 사람이 주간에 본다
        return _q(item, "Q-AD", "모델이 광고로 봄 — 보류", "G5-AD")
    if v["personal_data"] or _PII.search(text):
        return _q(item, "Q-PRIVACY", "개인정보 의심 — 보류", "G2-PII")
    if _SENSITIVE.search(text):
        return _q(item, "Q-PRIVACY", "민감정보 의심 — 보류", "G3-SENSITIVE")
    if _MINOR.search(text):
        return _q(item, "Q-PRIVACY", "미성년 의심 — 보류", "G4-MINOR")
    if item["source"] == "instagram":
        item["channel_kind"] = "individual" if v["individual_account"] else "brand"
        if not v["individual_account"]:
            raw = store.load_json(store.RAW / f"{iid.split(':', 1)[1]}.json", {})
            item["channel"] = raw.get("name") or None
    else:
        item["channel_kind"] = "creator"
    if store.held():
        return _q(item, "Q-HOLD", "멈춤 스위치 켜짐 — 공개 안 함", "G8-HOLD")
    ok = gate_ok(item["source"]) if publish_gate is None else publish_gate
    if not ok:
        store.trace(iid, "gate", "shadow", ["S-GATE"], f"{item['source']} 시험 관문 전")
        return {**item, "status": "shadow", "reason_code": "S-GATE", "reason": "시험 관문을 넘기 전 — 판정만"}
    store.trace(iid, "publish", "publish", ["PUB-OK"], "규칙·모델 일치, 관문 통과")
    return {**item, "status": "published", "reason_code": "PUB-OK", "reason": "규칙·모델 일치, 관문 통과"}


def _q(item: dict, code: str, reason: str, gate: str | None = None) -> dict:
    store.trace(item["id"], "gate" if gate else "judge", "quarantine", [gate or code], reason)
    return {**item, "status": "quarantined", "reason_code": code, "reason": reason}
