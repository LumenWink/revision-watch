"""Defensive review holds and independently verifiable source evidence."""

from hashlib import sha256
import os
import secrets
import time
from pathlib import Path
import tempfile
import unittest

from console_core import Store
from approval_fixture import register
from finality import wrap
from semantic_review import classify, source_reference

BINARY = os.getenv("REVISION_BINARY")
MODEL = os.getenv("REVISION_MODEL")
OLD = "2027-01-10T15:00:00Z"
NEW = "2027-01-14T15:00:00Z"
LINE = f"Marchmont Residency submission deadline moved from {OLD} to {NEW}."


class SemanticBoundary(unittest.TestCase):
    def test_verified_line_digest_and_line_break(self):
        content = "First line\r\n  Second line  \r\n"
        ref = source_reference(content, 2)
        self.assertEqual(ref["candidate_source_line"], 2)
        self.assertEqual(ref["candidate_source_sha256"], sha256(b"  Second line  ").hexdigest())
        with self.assertRaises(ValueError):
            source_reference(content, 3)

    def test_context_bound_does_not_launch_or_truncate(self):
        launches = []
        verdict, status = classify(None, None, "Ordinary paragraph.\n"*300,
                                   lambda:False, launches.append)
        self.assertEqual((verdict,status,launches),("semantic_context_too_large",None,[]))

    def create(self, directory, *runner):
        store = Store(directory, *runner)
        project = store.create({"name":"Local acceptance", "source":"Synthetic Secretariat",
                                "mode":"strict", "fields":[{"label":"Marchmont Residency",
                                "field":"submission deadline", "baseline":OLD}]})
        self.finality_key=secrets.token_bytes(32)
        store.enroll_finality(project["id"],self.finality_key)
        register(store,project["id"],project["fields"][0]["id"],OLD,NEW)
        store.permissions(project["id"], True)
        return store, project["id"], project["fields"][0]["id"]

    def publish(self, store, pid, fid, text):
        now=int(time.time())
        claims=dict(project=pid,field=fid,body_sha256=sha256(text.encode()).hexdigest(),
                    old=OLD.replace("Z","+00:00"),new=NEW.replace("Z","+00:00"),
                    operative=True,revision=1,effective_at=now-1,expires_at=now+300,advance_nonce=None)
        return store.ingest(pid,fid,wrap(self.finality_key,claims,store.make_envelope(pid,fid,text)))

    def test_extra_timestamp_on_the_same_line_fails_before_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, pid, fid = self.create(tmp)
            text = "A ratified update.\n"+LINE+" Calendar transcription also lists 2027-01-15T15:00:00Z."
            rec = self.publish(store,pid,fid,text)
            store._run(store._claim())
            detail = store.detail(pid)
            self.assertEqual(detail["pending"][0]["reason"],"ambiguous_date_pair")
            self.assertFalse(detail["changes"])
            self.assertFalse(any(e["run"]==rec["run"] and e["step"]=="model_started" for e in detail["events"]))

    @unittest.skipUnless(BINARY and MODEL,"pinned local model not configured")
    def test_civil_dates_use_original_line_not_normalized_model_representation(self):
        line = ("Marchmont Residency submission deadline moved from January 10, 2027 at 3:00 PM UTC "
                "to January 14, 2027 at 3:00 PM UTC.")
        raw = ("Official decision from the Secretariat: the residency has extended the application period. "
               "This signed amendment is now in effect.\n"+line+"\n"
               "The welcome briefing takes place on 2027-02-05T12:00:00Z.")
        with tempfile.TemporaryDirectory() as tmp:
            store,pid,fid = self.create(tmp,Path(BINARY),Path(MODEL))
            rec=self.publish(store,pid,fid,raw)
            store._run(store._claim())
            d=store.detail(pid)
            change=next(r for r in d["changes"] if r["run"]==rec["run"])
            model=next(e for e in d["events"] if e["step"]=="model_result")
            self.assertEqual(change["evidence"],line)
            self.assertEqual(change["sha256"],sha256(raw.encode()).hexdigest())
            self.assertEqual(change["current"],"2027-01-14T15:00:00+00:00")
            self.assertEqual(model["candidate_source_sha256"],sha256(line.encode()).hexdigest())
            self.assertEqual(model["semantic_prompt"],"operative-notice-v1")


if __name__=="__main__":
    unittest.main()
