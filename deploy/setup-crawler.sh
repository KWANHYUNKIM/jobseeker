#!/usr/bin/env bash
# 크롤 파이프라인을 이 머신에 설치한다 — venv + Playwright + launchd 주기 실행.
#
#   ./deploy/setup-crawler.sh               # 설치만 (스케줄 등록 안 함)
#   ./deploy/setup-crawler.sh --schedule    # 설치 + launchd 주기 실행 등록
#   ./deploy/setup-crawler.sh --reschedule  # 등록된 plist 만 최신 기본값으로 갱신
#   ./deploy/setup-crawler.sh --uninstall   # 스케줄 해제
#
# 크롤러는 컨테이너가 아니라 네이티브로 돈다. Playwright 가 실제 브라우저를
# 띄우고 사이트마다 봇 탐지를 우회해야 해서, 컨테이너 안의 헤드리스 환경보다
# 호스트에서 도는 쪽이 안정적이다. paths.py 와 refresh-data.sh 도
# catch_capture/.venv 를 전제로 하고 있다.
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

ROOT="${ROOT:-$HOME/jobseeker}"
CATCH="$ROOT/catch_capture"
VENV="$CATCH/.venv"
LABEL="com.jobseeker.crawler"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

# 크롤 주기·규모.
#
# 여기를 단일 키워드("개발자")로 두면 안 된다. run_cycle 은 키워드가 하나면
# all_통합_* 을 만들지 않고 all_개발자_* 만 남기는데, refresh-data.sh 는 통합
# 폴더가 없으면 그 단일 키워드 폴더로 폴백하고 enrich_jobs.py 는 그 폴더 하나로
# public/all_jobs_enriched.json 을 통째 덮어쓴다. 2026-08-17 에 이 조합으로
# 누적 10,275건이 25건으로 교체됐다(refresh-data.sh 의 급감 가드가 2차 방어선).
# 뒤의 여섯(임베디드~SI개발자)은 2026-09-28 에 더했다. 현실 점검(agent_mcp market_check)을 돌려 보니
# 임베디드 신입 공고가 전국에 9건뿐이었다 — 자리가 없는 게 아니라 이 목록에 그 말이 없어서 안 긁혔다.
# 신입·SI·C# 도 같은 이유다. '신입'·'SI'·'QA' 처럼 개발 밖 공고까지 끌어오는 말은 피했다
# (aggregate 는 직군으로 거르지 않는다).
KEYWORD="${CRAWL_KEYWORD:-개발자,프론트엔드,백엔드,풀스택,안드로이드,iOS,데이터엔지니어,데이터분석,머신러닝,AI,데브옵스,클라우드,플랫폼엔지니어,SRE,보안,자바,파이썬,자바스크립트,리액트,노드,임베디드,펌웨어,C#,컴퓨터비전,신입개발자,SI개발자}"
COUNT="${CRAWL_COUNT:-50}"
# 키워드 26개 × 5사이트라 한 사이클이 40분 안팎이다. launchd 는 실행 중인 job 을
# 중복 기동하지 않지만, 주기는 실제 소요에 맞춰 1시간으로 둔다.
INTERVAL="${CRAWL_INTERVAL:-3600}"

# 마감 재확인 — 크롤과 떼어 따로 돈다. 크롤 사이클 끝의 400건(시간당)만으로는
# 모집중 9천여 건을 하루에 한 바퀴 돌기 빠듯했고, 크롤이 실패하면 재확인도 같이
# 멈춰 '들어가 보니 채용 종료'인 공고가 쌓였다. auto_crawl 의 "대기 중 10분마다"
# 루프는 데몬(start) 모드에만 있어서 launchd(once) 로 도는 여기서는 한 번도 안 돌았다.
# 원장은 close_check 가 잠그므로 크롤 쪽 재확인과 겹치면 뒤에 온 쪽이 건너뛴다.
CC_LABEL="com.jobseeker.closecheck"
CC_PLIST="$HOME/Library/LaunchAgents/$CC_LABEL.plist"
CC_INTERVAL="${CLOSE_CHECK_INTERVAL:-600}"
CC_LIMIT="${CLOSE_CHECK_LIMIT:-100}"

# 컴퓨터 알바 모음 마감 확인 — 위 closecheck 의 알바판. 크롤 회차 끝에서도 새 공고 수집과
# 출처마다 모집중 재확인을 하지만, 회차(1시간) 사이에 사람을 구해 닫힌 공고가 그만큼 늦게 닫힌다.
# 새 공고는 받지 않고 출처마다 재확인만 한다(crawl_alba --check). 회차 쪽과는 alba.lock 을 나눠 써서
# 겹치면 뒤에 온 쪽이 건너뛴다.
AC_LABEL="com.jobseeker.albacheck"
AC_PLIST="$HOME/Library/LaunchAgents/$AC_LABEL.plist"
AC_INTERVAL="${ALBA_CHECK_INTERVAL:-1800}"
AC_LIMIT="${ALBA_CHECK_LIMIT:-60}"

log()  { printf '\033[1;34m▶\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m✗\033[0m %s\n' "$*" >&2; exit 1; }

# ── 언인스톨 ───────────────────────────────────────────────
if [ "${1:-}" = "--uninstall" ]; then
  log "스케줄 해제"
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || launchctl unload -w "$PLIST" 2>/dev/null || true
  rm -f "$PLIST"
  launchctl bootout "gui/$(id -u)/$CC_LABEL" 2>/dev/null || true
  rm -f "$CC_PLIST"
  launchctl bootout "gui/$(id -u)/$AC_LABEL" 2>/dev/null || true
  rm -f "$AC_PLIST"
  log "해제 완료 (venv 와 데이터는 그대로 둔다)"
  exit 0
fi

[ -d "$CATCH" ] || die "catch_capture 가 없습니다: $CATCH"

# ── 옛 cron 경로 정리 ──────────────────────────────────────
# launchd(once) 이전에는 crontab 이 매시 `auto_crawl start`(자체 데몬, 키워드 20개)를
# 띄웠다(automation/install-auto-crawl-cron.sh — 지금은 지웠다). 그 줄이 남아 있으면
# launchd 크롤과 데몬 크롤이 같이 돈다(once 는 데몬의 PID 파일을 보지 않는다).
drop_legacy_cron() {
  command -v crontab >/dev/null 2>&1 || return 0
  local cur
  cur="$(crontab -l 2>/dev/null || true)"
  if printf '%s
' "$cur" | grep -q 'jobseeker-auto-crawl'; then
    printf '%s
' "$cur" | grep -v 'jobseeker-auto-crawl' | crontab -
    warn "옛 crontab(jobseeker-auto-crawl) 줄을 지웠다 — 이제 크롤은 launchd 하나만 돈다"
    "$VENV/bin/python" -m automation.auto_crawl stop >/dev/null 2>&1 || true
  fi
}
drop_legacy_cron

# ── plist 생성·적용 ────────────────────────────────────────
# 아래 두 함수는 --schedule 과 --reschedule 이 함께 쓴다. plist 내용을 한 곳에서만
# 만들어야 두 경로가 갈라지지 않는다.
write_plist() {  # $1 = 쓸 경로
  cat > "$1" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>

  <!-- 자체 데몬(start)이 아니라 1회 실행(once)을 launchd 가 주기로 돌린다.
       PID 파일 관리가 사라지고, 한 사이클이 주기보다 길어져도 launchd 가
       같은 job 을 중복 실행하지 않는다. -->
  <key>ProgramArguments</key>
  <array>
    <string>$VENV/bin/python</string>
    <string>-m</string>
    <string>automation.auto_crawl</string>
    <string>once</string>
    <string>$KEYWORD</string>
    <string>$COUNT</string>
  </array>

  <key>WorkingDirectory</key>
  <string>$CATCH</string>

  <key>EnvironmentVariables</key>
  <dict>
    <!-- launchd 는 로그인 셸 PATH 를 주지 않는다. 크롤러가 git/docker 를 부르므로 필요. -->
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>PYTHONUNBUFFERED</key>
    <string>1</string>
  </dict>

  <key>StartInterval</key>
  <integer>$INTERVAL</integer>

  <!-- 등록 즉시 크롤하지 않는다. 첫 실행은 한 주기 뒤. -->
  <key>RunAtLoad</key>
  <false/>

  <key>StandardOutPath</key>
  <string>$HOME/Library/Logs/jobseeker-crawler.out.log</string>
  <key>StandardErrorPath</key>
  <string>$HOME/Library/Logs/jobseeker-crawler.err.log</string>
</dict>
</plist>
PLIST_EOF
  plutil -lint "$1" >/dev/null || die "plist 문법 오류"
}

reload_plist() {
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || die "launchd 등록 실패"
}

# 마감 재확인 plist. 크롤과 달리 등록 즉시 한 번 돈다 — 맥이 켜지자마자 밀린
# 재확인부터 따라잡게.
write_cc_plist() {  # $1 = 쓸 경로
  cat > "$1" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$CC_LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$VENV/bin/python</string>
    <string>-m</string>
    <string>pipeline.close_check</string>
    <string>--limit</string>
    <string>$CC_LIMIT</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$CATCH</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>PYTHONUNBUFFERED</key>
    <string>1</string>
  </dict>
  <key>StartInterval</key>
  <integer>$CC_INTERVAL</integer>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$HOME/Library/Logs/jobseeker-closecheck.out.log</string>
  <key>StandardErrorPath</key>
  <string>$HOME/Library/Logs/jobseeker-closecheck.err.log</string>
</dict>
</plist>
PLIST_EOF
  plutil -lint "$1" >/dev/null || die "closecheck plist 문법 오류"
}

# 기본값이 바뀌었을 때만 다시 등록한다. 도는 중에 bootout 돼도 close_check 는
# 25건마다 원장을 저장하므로 잃는 건 마지막 몇 건뿐이다.
sync_cc_plist() {
  local tmp
  tmp="$(mktemp -t jobseeker-closecheck-plist)"
  write_cc_plist "$tmp"
  if [ -f "$CC_PLIST" ] && cmp -s "$tmp" "$CC_PLIST"; then
    rm -f "$tmp"
    log "마감 재확인 스케줄 최신 상태"
    return
  fi
  mv "$tmp" "$CC_PLIST"
  launchctl bootout "gui/$(id -u)/$CC_LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$CC_PLIST"
  launchctl print "gui/$(id -u)/$CC_LABEL" >/dev/null 2>&1 || die "closecheck launchd 등록 실패"
  log "마감 재확인 등록 — ${CC_INTERVAL}초마다 ${CC_LIMIT}건 ($CC_LABEL)"
}

# 컴퓨터 알바 마감 확인 plist — closecheck 와 같은 꼴. 등록 즉시 한 번 돈다.
# (예전 plist 는 crawl_daangn_alba 를 불렀다 — 그 입구는 crawl_alba 로 넘기는 껍데기로 남아 있고,
# 이 스크립트를 다시 돌리면 아래 내용이 달라 새로 깐다.)
write_ac_plist() {  # $1 = 쓸 경로
  cat > "$1" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$AC_LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$VENV/bin/python</string>
    <string>-m</string>
    <string>crawlers.crawl_alba</string>
    <string>--check</string>
    <string>--recheck</string>
    <string>$AC_LIMIT</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$CATCH</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>PYTHONUNBUFFERED</key>
    <string>1</string>
  </dict>
  <key>StartInterval</key>
  <integer>$AC_INTERVAL</integer>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$HOME/Library/Logs/jobseeker-albacheck.out.log</string>
  <key>StandardErrorPath</key>
  <string>$HOME/Library/Logs/jobseeker-albacheck.err.log</string>
</dict>
</plist>
PLIST_EOF
  plutil -lint "$1" >/dev/null || die "albacheck plist 문법 오류"
}

sync_ac_plist() {
  local tmp
  tmp="$(mktemp -t jobseeker-albacheck-plist)"
  write_ac_plist "$tmp"
  if [ -f "$AC_PLIST" ] && cmp -s "$tmp" "$AC_PLIST"; then
    rm -f "$tmp"
    log "컴퓨터 알바 마감 확인 스케줄 최신 상태"
    return
  fi
  mv "$tmp" "$AC_PLIST"
  launchctl bootout "gui/$(id -u)/$AC_LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$AC_PLIST"
  launchctl print "gui/$(id -u)/$AC_LABEL" >/dev/null 2>&1 || die "albacheck launchd 등록 실패"
  log "컴퓨터 알바 마감 확인 등록 — ${AC_INTERVAL}초마다 출처당 ${AC_LIMIT}건 ($AC_LABEL)"
}

# 실행 여부는 launchd 에 직접 묻는다. pgrep -f 는 명령줄에 이 문자열이 들어간
# 아무 셸이나(모니터링 one-liner, 이 스크립트를 논하는 파이프라인) 함께 잡는다.
crawl_running() {
  launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -q "state = running"
}

# ── 재등록 (배포용) ────────────────────────────────────────
# deploy.sh 가 매 배포마다 부른다. 위 KEYWORD/COUNT/INTERVAL 기본값을 바꿔도
# launchd 는 등록 당시 인자를 계속 들고 있어서, 커밋만으로는 서버에 반영되지
# 않는다. 2026-08-17 에 멀티 키워드 기본값이 들어왔지만 서버는 9/2 까지
# 단일 키워드 plist 로 돌았고 수집량이 절반이었다.
#
# 의존성 설치는 건드리지 않는다 — 배포마다 pip/Playwright 를 재설치할 이유가 없다.
if [ "${1:-}" = "--reschedule" ]; then
  [ -f "$PLIST" ] || { log "크롤 스케줄이 등록돼 있지 않습니다 — 재등록 건너뜀"; exit 0; }

  # 마감 재확인은 크롤이 돌고 있어도 갱신한다(원장 잠금이 겹침을 막는다).
  # 크롤 스케줄이 있는 머신이면 이것도 있어야 한다 — 없으면 여기서 새로 깐다.
  sync_cc_plist
  sync_ac_plist

  tmp="$(mktemp -t jobseeker-crawler-plist)"
  trap 'rm -f "$tmp"' EXIT
  write_plist "$tmp"

  if cmp -s "$tmp" "$PLIST"; then
    log "크롤 스케줄 최신 상태 (재등록 불필요)"
    exit 0
  fi

  # 사이클 한 번이 30분을 넘는다. bootout 은 그걸 중간에 죽이므로 돌고 있으면
  # 손대지 않고 다음 배포로 미룬다. 놓치더라도 경고는 배포 로그에 남는다.
  if crawl_running; then
    warn "plist 가 최신 기본값과 다르지만 크롤이 실행 중이라 재등록을 미룹니다."
    warn "사이클이 끝난 뒤 ./deploy/setup-crawler.sh --reschedule 로 적용하세요."
    exit 0
  fi

  log "plist 가 기본값과 달라 재등록합니다"
  cp "$tmp" "$PLIST"
  reload_plist
  log "재등록 완료 — ${INTERVAL}초마다 '${KEYWORD}' ${COUNT}건 크롤"
  exit 0
fi

# ── 파이썬 ─────────────────────────────────────────────────
# 시스템 python3 는 macOS 15 기준 3.9 라 numpy>=2 / model2vec 을 못 쓴다.
PY313=/opt/homebrew/opt/python@3.13/bin/python3.13
if [ ! -x "$PY313" ]; then
  log "python@3.13 설치"
  brew install python@3.13
fi

if [ ! -x "$VENV/bin/python" ]; then
  log "venv 생성 ($VENV)"
  "$PY313" -m venv "$VENV"
fi
log "파이썬: $("$VENV/bin/python" --version)"

# ── 의존성 ─────────────────────────────────────────────────
log "의존성 설치"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet -r "$CATCH/requirements.txt"

log "Playwright 브라우저 설치"
"$VENV/bin/python" -m playwright install chromium

# ── import 스모크 테스트 ───────────────────────────────────
log "모듈 로드 확인"
( cd "$CATCH" && for m in automation.auto_crawl automation.crawl_all pipeline.aggregate \
    automation.orchestration crawlers.crawl_saramin crawlers.crawl_techblog_graph \
    servers.ops.server servers.stats.server servers.collect.server servers.recsys.server; do
    "$VENV/bin/python" -c "import $m" || die "import 실패: $m"
  done )
log "모든 모듈 정상"

# ── 스케줄 등록 ────────────────────────────────────────────
if [ "${1:-}" != "--schedule" ]; then
  warn "스케줄 등록은 건너뜀. 등록하려면 --schedule 로 다시 실행하세요."
  exit 0
fi

# 스냅샷 이력이 없으면 build_trends.py 가 시계열을 하루치로 재생성해버린다.
# (기존 trends.json 을 병합하지 않고 screenshots/all_통합_* 에서 통째로 만든다)
if ! ls -d "$CATCH/screenshots"/all_통합_* >/dev/null 2>&1 \
   && ! ls -d "$CATCH/screenshots"/all_개발자_* >/dev/null 2>&1; then
  warn "screenshots/ 에 스냅샷 이력이 없습니다."
  warn "이 상태로 크롤을 돌리면 trends.json 이 하루치로 축소됩니다."
  warn "옛 서버의 catch_capture/screenshots/ 를 먼저 rsync 로 가져오세요."
  die "안전을 위해 스케줄 등록을 중단합니다 (--schedule 없이 실행하면 설치만 됩니다)"
fi

log "launchd 등록 ($LABEL, ${INTERVAL}초 주기)"
write_plist "$PLIST"
reload_plist
log "등록 완료 — ${INTERVAL}초마다 '${KEYWORD}' ${COUNT}건 크롤"
sync_cc_plist
sync_ac_plist

echo
echo "  상태 :  launchctl print gui/\$(id -u)/$LABEL | head -20"
echo "  로그 :  tail -f ~/Library/Logs/jobseeker-crawler.out.log"
echo "  즉시 :  launchctl kickstart -k gui/\$(id -u)/$LABEL"
echo "  해제 :  ./deploy/setup-crawler.sh --uninstall"
