"""로컬 Ollama 호출 — 표준 라이브러리(urllib)만 쓴다. 실패하면 닫힌다: 바깥 모델로 넘어가지 않는다.

- 도구·URL 을 주지 않는다. 출력은 JSON 스키마(`format`)로만 받는다.
- 예외에는 종류만 담는다. 요청·응답 글은 예외 문구에도 로그에도 넣지 않는다.
- 모델 digest 는 `/api/tags` 에서 읽는다. 못 읽으면 None — 부르는 쪽이 '모델 없음'으로 다룬다(빈 digest 를 저장하지 않는다).
"""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass


class ModelDown(Exception):
    """Ollama 에 못 붙었다(꺼짐·거절). 일감을 쓰지 않고 기다린다."""


class ModelTimeout(Exception):
    """한 번의 호출이 정해진 시간을 넘겼다."""


class BadOutput(Exception):
    """응답이 JSON 이 아니거나 약속한 칸이 없다(num_predict 에서 잘린 것 포함)."""


@dataclass(frozen=True)
class Reply:
    findings: list
    tokens_in: int
    tokens_out: int
    ms: int


def digest(base_url: str, model: str, timeout: float = 3.0) -> str | None:
    """설치된 그 태그의 digest(앞 12자). 서버가 없거나 태그가 없으면 None."""
    try:
        with urllib.request.urlopen(f"{base_url}/api/tags", timeout=timeout) as r:
            models = json.load(r).get("models", [])
    except Exception:                                               # noqa: BLE001
        return None
    for m in models:
        if m.get("name") == model or m.get("model") == model:
            d = (m.get("digest") or "")[:12]
            return d or None
    return None


class Ollama:
    """`chat(system, user, schema)` 하나만 있는 얇은 클라이언트. 테스트는 같은 모양의 가짜를 끼운다."""

    def __init__(self, base_url: str, model: str, *, timeout: float, num_ctx: int, num_predict: int, think: bool = False):
        self.base_url, self.model = base_url.rstrip("/"), model
        self.timeout, self.num_ctx, self.num_predict, self.think = timeout, num_ctx, num_predict, think

    def digest(self) -> str | None:
        return digest(self.base_url, self.model)

    def chat(self, system: str, user: str, schema: dict, timeout: float | None = None) -> Reply:
        import time
        # 생각 모드는 Qwen3 모델 카드의 권장값(temperature 0.6·top_p 0.95 — 탐욕 디코딩은 되풀이가 생긴다고 적혀 있다)
        sampling = {"temperature": 0.6, "top_p": 0.95, "top_k": 20} if self.think else {"temperature": 0}
        body = {"model": self.model, "stream": False, "think": self.think, "format": schema,
                "options": {**sampling, "num_ctx": self.num_ctx, "num_predict": self.num_predict},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        req = urllib.request.Request(f"{self.base_url}/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                raw = json.load(r)
        except (socket.timeout, TimeoutError):
            raise ModelTimeout() from None
        except urllib.error.HTTPError as e:
            raise ModelDown(f"http {e.code}") from None
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                raise ModelTimeout() from None
            raise ModelDown(type(e.reason).__name__) from None
        except (ConnectionError, OSError) as e:
            raise ModelDown(type(e).__name__) from None
        except ValueError:
            raise BadOutput("envelope") from None
        ms = int((time.monotonic() - t0) * 1000)
        try:
            out = json.loads(raw["message"]["content"])
            findings = out["findings"]
            if not isinstance(findings, list):
                raise TypeError
        except Exception:                                           # noqa: BLE001
            raise BadOutput("content") from None
        return Reply(findings, int(raw.get("prompt_eval_count") or 0), int(raw.get("eval_count") or 0), ms)
