"""Read-only views of enrolled decisions. Never admit, replay, or write a notice."""
from contextlib import contextmanager
from hashlib import sha256
import json
import re
import time

import approval

PAGE_SIZE = 20
MAX_PAGES = 500
STATUSES = ("active", "consumed", "revoked", "expired", "stale", "not-effective")
TOKEN = re.compile(r"[a-z0-9_-]{1,80}", re.ASCII | re.IGNORECASE)
RECORD = re.compile(r"[0-9a-f]{32}", re.ASCII)
QUERY = """
SELECT a.id,a.field AS field_id,a.reference,a.old,a.new,a.revision,a.effective,a.expires,
       a.registered,a.revoked,a.consumed_run,a.digest,h.archived,
       f.label,f.field,f.current,f.revision AS current_revision,
       CASE WHEN a.consumed_run IS NOT NULL THEN 'consumed'
       WHEN a.revoked IS NOT NULL THEN 'revoked'
       WHEN a.expires<=:now THEN 'expired'
       WHEN a.revision<>f.revision OR a.old<>f.current THEN 'stale'
       WHEN a.effective>:now THEN 'not-effective'
       ELSE 'active' END AS status
FROM approval_evidence a JOIN fields f ON f.id=a.field AND f.project=a.project
LEFT JOIN archived_approvals h ON h.approval_id=a.id
WHERE a.project=:project
"""

@contextmanager
def snapshot(store, project):
    with store.db() as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        p = db.execute("SELECT id,mode FROM projects WHERE id=?", (project,)).fetchone()
        if p is None:
            raise KeyError(project)
        yield db, p, int(time.time())


def browse(store, project, *, q="", status="all", field="", page="1"):
    if len(q) > 120 or (q and not q.isprintable()) or status not in ("all", "archived", *STATUSES):
        raise ValueError("Invalid approval search or status.")
    if not re.fullmatch(r"[1-9][0-9]{0,2}", page, re.ASCII) or int(page)>MAX_PAGES:
        raise ValueError("Approval page must be between 1 and 500.")
    if field and not TOKEN.fullmatch(field):
        raise ValueError("Invalid approval field.")
    page = int(page)
    with snapshot(store, project) as (db, p, now):
        if field and not db.execute("SELECT 1 FROM fields WHERE id=? AND project=?",(field,project)).fetchone():
            raise KeyError(field)
        params={"project":project,"now":now,"q":q.strip(),"status":status,"field":field,
                "limit":PAGE_SIZE,"offset":(page-1)*PAGE_SIZE}
        selection = """WITH results AS (""" + QUERY + """)
        SELECT * FROM results WHERE (:status='all' OR status=:status OR (:status='archived' AND archived IS NOT NULL))
          AND (:field='' OR field_id=:field)
          AND (:q='' OR instr(lower(reference),lower(:q))>0 OR instr(lower(digest),lower(:q))>0
            OR instr(lower(label),lower(:q))>0 OR instr(lower(field),lower(:q))>0)"""
        total = db.execute("SELECT count(*) FROM ("+selection+")",params).fetchone()[0]
        records = db.execute(selection+" ORDER BY registered DESC,id DESC LIMIT :limit OFFSET :offset",params)
        return dict(mode=p["mode"], page=page, limit=PAGE_SIZE,total=total,
                    more=page<MAX_PAGES and page*PAGE_SIZE<total,
                    browse_limit=MAX_PAGES*PAGE_SIZE,items=[dict(x) for x in records])


def record(store, project, *, id):
    if not RECORD.fullmatch(id):
        raise ValueError("Invalid approval record identifier.")
    with snapshot(store, project) as (db, _, now):
        a = db.execute(QUERY+" AND a.id=:id",dict(project=project,id=id,now=now)).fetchone()
        if a is None:
            raise KeyError(id)
        data=dict(a)
        document=db.execute("""SELECT CASE WHEN length(document)<=? THEN document END
          FROM approval_evidence WHERE project=? AND id=?""",(approval.MAX_DOCUMENT,project,id)).fetchone()[0]
        data["evidence_integrity"] = isinstance(document,bytes) and sha256(document).hexdigest()==a["digest"]
        if data["evidence_integrity"]:
            obj=json.loads(document)
            if (type(obj) is dict and type(obj.get("issuer")) is str and approval.REF.fullmatch(obj["issuer"])
                    and type(obj.get("approved_at")) is int and obj.get("status")=="adopted"):
                data.update(issuer=obj["issuer"],approved_at=obj["approved_at"],decision_status="adopted")
        return data


def match_status(store, project, *, run):
    if not RECORD.fullmatch(run):
        raise ValueError("Invalid notice run identifier.")
    with snapshot(store, project) as (db, p, now):
        j=db.execute("""SELECT j.id,j.field,j.previous,j.updated,j.state,j.reason,j.digest,j.submit_kind,j.revision,
               f.current,f.revision AS current_revision,f.label,f.field AS field_name
               FROM jobs j JOIN fields f ON f.id=j.field AND f.project=j.project
               WHERE j.project=? AND j.id=?""",(project,run)).fetchone()
        if j is None:
            raise KeyError(run)
        result=dict(run=run,state=j["state"],reason=j["reason"],kind=j["submit_kind"],
                    label=j["label"],field=j["field_name"],field_id=j["field"],current=j["current"],
                    current_revision=j["current_revision"],notice_sha256=j["digest"],
                    workspace_review_only=p["mode"]=="strict" and store._strict_review_preview(db))
        if p["mode"]!="strict":
            return dict(result,match_status="sandbox_not_applicable")
        admitted=db.execute("""SELECT a.id,a.reference,a.consumed_run
            FROM approval_admissions z JOIN approval_evidence a ON a.id=z.approval_id
            WHERE z.run=? AND a.project=? AND a.field=?""",(run,project,j["field"])).fetchone()
        if admitted:
            result.update(admitted_reference=admitted["reference"],admitted_approval_id=admitted["id"])
        c=approval.candidate(db,run)
        if j["state"]=="committed":
            return dict(result,match_status="consumed_by_this_run" if admitted and admitted["consumed_run"]==run
                        else "unavailable",old=j["previous"],new=j["updated"],committed_revision=j["revision"])
        if c is None:
            return dict(result, match_status="admitted_at_intake" if admitted else "no_exact_candidate")
        result.update(old=c["old"],new=c["proposed"],source_line=c["source_line"],candidate_assessment=c["model_verdict"])
        if c["old"]!=j["current"]:
            return dict(result,match_status="candidate_baseline_changed")
        f=dict(id=j["field"],revision=j["current_revision"])
        match,reason=approval.match(db,p,f,c["old"],c["proposed"],j["digest"],now=now)
        if match:
            result["current_match_id"]=match
        return dict(result,match_status=reason)
