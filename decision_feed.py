"""Controlled structural authority lane. No publisher/network bridge; only synthetic sandboxes."""
import hmac
import json
import re
import time
import uuid
from hashlib import sha256

from policy import timestamp, MAX_EXTENSION_DAYS

DOMAIN=b"revision-watch/controlled-structured-head/v1\0"
ID=re.compile(r"[0-9a-f]{32}")
HASH=re.compile(r"[0-9a-f]{64}")
SLUG=re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,79}")
STATUSES={"proposed","pending","approved","active","suspended","revoked","superseded","expired"}
TERMINAL={"revoked","superseded","expired"}
TRANSITIONS={
 "proposed":{"proposed","pending","approved","active",*TERMINAL},
 "pending":{"pending","approved","active",*TERMINAL},
 "approved":{"approved","active","suspended",*TERMINAL},
 "active":{"active","suspended",*TERMINAL},
 "suspended":{"suspended","active",*TERMINAL},
}
KEYS={"project","field","seq","prev","decision","version","status","op","old","new","revision",
      "issued_at","effective_at","expires_at"}
LIMIT=2048
TTL=300
SCHEMA="""
CREATE TABLE IF NOT EXISTS decision_authorities(
 project TEXT NOT NULL REFERENCES projects(id),
 field TEXT PRIMARY KEY REFERENCES fields(id),
 credential BLOB NOT NULL UNIQUE CHECK(length(credential)=32),
 gap_floor INTEGER NOT NULL DEFAULT 0, forked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS decision_snapshots(
 project TEXT NOT NULL REFERENCES projects(id), field TEXT NOT NULL REFERENCES fields(id),
 seq INTEGER NOT NULL, digest TEXT NOT NULL UNIQUE, decision TEXT NOT NULL,
 version INTEGER NOT NULL, status TEXT NOT NULL, packet BLOB NOT NULL,
 epoch INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL, run TEXT REFERENCES jobs(id),
 PRIMARY KEY(field,seq), UNIQUE(field,decision,version));
CREATE INDEX IF NOT EXISTS pending_decisions ON decision_snapshots(state,seq);
"""

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def valid(s):
    if type(s) is not dict or s.keys()!=KEYS:
        return False
    check=lambda key,pat:type(s[key]) is str and pat.fullmatch(s[key]) is not None
    if not all(check(k,ID) for k in ("project","field")) or not check("decision",SLUG):
        return False
    if s["prev"] is not None and not check("prev",HASH):
        return False
    if any(type(s[k]) is not int or not 1<=s[k]<2**53 for k in ("seq","version","revision")):
        return False
    if any(type(s[k]) is not int or not 10**9<=s[k]<10**10 for k in ("issued_at","effective_at","expires_at")):
        return False
    if not (0<s["expires_at"]-s["issued_at"]<=TTL):
        return False
    if type(s["status"]) is not str or s["status"] not in STATUSES:
        return False
    if type(s["op"]) is not str or s["op"] not in {"extend_deadline","circulate_report"}:
        return False
    try:
        for k in ("old","new"):
            if type(s[k]) is not str or timestamp(s[k]).isoformat()!=s[k]:
                return False
    except (ValueError, OverflowError):
        return False
    return True

def seal(key,statement):
    """Publisher helper; credential creation and meaning remain outside the model."""
    if type(key) is not bytes or len(key)!=32 or not valid(statement):
        raise ValueError("Invalid structured statement or independent test credential.")
    body=canonical(statement)
    return hmac.digest(key,DOMAIN+body,"sha256").hex().encode()+b"\n"+body

def decode(packet):
    if type(packet) is not bytes or not 0<len(packet)<=LIMIT:
        raise ValueError("Invalid structured packet size.")
    mac,sep,body=packet.partition(b"\n")
    try:
        statement=json.loads(body)
        if not sep or not re.fullmatch(rb"[0-9a-f]{64}",mac) or not valid(statement) or canonical(statement)!=body:
            raise ValueError
    except (ValueError,TypeError,RecursionError) as exc:
        raise ValueError("Invalid or noncanonical structured packet.") from exc
    return mac,body,statement

def authenticate(auth,mac,body):
    return auth and hmac.compare_digest(mac,hmac.digest(auth["credential"],DOMAIN+body,"sha256").hex().encode())

def enroll(store,project,field,key):
    if type(key) is not bytes or len(key)!=32:
        raise ValueError("Use a dedicated 32-byte controlled authority key.")
    with store.db() as db, store.write(db):
        store._ensure_unpaused(db)
        p=store._project_row(db,project); f=store._select_field(db,project,field)
        if p["mode"]!="sandbox" or p["paused"] or not p["enabled"] or not f["enabled"]:
            raise ValueError("Structured writing is enrolled only for an enabled synthetic sandbox field.")
        publisher_keys=(store._key(row["id"]) for row in db.execute("SELECT id FROM projects").fetchall())
        if (any(hmac.compare_digest(key,k) for k in publisher_keys) or
            db.execute("SELECT 1 FROM finality_keys WHERE credential=?",(key,)).fetchone()):
            raise ValueError("Use a separate authority credential.")
        if db.execute("SELECT 1 FROM decision_authorities WHERE field=? OR credential=?",(field,key)).fetchone():
            raise ValueError("This field or key is already enrolled.")
        db.execute("INSERT INTO decision_authorities(project,field,credential) VALUES(?,?,?)",(project,field,key))
        store._quarantine(db,project,"structured_scope_enrolled",field)
        store._event(db,project,"structured_fixture_enrolled",field_id=field,key_sha256=sha256(key).hexdigest())

def authority(db,project,field):
    return db.execute("SELECT * FROM decision_authorities WHERE project=? AND field=?",(project,field)).fetchone()

def quarantine(db,project,reason,field=None):
    have=" AND field=?" if field is not None else ""
    params=[reason,project]+([field] if field is not None else [])
    db.execute("UPDATE decision_snapshots SET state='quarantined',reason=? WHERE project=? AND state='pending'"+have,params)

def recover(store):
    """Only freshly received generations may execute after supervisor startup."""
    with store.db() as db,store.write(db):
        for row in db.execute("SELECT DISTINCT project FROM decision_snapshots WHERE state='pending'").fetchall():
            quarantine(db,row["project"],"structured_supervisor_restarted")
            store._event(db,row["project"],"structured_pending_quarantined_on_restart")

def ingest(store,packet):
    mac,body,s=decode(packet)
    project,field=s["project"],s["field"]
    digest=sha256(packet).hexdigest()
    with store.db() as db,store.write(db):
        a=authority(db,project,field)
        if not authenticate(a,mac,body):
            raise ValueError("No matching controlled authority proof.")
        prior=db.execute("SELECT * FROM decision_snapshots WHERE field=? ORDER BY seq DESC LIMIT 1",(field,)).fetchone()
        if db.execute("SELECT 1 FROM decision_snapshots WHERE field=? AND digest=?",(field,digest)).fetchone():
            return {"state":"ignored","reason":"duplicate","digest":digest}
        p=store._project_row(db,project); f=store._select_field(db,project,field)
        seen=prior["seq"] if prior else 0
        if p["mode"]!="sandbox":
            raise ValueError("Structured writes are unavailable for verified projects.")
        if s["seq"]<seen:
            return {"state":"ignored","reason":"stale_generation","digest":digest}
        issue=None
        if s["seq"]==seen:
            db.execute("UPDATE decision_authorities SET forked=1 WHERE field=?",(field,))
            issue="structured_head_equivocation"
        elif s["seq"]==seen+1 and s["prev"]!=(prior["digest"] if prior else None):
            issue="structured_invalid_predecessor"
        elif s["seq"]!=seen+1:
            db.execute("UPDATE decision_authorities SET gap_floor=max(gap_floor,?) WHERE field=?",(s["seq"],field))
            issue="structured_chain_gap"
        elif prior:
            if s["decision"]==prior["decision"]:
                if s["version"]!=prior["version"]+1 or s["status"] not in TRANSITIONS.get(prior["status"],()):
                    issue="structured_invalid_transition"
                elif s["op"]!=decode(prior["packet"])[2]["op"]:
                    issue="structured_changed_decision_type"
            elif (s["version"]!=1 or prior["status"] not in TERMINAL or
                  db.execute("SELECT 1 FROM decision_snapshots WHERE field=? AND decision=?",(field,s["decision"])).fetchone()):
                issue="structured_invalid_successor"
        elif s["version"]!=1:
            issue="structured_invalid_first_version"
        now=time.time()
        if s["issued_at"]>now or s["expires_at"]<=now:
            issue=issue or "structured_snapshot_not_current"
        if prior and s["issued_at"]<decode(prior["packet"])[2]["issued_at"]:
            issue=issue or "structured_issuer_clock_rollback"
        if issue:
            # A correctly authenticated but inconsistent head prevents queued authority.
            # Unless it merely fails freshness it requires offline operator investigation.
            quarantine(db,project,issue,field)
            if issue not in {"structured_chain_gap","structured_snapshot_not_current"}:
                db.execute("UPDATE decision_authorities SET forked=1 WHERE field=?",(field,))
            store._event(db,project,issue,field_id=field,sequence=s["seq"],snapshot_sha256=digest)
            return {"state":"rejected","reason":issue,"digest":digest}
        if db.execute("SELECT count(*) FROM decision_snapshots WHERE field=?",(field,)).fetchone()[0]>=5000:
            quarantine(db,project,"structured_history_limit",field)
            store._event(db,project,"structured_history_limit",field_id=field)
            return {"state":"rejected","reason":"structured_history_limit","digest":digest}
        quarantine(db,project,"structured_head_changed",field)
        state,reason="observed","structured_nonoperative_status"
        if a["forked"]:
            reason="structured_authority_conflict"
        elif a["gap_floor"]>s["seq"]:
            reason="structured_missing_versions"
        elif (store._console_paused(db) or p["paused"] or not p["enabled"] or not f["enabled"]):
            reason="structured_scope_disabled"
        elif s["status"]=="active" and s["op"]=="extend_deadline":
            state,reason="pending","structured_current_head"
        elif s["op"]!="extend_deadline":
            reason="structured_nonwriting_operation"
        db.execute("INSERT INTO decision_snapshots VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL)",
          (project,field,s["seq"],digest,s["decision"],s["version"],s["status"],packet,p["epoch"],state,reason))
        store._event(db,project,"structured_head_recorded",field_id=field,sequence=s["seq"],snapshot_sha256=digest,
                     decision_status=s["status"],reason=reason)
        return {"state":state,"reason":reason,"digest":digest}

def tick(store):
    """Pure local worker step: recheck the persisted latest proof and commit atomically."""
    with store.db() as db,store.write(db):
        r=db.execute("SELECT * FROM decision_snapshots WHERE state='pending' ORDER BY rowid LIMIT 1").fetchone()
        if not r:
            return False
        project,field,seq=r["project"],r["field"],r["seq"]
        a=authority(db,project,field)
        p=store._project_row(db,project); f=store._select_field(db,project,field)
        mac,body,s=decode(r["packet"]); now=time.time()
        stop=store._console_paused(db) or p["paused"] or not p["enabled"] or not f["enabled"] or p["epoch"]!=r["epoch"]
        reason=None
        if (p["mode"]!="sandbox" or stop):
            reason="structured_scope_stopped"
        elif (not authenticate(a,mac,body) or a["forked"] or a["gap_floor"]>seq
              or (s["project"],s["field"],s["seq"])!=(project,field,seq)
              or db.execute("SELECT 1 FROM decision_snapshots WHERE field=? AND seq>?",(field,seq)).fetchone()):
            reason="structured_head_not_verified"
        elif s["status"]!="active" or s["op"]!="extend_deadline" or not s["issued_at"]<=now<s["expires_at"] or s["effective_at"]>now:
            reason="structured_not_currently_effective"
        elif (s["old"],s["revision"])!=(f["current"],f["revision"]):
            reason="structured_baseline_changed"
        elif db.execute("SELECT 1 FROM decision_snapshots WHERE field=? AND decision=? AND state='committed'",
                         (field,s["decision"])).fetchone():
            reason="structured_decision_already_consumed"
        elif not 0<(timestamp(s["new"])-timestamp(s["old"])).total_seconds()<=MAX_EXTENSION_DAYS*86400 or timestamp(s["new"]).timestamp()<=now:
            reason="structured_outside_extension_scope"
        else:
            try:
                store._capacity(db,project)
            except RuntimeError:
                reason="structured_capacity_reached"
        if reason:
            db.execute("UPDATE decision_snapshots SET state='held',reason=? WHERE field=? AND seq=?",(reason,field,seq))
            store._event(db,project,"structured_held",field_id=field,sequence=seq,reason=reason)
            return True
        run=uuid.uuid4().hex
        body_hash=sha256(body).hexdigest()
        rev=f["revision"]+1
        db.execute("INSERT INTO jobs(id,project,field,state,reason,submit_kind,digest,raw_text,evidence_line,previous,updated,revision,epoch,created) "
                   "VALUES(?,?,?,'committed','structured_fixture_extension','structured',?,?,1,?,?,?,?,?)",
                   (run,project,field,body_hash,body.decode("ascii"),s["old"],s["new"],rev,p["epoch"],time.time_ns()))
        db.execute("UPDATE fields SET current=?,revision=? WHERE id=?",(s["new"],rev,field))
        db.execute("DELETE FROM advance_grants WHERE field_id=?",(field,))
        db.execute("UPDATE decision_snapshots SET state='committed',reason='structured_fixture_extension',run=? WHERE field=? AND seq=?",
                   (run,field,seq))
        store._event(db,project,"committed",run,reason="structured_fixture_extension",field_id=field,sequence=seq,
                     sha256=body_hash,snapshot_sha256=r["digest"],line=1,previous=s["old"],current=s["new"])
        return True
