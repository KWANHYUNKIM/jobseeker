"""질의문 임베딩 — Ollama(bge-m3).

공고 쪽 벡터는 파이프라인(`catch_capture/store/vectors/embed.py`)이 같은 모델로 만들어
`job_embedding` 에 넣는다. 여기는 검색어 한 줄만 임베딩한다. 정규화 방식(L2)이
같아야 `<=>`(코사인 거리) 순서가 맞는다.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import threading
import time
import urllib.request
from collections import OrderedDict

from app.core.config import settings

# Ollama 는 마지막 호출 뒤 5분(기본값)이 지나면 모델을 메모리에서 내린다. 그 뒤 첫 검색은 모델을 다시
# 올리느라 2~17초가 걸렸다(2026-12-10 server.log). 요청마다 '얼마나 들고 있을지'를 같이 보낸다.
# 8GB 맥처럼 메모리가 빠듯한 곳은 OLLAMA_EMBED_KEEP_ALIVE=5m 으로 되돌린다.
KEEP_ALIVE = os.environ.get("OLLAMA_EMBED_KEEP_ALIVE", "30m")

# 같은 검색어를 칩·쪽만 바꿔 다시 부르면 같은 벡터가 나온다 — 짧게 들고 있다가 그대로 쓴다.
# 검색어 길이(MAX_QUERY_CHARS=200) 이하만 담는다: 이력서에서 만든 긴 문장은 메모리에 남기지 않는다.
# 키는 글 자체가 아니라 해시다.
_CACHE_MAX, _CACHE_TTL_S, _CACHE_TEXT_MAX = 256, 3600.0, 200
_cache: OrderedDict[str, tuple[float, list[float]]] = OrderedDict()
_lock = threading.Lock()


def _key(text: str) -> str:
    return hashlib.sha256(f"{settings.embed_model}\0{text}".encode("utf-8")).hexdigest()


def embed_query(text: str, *, cache: bool = True) -> list[float] | None:
    """임베딩. Ollama 가 없거나 느리면 None — 그때는 FTS 만으로 답한다(실패는 담지 않는다).
    cache=False: 이력서 문장처럼 짧아도 메모리에 남기지 않을 글."""
    use_cache = cache and len(text) <= _CACHE_TEXT_MAX
    if use_cache:
        k = _key(text)
        with _lock:
            hit = _cache.get(k)
            if hit and time.monotonic() - hit[0] < _CACHE_TTL_S:
                _cache.move_to_end(k)
                return list(hit[1])
    vec = _embed(text)
    if vec is not None and use_cache:
        with _lock:
            _cache[k] = (time.monotonic(), vec)
            _cache.move_to_end(k)
            while len(_cache) > _CACHE_MAX:
                _cache.popitem(last=False)
        return list(vec)
    return vec


def _embed(text: str) -> list[float] | None:
    vecs = embed_texts([text])
    return vecs[0] if vecs else None


def embed_texts(texts: list[str], timeout: float | None = None) -> list[list[float]] | None:
    """여러 글을 한 번에(캐시 없음, L2 정규화) — 검색어 한 줄과, 주소 RAG(geo.addr_llm)의 공고 구절. 못 하면 None."""
    try:
        req = urllib.request.Request(
            f"{settings.ollama_url}/api/embed",
            data=json.dumps({"model": settings.embed_model, "input": texts,
                             "keep_alive": KEEP_ALIVE}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout or settings.embed_timeout) as resp:
            vecs = json.loads(resp.read().decode("utf-8")).get("embeddings") or []
        if len(vecs) != len(texts) or any(len(v) != settings.embed_dim for v in vecs):
            raise ValueError(f"임베딩 {len(vecs)}개 ≠ {len(texts)} 또는 차원 ≠ {settings.embed_dim}")
    except Exception as e:                                          # noqa: BLE001
        # 종류만 찍는다 — 예외 문구에는 요청에 실린 글(검색어·이력서에서 만든 문장)이 섞일 수 있다.
        print(f"[search] 벡터 건너뜀: {type(e).__name__}", file=sys.stderr)
        return None
    out = []
    for vec in vecs:
        norm = math.sqrt(sum(v * v for v in vec))
        out.append(list(vec) if norm == 0 else [v / norm for v in vec])
    return out
