"""Read-only local operator workbench and spreadsheet-safe schedule export."""
from datetime import datetime, timezone
import csv
from io import StringIO


def overview(store):
    with store.db() as db:
        db.execute("BEGIN")
        dates = [dict(r) for r in db.execute("""
            SELECT p.id project_id, p.name project, p.mode, p.paused,
                f.id field_id, f.label, f.field, f.current, f.revision
            FROM projects p JOIN fields f ON f.project=p.id
            ORDER BY julianday(f.current),p.id,f.id
        """)]
        changes = [dict(r) for r in db.execute("""
            SELECT j.project project_id,p.name project, f.label, f.field,j.previous,j.updated current,j.revision
            FROM jobs j JOIN projects p ON p.id=j.project JOIN fields f ON f.id=j.field
            WHERE j.state='committed' ORDER BY j.created DESC,j.id DESC LIMIT 12
        """)]
        pending = db.execute("""SELECT count(*) FROM jobs j WHERE j.state IN ('held','quarantined','cancelled')
                  AND NOT EXISTS (SELECT 1 FROM review_resolutions r WHERE r.run=j.id)""").fetchone()[0]
        observations = db.execute("""SELECT count(*) FROM watch_snapshots s WHERE s.decision LIKE 'needs_review_%'
                  AND NOT EXISTS (SELECT 1 FROM watch_review r WHERE r.seq=s.seq)""").fetchone()[0]
        return {"dates":dates,"recent_changes":changes,"open_notices":pending,"open_observations":observations,
                "generated_at":datetime.now(timezone.utc).isoformat()}


def _cell(value):
    # Quote spreadsheet formula initiators even if they follow whitespace.
    text = str(value if value is not None else "")
    if text.lstrip().startswith(("=","+","-","@","\uff1d","\uff0b","\uff0d","\uff20")):
        return "'"+text
    return text


def dates_csv(store):
    string = StringIO(newline="")
    writer = csv.writer(string)
    names = [("Project","project"),("Mode","mode"),("Label","label"),("Milestone","field"),
             ("Current timestamp","current"),("Revision","revision"),("Project stopped","paused")]
    writer.writerow([h for h,_ in names])
    for row in overview(store)["dates"]:
        writer.writerow([_cell(row[k]) for _,k in names])
    return string.getvalue().encode("utf-8")
