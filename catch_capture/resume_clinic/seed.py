"""시드 — 2026-12-04 사람이 손으로 고른 목록을 정답(gold)으로 들여온다.

- 통과(positive): 회의 seed/curated_list_ko.md 의 유튜브 49 · 인스타 18
- 제외(negative): 바탕화면 `이력서_분석_영상/_제외_비개발·일반직무` 의 유튜브 바로가기(.url)
유튜브는 영상 페이지를 다시 읽어 실제 날짜·길이·채널 id 를 채우고, 채널 id 는 따라갈 채널 목록(channels.json)이 된다.
시드도 규칙을 그대로 지난다 — 학원 채널·영어 영상 같은 회의가 짚은 실수는 여기서 걸러진다(사람 판단이 규칙을 이기지 않는다).
"""
from __future__ import annotations

import re
from pathlib import Path

from . import rules, store, youtube

MEETING = Path.home() / "Desktop" / "IT_Company" / "_meetings" / "resume-clinic-content"
CURATED = MEETING / "seed" / "curated_list_ko.md"
EXCLUDED = Path.home() / "Desktop" / "이력서_분석_영상" / "_제외_비개발·일반직무"
GOLD = store.DIR / "gold.json"
# 인스타 시드 중 이름을 보여도 되는 브랜드·회사·크리에이터 계정(개인 계정은 이름 없이)
IG_BRANDS = {"닷메이커 Dotmaker", "위키북스", "프로그래머스", "생각등대", "디벨로켓", "devtimes_it", "블레이버스",
             "코딍코딍", "오제이 튜브", "개밥 | 개발자 취업·이직", "상생라이프랩", "유로푸의 반도체취업"}
# 회의(R1_planner·R2_data)가 짚었지만 규칙으로는 못 잡는 시드 실수
SEED_FIX = {"yt:-yoNgsjbrXA": "X-LANG"}   # 한국어 제목을 단 영어 영상
_ROLE = {"공통": "공통", "백엔드": "백엔드", "프론트엔드": "프론트엔드", "데이터": "데이터", "포트폴리오": "공통"}
_SECTION_GROUP = {"백엔드": ["백엔드"], "프론트엔드": ["프론트엔드"], "AI ML": ["AI/ML"], "데이터": ["데이터"],
                  "임베디드 펌웨어": ["펌웨어/임베디드"], "QA": ["QA"]}
_SECTION_TOPIC = {"포트폴리오 공통": "portfolio", "채용공고 데이터분석": "posting"}


def _dur(s: str) -> int:
    p = [int(x) for x in s.split(":") if x.isdigit()]
    return sum(v * 60 ** i for i, v in enumerate(reversed(p)))


def parse_curated(text: str) -> tuple[list[dict], list[dict]]:
    yt, ig, section, mode = [], [], "", "yt"
    for line in text.splitlines():
        if line.startswith("# 인스타그램"):
            mode = "ig"
        if line.startswith("## "):
            section = line[3:].split(" — ")[0].strip()
        if not line.startswith("| 202"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split(" | ")]
        if mode == "yt":
            m = re.search(r"\[(.+)\]\((https://www\.youtube\.com/watch\?v=([\w-]+))\)", c[2])
            if not m:
                continue
            yt.append({"id": f"yt:{m.group(3)}", "source": "youtube", "url": m.group(2), "title": m.group(1),
                       "channel": c[1], "published_on": c[0], "date_source": "seed",
                       "views": int(re.sub(r"\D", "", c[3]) or 0), "duration_s": _dur(c[4]),
                       "seed_groups": _SECTION_GROUP.get(section, ["공통"]), "seed_topic": _SECTION_TOPIC.get(section, "resume")})
        else:
            m = re.search(r"\((https://www\.instagram\.com/p/([\w-]+)/)\)", c[-1])
            if not m:
                continue
            c = [c[0], c[1], " | ".join(c[2:-2]), c[-2], c[-1]]      # 계정 이름에 '|' 가 들어 있어도 칸이 밀리지 않게
            ig.append({"id": f"ig:{m.group(2)}", "source": "instagram", "url": m.group(1), "title": None,
                       "caption": c[3], "channel": c[2] if c[2] in IG_BRANDS else None,
                       "channel_kind": "brand" if c[2] in IG_BRANDS else "individual",
                       "published_on": c[0], "date_source": "seed", "duration_s": None,
                       "seed_groups": [_ROLE.get(c[1], "공통")] if _ROLE.get(c[1], "공통") != "공통" else ["공통"],
                       "seed_topic": "portfolio" if c[1] == "포트폴리오" else "resume", "seed_takeaway": c[3]})
    return yt, ig


def negatives() -> list[str]:
    ids = []
    for f in EXCLUDED.rglob("*.url"):
        m = re.search(r"watch\?v=([\w-]+)", f.read_text(encoding="utf-8", errors="ignore"))
        if m:
            ids.append(m.group(1))
    return sorted(set(ids))


def run(refresh_watch: bool = True) -> dict:
    """정답셋을 만들고 시드를 공개 상태로 들인다(사람이 고른 것 = decided_by human)."""
    yt, ig = parse_curated(CURATED.read_text(encoding="utf-8"))
    neg = negatives()
    chans = store.load_json(store.CHANNELS, {})
    gold = store.load_json(GOLD, {"positive": {}, "negative": {}})
    items = store.items()
    for it in yt:
        if refresh_watch:
            try:
                it.update(youtube.watch_info(it["id"][3:]))
                youtube._pause(1.5, 3)
            except Exception as e:  # noqa: BLE001
                print(f"watch {it['id']}: {e}")
        if it.get("channel_id"):
            chans.setdefault(it["channel_id"], {"name": it.get("channel"), "from": "seed"})
        gold["positive"][it["id"]] = {k: it.get(k) for k in ("title", "channel", "published_on", "duration_s", "description", "source", "seed_groups", "seed_topic")}
    for it in ig:
        gold["positive"][it["id"]] = {k: it.get(k) for k in ("caption", "channel", "published_on", "source", "seed_groups", "seed_topic")}
    for vid in neg:
        key = f"yt:{vid}"
        if key in gold["negative"] or key in gold["positive"]:
            continue
        try:
            info = youtube.watch_info(vid)
            youtube._pause(1.5, 3)
        except Exception as e:  # noqa: BLE001
            print(f"watch neg {vid}: {e}")
            continue
        gold["negative"][key] = {**info, "source": "youtube"}
    store.save_json(GOLD, gold)
    store.save_json(store.CHANNELS, chans)

    wf = store.window_from()
    for it in yt + ig:
        prev = items.get(it["id"], {})
        if prev.get("decided_by") == "human" and prev.get("status") == "removed":
            continue
        code, hits, topic = rules.check({**it, "caption": it.get("caption") or it.get("description")}, wf=wf)
        code = SEED_FIX.get(it["id"], code)
        if code in ("X-NOTDEV", "X-NOTDOC"):      # 주제·개발 여부는 사람이 본 것 — 굳은 제외(날짜·학원·광고·언어·시연)만 시드에도 건다
            code = None
        base = {**it, "groups": it.pop("seed_groups"), "topic": it.pop("seed_topic"), "rule_hits": hits,
                "first_seen": prev.get("first_seen") or store.now(), "decided_at": store.now(), "decided_by": "human",
                "edition_year": 2026, "ad": False}
        tk = base.pop("seed_takeaway", None)
        base["takeaway"] = tk[:60] if tk else None
        base["takeaway_basis"] = "caption" if tk else None
        if code:
            base.update(status="rejected", reason_code=code, reason=f"시드였지만 규칙 {code}")
            store.trace(it["id"], "rules", "reject", hits, f"시드 규칙 정리 {code}")
        else:
            base.update(status="published", reason_code="PUB-SEED", reason="2026-12-04 사람이 고른 시드")
            store.trace(it["id"], "publish", "publish", ["PUB-SEED"], "사람이 고른 시드")
        items[it["id"]] = base
    store.save_items(items)
    out = {"positive": len(gold["positive"]), "negative": len(gold["negative"]), "channels": len(chans),
           "published": sum(1 for v in items.values() if v["status"] == "published"),
           "rejected": sum(1 for v in items.values() if v["status"] == "rejected")}
    print(out)
    return out
