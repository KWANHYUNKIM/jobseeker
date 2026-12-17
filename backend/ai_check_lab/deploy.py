"""Launch the local Kafka stack without relying on cmd.exe line endings."""
import json
import os
from pathlib import Path
import subprocess
import sys
from verify import check

ROOT = Path(__file__).resolve().parent
LOG = ROOT.parent / "var" / "ai-check-lab" / "startup.log"
COMPOSE = ["docker", "compose", "-f", "compose.yaml"]


def status(message):
    print(message, flush=True)
    with LOG.open("a", encoding="utf8") as f:
        print(message, file=f)


def query(*args):
    proc = subprocess.run(["docker", *args], capture_output=True, encoding="utf8",
                          errors="replace", timeout=30, cwd=ROOT)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip() or "Docker CLI failed")
    return json.loads(proc.stdout.strip())


def network(raw, wanted):
    active, networks = raw
    if active is not True:
        raise RuntimeError("jobseeker-db 컨테이너가 정지 상태입니다.")
    if wanted:
        if wanted not in networks:
            raise RuntimeError("LAB_DB_NETWORK에 지정한 네트워크가 DB에 연결되어 있지 않습니다.")
        return wanted
    choices = [n for n in networks if n not in {"bridge", "host", "none"}]
    if len(choices) == 1:
        return choices[0]
    if "db_default" in choices:
        return "db_default"
    raise RuntimeError("DB 네트워크를 확인하세요. LAB_DB_NETWORK 후보 " + str(choices))


def diagnostics(before=False):
    # Read only our Compose project. Never dump container environment or DB credentials.
    args = ["logs", "--no-color", "--tail", "100", "kafka"]
    if not before:
        args.extend(["storage", "init", "collector", "report"])
    try:
        result = subprocess.run(COMPOSE + args, cwd=ROOT, timeout=20,
                                capture_output=True, encoding="utf8", errors="replace")
        if result.stdout.strip():
            text = result.stdout
            password = os.getenv("POSTGRES_PASSWORD")
            if password:
                text = text.replace(password, "[redacted]")
            with LOG.open("a", encoding="utf8") as log:
                print("BEFORE" if before else "AFTER", text, file=log)
    except (OSError, subprocess.SubprocessError):
        pass


def deploy():
    status("[1/4] Docker 엔진 연결 확인")
    query("version", "--format", "{{json .Server.Version}}")
    status("[2/4] jobseeker-db 실행 상태 및 네트워크 확인")
    fmt = "[{{json .State.Running}},{{json .NetworkSettings.Networks}}]"
    raw = query("container", "inspect", "--format", fmt, "jobseeker-db")
    os.environ["LAB_DB_NETWORK"] = network(raw, os.getenv("LAB_DB_NETWORK"))
    status("[3/4] Kafka 및 검사 관리 서비스 시작")
    diagnostics(before=True)
    subprocess.run(COMPOSE + ["up", "-d", "--build", "--wait", "--wait-timeout", "240"],
                   cwd=ROOT, check=True)
    status("[4/4] Kafka 발행 및 보고서 갱신 확인")
    check()
    status("검증 완료")


if __name__ == "__main__":
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("", encoding="utf8")
    try:
        deploy()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, SystemExit) as exc:
        if isinstance(exc, (subprocess.CalledProcessError, SystemExit, subprocess.TimeoutExpired)):
            diagnostics()
        status("실패 원인  " + str(exc))
        status("진단 기록  " + str(LOG))
        sys.exit(1)
