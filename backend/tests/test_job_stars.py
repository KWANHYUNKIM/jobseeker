from contextlib import nullcontext

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.db.session import connect
from app.features.mypage import job_stars as stars
from app.features.resume_gap import repository as gaps


def test_star_validation():
    for keys in ([], ["bad key"], ["job-3"] * 501):
        with pytest.raises(ValidationError):
            stars.StarEdit(keys=keys, saved=True)


def test_private_endpoints(client):
    for uri in ("/api/account/job-stars", "/api/account/gap/checked?resume_id=1"):
        r = client.get(uri)
        assert r.status_code in (401, 404)
        assert "no-store" in r.headers["cache-control"]
    assert client.put("/api/account/job-stars", headers={"origin":"https://invalid.example"},
                      json={"keys":["job-3"],"saved":True}).status_code == 403


@pytest.mark.db
def test_ownership_import_and_versions(monkeypatch):
    with connect() as db, db.transaction():
        db.execute("SET LOCAL search_path = pg_temp")
        for name in ("app_user", "app_job_star", "app_gap_target", "app_gap_event"):
            db.execute(f"CREATE TEMP TABLE {name} (LIKE public.{name} INCLUDING INDEXES INCLUDING DEFAULTS) ON COMMIT DROP")
        # Use real SQL against session-private tables only.
        query = lambda sql, params: db.execute(sql, params).fetchall()
        monkeypatch.setattr(stars, "connect", lambda: nullcontext(db))
        monkeypatch.setattr(stars, "fetch_all", query)
        monkeypatch.setattr(gaps, "fetch_all", query)
        def change(uid, keys, save=True):
            stars.edit(uid, stars.StarEdit(keys=keys, saved=save))
        change(1, ["job-3","job-3"])
        change(1, ["job-3"])
        assert stars.read(1)["keys"] == ["job-3"]
        assert not stars.read(2)["keys"]
        change(2, ["job-3"])
        change(1, ["job-3"],False)
        assert stars.read(2)["keys"] == ["job-3"]
        with pytest.raises(HTTPException):
            change(2, [f"job-x{i}" for i in range(500)])
        assert stars.read(2)["keys"] == ["job-3"]
        db.execute("""INSERT INTO app_gap_target(id,user_id,kind,ref,created_at,last_viewed_at,closed)
                      VALUES(900,1,'job','job-3',now(),now(),false)""")
        db.execute("""INSERT INTO app_gap_event(id,user_id,target_id,version_id,event,lines,gap_ver,created_at)
                      VALUES (1,1,900,12,'shown','[]','g1',now()),
                             (2,1,900,12,'shown','[{"k":"r","s":"met"},{"k":"r","s":"unknown"},{"k":"p","s":"met"}]','g1',now())""")
        assert not gaps.checked_jobs(2,12,"g1")
        assert not gaps.checked_jobs(1,13,"g1")
        assert not gaps.checked_jobs(1,12,"g2")
        result = gaps.checked_jobs(1,12,"g1")
        assert len(result)==1 and result[0]["total"]==2 and result[0]["met"]==1

