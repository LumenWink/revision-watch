from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import note_inbox
from console_core import Store


class NoteInboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s=Store(Path(self.tmp.name)/"state")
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
            rows=self.cli("note-list")["notes"]
            if len(rows)==count:
                return rows
            time.sleep(.12)
        self.fail(f"Expected {count} notes, found {len(rows)}")

    def test_actual_unattended_cli_worker_and_restart(self):
        self.assertFalse(self.s.app_ready())  # no model needed for bounded plaintext evidence
        inbox=Path(self.cli("note-enable")["inbox"])
        (inbox/"note.md").write_bytes(self.body)
        self.s.start_worker()
        row=self.wait(1)[0]
        self.assertEqual((row["title"],row["digest"],row["bullet_count"]),
                         ("Lightweight study",sha256(self.body).hexdigest(),1))
        original=subprocess.check_output([sys.executable,"console_core.py","--root",str(self.s.root),
                                      "note-export",self.pid,row["digest"]])
        self.assertEqual(original,self.body)
        (inbox/"duplicate.md").write_bytes(self.body)
        outside=self.s.root/"outside.md"
        outside.write_bytes(self.body.replace(b"Lightweight",b"Outside"))
        (inbox/"symlink.md").symlink_to(outside)
        os.link(outside,inbox/"hardlink.md")
        os.mkfifo(inbox/"fifo.md")
        (inbox/"over.md").write_bytes(b"# Oversize\n"+b"x"*note_inbox.MAX_BYTES)
        (inbox/"bad-utf8.md").write_bytes(b"# Bad\n\n\xff")
        self.s.close()
        self.s=Store(self.s.root,start_worker=True)
        (inbox/"restart.md").write_bytes(self.body.replace(b"Lightweight",b"After restart"))
        result=self.wait(2)
        time.sleep(1.2)
        self.assertEqual({r["title"] for r in result},{"Lightweight study","After restart study"})
        self.assertEqual(len(self.cli("note-list")["notes"]),2)
        self.assertFalse(self.s.detail(self.pid)["changes"])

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
        self.assertEqual(note_inbox.tick(self.s),1)
        self.s.stop(self.pid)
        self.assertFalse(self.cli("note-list")["enabled"])
        self.assertEqual(len(self.cli("note-list")["notes"]),1)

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
