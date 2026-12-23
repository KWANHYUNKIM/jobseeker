#!/usr/bin/env bash
# jobseeker 배포 스크립트 — GitHub Actions self-hosted runner 와 수동 실행 양쪽에서 쓴다.
#
#   ./deploy/deploy.sh          # origin/main 으로 동기화 후 재배포
#   ./deploy/deploy.sh --local  # 동기화 없이 현재 워킹트리로 재배포
#
# 러너는 launchd 로 뜨기 때문에 로그인 셸 PATH 를 물려받지 못한다. Homebrew
# 경로를 명시적으로 넣어줘야 docker/git 을 찾는다.
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

DEPLOY_DIR="${DEPLOY_DIR:-$HOME/jobseeker}"
COMPOSE_FILE="docker-compose.prod.yml"
BRANCH="${DEPLOY_BRANCH:-main}"
HEALTH_URL="http://127.0.0.1:8080/"

log()  { printf '\033[1;34m▶\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m✗\033[0m %s\n' "$*" >&2; exit 1; }

log "배포 시작 — $DEPLOY_DIR"
cd "$DEPLOY_DIR" || die "배포 디렉토리가 없습니다: $DEPLOY_DIR"
[ -f "$COMPOSE_FILE" ] || die "$COMPOSE_FILE 이 없습니다"

# .env 는 선택이다. 도메인 없이 LAN 으로만 쓰면 채울 값이 없다.
# 다만 COMPOSE_PROFILES 를 여기 적어두면 GitHub Actions 처럼 셸 환경변수를
# 넘겨줄 수 없는 경로에서도 터널이 함께 뜬다. compose 는 .env 의
# COMPOSE_PROFILES 를 직접 읽지만, 아래 검증 로직도 봐야 하므로 미리 읽는다.
[ -f .env ] && . ./.env
export COMPOSE_PROFILES="${COMPOSE_PROFILES:-}"

# 고정 주소 터널을 켰다면 토큰이 반드시 있어야 한다. compose 쪽에서 `:?` 로
# 강제하면 비활성 프로필까지 평가돼 기본 구성이 막히므로 여기서 검사한다.
case "$COMPOSE_PROFILES" in
  *tunnel*)
    [ -n "${CLOUDFLARE_TUNNEL_TOKEN:-}" ] \
      || die "tunnel 프로필에는 .env 의 CLOUDFLARE_TUNNEL_TOKEN 이 필요합니다"
    ;;
esac

# ── Docker 데몬 확인 ────────────────────────────────────────
# Docker Desktop 은 사용자 앱이라 재부팅 후 로그인 전까지 안 떠 있을 수 있다.
# 떠 있는데 멈춘 데몬이면 docker CLI 가 끝없이 기다린다 — 2026-11-13 부터 12-22 까지 배포가 전부 여기서
# 30분을 매달리다 취소됐다(출력 0줄, 정리 때 docker 프로세스를 죽임). macOS 에는 timeout 이 없어
# bash 만으로 제한을 건다. 멈췄으면 Docker Desktop 을 다시 켠다(컨테이너는 restart: unless-stopped 로 돌아온다).
with_timeout() {
  local secs=$1; shift
  "$@" & local pid=$!
  ( sleep "$secs"; kill -9 "$pid" 2>/dev/null ) & local guard=$!
  local rc=0; wait "$pid" || rc=$?
  kill "$guard" 2>/dev/null || true; wait "$guard" 2>/dev/null || true
  return "$rc"
}
docker_ok() { with_timeout "${1:-10}" docker version --format '{{.Server.Version}}' >/dev/null 2>&1; }
# 데몬이 안 살아날 때 서버에 들어가 보지 않고도 이유를 알 수 있게 배포 로그에 남긴다(서버는 SSH 가 막혀 있다)
docker_diag() {
  warn "Docker 진단 — 여기서 멈춘 이유"
  with_timeout 10 docker version 2>&1 | tail -5 || true
  with_timeout 10 docker context ls 2>&1 || true
  ls -l /var/run/docker.sock "$HOME/.docker/run/docker.sock" 2>&1 || true
  pgrep -fl -i docker 2>&1 | cut -c1-160 | head -15 || true
  /usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' /Applications/Docker.app/Contents/Info.plist 2>&1 || true
  # 디스크가 차면 com.docker.backend 가 영구히 멈춘다(docker/desktop-feedback#429) — 여유 공간도 남긴다
  df -h / "$HOME" 2>&1 | tail -2 || true
}
wait_docker() { for _ in $(seq 1 90); do docker_ok 5 && return 0; sleep 2; done; return 1; }

if ! docker_ok 10; then
  docker_diag
  # 러너는 화면 없는 launchd 에서 돈다 — open -a Docker 는 앱 호출 시간 초과(-1712)로 거절됐다(2026-12-22).
  # Docker Desktop 4.39+ 의 공식 CLI 로 끄고 켠다. 멈춘 backend 는 --force 로만 내려간다.
  if with_timeout 10 docker desktop version >/dev/null 2>&1; then
    warn "Docker 데몬이 답하지 않습니다 — docker desktop stop --force 후 start"
    with_timeout 60 docker desktop stop --force --timeout 30 2>&1 | tail -3 || true
    # RUNNER_TRACKING_ID 를 비운다 — 러너는 작업이 끝나면 이 표시가 붙은 프로세스를 전부 죽이는데, 그러면 방금
    # 살린 Docker Desktop 까지 꺼진다(2026-12-22 취소된 배포가 'Terminate orphan process ... Docker Desktop').
    with_timeout 240 env RUNNER_TRACKING_ID= docker desktop start --timeout 200 2>&1 | tail -3 || true
  else
    warn "Docker 데몬이 답하지 않습니다 — Docker Desktop 을 다시 켭니다"
    with_timeout 30 osascript -e 'quit app "Docker"' >/dev/null 2>&1 || true
    pkill -x "Docker Desktop" 2>/dev/null || true
    pkill -f com.docker.backend 2>/dev/null || true
    sleep 3
    env RUNNER_TRACKING_ID= open -a Docker || { docker_diag; die "Docker Desktop 기동 실패"; }
  fi
  wait_docker || { docker_diag; die "Docker 데몬이 3분 안에 답하지 않습니다 — 서버에서 Docker Desktop 상태를 직접 확인하세요"; }
  log "Docker 데몬 응답 확인"
fi

# ── 소스 동기화 ────────────────────────────────────────────
# --ff-only: 로컬에 커밋되지 않은/갈라진 변경이 있으면 조용히 덮어쓰지 않고
# 실패시킨다. 크롤러가 만든 데이터를 날리는 것보다 배포 실패가 낫다.
if [ "${1:-}" != "--local" ]; then
  log "origin/$BRANCH 동기화"
  git fetch --prune origin
  git merge --ff-only "origin/$BRANCH" \
    || die "fast-forward 불가. 로컬 변경/분기를 먼저 정리하세요 (git status 확인)"
fi
log "배포 리비전: $(git rev-parse --short HEAD) — $(git log -1 --pretty=%s)"

# ── 크롤 스케줄 재등록 ─────────────────────────────────────
# launchd 는 등록 당시의 인자를 계속 들고 돈다. setup-crawler.sh 의
# KEYWORD/COUNT/INTERVAL 기본값을 고쳐 커밋해도, 누가 손으로 재등록하기 전까지
# 서버는 옛 인자로 크롤한다. 실제로 2026-08-17 에 들어온 멀티 키워드 기본값이
# 9/2 까지 반영되지 않아 수집량이 절반이었다.
#
# --reschedule 은 plist 가 최신 기본값과 같으면 아무것도 하지 않고, 크롤이
# 돌고 있으면 사이클을 죽이지 않으려 다음 배포로 미룬다. 스케줄이 아예 등록되지
# 않은 머신(뷰어 전용)에서는 그냥 건너뛴다.
if [ -x ./deploy/setup-crawler.sh ]; then
  # 여기서 실패해도 뷰어 배포까지 막을 이유는 없다.
  ./deploy/setup-crawler.sh --reschedule || warn "크롤 스케줄 재등록 실패 — 수동 확인 필요"
fi

# ── 호스트 서비스 재등록 ───────────────────────────────────
# 크롤 스케줄과 같은 문제가 8765·8770·8771·8772 에도 있다. launchd 는 등록 당시의
# 모듈을 계속 돌리므로, 검색 API 를 정본 DB 판으로 바꿔 커밋해도 배포만으로는
# 서버에서 옛 모듈이 계속 돈다. --reschedule 은 plist 내용이 같으면 아무것도 하지
# 않으므로(검색을 끊지 않는다) 배포마다 불러도 안전하다.
#
# 대시보드가 아예 등록되지 않은 머신(뷰어 전용)에서도 이 스크립트는 venv 가 없으면
# 스스로 멈춘다. 실패가 뷰어 배포를 막지는 않는다.
if [ -x ./deploy/setup-dashboards.sh ]; then
  ./deploy/setup-dashboards.sh --reschedule || warn "대시보드·검색 서비스 재등록 실패 — 수동 확인 필요"
fi

# 인스타 자동 발행 데몬. 등록 안 된 머신에서는 스스로 건너뛴다.
# 뷰어 컨테이너가 design-lab/exposed 를 /ig 로 붙이므로 기동 전에 폴더가 있어야 한다
# (없으면 docker 가 root 소유로 만들어 데몬이 이미지를 못 쓴다).
mkdir -p ./design-lab/exposed
if [ -x ./deploy/setup-publisher.sh ]; then
  ./deploy/setup-publisher.sh --reschedule || warn "발행 데몬 재등록 실패 — 수동 확인 필요"
fi

# ── 빌드 & 기동 ────────────────────────────────────────────
log "이미지 빌드 및 컨테이너 기동"
# 화면 없는 러너에서는 키체인이 잠겨 docker-credential-desktop 이 끝없이 기다린다 — 2026-12-22 빌드가
# 'load metadata for docker.io/library/node' 에서 30분 멈췄다. 쓰는 이미지는 모두 공개 이미지(node·nginx·
# cloudflared·ngrok)라 자격 증명 도우미 없는 설정으로 받는다. context · 플러그인은 원래 것을 그대로 잇는다.
build_cfg=$(mktemp -d)
trap 'rm -rf "$build_cfg"' EXIT
ctx=$(sed -n 's/.*"currentContext"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$HOME/.docker/config.json" 2>/dev/null | head -1)
printf '{"auths":{}%s}\n' "${ctx:+,\"currentContext\":\"$ctx\"}" > "$build_cfg/config.json"
for d in contexts cli-plugins; do [ -e "$HOME/.docker/$d" ] && ln -s "$HOME/.docker/$d" "$build_cfg/$d"; done
export DOCKER_CONFIG="$build_cfg"
# 빌드도 제한을 둔다 — 워크플로 30분에 말없이 취소되기 전에 이유를 남기고 끝난다
with_timeout 1200 docker compose -f "$COMPOSE_FILE" up -d --build --remove-orphans \
  || { docker_diag; die "이미지 빌드·기동 실패(또는 20분 초과)"; }

# ── 헬스체크 ───────────────────────────────────────────────
log "헬스체크: $HEALTH_URL"
for i in $(seq 1 30); do
  if curl -fsS --max-time 3 "$HEALTH_URL" >/dev/null 2>&1; then
    log "정상 응답 확인 (${i}회차)"
    break
  fi
  [ "$i" -eq 30 ] && {
    docker compose -f "$COMPOSE_FILE" logs --tail=50 viewer
    die "헬스체크 실패 — 뷰어가 응답하지 않습니다"
  }
  sleep 2
done

# 뷰어 API(호스트 8771, nginx 의 /api/) — 화면만 떠도 이게 죽으면 지도·목록이 빈다(2026-12-22 에 기동하자마자
# exit 1 로 죽고 있었다). 방금 다시 뛴울 수 있어 60초까지 기다리고, 안 되면 배포를 실패로 만들지는 않되(뷰어는
# 정적 파일로 물러선다) 검색 API 로그 끝을 남긴다 — 서버는 SSH 가 막혀 있어 여기가 유일한 창이다.
api_code=000
for _ in $(seq 1 30); do
  api_code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://127.0.0.1:8080/api/jobs?limit=1" 2>/dev/null || true)
  [ "$api_code" = "200" ] && break
  sleep 2
done
if [ "$api_code" = "200" ]; then
  log "뷰어 API 정상 (nginx /api/ → 8771)"
else
  warn "뷰어 API 가 60초 안에 답하지 않았습니다(HTTP $api_code) — 검색 API 로그 끝"
  tail -30 "$HOME/Library/Logs/jobseeker-search.err.log" 2>/dev/null || true
  tail -10 "$HOME/Library/Logs/jobseeker-search.out.log" 2>/dev/null || true
fi

# 터널 프로필을 켠 경우에만 검사한다. 여기가 죽으면 뷰어가 살아있어도
# 외부에서는 502 만 보인다.
case "${COMPOSE_PROFILES:-}" in
  *tunnel*)
    docker compose -f "$COMPOSE_FILE" ps --status running --services | grep -qx cloudflared || {
      docker compose -f "$COMPOSE_FILE" logs --tail=50 cloudflared
      die "cloudflared 컨테이너가 running 상태가 아닙니다"
    }
    ;;
  *quick*)
    docker compose -f "$COMPOSE_FILE" ps --status running --services | grep -qx quicktunnel || {
      docker compose -f "$COMPOSE_FILE" logs --tail=50 quicktunnel
      die "quicktunnel 컨테이너가 running 상태가 아닙니다"
    }
    # 임시 터널 주소는 매번 바뀌므로 배포 로그에 남겨준다.
    # 주소는 터널이 뜰 때 한 번만 찍힌다. 터널 컨테이너는 배포마다 다시 뜨지 않고
    # 로그는 10m×3 으로 돌아가므로, 오래 살아 있으면 그 줄이 밀려 나간다. 그때 grep 이
    # 1 로 끝나면 pipefail 에 걸려 배포가 아무 말 없이 죽는다 — 9/27 부터 뷰어는 다 떠
    # 놓고도 배포가 전부 실패로 찍혔다. 주소를 못 찾는 것은 실패가 아니다.
    url=$(docker compose -f "$COMPOSE_FILE" logs quicktunnel 2>/dev/null \
          | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -1 || true)
    if [ -n "$url" ]; then
      log "임시 공개 주소: $url  (재시작하면 바뀜)"
    else
      log "임시 공개 주소는 터널 로그에서 밀려 나갔다 — ./deploy/tunnel-url.sh 로 확인"
    fi
    ;;
  *ngrok*)
    [ -n "${NGROK_AUTHTOKEN:-}" ] && [ -n "${NGROK_DOMAIN:-}" ] \
      || die "ngrok 프로필에는 .env 의 NGROK_AUTHTOKEN 과 NGROK_DOMAIN 이 필요합니다"
    docker compose -f "$COMPOSE_FILE" ps --status running --services | grep -qx ngrok || {
      docker compose -f "$COMPOSE_FILE" logs --tail=50 ngrok
      die "ngrok 컨테이너가 running 상태가 아닙니다"
    }
    log "공개 주소: https://${NGROK_DOMAIN}"
    ;;
esac

# ── 정리 ───────────────────────────────────────────────────
log "미사용 이미지 정리"
docker image prune -f >/dev/null

log "배포 완료"
docker compose -f "$COMPOSE_FILE" ps
