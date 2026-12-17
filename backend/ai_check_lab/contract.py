"""Contract for one rolling 30-day snapshot; never send text or identifiers."""
import json
import re
from datetime import datetime, timezone, timedelta

TOPIC = "jobseeker.ai-check.metrics.v1"
FIELDS = {"total", "accepted", "edited", "skipped", "progress", "offers"}

def validate(value):
    if not isinstance(value, dict) or set(value) != {"schema", "at", "rows"} or type(value["schema"]) is not int or value["schema"] != 1:
        raise ValueError("schema")
    at = datetime.fromisoformat(value["at"])
    if at.isoformat() != value["at"] or at.tzinfo is None or at > datetime.now(timezone.utc) + timedelta(minutes=1):
        raise ValueError("clock")
    if not isinstance(value["rows"], list):
        raise ValueError("rows")
    seen = set()
    for r in value["rows"]:
        if not isinstance(r, dict) or set(r) != FIELDS | {"kind","rule","prompt"}:
            raise ValueError("fields")
        key = r["kind"], r["rule"], r["prompt"]
        if key in seen or key[0] not in ("review", "gap", "application"):
            raise ValueError("kind")
        seen.add(key)
        if not all(re.fullmatch(r"[A-Za-z0-9._-]{1,40}", s) for s in key[1:] if s != ""):
            raise ValueError("version")
        if not key[1] or bool(key[2]) != (key[0] == "review"):
            raise ValueError("version")
        if any(type(r[k]) is not int or r[k] < 0 for k in FIELDS):
            raise ValueError("count")
        reactions = r["accepted"] + r["edited"] + r["skipped"]
        if reactions > r["total"] or not r["offers"] <= r["progress"] <= r["total"]:
            raise ValueError("totals")
        if (reactions and key[0] != "review") or (r["progress"] and key[0] != "application"):
            raise ValueError("metric")
    return at

def encode(snapshot):
    validate(snapshot)
    return json.dumps(snapshot, separators=(",", ":")).encode()
