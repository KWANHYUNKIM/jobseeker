"""짧은 응답 캐시.

운영 맥(8GB)은 크롤·Docker·임베딩이 같이 돌면 스왑이 차고, 그때 DB 질의가 1~17초로
들쭉날쭉했다(2026-09-30 측정, 스왑 8.2/9.2GB). 같은 질의 — 특히 필터 없는 첫 화면 —
는 반복되므로 잠깐 들고 있다가 답한다. 상태가 늦어지는 폭은 TTL 만큼이다.
"""
from __future__ import annotations

import sys
import threading
import time
from typing import Callable, TypeVar

from app.core.config import settings

T = TypeVar("T")

CACHE_MAX = 512
# stale=True 인 값은 TTL 이 지나도 이만큼은 바로 돌려주고 새 값을 뒤에서 만든다 — 그보다 묵으면 기다려서 새로 만든다
STALE_MAX_S = 3600.0
_cache: dict[tuple, tuple[float, object]] = {}
_refreshing: set[tuple] = set()
_lock = threading.Lock()
# 테스트가 TTL 을 바꿔 볼 수 있게 모듈 변수로 둔다(None = 설정값).
ttl_override: float | None = None


def _ttl() -> float:
    return settings.cache_ttl if ttl_override is None else ttl_override


def cached(key: tuple, compute: Callable[[], T], *, keep: Callable[[T], bool] | None = None, stale: bool = False) -> T:
    """keep 이 거짓을 돌려준 값은 담지 않는다 — 없는 키(None) 같은 것이 쓸모 있는 항목을 밀어내지 않게.

    stale 이면 TTL 이 지난 값도 STALE_MAX_S 안이면 바로 돌려주고, 새 값은 뒤 스레드 하나가 만든다 — 만드는 데
    1초 가까이 걸리는 채용 지도 같은 응답을 TTL 이 끝날 때마다 손님이 기다리지 않게."""
    ttl = _ttl()
    if ttl <= 0:
        return compute()
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]  # type: ignore[return-value]
        if stale and hit and now - hit[0] < STALE_MAX_S:
            if key not in _refreshing:
                _refreshing.add(key)
                threading.Thread(target=_refresh, args=(key, compute, keep), daemon=True, name="cache-refresh").start()
            return hit[1]  # type: ignore[return-value]
    value = compute()
    if keep is None or keep(value):
        _put(key, value)
    return value


def _refresh(key: tuple, compute: Callable[[], T], keep: Callable[[T], bool] | None) -> None:
    try:
        value = compute()
        if keep is None or keep(value):
            _put(key, value)
    except Exception as e:  # noqa: BLE001 — 뒤에서 만들다 실패하면 묵은 값이 남고, STALE_MAX_S 가 지나면 요청이 직접 만든다
        print(f"[cache] refresh {key[:1]} {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    finally:
        with _lock:
            _refreshing.discard(key)


def _put(key: tuple, value: object) -> None:
    with _lock:
        if len(_cache) >= CACHE_MAX:
            # 오래된 절반을 버린다 — LRU 를 정확히 지킬 만큼의 일은 아니다.
            for k, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[: CACHE_MAX // 2]:
                _cache.pop(k, None)
        _cache[key] = (time.monotonic(), value)


def clear() -> None:
    with _lock:
        _cache.clear()
