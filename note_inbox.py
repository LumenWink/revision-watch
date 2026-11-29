"""Owner-enabled, one-directory Markdown intake; never follows document instructions."""

from contextlib import contextmanager
from hashlib import sha256
import os
import re
import sqlite3
import stat
import time
import uuid

from intake_review import read_only

DIR = "research-note-inboxes"
MAX_BYTES = 8_000
MAX_SCAN = 128
MAX_NOTES = 500
MAX_GENERATIONS = 100
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}\.md", re.ASCII)
TOKEN = re.compile(r"[a-f0-9]{32}", re.ASCII)
FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC

SCHEMA = """
CREATE TABLE IF NOT EXISTS note_inbox_generations (
 token TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
 enabled_ns INTEGER NOT NULL, retired_ns INTEGER,
 device INTEGER NOT NULL, inode INTEGER NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS active_note_inbox ON note_inbox_generations(project)
 WHERE retired_ns IS NULL;
CREATE TABLE IF NOT EXISTS archived_research_notes(
 seq INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
 generation TEXT NOT NULL REFERENCES note_inbox_generations(token),
 name TEXT NOT NULL, digest TEXT NOT NULL, received_ns INTEGER NOT NULL,
 title TEXT NOT NULL, excerpt TEXT NOT NULL, bullet_count INTEGER NOT NULL,
 document BLOB NOT NULL CHECK(length(document) BETWEEN 1 AND 8000),
 UNIQUE(project,digest), UNIQUE(generation,name));
CREATE TRIGGER IF NOT EXISTS archived_note_no_update BEFORE UPDATE ON archived_research_notes
 BEGIN SELECT RAISE(ABORT,'Archived research note is immutable'); END;
CREATE TRIGGER IF NOT EXISTS archived_note_no_delete BEFORE DELETE ON archived_research_notes
 BEGIN SELECT RAISE(ABORT,'Archived research note is immutable'); END;
"""


def install(db):
    db.executescript(SCHEMA)


@contextmanager
def _dir(target, parent=None):
    fd = os.open(target, FLAGS, dir_fd=parent)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise OSError("Research inbox must be private to the local owner.")
        yield fd
    finally:
        os.close(fd)


def enable(store, project):
    with store.db() as db, store.write(db):
        p=store._project_row(db,project)
        store._ensure_unpaused(db)
        if p["paused"] or not p["enabled"]:
            raise RuntimeError("Recover and enable the project before enabling its research inbox.")
        if db.execute("SELECT 1 FROM note_inbox_generations WHERE project=? AND retired_ns IS NULL",
                      (project,)).fetchone():
            raise RuntimeError("This project already has an enabled research inbox.")
        if db.execute("SELECT count(*) FROM note_inbox_generations WHERE project=?",
                      (project,)).fetchone()[0] >= MAX_GENERATIONS:
            raise RuntimeError("Research inbox generation limit reached.")
        with _dir(store.root) as root:
            try:
                os.mkdir(DIR,0o700,dir_fd=root)
            except FileExistsError:
                pass
            with _dir(DIR,root) as base:
                token=uuid.uuid4().hex
                os.mkdir(token,0o700,dir_fd=base)
                with _dir(token,base) as inbox:
                    info=os.fstat(inbox)
        db.execute("INSERT INTO note_inbox_generations VALUES(?,?,?,NULL,?,?)",
                   (token,project,time.time_ns(),info.st_dev,info.st_ino))
        store._event(db,project,"research_note_inbox_enabled")
        return {"enabled":True,"inbox":str(store.root/DIR/token)}


def stop_for(db, project):
    return db.execute("UPDATE note_inbox_generations SET retired_ns=? WHERE project=? AND retired_ns IS NULL",
                      (time.time_ns(),project)).rowcount


def disable(store, project):
    with store.db() as db, store.write(db):
        store._project_row(db,project)
        if stop_for(db,project):
            store._event(db,project,"research_note_inbox_disabled")
    return {"enabled":False}


def list_notes(store,project):
    with store.db() as db:
        db.execute("BEGIN")
        store._project_row(db,project)
        row=db.execute("SELECT token FROM note_inbox_generations WHERE project=? AND retired_ns IS NULL",
                       (project,)).fetchone()
        notes=db.execute("""SELECT name,digest,received_ns,title,excerpt,bullet_count
                            FROM archived_research_notes WHERE project=? ORDER BY seq DESC LIMIT ?""",
                         (project,MAX_NOTES))
        return {"enabled":row is not None,"inbox":str(store.root/DIR/row["token"]) if row else None,
                "notes":[dict(r) for r in notes]}


def export_note(store,project,digest):
    if type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}",digest):
        raise ValueError("Expected the exact 64-character SHA-256 digest.")
    with store.db() as db:
        store._project_row(db,project)
        found=db.execute("SELECT document FROM archived_research_notes WHERE project=? AND digest=?",
                         (project,digest)).fetchone()
        if found is None:
            raise KeyError("Research note not found in this project.")
        return found["document"]


def _signature(info):
    return info.st_dev,info.st_ino,info.st_size,info.st_ctime_ns,info.st_mtime_ns


def _read_note(directory,name):
    try:
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=directory)
        with os.fdopen(fd,"rb") as fp:
            before=os.fstat(fp.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.geteuid() or
                before.st_mode & 0o022 or before.st_nlink!=1 or not 0<before.st_size<=MAX_BYTES):
                return None
            raw=fp.read(MAX_BYTES+1)
            after=os.fstat(fp.fileno())
            # Compare the named directory entry too, not merely the same fd.
            named=os.stat(name,dir_fd=directory,follow_symlinks=False)
            if (len(raw)!=before.st_size or _signature(before)!=_signature(after) or
                _signature(after)!=_signature(named) or after.st_nlink!=1 or named.st_nlink!=1):
                return None
        text=raw.decode("utf-8")
        if any(ord(c)<32 and c not in "\t\r\n" for c in text):
            return None
        note=read_only("md",text)
        if not note["title"] or not note["evidence"]:
            return None
        return sha256(raw).hexdigest(),note,raw
    except (OSError,UnicodeError,ValueError):
        return None


def _collect(store,active):
    if not TOKEN.fullmatch(active["token"]):
        return 0
    try:
        with _dir(store.root) as root,_dir(DIR,root) as base,_dir(active["token"],base) as inbox:
            identity=os.fstat(inbox)
            if (identity.st_dev,identity.st_ino)!=(active["device"],active["inode"]):
                return 0
            with os.scandir(inbox) as scan:
                # A bounded generation must contain only published notes and a
                # few staging files; overflow is fail-closed until tidied.
                names=[]
                for item in scan:
                    if len(names)==MAX_SCAN:
                        return 0
                    names.append(item.name)
            with store.db() as db:
                previous={r[0] for r in db.execute("SELECT name FROM archived_research_notes WHERE generation=?",
                                                    (active["token"],))}
            for name in sorted(names):
                if name in previous or not NAME.fullmatch(name):
                    continue
                data=_read_note(inbox,name)
                if data is None:
                    continue
                digest,note,raw=data
                with store.db() as db,store.write(db):
                    anchored_base=os.stat(DIR,dir_fd=root,follow_symlinks=False)
                    open_base=os.fstat(base)
                    if (anchored_base.st_dev,anchored_base.st_ino)!=(open_base.st_dev,open_base.st_ino):
                        return 0
                    attached=os.stat(active["token"],dir_fd=base,follow_symlinks=False)
                    if (attached.st_dev,attached.st_ino)!=(active["device"],active["inode"]):
                        return 0
                    if store._console_paused(db) or not db.execute("""SELECT 1
                         FROM note_inbox_generations g JOIN projects p ON g.project=p.id
                         WHERE g.token=? AND g.retired_ns IS NULL AND p.paused=0 AND p.enabled=1""",
                         (active["token"],)).fetchone():
                        return 0
                    if db.execute("SELECT count(*) FROM archived_research_notes WHERE project=?",
                                  (active["project"],)).fetchone()[0]>=MAX_NOTES:
                        return 0
                    entered=db.execute("""INSERT OR IGNORE INTO archived_research_notes
                        (project,generation,name,digest,received_ns,title,excerpt,bullet_count,document)
                        VALUES(?,?,?,?,?,?,?,?,?)""",
                        (active["project"],active["token"],name,digest,time.time_ns(),
                         note["title"],note["evidence"],note["bullet_count"],raw)).rowcount
                    if entered:
                        store._event(db,active["project"],"research_note_archived",source_sha256=digest)
                        return 1
    except (OSError,sqlite3.Error):
        pass
    return 0


def tick(store):
    with store.db() as db:
        if store._console_paused(db):
            return 0
        active=db.execute("""SELECT g.token,g.project,g.device,g.inode FROM note_inbox_generations g
             JOIN projects p ON p.id=g.project
             WHERE g.retired_ns IS NULL AND p.paused=0 AND p.enabled=1 ORDER BY g.enabled_ns""").fetchall()
    return sum(_collect(store,row) for row in active)
