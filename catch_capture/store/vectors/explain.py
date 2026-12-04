"""'왜 이 점수?' — 추천 한 쌍(A 출발 공고 → B 후보)을 정직하게 풀어 본다(8773 콘솔 '공고 점수 보기').

점수는 두 공고 글 전체를 한 번에 bge-m3 로 임베딩해 잰 코사인 **하나**다. 항목별 점수를 더해 만든 값이
아니므로 '항목별 몫' 은 없다. 그래서 여기서는 두 가지만 한다(IT_Company recsys-quality-console 10_plan A1~A4):

  싼 층   — 규칙 통과 순서(similar.py SQL 순서), 감지기(규칙 아님), 사람 기준 속성 비교, 모델이 본 글
  실험 층 — 버튼을 눌렀을 때만: 저장 벡터 재계산 확인(|Δ| ≤ 0.01 이어야 설명이 유효) → 회사 이름 가림 →
            항목 하나씩 빼고 다시 임베딩. '뺐을 때의 변화' 이지 '그 항목의 몫' 이 아니다(더해도 점수가 안 된다).

항목은 text.py 의 job_embed_text 순서 8개뿐이다(직무명·회사명·경력·지역·기술스택·주요업무·자격요건·우대사항).
뺄 때는 **저장된(이미 2,000자에서 잘린) 글**에서 그 항목 자리만 지운다 — 뒤에 잘렸던 글이 밀려 들어오면 다른 실험이 된다.
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

from store.db import conn as store_conn
from store.vectors import quality as Q
from store.vectors.config import EMBED_MODEL, MAX_EMBED_CHARS
from store.vectors.text import SECTION_CHARS, as_list, clean, job_embed_text

FIELDS = (
    ("title", "직무명"), ("company", "회사명"), ("career", "경력"), ("location", "지역"),
    ("tech", "기술스택"), ("main_tasks", "주요업무"), ("qualifications", "자격요건"), ("preferences", "우대사항"),
)
FIDELITY_TOL = 0.01
NO_EFFECT = 0.01
CACHE_FILE = Q.RECSYS_DIR / "explain_cache.jsonl"

_S = {f: chr(0xE000 + i) for i, (f, _) in enumerate(FIELDS)}
_E = {f: chr(0xE100 + i) for i, (f, _) in enumerate(FIELDS)}
_MARK = re.compile("[--]")

_ROW_SQL = """
    SELECT j.id, j.site::text || '-' || j.pid AS key, j.url, j.title, c.display_name AS company, c.id company_id,
           j.career_text AS career, j.location_text AS location, j.deadline_on, st.status,
           j.main_tasks, j.qualifications, j.preferences, j.content_hash,
           e.content_hash AS emb_hash, e.model AS emb_model, e.embedded_at, e.embedding::text AS emb,
           f.roles, f.stacks, f.career_bucket, f.region, f.district,
           COALESCE(array_agg(t.name) FILTER (WHERE t.id IS NOT NULL), '{}') AS tech_stack
      FROM job j JOIN company c ON c.id = j.company_id JOIN job_state st ON st.job_id = j.id
      LEFT JOIN job_embedding e ON e.job_id = j.id
      LEFT JOIN job_facet f ON f.job_id = j.id
      LEFT JOIN job_tech jt ON jt.job_id = j.id
      LEFT JOIN tech t ON t.id = jt.tech_id AND NOT t.is_noise
     WHERE j.id = ANY(%s)
     GROUP BY j.id, c.display_name, c.id, st.status, e.content_hash, e.model, e.embedded_at, e.embedding,
              f.roles, f.stacks, f.career_bucket, f.region, f.district
"""


def rows(ids: list[int]) -> dict[int, dict]:
    with store_conn.cursor(autocommit=True) as cur:
        cur.execute(_ROW_SQL, (list(ids),))
        out = {}
        for r in cur.fetchall():
            r = dict(r)
            # embed.py 의 _JOB_SQL 은 array_agg 순서를 정하지 않는다 — 저장 벡터와 같은 순서를 보장할 수 없어
            # 순서가 다르면 재계산이 조금 달라질 수 있다(그래서 확인 단계가 있다).
            r["tech_stack"] = list(r["tech_stack"] or [])
            r["roles"] = list(r["roles"] or [])
            r["stacks"] = list(r["stacks"] or [])
            r["emb"] = [float(x) for x in r["emb"].strip("[]").split(",")] if r.get("emb") else None
            out[r["id"]] = r
    return out


# ── 임베딩 입력 글과 항목 자리 ─────────────────────────────────────────
def segments(job: dict) -> dict:
    """job_embed_text 와 같은 글을 만들되 항목마다 자리(시작, 끝)를 같이 돌려준다.
    결과가 job_embed_text 와 글자 하나라도 다르면 recipe_ok=False — 그때는 실험을 하지 않는다."""
    tech = ", ".join(as_list(job.get("tech_stack")))
    m = lambda f, v: f"{_S[f]}{v}{_E[f]}"                         # noqa: E731
    head = [m("title", job.get("title") or "")]
    facts = [m(f, job.get(f)) for f in ("company", "career", "location") if job.get(f)]
    head.append(" | ".join(facts))
    if tech:
        head.append(m("tech", f"기술스택: {tech}"))
    parts = [p for p in head if _MARK.sub("", p).strip()]
    for label, key in (("주요업무", "main_tasks"), ("자격요건", "qualifications"), ("우대사항", "preferences")):
        body = clean(job.get(key), SECTION_CHARS)
        if body:
            parts.append(m(key, f"[{label}]\n{body}"))
    marked = clean("\n".join(parts))
    plain, spans, open_ = [], {}, {}
    for ch in marked:
        if "" <= ch <= "":
            open_[ord(ch) - 0xE000] = len(plain)
        elif "" <= ch <= "":
            i = ord(ch) - 0xE100
            spans[FIELDS[i][0]] = (open_.pop(i, len(plain)), len(plain))
        else:
            plain.append(ch)
    plain = "".join(plain)
    truncated = len(plain) > MAX_EMBED_CHARS
    stored = (plain[:MAX_EMBED_CHARS].rstrip() + "…") if truncated else plain
    cut = len(stored) - 1 if truncated else len(stored)
    return {"full": plain, "stored": stored, "spans": spans, "cut": cut, "truncated": truncated,
            "recipe_ok": stored == job_embed_text(job), "chars": len(plain)}


def _remove(seg: dict, fields: list[str], extra: list[tuple[int, int]] | None = None) -> str:
    """저장된 글(잘린 범위 안)에서 항목 자리를 지운다. 구분자(' | ', 줄바꿈)도 같이 지운다."""
    full, cut = seg["full"], seg["cut"]
    kill = [0] * len(full)
    for f in fields:
        if f not in seg["spans"]:
            continue
        s, e = seg["spans"][f]
        if f in ("company", "career", "location"):
            if full[e:e + 3] == " | ":
                e += 3
            elif full[s - 3:s] == " | ":
                s -= 3
        elif e < len(full) and full[e] == "\n":
            e += 1
        for i in range(s, min(e, len(full))):
            kill[i] = 1
    for s, e in extra or []:
        for i in range(s, min(e, len(full))):
            kill[i] = 1
    kept = "".join(ch for i, ch in enumerate(full[:cut]) if not kill[i])
    kept = clean(kept)
    return kept + ("…" if seg["truncated"] else "")


def _company_cores(name: str) -> list[str]:
    n = re.sub(r"\(주\)|㈜|주식회사", " ", name or "")
    cores = [re.sub(r"\([^)]*\)", "", n).strip()] + re.findall(r"\(([^)]*)\)", n)
    return sorted({c.strip() for c in cores if len(c.strip()) >= 2}, key=len, reverse=True)


def _mask_spans(seg: dict, names: list[str]) -> list[tuple[int, int]]:
    """직무명 안에 들어 있는 회사 이름(괄호·대괄호 포함)도 가린다."""
    if "title" not in seg["spans"]:
        return []
    s, e = seg["spans"]["title"]
    title = seg["full"][s:e]
    out = []
    for nm in names:
        for mt in re.finditer(r"[\[(]?\s*" + re.escape(nm) + r"\s*[\])]?", title, re.I):
            out.append((s + mt.start(), s + mt.end()))
    return out


def field_text(seg: dict, f: str) -> str:
    if f not in seg["spans"]:
        return ""
    s, e = seg["spans"][f]
    return seg["full"][s:min(e, seg["cut"])].strip()


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) or 1)


# ── 싼 층 ──────────────────────────────────────────────────────────────
def _career_overlap(a: dict, b: dict) -> str:
    if a.get("career_bucket") and a.get("career_bucket") == b.get("career_bucket"):
        return "겹침"
    if not a.get("career") or not b.get("career"):
        return "모름"
    return "다름"


def checklist(a: dict, b: dict) -> list[dict]:
    """사람이 보는 속성 비교 — 모델이 쓴 이유가 아니다."""
    ra, rb = set(a["roles"]), set(b["roles"])
    sa = {s.lower(): s for s in (a["stacks"] or a["tech_stack"])}
    sb = {s.lower() for s in (b["stacks"] or b["tech_stack"])}
    common = [sa[k] for k in sa if k in sb]
    ca = _career_overlap(a, b)
    reg_a = " ".join(x for x in (a.get("region"), a.get("district")) if x) or a.get("location") or ""
    reg_b = " ".join(x for x in (b.get("region"), b.get("district")) if x) or b.get("location") or ""
    out = [
        {"k": "직군", "ok": bool(ra & rb) if ra and rb else None,
         "v": (", ".join(sorted(ra & rb)) + " · 같음") if ra == rb and ra else
              (f"{', '.join(sorted(ra)) or '모름'} · {', '.join(sorted(rb)) or '모름'}")},
        {"k": "경력", "ok": {"겹침": True, "다름": False}.get(ca),
         "v": f"{a.get('career') or '모름'} · {b.get('career') or '모름'} · {ca}"},
        {"k": "기술", "ok": (len(common) > 0) if sa and sb else None,
         "v": (f"{len(common)} / {len(sa)} 겹침" + (" · " + ", ".join(common[:6]) if common else "")) if sa and sb
              else "스택 표기 없음"},
        {"k": "지역", "ok": (reg_a == reg_b) if reg_a and reg_b else None,
         "v": (f"{reg_a} · 같음" if reg_a == reg_b else f"{reg_a or '모름'} · {reg_b or '모름'}")},
    ]
    return out


def pair(a_id: int, b_id: int) -> dict:
    """싼 층 전부(버튼 없이 바로 보이는 것)."""
    insp = Q.inspect(a_id)
    if insp.get("error"):
        return insp
    rs = rows([a_id, b_id])
    a, b = rs.get(a_id), rs.get(b_id)
    if not a or not b:
        return {"error": "없는 공고"}
    stored = next((r for r in insp["recs"] if r["id"] == b_id), None)
    nb = next((n for n in insp["neighbors"] if n["id"] == b_id), None)
    live = round(_cos(a["emb"], b["emb"]), 4) if a["emb"] and b["emb"] else None
    score = stored["score"] if stored else (nb["score"] if nb else live)
    seg_a, seg_b = segments(a), segments(b)
    st_closed = b["status"] != "active"
    steps = [
        {"name": "모집중", "ok": not st_closed, "state": "모집중" if not st_closed else "지금 마감"},
        {"name": "점수 하한", "ok": score is not None and score >= Q.MIN_SCORE,
         "state": f"{score:.3f} {'≥' if score >= Q.MIN_SCORE else '<'} {Q.MIN_SCORE}" if score is not None else "모름"},
        {"name": "중복 아님", "ok": score is not None and score < Q.DUP_SCORE,
         "state": f"{score:.3f} {'<' if score < Q.DUP_SCORE else '≥'} {Q.DUP_SCORE}" if score is not None else "모름"},
    ]
    same_group = nb and nb["why"] == "같은 회사 계열"
    steps.append({"name": "다른 회사 계열", "ok": not same_group if nb else None,
                  "state": ("계열 다름" if not same_group else "같은 계열") if nb else "후보 100 밖"})
    seq = nb.get("group_seq") if nb else None
    steps.append({"name": "회사 상한", "ok": (seq is not None and seq <= Q.MAX_PER_COMPANY) if nb and not same_group else None,
                  "state": f"{seq} / {Q.MAX_PER_COMPANY}" if seq else "—" if not nb else "해당 없음"})
    steps.append({"name": "서버 순위", "ok": bool(stored),
                  "state": f"{stored['rank']}위 / {Q.TOP_K}" if stored else (nb["why"] if nb else "후보 100 밖")})
    steps.append({"name": "화면 순위", "ok": None, "state": "노출 기록 없음"})
    # 첫 실패에서 멈춘다(SQL 순서). 이후 단계는 '안 감'.
    stopped = False
    for s in steps[:6]:
        if stopped:
            s["ok"], s["state"] = None, "여기까지 안 옴"
        elif s["ok"] is False:
            stopped = True
    rules_pass = sum(1 for s in steps[:5] if s["ok"])
    dets = stored["detectors"] if stored else (nb["detectors"] if nb else [])
    banners = []
    for side, r in (("A", a), ("B", b)):
        if r["emb"] is None:
            banners.append({"level": "bad", "t": f"{side} 공고에 벡터가 없음", "d": "임베딩 대기 중 — 점수를 설명할 수 없습니다"})
        elif r["content_hash"] != r["emb_hash"]:
            banners.append({"level": "bad", "t": f"{side} 벡터가 낡음",
                            "d": "공고 글이 임베딩 뒤에 바뀌었습니다. 다음 임베딩 전까지 설명이 맞지 않을 수 있습니다"})
    if not stored and nb:
        banners.append({"level": "warn", "t": "규칙이 뺌", "d": f"이 후보는 추천에 없습니다 — {nb['why']}"})
    if not seg_a["recipe_ok"] or not seg_b["recipe_ok"]:
        banners.append({"level": "warn", "t": "글 재현 불일치", "d": "text.py 레시피와 재구성이 달라 항목 빼기 실험을 하지 않습니다"})
    labels = [x for x in Q.read_labels() if x.get("task") == "pair" and x.get("source_job") == a_id
              and x.get("cand_job") == b_id]
    fields = [{"f": f, "label": lab, "a": bool(field_text(seg_a, f)), "b": bool(field_text(seg_b, f))}
              for f, lab in FIELDS]
    return {
        "a": _pub(a), "b": _pub(b), "score": score, "stored": bool(stored),
        "rank": stored["rank"] if stored else None, "top_k": Q.TOP_K, "cycle_id": insp["cycle_id"],
        "recs": [{"key": r["key"], "rank": r["rank"], "title": r["title"], "company": r["company"],
                  "score": r["score"]} for r in insp["recs"]],
        "rules": steps, "rules_pass": rules_pass, "rules_total": 5, "detectors": dets,
        "checklist": checklist(a, b), "banners": banners, "funnel": insp["funnel"],
        "neighbors": insp["neighbors"], "note": insp["note"],
        "text": {"a": _textinfo(seg_a), "b": _textinfo(seg_b)},
        "fields": fields, "labels": labels, "cached": cached(a, b),
        "n_embed": len(plan_texts(a, b, seg_a, seg_b)[0]), "last_took_s": _last_took(),
    }


def _pub(r: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()
            if k not in ("emb", "main_tasks", "qualifications", "preferences")}


def _textinfo(seg: dict) -> dict:
    return {"text": seg["full"], "chars": seg["chars"], "cut": seg["cut"], "truncated": seg["truncated"],
            "recipe_ok": seg["recipe_ok"]}


# ── 실험 층: 단계별 계획 → 작업 러너가 한 단계씩 돈다 ─────────────────
def plan_texts(a: dict, b: dict, seg_a: dict | None = None, seg_b: dict | None = None):
    """(임베딩할 글 목록, 단계 목록). 단계 = (key, label, textA, textB)."""
    seg_a, seg_b = seg_a or segments(a), seg_b or segments(b)
    names = _company_cores(a["company"]) + _company_cores(b["company"])
    steps = [("fidelity", "확인 — 저장 벡터 재계산·비교", seg_a["stored"], seg_b["stored"]),
             ("mask", "회사 이름 가림",
              _remove(seg_a, ["company"], _mask_spans(seg_a, names)),
              _remove(seg_b, ["company"], _mask_spans(seg_b, names)))]
    for f, lab in FIELDS:
        steps.append((f"drop:{f}", f"{lab} 빼고", _remove(seg_a, [f]), _remove(seg_b, [f])))
    texts = []
    for _, _, ta, tb in steps:
        for t in (ta, tb):
            if t not in texts:
                texts.append(t)
    return texts, steps


def cache_key(a: dict, b: dict) -> str:
    return f"{a['id']}:{b['id']}:{a['content_hash']}:{b['content_hash']}:{EMBED_MODEL}:{Q.recipe_hash()}"


_cache: dict[str, dict] = {}
_cache_loaded = False


def _load_cache() -> None:
    global _cache_loaded
    if _cache_loaded:
        return
    _cache_loaded = True
    if CACHE_FILE.exists():
        for line in CACHE_FILE.read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(line)
                _cache[x["key"]] = x
            except (ValueError, KeyError):
                pass


def cached(a: dict, b: dict) -> dict | None:
    _load_cache()
    return _cache.get(cache_key(a, b))


def _last_took() -> float | None:
    _load_cache()
    ts = [x.get("took_s") for x in _cache.values() if x.get("took_s")]
    return ts[-1] if ts else None


def save_cache(res: dict) -> None:
    _load_cache()
    _cache[res["key"]] = res
    Q.RECSYS_DIR.mkdir(parents=True, exist_ok=True)
    with CACHE_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")


# ── Ollama 상태 · 다른 작업이 쓰는 중인가 ─────────────────────────────
def ollama_state() -> dict:
    import urllib.request
    from store.vectors.config import OLLAMA_URL
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=3) as r:
            tags = json.loads(r.read().decode("utf-8"))
    except Exception as e:                                       # noqa: BLE001
        return {"up": False, "reason": f"Ollama 꺼짐 ({OLLAMA_URL})", "next": "Ollama 를 켠 뒤 다시 시도",
                "detail": str(e)[:120]}
    names = {m.get("name", "").split(":")[0] for m in tags.get("models") or []}
    if EMBED_MODEL.split(":")[0] not in names:
        return {"up": False, "reason": f"모델 {EMBED_MODEL} 없음", "next": f"ollama pull {EMBED_MODEL}"}
    busy = embed_running()
    if busy:
        return {"up": True, "busy": True, "reason": busy,
                "next": "수집이 끝나면 다시 시도 — 크롤 회차의 임베딩과 겹치면 둘 다 느려집니다"}
    return {"up": True, "busy": False}


def embed_running() -> str | None:
    """크롤 회차의 임베딩·유사도 계산이 돌고 있으면 그 이유. 같은 Ollama 를 쓰니 실험을 미룬다."""
    import subprocess
    import sys
    try:
        from automation.orchestration import load_state
        if (load_state() or {}).get("phase") == "refreshing":
            return "수집이 뷰어를 갱신하는 중"
    except Exception:                                            # noqa: BLE001
        pass
    try:
        if sys.platform.startswith("win"):
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Select-Object -ExpandProperty CommandLine"],
                capture_output=True, text=True, timeout=10).stdout
        else:
            out = subprocess.run(["ps", "-axo", "command"], capture_output=True, text=True, timeout=5).stdout
    except Exception:                                            # noqa: BLE001
        return None
    if "store.vectors.embed" in out:
        return "수집이 임베딩을 돌리는 중"
    if "store.vectors.similar" in out:
        return "수집이 유사도를 다시 계산하는 중"
    return None


def embed(texts: list[str]) -> list[list[float]]:
    from store.vectors.embed import embed_batch
    return embed_batch(texts, retries=1)
