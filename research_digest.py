"""Offline, append-only triage for already-held natural-language candidates."""
from contextlib import contextmanager
from hashlib import sha256
import re
import sqlite3
import time

PAGE_SIZE = 20
_BATCH = 20
_WRITABLE = frozenset(("research_tasks", "research_conflicts"))
_TASK_STATUS = frozenset(("all", "open", "archived"))
_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_tasks (
 seq INTEGER PRIMARY KEY, run TEXT UNIQUE NOT NULL REFERENCES jobs(id),
 project TEXT NOT NULL REFERENCES projects(id), field TEXT NOT NULL REFERENCES fields(id),
 previous TEXT NOT NULL, proposed TEXT NOT NULL, hold_reason TEXT NOT NULL, doubt TEXT NOT NULL,
 notice_sha256 TEXT NOT NULL, source_line INTEGER NOT NULL,
 source_sha256 TEXT, excerpt TEXT, excerpt_truncated INTEGER NOT NULL,
 checked INTEGER NOT NULL, collected_ns INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS research_project_order ON research_tasks(project,seq DESC);
CREATE INDEX IF NOT EXISTS research_exact_baseline ON research_tasks(project,field,previous,seq);
CREATE TABLE IF NOT EXISTS research_conflicts (
 seq INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
 field TEXT NOT NULL REFERENCES fields(id), previous TEXT NOT NULL,
 first_run TEXT NOT NULL REFERENCES research_tasks(run),
 later_run TEXT UNIQUE NOT NULL REFERENCES research_tasks(run), found_ns INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS research_conflict_order ON research_conflicts(project,seq DESC);
CREATE TRIGGER IF NOT EXISTS research_task_no_update BEFORE UPDATE ON research_tasks
 BEGIN SELECT RAISE(ABORT,'Research receipt is immutable'); END;
CREATE TRIGGER IF NOT EXISTS research_task_no_delete BEFORE DELETE ON research_tasks
 BEGIN SELECT RAISE(ABORT,'Research receipt is immutable'); END;
CREATE TRIGGER IF NOT EXISTS research_conflict_no_update BEFORE UPDATE ON research_conflicts
 BEGIN SELECT RAISE(ABORT,'Research disagreement is immutable'); END;
CREATE TRIGGER IF NOT EXISTS research_conflict_no_delete BEFORE DELETE ON research_conflicts
 BEGIN SELECT RAISE(ABORT,'Research disagreement is immutable'); END;
"""

def install(db):
    db.executescript(_SCHEMA)

def _authorizer(action, table, _, database, _trigger):
    if action == sqlite3.SQLITE_INSERT and database == "main" and table in _WRITABLE:
        return sqlite3.SQLITE_OK
    if action in (sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_TRANSACTION):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY

def _evidence(row):
    original = row["raw_text"]
    line = row["source_line"]
    if not isinstance(original, str) or not isinstance(line, int) or line<1:
        return None, None, False
    if sha256(original.encode("utf-8")).hexdigest()!=row["digest"]:
        return None, None, False
    lines=original.splitlines()
    if line>len(lines):
        return None, None, False
    selected=lines[line-1]
    return sha256(selected.encode("utf-8")).hexdigest(), selected[:600], len(selected)>600

def tick(store):
    """Collect a bounded batch under the existing supervisor, with no authority to change field/job tables."""
    with store.db() as db, store.write(db):
        # Check the global and project latches under the same transaction as indexing.
        if store._console_paused(db):
            return 0
        db.set_authorizer(_authorizer)
        try:
            rows=db.execute("""
              SELECT j.id AS run,j.project,j.field,j.digest,j.raw_text,j.reason AS hold_reason,
                c.old,c.proposed,c.source_line,c.model_verdict
              FROM review_candidates c JOIN jobs j ON j.id=c.run
              JOIN projects p ON p.id=j.project
              JOIN fields f ON f.id=j.field AND f.project=p.id
              WHERE j.state='held' AND p.mode='strict' AND p.paused=0
                AND j.submit_kind IN ('analysis','verified')
                AND NOT EXISTS(SELECT 1 FROM research_tasks t WHERE t.run=j.id)
              ORDER BY c.rowid LIMIT ?
            """,(_BATCH,)).fetchall()
            for row in rows:
                line_hash, excerpt, truncated=_evidence(row)
                now=time.time_ns()
                db.execute("""INSERT INTO research_tasks
                    (run,project,field,previous,proposed,hold_reason,doubt,notice_sha256,source_line,
                     source_sha256,excerpt,excerpt_truncated,checked,collected_ns)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (row["run"],row["project"],row["field"],row["old"],row["proposed"],
                     row["hold_reason"] or "held",row["model_verdict"],row["digest"],row["source_line"],
                     line_hash,excerpt,int(truncated),int(line_hash is not None),now))
                if line_hash is None:
                    continue
                earlier=db.execute("""SELECT run FROM research_tasks
                  WHERE project=? AND field=? AND previous=? AND proposed<>? AND checked=1
                    AND notice_sha256<>?
                  ORDER BY seq LIMIT 1""",(row["project"],row["field"],row["old"],row["proposed"],row["digest"])).fetchone()
                if earlier:
                    db.execute("""INSERT INTO research_conflicts(project,field,previous,first_run,later_run,found_ns)
                      VALUES(?,?,?,?,?,?)""",(row["project"],row["field"],row["old"],earlier["run"],row["run"],now))
            return len(rows)
        finally:
            db.set_authorizer(None)

@contextmanager
def _read_snapshot(store, project):
    with store.db() as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        p=db.execute("SELECT mode,paused FROM projects WHERE id=?",(project,)).fetchone()
        if p is None:
            raise KeyError(project)
        yield db,p

def browse(store,project,*,kind="tasks",status="all",before=""):
    if kind not in ("tasks","conflicts") or status not in _TASK_STATUS or (kind=="conflicts" and status!="all"):
        raise ValueError("Invalid research filters.")
    if before and not re.fullmatch(r"[1-9][0-9]{0,17}",before,re.ASCII):
        raise ValueError("Invalid research page cursor.")
    cutoff=int(before) if before else 10**18
    with _read_snapshot(store,project) as (db,p):
        totals=db.execute("""SELECT count(*) tasks, coalesce(sum(r.run IS NULL),0) AS open_tasks,
          coalesce(max(t.collected_ns),0) AS refreshed_ns FROM research_tasks t
          LEFT JOIN review_resolutions r ON r.run=t.run WHERE t.project=?""",(project,)).fetchone()
        conflicts=db.execute("SELECT count(*) FROM research_conflicts WHERE project=?",(project,)).fetchone()[0]
        if kind=="tasks":
            rows=db.execute("""SELECT t.seq,t.run,t.previous,t.proposed,t.hold_reason,t.doubt,t.notice_sha256,
              t.source_line,t.source_sha256,t.checked,t.excerpt,t.excerpt_truncated,t.collected_ns,f.label,f.field,
              coalesce(r.outcome,'open') AS review_status FROM research_tasks t
              JOIN fields f ON f.id=t.field AND f.project=t.project
              LEFT JOIN review_resolutions r ON r.run=t.run
              WHERE t.project=? AND t.seq<?
               AND (?='all' OR (?='open' AND r.run IS NULL) OR (?='archived' AND r.run IS NOT NULL))
              ORDER BY t.seq DESC LIMIT ?""",(project,cutoff,status,status,status,PAGE_SIZE+1)).fetchall()
        else:
            rows=db.execute("""SELECT c.seq,c.previous,c.found_ns,f.label,f.field,
              a.run AS first_run,a.proposed AS first_proposed,a.notice_sha256 AS first_sha256,
              a.source_line AS first_line,a.source_sha256 AS first_line_sha256,a.excerpt AS first_excerpt,
              a.excerpt_truncated AS first_clipped,
              b.run AS later_run,b.proposed AS later_proposed,b.notice_sha256 AS later_sha256,
              b.source_line AS later_line,b.source_sha256 AS later_line_sha256,b.excerpt AS later_excerpt,
              b.excerpt_truncated AS later_clipped
              FROM research_conflicts c JOIN fields f ON f.id=c.field AND f.project=c.project
              JOIN research_tasks a ON a.run=c.first_run AND a.project=c.project
              JOIN research_tasks b ON b.run=c.later_run AND b.project=c.project
              WHERE c.project=? AND c.seq<? ORDER BY c.seq DESC LIMIT ?""",(project,cutoff,PAGE_SIZE+1)).fetchall()
        visible=rows[:PAGE_SIZE]
        return dict(kind=kind,mode=p["mode"],paused=bool(p["paused"] or store._console_paused(db)),
                    counts={**dict(totals),"conflicts":conflicts},items=[dict(x) for x in visible],
                    before=str(visible[-1]["seq"]) if len(rows)>PAGE_SIZE else None,authority="research_read_only")
