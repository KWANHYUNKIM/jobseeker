import json
import os
import sys
import time
from pathlib import Path
from .contract import TOPIC, encode, validate
from .report import save

def run_publisher(client, read, once=False):
    while True:
        snapshot = read()
        errors = []
        def delivered(error, message):
            if error is not None:
                errors.append(error)
        client.produce(TOPIC, key=b"rolling-30d", value=encode(snapshot), on_delivery=delivered)
        if client.flush(35) or errors:
            raise RuntimeError("Kafka delivery failed")
        print("published", snapshot["at"], flush=True)
        if once:
            return
        time.sleep(300)

def apply(client, message, out):
    if message.error():
        raise RuntimeError("Kafka poll failed")
    try:
        value = json.loads(message.value())
        validate(value)
    except (ValueError, TypeError, OverflowError):
        print("invalid schema at offset", message.offset(), file=sys.stderr, flush=True)
    else:
        save(value, out, "Kafka")
    # Commit after atomic replacement. A crash before commit only replays a snapshot.
    client.commit(message=message, asynchronous=False)

def main(mode):
    out = Path(os.getenv("LAB_OUTPUT", "var/ai-check-lab"))
    if mode == "preview":
        from .source import snapshot
        save(snapshot(), out / "preview", "DB 직접 점검")
        return
    from confluent_kafka import Producer, Consumer
    config = {"bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")}
    if mode == "publish":
        from .source import snapshot
        run_publisher(Producer({**config,"enable.idempotence":True,"acks":"all","message.timeout.ms":30000}), snapshot)
    elif mode == "consume":
        client = Consumer({**config, "group.id":"ai-check-report-v1","enable.auto.commit":False,
                           "auto.offset.reset":"earliest"})
        try:
            client.subscribe([TOPIC])
            while True:
                msg = client.poll(1)
                if msg is not None:
                    apply(client, msg, out)
        finally:
            client.close()
    else:
        raise ValueError("expected preview, publish, or consume")

if __name__ == "__main__":
    main(sys.argv[1])
