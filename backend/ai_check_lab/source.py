"""Read one consistent, consent-filtered snapshot. No raw documents or IDs leave SQL."""
from pathlib import Path
from datetime import datetime, timezone
import os
import psycopg
from psycopg.rows import dict_row
from psycopg.conninfo import make_conninfo

def snapshot():
    from app.features.resume_review.service import CONSENT_TEXT
    from app.core.config import settings
    dsn = settings.dsn
    if os.getenv("LAB_DB_HOST"):
        dsn = make_conninfo(dsn, host=os.environ["LAB_DB_HOST"], port=5432,
                            password=os.getenv("POSTGRES_PASSWORD", "jobseeker"))
    with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = '30s'")
        rows = db.execute(Path(__file__).with_name("metrics.sql").read_text("utf-8-sig"),
                          (CONSENT_TEXT["improve"][0],)).fetchall()
        return {"schema": 1, "at": datetime.now(timezone.utc).isoformat(), "rows": rows}
