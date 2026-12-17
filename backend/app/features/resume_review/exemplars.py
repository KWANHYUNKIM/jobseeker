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

from app.features.resume_review import checks, llm
from app.features.resume_review.prompts import MODEL_IDS
from app.features.search.embedding import embed_query

# 운영 첨삭이 예시를 붙이나. 블라인드 쌍비교에서 예시 없음을 이기지 못했다 — 후기 330문장 0.54/0.50/0.47,
# 공개 이력서 250문장 0.44(12-17). 수집·적재는 계속하고, 이기는 자료·방법이 나오면 켠다. composegate 는 이 값과 상관없이 잰다.
USE_IN_COMPOSE = False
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
    WHERE source <> 'quarantine' AND rubric_id = ANY(%(rubrics)s) AND embedding IS NOT NULL AND %(vec)s::text IS NOT NULL
    ORDER BY embedding <=> %(vec)s::vector LIMIT %(pool)s),
t AS (
    SELECT id, row_number() OVER (ORDER BY similarity(text, %(q)s) DESC) AS r FROM app_review_exemplar
    WHERE source <> 'quarantine' AND rubric_id = ANY(%(rubrics)s) ORDER BY similarity(text, %(q)s) DESC LIMIT %(pool)s),
s AS (SELECT id, sum(1.0 / (%(rrf)s + r)) AS score FROM (SELECT * FROM v UNION ALL SELECT * FROM t) u GROUP BY id)
SELECT e.id, e.text, e.embedding::text AS vec FROM s JOIN app_review_exemplar e USING (id)
ORDER BY s.score + CASE WHEN e.role_group = %(rg)s THEN 0.5 / %(rrf)s ELSE 0 END DESC, e.id
LIMIT %(k)s
"""
MMR_LAMBDA = 0.5    # 가까움 대 다양함 — Carbonell & Goldstein(1998) 의 MMR. 0.7 은 거의 같은 문장을 못 거르졌다(테스트)


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))                       # 둘 다 L2 정규화돼 있다


def mmr(query: list[float], cands: list[dict], k: int, lam: float = MMR_LAMBDA) -> list[dict]:
    """후보(이미 RRF 순)에서 질의와 가깝고 서로 덜 겹치는 k 개. 벡터가 없는 후보는 RRF 순서대로 뒤에 채운다."""
    pool = [c for c in cands if c.get("vec")]
    picked: list[dict] = []
    while pool and len(picked) < k:
        best = max(pool, key=lambda c: lam * _cos(query, c["vec"])
                   - (1 - lam) * max((_cos(c["vec"], p["vec"]) for p in picked), default=0.0))
        picked.append(best)
        pool.remove(best)
    rest = [c for c in cands if c not in picked]
    return picked + rest[:k - len(picked)]


def find(conn: psycopg.Connection, quote: str, rubric_id: str | None, role_group: str | None,
         k: int = K, *, answers: list[str] | None = None, select: str = "top") -> list[dict]:
    """[{id, text}] — 못 찾거나 표가 없으면 빈 목록(예시는 덧붙이는 것이라 실패가 compose 를 막지 않는다).
    answers: 주면 검색어가 '원문 + 답' 이 된다(고쳐 쓴 문장의 사실은 답에서 온다). select: top(RRF 앞 k) | mmr."""
    if not quote or rubric_id not in MODEL_IDS:
        return []
    try:
        rubrics = list(RELATED.get(rubric_id, (rubric_id,)))
        if not conn.execute("SELECT 1 FROM app_review_exemplar WHERE source <> 'quarantine' AND rubric_id = ANY(%s) LIMIT 1",
                            (rubrics,)).fetchone():
            return []                                                # 빈 표면 임베딩을 부르지 않는다
        q = " ".join([quote, *(answers or [])])
        vec = embed_query(q, cache=False)
        params = {"vec": str(vec) if vec else None, "q": q, "rubrics": rubrics, "rg": role_group,
                  "pool": POOL, "rrf": RRF_K, "k": POOL if select == "mmr" else k}
        # 작은 표는 TOAST 벡터 읽기 비용이 싸게 잡혀 041 대신 전체 정렬을 택한다.
        # 정렬 비용 보정으로 JIT가 켜지지 않게 한다. 호출자의 트랜잭션 안에서도 이 조회 뒤 설정을 복구한다.
        with conn.transaction(force_rollback=True):
            if vec:
                conn.execute("SET LOCAL enable_sort = off")
                conn.execute("SET LOCAL jit = off")
            rows = conn.execute(_FIND, params, prepare=False).fetchall()
    except psycopg.Error as e:
        print(f"[exemplars] 건너뜀: {type(e).__name__}", file=sys.stderr, flush=True)
        return []
    for r in rows:
        r["vec"] = json.loads(r["vec"]) if r["vec"] else None
    picked = mmr(vec, rows, k) if select == "mmr" and vec else rows[:k]
    return [{"id": r["id"], "text": r["text"]} for r in picked]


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
# 글 앍에 붙은 꼬리표('항목:'·'값:'·'>>-'·'(중략)'·'*결과**:') — 후기에 옮겨 적은 이력서 줄에 흔하다.
_LEAD = re.compile(r"^(?:>+\s*-?\s*|\(\s*~?\s*중략\s*\)\s*|\**\s*(?:항목|값|문제|결과|해결|성과|역할)\s*\**\s*[:：]\s*)+")
TEXT_MAX = 120      # 이력서 한 줄은 짧다(고친 문장 중간값 47자) — 더 긴 문장은 후기 표본 30개에서 대부분 이야기체였다
_SENT_END = re.compile(r"(?<=[다음함됨임]\.)\s+")
_NUM_UNIT = re.compile(r"\d[\d.,]*\s*(?:%p|%|ms|초|분|시간|일|주|개월|건|개|회|명|배|만|천|억|원|MB|GB|TB|fps|rps|TPS|QPS)")
_RESULT = re.compile(r"줄였|줄임|줄여|단축|높였|높임|높여|낮췄|낮춤|낮춰|늘렸|늘림|올렸|개선|향상|절감|감소|"
                     r"증가|달성|처리했|처리함|확보")
# 규모를 보여 주는 문장('사용자 1,200명이 쓰는 메신저를 운영')도 수치 본보기다 — 전→후가 없어도 크기를 잴 수 있다.
_SCALE = re.compile(r"\d[\d.,]*\s*(?:명|건|만|천|억|TPS|QPS|rps|대|곳)[^.]{0,30}(?:운영|처리|서비스|배포|수용)")
_ROLE = re.compile(r"맡아|맡았|맡음|담당|직접\s|단독으로|독자적으로|혼자")
# 역할 본보기는 무엇을 맡았는지 보여야 한다 — 기술·숫자·만든 물건이 없는 '문의 대응 업무를 맡았다'·'입사하여 …담당'은 아니다.
_ROLE_OBJECT = re.compile(r"[A-Za-z]{2,}|\d|모듈|배치|서버|화면|파이프라인|설계|구현|리팩터링|이관|구축|자동화|원장|결제|정산")
_ROLE_NOT = re.compile(r"입사|재직|근무하며")
# 이력서 문장이 아닌 글 — 후기·블로그에서 온 1인칭 서술, 계획·다짐, 전해 들은 말, 감탄·물음, 표·인용.
_NOT_RESUME = re.compile(r"(?:^|\s)(?:나는|내가|저는|제가|저의|나의|우리는)\s|하려고|할\s?예정|해야겠|해야\s?한다|야\s?했습니다|것\s?같|싶다|"
                         r"했다고|라고|다는|니다\.\.|[!?ㅠㅋㅎ|\x22\u201c\u201d]|^[a-zA-Z]{1,2}\d?\.|^P\d|님과|분이|경험이\s?있는\s?분|우대")
# 끝맺음이 한 일로 끝난다(~했습니다·~함·~구축·~개선 같은 개조식). '~했다'·'~한다' 로 끝나는 서술체는 후기 문체다.
_RESUME_END = re.compile(r"(?:습니다|함|음|됨|구축|개발|개선|단축|절감|구현|설계|적용|달성|운영|담당|도입|자동화|이관|향상|감소|증가)\.?$")
_STACK_USE = re.compile(r"[A-Za-z][A-Za-z0-9+#.]+\s?(?:으로|로|를|을|와|과|기반)\s[^.]{0,50}(?:구현|개발|구축|만들|설계|자동화|적용|도입)")


def sentences(text: str) -> list[str]:
    """글 → 문장(글머리표·마크다운 머리 뺌, 15~TEXT_MAX 자, 꼬리표 뺌)."""
    out: list[str] = []
    for line in text.replace("\r", "").split("\n"):
        line = re.sub(r"^\s*<li>(.*?)</li>\s*$", r"\1", line, flags=re.I)
        line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
        line = _LEAD.sub("", _BULLET.sub("", line.strip().lstrip("#").strip()))
        for part in _SENT_END.split(line):
            part = _LEAD.sub("", " ".join(part.split()))
            if 15 <= len(part) <= TEXT_MAX and part not in out:
                out.append(part)
    return out


def tag(sentence: str) -> str | None:
    """이 문장이 본보기가 되는 꼴. 본보기로 못 쓰면 None — 연락처·꾸밈말·AI 말투가 있거나 꼴이 안 보인다."""
    if checks.has_link_or_pii(sentence) or checks.has_rrn(sentence) or checks.puff_words(sentence):
        return None
    if _NOT_RESUME.search(sentence) or not _RESUME_END.search(sentence):
        return None
    if checks.aitone_checks({"career": sentence}):
        return None
    if _NUM_UNIT.search(sentence) and _RESULT.search(sentence) or _SCALE.search(sentence):
        return "R-METRIC-01"
    # 재직 소개와 그 뒤의 구체적인 단독 구현을 구분한다.
    if _ROLE.search(sentence) and _ROLE_OBJECT.search(sentence) and (
            not _ROLE_NOT.search(sentence) or re.search(r"독자적으로 (?:구현|설계|구축)", sentence)):
        return "R-ROLE-01"
    if _STACK_USE.search(sentence):
        return "R-STACK-01"
    return None


SCREEN_SYSTEM = """너는 개발자 이력서 문장을 고르는 검수자다. 입력 text 는 어딘가에서 가져온 한 문장이다.
이 문장을 이력서 경력·프로젝트 칸에 거의 그대로 넣을 수 있는 '본인이 한 일' 한 줄인지 판정한다.
keep 은 다음을 모두 만족할 때만 true:
1. 지원자 본인이 한 일(행동)이 읽힌다. 면접·공부·채용 과정 이야기, 남의 이야기, 정의·설명문은 false.
2. 무엇을 했는지 구체적이다(대상이 보인다).
3. 후기·블로그 말투, 감상, 계획, 다짐이 아니다.
4. 광고 문구처럼 부풀리지 않았다.
5. 개발 직무(개발·데이터·인프라·보안·QA·게임 프로그래밍)의 일이다. 마케팅·영업·디자인·기획·운영 업무는 false.
kind: 숫자로 된 결과·규모가 핵심이면 metric, 맡은 일이 핵심이면 role, 기술을 어디에 어떻게 썼는지가 핵심이면 stack.
JSON 만 낸다."""
SCREEN_SCHEMA = {"type": "object", "properties": {"findings": {"type": "array", "minItems": 1, "maxItems": 1, "items": {
    "type": "object", "properties": {"keep": {"type": "boolean"}, "kind": {"type": "string", "enum": ["metric", "role", "stack"]}},
    "required": ["keep", "kind"]}}}, "required": ["findings"]}
_KIND = {"metric": "R-METRIC-01", "role": "R-ROLE-01", "stack": "R-STACK-01"}


def screen(rows: list[dict], client) -> list[dict]:                 # noqa: ANN001
    """규칙이 고른 후보를 모델이 한 번 더 본다 — 남기는 줄만, 꼴은 모델 판정으로 바꾼다.
    규칙은 넓게 줍고(재현), 모델은 '이력서 한 줄인가'를 가린다(정밀). 판정이 깨지면 그 줄은 버린다."""
    kept = []
    for row in rows:
        try:
            reply = client.chat(SCREEN_SYSTEM, json.dumps({"text": row["text"]}, ensure_ascii=False), SCREEN_SCHEMA)
        except llm.BadOutput:
            continue
        got = reply.findings[0] if reply.findings and isinstance(reply.findings[0], dict) else {}
        if got.get("keep") is True and got.get("kind") in _KIND:
            kept.append({**row, "rubric_id": _KIND[got["kind"]]})
    return kept


def _move(path: Path, to: str, result: dict) -> None:
    dest = INBOX / to / path.relative_to(INBOX)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), dest)
    dest.with_name(dest.name + ".result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf-8")


_SOURCE_LINE = re.compile(r"^<!--\s*source:\s*(\S+)[^\n]*-->\n")


def ingest_file(conn: psycopg.Connection, path: Path, client=None) -> dict:  # noqa: ANN001
    rel = path.relative_to(INBOX)
    role = rel.parts[0].replace("_", "/") if len(rel.parts) > 1 else None   # 폴더 이름엔 '/' 를 못 쓴다(AI_ML)
    if path.suffix.lower() == ".jsonl":
        rows = [{"source": "inbox", "source_ref": str(rel), "role_group": role, **json.loads(line)}
                for line in path.read_text("utf-8-sig").splitlines() if line.strip()]
        result = {"file": str(rel), "sentences": len(rows), **load(conn, rows)}
    else:
        text = path.read_text("utf-8-sig", errors="replace")
        head = _SOURCE_LINE.match(text)                              # resume_clinic.resumes 가 남긴 출처
        source, ref = ("web", head.group(1)) if head else ("inbox", str(rel))
        found = sentences(text[head.end():] if head else text)
        rows = [{"rubric_id": r, "role_group": role, "text": t, "source": source, "source_ref": ref}
                for t in found if (r := tag(t))]
        tagged = len(rows)
        if client is not None:
            rows = screen(rows, client)
        result = {"file": str(rel), "sentences": len(found), "tagged": tagged, "screened": len(rows), **load(conn, rows)}
    _move(path, "done", result)
    return result


def ingest_inbox(conn: psycopg.Connection, client=None) -> list[dict]:  # noqa: ANN001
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
            result = ingest_file(conn, path, client)
        results.append(result)
    return results


def stats(conn: psycopg.Connection) -> list[dict]:
    return conn.execute("SELECT rubric_id, source, count(*) AS n, count(embedding) AS with_vector "
                        "FROM app_review_exemplar WHERE source <> 'quarantine' GROUP BY 1, 2 ORDER BY 1, 2").fetchall()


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
            from app.features.resume_review.worker import make_client
            client = make_client()
            for r in ingest_inbox(conn, client if client.digest() else None):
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
