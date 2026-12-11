#!/usr/bin/env python3
"""뷰어 상시 서빙 — dist/(빌드 셸) + public/*.json(live) 오버레이.

- 앱이 경로 라우팅(/jobs/wanted-364849 등)이라 SPA fallback 이 필요하다. 빌드가
  주소별 정적 HTML(dist/jobs/<id>/index.html)을 깔아 두므로 그게 있으면 그걸 주고,
  없으면 index.html 을 줘서 브라우저에서 라우터가 이어받게 한다.
- 데이터(.json)는 항상 live public/ 에서 읽어 자동 크롤 갱신을 재빌드 없이 반영.
- /api/ 는 뷰어 API(backend, 8771)로 넘긴다. 뷰어와 같은 오리진으로 묶어 CORS 를 없앤다.
  /api/account/(회원)만은 GET·POST·PUT·PATCH·DELETE 와 쿠키·리다이렉트(303)를 그대로 넘긴다
  (AppSec spec_v1 §7.3 — 예전엔 GET 만 넘겨 운영에서 로그인이 안 됐다).
- launchd 서비스로 상시 구동(부팅/크래시 시 자동 재시작).

실행: python3 serve_viewer.py   (포트: 환경변수 VIEWER_PORT, 기본 8137)
"""
import http.client
import http.server
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # jd-viewer/
DIST = Path(os.environ.get("VIEWER_DIST", ROOT / "dist"))  # 시험 빌드를 띄울 때만 바꾼다
PUBLIC = ROOT / "public"
PORT = int(os.environ.get("VIEWER_PORT", "8137"))
HOST = os.environ.get("VIEWER_HOST", "127.0.0.1")  # 0.0.0.0 면 LAN/외부에서 IP로 접속 가능
SEARCH_API = os.environ.get("SEARCH_API", "http://127.0.0.1:8771")
# 질의 임베딩이 걸려 정적 응답보다 느리다. 그래도 무한정 붙잡고 있지는 않는다.
SEARCH_TIMEOUT = int(os.environ.get("SEARCH_TIMEOUT", "30"))

# 보안 헤더는 nginx 와 같은 파일에서 읽는다(security-headers.conf 가 원본) — 둘이 따로 놀면
# 도커 배포와 이 맥(ngrok 이 외부에 여는 것)의 방어가 달라진다.
_HEADER_LINE = re.compile(r'^\s*add_header\s+([A-Za-z-]+)\s+"([^"]*)"\s+always;\s*$')


def _security_headers() -> list[tuple[str, str]]:
    out = []
    for line in (ROOT / "security-headers.conf").read_text(encoding="utf-8").splitlines():
        m = _HEADER_LINE.match(line)
        if m:
            out.append((m.group(1), m.group(2)))
    if not out:
        raise SystemExit("[viewer] security-headers.conf 에서 헤더를 하나도 못 읽었다 — 보안 헤더 없이 뜨지 않는다")
    return out


SECURITY_HEADERS = _security_headers()
# 뷰어 API 중 밖에 열 이유가 없는 것 — FastAPI 의 자동 문서(엔드포인트 목록). 화면이 쓰는
# /api/docs/<경로>(엔진 문서)는 막지 않는다. 정확히 이 주소만 막는다.
# /api/jobs/all(공고 전량 ~137MB, 캐시 없음)은 같은 머신의 admin·agent-mcp 가 127.0.0.1:8771 로 직접 부른다 —
# 밖에서 부르면 backend 메모리가 터진다(AppSec SEC-09). nginx.conf 와 같은 목록.
API_BLOCKED = {"/api/docs", "/api/docs/", "/api/openapi.json", "/api/redoc", "/api/jobs/all", "/api/jobs/all/"}


# ── 호출량 제한(뷰어 API) ───────────────────────────────────────────────
# 밖(ngrok)에 열린 API 라 한 사람이 화면을 쓰는 속도보다 훨씬 빠른 호출은 막는다. 방문자마다
# 초당 RATE 건이 차오르는 양동이(최대 BURST). 화면 한 장이 API 를 몇 번 부르는 정도는 넉넉히 통과한다.
RATE = float(os.environ.get("API_RATE", "10"))
BURST = float(os.environ.get("API_BURST", "40"))
_buckets: dict[str, tuple[float, float]] = {}
_bucket_lock = threading.Lock()


# 바로 앞 홉으로 믿을 주소(쉼표 구분). 이 주소에서 온 연결만 X-Forwarded-For 를 본다 — 운영 맥은 ngrok 이
# 127.0.0.1 로 붙으므로 plist 에 VIEWER_TRUSTED_UPSTREAMS=127.0.0.1 을 둔다. 비우면(기본) 늘 연결 주소만 쓴다
# (상류를 건너뛰고 붙은 방문자가 XFF 로 키를 바꾸지 못하게, 펜테스트 P1-P4).
TRUSTED_UPSTREAMS = {x.strip() for x in os.environ.get("VIEWER_TRUSTED_UPSTREAMS", "").split(",") if x.strip()}
# backend(features/account)와 나눠 갖는 비밀 — 있으면 X-Proxy-Secret 으로 붙인다(AUTH_PROXY_SECRET 과 같은 값).
PROXY_SECRET = os.environ.get("AUTH_PROXY_SECRET", "").strip()


def _client_key(handler) -> str:
    """방문자 구분 키. 기본은 연결 주소(소켓 peer). 신뢰 상류(TRUSTED_UPSTREAMS)에서 온 연결일 때만
    X-Forwarded-For 의 **마지막** 값 — 그 상류가 덧붙인 진짜 IP — 을 쓴다(앞쪽은 방문자가 적을 수 있다)."""
    peer = handler.client_address[0]
    if peer in TRUSTED_UPSTREAMS:
        xff = handler.headers.get("X-Forwarded-For", "")
        last = xff.split(",")[-1].strip()[:64] if xff else ""
        if last and re.fullmatch(r"[0-9A-Fa-f:.]+", last):
            return last
    return peer


def _allow(key: str) -> bool:
    now = time.monotonic()
    with _bucket_lock:
        tokens, last = _buckets.get(key, (BURST, now))
        tokens = min(BURST, tokens + (now - last) * RATE)
        ok = tokens >= 1
        _buckets[key] = (tokens - 1 if ok else tokens, now)
        if len(_buckets) > 10000:                    # 오래 안 온 방문자는 잊는다
            for k, (_, t) in list(_buckets.items()):
                if now - t > 300:
                    del _buckets[k]
    return ok


# ── 회원 API 프록시(/api/account/) ─────────────────────────────────────
ACCOUNT_PREFIX = "/api/account/"
ACCOUNT_MAX_BODY = 64 * 1024
# 넘기는 요청 헤더 — 이 밖의 것(특히 방문자가 보낸 X-Real-IP·X-Forwarded-*)은 버린다.
ACCOUNT_REQ_HEADERS = ("Cookie", "Content-Type", "Origin", "Sec-Fetch-Site", "User-Agent")
# 돌려주는 응답 헤더 — Set-Cookie 는 여러 줄 모두.
ACCOUNT_RESP_HEADERS = ("Set-Cookie", "Location", "Cache-Control", "Clear-Site-Data", "Referrer-Policy",
                        "Content-Type", "Pragma", "Retry-After")
_API = urllib.parse.urlsplit(SEARCH_API)


def _is_account(path: str) -> bool:
    return path.split("?", 1)[0].startswith(ACCOUNT_PREFIX)


class Handler(http.server.SimpleHTTPRequestHandler):
    # 응답에 서버 종류·파이썬 버전을 싣지 않는다(기본은 'SimpleHTTP/0.6 Python/3.x')
    server_version = "jd-viewer"
    sys_version = ""

    def do_GET(self) -> None:  # noqa: N802 (BaseHTTPRequestHandler 규약)
        if self.path.startswith("/api/"):
            if self.path.split("?", 1)[0] in API_BLOCKED:
                self.send_error(404)
                return
            if not _allow(_client_key(self)):
                self._too_many()
                return
            if _is_account(self.path):
                self._proxy_account()
                return
            self._proxy_search()
            return
        super().do_GET()

    def _too_many(self) -> None:
        body = b'{"error":"too many requests"}'
        self.send_response(429)
        self.send_header("Retry-After", "2")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _write_method(self) -> None:
        """POST·PUT·PATCH·DELETE 는 회원 API 만 받는다(그 밖은 405)."""
        if not _is_account(self.path):
            self.send_error(405)
            return
        if not _allow(_client_key(self)):
            self._too_many()
            return
        self._proxy_account()

    do_POST = do_PUT = do_PATCH = do_DELETE = _write_method  # noqa: N815

    def _proxy_account(self) -> None:
        """회원 API 를 그대로 넘긴다 — 쿠키·본문·303 리다이렉트(OAuth 콜백)를 지킨다.

        http.client 를 쓴다: urllib 는 리다이렉트를 따라가 콜백의 303 과 Set-Cookie 를 삼킨다.
        X-Real-IP 는 우리가 정한 값(_client_key)만 보낸다 — 방문자가 보낸 것은 버린다.
        """
        if re.search(r"[\x00-\x20\x7f]", self.path) or len(self.path) > 2048:
            self.send_error(400)
            return
        if self.headers.get("Transfer-Encoding"):
            self.send_error(411)            # 길이를 모르는 본문은 받지 않는다(요청 분할 방지)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.send_error(400)
            return
        if length < 0 or length > ACCOUNT_MAX_BODY:
            self.send_error(413)
            return
        body = self.rfile.read(length) if length else None
        headers = {h: self.headers[h] for h in ACCOUNT_REQ_HEADERS if self.headers.get(h)}
        headers["X-Real-IP"] = _client_key(self)          # 덧붙이지 않고 새로 정한다
        if PROXY_SECRET:
            headers["X-Proxy-Secret"] = PROXY_SECRET
        if body is not None:
            headers["Content-Length"] = str(len(body))
        conn = http.client.HTTPConnection(_API.hostname, _API.port or 80, timeout=SEARCH_TIMEOUT)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            r = conn.getresponse()
            data = r.read(2 * 1024 * 1024)
            status, out = r.status, [(k, v) for k in ACCOUNT_RESP_HEADERS for v in (r.msg.get_all(k) or [])]
        except Exception:
            status, data = 502, b'{"error":"account api unavailable"}'
            out = [("Content-Type", "application/json; charset=utf-8"), ("Cache-Control", "no-store")]
        finally:
            conn.close()
        self.send_response(status)
        self._proxied = {k.lower() for k, _ in out}
        for k, v in out:
            if re.search(r"[\r\n]", v):  # 응답 헤더 주입 방지(backend 가 그럴 일은 없지만)
                continue
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self) -> None:  # noqa: N802
        if self.path.startswith("/api/"):
            self.send_error(405)
            return
        super().do_HEAD()

    def list_directory(self, path):  # 폴더 목록은 절대 내보내지 않는다
        self.send_error(404)
        return None

    def _proxy_search(self) -> None:
        """검색 서버로 그대로 넘긴다.

        검색 서버가 없으면(미설치·정지) 502 를 돌려준다. 뷰어는 /api/health 실패를
        보고 의미 검색 UI 자체를 감추므로, 나머지 화면은 그대로 동작한다.
        """
        # 경로는 /api/ 로 시작하는 것만 여기 오고, 붙일 곳(SEARCH_API)은 고정이다 — 요청이 다른 호스트로
        # 새 나갈 수 없다. 제어 문자·공백이 든 주소는 넘기지 않는다(헤더 주입·요청 분할 방지).
        if re.search(r"[\x00-\x20\x7f]", self.path) or len(self.path) > 2048:
            self.send_error(400)
            return
        try:
            with urllib.request.urlopen(SEARCH_API + self.path, timeout=SEARCH_TIMEOUT) as r:
                body, status, ctype = r.read(), r.status, r.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as e:
            body, status, ctype = e.read(), e.code, "application/json; charset=utf-8"
        except Exception:
            body, status, ctype = b'{"error":"search unavailable"}', 502, "application/json; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def translate_path(self, path: str) -> str:
        # 퍼센트 인코딩을 먼저 푼다 — 회사 이름처럼 한글이 든 경로가 실제 파일명과
        # 맞아야 프리렌더된 HTML 이 잡힌다(nginx 도 같은 순서로 처리한다).
        rel = urllib.parse.unquote(path.split("?", 1)[0].split("#", 1)[0]).lstrip("/")
        if not rel:
            rel = "index.html"
        rel = os.path.normpath(rel).lstrip("/.")  # 경로 탈출 방지
        # 점으로 시작하는 이름(.env·.git 따위)은 어디에 있든 내주지 않는다
        if any(part.startswith(".") for part in rel.split(os.sep)):
            return str(DIST / ".__denied__")
        # 데이터 JSON 은 live public 우선
        pub = PUBLIC / rel
        if rel.endswith(".json") and pub.is_file():
            return str(pub)
        dist = DIST / rel
        if dist.is_file():
            return str(dist)
        # 프리렌더된 주소(dist/jobs/<id>/index.html). 디렉터리로 두면 기본 핸들러가
        # 끝에 슬래시를 붙이라고 301 을 내므로, 여기서 바로 파일을 가리킨다.
        if (dist / "index.html").is_file():
            return str(dist / "index.html")
        if pub.is_file():  # favicon 등 기타 public 자산
            return str(pub)
        # 확장자가 있는 요청은 진짜 없는 파일이다(404). 그 외는 라우터가 처리할
        # 앱 경로로 보고 셸을 돌려준다 — 새로고침·딥링크가 404 로 죽지 않게.
        if "." in os.path.basename(rel):
            return str(DIST / rel)
        return str(DIST / "index.html")

    def end_headers(self) -> None:
        proxied, self._proxied = getattr(self, "_proxied", set()), set()
        for name, value in SECURITY_HEADERS:
            if name.lower() not in proxied:      # 회원 API 가 정한 값(예: 콜백 Referrer-Policy: no-referrer)이 이긴다
                self.send_header(name, value)
        path = self.path.split("?", 1)[0]
        if _is_account(path):                    # 캐시 정책은 backend 가 정한다(no-store)
            super().end_headers()
            return
        # 데이터와 HTML 은 캐시하지 않는다. 해시가 박힌 /assets/ 만 오래 캐시해도 안전하다
        # (프리렌더된 HTML 을 브라우저가 오래 들고 있으면 공고가 갱신돼도 옛 내용이 보인다).
        if path.endswith(".json") or path.endswith(".html") or not os.path.splitext(path)[1]:
            self.send_header("Cache-Control", "no-cache, must-revalidate")
        elif path.startswith("/assets/"):
            self.send_header("Cache-Control", "public, max-age=2592000, immutable")
        elif path.startswith("/logos/"):
            # 수집기가 둔 로고(public/logos). 이름이 원본 주소 해시라 그림이 바뀌면 이름도 바뀐다
            self.send_header("Cache-Control", "public, max-age=604800")
        super().end_headers()

    def log_message(self, *args) -> None:  # 조용히 — OAuth 콜백의 code·state 가 로그에 남을 일이 없다
        pass


if __name__ == "__main__":
    os.chdir(DIST)
    httpd = http.server.ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[viewer] serving {DIST} (+live {PUBLIC}/*.json) on {HOST}:{PORT}")
    httpd.serve_forever()
