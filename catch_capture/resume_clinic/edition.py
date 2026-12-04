"""연도판 — "2026년 회사가 찾은 개발자". 숫자는 코드가 세고, 문장은 고정된 주제표(THEMES, 판 번호 있음)에서 고른다.

근거 세 가지를 따로 센다(더하지 않는다):
- cards:    공개된 이력서 첨삭 카드 중 그 직군·주제에 맞는 것
- postings: 그해 공고의 자격요건·우대사항(all_jobs_enriched.json)에서 그 주제가 나온 공고 수(직군은 뷰어와 같은 규칙)
- stories:  취업후기 보고서(var/careers/report.json documents)에서 그해 그 직군의 서류 조언에 그 주제가 나온 글 수.
            남의 글이라 공개 화면에는 10건 이상일 때만 숫자를 싣는다(k=10, 개인정보 회의 R3).
문장은 세 근거 중 둘 이상이 기준을 넘을 때만 싣는다. 지난해 판과 견줘 새로·유지·빠짐을 이유와 함께 단다.
지난 판(frozen=true)은 다시 쓰지 않는다.
"""
from __future__ import annotations

import json
import re

from core.paths import VAR_DIR, VIEWER_PUBLIC
from store.jobs.facets import classify_roles

from . import store

THEMES_VER = "t1"
THEMES: list[tuple[str, str, re.Pattern]] = [
    ("impact-numbers", "성과를 숫자로 보여 주는 지원자", re.compile(r"성과|수치|숫자|정량|지표|개선율|\d+\s*%|몇\s*배", re.I)),
    ("problem-solving", "문제를 어떻게 풀었는지 설명하는 지원자", re.compile(r"문제\s*해결|트러블\s*슈팅|troubleshoot|원인\s*분석|장애\s*대응|디버깅", re.I)),
    ("ai-usage", "AI 도구를 실제 일에 써 본 지원자", re.compile(r"AI\s*활용|LLM|생성형|GPT|에이전트|agent|copilot|클로드|프롬프트", re.I)),
    ("production-exp", "실서비스·운영 경험이 있는 지원자", re.compile(r"운영\s*경험|실\s*서비스|대규모\s*트래픽|트래픽|배포\s*경험|상용|production", re.I)),
    ("cloud-infra", "클라우드·컨테이너를 다뤄 본 지원자", re.compile(r"AWS|GCP|Azure|클라우드|쿠버네티스|Kubernetes|Docker|컨테이너", re.I)),
    ("testing-quality", "테스트·코드 품질을 챙기는 지원자", re.compile(r"테스트\s*코드|단위\s*테스트|TDD|코드\s*리뷰|CI/?CD|품질", re.I)),
    ("collaboration", "협업·소통을 보여 주는 지원자", re.compile(r"협업|커뮤니케이션|소통|애자일|스크럼|cross[-\s]?functional", re.I)),
    ("fundamentals", "CS 기본기가 탄탄한 지원자", re.compile(r"자료\s*구조|알고리즘|CS\s*(지식|기본)|운영\s*체제|네트워크\s*기초|기본기", re.I)),
    ("domain-fit", "공고·도메인에 맞춘 지원서", re.compile(r"우대\s*사항|자격\s*요건|JD|직무\s*적합|도메인|맞춤", re.I)),
]
ALL = [store.COMMON, *store.GROUPS]   # '공통' = 직군을 가리지 않고 같은 방식으로 센 것(직군 칸을 더한 값이 아니다)
MIN_CARDS = 2
MIN_POSTINGS = 3          # 공개 자료 — 뷰어 다른 화면과 같은 MIN_JOBS
MIN_SHARE = 0.15          # 그 직군 공고 중 이 비율 이상에서 나와야 '공고 근거'로 센다(제안값)
K_STORIES = 10            # 남의 글 — 공개 숫자의 최소 칸
_ROLE_MAP = {"백엔드": "백엔드", "서버": "백엔드", "프론트엔드": "프론트엔드", "프론트": "프론트엔드", "풀스택": "풀스택",
             "데이터": "데이터", "데이터 엔지니어": "데이터", "데이터 분석": "데이터", "AI": "AI/ML", "AI/ML": "AI/ML", "ML": "AI/ML",
             "모바일": "모바일", "iOS": "모바일", "안드로이드": "모바일", "DevOps": "DevOps/인프라", "인프라": "DevOps/인프라",
             "클라우드": "DevOps/인프라", "보안": "보안", "QA": "QA", "게임": "게임", "임베디드": "펌웨어/임베디드", "펌웨어": "펌웨어/임베디드"}


def _role(r: str | None) -> str | None:
    if not r:
        return None
    for k, v in _ROLE_MAP.items():
        if k.lower() in r.lower():
            return v
    return None


def _count_postings(year: int) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {g: {t: 0 for t, _, _ in THEMES} | {"_total": 0} for g in ALL}
    try:
        jobs = json.loads((VIEWER_PUBLIC / "all_jobs_enriched.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return out
    for j in jobs:
        if not str(j.get("posted_date") or j.get("first_seen_at") or "").startswith(str(year)):
            continue
        text = f"{j.get('qualifications') or ''}\n{j.get('preferences') or ''}"
        if len(text) < 10:
            continue
        roles = [r for r in classify_roles(j.get("title"), j.get("tech_stack")) if r in store.GROUPS]
        hits = [t for t, _, p in THEMES if p.search(text)]
        for g in [store.COMMON, *roles]:
            out[g]["_total"] += 1
            for t in hits:
                out[g][t] += 1
    return out


def _count_stories(year: int) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {g: {t: 0 for t, _, _ in THEMES} for g in ALL}
    rep = store.load_json(VAR_DIR / "careers" / "report.json", {})
    for d in rep.get("documents", []):
        if d.get("year") != year:
            continue
        g = _role(d.get("role"))
        text = " ".join(str(x) for k in ("resume_points", "portfolio_points", "portfolio_projects", "cover_letter_points") for x in d.get(k) or [])
        for t, _, p in THEMES:
            if p.search(text):
                for gg in [store.COMMON, *([g] if g else [])]:
                    out[gg][t] += 1
    return out


def _count_cards(year: int, items: dict[str, dict]) -> tuple[dict, dict]:
    n: dict[str, dict[str, int]] = {g: {t: 0 for t, _, _ in THEMES} for g in ALL}
    ids: dict[str, dict[str, list[str]]] = {g: {t: [] for t, _, _ in THEMES} for g in ALL}
    for it in items.values():
        if it.get("status") != "published" or not str(it.get("published_on", "")).startswith(str(year)):
            continue
        text = f"{it.get('title') or ''} {it.get('takeaway') or ''} {it.get('description') or ''}"
        # 직군 칸은 그 직군으로 분류된 카드만 센다 — 공통 카드를 모든 직군에 넣으면 직군마다 같은 문장이 나온다
        gs = [store.COMMON, *[g for g in it.get("groups") or [] if g in store.GROUPS]]
        for t, _, p in THEMES:
            if p.search(text):
                for g in gs:
                    n[g][t] += 1
                    ids[g][t].append(it["id"])
    return n, ids


def build(year: int) -> dict:
    path = store.EDITIONS / f"{year}.json"
    cur = store.load_json(path, {})
    if cur.get("frozen"):
        return cur
    prev = store.load_json(store.EDITIONS / f"{year - 1}.json", {})
    prev_keys = {(g, s["key"]) for g, ss in prev.get("groups", {}).items() for s in ss if s.get("status") != "dropped"}
    items = store.items()
    cards, card_ids = _count_cards(year, items)
    posts = _count_postings(year)
    stories = _count_stories(year)
    groups: dict[str, list[dict]] = {}
    for g in ALL:
        rows = []
        for key, text, _ in THEMES:
            c, p, s = cards[g][key], posts[g][key], stories[g][key]
            total = posts[g]["_total"]
            share = round(p / total, 3) if total else 0.0
            kinds = (c >= MIN_CARDS) + (p >= MIN_POSTINGS and share >= MIN_SHARE) + (s >= K_STORIES)
            was = (g, key) in prev_keys
            if kinds >= 2:
                status, reason = ("kept", "지난해에 이어 올해도 근거 둘 이상") if was else ("new", "근거 둘 이상(카드·공고·후기 중)")
            elif was:
                status, reason = "dropped", f"올해 근거 {kinds}가지뿐 — 기준(둘) 미만"
            else:
                continue
            rows.append({"key": key, "statement": text, "status": status, "reason": reason,
                         "evidence": {"cards": c, "postings": p, "postings_share": share, "postings_total": total,
                                      "stories": s if s >= K_STORIES else None},
                         "card_ids": card_ids[g][key][:12]})
            store.trace(f"edition:{year}:{g}:{key}", "edition", {"new": "add", "kept": "carry", "dropped": "retire"}[status],
                        [THEMES_VER, f"cards={c}", f"postings={p}/{total}", f"stories={'≥10' if s >= K_STORIES else '<10'}"], reason, year=year)
        rows.sort(key=lambda r: (r["status"] == "dropped", -r["evidence"]["cards"], -r["evidence"]["postings_share"]))
        groups[g] = rows
    counts = {g: {"cards": sum(1 for it in items.values() if it.get("status") == "published" and str(it.get("published_on", "")).startswith(str(year))
                               and (g == store.COMMON or g in (it.get("groups") or []))),
                  "postings": posts[g]["_total"],
                  # 근거가 공고 하나뿐이라 문장으로 싣지 못한 직군에 '공고에서는 이렇게 보였다'를 따로 보여 준다(한 가지 근거라고 밝힌다)
                  "posting_themes": [{"key": k, "statement": dict((t, x) for t, x, _ in THEMES)[k],
                                      "share": round(posts[g][k] / posts[g]["_total"], 3)}
                                     for k in sorted((t for t, _, _ in THEMES), key=lambda t: -posts[g][t])[:3]
                                     if posts[g]["_total"] >= MIN_POSTINGS]} for g in ALL}
    ed = {"year": year, "frozen": False, "generated_at": store.now(), "themes_ver": THEMES_VER,
          "window_from": store.window_from().isoformat(), "rules": {"min_cards": MIN_CARDS, "min_share": MIN_SHARE, "k_stories": K_STORIES},
          "counts": counts, "groups": groups}
    store.save_json(path, ed)
    return ed


def freeze(year: int) -> None:
    path = store.EDITIONS / f"{year}.json"
    ed = store.load_json(path, {})
    if ed and not ed.get("frozen"):
        ed["frozen"] = True
        ed["frozen_at"] = store.now()
        store.save_json(path, ed)
