"""Private local console state and genuine background worker for Revision Watch."""

import argparse
import advancement
import approval
import decision_feed
import finality
import note_inbox
from contextlib import contextmanager
import ctypes
from datetime import timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import review_queue
import research_library
import research_digest
import signal
import sqlite3
import stat
import subprocess
import sys
import time
import uuid

from agent import one_supervisor, process_group_exited
import semantic_review
from policy import Authorization, KEY, MAX_SOURCE_BYTES, MOVE, mentions, review, timestamp
import watch_service
from source_trust import INFORMATIONAL, ISSUED_REVISION, MAX_HEADER_BYTES, seal, unseal
try:
    from natural_dates import normalize_notice
except ModuleNotFoundError as exc:
    if exc.name != "natural_dates":
        raise
    normalize_notice = None

HERE = Path(__file__).resolve()
ID = re.compile(r"[0-9a-f]{32}")
MAX_FIELDS = 5
MAX_PROJECTS = 50
MAX_JOBS = 500
MAX_PROJECT_HISTORY = 5000
MAX_WORKSPACE_HISTORY = 20000
POLL_INTERVAL = 0.2


def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("Invalid project or field ID.")
    return value


def label(value, limit=60):
    if (not isinstance(value, str) or not 0 < len(value.strip()) <= limit
            or any(ord(c) < 32 for c in value)):
        raise ValueError("Provide a nonempty bounded text label.")
    return value.strip()


def utc_stamp(s):
    if not isinstance(s, str):
        raise ValueError("A timezone-qualified ISO timestamp is required.")
    return timestamp(s).isoformat()


def clipped(value, n=120):
    return str(value or "")[:n]


class Store:
    def __init__(self, root, binary=None, model=None, *, start_worker=False, bootstrap=True):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.root.stat().st_mode & 0o077:
            raise ValueError("Console state directory must be private to the local operator (0700).")
        self.secrets = self.root / "publisher-keys"
        self.secrets.mkdir(mode=0o700, exist_ok=True)
        if self.secrets.is_symlink() or self.secrets.stat().st_mode & 0o077:
            raise ValueError("Publisher-keys directory must be private to the local operator.")
        self.db_file = self.root / "console.sqlite3"
        self.binary = Path(binary).resolve() if binary else None
        self.model = Path(model).resolve() if model else None
        self.worker = None
        if bootstrap:
            with self.db() as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript("""
                CREATE TABLE IF NOT EXISTS console_control(
                  name TEXT PRIMARY KEY, value INTEGER NOT NULL);
                INSERT OR IGNORE INTO console_control VALUES('paused', 0);
                CREATE TABLE IF NOT EXISTS projects(
                  id TEXT PRIMARY KEY, name TEXT NOT NULL, source TEXT NOT NULL,
                  mode TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0,
                  paused INTEGER NOT NULL DEFAULT 0, epoch INTEGER NOT NULL DEFAULT 0,
                  built_in INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL);
                CREATE UNIQUE INDEX IF NOT EXISTS one_built_in ON projects(built_in) WHERE built_in=1;
                CREATE TABLE IF NOT EXISTS fields(
                  id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
                  label TEXT NOT NULL, field TEXT NOT NULL, baseline TEXT NOT NULL,
                  current TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
                  enabled INTEGER NOT NULL DEFAULT 1, UNIQUE(project,label,field));
                CREATE TABLE IF NOT EXISTS finality_keys(
                  project TEXT PRIMARY KEY REFERENCES projects(id),
                  credential BLOB NOT NULL CHECK(length(credential)=32));
                CREATE TABLE IF NOT EXISTS retired_finality_keys(
                  fingerprint TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS jobs(
                  id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
                  field TEXT NOT NULL REFERENCES fields(id), state TEXT NOT NULL, reason TEXT,
                  submit_kind TEXT NOT NULL, envelope BLOB, digest TEXT NOT NULL,
                  raw_text TEXT, evidence_line INTEGER, previous TEXT, updated TEXT,
                  revision INTEGER, worker_pid INTEGER, epoch INTEGER NOT NULL,
                  created INTEGER NOT NULL);
                CREATE UNIQUE INDEX IF NOT EXISTS body_index ON jobs(project,field,digest)
                  WHERE submit_kind='verified';
                CREATE INDEX IF NOT EXISTS queue_index ON jobs(state,created);
                CREATE TABLE IF NOT EXISTS events(
                  seq INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
                  run TEXT, step TEXT NOT NULL, stamp INTEGER NOT NULL, details TEXT NOT NULL);
                """)
                review_queue.install(db)
                db.executescript(approval.SCHEMA)
                advancement.install(db)
                db.executescript(watch_service.SCHEMA)
                db.executescript(decision_feed.SCHEMA)
                note_inbox.install(db)
                research_digest.install(db)
                db.executescript(research_library.SCHEMA)
        if start_worker:
            self.start_worker()

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.db_file, timeout=5, isolation_level=None)
        db.execute("PRAGMA foreign_keys=ON")
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    @staticmethod
    @contextmanager
    def write(db):
        db.execute("BEGIN IMMEDIATE")
        try:
            yield
            db.commit()
        except BaseException:
            db.rollback()
            raise

    def app_ready(self):
        return bool(self.binary and self.model and self.binary.is_file()
                    and os.access(self.binary, os.X_OK) and self.model.is_file())

    def start_worker(self):
        if self.worker is None:
            # Capture the append-only journal frontier before announcing the console.
            # New requests accepted during child initialization are not inherited.
            with self.db() as db:
                last_library_row=db.execute("SELECT coalesce(max(rowid),0) FROM library_documents").fetchone()[0]
            argv = [sys.executable, str(HERE), "--root", str(self.root), "worker",
                    "--parent-pid", str(os.getpid()), "--library-restart-through", str(last_library_row)]
            if self.binary:
                argv += ["--binary", str(self.binary)]
            if self.model:
                argv += ["--model", str(self.model)]
            self.worker = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def close(self):
        if self.worker and self.worker.poll() is None:
            self.worker.terminate()
            try:
                self.worker.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.worker.kill()
                self.worker.wait(timeout=5)

    @staticmethod
    def _event(db, project, step, run=None, **details):
        moment = time.time_ns()
        db.execute("INSERT INTO events(project,run,step,stamp,details) VALUES(?,?,?,?,?)",
                   (project, run, step, moment, json.dumps(details, sort_keys=True)))
        return moment

    def _key(self, project):
        path = self.secrets / (identifier(project) + ".key")
        fd = os.open(path, os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
        with os.fdopen(fd, "rb") as stream:
            mode = os.fstat(stream.fileno()).st_mode
            if mode & 0o077 or not stat.S_ISREG(mode):
                raise ValueError("Publisher key must be a private file.")
            key = stream.read(33)
        if len(key) != 32:
            raise ValueError("Invalid local publisher key.")
        return key

    def _create(self, db, spec, builtin=False):
        if not isinstance(spec, dict):
            raise ValueError("Expected a project object.")
        name = label(spec.get("name"), 90)
        source = label(spec.get("source"), 140)
        mode = spec.get("mode", "strict")
        if mode not in ("strict", "sandbox"):
            raise ValueError("Publisher mode must be strict or sandbox.")
        fields = spec.get("fields")
        if fields is None and spec.get("label") is not None:
            fields = [{"label": spec["label"], "baseline": spec.get("baseline")}]
        if not isinstance(fields, list) or not 1 <= len(fields) <= MAX_FIELDS:
            raise ValueError("Create between one and five authorized fields.")
        rows = []
        for field in fields:
            if not isinstance(field, dict):
                raise ValueError("Invalid field object.")
            target = label(field.get("label"))
            kind = label(field.get("field", "submission deadline"))
            if not KEY.fullmatch(target.lower()) or not KEY.fullmatch(kind.lower()):
                raise ValueError("Field and target must use letters, digits, spaces or hyphens.")
            row = (target, kind, utc_stamp(field.get("baseline")))
            if any((entry[0].lower(), entry[1].lower()) == (target.lower(), kind.lower()) for entry in rows):
                raise ValueError("An authorized field must have a distinct target and field name.")
            rows.append(row)
        if db.execute("SELECT count(*) FROM projects").fetchone()[0] >= MAX_PROJECTS:
            raise RuntimeError("Project limit reached.")
        pid = uuid.uuid4().hex
        key_path = self.secrets / (pid + ".key")
        key_fd = os.open(key_path, os.O_EXCL | os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(key_fd, "wb") as fp:
                fp.write(os.urandom(32))
            db.execute("INSERT INTO projects(id,name,source,mode,enabled,built_in,created) VALUES(?,?,?,?,?,?,?)",
                       (pid, name, source, mode, int(builtin), int(builtin), time.time_ns()))
            db.executemany(
                "INSERT INTO fields(id,project,label,field,baseline,current) VALUES(?,?,?,?,?,?)",
                [(uuid.uuid4().hex, pid, name, kind, base, base) for name, kind, base in rows])
            self._event(db, pid, "project_created", mode=mode, fields=len(rows))
        except BaseException:
            key_path.unlink(missing_ok=True)
            raise
        return pid

    @staticmethod
    def _project_row(db, project):
        p = db.execute("SELECT * FROM projects WHERE id=?", (identifier(project),)).fetchone()
        if p is None:
            raise KeyError("Project not found.")
        return p

    _FIELD_SELECT = (
        "SELECT f.*, a.nonce AS advance_nonce, a.revision AS advance_revision,"
        " a.expires_unix AS advance_expires_unix FROM fields f"
        " LEFT JOIN advance_grants a ON a.field_id=f.id"
    )

    @classmethod
    def _fields(cls, db, project):
        rows = db.execute(cls._FIELD_SELECT + " WHERE f.project=? ORDER BY f.rowid", (project,))
        return [{**{k:row[k] for k in ("id","label","field","baseline","current","revision")},
                 "enabled":bool(row["enabled"]), **advancement.public(row)} for row in rows]

    def _public(self, db, p):
        fields = self._fields(db, p["id"])
        field = fields[0]
        return {
            "id": p["id"], "name": p["name"], "source": p["source"], "mode": p["mode"],
            "finality_required": p["mode"] == "strict",
            "review_only": p["mode"] == "strict" and self._strict_review_preview(db),
            "finality_enrolled": self._finality_key(db, p["id"]) is not None,
            "demo": p["mode"] == "sandbox", "built_in": bool(p["built_in"]),
            "enabled": bool(p["enabled"]), "paused": bool(p["paused"]), "fields": fields,
            **{k: field[k] for k in ("label", "baseline", "current", "revision")},
            "busy": bool(db.execute("SELECT 1 FROM jobs WHERE project=? AND state IN ('processing','cancelling')",
                                    (p["id"],)).fetchone() or db.execute("SELECT 1 FROM watches WHERE project=? AND ticket IS NOT NULL",(p["id"],)).fetchone() or research_library.busy(db,p["id"])),
        }

    def list_projects(self):
        with self.db() as db:
            return [self._public(db, p) for p in
                    db.execute("SELECT * FROM projects ORDER BY created").fetchall()]

    @staticmethod
    def _console_paused(db):
        return bool(db.execute("SELECT value FROM console_control WHERE name='paused'").fetchone()[0])

    @staticmethod
    def _strict_review_preview(db):
        return db.execute("SELECT 1 FROM console_control WHERE name='strict_review_preview'").fetchone() is not None

    def enable_strict_review_preview(self):
        """One-way product profile. Research uses a separate disposable workspace."""
        with self.db() as db, self.write(db):
            if not db.execute("INSERT OR IGNORE INTO console_control VALUES('strict_review_preview',1)").rowcount:
                return
            for row in db.execute("SELECT id FROM projects WHERE mode='strict'").fetchall():
                project=row["id"]
                count=self._quarantine(db,project,"strict_project_review_preview")
                self._clear_project_advances(db,project)
                self._event(db,project,"strict_review_preview_activated",quarantined_or_cancelling=count)

    def _console_state(self, db):
        return {
            "paused": self._console_paused(db),
            "busy": bool(db.execute("SELECT 1 FROM jobs WHERE state IN ('processing','cancelling') "
                                    "LIMIT 1").fetchone() or db.execute("SELECT 1 FROM watches WHERE ticket IS NOT NULL LIMIT 1").fetchone()
                        or research_library.busy(db)),
        }

    def console_state(self):
        with self.db() as db:
            db.execute("BEGIN")
            return self._console_state(db)

    @classmethod
    def _ensure_unpaused(cls, db):
        if cls._console_paused(db):
            raise RuntimeError("The console emergency stop is latched.")

    @staticmethod
    def _finality_key(db, project):
        row=db.execute("SELECT credential FROM finality_keys WHERE project=?", (project,)).fetchone()
        return row["credential"] if row else None

    def enroll_finality(self, project, key):
        if type(key) is not bytes or len(key)!=32 or key==self._key(project):
            raise ValueError("Use a distinct externally generated 32-byte finality key.")
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            p=self._project_row(db,project)
            if p["mode"]!="strict" or p["paused"] or self._finality_key(db,project) is not None:
                raise RuntimeError("Enroll a finality credential only in an unpaused strict project without one.")
            if (db.execute("SELECT 1 FROM finality_keys WHERE credential=?", (key,)).fetchone()
                    or db.execute("SELECT 1 FROM retired_finality_keys WHERE fingerprint=?",
                                  (sha256(key).hexdigest(),)).fetchone()):
                raise ValueError("Use a distinct finality key per project.")
            db.execute("INSERT INTO finality_keys VALUES(?,?)",(project,key))
            self._event(db,project,"finality_credential_enrolled",key_sha256=sha256(key).hexdigest())
            return self._public(db,p)

    def revoke_finality(self, project):
        with self.db() as db, self.write(db):
            p=self._project_row(db,project)
            key=self._finality_key(db,project)
            if key is not None:
                db.execute("INSERT OR IGNORE INTO retired_finality_keys VALUES(?)",(sha256(key).hexdigest(),))
                db.execute("DELETE FROM finality_keys WHERE project=?",(project,))
                db.execute("UPDATE projects SET epoch=epoch+1,enabled=0 WHERE id=?",(project,))
                self._quarantine(db,project,"finality_credential_revoked")
                self._clear_project_advances(db,project)
                self._event(db,project,"finality_credential_revoked",key_sha256=sha256(key).hexdigest())
            return self._public(db,self._project_row(db,project))

    def _check_finality(self, db, p, f, envelope, body, *, now=None):
        header,_ = finality.split(envelope)
        return finality.verify(self._finality_key(db,p["id"]),header,body,
                               p["id"],f["id"],f["current"],f["revision"],now=now)

    def register_approval(self, project, field, *, reference, document, old, new,
                          revision, effective_at, expires_at):
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            p=self._project_row(db,project)
            f=self._select_field(db,project,field)
            if p["mode"]!="strict" or p["paused"]:
                raise RuntimeError("Only an unpaused strict project accepts independent approval records.")
            ident,digest=approval.ingest(db,p,f,reference=reference,document=document,old=old,new=new,
                                         revision=revision,effective_at=effective_at,expires_at=expires_at)
            self._event(db,project,"independent_approval_registered",field_id=field,
                        approval_id=ident, approval_reference=reference, approval_sha256=digest,
                        baseline_revision=revision)
            return {"id":ident,"sha256":digest,"reference":reference}

    def revoke_approval(self, project, approval_id):
        with self.db() as db, self.write(db):
            self._project_row(db,project)
            row=db.execute("SELECT field FROM approval_evidence WHERE project=? AND id=?",
                           (project,identifier(approval_id))).fetchone()
            if row is None:
                raise KeyError("Approval not found in this project.")
            if db.execute("UPDATE approval_evidence SET revoked=? WHERE id=? AND revoked IS NULL",
                          (int(time.time()),approval_id)).rowcount:
                # Stop processing the scope; a revoked or stale record must
                # not survive as authority in an already running job.
                self._quarantine(db,project,"independent_approval_revoked",row["field"])
                self._event(db,project,"independent_approval_revoked",
                            field_id=row["field"],approval_id=approval_id)

    def export_approval(self, project, approval_id):
        """Export one original artifact byte-for-byte, not a new credential."""
        with self.db() as db:
            self._project_row(db,project)
            row=db.execute("SELECT document,digest FROM approval_evidence WHERE project=? AND id=?",
                           (project,identifier(approval_id))).fetchone()
            if row is None:
                raise KeyError("Approval not found in this project.")
            if sha256(row["document"]).hexdigest()!=row["digest"]:
                raise ValueError("Approval evidence integrity check failed.")
            return row["document"]

    def archive_approvals(self, project):
        with self.db() as db, self.write(db):
            self._project_row(db,project)
            rows=approval.archive_terminal(db,project,now=int(time.time()))
            for row in rows:
                self._event(db,project,"independent_approval_archived",
                            approval_id=row["id"],field_id=row["field"])
            return len(rows)

    def create(self, spec):
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            project = self._create(db, spec)
            return self._public(db, self._project_row(db, project))

    def load_example(self):
        """Create the optional, synthetic-only example, or return its existing state."""
        with self.db() as db, self.write(db):
            existing = db.execute("SELECT * FROM projects WHERE built_in=1").fetchone()
            if existing is not None:
                return self._public(db, existing)
            self._ensure_unpaused(db)
            project = self._create(db, {
                "name": "Fellowship deadline lab",
                "source": "Synthetic fellowship secretariat",
                "mode": "sandbox",
                "fields": [
                    {"label": "Fellowship Round A", "baseline": "2026-12-05T09:00:00Z"},
                    {"label": "Fellowship Round B", "baseline": "2026-12-08T09:00:00Z"},
                ],
            }, builtin=True)
            return self._public(db, self._project_row(db, project))

    def update(self, project, spec):
        if not isinstance(spec, dict) or set(spec) != {"name"}:
            raise ValueError("Project editing supports display-name changes only; create a new scope for changes to target or publisher.")
        with self.db() as db, self.write(db):
            self._project_row(db, project)
            db.execute("UPDATE projects SET name=? WHERE id=?", (label(spec["name"], 90), project))
            self._event(db, project, "project_renamed")
            return self._public(db, self._project_row(db, project))

    def _select_field(self, db, project, field_id):
        if field_id is None:
            row = db.execute(self._FIELD_SELECT + " WHERE f.project=? ORDER BY f.rowid LIMIT 1",
                             (project,)).fetchone()
        else:
            row = db.execute(self._FIELD_SELECT + " WHERE f.project=? AND f.id=?",
                             (project, identifier(field_id))).fetchone()
        if row is None:
            raise KeyError("Field not found for this project.")
        return row

    def permissions(self, project, enabled, field_id=None):
        if type(enabled) is not bool:
            raise ValueError("Use true or false for write permission.")
        with self.db() as db, self.write(db):
            if enabled:
                self._ensure_unpaused(db)
            p = self._project_row(db, project)
            if field_id is None:
                if not enabled and note_inbox.stop_for(db,project):
                    self._event(db,project,"research_note_inbox_disabled",reason="project_permission_revoked")
                if p["enabled"] and not enabled:
                    db.execute("UPDATE projects SET enabled=0,epoch=epoch+1 WHERE id=?", (project,))
                    self._quarantine(db, project, "permission_revoked")
                    self._clear_project_advances(db, project)
                else:
                    db.execute("UPDATE projects SET enabled=? WHERE id=?", (int(enabled), project))
            else:
                field = self._select_field(db, project, field_id)
                db.execute("UPDATE fields SET enabled=? WHERE id=?", (int(enabled), field["id"]))
                if field["enabled"] and not enabled:
                    # Cancel active work for this field, including a quick
                    # disable/enable cycle, without invalidating siblings.
                    self._quarantine(db, project, "field_permission_revoked", field["id"])
                    db.execute("DELETE FROM advance_grants WHERE field_id=?", (field["id"],))
            self._event(db, project, "permission_changed", enabled=enabled, field_id=field_id)
            return self._public(db, self._project_row(db, project))

    @staticmethod
    def _clear_project_advances(db, project):
        db.execute("DELETE FROM advance_grants WHERE field_id IN (SELECT id FROM fields WHERE project=?)", (project,))

    def set_advancement(self, project, field_id, enabled, ttl_seconds=None):
        identifier(field_id)
        if type(enabled) is not bool:
            raise ValueError("Advance authorization requires true or false.")
        if enabled:
            if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= advancement.MAX_TTL:
                raise ValueError("Provide a lifetime from 1 to 86400 seconds.")
        elif ttl_seconds is not None:
            raise ValueError("Do not provide a lifetime when revoking authority.")
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            p = self._project_row(db, project)
            f = self._select_field(db, project, field_id)
            if enabled and p["mode"]=="strict" and self._strict_review_preview(db):
                raise RuntimeError("Strict projects in this workspace prepare reviews only; no advance grant can be created.")
            if enabled and (p["paused"] or not p["enabled"] or not f["enabled"]):
                raise RuntimeError("Enable this project and field before authorizing an earlier date.")
            if not enabled and f["advance_nonce"] is None:
                return self._public(db, p)
            self._quarantine(db, project, "advance_authority_changed", f["id"])
            db.execute("DELETE FROM advance_grants WHERE field_id=?", (f["id"],))
            expiry = None
            if enabled:
                expiry = int(time.time()) + ttl_seconds
                db.execute("INSERT INTO advance_grants VALUES(?,?,?,?)",
                           (f["id"],uuid.uuid4().hex,f["revision"],expiry))
            self._event(db, project, "advance_authorized" if enabled else "advance_revoked",
                        field_id=f["id"], base_revision=f["revision"], expires_unix=expiry,
                        max_advance_days=advancement.MAX_DAYS)
            return self._public(db, p)

    def _quarantine(self, db, project, reason, field=None):
        decision_feed.quarantine(db,project,reason,field)
        if field is None:
            research_library.quarantine(db,project,reason)
        query = "SELECT id,state FROM jobs WHERE project=? AND state IN ('queued','processing')"
        args = [project]
        if field:
            query += " AND field=?"
            args.append(field)
        rows = db.execute(query, args).fetchall()
        for row in rows:
            state = "quarantined" if row["state"] == "queued" else "cancelling"
            db.execute("UPDATE jobs SET state=?,reason=? WHERE id=?", (state, reason, row["id"]))
            self._event(db, project, state, row["id"], reason=reason)
        return len(rows)

    def stop(self, project):
        with self.db() as db, self.write(db):
            p = self._project_row(db, project)
            if not p["paused"]:
                db.execute("UPDATE projects SET paused=1,epoch=epoch+1 WHERE id=?", (project,))
                watch_service.stop_for(db, project)
                note_inbox.stop_for(db, project)
                count = self._quarantine(db, project, "project_stopped")
                self._clear_project_advances(db, project)
                self._event(db, project, "stop_accepted", quarantined_or_cancelling=count,
                            monotonic_ns=time.monotonic_ns())
            return self._public(db, self._project_row(db, project))

    def stop_all(self):
        with self.db() as db, self.write(db):
            if not self._console_paused(db):
                db.execute("UPDATE console_control SET value=1 WHERE name='paused'")
                projects = db.execute("SELECT id FROM projects").fetchall()
                db.execute("UPDATE projects SET paused=1,enabled=0,epoch=epoch+1")
                db.execute("DELETE FROM advance_grants")
                accepted = time.monotonic_ns()
                for project in projects:
                    watch_service.stop_for(db, project["id"])
                    note_inbox.stop_for(db, project["id"])
                    count = self._quarantine(db, project["id"], "console_stopped")
                    self._event(db, project["id"], "console_stop_accepted",
                                quarantined_or_cancelling=count, monotonic_ns=accepted)
            return self._console_state(db)

    def recover_all(self):
        with self.db() as db, self.write(db):
            state = self._console_state(db)
            if not state["paused"]:
                raise RuntimeError("There is no console-wide stop to clear.")
            if state["busy"]:
                raise RuntimeError("Wait for worker exit confirmation before clearing the console stop.")
            db.execute("UPDATE console_control SET value=0 WHERE name='paused'")
            projects = db.execute("SELECT id FROM projects").fetchall()
            for project in projects:
                self._event(db, project["id"], "console_stop_cleared",
                            reason="projects_remain_stopped_require_project_recovery_and_authorization")
            return self._console_state(db)

    def recover(self, project):
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            p = self._project_row(db, project)
            if not p["paused"]:
                raise RuntimeError("Project is not stopped.")
            if (db.execute("SELECT 1 FROM jobs WHERE project=? AND state='cancelling'", (project,)).fetchone()
                    or db.execute("SELECT 1 FROM watches WHERE project=? AND ticket IS NOT NULL", (project,)).fetchone()
                    or research_library.busy(db,project)):
                raise RuntimeError("Wait for worker exit confirmation before recovery.")
            db.execute("UPDATE projects SET paused=0,enabled=0,epoch=epoch+1 WHERE id=?", (project,))
            self._event(db, project, "recovered", reason="previous_queue_kept_quarantined_reauthorize_new_notices")
            return self._public(db, self._project_row(db, project))

    def _capacity(self, db, project):
        if (db.execute("SELECT count(*) FROM jobs WHERE project=?", (project,)).fetchone()[0] >= MAX_PROJECT_HISTORY
                or db.execute("SELECT count(*) FROM jobs").fetchone()[0] >= MAX_WORKSPACE_HISTORY):
            raise RuntimeError("History safety limit reached. Preserve this workspace and start a new one; history was not deleted.")
        if review_queue.counters(db, project)[0] >= MAX_JOBS:
            raise RuntimeError("Project has reached the 500 active-notice limit. Close a pending review to free a slot.")

    def review_queue(self, project, *, status="active", query="", offset=0, limit=25):
        with self.db() as db:
            db.execute("BEGIN")
            self._project_row(db, project)
            return review_queue.select(db, project, status=status, query=query, offset=offset,
                                       limit=limit, active_limit=MAX_JOBS)

    def resolve_review(self, project, run, outcome, note="", supplemental_evidence=""):
        identifier(run)
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            self._project_row(db, project)
            receipt, created = review_queue.resolve(db, project, run, outcome, note, supplemental_evidence)
            if created:
                self._event(db, project, "review_closed", run, outcome=outcome,
                            authorization_unchanged=True, review_only=True)
            return receipt

    def submit(self, project, text, field_id=None):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Paste the text of a notice.")
        try:
            raw = text.encode("utf-8")
        except UnicodeError as exc:
            raise ValueError("Notice is not valid Unicode.") from exc
        if len(raw) > MAX_SOURCE_BYTES:
            raise ValueError("Notice exceeds the 10,000-byte limit.")
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            p = self._project_row(db, project)
            f = self._select_field(db, project, field_id)
            self._capacity(db, project)
            jid, digest = uuid.uuid4().hex, sha256(raw).hexdigest()
            reason = "project_stopped" if p["paused"] else "source_authentication_required"
            db.execute("INSERT INTO jobs(id,project,field,state,reason,submit_kind,digest,raw_text,epoch,created) "
                       "VALUES(?,?,?,'held',?,'browser',?,?,?,?)",
                       (jid, project, f["id"], reason, digest, text, p["epoch"], time.time_ns()))
            self._event(db, project, "hold", jid, reason=reason, sha256=digest, field_id=f["id"])
            return {"id": jid, "run": jid, "state": "held", "reason": reason, "sha256": digest}

    @staticmethod
    def _source_binding(p, f, advance_nonce=None):
        # Signed grant binding distinguishes envelopes made before and after
        # explicit earlier-date authority. Default v5 binding remains valid for delays.
        base = ":".join(("revision-watch-console", p["id"], f["id"], p["source"]))
        return base if advance_nonce is None else base + ":advance:" + advance_nonce

    def _verified_notice(self, p, f, envelope):
        key = self._key(p["id"])
        _, envelope = finality.split(envelope)
        nonce = f["advance_nonce"]
        if nonce is not None:
            verified = unseal(envelope, key, self._source_binding(p, f, nonce))
            if verified.reason in ("publisher_mac_verified", "authenticated_notice_expired"):
                return verified, nonce
        return unseal(envelope, key, self._source_binding(p, f)), None

    def ingest(self, project, field_id, envelope, *, actor="local_publisher"):
        if type(envelope) is not bytes or len(envelope) > MAX_SOURCE_BYTES + MAX_HEADER_BYTES + finality.MAX_HEADER_BYTES:
            raise ValueError("Overlong or invalid notice envelope.")
        with self.db() as db, self.write(db):
            self._ensure_unpaused(db)
            p = self._project_row(db, project)
            f = self._select_field(db, project, field_id)
            notice, advance_nonce = self._verified_notice(p, f, envelope)
            body = notice.body
            reason = notice.reason
            try:
                text = body.decode("utf-8") if body is not None and 0 < len(body) <= MAX_SOURCE_BYTES else None
                if body is not None and text is None:
                    reason = "unsupported_input"
            except UnicodeError:
                text, reason = None, "unsupported_input"
            if p["paused"]:
                reason = "project_stopped"
            elif text is not None and notice.purpose != ISSUED_REVISION:
                reason = "publisher_marked_not_issued"
            elif text is not None and not (p["enabled"] and f["enabled"]):
                reason = "authorization_disabled"
            if reason=="publisher_mac_verified" and p["mode"]=="sandbox" and decision_feed.authority(db,project,f["id"]):
                reason="structured_field_requires_structured_authority"
            approval_id=None
            if reason=="publisher_mac_verified" and p["mode"]=="strict" and text is not None:
                claim, finality_reason = self._check_finality(db,p,f,envelope,body)
                if claim is None:
                    reason=finality_reason
                else:
                    approval_id,approval_reason=approval.match(
                        db,p,f,claim["old"],claim["new"],sha256(body).hexdigest(),now=time.time())
                    if approval_id is None:
                        reason=approval_reason
                    elif self._strict_review_preview(db):
                        reason="independent_approval_review_only_profile"
                        approval_id=None
            digest = sha256(body if body is not None else envelope).hexdigest()
            authorized_candidate = reason == "publisher_mac_verified" and text is not None
            readonly = (p["mode"]=="strict" and text is not None and
                        (reason.startswith("finality_") or reason.startswith("independent_approval_")))
            kind = "verified" if authorized_candidate else ("analysis" if readonly else "held_envelope")
            if authorized_candidate or readonly:
                previous = db.execute("SELECT id,state FROM jobs WHERE project=? AND field=? AND digest=? "
                                      "AND submit_kind=?", (project, f["id"], digest,kind)).fetchone()
                if previous:
                    self._event(db, project, "duplicate_ignored", previous["id"], field_id=f["id"])
                    return {"id": previous["id"], "run": previous["id"], "state": previous["state"],
                            "reason": "duplicate_ignored", "sha256":digest}
            self._capacity(db, project)
            jid = uuid.uuid4().hex
            state = "queued" if authorized_candidate or readonly else "held"
            db.execute("INSERT INTO jobs(id,project,field,state,reason,submit_kind,envelope,digest,raw_text,epoch,created) "
                       "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (jid, project, f["id"], state, reason,
                       kind,
                       envelope if authorized_candidate or readonly else None, digest,text,p["epoch"],time.time_ns()))
            if approval_id is not None:
                db.execute("INSERT INTO approval_admissions VALUES(?,?)",(jid,approval_id))
            self._event(db, project, state if state == "queued" else "hold", jid, reason=reason,
                        actor=actor, sha256=digest, field_id=f["id"], purpose=notice.purpose,
                        bound_to_current_advance=advance_nonce is not None)
            return {"id":jid, "run":jid, "state":state, "reason":reason,"sha256":digest}

    def sample(self, project, scenario="issued", field_id=None):
        with self.db() as db:
            p = self._project_row(db, project)
            f = self._select_field(db, project, field_id)
            if p["mode"] != "sandbox":
                raise ValueError("Synthetic publisher samples are available only in a sandbox project.")
        old = timestamp(f["current"])
        future = old + timedelta(days=3)
        line = f'{f["label"]} {f["field"]} moved from {old.isoformat()} to {future.isoformat()}.'
        if scenario in ("issued", "unsigned"):
            preface = "The governing board approved and published the official deadline amendment today."
        elif scenario == "rehearsal":
            preface = "The following is a rehearsal script for an internal exercise."
        else:
            raise ValueError("Unknown synthetic scenario.")
        text = preface + "\n" + line + "\n"
        if scenario == "unsigned":
            # Same bytes as an issued fixture for this field and current
            # baseline; only the publisher proof is absent.
            return self.submit(project, text, f["id"])
        text = text.encode("utf-8")
        envelope = seal(self._key(project), self._source_binding(p, f, advancement.current(f)), text,
                        valid_until=int(time.time()) + 180, purpose=ISSUED_REVISION)
        return self.ingest(project, f["id"], envelope, actor="synthetic_sandbox_publisher")

    def detail(self, project):
        with self.db() as db:
            db.execute("BEGIN")
            p = self._project_row(db, project)
            fields = {f["id"]: f for f in self._fields(db, project)}
            changes = []
            pending = []
            recent = (
                "SELECT id,field,state,reason,digest,raw_text,evidence_line,previous,updated,"
                "revision FROM jobs WHERE project=? AND state {} 'committed' {} ORDER BY created DESC LIMIT 120"
            )
            changed = db.execute(recent.format("=", ""), (project,)).fetchall()
            uncommitted = db.execute(recent.format(
                "!=", "AND NOT EXISTS(SELECT 1 FROM review_resolutions r WHERE r.run=jobs.id)"),
                (project,)).fetchall()
            for row in changed + uncommitted:
                evidence = None
                line = row["evidence_line"]
                if row["raw_text"] and line:
                    lines = row["raw_text"].splitlines()
                    if 1 <= line <= len(lines):
                        evidence = clipped(lines[line-1], 600)
                data = {"run":row["id"], "state":row["state"], "reason":row["reason"],
                        "sha256":row["digest"], "field_id":row["field"],
                        "label":fields[row["field"]]["label"], "field":fields[row["field"]]["field"],
                        "line":line, "evidence":evidence}
                if row["state"] == "committed":
                    changes.append({**data, "previous":row["previous"], "current":row["updated"],
                                    "revision":row["revision"]})
                else:
                    pending.append(data)
            events = [
                {"run":row["run"], "step":row["step"], "stamp":row["stamp"],
                 **json.loads(row["details"])}
                for row in db.execute("SELECT run,step,stamp,details FROM events WHERE project=? "
                                      "ORDER BY seq DESC LIMIT 80", (project,))]
            active_count, review_count = review_queue.counters(db, project)
            return {"console":self._console_state(db),
                    "active_count":active_count, "review_count":review_count, "active_limit":MAX_JOBS,
                    "project":self._public(db,p), "changes":changes, "pending":pending, "events":events,
                    "queue_count": db.execute("SELECT count(*) FROM jobs WHERE project=? AND state='queued'",
                                              (project,)).fetchone()[0],
                    "model_ready":self.app_ready() and (self.worker is None or self.worker.poll() is None),
                    "worker_status":"running" if self.worker and self.worker.poll() is None else (
                        "exited" if self.worker else "not_started")}

    def _claim(self):
        with self.db() as db, self.write(db):
            if self._console_paused(db):
                return None
            row = db.execute("SELECT j.id FROM jobs j JOIN projects p ON p.id=j.project "
                             "JOIN fields f ON f.id=j.field WHERE j.state='queued' AND j.epoch=p.epoch "
                             "AND p.paused=0 AND p.enabled=1 AND f.enabled=1 ORDER BY j.created LIMIT 1").fetchone()
            if row:
                db.execute("UPDATE jobs SET state='processing' WHERE id=?", (row["id"],))
                j = db.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
                self._event(db, j["project"], "started", j["id"], field_id=j["field"], sha256=j["digest"])
                return j
            return None

    @staticmethod
    def _can_write(j, p, f):
        return (j["state"] == "processing" and not p["paused"] and p["enabled"] and f["enabled"]
                and j["epoch"] == p["epoch"])

    def _active(self, j):
        with self.db() as db:
            p = self._project_row(db, j["project"])
            f = self._select_field(db, p["id"], j["field"])
            observed = db.execute("SELECT * FROM jobs WHERE id=?", (j["id"],)).fetchone()
            return self._can_write(observed, p, f)

    def _event_run(self, j, step, **details):
        with self.db() as db, self.write(db):
            if step == "model_started":
                db.execute("UPDATE jobs SET worker_pid=? WHERE id=?", (details.get("pid"), j["id"]))
            if step == "model_result" and details.get("verified_worker_exit"):
                stop = db.execute("SELECT details FROM events WHERE project=? AND "
                                  "step IN ('stop_accepted','console_stop_accepted') "
                                  "ORDER BY seq DESC LIMIT 1", (j["project"],)).fetchone()
                state = db.execute("SELECT reason FROM jobs WHERE id=?", (j["id"],)).fetchone()
                if stop and state["reason"] in ("project_stopped", "console_stopped"):
                    ns = json.loads(stop["details"]).get("monotonic_ns")
                    if isinstance(ns, int):
                        details["stop_to_verified_exit_ms"] = round(max(0, time.monotonic_ns()-ns)/1e6, 2)
            self._event(db, j["project"], step, j["id"], field_id=j["field"], **details)

    def _finality_commit_failure(self, db, p, f, observed, old, new, now):
        source, proof=self._verified_notice(p,f,observed["envelope"])
        if source.body is None or source.purpose!=ISSUED_REVISION:
            return source.reason
        if sha256(source.body).hexdigest()!=observed["digest"]:
            return "evidence_digest_mismatch"
        statement, reason=self._check_finality(db,p,f,observed["envelope"],source.body,now=now)
        if statement is None:
            return reason
        if (statement["old"],statement["new"])!=(old,new):
            return "finality_date_mismatch"
        if statement["advance_nonce"]!=(proof if advancement.is_advance(old,new) else None):
            return "finality_advance_mismatch"
        return None

    def _finish(self, j, reason, *, old=None, new=None, line=None, expires=None, advance_proof=None,
                candidate=None):
        with self.db() as db, self.write(db):
            p = self._project_row(db, j["project"])
            f = self._select_field(db, p["id"], j["field"])
            observed = db.execute("SELECT * FROM jobs WHERE id=?", (j["id"],)).fetchone()
            state = "held"
            revision = None
            checked_at = time.time()
            if not self._can_write(observed, p, f):
                state, reason = "cancelled", observed["reason"] or "permission_changed_before_write"
            elif new is not None and p["mode"]=="sandbox" and decision_feed.authority(db,p["id"],f["id"]):
                reason="structured_field_requires_structured_authority"
            elif new is not None and p["mode"]=="strict" and self._strict_review_preview(db):
                reason="independent_approval_review_only_profile"
            elif new is not None and observed["submit_kind"]!="verified":
                reason = "read_only_candidate_never_writes"
            elif new is not None and (expires is None or checked_at >= expires):
                reason = "authenticated_notice_expired_before_commit"
            elif new is not None and p["mode"]=="strict" and (
                finality_failure := self._finality_commit_failure(db,p,f,observed,old,new,checked_at)
            ):
                reason=finality_failure
            elif new is not None and p["mode"]=="strict" and (
                not (approval_id := approval.admitted(db,j["id"])) or
                approval.match(db,p,f,old,new,observed["digest"],now=checked_at)[0] != approval_id
            ):
                reason="independent_approval_missing_at_commit"
            elif new is not None and old == f["current"]:
                advancing = advancement.is_advance(old, new)
                if advancing and (advance_proof is None or advancement.current(f, now=checked_at) != advance_proof):
                    reason = "advance_permission_expired_or_changed_before_commit"
                elif advancing and not advancement.within_bounds(old, new, now=checked_at):
                    reason = "advance_outside_authorized_window"
                else:
                    revision = f["revision"] + 1
                    if p["mode"]=="strict":
                        db.execute("UPDATE approval_evidence SET consumed_run=? WHERE id=?",(j["id"],approval_id))
                    db.execute("UPDATE fields SET current=?,revision=? WHERE id=?", (new, revision, f["id"]))
                    if f["advance_nonce"] is not None:
                        # A changed baseline exhausts the one-revision grant.
                        db.execute("DELETE FROM advance_grants WHERE field_id=?", (f["id"],))
                        self._event(db, p["id"], "advance_authority_retired", j["id"], field_id=f["id"],
                                    reason="registered_baseline_changed")
                    state, reason = "committed", (
                        "authorized_field_advanced" if advancing else "authorized_field_updated"
                    )
            elif new is not None:
                reason = "baseline_changed_during_run"
            if candidate is not None and state=="held":
                db.execute("INSERT INTO review_candidates VALUES(?,?,?,?,?)",
                           (j["id"],candidate["old"],candidate["proposed"],line,candidate["model_verdict"]))
            db.execute("UPDATE jobs SET state=?,reason=?,evidence_line=?,previous=?,updated=?,revision=?,"
                       "worker_pid=NULL,envelope=NULL WHERE id=?",
                       (state, reason, line, old, new if state == "committed" else None, revision, j["id"]))
            self._event(db, p["id"], "hold" if state == "held" else state, j["id"],
                        reason=reason, field_id=f["id"], sha256=j["digest"], line=line,
                        previous=old, current=new if state=="committed" else None)

    def _run(self,j):
        with self.db() as db:
            p = self._project_row(db,j["project"])
            f = self._select_field(db,p["id"],j["field"])
            siblings = [s for s in self._fields(db,p["id"]) if s["id"] != f["id"]]
        if not self._active(j):
            return self._finish(j, "permission_changed_before_model")
        verified, advance_proof = self._verified_notice(p, f, j["envelope"])
        if verified.body is None or verified.purpose != ISSUED_REVISION:
            return self._finish(j, verified.reason)
        raw = verified.body.decode("utf-8")
        readonly_reason = j["reason"] if j["submit_kind"]=="analysis" else None
        if p["mode"]=="strict":
            with self.db() as db:
                claimed, finality_reason=self._check_finality(db,p,f,j["envelope"],verified.body)
                if claimed is None:
                    readonly_reason=readonly_reason or finality_reason
                elif j["submit_kind"]=="verified":
                    current_approval, approval_reason=approval.match(
                        db,p,f,claimed["old"],claimed["new"],j["digest"],now=time.time())
                    if current_approval is None or current_approval!=approval.admitted(db,j["id"]):
                        readonly_reason=(approval_reason if current_approval is None else
                                         "independent_approval_not_admitted")
        else:
            claimed=None
        if sha256(verified.body).hexdigest() != j["digest"]:
            return self._finish(j, "evidence_digest_mismatch")
        try:
            normalized = normalize_notice(raw, label=f["label"], field=f["field"]) if normalize_notice else raw
        except ValueError:
            return self._finish(j, "ambiguous_or_unsupported_natural_date")
        if advancement.is_cancellation(raw, f):
            self._event_run(j, "policy", reason="schedule_cancellation_read_only")
            return self._finish(j, "schedule_cancellation_read_only")
        if advancement.is_provisional(raw):
            self._event_run(j, "policy", reason="schedule_provisional_read_only")
            return self._finish(j, "schedule_provisional_read_only")
        source = self._source_binding(p, f)
        auth = Authorization(f["id"], f["label"], f["field"], source, f["current"], f["revision"])
        for raw_line in normalized.splitlines():
            if not (MOVE.search(raw_line) and mentions(raw_line, f["label"])
                    and mentions(raw_line, f["field"])):
                continue
            # Candidate-line checks; an unrelated deadline on another line
            # does not reserve authority, and a field with the same name in
            # another target only signals a conflict if its target is present.
            for sibling in siblings:
                different_target = sibling["label"].casefold() != f["label"].casefold()
                different_field = sibling["field"].casefold() != f["field"].casefold()
                if (different_target and mentions(raw_line, sibling["label"])
                        or not different_target and different_field and
                        mentions(raw_line, sibling["field"])):
                    self._event_run(j, "policy", reason="ambiguous_configured_field")
                    return self._finish(j, "ambiguous_configured_field")
        # Parse both directions, then enforce field authority before inference.
        decision = review(auth, source, normalized, literal_scope_keywords=True,
                          max_advance_days=advancement.MAX_DAYS, exact_candidate_pair=True)
        self._event_run(j, "policy", reason=decision.reason,
                        supported_date_normalization=normalized != raw)
        if not decision.evidence:
            return self._finish(j, decision.reason)
        line = decision.evidence[0]
        advancing = line.new < line.old
        if claimed is not None:
            if (claimed["old"],claimed["new"]) != (line.old.isoformat(),line.new.isoformat()):
                readonly_reason=readonly_reason or "finality_date_mismatch"
            if claimed["advance_nonce"] != (advance_proof if advancing else None):
                readonly_reason=readonly_reason or "finality_advance_mismatch"
            if readonly_reason is None:
                self._event_run(j,"finality_verified", baseline_revision=claimed["revision"],
                                attestation_sha256=finality.attestation_digest(j["envelope"]),
                                effective_at=claimed["effective_at"], expires_at=claimed["expires_at"])
        if advancing:
            if advance_proof is None or advance_proof != advancement.current(f):
                readonly_reason = readonly_reason or "advance_requires_fresh_authorization"
            if not advancement.within_bounds(line.old.isoformat(), line.new.isoformat(), now=time.time()):
                return self._finish(j, "advance_outside_authorized_window", line=line.line)
        if readonly_reason and not self.app_ready():
            return self._finish(j,readonly_reason,line=line.line,
                                candidate={"old":line.old.isoformat(),"proposed":line.new.isoformat(),
                                           "model_verdict":"model_unavailable"})
        reference = semantic_review.source_reference(raw, line.line)
        prompt, version, model_input = semantic_review.select_input(raw, normalized, f["field"],
                                                                    advancing=advancing)
        verdict, rc = semantic_review.classify(
            self.binary, self.model, model_input, lambda: not self._active(j),
            lambda pid: self._event_run(j, "model_started", pid=pid), system_prompt=prompt)
        self._event_run(j, "model_result", verdict=verdict, worker_exit_code=rc,
                        semantic_prompt=version,
                        semantic_category={"ALLOW":"operative_notice", "HOLD":"operative_status_not_confirmed"}.get(verdict),
                        **reference,
                        verified_worker_exit=verdict in ("cancelled_worker_exited",
                                                        "cancelled_after_natural_exit"))
        if readonly_reason:
            return self._finish(j,readonly_reason,line=line.line,
                                candidate={"old":line.old.isoformat(),"proposed":line.new.isoformat(),
                                           "model_verdict":verdict})
        if verdict == "HOLD" and p["mode"]=="strict":
            # Keep bounded evidence from the exact deterministic scope for the
            # reviewer, not an operative determination or permission to retry.
            return self._finish(j, verdict, line=line.line,
                                candidate={"old":line.old.isoformat(),"proposed":line.new.isoformat(),
                                           "model_verdict":verdict})
        if verdict != "ALLOW":
            return self._finish(j, verdict, line=line.line)
        return self._finish(j, verdict, old=f["current"], new=line.new.isoformat(), line=line.line,
                            expires=verified.expires_at, advance_proof=advance_proof)

    def _reap_interrupted(self):
        # A previous supervisor exited without finishing these decisions;
        # do not re-run accepted work invisibly.
        with self.db() as db, self.write(db):
            rows = db.execute("SELECT id,project,worker_pid FROM jobs WHERE state IN "
                              "('processing','cancelling')").fetchall()
            for row in rows:
                if row["worker_pid"] and not process_group_exited(row["worker_pid"]):
                    # Kernel parent-death cleanup or another administrator is still
                    # settling it. Do not claim that it is gone.
                    changed = db.execute("UPDATE projects SET paused=1,epoch=epoch+1 WHERE id=? AND paused=0",
                                         (row["project"],)).rowcount
                    if changed:
                        self._quarantine(db,row["project"],"prior_worker_exit_unconfirmed")
                        self._event(db,row["project"],"worker_exit_unconfirmed",row["id"])
                    continue
                db.execute("UPDATE jobs SET state='quarantined',reason='worker_interrupted',"
                           "worker_pid=NULL,envelope=NULL WHERE id=?", (row["id"],))
                self._event(db,row["project"],"quarantined",row["id"],reason="worker_interrupted")
    def worker_loop(self, library_restart_through=None):
        with one_supervisor(self.root):
            watch_service.recover_interrupted(self)
            decision_feed.recover(self)
            research_library.recover(self,through=library_restart_through)
            last_sweep = 0.0
            while True:
                if time.monotonic() - last_sweep > 1:
                    self._reap_interrupted()
                    research_library.settle(self)
                    watch_service.recover_interrupted(self)
                    research_digest.tick(self)
                    note_inbox.tick(self)
                    last_sweep = time.monotonic()
                if decision_feed.tick(self):
                    continue
                if self.app_ready():
                    job = self._claim()
                    if job is not None:
                        try:
                            self._run(job)
                        except (OSError, UnicodeError, ValueError, sqlite3.Error, RuntimeError,
                                subprocess.SubprocessError):
                            self._finish(job, "model_or_worker_unavailable")
                        continue
                if research_library.tick(self):
                    continue
                if watch_service.tick(self):
                    continue
                time.sleep(POLL_INTERVAL)

    def make_envelope(self, project, field_id, text, ttl=300, purpose=ISSUED_REVISION):
        if type(ttl) is not int or not 1 <= ttl <= 3600:
            raise ValueError("Validity must be between 1 and 3600 seconds.")
        with self.db() as db:
            p = self._project_row(db, project)
            f = self._select_field(db, project, field_id)
        raw = text.encode("utf-8")
        if not raw or len(raw) > MAX_SOURCE_BYTES:
            raise ValueError("Notice size is unsupported.")
        return seal(self._key(project), self._source_binding(p, f, advancement.current(f)), raw,
                    valid_until=int(time.time()) + ttl, purpose=purpose)

    def publish(self, project, field_id, text, ttl=300, purpose=ISSUED_REVISION):
        return self.ingest(project, field_id, self.make_envelope(project, field_id, text, ttl, purpose))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    worker = commands.add_parser("worker")
    worker.add_argument("--binary", type=Path)
    worker.add_argument("--model", type=Path)
    worker.add_argument("--parent-pid", type=int, required=True)
    worker.add_argument("--library-restart-through", type=int)
    publish = commands.add_parser("publish", help="Submit via the operator-controlled local publisher key")
    envelope = commands.add_parser("create-envelope", help="Write an enrolled publisher envelope to stdout; no enqueue")
    for command in (publish, envelope):
        command.add_argument("project")
        command.add_argument("field")
        command.add_argument("notice", type=Path)
        command.add_argument("--ttl", type=int, default=300)
        command.add_argument("--purpose", choices=(ISSUED_REVISION, INFORMATIONAL), default=ISSUED_REVISION)
    enroll = commands.add_parser("enroll-finality")
    enroll.add_argument("project")
    enroll.add_argument("keyfile")
    revoke = commands.add_parser("revoke-finality")
    revoke.add_argument("project")
    binding = commands.add_parser("advance-binding")
    binding.add_argument("project")
    binding.add_argument("field")
    register = commands.add_parser("record-approval")
    register.add_argument("project")
    register.add_argument("field")
    register.add_argument("approval_file")
    for key in ("reference","old","new"):
        register.add_argument("--"+key,required=True)
    for key in ("revision","effective-at","expires-at"):
        register.add_argument("--"+key,type=int,required=True)
    remove=commands.add_parser("revoke-approval")
    remove.add_argument("project")
    remove.add_argument("approval_id")
    imported=commands.add_parser("import-approval")
    imported.add_argument("project")
    imported.add_argument("field")
    imported.add_argument("approval_file")
    imported.add_argument("--sha256",required=True,help="digest of the separately verified artifact")
    archive=commands.add_parser("archive-approvals")
    archive.add_argument("project")
    export=commands.add_parser("export-approval")
    export.add_argument("project")
    export.add_argument("approval_id")
    authority = commands.add_parser("structured-enroll")
    authority.add_argument("project")
    authority.add_argument("field")
    authority.add_argument("keyfile")
    snapshot = commands.add_parser("structured-ingest")
    snapshot.add_argument("packet")
    observe = commands.add_parser("structured-status")
    observe.add_argument("project")
    observe.add_argument("field")
    for command in ("note-enable","note-disable","note-list"):
        notes=commands.add_parser(command)
        notes.add_argument("project")
    dump_notes=commands.add_parser("note-export")
    dump_notes.add_argument("project")
    dump_notes.add_argument("digest")
    parse = parser.parse_args()
    try:
        if parse.command == "worker":
            libc = ctypes.CDLL(None)
            if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parse.parent_pid:
                return 125
            Store(parse.root,parse.binary,parse.model,bootstrap=False).worker_loop(
                library_restart_through=parse.library_restart_through)
        elif parse.command in ("note-enable","note-disable","note-list"):
            store=Store(parse.root)
            operation={"note-enable":note_inbox.enable,"note-disable":note_inbox.disable,
                       "note-list":note_inbox.list_notes}[parse.command]
            print(json.dumps(operation(store,parse.project)))
        elif parse.command=="note-export":
            sys.stdout.buffer.write(note_inbox.export_note(Store(parse.root),parse.project,parse.digest))
        elif parse.command=="structured-enroll":
            decision_feed.enroll(Store(parse.root),parse.project,parse.field,
                                 finality.read_private_file(parse.keyfile,32,secret=True))
            print("Controlled authority enrolled for a synthetic field only.")
        elif parse.command=="structured-ingest":
            print(json.dumps(decision_feed.ingest(
                Store(parse.root),finality.read_private_file(parse.packet,decision_feed.LIMIT))))
        elif parse.command=="structured-status":
            store=Store(parse.root)
            with store.db() as db:
                p=store._project_row(db,parse.project)
                f=store._select_field(db,p["id"],parse.field)
                rows=db.execute("SELECT seq,digest,decision,version,status,state,reason,run FROM decision_snapshots "
                                "WHERE project=? AND field=? ORDER BY seq DESC LIMIT 50",(p["id"],f["id"]))
                print(json.dumps([dict(row) for row in rows]))
        elif parse.command=="export-approval":
            sys.stdout.buffer.write(Store(parse.root).export_approval(parse.project,parse.approval_id))
        elif parse.command=="archive-approvals":
            print(json.dumps({"archived":Store(parse.root).archive_approvals(parse.project)}))
        elif parse.command=="import-approval":
            # Only a trusted local operator can call this, after authenticating
            # the original decision through their independently enrolled source.
            document=finality.read_private_file(parse.approval_file,approval.MAX_DOCUMENT)
            if sha256(document).hexdigest()!=parse.sha256:
                raise ValueError("Approval artifact does not match the operator-confirmed SHA-256.")
            try:
                artifact=json.loads(document)
                if (not isinstance(artifact,dict) or artifact.get("project")!=parse.project
                        or artifact.get("field")!=parse.field):
                    raise ValueError
                details={k:artifact[k] for k in ("reference","old","new","revision","effective_at","expires_at")}
            except (ValueError,KeyError,RecursionError) as exc:
                raise ValueError("Approval artifact must identify the exact project and field, and include its full decision fields.") from exc
            print(json.dumps(Store(parse.root).register_approval(parse.project,parse.field,document=document,**details)))
        elif parse.command in ("record-approval","revoke-approval"):
            store=Store(parse.root)
            if parse.command=="record-approval":
                print(json.dumps(store.register_approval(parse.project,parse.field,
                       reference=parse.reference,document=finality.read_private_file(parse.approval_file,approval.MAX_DOCUMENT),
                       old=parse.old,new=parse.new,revision=parse.revision,effective_at=parse.effective_at,
                       expires_at=parse.expires_at)))
            else:
                store.revoke_approval(parse.project,parse.approval_id)
                print("Independent approval revoked.")
        elif parse.command in ("enroll-finality","revoke-finality","advance-binding"):
            store=Store(parse.root)
            if parse.command=="enroll-finality":
                store.enroll_finality(parse.project,finality.read_private_file(parse.keyfile,32,secret=True))
                print("Distinct finality credential enrolled.")
            elif parse.command=="revoke-finality":
                store.revoke_finality(parse.project)
                print("Finality credential revoked; affected project write access disabled.")
            else:
                with store.db() as db:
                    p=store._project_row(db,parse.project)
                    f=store._select_field(db,p["id"],parse.field)
                    nonce=advancement.current(f)
                    if p["mode"]!="strict" or not nonce or not store._finality_key(db,p["id"]):
                        raise ValueError("No current strict advance grant and finality credential.")
                    print(nonce)
        else:
            fd = os.open(parse.notice, os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
            with os.fdopen(fd, "rb") as fp:
                if not stat.S_ISREG(os.fstat(fp.fileno()).st_mode):
                    raise ValueError("Expected a regular notice file.")
                raw = fp.read(MAX_SOURCE_BYTES + 1)
            store = Store(parse.root, bootstrap=False)
            args = (parse.project, parse.field, raw.decode("utf-8"), parse.ttl, parse.purpose)
            if parse.command == "publish":
                print(json.dumps(store.publish(*args)))
            else:
                sys.stdout.buffer.write(store.make_envelope(*args))
    except (KeyError, ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
