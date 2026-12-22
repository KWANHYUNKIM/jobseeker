"""채용 크롤 → 데이터 갱신을 주기적으로 반복하는 자동화 데몬.

매 주기마다:
  1) crawl_all.run_foreground 로 키워드 사이트 5곳을 키워드마다 크롤하고,
     키워드 무관 소스(remote·ats)는 사이클당 1회 붙인 뒤 aggregate 까지 수행
  2) 새 screenshots/all_<keyword>_* 폴더가 생기면(= 새 데이터)
       - 통계 대시보드 data.json 재빌드 (servers.stats.server --build-only)
       - jd-viewer/public 데이터(enrich + mindmap) 갱신 (refresh-data.sh)
  3) interval 초만큼 대기 후 반복

실행 중인 dashboard(8765) / vite(5173) 서버는 갱신된 파일을 자동 반영한다.

사용법:
    python auto_crawl.py start                         # 개발자 20건, 1시간 주기
    python auto_crawl.py start 개발자 30 1800          # 키워드 30건, 30분(1800s) 주기
    python auto_crawl.py start 개발자 20 3600 --now    # 시작하자마자 1회 크롤 (기본은 한 주기 뒤)
    python auto_crawl.py once                          # 1회만 크롤+갱신+빌더 (포그라운드)
                                                       # 운영 launchd 가 쓰는 경로. loop 한 회차와 같다.
    python auto_crawl.py status
    python auto_crawl.py logs [n]
    python auto_crawl.py stop
    python auto_crawl.py prune [keep] [--dry-run]   # 오래된 스냅샷 정리 (데몬도 매 사이클 수행)
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # catch_capture 루트를 import 경로에 추가

try:
    import fcntl
except ImportError:  # Windows — 잠금은 msvcrt 로 한다(_lock_nb)
    fcntl = None  # type: ignore[assignment]
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from automation import orchestration as orch

BASE_DIR = Path(__file__).resolve().parent.parent.resolve()
ROOT_DIR = BASE_DIR.parent
SCREENSHOTS_DIR = BASE_DIR / "screenshots"
PID_FILE = BASE_DIR / "auto_crawl.pid"
LOG_FILE = BASE_DIR / "auto_crawl.log"
# 회차 잠금. launchd 는 같은 작업을 겹쳐 띄우지 않지만, 손으로 돌린 once(따라잡기 회차 등)나
# start 데몬과 launchd 회차는 서로 모른다 — 둘이 겹치면 같은 jobs.json·원장을 동시에 쓴다.
# 잠금은 프로세스가 끝나면 OS 가 푼다(죽어도 남지 않는다).
RUN_LOCK = BASE_DIR / "auto_crawl.run.lock"
REFRESH_SH = ROOT_DIR / "jd-viewer" / "bin" / "refresh-data.sh"
# 사이클당 마감 재확인 건수(원본 사이트 조회). 올리면 한 바퀴가 빨라지지만 차단 위험도 오른다.
CLOSE_CHECK_LIMIT = int(os.environ.get("CLOSE_CHECK_LIMIT", "400"))
# 크롤과 크롤 사이 대기 시간에도 마감을 계속 확인한다. 사이클당 한 번(400건)만 물으면
# 하루 5천 건 남짓이라, 마감일을 모르는 공고(ats·wanted 일부 등 7천여 건)를 매일
# 한 번씩 볼 수가 없었다. 대기 1시간을 CLOSE_CHECK_EVERY 간격으로 쪼개 조금씩 묻는다.
# 0 이면 끈다(예전처럼 사이클당 한 번만).
CLOSE_CHECK_EVERY = int(os.environ.get("CLOSE_CHECK_EVERY", "600"))
CLOSE_CHECK_BATCH = int(os.environ.get("CLOSE_CHECK_BATCH", "100"))

# 사이트 목록은 core/sites.py 하나다. KEYWORD_SITES(국내 사이트)는 키워드마다 돌고,
# AGNOSTIC_SITES(해외 원격 보드·회사 ATS)는 보드 전체를 훑으므로 키워드마다 돌 이유가
# 없다 — 기술 블로그와 같이 사이클당 1회(마지막 키워드)만 붙인다.
from core.sites import AGNOSTIC_SITES, KEYWORD_SITES  # noqa: E402

# 크롤 오케스트레이션이 함께 굴리는 부가 작업(흩어진 cron 을 여기로 통합)
RADAR_SCRIPT = ROOT_DIR / "jd-viewer" / "bin" / "build_company_tech_radar.py"
REVIEWS_LOOP_SH = ROOT_DIR / "jd-viewer" / "bin" / "reviews-loop.sh"
LEARNING_SCRIPT = ROOT_DIR / "jd-viewer" / "bin" / "build_learning.py"
REPOSTS_SCRIPT = ROOT_DIR / "jd-viewer" / "bin" / "build_reposts.py"
CAREER_MAP_SCRIPT = ROOT_DIR / "jd-viewer" / "bin" / "build_career_map.py"
BLOG_GUIDES_SCRIPT = ROOT_DIR / "jd-viewer" / "bin" / "build_blog_guides.py"
INFLEARN_SCRIPT = ROOT_DIR / "jd-viewer" / "bin" / "build_inflearn.py"
# 행동 기록 집계는 crawlers/ 가 아니라 catch_capture 패키지 안에 있다.
ENGAGEMENT_ARGS = ["-m", "pipeline.engagement_score"]
RADAR_REFINE_N = 2                     # 사이클당 레이더 점진 리파인 회사 수
LEARNING_REFRESH_SECS = 6 * 3600       # 학습영상 캐시 무시 재수집 주기(기존 learning cron 대체)
# 인프런은 강의 상세를 한 건씩 받아오느라 기술 24개에 6~8분이 든다. 강의 카탈로그는
# 공고처럼 30분마다 바뀌지 않으므로 사이클마다 돌릴 이유가 없다.
INFLEARN_REFRESH_SECS = 12 * 3600
LEARNING_STAMP = BASE_DIR / ".learning_refresh.stamp"
INFLEARN_STAMP = BASE_DIR / ".inflearn_refresh.stamp"

RADAR_JSON = ROOT_DIR / "jd-viewer" / "public" / "company_tech_radar.json"

DEFAULT_KEYWORD = "개발자"
DEFAULT_COUNT = 20
DEFAULT_INTERVAL = 3600  # 1시간

# 디스크 유지보수 — 무한 로그/스냅샷 누적으로 디스크가 꽉 차 데몬이 죽는 사고 방지.
LOG_MAX_BYTES = 20 * 1024 * 1024   # auto_crawl.log 로테이션 임계치(20MB)
SNAPSHOT_KEEP = 3                  # screenshots 타임스탬프 폴더 계열별 보관 개수
                                   # 8개일 때 통합 계열만 2.3GB(파일 25만 개)를 물고 있어
                                   # 디스크가 8GB 밑으로 떨어지고 스왑이 터졌다. 3개면 충분하다
                                   # — 스냅샷은 사이클마다 다시 만들어진다.
_TS_RE = re.compile(r"_\d{8}_\d{6}$")  # <prefix>_YYYYMMDD_HHMMSS 접미사


def _python_executable() -> str:
    for venv_py in (BASE_DIR / ".venv" / "bin" / "python", BASE_DIR / ".venv" / "Scripts" / "python.exe"):
        if venv_py.exists():
            return str(venv_py)
    return sys.executable


def _bash() -> str:
    """bash 스크립트(refresh-data.sh 등)를 돌릴 셸. Windows 의 `bash` 는 PATH 상 WSL
    (system32\\bash.exe)이 먼저 잡혀 리눅스 쪽에서 돌아 버리므로 Git Bash 를 찾아 쓴다."""
    if sys.platform != "win32":
        return "bash"
    for p in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe",
              Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Git" / "bin" / "bash.exe"):
        if p.exists():
            return str(p)
    return "bash"


def _lock_nb(fh) -> bool:
    """회차 잠금(비차단). 이미 누가 잡고 있으면 False. close_check._try_lock 과 같은 방식."""
    try:
        if fcntl is None:
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:  # BlockingIOError 포함
        return False


def _process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _read_pid() -> int | None:
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text().strip())
    except Exception:
        PID_FILE.unlink(missing_ok=True)
        return None
    if _process_alive(pid):
        return pid
    PID_FILE.unlink(missing_ok=True)
    return None


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)


def prune_snapshots(keep: int = SNAPSHOT_KEEP, dry_run: bool = False) -> list[Path]:
    """screenshots/<계열>_YYYYMMDD_HHMMSS/ 를 계열별 최신 keep 개만 남긴다.

    타임스탬프가 없는 폴더(saramin_리액트 같은 고정 누적 폴더, *_latest)는
    크롤러가 계속 덮어쓰는 현재 상태라 대상에서 제외한다.
    반환값은 삭제한(dry_run 이면 삭제 대상) 폴더 목록.
    """
    if not SCREENSHOTS_DIR.exists():
        return []
    series: dict[str, list[Path]] = {}
    for d in SCREENSHOTS_DIR.iterdir():
        if not d.is_dir():
            continue
        m = _TS_RE.search(d.name)
        if not m:
            continue
        series.setdefault(d.name[: m.start()], []).append(d)

    targets: list[Path] = []
    for dirs in series.values():
        # 이름에 박힌 타임스탬프가 곧 생성 순서다. mtime 은 복사/rsync 로 흐트러질 수 있어
        # 어느 스냅샷이 최신인지 판단하는 근거로 쓰지 않는다.
        dirs.sort(key=lambda p: p.name, reverse=True)
        targets.extend(dirs[keep:])

    if dry_run:
        return targets

    removed: list[Path] = []
    for old in targets:
        try:
            shutil.rmtree(old)
            removed.append(old)
        except OSError as e:
            log(f"[prune] {old.name} 삭제 실패: {e}")
    if removed:
        log(f"[prune] 스냅샷 {len(removed)}개 삭제 (계열별 최신 {keep}개 유지)")
    return removed


def rotate_log() -> None:
    """auto_crawl.log 가 임계치를 넘으면 최근 분량만 남기고 제자리에서 잘라낸다.

    데몬의 stdout 은 cmd_start 가 O_APPEND 로 열어 물려준 fd 다. 파일을 rename 해서
    새 파일로 미는 방식은 자식이 옛 inode 에 계속 써서 디스크가 돌아오지 않는다.
    그래서 같은 inode 를 truncate 한다. 이 함수는 데몬 자신이 사이클 사이에 부르므로
    그 시점에 동시 쓰기는 없다.
    """
    try:
        size = LOG_FILE.stat().st_size
    except OSError:
        return
    if size <= LOG_MAX_BYTES:
        return
    keep_bytes = LOG_MAX_BYTES // 4
    try:
        with open(LOG_FILE, "rb") as f:
            f.seek(-keep_bytes, os.SEEK_END)
            f.readline()  # 중간에서 잘린 첫 줄은 버린다
            tail = f.read()
        with open(LOG_FILE, "r+b") as f:
            f.write(tail)
            f.truncate()
    except OSError as e:
        log(f"[rotate] 로그 정리 실패: {e}")
        return
    log(f"[rotate] auto_crawl.log {size // (1 << 20)}MB → 최근 {len(tail) // (1 << 20)}MB 만 유지")


def _latest_all_dir(keyword: str) -> str | None:
    if not SCREENSHOTS_DIR.exists():
        return None
    matches = sorted(
        (p.name for p in SCREENSHOTS_DIR.glob(f"all_{keyword}_*")
         if p.is_dir() and not p.name.endswith("_latest")),  # all_<kw>_latest 심볼릭링크 제외
        reverse=True,
    )
    return matches[0] if matches else None


def refresh_data(keyword: str) -> None:
    """dashboard + jd-viewer 데이터를 최신 크롤 결과로 갱신."""
    py = _python_executable()

    log("[refresh] 통계 대시보드 data.json 재빌드")
    orch.refresh_started("dashboard")
    rc = subprocess.call(
        [py, "-m", "servers.stats.server", "--keyword", keyword, "--build-only"],
        cwd=str(BASE_DIR),
    )
    orch.refresh_finished("dashboard", rc == 0)
    log(f"[refresh] dashboard {'완료' if rc == 0 else f'실패(rc={rc})'}")

    log("[refresh] jd-viewer enrich + mindmap")
    orch.refresh_started("viewer")
    rc = subprocess.call([_bash(), str(REFRESH_SH)], cwd=str(ROOT_DIR))
    orch.refresh_finished("viewer", rc == 0)
    log(f"[refresh] jd-viewer {'완료' if rc == 0 else f'실패(rc={rc})'}")

    refresh_vectors()


def refresh_closures(limit: int = CLOSE_CHECK_LIMIT, name: str = "마감 재확인") -> int:
    """공고 마감 재확인 — 원본 사이트에 다시 물어 끝난 공고를 닫는다. 닫은 건수 반환.

    크롤은 "지금 올라온 공고"만 가져오지, 어제 가져온 공고가 아직 살아 있는지는 말해
    주지 않는다. 누적 폴더는 한 번 수집한 공고를 계속 들고 있으므로 확인해 주는 쪽이
    없으면 마감 공고가 영원히 모집중으로 남는다 — 특히 목록에 마감 표기가 없는 wanted.

    여기서 **등록일도 같이 받아 온다**(JSON-LD datePosted / jumpit publishedAt).
    공고가 언제 올라왔는지는 어느 크롤러도 수집하지 않던 값이고, 재확인이 두드리는
    페이지에 이미 들어 있다. 그래서 새 요청 없이 따라온다.

    회차당 상한을 두고 오래 방치된 것부터 돌아가며 확인한다. 몇 사이클에 걸쳐 전체를
    한 바퀴 돌게 되는데, 그래도 사이트마다 수천 건을 한 번에 두드리는 것보다 낫다
    (차단당하면 크롤 본체까지 같이 죽는다). 실패해도 사이클은 그대로 진행한다.
    """
    # 매 회차 다시 적재한다. 데몬은 몇 주씩 떠 있고 import 는 처음 한 번만 파일을
    # 읽는다 — 9/20 에 pull 한 판정 수정(wanted JSON-LD 마감일·등록일)이 9/17 에 뜬
    # 데몬에는 끝내 안 들어가, 원장의 등록일이 0건인 채로 6일을 돌았다.
    try:
        import importlib
        from pipeline import close_check, job_status
        importlib.reload(job_status)
        close_check = importlib.reload(close_check)
    except ImportError as e:
        log(f"[close] 모듈 적재 실패 — 건너뜀: {e}")
        return 0
    orch.builder_started(name)
    t0 = time.time()
    try:
        stats = close_check.run(limit=limit, verbose=False)
        detail = (f"확인 {stats['checked']}건 → 마감 {stats['closed']} / "
                  f"모집중 {stats['active']} / 불명 {stats['unknown']} / "
                  f"등록일 {stats.get('posted', 0)}")
        log(f"[close] {detail}")
        orch.builder_finished(name, True, time.time() - t0, detail)
        return stats["closed"]
    except Exception as e:                                          # noqa: BLE001
        log(f"[close] 실패: {e!r}")
        orch.builder_finished(name, False, time.time() - t0, repr(e))
        return 0


AUDIT_LIVE = 2   # 점검 때 사이트마다 원본에 다시 묻는 건수(모집중·마감 각각). 회차당 약 50요청


def refresh_audit(name: str = "마감·수집 점검") -> None:
    """회차 끝에 '접수마감이 제때 적히나 · 공고가 들어오나'를 센다(pipeline/close_audit.py).

    고치지 않고 세기만 한다 — 결과는 var/audit/close_audit.json 과 운영 대시보드 빌더 칸.
    FAIL(수집 0건·판정기가 답을 못 얻음)이 있으면 빌더를 실패로 남겨 눈에 띄게 한다.
    """
    orch.builder_started(name)
    t0 = time.time()
    try:
        import importlib
        from pipeline import close_audit
        close_audit = importlib.reload(close_audit)
        r = close_audit.run(live=AUDIT_LIVE)
        fails = [x for x in r["findings"] if x["level"] == "FAIL"]
        warns = [x for x in r["findings"] if x["level"] == "WARN"]
        detail = f"FAIL {len(fails)} / WARN {len(warns)}" + (
            " — " + "; ".join(f"{x['area']}/{x['site']} {x['msg']}" for x in fails[:3]) if fails else "")
        log(f"[audit] {detail}")
        orch.builder_finished(name, not fails, time.time() - t0, detail[:300])
    except Exception as e:                                          # noqa: BLE001
        log(f"[audit] 실패: {e!r}")
        orch.builder_finished(name, False, time.time() - t0, repr(e)[:300])


def refresh_vectors() -> None:
    """벡터 갱신: 변경분 임베딩(Ollama → pgvector) → 유사 공고·글 재계산(+ 뷰어용 JSON).

    정본 DB 하나로 한다. 예전에는 SQLite(semantic.db)에 먼저 임베딩하고 그걸 pgvector 로
    옮겼다 — 같은 벡터가 두 군데 있었고, 뷰어의 추천은 SQLite 판, 검색 API 는 pgvector 판을
    봐서 둘이 갈릴 수 있었다.

    임베딩은 증분이다(job_embed_pending·post_embed_pending 만). Ollama 가 꺼져 있으면
    임베딩만 건너뛰고 추천은 이미 있는 벡터로 다시 계산한다 — 추천은 부가 기능이고,
    이것 때문에 크롤 사이클이 멈추면 손해가 더 크다. DB 가 꺼져 있어도 마찬가지다.
    """
    py = _python_executable()
    for args, what, quiet in (
        (["-m", "store.vectors.embed"], "임베딩(공고·글)", False),
        # --dump: API 가 없는 배포용 similar_*.json 도 같은 표에서 쓴다.
        (["-m", "store.vectors.similar", "--dump"], "추천 재계산", True),
        # 이번 바퀴의 추천 품질을 남긴다 — 8773 추천 품질 콘솔의 '회차 추이'.
        (["-m", "store.vectors.quality", "--record"], "추천 품질 기록", True),
    ):
        t0 = time.time()
        rc = subprocess.call([py, *args], cwd=str(BASE_DIR),
                             stdout=subprocess.DEVNULL if quiet else None,
                             stderr=subprocess.DEVNULL if quiet else None)
        log(f"[vectors] {what} {'완료' if rc == 0 else f'건너뜀(rc={rc})'} ({time.time() - t0:.0f}s)")


ADDR_LEARN = 40  # 회차마다 주소 신뢰도 모델의 라벨을 늘릴 정답 회사 수


def refresh_addresses() -> None:
    """채용 지도 주소 보강(backend geo.addr_llm) — 근무지 칸이 있는 회사로 신뢰도 모델을 더 학습(--learn)한 뒤,
    아직 상세 주소 없는 회사를 RAG(같은 회사 공고)·장소 검색으로 찾는다. 근무지 칸 자체는 통합 전
    근무지 보수(crawl_all.fix_locations)가 받는다. 통합(DB 적재) 뒤에 돈다 — 새 공고의 근무지 칸이 DB 에 있어야 정답이 늘고,
    그것으로 채워진 회사는 보강 대상에서 빠진다. Ollama·DB 가 꺼져 있으면 건너뛴다(refresh_vectors 와 같은 이유).
    """
    t0 = time.time()
    rc = subprocess.call([_python_executable(), "-m", "app.features.geo.addr_llm", "--learn", str(ADDR_LEARN)],
                         cwd=str(ROOT_DIR / "backend"))
    log(f"[geo] 주소 보강·학습 {'완료' if rc == 0 else f'건너뜀(rc={rc})'} ({time.time() - t0:.0f}s)")


def refresh_docs() -> None:
    """정적 문서(빌더 산출물·역설계·브리핑·도서·하드웨어) → viewer_doc. 바뀐 것만 쓴다."""
    t0 = time.time()
    rc = subprocess.call([_python_executable(), "-m", "store.ingest.docs"], cwd=str(BASE_DIR))
    log(f"[docs] 문서 동기화 {'완료' if rc == 0 else f'건너뜀(rc={rc})'} ({time.time() - t0:.0f}s)")


def _gh_env() -> dict:
    """GITHUB_TOKEN 이 없으면 gh CLI 로 토큰을 실어 GitHub API 한도를 올린다(레이더 repo 검증)."""
    env = dict(os.environ)
    if not env.get("GITHUB_TOKEN"):
        try:
            tok = subprocess.check_output(["gh", "auth", "token"], text=True, timeout=10).strip()
            if tok:
                env["GITHUB_TOKEN"] = tok
        except Exception:
            pass
    return env


def enrich_radar() -> None:
    """기술 스택 레이더를 점진 리파인(claude CLI). 크롤 오케스트레이션의 부가 단계."""
    log(f"[radar] --refine {RADAR_REFINE_N} (claude CLI)")
    try:
        rc = subprocess.call([_python_executable(), str(RADAR_SCRIPT), "--refine", str(RADAR_REFINE_N)],
                             cwd=str(ROOT_DIR), env=_gh_env())
        log(f"[radar] {'완료' if rc == 0 else f'실패(rc={rc})'}")
    except Exception as e:
        log(f"[radar] 예외: {e!r}")


def ensure_reviews_daemon() -> None:
    """공개 면접 후기 적응형 수집 데몬이 살아있도록 보장(멱등). 죽었으면 재시작."""
    try:
        subprocess.call([_bash(), str(REVIEWS_LOOP_SH), "start"], cwd=str(ROOT_DIR))
    except Exception as e:
        log(f"[reviews] 데몬 보장 실패: {e!r}")


def maybe_refresh_learning() -> None:
    """학습 영상 캐시 무시 재수집(--refresh)을 주기적으로(기본 6h). 기존 learning cron 을 대체."""
    try:
        last = float(LEARNING_STAMP.read_text()) if LEARNING_STAMP.exists() else 0.0
    except Exception:
        last = 0.0
    if time.time() - last < LEARNING_REFRESH_SECS:
        return
    log("[learning] 캐시 무시 재수집(--refresh)")
    try:
        rc = subprocess.call([_python_executable(), str(LEARNING_SCRIPT), "--refresh"], cwd=str(ROOT_DIR))
        LEARNING_STAMP.write_text(str(time.time()))
        log(f"[learning] {'완료' if rc == 0 else f'실패(rc={rc})'}")
    except Exception as e:
        log(f"[learning] 예외: {e!r}")


def run_builder(label: str, script: Path, args: list[str] | None = None,
                stamp: Path | None = None, every_secs: int = 0) -> None:
    """뷰어 데이터 빌더 하나를 돌리고 결과를 운영 상태에 남긴다.

    빌더마다 같은 try/except 를 세 번 복사해 두었던 것을 하나로 모은다. 여기서 중요한
    것은 예외를 삼키는 것 자체가 아니라 **삼킨 사실을 남기는 것**이다. 빌더가 실패해도
    뷰어는 지난번 JSON 을 그대로 잘 보여주기 때문에, 기록이 없으면 어떤 화면이 며칠째
    멈춰 있는지 아무도 모른다.

    stamp/every_secs 를 주면 그 주기 안에는 건너뛴다(인프런처럼 느린 수집용).
    """
    if stamp is not None and every_secs:
        try:
            last = float(stamp.read_text()) if stamp.exists() else 0.0
        except (OSError, ValueError):
            last = 0.0
        if time.time() - last < every_secs:
            orch.builder_finished(label, True, 0.0,
                                  f"주기 {every_secs // 3600}h 내 — 건너뜀", skipped=True)
            return

    orch.builder_started(label)
    t0 = time.time()
    try:
        rc = subprocess.call([_python_executable(), str(script), *(args or [])],
                             cwd=str(ROOT_DIR))
        ok = rc == 0
        if stamp is not None and ok:
            stamp.write_text(str(time.time()))
        log(f"[{label}] {'완료' if ok else f'실패(rc={rc})'} ({time.time() - t0:.0f}s)")
        orch.builder_finished(label, ok, time.time() - t0, "" if ok else f"rc={rc}")
    except Exception as e:                                          # noqa: BLE001
        log(f"[{label}] 예외: {e!r}")
        orch.builder_finished(label, False, time.time() - t0, repr(e))


def run_engagement() -> None:
    """행동 기록 → public/engagement.json.

    다른 빌더와 달리 스크립트 경로가 아니라 모듈(-m)이라 run_builder 를 못 쓴다.
    수집 서버가 안 떠 있어도 조용히 0건으로 끝나므로 실패로 보지 않는다.
    """
    orch.builder_started("행동 점수")
    t0 = time.time()
    try:
        rc = subprocess.call([_python_executable(), *ENGAGEMENT_ARGS], cwd=str(BASE_DIR))
        ok = rc == 0
        log(f"[engagement] {'완료' if ok else f'실패(rc={rc})'} ({time.time() - t0:.0f}s)")
        orch.builder_finished("행동 점수", ok, time.time() - t0, "" if ok else f"rc={rc}")
    except Exception as e:  # noqa: BLE001
        log(f"[engagement] 예외: {e!r}")
        orch.builder_finished("행동 점수", False, time.time() - t0, repr(e))


def enrich_extras() -> None:
    """크롤과 무관하게 매 사이클 굴리는 부가 작업.

    순서에 의존성이 있다. 트렌드가 tracked 기술 목록을 만들고 인프런이 그것을 읽으므로
    트렌드가 먼저다. 커리어 맵·블로그 가이드는 refresh_vectors 가 갱신한 pgvector 임베딩을
    읽으므로 그 뒤에 온다.
    """
    maybe_refresh_learning()
    enrich_radar()
    ensure_reviews_daemon()
    # 캘린더·트렌드·기술 관계는 refresh-data.sh 가 공고를 다시 뽑은 직후에 이미 굽는다
    # (예전에는 여기서 한 회차에 한 번 더 돌았다 — 같은 입력, 같은 출력).
    # 재공고는 매 사이클 돌아야 한다. 여기서 한 번 거르면 그 회차의 변경은 영영 기록되지
    # 않고, 나중에 되돌아가 채울 방법도 없다(공고 원본이 이미 사라진다).
    run_builder("재공고 추적", REPOSTS_SCRIPT)
    run_builder("커리어 맵", CAREER_MAP_SCRIPT)
    run_builder("블로그 가이드", BLOG_GUIDES_SCRIPT)
    run_builder("인프런 강의", INFLEARN_SCRIPT, stamp=INFLEARN_STAMP,
                every_secs=INFLEARN_REFRESH_SECS)
    # 행동 점수는 크롤 결과와 무관하게 매 사이클 다시 센다. 기록은 방문자가
    # 만들고 크롤은 그것을 모른다 — 크롤이 실패한 회차에도 갱신돼야 한다.
    run_engagement()


def _reload_pipeline() -> None:
    """통합·DB 적재·헬스 모듈을 회차마다 다시 읽는다(close_check 와 같은 이유).

    크롤러는 하위 프로세스라 새 코드를 바로 쓰지만, 이쪽은 데몬 안에서 import 된다.
    9/26 에 목록 기록(listed.json)을 넣었을 때 크롤러는 기록을 남기는데 데몬 속
    aggregate 는 옛 판이라 그걸 안 읽고 사이클을 돌았다. 의존하는 쪽이 나중에 오도록
    순서를 지킨다 — aggregate 는 함수 안에서 나머지를 import 하므로 맨 끝이면 된다.
    """
    import importlib
    # store.jobs.facets 는 ingest.crawl 이 사이클 끝에 부른다(job_facet) — 그보다 먼저 온다.
    # 9/30 에 이게 빠진 채 아침에 뜬 데몬이 밤까지 돌아, 그 사이 들어온 공고가 필터 축
    # 없이 남았다(공고 API 목록에서 지역·직군 필터에 안 걸린다).
    for name in ("crawlers.jobs_common", "store.db.upsert", "store.db.ledgers",
                 "store.jobs.facets", "store.ingest.crawl", "pipeline.health",
                 "pipeline.aggregate"):
        try:
            importlib.reload(importlib.import_module(name))
        except Exception as e:                                      # noqa: BLE001
            log(f"[reload] {name} 다시 읽기 실패 — 이전 판으로 계속: {e}")


def run_cycle(keyword: str, count: int) -> bool:
    """크롤 1회 + (새 데이터면) 갱신. 새 데이터가 생겼으면 True.

    keyword 는 콤마로 여러 개를 줄 수 있다("개발자,백엔드,프론트엔드").
    여러 개면 키워드별로 크롤한 뒤 한 통합 폴더(all_통합_*)로 병합한다.
    """
    from automation.crawl_all import fix_locations, refill_bodies, run_extras, run_foreground
    _reload_pipeline()
    from pipeline.aggregate import aggregate

    kws = [k.strip() for k in keyword.split(",") if k.strip()]
    multi = len(kws) > 1
    label = "통합" if multi else (kws[0] if kws else keyword)

    cycle_start = datetime.now()
    before = _latest_all_dir(label)
    log(f"[crawl] 시작 keywords={kws} count={count} label={label} (직전 폴더={before})")

    rc_fail = 0
    for kw in kws:
        # 멀티 키워드면 키워드별 단일 통합은 생략하고 마지막에 1회만 통합한다.
        # 기술 블로그·외주 프로젝트·부품 가격은 키워드와 무관 → 공고 통합 **뒤에** 한 번(run_extras)
        last = kw == kws[-1]
        rc = run_foreground(kw, count, KEYWORD_SITES + (AGNOSTIC_SITES if last else []),
                            do_aggregate=not multi, do_blog=False, do_freelance=False, do_hardware=False,
                            do_alba=False, do_contests=False)
        if rc != 0:
            rc_fail += 1
            log(f"[crawl] '{kw}' 일부 실패(rc={rc})")

    if multi:
        fix_locations()  # 통합 전에 — 고친 근무지가 이번 회차 DB 적재에 실린다
        refill_bodies()
        log(f"[aggregate] {len(kws)}개 키워드 통합 → all_{label}_*")
        aggregate(kws[0], keywords=kws, label=label)

    # 마감 재확인은 갱신 **전**에 온다. 원장을 먼저 채워야 enrich 가 그 판정을 반영해
    # 뷰어 데이터를 쓴다(순서가 바뀌면 닫은 공고가 한 사이클 늦게 반영된다).
    closed_now = refresh_closures()

    after = _latest_all_dir(label)
    new_data = bool(after and after != before)
    if new_data:
        log(f"[crawl] 새 데이터 감지: {after} → 갱신 진행")
        refresh_data(label)
    elif closed_now:
        # 새 공고가 없어도 마감이 생겼으면 화면은 바뀌어야 한다.
        log(f"[crawl] 새 데이터는 없지만 마감 {closed_now}건 → 갱신 진행")
        refresh_data(label)
    else:
        log("[crawl] 새 데이터 없음 → 갱신 스킵")
    # 새 공고가 없어도 돈다 — 학습 라벨은 회차마다 늘고, 못 찾은 회사는 새 공고가 생길 때만 다시 묻는다.
    refresh_addresses()

    # 공고가 DB·뷰어에 다 들어간 다음에 키워드 무관 단계를 돈다(느린 블로그 번역이 공고를 막지 않게).
    extra_fail = run_extras()
    if extra_fail:
        log(f"[extras] 일부 실패: {extra_fail}")
    # 외주까지 다 받은 뒤에 센다 — 이번 회차의 수집·마감 결과가 점검 대상이다.
    refresh_audit()
    orch.cycle_finished(new_data, (datetime.now() - cycle_start).total_seconds())
    return new_data


def run_iteration(keyword: str, count: int) -> None:
    """한 회차 = 크롤 + 부가 빌더. **loop 와 once 의 유일한 공통 본체.**

    이 함수가 있는 이유는 순전히 두 진입점이 갈라지는 것을 막기 위해서다. 자체 데몬
    (`start` → loop)과 launchd 주기 실행(`once`)은 같은 일을 해야 하는데, once 가
    run_cycle 만 부르고 enrich_extras 를 빠뜨린 채로 오래 돌았다. 운영 plist 는 once
    를 쓰므로(deploy/setup-crawler.sh) 그 차이는 **운영에서만** 드러났다 — 재공고·
    커리어 맵·블로그 가이드는 enrich_extras 안에만 있어서 운영에서 한 번도 돌지
    않았고, 로컬에서는 loop 로 돌리니 멀쩡해 보였다.

    재공고는 되돌아가 채울 수 없는 종류다(append-only 히스토리이고 원본 공고는
    사라진다). 그러니 갈라짐을 주석으로 경고하는 대신 갈라질 자리를 없앤다.

    크롤 → 부가 빌더 → 디스크 유지보수까지가 한 회차다. 유지보수도 여기 둔다 —
    같은 이유로 loop 에만 있었고, 같은 결과(운영에서만 안 돎)를 낳고 있었다.
    """
    lock = open(RUN_LOCK, "w")
    if not _lock_nb(lock):
        log("[skip] 다른 회차가 돌고 있다 — 이번 회차는 건너뛴다")
        lock.close()
        return
    try:
        _run_iteration_locked(keyword, count)
    finally:
        lock.close()


def _run_iteration_locked(keyword: str, count: int) -> None:
    try:
        run_cycle(keyword, count)
    except Exception as e:  # 한 회차 실패해도 부가 빌더는 돌려야 한다
        log(f"[err] 사이클 예외: {e!r}")
        orch.error("cycle", repr(e))
    # 크롤이 실패했어도 부른다. enrich_extras 는 직전 사이클이 남긴 enriched JSON 을
    # 읽으므로 이번 크롤 성패와 무관하게 할 일이 있고, 여기서 거르면 그 회차의
    # 재공고 변경은 영영 기록되지 않는다.
    try:
        enrich_extras()  # 레이더 리파인 + 후기 데몬 보장 + 학습 재수집(크롤 결과와 무관)
    except Exception as e:
        log(f"[err] enrich 예외: {e!r}")
    # 빌더 산출물·엔진 문서를 DB 로 옮긴다 — 뷰어 API 의 /api/docs 가 읽는다. 빌더가 다 돈 뒤라야
    # 이번 회차 결과가 실린다. 실패해도 회차는 끝난다(뷰어는 정적 파일로 물러선다).
    refresh_docs()
    # 디스크 유지보수도 한 회차의 일부다. loop 안에만 두었더니 운영(launchd → once)
    # 에서는 한 번도 돌지 않았고, 스냅샷 한 계열이 개당 ~250MB 라 결국 디스크가 차서
    # 데몬이 죽는다. SNAPSHOT_KEEP 을 8에서 3으로 줄여 둔 것도 여기가 돌아야 뜻이 있다.
    try:
        prune_snapshots()
        rotate_log()
    except Exception as e:
        log(f"[err] 유지보수 예외: {e!r}")


def wait_with_rechecks(interval: int) -> None:
    """다음 크롤까지 기다리되, 그 사이 CLOSE_CHECK_EVERY 마다 마감을 조금씩 확인한다.

    크롤이 도는 동안에는 부르지 않는다 — 원장(job_closures.json)은 통째로 다시 쓰는
    파일이라 두 쪽이 동시에 쓰면 한쪽 판정이 사라진다. 대기 중에는 쓰는 쪽이 이것뿐이다.
    여기서 닫힌 공고는 정본 DB(job_state)에는 바로, 뷰어 JSON 에는 다음 사이클에 반영된다.
    """
    end = time.time() + interval
    if CLOSE_CHECK_EVERY <= 0 or CLOSE_CHECK_BATCH <= 0:
        time.sleep(interval)
        return
    while True:
        left = end - time.time()
        if left <= CLOSE_CHECK_EVERY:
            time.sleep(max(0.0, left))
            return
        time.sleep(CLOSE_CHECK_EVERY)
        refresh_closures(CLOSE_CHECK_BATCH, name="마감 재확인(대기 중)")


def loop(keyword: str, count: int, interval: int, run_now: bool) -> None:
    sys.path.insert(0, str(BASE_DIR))
    log(f"===== auto_crawl 데몬 시작 (keyword={keyword}, count={count}, "
        f"interval={interval}s, 즉시크롤={run_now}) =====")
    orch.daemon_started(keyword, count, interval, run_now)
    ensure_reviews_daemon()  # 시작 시 후기 적응형 데몬도 함께 띄운다
    if not run_now:
        next_at = (datetime.now() + timedelta(seconds=interval)).isoformat(timespec="seconds")
        orch.waiting(next_at, interval)
        log(f"[wait] 첫 크롤까지 {interval}s 대기 (--now 로 즉시 실행 가능)")
        wait_with_rechecks(interval)
    while True:
        run_iteration(keyword, count)
        next_at = (datetime.now() + timedelta(seconds=interval)).isoformat(timespec="seconds")
        orch.waiting(next_at, interval)
        log(f"[wait] 다음 크롤까지 {interval}s 대기")
        wait_with_rechecks(interval)


def cmd_start(rest: list[str]) -> None:
    existing = _read_pid()
    if existing:
        print(f"[!] 이미 실행 중: PID {existing} — 먼저 'stop' 후 재시작", flush=True)
        return
    run_now = "--now" in rest
    rest = [a for a in rest if a != "--now"]
    keyword = rest[0] if len(rest) > 0 else DEFAULT_KEYWORD
    count = int(rest[1]) if len(rest) > 1 else DEFAULT_COUNT
    interval = int(rest[2]) if len(rest) > 2 else DEFAULT_INTERVAL

    log_fh = open(LOG_FILE, "ab", buffering=0)
    log_fh.write(
        f"\n===== START {datetime.now():%Y-%m-%d %H:%M:%S}  "
        f"keyword={keyword} count={count} interval={interval} now={run_now} =====\n"
        .encode("utf-8")
    )
    proc = subprocess.Popen(
        [_python_executable(), "-u", str(Path(__file__).resolve()), "__loop",
         keyword, str(count), str(interval), "1" if run_now else "0"],
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,  # 새 process group → stop 시 자식 트리까지 종료
        cwd=str(BASE_DIR),
    )
    PID_FILE.write_text(str(proc.pid))
    print(f"[*] 자동화 데몬 시작: PID {proc.pid}", flush=True)
    print(f"    설정: keyword={keyword}, count={count}, interval={interval}s, "
          f"즉시크롤={'예' if run_now else '아니오(한 주기 뒤)'}", flush=True)
    print(f"    로그: {LOG_FILE}", flush=True)
    print(f"    상태: python {Path(__file__).name} status", flush=True)
    print(f"    중지: python {Path(__file__).name} stop", flush=True)


def cmd_stop() -> None:
    pid = _read_pid()
    if not pid:
        print("[*] 실행 중인 데몬 없음", flush=True)
        return
    try:
        os.killpg(pid, signal.SIGTERM)
        print(f"[*] SIGTERM → process group {pid} (최대 15초 대기)", flush=True)
    except OSError as e:
        print(f"[!] SIGTERM 실패: {e}", flush=True)
        PID_FILE.unlink(missing_ok=True)
        return
    for _ in range(30):
        time.sleep(0.5)
        if not _process_alive(pid):
            break
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
            print(f"[*] SIGKILL → process group {pid}", flush=True)
        except OSError:
            pass
    PID_FILE.unlink(missing_ok=True)
    # 오케스트레이션의 일부인 후기 적응형 데몬도 함께 중지
    try:
        subprocess.call([_bash(), str(REVIEWS_LOOP_SH), "stop"], cwd=str(ROOT_DIR))
    except Exception:
        pass
    print("[*] 종료 완료 (후기 데몬 포함)", flush=True)


def cmd_status() -> None:
    pid = _read_pid()
    if pid:
        print(f"[*] 자동화 데몬 실행 중: PID {pid}", flush=True)
        print(f"    로그: {LOG_FILE}", flush=True)
    else:
        print("[*] 실행 중 아님", flush=True)


def cmd_logs(n: int) -> None:
    if not LOG_FILE.exists():
        print("[!] 로그 파일 없음", flush=True)
        return
    with open(LOG_FILE, "rb") as f:
        lines = f.readlines()[-n:]
    sys.stdout.write(b"".join(lines).decode("utf-8", errors="replace"))


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    sub = args[0]
    rest = args[1:]

    if sub == "start":
        cmd_start(rest)
    elif sub == "stop":
        cmd_stop()
    elif sub == "status":
        cmd_status()
    elif sub == "logs":
        n = int(rest[0]) if rest and rest[0].isdigit() else 100
        cmd_logs(n)
    elif sub == "once":
        sys.path.insert(0, str(BASE_DIR))
        keyword = rest[0] if len(rest) > 0 else DEFAULT_KEYWORD
        count = int(rest[1]) if len(rest) > 1 else DEFAULT_COUNT
        run_iteration(keyword, count)
    elif sub == "prune":
        keep = int(rest[0]) if rest and rest[0].isdigit() else SNAPSHOT_KEEP
        dry = "--dry-run" in rest
        targets = prune_snapshots(keep, dry_run=dry)
        if dry:
            for t in sorted(targets, key=lambda p: p.name):
                print(t.name, flush=True)
            print(f"[*] 삭제 대상 {len(targets)}개 (계열별 최신 {keep}개 유지) — 실제 삭제 안 함", flush=True)
        else:
            print(f"[*] 스냅샷 {len(targets)}개 삭제 완료", flush=True)
        rotate_log()
    elif sub == "__loop":
        keyword = rest[0]
        count = int(rest[1])
        interval = int(rest[2])
        run_now = rest[3] == "1"
        loop(keyword, count, interval, run_now)
    else:
        print(f"[!] 알 수 없는 명령: {sub}", flush=True)
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()
