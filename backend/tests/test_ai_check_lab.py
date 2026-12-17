from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
import pytest
from ai_check_lab.contract import encode, TOPIC
from ai_check_lab.worker import apply, run_publisher

def fixture(delta=0):
    row = dict(kind="review", rule="r2", prompt="p3", total=4, accepted=1, edited=1,
               skipped=1, progress=0, offers=0)
    return dict(schema=1, at=(datetime.now(timezone.utc)-timedelta(seconds=delta)).isoformat(),rows=[row])

def msg(data):
    m=Mock()
    m.error.return_value=None
    m.value.return_value=data
    return m

def test_publish_consume_replay(tmp_path):
    p,c=Mock(),Mock()
    p.flush.return_value=0
    run_publisher(p,fixture,once=True)
    assert p.produce.call_args.args==(TOPIC,)
    m=msg(p.produce.call_args.kwargs["value"])
    apply(c,m,tmp_path)
    path=tmp_path/"index.html"
    first=path.read_text("utf8")
    assert "r2 / p3" in first
    apply(c,m,tmp_path)
    apply(c,msg(encode(fixture(500))),tmp_path)
    assert first==path.read_text("utf8")
    assert c.commit.call_count==3
    cleared=fixture()
    cleared["rows"]=[]
    apply(c,msg(encode(cleared)),tmp_path)
    assert "r2 / p3" not in path.read_text("utf8")

@pytest.mark.parametrize("patch", [{"user_id":123},{"text":"example"},{"rule":"<script>"},{"total":1},{"edited":-1},{"progress":1}])
def test_reject(patch):
    d=fixture()
    d["rows"][0].update(patch)
    with pytest.raises(ValueError):
        encode(d)

def test_storage_failure(tmp_path):
    p=tmp_path/"file"
    p.touch()
    c=Mock()
    with pytest.raises(OSError):
        apply(c,msg(encode(fixture())),p)
    c.commit.assert_not_called()

def test_bad_event(tmp_path):
    c=Mock()
    apply(c,msg(b"{}"),tmp_path)
    c.commit.assert_called_once()
    assert not list(tmp_path.iterdir())

def test_delivery_failure():
    p=Mock()
    p.flush.return_value=1
    with pytest.raises(RuntimeError):
        run_publisher(p,fixture,once=True)

@pytest.mark.db
def test_cohort_query():
    from app.db.session import connect
    from pathlib import Path
    with connect() as conn, conn.transaction():
        conn.execute("SET LOCAL search_path = pg_temp")
        for table in ("app_consent","app_review_job","app_review_item","app_review_reaction",
                      "app_gap_event","app_gap_target","app_resume_version","app_application"):
            conn.execute(f"CREATE TEMP TABLE {table} ON COMMIT DROP AS SELECT * FROM public.{table} WITH NO DATA")
        conn.execute("""
        INSERT INTO app_consent(user_id,kind,version,agreed_at,withdrawn_at)
          VALUES (1,'improve','v',now()-interval '15 days',null),(2,'improve','v',now()-interval '15 days',now());
        INSERT INTO app_review_job(id,user_id,rubric_ver,prompt_ver,kind,status)
          VALUES (1,1,'r2','p3','review','done'), (2,2,'r2','p3','review','done');
        INSERT INTO app_review_item(id,user_id,job_id,shown_at)
          VALUES (1,1,1,now()-interval '1 day'),(2,2,2,now()),(3,1,1,now()-interval '20 days');
        INSERT INTO app_review_reaction(id,item_id,user_id,job_id,created_at,action)
          VALUES (1,1,1,1,now(),'accepted'),(2,1,1,1,now(),'edited');
        INSERT INTO app_gap_target(id,user_id,kind,ref) VALUES(1,1,'job','mock-42');
        INSERT INTO app_resume_version(id,user_id,resume_id) VALUES (1,1,55);
        INSERT INTO app_gap_event(id,user_id,target_id,version_id,event,gap_ver,created_at)
          VALUES (1,1,1,1,'line_flip','g1',now()-interval '3 days'),(2,1,1,1,'line_flip','g2',now()-interval '2 days');
        INSERT INTO app_application(id,user_id,resume_id,ref_kind,ref_id,applied_on,created_at,reached,stage)
          VALUES (1,1,55,'job','mock-42',current_date,now(),'test','rejected'),
                 (2,1,55,'job','mock-42',current_date-4,now(),'applied','applied');
        """)
        sql=(Path(__file__).parents[1]/"ai_check_lab"/"metrics.sql").read_text("utf-8-sig")
        rows=conn.execute(sql,("v",)).fetchall()
        assert len(rows)==4
        assert rows[0]["kind"]=="application" and rows[0]["rule"]=="g2"
        assert rows[0]["total"]==rows[0]["progress"]==1 and rows[0]["offers"]==0
        assert rows[-1]["total"]==rows[-1]["edited"]==1 and rows[-1]["accepted"]==0
        conn.execute("UPDATE app_consent SET withdrawn_at=now()")
        assert conn.execute(sql,("v",)).fetchall()==[]
