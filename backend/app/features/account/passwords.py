"""비밀번호 규칙(spec_v1 §2.1, NIST 800-63B-4 §3.1.1.2, ASVS 6.2.x).

- NFKC 뒤 8~128 코드포인트, UTF-8 512바이트 이하. 조합 규칙·주기 변경 없음. 자르거나 strip 하지 않는다.
  최소 길이는 처음에 NIST 800-63B-4 의 '비밀번호만 쓸 때 15자'를 따랐는데, 가입이 너무 번거롭다는 사용자 판단으로
  8자로 낮췄다(2026-11-29). 대신 아래 차단(흔한·유출·반복·연속)은 그대로 둔다 — 짧은 약한 비밀번호는 여기서 걸린다.
- 막는 것(가입·변경·설정 때만): 흔한 비밀번호(전체 일치) · 이메일/앞부분/이름/jobseeker 포함 ·
  같은 글자 반복·단순 연속·짧은 마디 반복 · 유출 비밀번호(HIBP k-익명 범위 조회, 실패하면 통과).
- 오류 문구는 하나다(어느 규칙에 걸렸는지 알려 주지 않는다).
"""
from __future__ import annotations

import hashlib
import unicodedata
import urllib.request
from functools import lru_cache
from pathlib import Path

from app.core import config

MESSAGE = "더 길거나 덜 흔한 비밀번호를 써 주세요. 문장으로 만들면 쉬워요."
MIN_LEN, MAX_LEN, MAX_BYTES = 8, 128, 512
_LIST = Path(__file__).with_name("data") / "common_passwords.txt"
HIBP_URL = "https://api.pwnedpasswords.com/range/"


@lru_cache(maxsize=1)
def _common() -> frozenset[str]:
    lines = _LIST.read_text(encoding="utf-8").splitlines()
    return frozenset(x.strip().lower() for x in lines if x.strip() and not x.startswith("#"))


def _monotone(s: str) -> bool:
    """단순 연속(abcdef…, 987654…, 숫자는 9→0 으로 넘어가도 연속)."""
    if len(s) < 2:
        return False
    if s.isdigit():
        steps = {(int(b) - int(a)) % 10 for a, b in zip(s, s[1:])}
        return steps in ({1}, {9})
    steps = {ord(b) - ord(a) for a, b in zip(s, s[1:])}
    return steps in ({1}, {-1})


def _repeats(s: str) -> bool:
    """같은 글자만, 또는 4글자 이하 마디의 되풀이(abab…, 123123…)."""
    for unit in range(1, 5):
        if len(s) % unit == 0 and s[:unit] * (len(s) // unit) == s:
            return True
    return False


def _hibp_fetch(prefix: str) -> str:
    """범위 조회 — SHA1 앞 5글자만 보낸다. 테스트는 이 함수를 바꿔 끼운다(실제로 부르지 않는다)."""
    req = urllib.request.Request(HIBP_URL + prefix, headers={"Add-Padding": "true", "User-Agent": "jobseeker-account"})
    with urllib.request.urlopen(req, timeout=2) as r:              # noqa: S310 — 고정 URL
        return r.read(2 * 1024 * 1024).decode("utf-8", "replace")


def pwned(password: str) -> bool | None:
    """유출 목록에 있으면 True, 없으면 False, 조회 실패면 None(fail-open — 부른 쪽이 이벤트를 남긴다)."""
    sha = hashlib.sha1(unicodedata.normalize("NFKC", password).encode("utf-8")).hexdigest().upper()  # noqa: S324 — HIBP 규약
    try:
        body = _hibp_fetch(sha[:5])
    except Exception:                                               # noqa: BLE001
        return None
    for line in body.splitlines():
        suffix, _, count = line.strip().partition(":")
        if suffix.upper() == sha[5:] and count.strip() not in ("", "0"):   # 0 은 패딩 줄
            return True
    return False


def problem(password: str, *, email: str | None = None, name: str | None = None) -> bool:
    """규칙(HIBP 제외)에 걸리면 True."""
    pw = unicodedata.normalize("NFKC", password)
    if not (MIN_LEN <= len(pw) <= MAX_LEN) or len(pw.encode("utf-8")) > MAX_BYTES:
        return True
    low = pw.lower()
    if low in _common():
        return True
    words = ["jobseeker"]
    if email:
        e = email.strip().lower()
        words.append(e)
        local = e.split("@", 1)[0]
        if len(local) >= 4:
            words.append(local)
    if name:
        n = unicodedata.normalize("NFKC", name).strip().lower()
        # 한두 글자 이름(예: '김')까지 막으면 거의 모든 비밀번호가 걸린다 — 3글자 이상일 때만.
        if len(n) >= 3:
            words.append(n)
            words.append(n.replace(" ", ""))
    if any(w and w in low for w in words):
        return True
    return _repeats(low) or _monotone(low)


def check(password: str, *, email: str | None = None, name: str | None = None) -> tuple[bool, bool]:
    """(받아 주나, HIBP 조회가 실패했나). 규칙 → HIBP(AUTH_HIBP=1 일 때) 순서."""
    if problem(password, email=email, name=name):
        return False, False
    if not config.settings.auth_hibp:
        return True, False
    hit = pwned(password)
    if hit is None:
        return True, True
    return not hit, False
