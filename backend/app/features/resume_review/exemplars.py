"""고쳐 쓰기 예시 문장(RAG, 040) — 같은 종류의 결함을 잘 고친 문장을 찾아 compose 프롬프트에 '꼴'로 붙인다.

    python -m app.features.resume_review.exemplars inbox                # 모음 폴더를 지금 한 번 읽는다(워커는 10분마다)
    python -m app.features.resume_review.exemplars load <파일.jsonl>   # 줄마다 {rubric_id, role_group, text, source, source_ref}
    python -m app.features.resume_review.exemplars stats

모음 폴더(INBOX = backend/var/resume_review/exemplar_inbox/): 잘 쓴 이력서·포트폴리오 글을 .txt·.md 로 넣으면
문장을 나눠 꼴(R-METRIC·R-ROLE·R-STACK)을 붙여 넣는다. 하위 폴더 이름은 직군이다(exemplar_inbox/백엔드/a.md).
.jsonl 은 줄을 그대로 넣는다. 읽은 파일은 done/, 못 읽는 형식은 skipped/ 로 옮기고 옆에 결과(.result.json)를 남긴다.

찾기: 의미(bge-m3 코사인)와 글자(pg_trgm) 두 줄 세우기를 RRF 로 합치고, 같은 직군이면 조금 앞에 둔다.
임베딩을 못 하면(Ollama 꺼짐) 글자로만 찾는다. 표가 없거나 비었으면 빈 목록 — compose 는 예시 없이 돈다.
예시의 사실이 문장에 새어 들어가는 것은 checks(C1·C2 지어냄, C10 베끼기)가 막는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import psycopg

from app.features.resume_review import checks
from app.features.resume_review.prompts import MODEL_IDS
from app.features.search.embedding import embed_query

K = 3           # 프롬프트에 붙이는 수 — 14b 는 많이 주면 섞어서 평균적인 말투가 된다
POOL = 20       # 줄 세우기마다 후보
RRF_K = 60
# 그 꼴의 예시가 따로 없을 때 같이 보는 꼴 — 흐린 말·주장만 있는 문장은 숫자·역할이 든 문장이 좋은 본보기다.
RELATED = {"R-VAGUE-01": ("R-VAGUE-01", "R-METRIC-01"), "R-EVID-01": ("R-EVID-01", "R-METRIC-01", "R-ROLE-01")}

INBOX = Path(__file__).resolve().parents[3] / "var" / "resume_review" / "exemplar_inbox"
INBOX_EVERY_S = 600
TEXT_EXT = {".txt", ".md"}

_FIND = """
WITH v AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(vec)s::vector) AS r FROM app_review_exemplar
    WHERE rubric_id = ANY(%(rubrics)s) AND embedding IS NOT NULL AND %(vec)s::text IS NOT NULL
    ORDER BY embedding <=> %(vec)s::vector LIMIT %(pool)s),
t AS (
    SELECT id, row_number() OVER (ORDER BY similarity(text, %(q)s) DESC) AS r FROM app_review_exemplar
    WHERE rubric_id = ANY(%(rubrics)s) ORDER BY similarity(text, %(q)s) DESC LIMIT %(pool)s),
s AS (SELECT id, sum(1.0 / (%(rrf)s + r)) AS score FROM (SELECT * FROM v UNION ALL SELECT * FROM t) u GROUP BY id)
SELECT e.id, e.text FROM s JOIN app_review_exemplar e USING (id)
ORDER BY s.score + CASE WHEN e.role_group = %(rg)s THEN 0.5 / %(rrf)s ELSE 0 END DESC, e.id
LIMIT %(k)s
"""


def find(conn: psycopg.Connection, quote: str, rubric_id: str | None, role_group: str | None,
         k: int = K) -> list[dict]:
    """[{id, text}] — 못 찾거나 표가 없으면 빈 목록(예시는 덧붙이는 것이라 실패가 compose 를 막지 않는다)."""
    if not quote or rubric_id not in MODEL_IDS:
        return []
    try:
        rubrics = list(RELATED.get(rubric_id, (rubric_id,)))
        if not conn.execute("SELECT 1 FROM app_review_exemplar WHERE rubric_id = ANY(%s) LIMIT 1", (rubrics,)).fetchone():
            return []                                                # 빈 표면 임베딩을 부르지 않는다
        vec = embed_query(quote, cache=False)
        return conn.execute(_FIND, {"vec": str(vec) if vec else None, "q": quote, "rubrics": rubrics,
                                    "rg": role_group, "pool": POOL, "rrf": RRF_K, "k": k}).fetchall()
    except psycopg.Error as e:
        print(f"[exemplars] 건너뜀: {type(e).__name__}", file=sys.stderr, flush=True)
        return []


def _sha(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def clean(row: dict) -> dict | None:
    """넣을 수 있는 줄이면 정리한 줄, 아니면 None — 모르는 채점표 id, 길이 밖, 링크·연락처·주민번호가 든 글은 버린다."""
    text = " ".join(str(row.get("text") or "").split())
    if row.get("rubric_id") not in MODEL_IDS or not 8 <= len(text) <= 300 or not row.get("source"):
        return None
    if checks.has_link_or_pii(text) or checks.has_rrn(text):
        return None
    return {"rubric_id": row["rubric_id"], "role_group": row.get("role_group") or None, "text": text,
            "source": row["source"], "source_ref": row.get("source_ref") or None, "text_sha256": _sha(text)}


def load(conn: psycopg.Connection, rows: list[dict]) -> dict:
    """줄들을 넣는다(같은 글은 한 번). 임베딩을 못 하면 벡터 없이 넣는다 — 글자 검색으로는 잡힌다."""
    n = {"in": len(rows), "inserted": 0, "rejected": 0, "duplicate": 0, "no_vector": 0}
    for raw in rows:
        row = clean(raw)
        if not row:
            n["rejected"] += 1
            continue
        vec = embed_query(row["text"], cache=False)
        n["no_vector"] += vec is None
        cur = conn.execute(
            "INSERT INTO app_review_exemplar (rubric_id, role_group, text, source, source_ref, text_sha256, embedding) "
            "VALUES (%(rubric_id)s, %(role_group)s, %(text)s, %(source)s, %(source_ref)s, %(text_sha256)s, "
            "%(vec)s::vector) ON CONFLICT (text_sha256) DO NOTHING", {**row, "vec": str(vec) if vec else None})
        n["inserted" if cur.rowcount else "duplicate"] += 1
    return n


# ── 모음 폴더 ─────────────────────────────────────────────

_BULLET = re.compile(r"^\s*(?:[-·•*▪◦○]|\d+[.)])\s*")
_SENT_END = re.compile(r"(?<=[다음함됨임]\.)\s+")
_NUM_UNIT = re.compile(r"\d[\d.,]*\s*(?:%p|%|ms|초|분|시간|일|주|개월|건|개|회|명|배|만|천|억|원|MB|GB|TB|fps|rps|TPS|QPS)")
_RESULT = re.compile(r"줄였|줄임|단축|높였|높임|늘렸|늘림|개선|향상|절감|감소|증가|달성|처리했|처리함|확보")
_ROLE = re.compile(r"맡아|맡았|맡음|담당|직접\s|단독으로|혼자")
_STACK_USE = re.compile(r"[A-Za-z][A-Za-z0-9+#.]+\s?(?:으로|로|를|을|와|과)\s[^.]{0,50}(?:구현|개발|구축|만들|설계|자동화|적용|도입)")


def sentences(text: str) -> list[str]:
    """글 → 문장(글머리표·마크다운 머리 뺌, 15~200자)."""
    out: list[str] = []
    for line in text.replace("\r", "").split("\n"):
        line = _BULLET.sub("", line.strip().lstrip("#").strip())
        for part in _SENT_END.split(line):
            part = " ".join(part.split())
            if 15 <= len(part) <= 200 and part not in out:
                out.append(part)
    return out


def tag(sentence: str) -> str | None:
    """이 문장이 본보기가 되는 꼴. 본보기로 못 쓰면 None — 연락처·꾸밈말·AI 말투가 있거나 꼴이 안 보인다."""
    if checks.has_link_or_pii(sentence) or checks.has_rrn(sentence) or checks.puff_words(sentence):
        return None
    if checks.aitone_checks({"career": sentence}):
        return None
    if _NUM_UNIT.search(sentence) and _RESULT.search(sentence):
        return "R-METRIC-01"
    if _ROLE.search(sentence):
        return "R-ROLE-01"
    if _STACK_USE.search(sentence):
        return "R-STACK-01"
    return None


def _move(path: Path, to: str, result: dict) -> None:
    dest = INBOX / to / path.relative_to(INBOX)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), dest)
    dest.with_name(dest.name + ".result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf-8")


def ingest_file(conn: psycopg.Connection, path: Path) -> dict:
    rel = path.relative_to(INBOX)
    role = rel.parts[0] if len(rel.parts) > 1 else None
    if path.suffix.lower() == ".jsonl":
        rows = [{"source": "inbox", "source_ref": str(rel), "role_group": role, **json.loads(line)}
                for line in path.read_text("utf-8-sig").splitlines() if line.strip()]
        result = {"file": str(rel), "sentences": len(rows), **load(conn, rows)}
    else:
        found = sentences(path.read_text("utf-8-sig", errors="replace"))
        rows = [{"rubric_id": r, "role_group": role, "text": t, "source": "inbox", "source_ref": str(rel)}
                for t in found if (r := tag(t))]
        result = {"file": str(rel), "sentences": len(found), "tagged": len(rows), **load(conn, rows)}
    _move(path, "done", result)
    return result


def ingest_inbox(conn: psycopg.Connection) -> list[dict]:
    """모음 폴더의 새 파일을 전부 읽는다. done/·skipped/ 와 '_'·'.' 로 시작하는 파일은 건너뛴다."""
    INBOX.mkdir(parents=True, exist_ok=True)
    results = []
    for path in sorted(p for p in INBOX.rglob("*") if p.is_file()):
        rel = path.relative_to(INBOX)
        if rel.parts[0] in ("done", "skipped") or path.name[0] in "_.":
            continue
        if path.suffix.lower() not in TEXT_EXT | {".jsonl"}:
            result = {"file": str(rel), "skipped": f"읽을 수 없는 형식({path.suffix or '확장자 없음'}) — .txt·.md·.jsonl 로 넣어 주세요"}
            _move(path, "skipped", result)
        else:
            result = ingest_file(conn, path)
        results.append(result)
    return results


def stats(conn: psycopg.Connection) -> list[dict]:
    return conn.execute("SELECT rubric_id, source, count(*) AS n, count(embedding) AS with_vector "
                        "FROM app_review_exemplar GROUP BY 1, 2 ORDER BY 1, 2").fetchall()


def main(argv: list[str] | None = None) -> int:
    from app.core import config
    from app.features.resume_review import repository as repo
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load").add_argument("path", type=Path)
    sub.add_parser("inbox")
    sub.add_parser("stats")
    args = ap.parse_args(argv)
    conn = repo.worker_connect(config.settings.dsn)
    conn.execute("SET statement_timeout = 0")
    try:
        if args.cmd == "load":
            rows = [json.loads(line) for line in args.path.read_text("utf-8").splitlines() if line.strip()]
            print(json.dumps(load(conn, rows), ensure_ascii=False))
        elif args.cmd == "inbox":
            for r in ingest_inbox(conn):
                print(json.dumps(r, ensure_ascii=False))
            print(f"모음 폴더: {INBOX}")
        else:
            for r in stats(conn):
                print(f"{r['rubric_id']:<12} {r['source']:<14} {r['n']:>5}  벡터 {r['with_vector']}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
