"""Confirm that a fresh snapshot published from the collector reached the host report."""
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import time


def check():
    report = Path(__file__).resolve().parents[1] / "var" / "ai-check-lab" / "index.html"
    cmd = ["docker", "compose", "-f", "compose.yaml", "exec", "-T", "collector", "python", "-c",
           "from ai_check_lab.worker import run_publisher; from ai_check_lab.source import snapshot; "
           "from confluent_kafka import Producer; "
           "run_publisher(Producer({'bootstrap.servers':'kafka:9092','enable.idempotence':True,"
           "'message.timeout.ms':30000}), snapshot, once=True)"]
    proc = subprocess.run(cmd, cwd=Path(__file__).parent, capture_output=True, text=True, timeout=90)
    match = re.search(r"^published (\S+)", proc.stdout, re.MULTILINE)
    if proc.returncode or not match:
        raise SystemExit("Collector did not acknowledge the test snapshot. Check docker compose logs collector.")
    stamp = datetime.fromisoformat(match[1])
    for _ in range(60):
        if report.is_file():
            marker = re.search(r'<meta name=snapshot content="([^"]+)">', report.read_text("utf8"))
            if marker and datetime.fromisoformat(marker[1]) >= stamp:
                print("Kafka snapshot verified:", stamp.astimezone(timezone.utc).isoformat())
                return
        time.sleep(1)
    raise SystemExit("No fresh report within 60s. Check docker compose logs report.")


if __name__ == "__main__":
    check()
