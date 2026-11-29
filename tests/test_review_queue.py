"""Pending review pagination and append-only human acknowledgement."""

from pathlib import Path
import sqlite3
import tempfile
import unittest

from console_core import Store


class ReviewQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "state")
        self.project = self.store.load_example()["id"]

    def test_exact_capacity_hidden_rows_search_and_review_closure(self):
        run_by_index = []
        for index in range(500):
            r = self.store.submit(self.project, f"Unverified local example {index:03d}.")
            run_by_index.append(r["run"])
        oldest = run_by_index[0]
        self.assertEqual(len(self.store.detail(self.project)["pending"]), 120)
        self.assertEqual(self.store.detail(self.project)["review_count"], 500)
        self.assertNotIn(oldest, {r["run"] for r in self.store.detail(self.project)["pending"]})
        with self.assertRaisesRegex(RuntimeError, "500 active-notice limit"):
            self.store.submit(self.project, "Another unverified notice.")
        all_pages = [
            item["run"]
            for offset in range(0, 500, 100)
            for item in self.store.review_queue(self.project, offset=offset, limit=100)["items"]
        ]
        self.assertEqual(all_pages, list(reversed(run_by_index)))
        self.assertEqual(self.store.review_queue(self.project, query=oldest.upper()[:14])["items"][0]["run"], oldest)
        self.assertEqual(self.store.review_queue(self.project, query="Local example 000")["total"], 0)
        before = self.store.detail(self.project)["project"]
        note = "Reference compared with the operator's schedule."
        evidence = "Supplemental evidence was reviewed manually; this is not authority."
        receipt = self.store.resolve_review(self.project, oldest, "recorded", note, evidence)
        self.assertEqual(receipt["review_status"], "recorded")
        self.assertEqual(receipt, self.store.resolve_review(self.project, oldest, "recorded", note, evidence))
        self.assertEqual(self.store.review_queue(self.project)["active_count"], 499)
        archived = self.store.review_queue(self.project, status="resolved")["items"][0]
        self.assertEqual((archived["run"], archived["note"], archived["supplemental_evidence"]),
                         (oldest, note, evidence))
        self.assertEqual(archived["state"], "held")
        self.assertEqual(archived["evidence"], "Unverified local example 000.")
        self.assertEqual(archived["input_kind"], "browser")
        self.assertEqual(self.store.detail(self.project)["project"], before)
        self.assertEqual(self.store.detail(self.project)["changes"], [])
        follow = self.store.submit(self.project, "After closure: no authority was gained.")
        self.assertEqual(follow["state"], "held")
        self.assertEqual(self.store.review_queue(self.project, status="all")["total"], 501)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0], 501)
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE step='review_closed'").fetchone()[0], 1)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE review_resolutions SET note='edited' WHERE run=?", (oldest,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM review_resolutions WHERE run=?", (oldest,))

    def test_verified_dedupe_preserved_and_recovery_never_requeues(self):
        initial = self.store.sample(self.project)
        with self.assertRaises(RuntimeError):
            self.store.resolve_review(self.project, initial["run"], "recorded")
        for n in range(499):
            self.store.submit(self.project, f"Not a verified notice {n}.")
        self.assertEqual(self.store.sample(self.project)["reason"], "duplicate_ignored")
        self.assertEqual(self.store.review_queue(self.project)["active_count"], 500)
        self.assertEqual(self.store.review_queue(self.project)["review_count"], 499)
        self.store.stop(self.project)
        self.store.recover(self.project)
        self.store.permissions(self.project, True)
        closed = self.store.resolve_review(self.project, initial["run"], "dismissed")
        self.assertEqual(closed["review_status"], "dismissed")
        retry = self.store.sample(self.project)
        self.assertEqual((retry["reason"], retry["run"], retry["state"]),
                         ("duplicate_ignored", initial["run"], "quarantined"))
        self.assertEqual(self.store.detail(self.project)["queue_count"], 0)

    def test_outcomes_project_isolation_controls_and_bounded_plain_metadata(self):
        first = self.store.submit(self.project, "<b>Unverified text</b>" + "x"*700)
        run = first["run"]
        other = self.store.create({"name":"Other","source":"Separate issuer","mode":"strict",
                                   "fields":[{"label":"Other scope","baseline":"2026-12-08T09:00:00Z"}]})
        with self.assertRaises(KeyError):
            self.store.resolve_review(other["id"], run, "recorded")
        self.assertEqual(self.store.review_queue(other["id"], query=run)["total"], 0)
        for val in ("approved", "requeue", "verified"):
            with self.assertRaises(ValueError):
                self.store.resolve_review(self.project, run, val)
        for bad in ({"limit":101},{"offset":-1},{"offset":True},{"status":"anything"},{"query":"é"*51}):
            with self.assertRaises(ValueError):
                self.store.review_queue(self.project, **bad)
        with self.assertRaises(ValueError):
            self.store.resolve_review(self.project, run, "recorded", "<" * 701)
        with self.assertRaises(ValueError):
            self.store.resolve_review(self.project, run, "recorded", "", "😀"*501)
        item = self.store.review_queue(self.project)["items"][0]
        self.assertTrue(item["evidence_truncated"])
        self.assertEqual(len(item["evidence"]), 600)
        self.assertTrue(item["evidence"].startswith("<b>")) # caller displays as text, never markup
        self.store.stop_all()
        with self.assertRaises(RuntimeError):
            self.store.resolve_review(self.project, run, "recorded")
        self.store.recover_all()
        self.store.resolve_review(self.project, run, "recorded", note="Text, not approval")
        with self.assertRaises(RuntimeError):
            self.store.resolve_review(self.project, run, "dismissed")
