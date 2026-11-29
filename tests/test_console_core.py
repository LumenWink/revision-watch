"""Real local console repository and model-driven worker checks."""

from concurrent.futures import ThreadPoolExecutor
import os
import secrets
from hashlib import sha256
from pathlib import Path
import tempfile
import time
import unittest

from console_core import Store
from approval_fixture import register
from finality import wrap
from policy import timestamp
from source_trust import ISSUED_REVISION, seal


BIN = os.getenv("REVISION_BINARY")
MODEL = os.getenv("REVISION_MODEL")


class ConsoleOptionalExampleTests(unittest.TestCase):
    def test_fresh_store_is_empty_and_operator_action_is_transactional(self):
        with tempfile.TemporaryDirectory() as work:
            store = Store(work)
            self.assertEqual(store.list_projects(), [])
            self.assertEqual(list(store.secrets.iterdir()), [])
            with ThreadPoolExecutor(max_workers=4) as actors:
                result = list(actors.map(lambda _: store.load_example(), range(8)))
            self.assertEqual(len({item["id"] for item in result}), 1)
            self.assertEqual(len(store.list_projects()), 1)
            self.assertEqual(len(list(store.secrets.iterdir())), 1)
            self.assertTrue(result[0]["built_in"])
            self.assertEqual(result[0]["mode"], "sandbox")
            self.assertTrue(result[0]["enabled"])

    def test_example_unsigned_and_issued_bodies_match_but_authority_does_not(self):
        with tempfile.TemporaryDirectory() as work:
            store = Store(work)
            p = store.load_example()
            unsigned = store.sample(p["id"], "unsigned")
            signed = store.sample(p["id"], "issued")
            self.assertEqual(unsigned["sha256"], signed["sha256"])
            self.assertEqual((unsigned["state"], unsigned["reason"]),
                             ("held", "source_authentication_required"))
            self.assertEqual((signed["state"], signed["reason"]),
                             ("queued", "publisher_mac_verified"))

    def test_global_latch_blocks_fresh_example_and_reload_never_clears_stop(self):
        with tempfile.TemporaryDirectory() as work:
            store = Store(work)
            store.stop_all()
            self.assertRaises(RuntimeError, store.load_example)
            self.assertEqual(store.list_projects(), [])
            store.recover_all()
            p = store.load_example()
            store.update(p["id"], {"name":"Renamed local example"})
            store.permissions(p["id"], False, p["fields"][0]["id"])
            store.stop_all()
            restarted = Store(work)
            self.assertEqual(len(restarted.list_projects()), 1)
            unchanged = restarted.load_example()
            self.assertEqual(unchanged["id"], p["id"])
            self.assertEqual(unchanged["name"], "Renamed local example")
            self.assertTrue(unchanged["paused"])
            self.assertFalse(unchanged["enabled"])
            self.assertFalse(unchanged["fields"][0]["enabled"])
            self.assertTrue(restarted.console_state()["paused"])


class ConsoleStateTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.store = Store(self.work.name)
        self.demo = self.store.load_example()

    def test_scoped_project_creation_access_and_browser_holds(self):
        config = {
            "name": "Review projects", "source": "Operator enrolled publisher", "mode": "strict",
            "fields": [{"label":"Journal Annual","field":"registration deadline",
                        "baseline":"2026-12-05T10:00:00+01:00"}]}
        p = self.store.create(config)
        f = p["fields"][0]
        self.assertFalse(p["enabled"])
        self.assertEqual(f["current"], "2026-12-05T09:00:00+00:00")
        self.assertNotIn("key", p)
        self.assertRaises(KeyError, self.store.permissions, p["id"], True, self.demo["fields"][0]["id"])
        self.assertRaises(ValueError, self.store.sample, p["id"])
        self.assertRaises(ValueError, self.store.update, p["id"], {"source":"a replacement"})
        self.assertEqual(self.store.update(p["id"], {"name":"Fresh title"})["name"], "Fresh title")
        self.store.permissions(p["id"], True)
        record = self.store.submit(p["id"], "Journal Annual registration deadline moved from "
                                   "2026-12-05T09:00:00Z to 2026-12-10T09:00:00Z.", f["id"])
        self.assertEqual(record["reason"], "source_authentication_required")
        self.assertEqual(self.store.detail(p["id"])["changes"], [])
        self.assertEqual(self.store.detail(p["id"])["pending"][0]["run"], record["run"])

    def test_envelope_bound_to_one_field_and_project(self):
        demo = self.demo
        p, a, b = demo["id"], *(f["id"] for f in demo["fields"])
        other = self.store.create({"name":"Other","source":"Second issuer","mode":"strict",
                                   "fields":[{"label":"Other panel","baseline":"2026-12-07T09:00:00Z"}]})
        key = self.store._key(p)
        with self.store.db() as db:
            record, field = self.store._project_row(db,p), self.store._select_field(db,p,a)
            binding = self.store._source_binding(record,field)
        blob = seal(key,binding,b"Publisher evidence.",valid_until=int(time.time())+30,purpose=ISSUED_REVISION)
        for project, field_id in ((p,b), (other["id"],other["fields"][0]["id"])):
            self.assertEqual(self.store.ingest(project,field_id,blob)["reason"], "source_signature_invalid")
            self.assertEqual(self.store.detail(project)["queue_count"], 0)

    def test_stop_and_recovery_quarantine_work_without_mutating_sibling_project(self):
        p = self.demo["id"]
        a,b = (f["id"] for f in self.demo["fields"])
        first = self.store.sample(p, field_id=a)
        self.store.permissions(p, False, a)
        self.store.permissions(p, True, a)
        second = self.store.sample(p, field_id=b)
        self.assertEqual(self.store.detail(p)["queue_count"], 1)
        self.store.stop(p)
        self.assertEqual(self.store.detail(p)["queue_count"], 0)
        self.assertTrue(self.store.detail(p)["project"]["paused"])
        self.assertEqual(self.store.sample(p, field_id=b)["reason"],"project_stopped")
        self.assertFalse(self.store.recover(p)["enabled"])
        rows = {row["run"]:row for row in self.store.detail(p)["pending"]}
        self.assertEqual(rows[first["run"]]["state"],"quarantined")
        self.assertEqual(rows[second["run"]]["state"],"quarantined")


@unittest.skipUnless(BIN and MODEL, "set REVISION_BINARY and REVISION_MODEL")
class ConsoleModelTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.store = Store(self.work.name, BIN, MODEL, start_worker=True)
        self.addCleanup(self.store.close)
        self.demo = self.store.load_example()

    def expect(self, project, run, states, timeout=15):
        end = time.monotonic() + timeout
        seen = None
        while time.monotonic() < end:
            detail = self.store.detail(project)
            for row in detail["changes"] + detail["pending"]:
                if row["run"] == run:
                    seen = row["state"]
                    if seen in states:
                        return row
            time.sleep(0.022)
        self.fail(f"{run} remained {seen}; expected {states}")

    def test_real_signed_processing_scope_and_natural_date(self):
        demo = self.demo["id"]
        fields = self.demo["fields"]
        h = self.store.sample(demo,"rehearsal",fields[0]["id"])
        held = self.expect(demo,h["run"],{"held"})
        self.assertEqual(held["reason"],"nonoperative_notice_context")
        self.assertFalse(any(e["step"]=="model_started" and e["run"]==h["run"]
                             for e in self.store.detail(demo)["events"]))
        p = self.store.create({"name":"An independent conference","source":"Local publisher",
                              "mode":"strict","fields":[{"label":"Illustration Award",
                                "field":"registration deadline","baseline":"2026-12-05T09:00:00Z"},
                                {"label":"Illustration Award","field":"submission deadline",
                                 "baseline":"2026-12-06T09:00:00Z"}]})
        key=secrets.token_bytes(32)
        self.store.enroll_finality(p["id"],key)
        self.store.permissions(p["id"],True)
        def signed(field, raw, old, new):
            register(self.store,p["id"],field,old,new)
            now=int(time.time())
            statement=dict(project=p["id"],field=field,body_sha256=sha256(raw.encode()).hexdigest(),
                           old=timestamp(old).isoformat(),new=timestamp(new).isoformat(),revision=1,
                           operative=True,effective_at=now-1,expires_at=now+180,advance_nonce=None)
            return self.store.ingest(p["id"],field,wrap(key,statement,self.store.make_envelope(p["id"],field,raw)))
        f = p["fields"][0]["id"]
        body = ("The official committee unanimously approved and issued the final deadline amendment.\n"
                "Illustration Award registration deadline moved from December 5, 2026 at 09:00 UTC "
                "to December 12, 2026 at 10:00 UTC.\n")
        job = signed(f,body,"2026-12-05T09:00:00Z","2026-12-12T10:00:00Z")
        applied = self.expect(p["id"],job["run"],{"held","committed"})
        self.assertEqual(applied["state"],"committed",applied)
        self.assertEqual(applied["current"],"2026-12-12T10:00:00+00:00")
        self.assertIn("December 5, 2026",applied["evidence"])
        self.assertEqual(applied["sha256"],sha256(body.encode()).hexdigest())
        self.assertEqual(self.store.detail(demo)["changes"], [])
        sibling = p["fields"][1]
        self.assertEqual(self.store.detail(p["id"])["project"]["fields"][1]["current"], sibling["baseline"])
        old, new = "2026-12-06T09:00:00Z", "2026-12-14T11:30:00Z"
        notice = ("The selection committee has published the final extension.\n"
                  f"Illustration Award submission deadline moved from {old} to {new}.")
        second = signed(sibling["id"],notice,old,new)
        changed = self.expect(p["id"],second["run"],{"held","committed"})
        self.assertEqual(changed["state"],"committed",changed)
        self.assertEqual(self.store.detail(p["id"])["project"]["fields"][0]["current"],applied["current"])

    def test_real_inflight_project_stop_does_not_pause_other_project(self):
        demo = self.demo["id"]
        f = self.demo["fields"][0]["id"]
        other = self.store.create({"name":"Other sandbox","source":"Synthetic second issuer","mode":"sandbox",
                                   "fields":[{"label":"Other panel","baseline":"2026-12-07T09:00:00Z"}]})
        self.store.permissions(other["id"],True)
        job = self.store.sample(demo,"issued",f)
        end = time.monotonic()+8
        while time.monotonic()<end:
            detail = self.store.detail(demo)
            if any(e["step"]=="model_started" and e["run"]==job["run"] for e in detail["events"]):
                break
            time.sleep(.01)
        else:
            self.fail("Model was not observed running")
        self.store.stop(demo)
        cancelled = self.expect(demo,job["run"],{"cancelled"})
        self.assertEqual(cancelled["reason"],"project_stopped")
        detail = self.store.detail(demo)
        self.assertEqual(detail["changes"],[])
        self.assertTrue(any(e.get("verified_worker_exit") for e in detail["events"]
                            if e["run"]==job["run"]))
        self.store.close()
        self.store = Store(self.work.name, BIN, MODEL, start_worker=True)
        self.addCleanup(self.store.close)
        self.assertTrue(self.store.detail(demo)["project"]["paused"])
        self.assertFalse(self.store.recover(demo)["enabled"])
        self.assertEqual(self.store.detail(demo)["queue_count"],0)
        oj = self.store.sample(other["id"])
        self.assertEqual(self.expect(other["id"],oj["run"],{"committed","held"})["state"],"committed")

    def test_one_console_stop_cancels_live_worker_and_quarantines_all_projects(self):
        demo = self.demo["id"]
        other = self.store.create({"name":"Another sandbox","source":"Second test issuer","mode":"sandbox",
                                   "fields":[{"label":"Other panel","baseline":"2026-12-07T09:00:00Z"}]})
        self.store.permissions(other["id"],True)
        running = self.store.sample(demo)
        deadline = time.monotonic()+8
        while time.monotonic()<deadline:
            if any(e["step"]=="model_started" and e["run"]==running["run"]
                   for e in self.store.detail(demo)["events"]):
                break
            time.sleep(.01)
        else:
            self.fail("Model was not observed running")
        waiting = self.store.sample(other["id"])
        self.assertTrue(self.store.stop_all()["paused"])
        self.assertEqual(self.expect(demo,running["run"],{"cancelled"})["reason"],"console_stopped")
        self.assertEqual(self.expect(other["id"],waiting["run"],{"quarantined"})["reason"],"console_stopped")
        self.assertTrue(any(e.get("verified_worker_exit") for e in self.store.detail(demo)["events"]
                            if e["run"]==running["run"]))
        self.assertFalse(self.store.console_state()["busy"])
        self.assertRaises(RuntimeError, self.store.recover, demo)
        self.assertRaises(RuntimeError, self.store.permissions, demo, True)
        self.assertRaises(RuntimeError, self.store.sample, other["id"])
        self.assertRaises(RuntimeError, self.store.submit, other["id"], "A local unverified note.")
        self.store.close()
        self.store = Store(self.work.name, BIN, MODEL, start_worker=True)
        self.addCleanup(self.store.close)
        self.assertTrue(self.store.console_state()["paused"])
        self.assertFalse(self.store.recover_all()["paused"])
        for pid in (demo,other["id"]):
            detail = self.store.detail(pid)
            self.assertTrue(detail["project"]["paused"])
            self.assertFalse(detail["project"]["enabled"])
            self.assertEqual(detail["queue_count"],0)
            self.assertEqual(detail["changes"],[])
        self.assertFalse(self.store.recover(demo)["enabled"])
        self.assertTrue(self.store.detail(other["id"])["project"]["paused"])
