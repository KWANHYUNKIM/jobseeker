"""환경변수 읽기 — 백엔드 설정의 단일 소스.

값은 프로세스가 뜰 때 한 번 읽는다. launchd(맥)·셸·테스트가 같은 이름을 쓴다 —
`.env.example` 에 전부 적어 둔다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_DSN = "postgresql://jobseeker:jobseeker@127.0.0.1:5433/jobseeker"


def _float(name: str, default: str) -> float:
    return float(os.environ.get(name, default))


def _int(name: str, default: str) -> int:
    return int(os.environ.get(name, default))


def _str(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


def _csv(name: str, default: str = "") -> tuple[str, ...]:
    return tuple(x.strip() for x in os.environ.get(name, default).split(",") if x.strip())


@dataclass(frozen=True)
class Settings:
    # 정본 DB. 크롤 파이프라인(catch_capture)과 같은 DB 를 같은 이름으로 가리킨다.
    dsn: str = field(default_factory=lambda: os.environ.get("JOBSEEKER_DSN", DEFAULT_DSN))

    # SEARCH_HOST — setup-dashboards.sh 가 plist 에 이 이름으로 0.0.0.0 을 넣는다. 안 보면
    # launchd 로 뜬 서버가 loopback 에만 붙어 뷰어 nginx 컨테이너(host.docker.internal)가
    # 프록시하는 /api/ 가 전부 502 가 된다.
    host: str = field(default_factory=lambda: os.environ.get("SEARCH_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int("API_PORT", "8771"))
    workers: int = field(default_factory=lambda: _int("API_WORKERS", "1"))

    # 같은 질의를 잠깐 들고 있는 시간(초). 0 이면 끈다(테스트).
    cache_ttl: float = field(default_factory=lambda: _float("API_CACHE_TTL", "60"))

    # 질의 임베딩 — 파이프라인이 공고를 임베딩한 것과 같은 모델·차원이어야 한다.
    ollama_url: str = field(default_factory=lambda: os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    embed_model: str = field(default_factory=lambda: os.environ.get("SEMANTIC_EMBED_MODEL", "bge-m3"))
    embed_dim: int = field(default_factory=lambda: _int("SEMANTIC_EMBED_DIM", "1024"))
    embed_timeout: float = field(default_factory=lambda: _float("API_EMBED_TIMEOUT", "20"))

    # 커리어 후기 원문(career_post.body)을 읽는 열쇠. 남의 글이라 공개 API 로는 본문을 내주지 않는다 —
    # 요청의 X-Careers-Key 가 이 값과 같을 때만 준다. 비어 있으면 본문은 늘 잠겨 있다.
    careers_key: str = field(default_factory=lambda: os.environ.get("CAREERS_KEY", ""))

    # 공공데이터포털 서비스키(디코딩된 값) — 채용 지도 생활 정보(features/living: 상가정보·실거래가). 비우면 /api/living 이 503.
    data_go_kr_key: str = field(default_factory=lambda: _str("DATA_GO_KR_KEY"))
    # 브이월드(국토교통부 공간정보) 인증키 — 단지 3D 의 동 외곽선(도로명주소 건물 도형). 비우면 동 배치를 추정한다.
    # 키는 등록한 도메인(localhost 등)을 domain 인자로 같이 보내야 열린다.
    vworld_key: str = field(default_factory=lambda: _str("VWORLD_KEY"))
    vworld_domain: str = field(default_factory=lambda: _str("VWORLD_DOMAIN") or "localhost")
    # 카카오 REST API 키 — 채용 지도 근무지 보강(geo.addr_llm)의 로컬 키워드 검색. 앱에서 '카카오맵' 사용 설정을 켜야 열린다.
    # 비우면 그 단계를 건너뛴다(crawl 쪽 careers.blogs 도 같은 이름을 쓴다).
    kakao_rest_key: str = field(default_factory=lambda: _str("KAKAO_REST_KEY"))

    # ── 회원 로그인·세션(features/account, AppSec spec_v1 §7.1) ─────────────────
    # 공개 주소 — 콜백 주소·Origin 검사·리다이렉트의 기준. 요청의 Host·X-Forwarded-* 로 정하지 않는다.
    auth_public_origin: str = field(
        default_factory=lambda: _str("AUTH_PUBLIC_ORIGIN", "http://localhost:5173").rstrip("/"))
    auth_extra_origins: tuple[str, ...] = field(default_factory=lambda: _csv("AUTH_EXTRA_ORIGINS"))
    # 비우면 공개 주소가 https 일 때 켠다(cookie_secure 참고).
    auth_cookie_secure_raw: str = field(default_factory=lambda: _str("AUTH_COOKIE_SECURE"))
    # 이 주소에서 온 연결만 X-Real-IP 를 믿는다. 기본은 vite·serve_viewer 가 실제로 붙는 127.0.0.1 하나뿐
    # (::1 은 쓰는 곳이 없어 뺐다). nginx 컨테이너가 붙는 주소는 운영에서 더한다.
    # 루프백을 믿는다는 건 그 호스트의 모든 프로세스를 믿는다는 뜻이다 — 운영 8771 은 nginx·serve_viewer 말고는
    # 닿지 않게 둔다(펜테스트 P1-P2). 더 막으려면 AUTH_PROXY_SECRET 을 둔다.
    auth_trusted_proxies: tuple[str, ...] = field(
        default_factory=lambda: _csv("AUTH_TRUSTED_PROXIES", "127.0.0.1"))
    # 비어 있지 않으면 신뢰 프록시라도 X-Proxy-Secret 헤더가 이 값과 같을 때만 X-Real-IP 를 믿는다
    # (serve_viewer·vite 는 같은 이름의 환경변수를 읽어 붙인다). 루프백에서 8771 에 바로 붙어 IP 를 꾸미는 것을 막는다.
    auth_proxy_secret: str = field(default_factory=lambda: _str("AUTH_PROXY_SECRET"))
    auth_session_absolute_days: int = field(default_factory=lambda: _int("AUTH_SESSION_ABSOLUTE_DAYS", "30"))
    auth_session_idle_days: int = field(default_factory=lambda: _int("AUTH_SESSION_IDLE_DAYS", "7"))
    auth_reauth_minutes: int = field(default_factory=lambda: _int("AUTH_REAUTH_MINUTES", "10"))
    auth_hibp: bool = field(default_factory=lambda: _flag("AUTH_HIBP", "1"))
    auth_consent_version: str = field(default_factory=lambda: _str("AUTH_CONSENT_VERSION", "2026-11-27"))
    # 간편로그인. CLIENT_ID 나 SECRET 이 비면 그 제공자는 꺼진다(버튼도 숨는다).
    auth_kakao_client_id: str = field(default_factory=lambda: _str("AUTH_KAKAO_CLIENT_ID"))
    auth_kakao_client_secret: str = field(default_factory=lambda: _str("AUTH_KAKAO_CLIENT_SECRET"))
    auth_kakao_admin_key: str = field(default_factory=lambda: _str("AUTH_KAKAO_ADMIN_KEY"))
    auth_kakao_scopes: str = field(default_factory=lambda: _str("AUTH_KAKAO_SCOPES", "openid,profile_nickname"))
    auth_kakao_pkce: bool = field(default_factory=lambda: _flag("AUTH_KAKAO_PKCE", "1"))
    # 쇼핑 검색 API 의 NAVER_CLIENT_ID 와 다른 칸이다 — 섞지 않는다.
    auth_naver_client_id: str = field(default_factory=lambda: _str("AUTH_NAVER_CLIENT_ID"))
    auth_naver_client_secret: str = field(default_factory=lambda: _str("AUTH_NAVER_CLIENT_SECRET"))
    auth_naver_oidc: bool = field(default_factory=lambda: _flag("AUTH_NAVER_OIDC", "1"))
    auth_google_client_id: str = field(default_factory=lambda: _str("AUTH_GOOGLE_CLIENT_ID"))
    auth_google_client_secret: str = field(default_factory=lambda: _str("AUTH_GOOGLE_CLIENT_SECRET"))

    # ── 내 이력서·AI 점검(features/resume_review, 026) ─────────────────────────
    # off(기본) 면 점검 요청이 503 not_ready. ollama 말고 다른 값은 구현돼 있지 않다(바깥 모델 없음).
    review_provider: str = field(default_factory=lambda: _str("REVIEW_PROVIDER", "off").lower())
    # 이 기능을 쓸 수 있는 app_user.id 목록. **비어 있으면 모두에게 꺼짐**(새 경로 전부 404). 와일드카드 없음.
    review_allowed_user_ids: tuple[str, ...] = field(default_factory=lambda: _csv("REVIEW_ALLOWED_USER_IDS"))
    # 지표에서 빼는 운영·테스트 계정.
    review_internal_user_ids: tuple[str, ...] = field(default_factory=lambda: _csv("REVIEW_INTERNAL_USER_IDS"))
    # 본문 해시(HMAC-SHA256)의 키 — 환경변수로만, 32바이트 이상. 저장소·var/ 에 두지 않는다.
    review_hmac_key: str = field(default_factory=lambda: _str("REVIEW_HMAC_KEY"))
    review_model: str = field(default_factory=lambda: _str("REVIEW_MODEL", "qwen3:14b"))
    # full = 고쳐 쓴 문장까지 / narrowed = 코드 점검 + 질문만(정답셋 관문을 못 넘으면 이쪽).
    review_mode: str = field(default_factory=lambda: _str("REVIEW_MODE", "narrowed").lower())
    review_timeout_s: int = field(default_factory=lambda: _int("REVIEW_TIMEOUT_S", "600"))        # 점검 한 건 전체
    review_call_timeout_s: int = field(default_factory=lambda: _int("REVIEW_CALL_TIMEOUT_S", "150"))
    review_lease_s: int = field(default_factory=lambda: _int("REVIEW_LEASE_S", "660"))
    review_max_attempts: int = field(default_factory=lambda: _int("REVIEW_MAX_ATTEMPTS", "2"))
    review_daily_limit: int = field(default_factory=lambda: _int("REVIEW_DAILY_LIMIT", "3"))      # 24시간에
    review_body_max: int = field(default_factory=lambda: _int("REVIEW_BODY_MAX", "20000"))        # 다섯 칸의 합
    review_body_min: int = field(default_factory=lambda: _int("REVIEW_BODY_MIN", "300"))          # 점검 최소
    review_contact_max: int = field(default_factory=lambda: _int("REVIEW_CONTACT_MAX", "1000"))
    review_versions_max: int = field(default_factory=lambda: _int("REVIEW_VERSIONS_MAX", "20"))   # 이력서 하나에
    review_items_max: int = field(default_factory=lambda: _int("REVIEW_ITEMS_MAX", "12"))         # 보여 줄 지적
    review_chunk_chars: int = field(default_factory=lambda: _int("REVIEW_CHUNK_CHARS", "3000"))
    review_max_calls: int = field(default_factory=lambda: _int("REVIEW_MAX_CALLS", "8"))
    review_num_ctx: int = field(default_factory=lambda: _int("REVIEW_NUM_CTX", "8192"))
    review_num_predict: int = field(default_factory=lambda: _int("REVIEW_NUM_PREDICT", "1500"))

    @property
    def review_allowed_ids(self) -> frozenset[int]:
        return frozenset(int(x) for x in self.review_allowed_user_ids if x.isdigit())

    @property
    def review_key_ok(self) -> bool:
        return len(self.review_hmac_key.encode("utf-8")) >= 32

    @property
    def auth_cookie_secure(self) -> bool:
        raw = self.auth_cookie_secure_raw.lower()
        if raw:
            return raw in ("1", "true", "yes", "on")
        return self.auth_public_origin.lower().startswith("https://")


settings = Settings()
