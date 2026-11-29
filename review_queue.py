"""Operator review annotations. This module never admits work or grants writes."""

from datetime import datetime, timezone
import time
import approval

OUTCOMES = ("dismissed", "recorded")
TERMINAL = ("held", "quarantined", "cancelled")
_TERMINAL_SQL = "('held','quarantined','cancelled')"


def install(db):
    # Existing jobs remain exactly as they were. Nothing is pruned.
    db.executescript("""
      CREATE TABLE IF NOT EXISTS review_resolutions(
        run TEXT PRIMARY KEY REFERENCES jobs(id), outcome TEXT NOT NULL
          CHECK(outcome IN ('dismissed','recorded')),
        closed_ns INTEGER NOT NULL, note TEXT NOT NULL, supplemental_evidence TEXT NOT NULL);
      CREATE INDEX IF NOT EXISTS job_project_state ON jobs(project,state,created);
      CREATE TRIGGER IF NOT EXISTS immutable_review_resolution_update
        BEFORE UPDATE ON review_resolutions
        BEGIN SELECT RAISE(ABORT,'Review resolutions are immutable'); END;
      CREATE TRIGGER IF NOT EXISTS immutable_review_resolution_delete
        BEFORE DELETE ON review_resolutions
        BEGIN SELECT RAISE(ABORT,'Review resolutions are immutable'); END;
    """)


def bounded(value, limit, title):
    if not isinstance(value, str):
        raise ValueError(f"{title} must be text.")
    value = value.strip()
    try:
        raw = value.encode("utf-8")
    except UnicodeError as exc:
        raise ValueError(f"{title} has an invalid Unicode character.") from exc
    if len(raw) > limit or any(ord(c) < 32 and c not in "\t\n\r" for c in value):
        raise ValueError(f"{title} exceeds {limit} bytes or contains unsupported control characters.")
    return value


def _utc(ns):
    return datetime.fromtimestamp(ns / 1e9, tz=timezone.utc).isoformat() if ns is not None else None


def counters(db, project):
    row = db.execute(
        f"""SELECT count(*) AS work,
          coalesce(sum(CASE WHEN j.state IN {_TERMINAL_SQL} THEN 1 ELSE 0 END),0) AS review
          FROM jobs j WHERE j.project=? AND j.state!='committed'
          AND NOT EXISTS(SELECT 1 FROM review_resolutions r WHERE r.run=j.id)""",
        (project,)
    ).fetchone()
    return row["work"], row["review"]


def select(db, project, *, status="active", query="", offset=0, limit=25, active_limit=500):
    if status not in ("active", "resolved", "all"):
        raise ValueError("Review status must be active, resolved, or all.")
    if type(offset) is not int or not 0 <= offset <= 1_000_000:
        raise ValueError("Review offset must be between 0 and 1,000,000.")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Review limit must be between 1 and 100.")
    needle = bounded(query, 100, "Search")
    sql = """FROM jobs j JOIN fields f ON f.id=j.field
            LEFT JOIN review_resolutions r ON r.run=j.id WHERE j.project=?
            AND j.state IN """ + _TERMINAL_SQL
    args = [project]
    if status == "active":
        sql += " AND r.run IS NULL"
    elif status == "resolved":
        sql += " AND r.run IS NOT NULL"
    if needle:
        sql += """ AND (instr(lower(coalesce(j.reason,'')), lower(?))>0
                      OR instr(lower(f.label), lower(?))>0
                      OR instr(lower(f.field), lower(?))>0
                      OR instr(lower(j.digest), lower(?))>0
                      OR instr(lower(j.id), lower(?))>0
                      OR instr(lower(coalesce(r.outcome,'')), lower(?))>0)"""
        args += [needle] * 6
    total = db.execute("SELECT count(*) " + sql, args).fetchone()[0]
    rows = db.execute(
        """SELECT j.id, j.state, j.reason, j.digest, j.field, j.submit_kind, j.raw_text,
                  j.evidence_line, j.created, f.label, f.field AS field_name,
                  r.outcome, r.closed_ns, r.note, r.supplemental_evidence """
        + sql + " ORDER BY j.created DESC, j.id DESC LIMIT ? OFFSET ?", args + [limit, offset]
    ).fetchall()
    items = []
    for row in rows:
        body = row["raw_text"] or ""
        line = row["evidence_line"]
        lines = body.splitlines() if line else []
        excerpt = lines[line - 1] if line and 1 <= line <= len(lines) else body
        items.append({
            "run": row["id"], "state": row["state"], "reason": row["reason"],
            "sha256": row["digest"], "field_id": row["field"], "label": row["label"],
            "field": row["field_name"], "input_kind": row["submit_kind"],
            "line": line, "evidence": excerpt[:600] if excerpt else None,
            "evidence_truncated": len(excerpt) > 600,
            "candidate": approval.candidate(db,row["id"]),
            "created_at": _utc(row["created"]), "review_status": row["outcome"] or "active",
            "closed_at": _utc(row["closed_ns"]), "note": row["note"],
            "supplemental_evidence": row["supplemental_evidence"],
        })
    work, pending = counters(db, project)
    return {"items": items, "total": total, "offset": offset, "limit": limit,
            "active_count": work, "review_count": pending, "active_limit": active_limit}


def resolve(db, project, run, outcome, note="", supplemental_evidence=""):
    if outcome not in OUTCOMES:
        raise ValueError("Use dismissed or recorded. Review cannot authorize a write.")
    note = bounded(note, 700, "Review note")
    supplemental_evidence = bounded(supplemental_evidence, 2000, "Supplemental evidence")
    job = db.execute("SELECT state FROM jobs WHERE project=? AND id=?", (project, run)).fetchone()
    if job is None:
        raise KeyError("Notice not found in this project.")
    if job["state"] not in TERMINAL:
        raise RuntimeError("Only an already held, cancelled, or quarantined notice can be closed.")
    existing = db.execute("SELECT * FROM review_resolutions WHERE run=?", (run,)).fetchone()
    created = existing is None
    if created:
        closed = time.time_ns()
        db.execute("INSERT INTO review_resolutions VALUES(?,?,?,?,?)",
                   (run, outcome, closed, note, supplemental_evidence))
    else:
        if (existing["outcome"], existing["note"], existing["supplemental_evidence"]) != (
                outcome, note, supplemental_evidence):
            raise RuntimeError("This review is already closed. Its receipt cannot be edited.")
        closed = existing["closed_ns"]
    return {"run": run, "review_status": outcome, "closed_at": _utc(closed),
            "note": note, "supplemental_evidence": supplemental_evidence}, created
