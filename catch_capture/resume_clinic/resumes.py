"""공개 이력서 모으기 — 고쳐 쓰기 예시 문장(backend `resume_review.exemplars`, 040)의 재료.

    python -m resume_clinic.resumes            # SOURCES 를 받아 모음 폴더에 .md 로 둔다(이미 둔 것은 건너뜀)
    python -m resume_clinic.resumes --discover # 직군마다 GitHub 코드 검색(공식 API)으로 이력서 파일을 더 찾아 둔다
    python -m resume_clinic.resumes --list     # 칸(직군 × 경력)별 수 — 비어 있는 칸을 본다

받는 것: 주인이 스스로 공개했거나(GitHub·개인 웹), 주인의 동의를 받아 배포를 밝힌 것(F-Lab 수료생 이력서)만.
- GitHub 은 robots 가 크롤링 대신 API 를 쓰라고 한다 — 저장소 파일은 공식 REST API 로 받는다(GITHUB_TOKEN 이 있으면 쓴다).
- 다른 사이트는 robots 를 읽고 막힌 주소는 받지 않는다. 요청 사이 3~6초. 노션처럼 스크립트로 그리는 쪽은 받지 않는다.
- 글은 모음 폴더(backend/var, 커밋 안 함)에만 둔다. 사이트에 다시 싣지 않는다. 문장은 backend 가 나눠 이름·연락처가
  든 문장을 버리고 넣는다. 첫 줄에 출처 주소를 남긴다 — 지울 요청이 오면 그 주소로 찾는다.
- 하위 폴더 이름이 직군이다. '/' 는 폴더 이름에 못 쓰니 '_' 로 둔다(AI_ML → backend 가 'AI/ML' 로 읽는다).
"""
from __future__ import annotations

import argparse
import base64
import collections
import io
import json
import os
import random
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

from . import store

INBOX = Path(__file__).resolve().parents[2] / "backend" / "var" / "resume_review" / "exemplar_inbox"
UA = "jobseeker-resume-exemplars/1.0 (+https://github.com/KWANHYUNKIM/jobseeker)"
LEVELS = ("신입", "주니어", "시니어")

# (주소, 직군, 경력, 어디서 알았나). 직군은 resume_clinic.store.GROUPS 와 같은 이름.
SOURCES: list[tuple[str, str, str, str]] = [
    # F-Lab 수료생 — 수료생 동의를 얻어 '이력서 쓰는 감을 잡는 용도'로 배포(README)
    ("https://github.com/f-lab-edu/graduate-resume/blob/main/1_F-Lab_수료생_카카오합격자_이력서.pdf", "백엔드", "주니어", "f-lab"),
    ("https://github.com/f-lab-edu/graduate-resume/blob/main/2. 무신사 백엔드 합격자 이력서 - F-Lab.pdf", "백엔드", "주니어", "f-lab"),
    ("https://github.com/f-lab-edu/graduate-resume/blob/main/3.식스샵 백엔드 합격자 이력서 - F-Lab.pdf", "백엔드", "주니어", "f-lab"),
    ("https://github.com/f-lab-edu/graduate-resume/blob/main/4.네이버 백엔드 합격자 이력서 - F-Lab.pdf", "백엔드", "주니어", "f-lab"),
    # codingmonster-tv/Awesome_Resume_Portfolio '참고할만한 이력서 예시들'
    ("https://promm.dev/about/", "프론트엔드", "주니어", "codingmonster"),
    ("https://github.com/samchon/resume", "백엔드", "시니어", "codingmonster"),
    ("https://github.com/ltnscp9028/Awesome_Resume_Portfolio/files/8951089/y0on2q_resume_rc3_mark.pdf", "백엔드", "주니어", "codingmonster"),
    ("https://writtic.me", "AI/ML", "시니어", "codingmonster"),
    ("https://github.com/codingmonster-tv/Awesome_Resume_Portfolio/files/8949609/Cholmin.Kang_CV_Final.pdf", "AI/ML", "시니어", "codingmonster"),
    ("https://github.com/codingmonster-tv/Awesome_Resume_Portfolio/files/8950899/Resume-Jinwoo-2022.mid_Descrete.pdf", "펌웨어/임베디드", "주니어", "codingmonster"),
    ("https://refresh.cv/jh.ham", "백엔드", "시니어", "codingmonster"),
    # 9j/awesome-korean-resume 목록
    ("https://jojoldu.github.io/", "백엔드", "시니어", "awesome-korean-resume"),
    ("https://leejaedus.github.io/resume/", "백엔드", "시니어", "awesome-korean-resume"),
    ("https://hyunseob.github.io/resume/", "프론트엔드", "시니어", "awesome-korean-resume"),
    ("https://github.com/JSpiner/RESUME", "모바일", "주니어", "awesome-korean-resume"),
    # 한림대 GitHub 이력서 콘테스트 수상자(학생, 본인이 GitHub 에 공개해 등록)
    ("https://github.com/DONGYYYYY/Resume", "풀스택", "신입", "hallym-contest"),
    ("https://github.com/soc06212/Resume", "백엔드", "신입", "hallym-contest"),
    ("https://github.com/SUWANKIM/KIMSUWAN/blob/master/index.md", "백엔드", "신입", "hallym-contest"),
]

FOUND = store.DIR / "resume_sources.json"                   # 찾기로 더한 출처
# 직군 → GitHub 코드 검색 낱말. 이력서 파일(resume.md·RESUME.md·이력서.md)을 직접 찾는다 — 저장소 검색은 한국어 README 와
# 이름 조건을 함께 못 걸어 0건이거나 강의 저장소만 나왔다(12-17). 코드 검색은 로그인 토큰(GITHUB_TOKEN)이 있어야 한다.
SEARCH = {"AI/ML": ["머신러닝", "딥러닝", "PyTorch"], "백엔드": ["Spring", "백엔드"], "프론트엔드": ["React", "프론트엔드"],
          "DevOps/인프라": ["Kubernetes", "Terraform", "DevOps", "SRE", "AWS 인프라"], "데이터": ["Spark", "데이터 엔지니어", "Airflow"],
          "모바일": ["Android", "iOS", "Flutter"], "펌웨어/임베디드": ["임베디드", "펌웨어", "RTOS", "STM32", "MCU"], "풀스택": ["풀스택"],
          "보안": ["보안", "취약점", "모의해킹"], "QA": ["QA", "테스트 자동화", "Selenium", "Cypress", "품질"],
          "게임": ["Unity", "Unreal", "게임 클라이언트", "게임 서버", "언리얼"]}
# 이력서 파일 이름이 resume.md 가 아닌 경우가 많다(빈 칸 QA·게임·임베디드, 12-17) — README·portfolio 중 '이력서' 가 든 것도 본다.
FILES = ("경력 filename:resume.md", "경력 filename:이력서.md", "이력서 경력 filename:README.md", "경력 filename:portfolio.md")
# 경력이 없는 학생은 '경력'을 쓰지 않기도 한다. 일반 기술어보다 먼저 찾아 다른 직군에 선점되지 않게 한다.
TARGETS = {
    "데이터": ("데이터 엔지니어", "데이터 플랫폼", "Data Engineer", "데이터엔지니어", "데이터 분석가"),
    "펌웨어/임베디드": ("임베디드", "펌웨어", "STM32", "FreeRTOS"),
    "풀스택": ("풀스택", "풀 스택", "Full Stack", "Fullstack", "Full-Stack", "풀스텍"),
    "게임": ("게임 프로그래머", "게임 클라이언트", "게임 개발자", "언리얼"),
}


def queries():
    seen = set()
    for group, words in TARGETS.items():
        junior = group in ("펌웨어/임베디드", "게임")
        for word in words:
            suffixes = (("filename:resume.md", "포트폴리오 졸업 filename:README.md", "신입 filename:portfolio.md")
                        if junior else ("년차 filename:resume.md", "이력서 경력 filename:README.md",
                                        "경력 filename:cv.md", "경력 filename:resume.md", "년차 filename:README.md",
                                        "경력 filename:portfolio.md", "시니어 filename:README.md"))
            for suffix in suffixes:
                seen.add((word, suffix))
                yield group, word, suffix
    for group, words in SEARCH.items():
        for word in words:
            for suffix in FILES:
                if (word, suffix) not in seen:
                    yield group, word, suffix


# 이력서가 아닌 것 — AI 스킬·에이전트·템플릿·샘플·면접 자료·첨삭 도구 저장소
_NOT_PERSONAL = re.compile(r"future[-_ ]?cv|programming-books|/posting/|skill|agent|claude|gpt|template|sample|example|interview|템플릿|양식|샘플|예시|면접|"
                           r"commands?/|plugins?/|references?/|docs?/|seminar|til|study|bookmark", re.I)
_HANGUL = re.compile(r"[가-힣]")


def _personal_path(repo: str, path: str) -> bool:
    if _NOT_PERSONAL.search(f"{repo}/{path}"):
        return False
    if path.lower() != "readme.md":
        return Path(path).name.lower() != "readme.md"
    # 일반 프로젝트 설명·교재·채용 목록에는 남의 경력도 나온다. 프로필과 개인 이력 저장소만 본다.
    owner, name = repo.lower().split("/", 1)
    return owner == name or bool(re.search(r"portfolio|resume|github\.io|이력서|포트폴리오|^cv$|^about-", name))


def _matches(text: str, word: str, group: str) -> bool:
    """검색 API는 '데이터'와 '엔지니어'가 떨어져 있어도 돌려준다. 출처 머리줄은 빼고 판정한다."""
    if re.search(r"가상의?\s*이력서|future[-_ ]?cv|이력서:\s*\[이름\]", text[:1000], re.I):
        return False
    # 검색어 자체가 없어도 같은 직군의 다른 기술 단서(게임 프로그래머 → Unity 등)는 인정한다.
    return any(re.search(r"\s*".join(map(re.escape, term.split())), text, re.I)
               for term in (word, *SEARCH.get(group, ()), *TARGETS.get(group, ())))


def _level(text: str) -> str:
    """본문 단서로 대략: 학생·졸업 예정·신입 → 신입, 경력 N년(5 이상) → 시니어, 나머지 주니어."""
    years = [int(next(g for g in m if g)) for m in re.findall(
        r"(?<!\d)(\d{1,2})\s*년\s*(?:간|이상)?\s*(?:경력|근무|개발)|경력\s*(\d{1,2})\s*년|(?<!\d)(\d{1,2})\s*년\s*차", text)]
    if re.search(r"신입|졸업\s*예정|재학|학부생|부트캠프", text) and not years:
        return "신입"
    return "시니어" if years and max(years) >= 5 else "주니어"


def discover(per_query: int = 20) -> list[dict]:
    """직군마다 이력서 파일을 코드 검색 → 한국어로 충분히 긴 개인 이력서만(도구·템플릿·샘플 저장소는 뺀다)."""
    if not token():
        raise SystemExit("GitHub 코드 검색은 로그인 토큰이 있어야 한다 — GITHUB_TOKEN 또는 gh auth login")
    found = {f["url"]: f for f in (json.loads(FOUND.read_text("utf-8")) if FOUND.exists() else [])}
    known = {u for u, *_ in SOURCES} | set(found)
    owners = {urllib.parse.urlsplit(u).path.split("/")[1].lower() for u in known if "github.com" in u}
    for group, word, f in queries():
        term = f'"{word}"' if " " in word else word
        res = json.loads(_gh(f"search/code?q={term} {f}&per_page={per_query}"))
        time.sleep(7)                                               # 코드 검색은 분당 10번
        for it in res.get("items", []):
            repo, path = it["repository"]["full_name"], it["path"]
            owner = repo.split("/")[0].lower()
            if owner in owners or not _personal_path(repo, path):
                continue                                            # 한 사람에 한 이력서
            url = f"https://github.com/{repo}/blob/{it['repository'].get('default_branch') or 'HEAD'}/{path}"
            try:
                text = _gh(f"repos/{repo}/contents/{path}").decode("utf-8", "replace")
            except Exception:                                       # noqa: BLE001
                continue
            if len(text) < 1500 or len(_HANGUL.findall(text)) < 300 or not _matches(text, word, group):
                continue
            found[url] = {"url": url, "group": group, "level": _level(text), "origin": f"github-code:{word}"}
            owners.add(owner)
    FOUND.parent.mkdir(parents=True, exist_ok=True)
    FOUND.write_text(json.dumps(list(found.values()), ensure_ascii=False, indent=1), "utf-8")
    return list(found.values())


def all_sources() -> list[tuple[str, str, str, str]]:
    extra = json.loads(FOUND.read_text("utf-8")) if FOUND.exists() else []
    return SOURCES + [(f["url"], f["group"], f["level"], f["origin"]) for f in extra]


_GH_BLOB = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.+)$")
_GH_REPO = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/?$")
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}


class Skipped(Exception):
    """받지 않는다(robots·형식·스크립트 페이지) — 이유를 남기고 다음으로."""


def _pause() -> None:
    time.sleep(random.uniform(3, 6))


def _get(url: str, headers: dict | None = None) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(), r.headers.get("Content-Type", "")


def _allowed(url: str) -> bool:
    p = urllib.parse.urlsplit(url)
    host = f"{p.scheme}://{p.netloc}"
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser(host + "/robots.txt")
        try:
            rp.read()
        except Exception:                                           # noqa: BLE001 — robots 가 없으면 기본 허용
            rp.parse([])
        _robots[host] = rp
    return _robots[host].can_fetch(UA, url)


def token() -> str | None:
    """GITHUB_TOKEN, 없으면 이 기계의 gh 로그인 토큰(작업 스케줄러에서 돌 때). 토큰은 로그·파일에 남기지 않는다."""
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    import shutil
    import subprocess
    if shutil.which("gh"):
        got = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=False).stdout.strip()
        if got:
            os.environ["GITHUB_TOKEN"] = got
            return got
    return None


def _gh(path: str) -> bytes:
    headers = {"Accept": "application/vnd.github.raw", "X-GitHub-Api-Version": "2022-11-28"}
    if token():
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    return _get("https://api.github.com/" + urllib.parse.quote(path, safe="/?=&"), headers)[0]


def _exact_path(owner: str, repo: str, ref: str, path: str) -> str:
    """저장소에 실제로 있는 파일 이름. 맥에서 올린 한글 이름은 분해형(NFD)이라 주소에 적은 조합형과 글자가 다르다."""
    tree = json.loads(_gh(f"repos/{owner}/{repo}/git/trees/{ref}?recursive=1"))["tree"]
    want = unicodedata.normalize("NFC", path)
    return next((t["path"] for t in tree if unicodedata.normalize("NFC", t["path"]) == want), path)


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


def fetch(url: str) -> str:
    """주소 → 글. GitHub 파일·저장소는 API, PDF 는 글자만, 웹 페이지는 본문만."""
    if m := _GH_BLOB.match(url):
        o, r, ref, path = m.groups()
        data = _gh(f"repos/{o}/{r}/contents/{_exact_path(o, r, ref, path)}?ref={ref}")
        return _pdf_text(data) if path.lower().endswith(".pdf") else data.decode("utf-8", "replace")
    if m := _GH_REPO.match(url):
        return _gh(f"repos/{m.group(1)}/{m.group(2)}/readme").decode("utf-8", "replace")
    if "notion.site" in url or "notion.so" in url or "youtube.com" in url:
        raise Skipped("스크립트로 그리는 페이지·영상")
    if not _allowed(url):
        raise Skipped("robots 가 막음")
    data, ctype = _get(url)
    if url.lower().endswith(".pdf") or "pdf" in ctype:
        return _pdf_text(data)
    import trafilatura
    text = trafilatura.extract(data.decode("utf-8", "replace"), include_tables=True, favor_recall=True) or ""
    if len(text) < 200:
        raise Skipped("본문이 거의 없다(스크립트 페이지일 수 있다)")
    return text


def _slug(url: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]+", "-", urllib.parse.unquote(url.split("://", 1)[1])).strip("-")[:90]


def target(url: str, group: str) -> Path:
    return INBOX / group.replace("/", "_") / f"{_slug(url)}.md"


def _seen(path: Path) -> bool:
    """모음 폴더에 있거나 이미 읽혀 done/ 으로 옮겨졌다."""
    return path.exists() or (INBOX / "done" / path.relative_to(INBOX)).exists()


def collect() -> list[dict]:
    out = []
    for url, group, level, origin in all_sources():
        path = target(url, group)
        if _seen(path):
            continue
        try:
            text = fetch(url)
        except Skipped as e:
            out.append({"url": url, "skipped": str(e)})
            continue
        except Exception as e:                                      # noqa: BLE001 — 한 곳이 실패해도 나머지는 간다
            out.append({"url": url, "error": type(e).__name__})
            continue
        finally:
            _pause()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"<!-- source: {url} | {group} | {level} | {origin} -->\n{text}", "utf-8")
        out.append({"url": url, "chars": len(text), "file": str(path.relative_to(INBOX))})
    return out


def cells() -> dict[str, int]:
    have = collections.Counter()
    for url, group, level, origin in all_sources():
        path = target(url, group)
        if not path.exists():
            path = INBOX / "done" / path.relative_to(INBOX)
        if not path.exists():
            continue
        if origin.startswith("github-code:"):
            text = path.read_text("utf-8").partition("\n")[2]
            blob = _GH_BLOB.match(url)
            if not blob or not _personal_path(f"{blob[1]}/{blob[2]}", blob[4]):
                continue
            if not _matches(text, origin.split(":", 1)[1], group):
                continue
            level = _level(text)
        have[(group, level)] += 1
    return {f"{g} · {lv}": have[(g, lv)] for g in store.GROUPS for lv in LEVELS}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--discover", action="store_true")
    args = ap.parse_args(argv)
    if args.discover:
        print(f"찾은 출처 {len(discover())}개 → {FOUND}")
    if args.list:
        for cell, n in cells().items():
            print(f"{cell:<20} {n}")
        return 0
    for r in collect():
        print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
