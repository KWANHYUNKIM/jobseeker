"""반복 작업 등록부 — 이 저장소에서 '계속 도는 것' 전부를 한 곳에.

돌아가는 것이 세 군데에 흩어져 있었다:
  launchd       맥이 주기로 부르는 작업·상주 서버(deploy/setup-*.sh 가 깐다)
  cycle         크롤 한 회차 안에서 차례로 도는 단계(automation/crawl_all.run_foreground)
  claude-loop   Claude Code 의 `/loop` 로 도는 조사 엔진(engine/·guide-engine/·hw-engine/ …)
  task          윈도우 작업 스케줄러가 로그온 때 띄우는 상주 작업(GPU 가 있는 PC — careers/install-windows-tasks.ps1)

claude-loop 은 **실행 프롬프트가 어디에도 적혀 있지 않아서** 세션이 닫히면 무엇을 어떻게
돌렸는지가 사라졌다. 그래서 여기 적는다 — 다시 시작할 때는 `prompt` 를 그대로 `/loop` 에 준다.
주기·입력·산출물·검증 명령도 같이 적어, 무엇이 멈췄는지를 산출물의 나이로 판단한다.

    python -m automation.loops list               # 전체 표
    python -m automation.loops show hw-engine      # 한 줄 자세히
    python -m automation.loops prompt hw-engine    # /loop 에 붙일 프롬프트만
    python -m automation.loops status --json       # 상태(ops_server /api/loops 가 같은 것을 낸다)
    python -m automation.loops run hw-engine        # claude-loop 한 회차를 새 claude 프로세스로(automation/loop_runner.py)
    python -m automation.loops repeat hw-engine --every 20m [--times 3]   # 주기 반복 — 세션이 자라지 않는다

새 반복 작업을 만들면 **먼저 여기 한 줄을 더한다.** 등록부에 없는 루프는 없는 것으로 본다.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))  # catch_capture 루트

import json
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

CATCH = Path(__file__).resolve().parent.parent
ROOT = CATCH.parent
PUBLIC = ROOT / "jd-viewer" / "public"


@dataclass
class Loop:
    key: str
    name: str
    kind: str                    # launchd | cycle | claude-loop | task
    where: str                   # mac | any
    cadence: str                 # 사람이 읽는 주기
    stale_hours: float           # 산출물이 이보다 오래되면 '멈춤' 으로 본다
    run: str                     # 실행 명령 또는 launchd 라벨
    outputs: list[str] = field(default_factory=list)   # ROOT 기준 경로 — 나이로 생존을 본다
    check: str | None = None     # 검증 명령(있으면)
    prompt: str | None = None    # claude-loop 의 /loop 프롬프트
    note: str = ""
    owns: list[str] = field(default_factory=list)      # 이 레인이 고치고 커밋하는 경로(ROOT 기준) — 밖은 안 건드린다
    backlog: str | None = None   # 남은 일감을 세는 함수 이름(BACKLOG) — 대시보드에 뜬다
    after: list | dict | None = None  # 회차가 ok 로 끝나면 러너가 catch_capture venv python 으로 돌리는 인자(예: -m store.ingest.docs). 목록의 목록이면 차례로


def _engine_prompt(dir_: str, what: str, extra: str = "") -> str:
    return (f"{what} 한 사이클: {dir_}/PROMPT.md 절차를 그대로 따른다. 상태는 {dir_}/state/ 에서 읽고, "
            f"다음 일감은 validate.py 출력(사다리 순서)이 정한다. 공식·공개 자료만 쓰고 봇 차단은 우회하지 않으며, "
            f"모르는 값은 비워 둔다. validate.py 가 통과하면 state/LOG.md·STATE.md 를 갱신하고 Conventional Commits "
            f"로 커밋한다. 푸시는 하지 않는다. 무엇을 했는지 한두 줄로 보고한다.{extra}")


def _lane(owns: list[str], request: str) -> str:
    """같은 엔진을 여러 세션이 동시에 돌리면 같은 파일을 고쳐 서로의 변경을 커밋에 섞는다(2026-09-29 하드웨어).
    그래서 레인마다 제 파일만 고치고 제 파일만 스테이징한다."""
    return (f" 이 레인이 고치는 파일은 {' · '.join(owns)} 뿐이다 — 커밋할 때도 git add 는 이 경로만 준다"
            f"(git add -A·commit -a 금지, 다른 세션의 변경이 섞인다). 형식(schema.json·validate.py·PROMPT.md·뷰어 코드)을 "
            f"바꿔야 하면 고치지 말고 {request} 에 한 줄 적고 다음 일감으로 넘어간다.")


HW_PARTS_OWNS = ["jd-viewer/public/hardware/parts.json", "jd-viewer/public/hardware/bench.json",
                 "jd-viewer/public/hardware/index.json", "jd-viewer/public/hardware/guide.json",
                 "hw-engine/state/LOG.md", "hw-engine/state/STATE.md", "hw-engine/state/QUEUE.md"]
HW_REQUESTS = "hw-engine/state/REQUESTS.md"  # 두 레인이 형식 변경 요청을 한 줄씩 덧붙인다
HW_PARTS_OWNS.append(HW_REQUESTS)
HW_MODELS_OWNS = ["jd-viewer/public/hardware/models/", "hw-engine/state/models/", HW_REQUESTS]
HW_SHAPES_OWNS = ["jd-viewer/public/hardware/shapes/", "hw-engine/state/shapes/", HW_REQUESTS]
HW_DC_OWNS = ["jd-viewer/public/hardware/datacenter.json", "jd-viewer/public/hardware/notes.json", "hw-engine/state/datacenter/", HW_REQUESTS]

REGISTRY: list[Loop] = [
    # ── launchd (맥) ──────────────────────────────────────────────────
    Loop("crawler", "채용 크롤 사이클", "launchd", "mac", "1시간마다(CRAWL_INTERVAL)", 3,
         "com.jobseeker.crawler → python -m automation.auto_crawl once",
         ["jd-viewer/public/all_jobs_enriched.json"],
         note="한 회차 = 아래 cycle 단계 전부. deploy/setup-crawler.sh 가 깐다."),
    Loop("closecheck", "마감 재확인", "launchd", "mac", "10분마다 100건", 1,
         "com.jobseeker.closecheck → python -m pipeline.close_check --limit 100",
         ["catch_capture/job_closures.json"], note="원장 잠금(job_closures.lock)을 못 잡으면 그 회차를 건너뛴다."),
    Loop("albacheck", "컴퓨터 알바 마감 확인", "launchd", "mac", "30분마다 출처당 60건", 2,
         "com.jobseeker.albacheck → python -m crawlers.crawl_alba --check --recheck 60",
         ["jd-viewer/public/alba.json"],
         note="새 공고는 회차(cycle-alba)가 받고 여기는 마감만 본다. 목록은 당근 사이트맵만 다시 받는다. "
              "alba.lock 을 못 잡으면 건너뛴다."),
    Loop("alba-alert", "새 컴퓨터 알바 웹 푸시", "task", "windows", "30분마다(albacheck 뒤) — 아직 미등록", 1,
         "cd backend && python -m app.features.integrations.alba_alert",
         note="회원이 고른 지역·분야의 새 알바를 웹 푸시로 보낸다(기본 꺼짐, 회원이 켠다). 기준 시각은 "
              "app_integration.last_sync_at — 처음 회차는 기준만 잡는다. --dry-run 으로 대상만 본다. 023 마이그레이션 필요."),
    Loop("publisher", "소셜 자동 발행", "launchd", "mac", "5분마다 tick(12:30·19:30 슬롯)", 24,
         "com.jobseeker.publisher → python -m publish.daemon tick", [],
         note="design-lab/SOCIAL.md. autopublish.live 가 꺼져 있으면 연습 발행만."),
    Loop("ops", "운영 대시보드 8770", "launchd", "mac", "상주(KeepAlive)", 0, "com.jobseeker.ops → servers.ops.server"),
    Loop("stats", "통계 대시보드 8765", "launchd", "mac", "상주(KeepAlive)", 0, "com.jobseeker.stats → servers.stats.server"),
    Loop("search", "뷰어 API 8771", "launchd", "mac", "상주(KeepAlive)", 0, "com.jobseeker.search → backend: python -m app.main"),
    Loop("collect", "방문 수집 8772", "launchd", "mac", "상주(KeepAlive)", 0, "com.jobseeker.collect → servers.collect.server"),
    Loop("recsys", "추천 품질 콘솔 8773", "launchd", "mac", "상주(KeepAlive)", 0, "com.jobseeker.recsys → servers.recsys.server",
         note="ML·데이터 담당용. 판정(labels.jsonl)을 쓰므로 127.0.0.1 바인드, 터널로 공개하지 않는다."),

    # ── 크롤 한 회차 안의 단계(차례대로) ──────────────────────────────
    Loop("cycle-jobs", "채용 공고 수집·통합", "cycle", "mac", "회차마다", 3,
         "automation.crawl_all run_foreground → pipeline.aggregate", ["jd-viewer/public/all_jobs_enriched.json"]),
    Loop("cycle-blog", "기술 블로그", "cycle", "mac", "회차마다(마지막 키워드)", 6,
         "crawlers.crawl_techblog_graph", ["jd-viewer/public/tech_blogs.json"], note="--no-blog 로 끈다."),
    Loop("cycle-freelance", "외주·프리 프로젝트", "cycle", "mac", "회차마다(마지막 키워드)", 6,
         "crawlers.crawl_freelance", ["jd-viewer/public/freelance.json"], note="--no-freelance 로 끈다."),
    Loop("cycle-alba", "컴퓨터 알바 모음", "cycle", "mac", "회차마다(외주 다음)", 6,
         "crawlers.crawl_alba", ["jd-viewer/public/alba.json"],
         note="당근·알바천국·알바몬·사람인·잡코리아, 컴퓨터 일만·요약·링크만. 출처마다 따로 돌고 하나가 실패해도 "
              "나머지는 간다. 끝까지 본 목록(당근·알바천국·알바몬)에서 빠지면 바로 다시 묻는다. --no-alba 로 끈다."),
    Loop("cycle-contests", "IT·디자인 공모전", "cycle", "mac", "하루 한 번(직전 성공 12시간 안이면 건너뜀)", 30,
         "crawlers.crawl_contests", ["jd-viewer/public/contests.json"],
         note="씽굿·위비티·콘테스트코리아, 요약·링크만(씽굿 약관 24조). 마감일 지나면·원문 지워지면 마감으로 남긴다. "
              "--no-contests 로 끈다, --force 로 지금 받는다."),
    Loop("cycle-hardware", "PC 부품 가격", "cycle", "mac", "하루 한 번(크롤러가 날짜로 막는다)", 30,
         "crawlers.crawl_hardware", ["jd-viewer/public/hardware/prices.json"],
         check="python -m crawlers.crawl_hardware --selftest", note="다나와 통합검색, Crawl-delay 10초. --no-hardware 로 끈다."),
    Loop("cycle-prebuilt", "완제품 조립PC", "cycle", "mac", "하루 한 번(부품 가격 다음)", 30,
         "crawlers.crawl_prebuilt", ["jd-viewer/public/hardware/prebuilt.json"],
         check="python -m crawlers.crawl_prebuilt --selftest",
         note="구성은 회차당 상품 페이지 80개까지. 네이버는 NAVER_CLIENT_ID/SECRET 이 있을 때만."),
    Loop("cycle-closecheck", "마감 재확인(회차 안)", "cycle", "mac", "회차마다 400건", 3,
         "auto_crawl.refresh_closures → pipeline.close_check", ["catch_capture/job_closures.json"],
         note="launchd closecheck 와 원장 잠금을 나눠 쓴다."),
    Loop("cycle-audit", "마감·수집 점검", "cycle", "mac", "회차 끝(외주 다음)", 3,
         "auto_crawl.refresh_audit → pipeline.close_audit --live 2", ["catch_capture/var/audit/close_audit.json"],
         check="python -m pipeline.close_audit --probe --live 3",
         note="고치지 않고 센다 — 마감일 지난 모집중·재확인 밀림·수집 0건·판정기 무응답. FAIL 이면 빌더 칸이 빨갛다."),
    Loop("cycle-data", "뷰어 데이터 굽기", "cycle", "mac", "회차마다", 3,
         "jd-viewer/bin/refresh-data.sh → store.jobs.export → build_*",
         ["jd-viewer/public/all_jobs_enriched.json", "jd-viewer/public/company_stacks.json",
          "jd-viewer/public/trends.json", "jd-viewer/public/job_calendar.json"]),
    Loop("cycle-vectors", "임베딩·유사 공고", "cycle", "mac", "회차 끝", 6,
         "auto_crawl.refresh_vectors → store.vectors.embed → store.vectors.similar --dump → store.vectors.quality --record",
         ["jd-viewer/public/similar_jobs.json", "catch_capture/var/recsys/history.jsonl"],
         note="Ollama 가 꺼져 있으면 임베딩만 건너뛴다. 품질 추이는 8773 추천 품질 콘솔."),
    Loop("cycle-geo", "채용 지도 근무지 — 원본 칸·RAG·신뢰도 학습", "cycle", "mac", "회차마다", 6,
         "crawl_all.fix_locations → pipeline.backfill_location(통합 전) · auto_crawl.refresh_addresses → "
         "backend: python -m app.features.geo.addr_llm --learn 40(통합 뒤)",
         ["backend/var/geo_addr/model.json", "catch_capture/var/screenshots/workplace_cache.json"],
         check="cd backend && python -m pytest -q tests/features/geo",
         note="원본 근무지 칸(사람인 view-ajax·잡코리아·원티드 JSON-LD)은 사이트당 300건씩 모집중 먼저 → job.work_address(039). "
              "그래도 빈 회사는 같은 회사 공고 RAG(bge-m3 + qwen3)·장소 검색. 근무지 칸을 정답으로 회차마다 40곳 라벨을 "
              "늘려 로지스틱 회귀를 다시 학습, 검증 정밀도 90% 문턱을 넘을 때만 쓴다. Ollama 가 꺼져 있으면 건너뛴다."),
    Loop("cycle-docs", "문서 → DB(/api/docs)", "cycle", "mac", "회차 끝 + git 동기화 때", 6,
         "auto_crawl.refresh_docs → store.ingest.docs", [],
         note="역설계·브리핑·도서·하드웨어·빌더 산출물. 바뀐 것만 쓴다."),
    Loop("cycle-extras", "부가 빌더", "cycle", "mac", "회차마다(크롤 성패와 무관)", 6,
         "auto_crawl.enrich_extras → learning·radar·reposts·career_map·blog_guides·inflearn·engagement",
         ["jd-viewer/public/reposts.json", "jd-viewer/public/engagement.json"]),

    # ── Claude Code /loop 로 도는 조사 엔진 ───────────────────────────
    Loop("reveng-engine", "기업 기술 역설계", "claude-loop", "any", "2시간마다(짝수 시 :17, 세션 cron)", 72,
         "/loop <prompt>", ["engine/state/LOG.md", "jd-viewer/public/reveng/index.json"],
         check="python engine/validate.py --gaps", prompt=_engine_prompt("engine", "기업 기술 역설계 엔진")),
    Loop("guide-engine", "취업 브리핑", "claude-loop", "any", "2시간마다(홀수 시 :47, 세션 cron)", 72,
         "/loop <prompt>", ["guide-engine/state", "jd-viewer/public/guide"],
         check="python guide-engine/validate.py --gaps", prompt=_engine_prompt("guide-engine", "취업 브리핑 엔진")),
    # 데이터·AI 기술도서 — 인프런 강의의 공개 차례만 뼈대로, 본문·그림·예제는 직접. 쉽게 먼저(초등학생 비유·그림)
    # 깊게 나중. 유튜브·블로그·커뮤니티는 링크와 한 줄 요약으로만 단다(받아 적지 않는다).
    Loop("book-engine", "데이터·AI 기술도서", "claude-loop", "any", "30분마다(repeat)", 48,
         "python -m automation.loops repeat book-engine --every 30m",
         ["book-engine/state/LOG.md", "jd-viewer/public/book/index.json"],
         check="python jd-viewer/scripts/book_check.py --check",
         owns=["jd-viewer/public/book/", "book-engine/state/"],
         prompt=(
             "데이터·AI 기술도서 한 사이클: book-engine/PROMPT.md 절차를 그대로 따른다(먼저 jd-viewer/public/book/README.md 와 "
             "PROMPT.md 를 읽는다). 쓰고 있는 datasci 책이 있으면 다음 2~3절, 없으면 book-engine/state/QUEUE.md 의 첫 강의로 "
             "새 책을 연다. 절마다 초등학생 비유 → 그림 → 손으로 해 보기 → 전문 용어 순서, 그림은 직접 그린 SVG 와 직접 돌린 "
             "코드의 차트로 3장 이상. 인프런은 차례만 쓰고, 유튜브·블로그·커뮤니티는 링크와 한 줄 요약으로만 단다 — 영상·음성·"
             "자막을 받거나 글을 옮기지 않는다. 지어낸 출력은 싣지 않는다. jd-viewer/scripts/book_check.py 가 통과하면 "
             "state/LOG.md 를 쓰고 Conventional Commits 로 커밋한다(git add 는 이 사이클의 파일만, git add -A 금지). "
             "푸시하지 않는다. 무엇을 했는지 한두 줄로 보고한다.")),
    # 강의 노트 — 공개 강의 영상(Stanford CS229·CS336·CS25 …)을 자막(말)과 30초 간격 장면(슬라이드·판서)으로
    # 읽고 우리 말로 다시 쓴다. 재료(대본·장면)는 var/lectures/ 에만 두고 공개하지 않는다 — 나가는 건 노트와 원본 링크뿐.
    Loop("lecture-engine", "강의 노트", "claude-loop", "any", "1시간마다(repeat)", 72,
         "python -m automation.loops repeat lecture-engine --every 60m",
         ["lecture-engine/state/LOG.md", "jd-viewer/public/lectures/index.json"],
         check="python lecture-engine/validate.py --gaps",
         owns=["jd-viewer/public/lectures/", "lecture-engine/state/", "lecture-engine/series.json", "lecture-engine/paths.json"],
         prompt=(
             "강의 노트 한 사이클: lecture-engine/PROMPT.md 절차를 그대로 따른다. 다음 영상은 "
             "`python lecture-engine/validate.py --gaps` 맨 위 — paths.json 로드맵대로 트랙(AI·코딩테스트·백엔드·프론트엔드·"
             "디자인·상세페이지·토익)을 번갈아 입문부터 낸다(비면 PROMPT.md 의 품질 기준으로 후보 2~3개를 견줘 고른 공개 강의를 `series.py add --stack --subject --why` + "
             "paths.json 에 넣는다). 사용자는 ML·DL 초보다 — 모든 노트를 초등학생도 따라올 만큼 잘게(PROMPT.md 4번의 눈높이 규칙). "
             "`python lecture-engine/fetch.py <id>` 로 자막·장면을 받고, 대본 전부와 장면 인화 "
             "전부를 읽은 뒤 jd-viewer/public/lectures/items/<id>.json 을 쓴다. 대본을 옮기지 말고 우리 말로 다시 쓴다. "
             "validate.py 가 통과하면 state/LOG.md 에 한 줄 쓰고 feat(lectures) 로 커밋한다(git add 는 "
             "jd-viewer/public/lectures lecture-engine/state lecture-engine/series.json lecture-engine/paths.json 만, git add -A 금지). 커밋한 뒤 "
             "`python lecture-engine/clean.py --apply` 로 노트를 DB 에 저장하고 끝난 강의의 영상·장면 이미지를 지운다(빼먹지 않는다). 푸시하지 않는다. "
             "무엇을 했는지 한두 줄로 보고한다.")),
    # 움직이는 코테 풀이 — 자료구조·알고리즘 한 주제씩(Java 가 한 줄씩 실행되며 그림이 바뀌는 화면 + 유형·대표 문제 분석).
    # 2026-12-03 사용자: "분석해서 loop로 돌려서 계속 넣어주라". 커밋은 하지 않는다(사용자가 말할 때만).
    Loop("algo-engine", "움직이는 코테 풀이", "claude-loop", "any", "1분 쉬고 바로(repeat)", 24,
         "python -m automation.loops repeat algo-engine --every 1m",
         ["algo-engine/state/LOG.md", "jd-viewer/public/lectures/algo/index.json"],
         check="python algo-engine/validate.py --gaps",
         owns=["algo-engine/", "jd-viewer/public/lectures/algo/", "jd-viewer/src/features/lectures/"],
         prompt=(
             "움직이는 코테 풀이 한 사이클: algo-engine/PROMPT.md 절차를 그대로 따른다(CEO 형식 7가지를 하나도 빼지 않는다). "
             "일감은 `python algo-engine/validate.py --gaps` 맨 위 주제 하나 — 자료구조 먼저, 그다음 알고리즘. 대기열이 비면 PROMPT 0단계로 "
             "백준 분류·프로그래머스 카테고리를 보고 새 주제를 더한다. 본보기 algo-engine/topics/bfs·dijkstra·quick 을 먼저 읽는다. "
             "Java 버전(자료구조·입력별)을 실제로 돌린 출력만 싣고, 장면 생성기(utils/gen/<key>.ts + reels.ts 등록)와 필요하면 새 그림"
             "(components/stages/ + stageRegistry.ts)을 만든다. 대표 문제 4~6개는 `python algo-engine/fetch_problem.py` 로 사실만 읽고 "
             "분석은 직접 쓰며, 풀이는 solutions/<id>/ + examples.json 으로 예제를 통과시킨다. `python algo-engine/build.py <key>` → "
             "`python algo-engine/validate.py --only <key>` PASS → 전 주제 validate·tsc·eslint 새 오류 없음 → 뷰어가 떠 있으면 Playwright 로 "
             "1512×812·390×844 화면을 직접 본다. 끝나면 QUEUE.md [x]·LOG.md 한 줄. 커밋·푸시하지 않는다. 무엇을 했는지 한두 줄로 보고한다.")),
    Loop("study-engine", "기술 백과사전", "claude-loop", "any", "자율(화면에서는 빠져 있다)", 24 * 30,
         "/loop <prompt>", ["study-engine/state", "jd-viewer/public/study"],
         check="python study-engine/validate.py", prompt=_engine_prompt("study-engine", "기술 백과사전 엔진"),
         note="2026-09-08 부터 뷰어 화면에서 빠졌다 — 데이터·엔진만 산다."),
    # 하드웨어는 레인 둘 + 형식. 부품·벤치(hw-engine)와 제품 스펙(hw-models)은 따로 돌고 서로의 파일을
    # 안 건드린다. 형식(schema·validate·PROMPT·뷰어 코드)은 루프가 아니라 사람이 지시한 세션이 바꾸고,
    # 루프는 필요한 변경을 REQUESTS.md 에 적기만 한다. 가격·완제품은 크롤 단계(cycle-hardware·prebuilt)가 받는다.
    Loop("hw-engine", "PC 하드웨어 — 부품·벤치", "claude-loop", "any", "자율(약 20분 간격)", 24,
         "/loop <prompt>", ["hw-engine/state/LOG.md", "jd-viewer/public/hardware/parts.json"],
         check="python -X utf8 hw-engine/validate.py --gaps", owns=HW_PARTS_OWNS,
         prompt=_engine_prompt(
             "hw-engine", "하드웨어 엔진(부품·벤치 레인)",
             " 일감은 --gaps 의 1~5·7·8번이다(6·9번 제품 스펙은 hw-models 레인 몫). 오늘 가격·완제품을 아직 안 받았으면 "
             "catch_capture 에서 python -m crawlers.crawl_hardware 와 python -m crawlers.crawl_prebuilt 를 먼저 돌린다"
             "(하루 한 번 규칙은 크롤러가 지킨다). 다나와 스펙 문구·리뷰 글은 쓰지 않는다."
             + _lane(HW_PARTS_OWNS, HW_REQUESTS))),
    Loop("hw-models", "PC 하드웨어 — 제품 스펙", "claude-loop", "any", "자율(약 20분 간격)", 48,
         "/loop <prompt>", ["jd-viewer/public/hardware/models"],
         check="python -X utf8 hw-engine/validate.py --gaps", owns=HW_MODELS_OWNS, backlog="hw_models",
         prompt=(
             "하드웨어 제품 스펙 레인 한 사이클: hw-engine/PROMPT.md 의 규칙 6·7 과 '케이스 제품' 형식을 따른다. "
             "상태는 hw-engine/state/models/STATE.md 에서 읽는다. 일감은 validate.py --gaps 의 6번(스펙 조사 전 매물)과 "
             "9번(메모리 슬롯 모르는 보드 제품), 그리고 13번(공식 대표 사진 없는 제품 — 조립 화면이 사진과 3D 를 나란히 보인다. 규칙 7 대로 제조사 공식 페이지의 og:image 만 image 에 적고 파일로 받지 않는다)이다 — 매물이 많이 남은 부품부터, 그 부품의 다나와 인기순(prices.json 의 rank) "
             "위 제품부터 models/<부품 id>.json 에 한 사이클 5~8개를 더한다. 순서는 그래픽카드 → 케이스 → 메인보드 → 파워 → 쿨러. "
             "스펙은 제조사 공식 페이지만(봇 차단은 우회하지 않고 국내 공식 유통사 → medium), 모르는 값은 null, "
             "상품명의 말('세븐팬' 등)로 스펙을 짐작하지 않는다. 한 매물이 두 제품에 걸리면 안 된다. "
             "validate.py 가 통과하면 hw-engine/state/models/LOG.md 에 한 단락, STATE.md 를 갱신하고 "
             "docs(hardware) 로 커밋한다. 푸시는 하지 않는다. 무엇을 했는지 한두 줄로 보고한다."
             + _lane(HW_MODELS_OWNS, HW_REQUESTS))),
    # 3D 모양 — 제품의 2D 공식 자료(치수 도면·사양표·정면/측면 사진)를 읽고 숫자로 옮긴다. 조립 화면 3D 가 그 숫자로
    # 제품 모양을 깎는다(hw-engine/3D.md). 이미지·메시는 싣지 않는다. 렌더러가 못 그리는 모양은 REQUESTS 로 되먹인다.
    Loop("hw-3d", "PC 하드웨어 — 3D 모양", "claude-loop", "any", "30분마다(repeat)", 72,
         "python -m automation.loops repeat hw-3d --every 30m", ["jd-viewer/public/hardware/shapes"],
         check="python -X utf8 hw-engine/validate.py --gaps", owns=HW_SHAPES_OWNS, backlog="hw_shapes",
         prompt=(
             "하드웨어 3D 모양 레인 한 사이클: hw-engine/3D.md 를 읽고 6절 절차를 그대로 따른다. 상태는 hw-engine/state/shapes/STATE.md. "
             "일감은 `python -X utf8 hw-engine/validate.py --gaps` 의 12번 맨 앞 제품 3~5개다(그래픽카드 → 케이스 → 쿨러 → 파워 → 보드 → 메모리, 인기순). "
             "제품마다 제조사 공식 제품 페이지·사양표·설명서 PDF(치수 도면)를 열고 사진(정면·측면·빈 케이스·보드 정면)을 화면으로 보며 팬 개수·지름·날개 수·불빛, 슬롯 두께, 보조전원 종류·개수·자리, "
             "다나와는 가격·상품명·링크만 쓰는 규칙이라 모양 근거로 쓰지 않는다(콘진법 DB 보호 문구). 1회차 기록(state/shapes/LOG.md)을 먼저 읽는다. "
             "백플레이트, 앞판·옆판 종류, 색을 읽고 jd-viewer/public/hardware/shapes/<부품 id>.json 에 숫자로 적는다(형식은 "
             "jd-viewer/src/features/hardware/utils/shapes.ts). 사진은 보기만 하고 받아 두지 않는다, 이미지→3D 로 만든 메시는 싣지 않는다, "
             "봇 차단은 우회하지 않는다, 모르는 칸은 적지 않는다, 크기(mm)는 models/ 가 원본이라 여기 적지 않는다. "
             "렌더러가 그 모양을 못 그리면 hw-engine/state/REQUESTS.md 에 '[3D 렌더러]' 한 줄, 치수가 틀리거나 비면 '[hw-models]' 한 줄. "
             "validate.py 가 통과하면 hw-engine/state/shapes/LOG.md 에 한 단락(무엇을 어떤 자료로, 실물과 아직 다른 점)·STATE.md 를 고치고 "
             "docs(hardware) 로 커밋한다. 푸시는 하지 않는다. 무엇을 했는지 한두 줄로 보고한다."
             + _lane(HW_SHAPES_OWNS, HW_REQUESTS))),
    # 제품 사진 모으기 — 추측 대신 실제 사진을 계속 쌓아 AI 3D(사진 → 3D)·비교의 재료로. 방향(앞·뒤·옆…)별로 빈 곳을 채운다.
    # 사진은 내부 재료(catch_capture/var/ai3d/) — 커밋·공개하지 않는다. 새 방향이 채워지면 hw-engine/ai3d/run.py 로 3D 를 다시 만든다.
    Loop("hw-photos", "PC 하드웨어 — 제품 사진 모으기(AI 3D 재료)", "claude-loop", "any", "20분마다(repeat)", 48,
         "python -m automation.loops repeat hw-photos --every 20m", ["catch_capture/var/ai3d"],
         check="python -X utf8 hw-engine/ai3d/collect.py status",
         prompt=(
             "제품 사진 모으기 한 회차: hw-engine/3D.md 의 '사진 모으기' 절과 hw-engine/ai3d/collect.py 머리말을 읽는다. "
             "`python -X utf8 hw-engine/ai3d/collect.py status` 로 빈 방향(특히 left·right 옆모습)이 있는 제품을 보고, 없으면 "
             "`python -X utf8 hw-engine/validate.py --gaps` 12번 맨 앞(인기순) 제품을 새로 연다. 한 회차에 제품 2~3개. "
             "찾는 순서: 제조사 공식 제품 페이지·갤러리·보도자료·설명서 PDF → 같은 공식 이미지를 쓰는 판매처 상품 페이지(다나와 제외 — 가격·링크만 쓰는 규칙) → "
             "실물을 찍은 리뷰 기사(옆·브래킷·윗면 사진이 많다). **모델 번호가 같은 제품만** 넣는다(같은 브랜드 다른 모델·다른 색은 넣지 않는다 — 모양이 다르다). "
             "사진마다 `collect.py add <제품 id> <url> --source <출처> --page <글 주소>`, `sheet` 로 보고 `angle` 로 방향을 정한다(뒤집혀 찍혔으면 회전). "
             "받기를 막은 곳(403·봇 차단)은 우회하지 않는다. 사진이 없는 방향을 지어내거나 AI 로 만든 그림을 사진으로 넣지 않는다. "
             "새 방향이 채워진 제품은 `collect.py pick` 뒤 `python -X utf8 hw-engine/ai3d/run.py <제품 id> --fit <가장 긴 공식 치수 mm>` 를 돌린다(ComfyUI 가 바쁘면 다음 회차로). "
             "사진·3D·렌더는 catch_capture/var/ 에만 두고 커밋하지 않는다 — 커밋할 것이 없으면 커밋하지 않는다. 무엇을 모았는지(제품·방향·출처) 한두 줄로 보고한다.")),
    # AI 데이터센터 — 회사별 칩 수·금액·시장 조사. 매출·설비투자는 분기마다 바뀌어 90일이면 다시 본다.
    Loop("hw-datacenter", "AI 데이터센터·실무자 이야기", "claude-loop", "any", "분기 실적 뒤(주 1회면 충분)", 24 * 90,
         "/loop <prompt>", ["jd-viewer/public/hardware/datacenter.json", "jd-viewer/public/hardware/notes.json"],
         check="python -X utf8 hw-engine/validate.py --gaps", owns=HW_DC_OWNS, backlog="hw_datacenter",
         prompt=(
             "AI 데이터센터 레인 한 사이클: hw-engine/PROMPT.md 의 'AI 데이터센터 레인' 규칙 1~6 을 따른다. "
             "상태는 hw-engine/state/datacenter/STATE.md 에서 읽는다. 일감은 validate.py --gaps 의 10번이다 — "
             "확인 90일 넘은 섹션 → 1년 넘은 가동 데이터센터 → H100 환산이 빠진 회사 순으로 한 사이클 3~5개를 새 공시·보도로 바꾼다. 10번이 비면 11번(실무자 이야기 notes.json — 이야기가 없는 고성능 카드, 반년 넘은 이야기)을 한다: GitHub 토론·Puget·Hugging Face·제조사 문서처럼 읽고 링크할 수 있는 곳만, Reddit 은 robots.txt 가 막아 쓰지 않는다, 원문은 옮기지 말고 요약하며 핵심 숫자는 원문과 대조한다. "
             "숫자마다 출처 URL 과 공식·추정·계획 구분, 원문을 못 연 숫자는 넣지 않는다, 겹치는 행은 in_total:false, "
             "공식 사양이 없는 칩은 ratios 에 넣지 않는다. 고친 섹션의 checked 날짜를 오늘로. validate.py 가 통과하면 "
             "state/datacenter/LOG.md 에 한 단락, STATE.md 를 갱신하고 docs(hardware) 로 커밋한다. 푸시는 하지 않는다. "
             "무엇을 했는지 한두 줄로 보고한다."
             + _lane(HW_DC_OWNS, HW_REQUESTS))),
    # 인스타 키우기 — 알고리즘·경쟁 계정을 주마다 다시 보고 design-lab/GROWTH.md 를 고친다. 발행은 하지 않는다.
    Loop("insta-growth", "인스타 키우기 조사", "claude-loop", "any", "주 1회", 24 * 8,
         "/loop <prompt>", ["design-lab/GROWTH.md", "design-lab/planning/01-research/README.md"],
         owns=["design-lab/GROWTH.md", "design-lab/planning/01-research/"],
         prompt=(
             "인스타 키우기 조사 한 사이클: design-lab/GROWTH.md 를 읽고, 지난 조사 뒤에 나온 인스타그램 공식 발표"
             "(about.instagram.com·creators.instagram.com·Adam Mosseri)와 데이터 리포트(Buffer·Later·Hootsuite·Sprout)를 "
             "웹에서 찾는다. 경쟁 계정(@catch.job·@wantedjobs.kr·@codeit_kr 등) 프로필에서 새 시리즈·하이라이트·형식을 본다. "
             "모든 주장에 출처 URL, 추측 금지. 규칙이 바뀌었으면 본문을 고치고 '바뀐 것' 맨 위에 날짜와 한 단락을 더한다. "
             "다음 주에 만들 콘텐츠 후보 3개(데이터 출처와 사진 사용권까지)를 같은 단락에 적는다. "
             "그리고 실제로 터진 릴스를 한 회차 조사한다: design-lab/planning/01-research/method.md 대로 키워드 검색으로 "
             "릴스의 조회·길이·음원·캡션을 모아 data/ 에 CSV 로 남기고, README 의 '조사 회차' 에 한 회차를 더한 뒤 "
             "규칙 표(R…)·가설(H…)을 근거와 함께 고친다(규칙을 바꾸면 근거 회차를 적는다). 게시·댓글·팔로우 같은 "
             "계정 행동은 하지 않는다. docs(design-lab) 로 커밋하고 푸시는 하지 않는다. 무엇을 했는지 한두 줄로 보고한다."
             " 이 레인이 고치는 파일은 design-lab/GROWTH.md 와 design-lab/planning/01-research/ 뿐이다 — git add 도 이 경로만 준다.")),
    # 경쟁 계정·마케팅 전략 학습 — 채용·취업·직장인 큰 계정을 회차마다 2~3곳씩 보고, 전략을 점수로 견준다.
    Loop("insta-benchmark", "인스타 계정·전략 학습", "claude-loop", "any", "하루 1~2회(세션이 열려 있을 때)", 48,
         "/loop <prompt>", ["design-lab/planning/01-research/accounts.md", "design-lab/planning/01-research/strategies.md"],
         owns=["design-lab/planning/01-research/accounts.md", "design-lab/planning/01-research/strategies.md"],
         prompt=(
             "인스타 계정·전략 학습 한 회차: design-lab/planning/01-research/accounts.md 와 strategies.md 를 읽는다. "
             "① 계정: 채용·취업·직장인·개발자 쪽에서 팔로워가 많은 계정 2~3곳을 고른다(비교표에 없는 곳 먼저, 있던 곳은 30일 넘게 안 본 곳). "
             "로그인한 인스타 웹 탭에서 프로필(팔로워·게시물 수)과 최근 릴스·게시물의 조회·길이·형식·올리는 속도·시리즈 이름을 본다"
             "(검색 API 는 planning/01-research/method.md 대로; 429 가 나면 그 회차는 웹 검색 자료로 대신한다). "
             "비교표에 같은 칸으로 한 줄씩 채우고(본 날짜), '회차 기록' 에 한 단락을 더한다. "
             "② 전략: 웹에서 채용·교육·커리어 브랜드의 인스타 마케팅 사례와 인스타 공식 크리에이터 자료를 찾아, 새 전략이면 S 번호로 카드를 더하고 "
             "있던 전략이면 근거를 덧붙여 효과·맞음·비용 점수를 고친다 — 점수를 바꾸면 '바뀐 것' 에 날짜와 이유. "
             "모든 주장에 출처(계정 주소·URL·숫자), 추측은 '?' 로 표시. 글·그림·영상은 옮기지 않고 형식만 적는다. "
             "합계 상위 전략이 03-content.md 일감과 어긋나면 strategies.md '바뀐 것' 에 '03 반영 필요' 라고만 적는다(03 은 고치지 않는다). "
             "팔로우·좋아요·댓글·게시 같은 계정 행동은 하지 않는다. docs(design-lab) 로 커밋하고 푸시는 하지 않는다. "
             "무엇을 배웠는지 한두 줄로 보고한다. 이 레인이 고치는 파일은 위 두 파일뿐이다 — git add 도 이 경로만 준다.")),
    # 인스타 콘텐츠 개발 — planning/03 일감을 위에서부터 하나씩 규격(02)대로 만들고 점검(04)한다. 게시는 사람이 한다.
    Loop("insta-content", "인스타 콘텐츠 개발", "claude-loop", "any", "45분마다(세션이 열려 있을 때)", 24,
         "/loop 45m <prompt>", ["design-lab/planning/03-content.md"],
         owns=["design-lab/poster/", "design-lab/planning/03-content.md", "design-lab/planning/06-review.md",
               "design-lab/assets/", "design-lab/content/"],
         prompt=(
             "인스타 콘텐츠 개발 한 회차: design-lab/planning/README.md · 02-format.md · 03-content.md · 04-production.md 와 "
             "01-research/strategies.md(상위 전략과 '03 반영 필요' 줄)를 읽는다. strategies.md 에 '03 반영 필요' 가 있으면 먼저 03 의 "
             "기준·일감을 고친다(01-research 파일은 고치지 않는다 — 반영했다는 기록은 03 에 날짜로). 03 일감 표에서 '할 일' 중 맨 위 하나를 "
             "골라 02 규격(길이·첫 프레임·안전 여백·디자인)대로 만든다 — design-lab/poster/ 의 판·빌더를 쓰고, 없는 판 종류(예: 티어표)는 더한다. "
             "숫자는 만들 때 우리 데이터에서 다시 세고, 정규식으로 센 숫자는 원문 5건을 확인하며, 04 점검표를 모두 통과시킨다. "
             "결과는 out/series/<id>/ 에 영상·caption.txt 로 두고 찍은 장면을 직접 열어 본다. 03 일감 상태를 '제작(날짜·경로)' 로, "
             "06 성적표에 올리기 전 줄(길이·형식)을 더한다. '할 일' 이 2개 이하로 줄면 01-research 규칙과 우리 데이터로 새 일감 3개를 "
             "출처와 함께 더한다. 인스타 게시·팔로우·댓글 같은 계정 행동은 하지 않는다 — 다 만든 것은 보고에 '올릴 준비' 로 적는다. "
             "design-lab 테스트(python -m pytest tests)를 통과시키고 feat/docs(design-lab) 로 커밋, 푸시는 하지 않는다. "
             "무엇을 만들었는지 한두 줄로 보고한다. 고치는 곳은 design-lab/poster/ · assets/ · content/ · planning/03-content.md · "
             "planning/06-review.md 뿐이다 — git add 도 이 경로만 준다.")),
    # 메인 화면(/) 정보로 게시물 계속 만들기 — 형식을 돌려 가며(캐러셀·릴스·카드뉴스·쇼츠) 만들고 휴대폰 미리보기
    # 갤러리(Artifact)에 올린 뒤 인스타 대기열에 쌓는다. 계정 연결(accounts.json)·live 전에는 실제로 나가지 않는다.
    Loop("insta-feed", "메인 정보로 게시물 계속 만들기", "claude-loop", "mac", "자율(한 편씩 바로바로)", 6,
         "/loop <prompt>", ["design-lab/out/collections", "design-lab/out/series"],
         owns=["design-lab/out/", "design-lab/poster/"],
         prompt=(
             "메인 정보 게시물 한 편: ① 형식을 지난 편과 다르게 고른다(캐러셀 → 릴스 → 카드뉴스 → 쇼츠 순환). "
             "② 주제는 인터넷에서 지금 개발자 채용·IT 업계 이야기(뉴스·공식 발표)를 하나 찾고, 그걸 우리 메인 화면 데이터"
             "(http://127.0.0.1:8771/api/home — 신입·경력·오늘 뜬·인턴·중견중소·해외·업종별 TOP, 회사 카드)로 받쳐 인용한다. "
             "바깥 글은 요약·출처 URL 만, 원문을 옮기지 않는다. 숫자는 만들 때 우리 데이터에서 다시 센다. "
             "③ design-lab/poster/ 의 빌더로 만든다(collection render·reel·newscard·series; 파이썬은 catch_capture/.venv/bin/python). "
             "IT 직무가 아닌 공고·마감 지난 공고는 빼고, 찍은 장을 직접 열어 본다(8px 글자·빈 칸·잘린 글이면 고친다). "
             f"④ /private/tmp/claude-501/-Users-kwanhyun-jobseeker/7959caac-b8c4-4efc-b38c-a0153fe3f004/scratchpad/gallery/add_post.py 로 갤러리에 더하고(형식 이름: 캐러셀·릴스·카드뉴스·쇼츠, --source 에 인용 출처), "
             f"/private/tmp/claude-501/-Users-kwanhyun-jobseeker/7959caac-b8c4-4efc-b38c-a0153fe3f004/scratchpad/gallery/index.html 을 Artifact 로 같은 경로에 다시 올린다(files 에 새 파일만) — 사용자가 휴대폰으로 본다. "
             "⑤ 인스타 계정 연결 전에는 게시·팔로우 같은 계정 행동을 하지 않는다. 빌더를 고쳤으면 design-lab 테스트를 통과시키고 "
             "feat/fix(design-lab) 로 커밋, 푸시는 하지 않는다. 무엇을 만들었는지 한두 줄로 보고한다.")),
    # 터진 릴스 공부 — 회차마다 처음 보는 100만+ 릴스를 영상 장면·댓글까지 보고 기록, '이럴 땐 이렇게' 를 고친다.
    Loop("insta-reels", "터진 릴스 공부", "claude-loop", "any", "30분마다(세션이 열려 있을 때)", 24,
         "/loop 30m <prompt>", ["design-lab/planning/01-research/reels-study.md", "design-lab/planning/01-research/playbook.md"],
         owns=["design-lab/planning/01-research/reels-study.md", "design-lab/planning/01-research/playbook.md",
               "design-lab/planning/01-research/web-learning.md", "design-lab/planning/01-research/data/reels-study.jsonl"],
         prompt=(
             "터진 릴스 공부 한 회차: design-lab/planning/01-research/reels-study.md · playbook.md · web-learning.md · method.md('영상·댓글 받기')를 읽는다. "
             "① 먼저 웹에서 '릴스 조회수가 어떻게 나오나' 새 자료 1~2개를 찾는다 — 인스타 공식(about.instagram.com·creators.instagram.com·도움말·Mosseri) 우선, "
             "그다음 분석 리포트·국내 가이드. web-learning.md 의 공식/리포트 칸에 더하고(공식은 원문 짧게 인용, 리포트 숫자는 '?'), "
             "'우리가 본 것과 맞나' 표에 대조 한 줄(맞음/어긋남). ② 그다음 릴스: "
             "reels-study.md·teardown.md 에 없는 100만+ 릴스 4~6편을 고른다 — data/reels-1m-2026-10-02-links.csv 의 남은 것과 새 키워드 검색에서, "
             "갈래가 겹치지 않게(돈 표·콩트·브이로그·인터뷰·실촬영·공식 계정·개발자). method.md 절차대로 수신기(research.reelstudy serve)를 띄우고, "
             "인스타 탭에서 숫자·캡션·음원·댓글 40여 개를 모아 수신기로 넘긴 뒤 frames --clean 으로 장면표를 만든다(영상은 지운다). "
             "편마다 장면표를 직접 열어 보고 댓글을 좋아요 순으로 읽어, reels-study.md 에 회차를 더한다: 링크·숫자(좋아요율)·길이·소리·"
             "장면 순서(0~1.5초 훅/첫 변화/가운데/끝)·공감 장면·댓글은 왜 쓰나(분류 C…, 새 이유면 기호를 더한다)·우리에게 주는 것. "
             "data/reels-study.jsonl 에 편마다 한 줄. 두 편 이상 같은 결과면 playbook.md 의 줄을 더하거나 '?' 를 떼고, 반대 사례면 고친다(근거 편을 단다). "
             "댓글 원문은 짧게 요약하고 길게 옮기지 않는다. 팔로우·좋아요·댓글 같은 계정 행동은 하지 않는다. 끝나면 탭을 인스타 프로필로 되돌리고 수신기를 끈다. "
             "docs(design-lab) 로 커밋, 푸시는 하지 않는다. 무엇을 배웠는지 한두 줄로 보고한다. "
             "웹에서 배운 것과 릴스에서 본 것이 같은 방향이면 playbook 의 근거에 둘 다 단다. "
             "고치는 파일은 reels-study.md · playbook.md · web-learning.md · data/reels-study.jsonl 뿐이다 — git add 도 이 경로만 준다.")),
    # 디자인 에이전트 — 모으기(①)·교훈(②)·시안(③)만 한다. 판정(④)·점수(⑤)는 사람이 8780 /design 에서 매긴다.
    # 디자인 판단은 .py·.json 이 아니라 DB(016 design_*)의 교훈과 점수로 쌓인다.
    Loop("design-agent", "디자인 에이전트(카드뉴스 코너)", "claude-loop", "any", "하루 1회(세션이 열려 있을 때)", 48,
         "/loop <prompt>", ["design-lab/research/design-rounds.jsonl"],
         check="cd design-lab && python -m agent status && python -m agent eval",
         owns=["design-lab/agent/", "design-lab/evals/", "design-lab/poster/corners.py", "design-lab/poster/direction.py",
               "design-lab/assets/photos/season/", "design-lab/research/", "design-lab/tests/test_agent_knobs.py",
               "design-lab/tests/test_cover_checks.py", ".claude/skills/card-cover/"],
         prompt=(
             "디자인 에이전트 한 회차 — `.claude/skills/design-round/SKILL.md` 를 읽고 그 순서 그대로 한다. "
             "표지는 card-cover 스킬, 교훈을 더할 때는 writing-design-lessons 스킬(검사 먼저 — RED → GREEN)을 따른다. "
             "판정·점수·릴리즈는 사람 몫이라 매기지 않는다. 게시·팔로우·댓글 같은 계정 행동도 하지 않는다. 푸시하지 않는다.")),
    # 커리어 경로 — 개발자 합격·이직·전환 경험담을 모아 '어떤 길로 어디에 갔나'를 센다(뷰어 학습 › 취업후기, noindex).
    # 데이터는 var/careers/ 와 정본 DB(career_*, 019)에 쌓이고 커밋하지 않는다. 사람이 아니라 경로를 모은다(careers/__init__.py).
    # 사람 없이 계속 돈다 — 검색어는 cycle._auto_queries 가 보고서 빈칸·직무·경로·연도 틀로 만들고, 회차 끝에 DB 에 쓴다.
    # 아래 prompt 는 사람이 검색어를 더 다양하게 넣고 싶을 때 한 번 돌리는 덤이다(`loops run careers`).
    Loop("careers", "커리어 경로 수집(취업후기)", "task", "windows", "상주(--forever, 회차 사이 60초)", 6,
         "jobseeker-careers → careers.cycle --forever --queries 80", ["catch_capture/var/careers/report.json"],
         check="cd catch_capture && python -m careers.report",
         owns=["catch_capture/var/careers/"],
         prompt=(
             "커리어 경로 수집 한 회차. catch_capture 폴더에서: "
             "① `python -m careers.cycle --queries 40` 을 돌린다(검색어 대기열 한 조각 수집 → 새 글 추출 → 보고서). "
             "② `var/careers/report.json` 의 gaps(후기 없는 회사·얇은 직무)와 transitions 를 읽고, 아직 안 쓴 다양한 검색어 "
             "10~20개를 만든다 — 회사 약칭·영문명·팀 이름(예: '토스뱅크 서버', 'Coupang 합격'), 직무 전환(퇴직 공무원 개발자, "
             "디자이너에서 프론트엔드), 경로(병역특례 후기, 전문연, 고졸 개발자 취업, 30대 개발자 전향), 불합격·탈락 회고. "
             "`var/careers/queue.json` 의 pending·done 에 이미 있는 것은 빼고 `python -m careers.cycle --add ...` 로 넣는다. "
             "②-b 회사 GitHub: 공고가 많은데 `var/careers/github_orgs.json` 에 verified 가 없는 한글 이름 회사 몇 곳을 골라, "
             "그 회사가 공식으로 쓰는 GitHub 조직 login 을 회사 기술 블로그·채용 페이지의 링크에서 확인한 경우에만 "
             "`var/careers/github_seed.json` 에 {\"회사명\": [[login], [도메인 단서]]} 로 더한다(짐작으로 넣지 않는다). "
             "회사 조직만 본다 — 직원 개인 GitHub 계정은 찾거나 기록하지 않는다. "
             "해외 회사 경로(한국에서 해외로, 해외 개발자의 취업·전환 — dev.to 는 cycle 이 태그로 받는다)도 검색어에 섞는다. "
             "③ 출처 원칙: velog·dev.to(robots 허용·공개 API)와 사람이 넣은 inbox 만 쓴다. brunch·medium 은 AI 수집을 막아 두었고, "
             "인스타그램·페이스북·링크드인·블라인드·잡플래닛은 자동으로 긁지 않는다(약관). 글쓴이를 다른 계정과 엮거나 개인을 추적하지 않는다. "
             "코드를 고치지 않고 커밋·푸시하지 않는다. 경험담 수·새로 넣은 검색어를 한두 줄로 보고한다.")),
]

REGISTRY.append(
    Loop("careers-api", "뷰어 API 8771(윈도우)", "task", "windows", "상주(로그온 때)", 0,
         "jobseeker-viewer-api → backend: python -m app.main",
         note="취업후기(/careers)를 이 PC 에서 보려고 띄운다. CAREERS_KEY 는 install-windows-tasks.ps1 -CareersKey 로 준다."))

REGISTRY.append(
    Loop("dokchi", "독취사 합격·지원 스펙 수집", "task", "windows", "4시간마다(회차당 15건, 새 글 + 옛 쪽)", 12,
         "jobseeker-dokchi → catch_capture: python -m careers.dokchi loop",
         outputs=["catch_capture/var/careers/dokchi_specs.jsonl"],
         check="cd catch_capture && python -m pytest -q tests/test_dokchi.py",
         note="사용자 계정으로 로그인한 전용 크롬(var/careers/dokchi-chrome, 9334)으로 읽기만. 칸 값만(원문·닉네임·학교 이름 없음), "
              "합/불 투표는 집계 숫자만(dokchi_polls.jsonl). 데이터랩(무단 재가공 금지)은 읽지 않는다. 로그인 풀리면 "
              "python -m careers.dokchi login. 작업 등록은 catch_capture/careers/install-dokchi-task.ps1."))
REGISTRY.append(
    Loop("ai-check-learn", "AI 검사 줄 종류 학습 8777", "task", "windows", "30분마다 한 회차(상주)", 3,
         "jobseeker-aicheck-learn → backend: python -m ai_check_learn.main loop 30  (+ jobseeker-aicheck-console: main serve)",
         outputs=["backend/var/ai_check_learn/index.html"],
         check="cd backend && python -m pytest -q tests/test_ai_check_learn.py",
         note="공고 줄을 확인 가능 요건·면접에서 확인·요건 아님으로 나누는 분류기를 로컬 qwen3:14b 라벨로 회차마다 다시 학습, "
              "회사 묶음 시험에서 나을 때만 교체. 사람 판정은 var/ai_check_learn/human.jsonl. 서류 통과율 보정(passrate)은 "
              "동의 회원의 지원 결과 200건 전까지 잠김. 작업 등록은 backend/ai_check_learn/install-windows-tasks.ps1."))
REGISTRY.append(
    Loop("verdict-learn", "서류 판정 자율 학습(AI 채점자)", "claude-loop", "any", "30분마다(repeat — 윈도우 작업)", 3,
         "jobseeker-verdict-learn → python automation/loops.py repeat verdict-learn --every 30m",
         outputs=["backend/var/ai_check_learn/verdict_rounds.jsonl"],
         check="cd backend && python -m ai_check_learn.verdict_learn status",
         # 채점 뒤: 러너가 backend venv 로 학습(시험 쌍에서 나을 때만 채택)하고 다음 회차 쌍을 뽑는다.
         after={"cwd": "backend", "args": ["-m", "ai_check_learn.verdict_learn", "cycle"]},
         note="판정을 만드는 쪽(규칙·로컬 qwen3)과 다른 모델이 회사를 웹으로 조사해 이력서×공고 쌍에 high/mid/low 를 단다. "
              "모델은 아직 회원 화면에 쓰지 않는다(그림자). 작업 등록은 backend/ai_check_learn/install-windows-tasks.ps1.",
         prompt=(
             "서류 판정 채점 한 회차. 너는 독립된 시니어 기술 채용 담당자다. backend/var/ai_check_learn/verdict_todo.jsonl 의 줄마다 "
             "{key, resume, job} 이 있다. 줄마다 이 이력서가 이 회사의 이 공고 서류 전형을 통과할지 정한다. "
             "① 공고 본문의 필수 조건(연차·필수 기술/도메인·학력·신입 가능·자격·언어)과 우대, 제목의 직급을 읽는다(연차는 본문 기준). "
             "② 회사를 웹으로 2~4번 조사한다(채용 페이지·기술 블로그·규모·하는 일). 검색어에 이력서 내용·개인 정보를 넣지 않는다. "
             "③ 그 회사 채용팀처럼 고른다: high 통과 가능성 높음 · mid 경계 · low 탈락 가능성 높음(필수 조건 미달·직무 불일치는 대개 low, "
             "mid 는 정말 갈릴 때만). 교육과정(수강생 모집)이면 low 로 두고 이유에 적는다. "
             "결과는 backend/var/ai_check_learn/verdict_ai.jsonl 끝에 줄마다 한 줄씩 덧붙인다(있던 줄은 고치거나 지우지 않는다): "
             "{\"key\": 그대로, \"band\": \"high\"|\"mid\"|\"low\", \"confidence\": 0~1, \"reasons\": [한국어 2~4개], "
             "\"company_notes\": 한두 문장, \"sources\": [실제로 쓴 URL], \"judge\": 모델 이름}. "
             "우리 판정을 보지 않는다 — verdict_gold.csv·verdict_pool.jsonl·verdict_model.json·verdict_rounds.jsonl·compose_runs 는 열지 않는다. "
             "코드를 고치지 않고 커밋하지 않는다. 학습은 회차가 끝나면 러너가 돌린다. 몇 쌍을 어떻게 판정했는지 한두 줄로 보고한다.")))
REGISTRY.append(
    Loop("review-worker", "이력서 문장 AI 점검 워커", "task", "windows", "상주(대기열에서 한 건씩)", 0,
         "jobseeker-review-worker → backend: python -m app.features.resume_review.worker",
         note="app_review_job 대기열. 로그 backend/var/ai_workers/review-worker.log. 작업 등록은 "
              "backend/ai_check_learn/install-windows-tasks.ps1."))
REGISTRY.append(
    Loop("gap-ideas", "공고 줄 길잡이·프로젝트 AI 초안 워커", "task", "windows", "상주(대기열에서 한 건씩)", 0,
         "jobseeker-gap-ideas → backend: python -m app.features.resume_gap.ideas",
         note="app_gap_idea 대기열(prompt_ver i… 프로젝트 초안, lg… 줄 길잡이). 로그 backend/var/ai_workers/gap-ideas.log. "
              "2026-12-10 부터 손으로 띄운 프로세스가 죽어 대기열이 멈췄던 일로 작업으로 옮겼다."))

BY_KEY = {l.key: l for l in REGISTRY}


# ── 남은 일감 ────────────────────────────────────────────────────────

def _norm(s: str) -> str:
    return "".join(s.split()).lower()


def _hit(name: str, rule: dict) -> bool:
    """hw-engine/validate.py·뷰어 offerMatches 와 같은 규칙 — 'A|B' 는 둘 중 하나"""
    has = lambda t: any(_norm(x) in name for x in t.split("|"))
    return all(has(t) for t in rule.get("must", [])) and not any(has(t) for t in rule.get("not", []))


def _hw_models_backlog() -> str | None:
    """분류별 '스펙 조사 전 매물' 수 — 그날 다나와 매물 중 어느 제품(models/)에도 안 걸린 것"""
    hw = PUBLIC / "hardware"
    try:
        parts = json.loads((hw / "parts.json").read_text(encoding="utf-8")).get("parts", [])
        book = json.loads((hw / "prices.json").read_text(encoding="utf-8")).get("parts", {})
    except (OSError, ValueError):
        return None
    left: dict[str, int] = {}
    for p in parts:
        if p.get("category") == "cpu":  # CPU 는 제품이 없다 — 판매 형태로 갈린다
            continue
        offers = (book.get(p["id"]) or {}).get("offers") or []
        try:
            models = json.loads((hw / "models" / f"{p['id']}.json").read_text(encoding="utf-8")).get("models", [])
        except (OSError, ValueError):
            models = []
        n = sum(1 for o in offers if not any(_hit(_norm(o["name"]), m.get("match") or {}) for m in models))
        if n:
            left[p["category"]] = left.get(p["category"], 0) + n
    if not left:
        return "스펙 조사 전 매물 없음"
    return "스펙 조사 전 매물 " + " · ".join(f"{c} {n}" for c, n in sorted(left.items(), key=lambda kv: -kv[1]))


def _hw_datacenter_backlog() -> str | None:
    """AI 데이터센터 — 확인 90일 넘은 섹션 수 · 1년 넘은 가동 데이터센터 수 (validate.py --gaps 10번과 같은 기준)"""
    try:
        d = json.loads((PUBLIC / "hardware" / "datacenter.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    now = datetime.now()

    def days(s: str | None) -> int | None:
        if not s:
            return None
        s = s if len(s) >= 10 else (s + "-01" if len(s) == 7 else s + "-01-01")
        try:
            return (now - datetime.strptime(s[:10], "%Y-%m-%d")).days
        except ValueError:
            return None

    checked = d.get("checked") or {}
    old_sec = sum(1 for k in ("clusters", "ratios", "money", "market", "fx") if (a := days(checked.get(k))) is None or a > 90)
    old_dc = sum(1 for c in d.get("clusters", []) if c.get("status") == "operational" and c.get("in_total", True) and (days(c.get("as_of")) or 0) > 365)
    return f"섹션 {old_sec} · 데이터센터 {old_dc}"


def _roles_progress() -> dict | None:
    """직무 역설계 — 풀이 수 / (풀이 + 남은 후보), 지금 쓰는 중, 오늘 회차·비용."""
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("roles_validate", ROOT / "engine" / "roles" / "validate.py")
        v = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(v)
        items = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(v.DIR.glob("*.json"))]
        items = [d for d in items if d.get("jobs")]
        left = len(v.candidates(items, v.load_jobs()))
        busy = len(v.claimed())
    except Exception:  # noqa: BLE001
        return None
    today = datetime.now().date().isoformat()
    runs = cost = ok = 0
    try:
        from automation.loop_runner import RUN_DIR
        for ln in (RUN_DIR / "role-engine" / "runs.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(ln)
            if (r.get("started") or "").startswith(today) and not r.get("skipped"):
                runs += 1
                ok += 1 if r.get("ok") else 0
                cost += r.get("cost_usd") or 0
    except (OSError, ValueError):
        pass
    jobs = sum(len(d["jobs"]) for d in items)
    return {"done": len(items), "total": len(items) + left, "busy": busy, "jobs": jobs,
            "today_runs": runs, "today_ok": ok, "today_cost": round(cost, 2),
            "text": f"풀이 {len(items)}개(공고 {jobs}건) · 남은 후보 {left:,}건 · 쓰는 중 {busy} · 오늘 {ok}/{runs}회 ${cost:.1f}"}


def _roles_backlog() -> str | None:
    p = _roles_progress()
    return p["text"] if p else None


def _hw_shapes_backlog() -> str | None:
    """3D 모양이 없는 제품 수 — models/ 의 제품 중 shapes/ 에 없는 것"""
    hw = PUBLIC / "hardware"
    have, total = 0, 0
    for mf in (hw / "models").glob("*.json"):
        if mf.stem.startswith(("cpu-", "ssd-", "hdd-")):
            continue
        mids = {m["id"] for m in json.loads(mf.read_text(encoding="utf-8")).get("models", [])}
        sf = hw / "shapes" / mf.name
        done = set(json.loads(sf.read_text(encoding="utf-8")).get("shapes", {})) if sf.exists() else set()
        total += len(mids)
        have += len(mids & done)
    return f"3D 모양 {have}/{total} 제품" if total else None


BACKLOG = {"hw_models": _hw_models_backlog, "hw_shapes": _hw_shapes_backlog, "hw_datacenter": _hw_datacenter_backlog, "roles": _roles_backlog}
PROGRESS = {"roles": _roles_progress}


# ── 상태 ─────────────────────────────────────────────────────────────

def _mtime(rel: str) -> datetime | None:
    p = ROOT / rel
    if not p.exists():
        return None
    if p.is_dir():
        ts = [f.stat().st_mtime for f in p.rglob("*") if f.is_file()]
        return datetime.fromtimestamp(max(ts)) if ts else None
    return datetime.fromtimestamp(p.stat().st_mtime)


def _last_commit(paths: list[str]) -> str | None:
    """git 이 기억하는 마지막 갱신 — 파일 시각은 체크아웃만 해도 바뀌어서 claude-loop 은 이걸 본다."""
    if not paths or not shutil.which("git"):
        return None
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%cI", "--", *paths],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        return out or None
    except Exception:
        return None


def _launchd_alive(label: str) -> bool | None:
    if not shutil.which("launchctl"):
        return None  # 맥이 아니다 — 모른다
    try:
        r = subprocess.run(["launchctl", "list", label], capture_output=True, text=True, timeout=5)
        return r.returncode == 0
    except Exception:
        return None


def _task_alive(name: str) -> bool | None:
    """윈도우 작업 스케줄러의 작업이 돌고 있나. 윈도우가 아니면 모른다(None)."""
    if not shutil.which("schtasks"):
        return None
    try:
        r = subprocess.run(["schtasks", "/query", "/tn", name, "/fo", "csv", "/nh"], capture_output=True, timeout=5)
        out = r.stdout.decode("utf-8", "replace") + r.stdout.decode("cp949", "replace")
        return r.returncode == 0 and ("Running" in out or "실행 중" in out)
    except Exception:
        return None


def status(l: Loop) -> dict:
    last = None
    if l.kind == "claude-loop":
        c = _last_commit(l.outputs)
        last = datetime.fromisoformat(c).replace(tzinfo=None) if c else None
    else:
        ts = [t for t in (_mtime(o) for o in l.outputs) if t]
        last = max(ts) if ts else None
    age_h = (datetime.now() - last).total_seconds() / 3600 if last else None
    alive = (_launchd_alive(l.run.split(" ")[0]) if l.kind == "launchd"
             else _task_alive(l.run.split(" ")[0]) if l.kind == "task" else None)
    if l.kind in ("launchd", "task") and alive is False:
        state = "stopped"
    elif l.stale_hours and age_h is not None and age_h > l.stale_hours:
        state = "stale"
    elif age_h is None and l.outputs:
        state = "unknown"
    else:
        state = "ok"
    try:
        progress = PROGRESS[l.backlog]() if l.backlog in PROGRESS else None
        backlog = progress["text"] if progress else (BACKLOG[l.backlog]() if l.backlog else None)
    except Exception:
        progress, backlog = None, None
    run = None
    if l.kind == "claude-loop":
        from automation.loop_runner import last_run
        r = last_run(l.key)
        run = {k: r.get(k) for k in ("started", "ok", "exit", "seconds", "cost_usd", "summary", "skipped")} if r else None
    return {**asdict(l), "backlog": backlog, "progress": progress, "last_run": run,
            "last": last.isoformat(timespec="minutes") if last else None,
            "age_hours": round(age_h, 1) if age_h is not None else None, "launchd_alive": alive, "state": state}


def status_all() -> list[dict]:
    return [status(l) for l in REGISTRY]


def main(argv: list[str]) -> int:
    # 윈도우 콘솔(cp949)이 회차 요약의 한글 밖 글자(é 등)를 못 찍어 러너가 죽었다 — 못 찍는 글자는 ? 로.
    for s in (_sys.stdout, _sys.stderr):
        try:
            s.reconfigure(errors="replace")
        except AttributeError:
            pass
    cmd = argv[0] if argv else "list"
    if cmd == "list":
        rows = status_all()
        for r in rows:
            age = f"{r['age_hours']}h" if r["age_hours"] is not None else "-"
            print(f"{r['state']:<8} {r['kind']:<12} {r['key']:<16} {r['cadence']:<34} 마지막 {r['last'] or '-':<17} ({age})  {r['name']}")
        return 0
    if cmd in ("show", "prompt"):
        if len(argv) < 2 or argv[1] not in BY_KEY:
            print(f"키: {', '.join(BY_KEY)}")
            return 2
        l = BY_KEY[argv[1]]
        if cmd == "prompt":
            if not l.prompt:
                print(f"{l.key} 는 /loop 로 돌지 않는다({l.kind}) — {l.run}")
                return 1
            print(l.prompt)
            return 0
        print(json.dumps(status(l), ensure_ascii=False, indent=2))
        return 0
    if cmd in ("run", "repeat"):
        if len(argv) < 2 or argv[1] not in BY_KEY:
            print(f"키: {', '.join(k for k, l in BY_KEY.items() if l.prompt)}")
            return 2
        from automation import loop_runner as lr
        l = BY_KEY[argv[1]]
        opt = lambda name, d=None: argv[argv.index(name) + 1] if name in argv else d   # noqa: E731
        timeout_s = lr.parse_every(opt("--timeout", "45m"))
        if cmd == "run":
            rec = lr.run_once(l, ROOT, timeout_s, dry_run="--dry-run" in argv)
            return 0 if rec.get("ok") or rec.get("dry_run") or rec.get("skipped") else 1
        times = opt("--times")
        workers = int(opt("--workers", "1"))
        if workers > 1:
            # --first: 이미 도는 러너 옆에 일꾼을 더 붙일 때 번호를 이어 간다(잠금이 겹치지 않게)
            lr.repeat_parallel(l, ROOT, workers, lr.parse_every(opt("--every", "20m")), int(times) if times else None, timeout_s,
                               first=int(opt("--first", "1")))
        else:
            lr.repeat(l, ROOT, lr.parse_every(opt("--every", "20m")), int(times) if times else None, timeout_s)
        return 0
    if cmd == "status":
        print(json.dumps(status_all(), ensure_ascii=False, indent=None if "--json" in argv else 2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(_sys.argv[1:]))
