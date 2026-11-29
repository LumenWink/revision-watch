"""Local registry of pre-existing, versioned decisions, separate from notices."""

from hashlib import sha256
import json
import re
import time
import uuid

MAX_DOCUMENT=8000
REF=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,119}")
SCHEMA="""
CREATE TABLE IF NOT EXISTS approval_evidence(
 id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
 field TEXT NOT NULL REFERENCES fields(id), reference TEXT NOT NULL, document BLOB NOT NULL,
 digest TEXT NOT NULL, old TEXT NOT NULL, new TEXT NOT NULL,
 revision INTEGER NOT NULL, effective INTEGER NOT NULL, expires INTEGER NOT NULL,
 registered INTEGER NOT NULL, revoked INTEGER, consumed_run TEXT REFERENCES jobs(id),
 UNIQUE(project,reference));
CREATE TABLE IF NOT EXISTS approval_admissions(
 run TEXT PRIMARY KEY REFERENCES jobs(id), approval_id TEXT NOT NULL REFERENCES approval_evidence(id));
CREATE TABLE IF NOT EXISTS review_candidates(
 run TEXT PRIMARY KEY REFERENCES jobs(id), old TEXT NOT NULL, proposed TEXT NOT NULL,
 source_line INTEGER NOT NULL, model_verdict TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS approvals_field ON approval_evidence(project,field,revision);
CREATE UNIQUE INDEX IF NOT EXISTS analysis_digest ON jobs(project,field,digest)
 WHERE submit_kind='analysis';
"""


def ingest(db,p,f,*,reference,document,old,new,revision,effective_at,expires_at, now=None):
    from policy import timestamp
    current=time.time() if now is None else now
    if (type(reference) is not str or not REF.fullmatch(reference)
            or type(document) is not bytes or not 0<len(document)<=MAX_DOCUMENT):
        raise ValueError("Use a bounded record reference and an independent decision artifact.")
    old,new=timestamp(old).isoformat(),timestamp(new).isoformat()
    if old==new or old!=f["current"] or type(revision) is not int or revision!=f["revision"]:
        raise ValueError("Approval must match the exact current numbered baseline and a different new instant.")
    if (type(effective_at) is not int or type(expires_at) is not int
            or not 10**9 <= effective_at <= current < expires_at < 10**10):
        raise ValueError("Approval must already be effective and unexpired.")
    try:
        artifact=json.loads(document)
        if type(artifact) is not dict:
            raise ValueError
        scope={k:artifact[k] for k in ("project","field","reference","old","new","revision",
                                      "effective_at","expires_at","status","approved_at","issuer")}
        if set(scope)!=set(artifact) or type(scope["revision"]) is not int or type(scope["effective_at"]) is not int or type(scope["expires_at"]) is not int:
            raise ValueError
        if (scope["project"],scope["field"],scope["reference"],timestamp(scope["old"]).isoformat(),
                timestamp(scope["new"]).isoformat(),scope["revision"],scope["effective_at"],scope["expires_at"],
                scope["status"])!=(p["id"],f["id"],reference,old,new,revision,effective_at,expires_at,"adopted"):
            raise ValueError
        if (type(scope["approved_at"]) is not int or not 10**9 <= scope["approved_at"] <= effective_at
                or type(scope["issuer"]) is not str or not REF.fullmatch(scope["issuer"])):
            raise ValueError
        # Reject duplicate JSON keys and ambiguous alternate serializations
        # that could be interpreted differently by other decision tooling.
        if len(json.loads(document,object_pairs_hook=lambda pairs:pairs))!=len(scope):
            raise ValueError
    except (KeyError,ValueError,TypeError,RecursionError) as exc:
        raise ValueError("Independent decision artifact does not match the adopted, effective, exact revision.") from exc
    digest=sha256(document).hexdigest()
    if db.execute("SELECT count(*) FROM approval_evidence WHERE project=?",(p["id"],)).fetchone()[0]>=500:
        raise RuntimeError("Approval history limit reached.")
    if db.execute("SELECT 1 FROM approval_evidence WHERE project=? AND (reference=? OR digest=?)",
                  (p["id"],reference,digest)).fetchone():
        raise ValueError("This decision reference or artifact is already registered.")
    ident=uuid.uuid4().hex
    db.execute("INSERT INTO approval_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (ident,p["id"],f["id"],reference,document,digest,old,new,revision,effective_at,
                expires_at,int(current),None,None))
    return ident,digest


def match(db,p,f,old,new,notice_digest,*,now):
    rows=db.execute("""SELECT id, digest, new FROM approval_evidence WHERE project=? AND field=? AND
        revision=? AND old=? AND effective<=? AND expires>? AND revoked IS NULL
        AND consumed_run IS NULL LIMIT 2""",
        (p["id"],f["id"],f["revision"],old,now,now)).fetchall()
    if not rows:
        return None,"independent_approval_required"
    if len(rows)!=1:
        return None,"independent_approval_ambiguous"
    if rows[0]["new"]!=new:
        return None,"independent_approval_date_mismatch"
    if rows[0]["digest"]==notice_digest:
        return None,"independent_approval_same_artifact"
    return rows[0]["id"],"independent_approval_verified"


def admitted(db,run):
    row=db.execute("SELECT approval_id FROM approval_admissions WHERE run=?",(run,)).fetchone()
    return row["approval_id"] if row else None


def candidate(db,run):
    row=db.execute("SELECT old,proposed,source_line,model_verdict FROM review_candidates WHERE run=?",
                   (run,)).fetchone()
    return dict(row) if row else None
