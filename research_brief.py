"""Bounded private, durable cross-project calendar/research briefing snapshots."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sqlite3
import time

MAX_SNAPSHOTS = 96
LIMIT = 24
WINDOW_DAYS = 7
INSERT_TABLES = frozenset(("research_tasks", "research_conflicts", "research_briefs"))
_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_briefs(
 seq INTEGER PRIMARY KEY, made_ns INTEGER NOT NULL,
 window_hour INTEGER NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS research_brief_no_update BEFORE UPDATE ON research_briefs
 BEGIN SELECT RAISE(ABORT,'Research briefs are immutable during retention'); END;
"""

def install(db):
    db.executescript(_SCHEMA)

def authorizer(action, table, _, database, _trigger):
    if database=="main":
        if action==sqlite3.SQLITE_INSERT and table in INSERT_TABLES:
            return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_DELETE and table=="research_briefs":
            return sqlite3.SQLITE_OK
    if action in (sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_TRANSACTION):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY

_ACTIVE = """JOIN projects p ON p.id=f.project
 WHERE p.mode='strict' AND p.enabled=1 AND p.paused=0 AND f.enabled=1"""
_FIELDS = """SELECT p.id AS project_id, p.name AS project, f.id AS field_id, f.label, f.field,
 f.current AS registered_at, f.revision FROM fields f """
_TASKS = """FROM research_tasks t JOIN fields f ON f.id=t.field AND f.project=t.project
             LEFT JOIN review_resolutions r ON r.run=t.run """+_ACTIVE
_CONFLICTS = """FROM research_conflicts c JOIN fields f ON f.id=c.field AND f.project=c.project
                 JOIN research_tasks a ON a.run=c.first_run
                 JOIN research_tasks b ON b.run=c.later_run """+_ACTIVE

def _sample(db,sql,args=()):
    rows=db.execute(sql+" LIMIT ?",(*args,LIMIT+1)).fetchall()
    return [dict(r) for r in rows[:LIMIT]],len(rows)>LIMIT

def _utc(hour):
    return datetime.fromtimestamp(hour*3600,tz=timezone.utc)

def _compose(db,hour):
    start=_utc(hour)
    end=start+timedelta(days=WINDOW_DAYS)
    dates=(start.isoformat(),end.isoformat())
    state=db.execute("SELECT count(*) fields,count(DISTINCT p.id) projects FROM fields f "+_ACTIVE).fetchone()
    if not state["fields"]:
        return None
    registered,registered_more=_sample(db,_FIELDS+_ACTIVE+" ORDER BY p.name,p.id,f.label,f.field,f.id")
    upcoming,upcoming_more=_sample(db,_FIELDS+_ACTIVE+" AND f.current>=? AND f.current<? ORDER BY f.current,f.id",dates)
    counts=db.execute("""SELECT count(*) AS candidate_receipts,
       coalesce(sum(r.run IS NULL),0) AS open_receipts """+_TASKS).fetchone()
    conflicts=db.execute("SELECT count(*) "+_CONFLICTS).fetchone()[0]
    candidates,candidates_more=_sample(db,"""SELECT p.id AS project_id,p.name AS project,
      f.id AS field_id,f.label,f.field,t.previous,t.proposed,t.run,t.notice_sha256
      """+_TASKS+""" AND r.run IS NULL AND t.checked=1 AND t.previous=f.current
       AND t.proposed>=? AND t.proposed<? ORDER BY t.proposed,t.seq""",dates)
    disagreements,disagreements_more=_sample(db,"""SELECT p.id AS project_id,p.name AS project,
      f.id AS field_id,f.label,f.field,c.previous,
      a.run AS earlier_run,a.proposed AS earlier_proposal,
      b.run AS later_run,b.proposed AS later_proposal
      """+_CONFLICTS+" ORDER BY c.seq DESC")
    result=dict(registered_calendar=dict(total_fields=state["fields"],total_projects=state["projects"],
                fields=registered,more=registered_more,upcoming=upcoming,more_upcoming=upcoming_more),
                unconfirmed_research=dict(**dict(counts),historical_disagreements=conflicts,
                upcoming_candidates=candidates,more_upcoming_candidates=candidates_more,
                recent_historical_disagreements=disagreements,more_historical_disagreements=disagreements_more))

    library=db.execute("""SELECT count(*) documents,coalesce(sum(d.state='ready'),0) AS ready
           FROM library_documents d JOIN projects p ON p.id=d.project
           WHERE p.mode='strict' AND p.enabled=1 AND p.paused=0""").fetchone()
    if library["documents"]:
        recent=db.execute("""SELECT p.name project_name,d.name,d.sha256,d.origin,d.revision,d.findings
                 FROM library_documents d JOIN projects p ON p.id=d.project
                 WHERE d.state='ready' AND d.review_status<>'archived' AND p.mode='strict' AND p.enabled=1
                 AND p.paused=0 ORDER BY d.created_ns DESC,d.id LIMIT 8""").fetchall()
        items=[]
        for row in recent:
            record=dict(row); fs=json.loads(record.pop("findings") or "[]")
            record["first_quote"]=fs[0]["quote"] if fs else None
            record["candidate_count"]=len(fs)
            items.append(record)
        result["unconfirmed_research"]["library"]={**dict(library),"recent":items,"trust":"unverified"}
    return result

def update(db, *, now=None):
    """Run inside research tick's protected transaction. No other tables can be changed."""
    now=time.time() if now is None else float(now)
    hour=int(now//3600)
    old=db.execute("SELECT seq,window_hour,digest FROM research_briefs ORDER BY seq DESC LIMIT 1").fetchone()
    # Do not move the time window backward on wall-clock correction.
    if old:
        hour=max(hour,old["window_hour"])
    payload=_compose(db,hour)
    if payload is None:
        return False
    data=json.dumps(payload,ensure_ascii=True,separators=(",",":"),sort_keys=True)
    digest=sha256(data.encode("ascii")).hexdigest()
    if old and old["digest"]==digest:
        return False
    db.execute("INSERT INTO research_briefs(made_ns,window_hour,digest,payload) VALUES(?,?,?,?)",
               (int(now*1e9),hour,digest,data))
    cap=db.execute("SELECT seq FROM research_briefs ORDER BY seq DESC LIMIT 1 OFFSET ?",(MAX_SNAPSHOTS,)).fetchone()
    if cap:
        db.execute("DELETE FROM research_briefs WHERE seq<=?",(cap["seq"],))
    return True

def latest(store, *, history_id=None):
    if history_id is not None and (type(history_id) is not int or not 1<=history_id<10**18):
        raise ValueError("Invalid brief identifier.")
    with store.db() as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        enabled=bool(db.execute("SELECT 1 FROM fields f "+_ACTIVE+" LIMIT 1").fetchone())
        flags={"collection_paused":store._console_paused(db),"active_registered_scope":enabled}
        if history_id is None:
            row=db.execute("SELECT * FROM research_briefs ORDER BY seq DESC LIMIT 1").fetchone()
        else:
            row=db.execute("SELECT * FROM research_briefs WHERE seq=?",(history_id,)).fetchone()
            if row is None:
                raise KeyError(history_id)
        constants=dict(authority="research_read_only",**flags,retained_snapshots=MAX_SNAPSHOTS)
        if row is None:
            return dict(**constants,snapshot=None)
        data=json.loads(row["payload"])
        window=_utc(row["window_hour"])
        return dict(**constants,snapshot=dict(id=row["seq"],created_ns=row["made_ns"],
            sha256=row["digest"],window_from=window.isoformat(),
            window_to=(window+timedelta(days=WINDOW_DAYS)).isoformat(),**data))
