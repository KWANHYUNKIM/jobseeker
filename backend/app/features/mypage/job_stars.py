"""Account-scoped bookmarks. Import is explicit, additive and idempotent."""
from typing import Annotated
from fastapi import HTTPException
from pydantic import BaseModel, Field
from app.db.session import connect, fetch_all
from app.features.jobs.constants import JOB_KEY_PATTERN, JOB_KEY_MAX

Key = Annotated[str, Field(pattern=JOB_KEY_PATTERN, max_length=JOB_KEY_MAX)]
LIMIT = 500

class StarEdit(BaseModel):
    keys: list[Key] = Field(min_length=1, max_length=LIMIT)
    saved: bool

def read(uid: int) -> dict:
    rows = fetch_all("SELECT job_key FROM app_job_star WHERE user_id=%s ORDER BY saved_at DESC,job_key", (uid,))
    return {"keys": [r["job_key"] for r in rows]}

def edit(uid: int, body: StarEdit) -> dict:
    keys = list(dict.fromkeys(body.keys))
    with connect() as db, db.transaction():
        db.execute("SELECT id FROM app_user WHERE id=%s FOR UPDATE", (uid,))
        if body.saved:
            db.execute("""INSERT INTO app_job_star(user_id,job_key)
                          SELECT %s, unnest(%s::text[]) ON CONFLICT DO NOTHING""", (uid, keys))
            if db.execute("SELECT count(*) AS n FROM app_job_star WHERE user_id=%s", (uid,)).fetchone()["n"] > LIMIT:
                raise HTTPException(409, "관심 공고는 500개까지 저장할 수 있어요.")
        else:
            db.execute("DELETE FROM app_job_star WHERE user_id=%s AND job_key=ANY(%s)", (uid, keys))
    return {"ok": True}
