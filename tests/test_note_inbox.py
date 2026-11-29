from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import note_inbox
from console_core import Store


class NoteInboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s=Store(Path(self.tmp.name)/"state")
        self.s.enable_strict_review_preview()
        self.addCleanup(lambda: self.s.close())
        self.p=self.s.create({"name":"Study","source":"Local research",
                              "fields":[{"label":"Entry","baseline":"2027-01-11T10:00:00Z"}]})
        self.pid=self.p["id"]
        self.s.permissions(self.pid,True)
        self.body=b"# Lightweight study\n\nDiscuss measured effects rather than speculate.\n- Evidence first\n"

    def cli(self, name):
        output=subprocess.check_output([sys.executable,"console_core.py","--root",str(self.s.root),name,self.pid])
        return json.loads(output)

    def wait(self, count):
        until=time.monotonic()+7
        while time.monotonic()<until:
            rows=self.cli("note-list")["forwarded_drafts"]
            if len(rows)==count:
                return rows
            time.sleep(.12)
        self.fail(f"Expected {count} notes, found {len(rows)}")

    @unittest.skipUnless(importlib.util.find_spec("research_library"),"integrated research library not installed")
    def test_actual_unattended_cli_worker_and_restart(self):
        self.assertFalse(self.s.app_ready())
        inbox=Path(self.cli("note-enable")["inbox"])
        note=inbox/"note.md"
        note.write_bytes(self.body)
        self.s.start_worker()
        row=self.wait(1)[0]
        self.assertEqual((row["name"],row["digest"]),("note.md",sha256(self.body).hexdigest()))
        outside=Path(self.tmp.name)/"outside.md"
        outside.write_bytes(self.body.replace(b"Lightweight",b"Outside"))
        (inbox/"symlink.md").symlink_to(outside)
        os.link(outside,inbox/"hardlink.md")
        os.mkfifo(inbox/"fifo.md")
        (inbox/"over.md").write_bytes(b"# Oversize\n"+b"x"*note_inbox.MAX_BYTES)
        (inbox/"bad-utf8.md").write_bytes(b"# Bad\n\n\xff")
        self.s.close()
        self.s=Store(self.s.root,start_worker=True)
        changed=self.body.replace(b"Lightweight",b"After restart")
        note.write_bytes(changed)
        result=self.wait(2)
        time.sleep(1.2)
        self.assertEqual({r["digest"] for r in result},{sha256(self.body).hexdigest(),sha256(changed).hexdigest()})
        self.assertEqual({r["name"] for r in result},{"note.md"})
        self.assertEqual(len(self.cli("note-list")["forwarded_drafts"]),2)
        self.assertEqual(self.cli("note-list")["notes"],[])
        self.assertFalse(self.s.detail(self.pid)["changes"])

    def forwarder(self, calls):
        def enqueue(db,project,origin_key,title,raw):
            self.assertTrue(db.in_transaction)
            self.assertEqual(project,self.pid)
            calls.append((origin_key,title,raw))
            return {"duplicate":False}
        return patch.dict(sys.modules,{"research_library":SimpleNamespace(enqueue_from_inbox=enqueue)})

    def test_same_name_versions_note_and_exact_legacy_export(self):
        inbox=Path(self.cli("note-enable")["inbox"])
        legacy=inbox/"old.md"
        legacy.write_bytes(self.body)
        digest=sha256(self.body).hexdigest()
        with self.s.db() as db,self.s.write(db):
            db.execute("""INSERT INTO archived_research_notes(project,generation,name,digest,received_ns,
                   title,excerpt,bullet_count,document) VALUES(?,?,?,?,?,?,?,?,?)""",
                       (self.pid,inbox.name,legacy.name,digest,time.time_ns(),"Old","Actual",1,self.body))
        content=subprocess.check_output([sys.executable,"console_core.py","--root",str(self.s.root),
                                      "note-export",self.pid,digest])
        self.assertEqual(content,self.body)
        calls=[]
        with self.forwarder(calls):
            self.assertEqual(note_inbox.tick(self.s),0)
            new=inbox/"journal.txt"
            for payload in (b"Review A",b"Review B",b"Review A"):
                new.write_bytes(payload)
                self.assertEqual(note_inbox.tick(self.s),1)
                self.assertEqual(note_inbox.tick(self.s),0)
        self.assertEqual(calls,[("journal.txt","Review A",b"Review A"),
                                ("journal.txt","Review B",b"Review B"),
                                ("journal.txt","Review A",b"Review A")])
        self.assertEqual(len(self.cli("note-list")["forwarded_drafts"]),3)

    def test_file_replacement_between_read_and_commit_is_held(self):
        inbox=Path(self.cli("note-enable")["inbox"])
        path=inbox/"note.md"
        path.write_bytes(self.body)
        original=note_inbox._read_note
        def replace_after_read(*args):
            result=original(*args)
            path.write_bytes(self.body+b"Updated source.\n")
            return result
        calls=[]
        with self.forwarder(calls),patch.object(note_inbox,"_read_note",side_effect=replace_after_read):
            self.assertEqual(note_inbox.tick(self.s),0)
        self.assertEqual(calls,[])

    def test_stop_retires_inbox_and_race_never_backfills(self):
        inbox=Path(self.cli("note-enable")["inbox"])
        (inbox/"note.md").write_bytes(self.body)
        original=note_inbox._read_note
        def stop_during_read(*args):
            result=original(*args)
            self.s.stop_all()
            return result
        with patch.object(note_inbox,"_read_note",side_effect=stop_during_read):
            self.assertEqual(note_inbox.tick(self.s),0)
        self.assertFalse(self.cli("note-list")["enabled"])
        self.s.recover_all()
        self.s.recover(self.pid)
        self.s.permissions(self.pid,True)
        fresh=Path(self.cli("note-enable")["inbox"])
        self.assertNotEqual(fresh,inbox)
        self.assertEqual(note_inbox.tick(self.s),0)
        (fresh/"new.md").write_bytes(self.body)
        with self.forwarder([]):
            self.assertEqual(note_inbox.tick(self.s),1)
        self.s.stop(self.pid)
        self.assertFalse(self.cli("note-list")["enabled"])
        self.assertEqual(len(self.cli("note-list")["forwarded_drafts"]),1)

    def test_project_permission_revocation_retires_inbox(self):
        inbox=Path(self.cli("note-enable")["inbox"])
        self.s.permissions(self.pid,False)
        self.assertFalse(self.cli("note-list")["enabled"])
        self.assertRaises(RuntimeError,note_inbox.enable,self.s,self.pid)
        (inbox/"not-replayed.md").write_bytes(self.body)
        self.s.permissions(self.pid,True)
        other=Path(self.cli("note-enable")["inbox"])
        self.assertNotEqual(other,inbox)
        self.assertEqual(note_inbox.tick(self.s),0)

    def test_replacement_directory_does_not_become_authorized(self):
        inbox=Path(self.cli("note-enable")["inbox"])
        moved=inbox.with_name("old")
        inbox.rename(moved)
        inbox.mkdir(mode=0o700)
        (inbox/"note.md").write_bytes(self.body)
        self.assertEqual(note_inbox.tick(self.s),0)


if __name__=="__main__":
    unittest.main()
