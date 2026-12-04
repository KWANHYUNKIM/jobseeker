"""맞춤순 SQL — 모집중인 공고(사이트 간 중복 제외) 전부와 그 임베딩 거리, 칩 값."""
from __future__ import annotations

from app.db.session import fetch_all

_RANK = """
    SELECT j.id, j.site::text AS site, j.pid, j.url, co.slug AS company_slug,
           f.roles, f.career_bucket, f.region, f.company_size, f.stacks_lc,
           CASE WHEN e.embedding IS NULL OR %(emb)s::text IS NULL THEN NULL
                ELSE 1 - (e.embedding <=> %(emb)s::vector) END AS sim
      FROM job j
      JOIN job_state s  ON s.job_id = j.id AND s.status = 'active'
      JOIN job_facet f  ON f.job_id = j.id
      JOIN company co   ON co.id = j.company_id
      LEFT JOIN mv_job_dup d ON d.job_id = j.id
      LEFT JOIN job_embedding e ON e.job_id = j.id
     WHERE d.job_id IS NULL
"""


def active_with_similarity(embedding: list[float] | None) -> list[dict]:
    return fetch_all(_RANK, {"emb": str(embedding) if embedding else None})
