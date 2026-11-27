import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

AGENT=Path(__file__).resolve().parents[1]/"agent.py"

class Archive(unittest.TestCase):
    def test_review_is_read_only_filing_is_explicit_and_pause_revokes_filing(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            p=root/"unfamiliar.md"
            original="# Recall notes\n\nRetrieval with spaced tests improves later recall.\n\n- First subject\n"
            p.write_text(original)
            command=[sys.executable,str(AGENT),"--workspace",str(root/"state")]
            def run(*args):
                return subprocess.check_output(command+list(args),text=True,timeout=5)
            run("init")
            self.assertTrue(json.loads(run("inspect",str(p)))["findings"] == [])
            self.assertFalse(run("notes"))
            self.assertEqual(json.loads(run("file-note",str(p)))["step"],"study_note_filed")
            self.assertEqual(json.loads(run("file-note",str(p)))["step"],"note_already_filed")
            self.assertEqual(json.loads(run("notes"))["summary"],"Retrieval with spaced tests improves later recall.")
            self.assertEqual(p.read_text(),original)
            run("emergency-stop")
            p.write_text(original.replace("Recall","New"))
            self.assertEqual(json.loads(run("file-note",str(p)))["step"],"write_denied")
            self.assertEqual(json.loads(run("notes"))["title"],"Recall notes")
