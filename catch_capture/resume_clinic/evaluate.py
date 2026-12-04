"""자동 공개 전 시험 — 사람이 고른 정답(gold.json)에 지금 규칙·프롬프트·모델을 그대로 돌려 본다.

출처별로 '공개했을 것'의 정밀도·재현율·직군 일치를 세고, 기준(정밀도 ≥ 0.95, 광고 공개 0, 제외 정답 20개 이상)을
넘은 출처만 passed=true — decide.gate_ok 가 이걸 읽어 자동 공개를 켠다. 프롬프트·모델·규칙이 바뀌면 다시 돌린다.
결정 기록은 남기지 않는다(시험이라서).
"""
from __future__ import annotations

from . import decide, judge, rules, store

MIN_PRECISION = 0.95
MIN_NEG = 20


def run(limit: int | None = None) -> dict:
    gold = store.load_json(store.DIR / "gold.json", {"positive": {}, "negative": {}})
    real_trace = store.trace
    store.trace = lambda *a, **k: None          # 시험은 기록하지 않는다
    rows = []
    try:
        cases = [(k, v, True) for k, v in gold["positive"].items()] + [(k, v, False) for k, v in gold["negative"].items()]
        for k, v, label in cases[:limit] if limit else cases:
            it = {"id": k, **v, "caption": v.get("caption") or v.get("description")}
            if it.get("source") == "instagram" and not it.get("title"):
                it["title"] = (it.get("caption") or "")[:80]
            d = decide.decide(dict(it), use_llm=True, publish_gate=True)
            pred = d["status"] == "published"
            rows.append({"id": k, "source": it["source"], "label": label, "pred": pred, "status": d["status"],
                         "code": d.get("reason_code"), "ad": bool(d.get("ad")),
                         "group_ok": (set(d.get("groups") or []) & set(v.get("seed_groups") or [])) != set() if label and pred else None})
    finally:
        store.trace = real_trace
    out = {"at": store.now(), "model": judge.MODEL, "digest": judge.digest(), "prompt_ver": judge.PROMPT_VER,
           "rules": [r[0] for r in rules.TOPIC_RULES], "sources": {}, "rows": rows}
    for src in ("youtube", "instagram"):
        r = [x for x in rows if x["source"] == src]
        pos = [x for x in r if x["label"]]
        neg = [x for x in r if not x["label"]]
        tp = sum(1 for x in pos if x["pred"])
        fp = sum(1 for x in neg if x["pred"])
        prec = tp / (tp + fp) if tp + fp else None
        go = [x["group_ok"] for x in pos if x["pred"] and x["group_ok"] is not None]
        s = {"n_pos": len(pos), "n_neg": len(neg), "tp": tp, "fp": fp, "precision": prec,
             "recall": tp / len(pos) if pos else None, "group_accuracy": sum(go) / len(go) if go else None,
             "ad_published": sum(1 for x in r if x["pred"] and x["ad"]),
             "quarantined": sum(1 for x in r if x["status"] == "quarantined")}
        s["passed"] = bool(len(neg) >= MIN_NEG and prec is not None and prec >= MIN_PRECISION and s["ad_published"] == 0)
        s["why"] = ("통과" if s["passed"] else
                    f"제외 정답 {len(neg)}개(<{MIN_NEG})" if len(neg) < MIN_NEG else
                    f"정밀도 {prec:.2f} < {MIN_PRECISION}" if prec is not None and prec < MIN_PRECISION else "광고 공개 있음" if s["ad_published"] else "공개 0건")
        out["sources"][src] = s
    store.save_json(store.EVAL / "latest.json", out)
    store.append_jsonl(store.EVAL / "history.jsonl", {k: v for k, v in out.items() if k != "rows"})
    return out
