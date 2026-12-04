"""지원 단계 규칙 — '어디까지 도달했나' 와 이력서별 성과를 세는 순수 함수(DB 없음).

단계는 앞으로만 간다: 지원 → 서류 합격 → 과제·코딩테스트 → 면접 → 최종 합격.
불합격·포기는 끝 상태이고, 그 전에 가장 멀리 간 단계(`reached`)를 따로 남긴다 —
"면접에서 떨어졌다" 는 stage=rejected, reached=interview 다.
"""
from __future__ import annotations

PROGRESS = ["applied", "doc_pass", "test", "interview", "offer"]
ENDS = ["rejected", "withdrawn"]
STAGES = PROGRESS + ENDS
LABELS = {
    "applied": "지원", "doc_pass": "서류 합격", "test": "과제·코테", "interview": "면접",
    "offer": "최종 합격", "rejected": "불합격", "withdrawn": "포기",
}
KINDS = ["job", "alba", "contest", "freelance", "manual"]


def rank(stage: str) -> int:
    return PROGRESS.index(stage) if stage in PROGRESS else -1


def next_reached(prev_reached: str, new_stage: str) -> str:
    """단계가 바뀐 뒤의 '가장 멀리 간 단계'. 진행 단계로 바뀌면 그 단계까지(되돌리기도 허용 —
    잘못 누른 것을 고칠 수 있어야 한다), 끝 상태로 바뀌면 전의 값을 그대로 둔다."""
    if new_stage in PROGRESS:
        return new_stage
    return prev_reached if prev_reached in PROGRESS else "applied"


def funnel(apps: list[dict]) -> list[dict]:
    """단계별로 '여기까지 온 건수' — 면접까지 간 건은 서류 합격에도 센다."""
    total = len(apps)
    out = []
    for i, st in enumerate(PROGRESS):
        n = sum(1 for a in apps if rank(a["reached"]) >= i)
        out.append({"stage": st, "label": LABELS[st], "count": n,
                    "rate": round(n / total, 3) if total else 0.0})
    return out


def by_resume(apps: list[dict], resumes: list[dict]) -> list[dict]:
    """이력서마다 낸 수·서류 통과율·면접까지·최종 합격 — 어떤 이력서가 성과를 냈나."""
    names = {r["id"]: r["title"] for r in resumes}
    groups: dict[int | None, list[dict]] = {}
    for a in apps:
        groups.setdefault(a.get("resume_id"), []).append(a)
    rows = []
    for rid, xs in groups.items():
        n = len(xs)
        doc = sum(1 for a in xs if rank(a["reached"]) >= 1)
        inter = sum(1 for a in xs if rank(a["reached"]) >= 3)
        offer = sum(1 for a in xs if a["reached"] == "offer")
        done = sum(1 for a in xs if a["stage"] in ENDS or a["stage"] == "offer")
        rows.append({
            "resume_id": rid, "title": names.get(rid, "이력서 미지정") if rid is not None else "이력서 미지정",
            "sent": n, "doc_pass": doc, "interview": inter, "offer": offer, "decided": done,
            "doc_rate": round(doc / n, 3) if n else 0.0,
            "offer_rate": round(offer / n, 3) if n else 0.0,
        })
    rows.sort(key=lambda r: (r["resume_id"] is None, -r["doc_rate"], -r["sent"]))
    return rows


def by_kind(apps: list[dict]) -> list[dict]:
    out = []
    for k in KINDS:
        xs = [a for a in apps if a["ref_kind"] == k]
        if xs:
            out.append({"kind": k, "sent": len(xs),
                        "doc_pass": sum(1 for a in xs if rank(a["reached"]) >= 1),
                        "offer": sum(1 for a in xs if a["reached"] == "offer")})
    return out


def summary(apps: list[dict], resumes: list[dict]) -> dict:
    furthest = max((rank(a["reached"]) for a in apps), default=-1)
    return {
        "total": len(apps),
        "active": sum(1 for a in apps if a["stage"] in PROGRESS and a["stage"] != "offer"),
        "furthest": PROGRESS[furthest] if furthest >= 0 else None,
        "funnel": funnel(apps),
        "by_resume": by_resume(apps, resumes),
        "by_kind": by_kind(apps),
    }
