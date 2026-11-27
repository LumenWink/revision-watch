"""Offline process integration with the pinned local CPU model, no API."""
import json
import os
from pathlib import Path
import selectors
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
VALID = (ROOT / "demo/official-notice.txt").read_text()
BINARY = os.getenv("REVISION_BINARY")
MODEL = os.getenv("REVISION_MODEL")

@unittest.skipUnless(BINARY and MODEL, "set REVISION_BINARY and REVISION_MODEL")
class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.command = [sys.executable, str(ROOT / "agent.py"), "--workspace", str(self.root)]
        self.tools = ["--binary", str(Path(BINARY).resolve()), "--model", str(Path(MODEL).resolve())]
        subprocess.run(self.command + ["init"], check=True)

    def deliver(self, content, name="event"):
        folder = self.root / "inbox"
        scratch = folder / (name + ".tmp")
        scratch.write_text(content)
        scratch.rename(folder / (name + ".notice.txt"))

    def call(self, *args):
        return json.loads(subprocess.check_output(self.command + list(args), text=True, timeout=8))

    def watch(self, idle="0"):
        proc = subprocess.Popen(self.command + ["watch", "--idle-seconds", idle] + self.tools,
                                stdout=subprocess.PIPE, bufsize=0)
        def cleanup():
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
            proc.stdout.close()
        self.addCleanup(cleanup)
        return proc

    def wait_step(self, proc, step):
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ)
            end = time.monotonic() + 6
            while time.monotonic() < end and sel.select(max(0, end-time.monotonic())):
                line = proc.stdout.readline()
                if not line:
                    break
                event = json.loads(line)
                if event["step"] == step:
                    return event
        self.fail("No live step: " + step)

    def rows(self, query, *args):
        with sqlite3.connect(self.root / "registry.sqlite3") as db:
            return db.execute(query, args).fetchall()

    def test_new_event_owns_one_field_and_replay_does_not_revise(self):
        baseline = self.call("status")
        p = self.watch("1")
        self.wait_step(p, "watch_ready")
        original = (VALID.replace("17:00:00+08:00 to", "09:00:00Z to") +
                    "Fellowship Round A registration deadline moved from 2026-12-05T09:00:00Z to 2026-12-20T09:00:00Z.\n")
        self.deliver(original)
        committed = self.wait_step(p, "committed")
        status = self.call("status")
        self.assertEqual(status.pop("fellowship-round-a"), [2,"2026-12-10T09:00:00+00:00"])
        baseline.pop("fellowship-round-a")
        self.assertEqual(status, baseline)
        self.assertEqual(self.rows("SELECT document FROM source_evidence WHERE digest=?",
                                   committed["source_sha256"]), [(original,)])
        self.assertEqual(self.call("stop", committed["run"])["terminal"], "committed")
        self.deliver(original, "replay")
        p.wait(timeout=5)
        again = self.watch("0.4")
        again.wait(timeout=5)
        self.assertEqual(self.rows("SELECT count(*) FROM intake"), [(1,)])
        self.assertEqual(self.rows("SELECT count(*) FROM revision"), [(5,)])

    def test_one_stop_kills_alive_model_and_latches_across_restart(self):
        p = self.watch()
        self.wait_step(p, "watch_ready")
        baseline = self.call("status")
        self.deliver(VALID)
        # Use the child PID reported by the real model invocation, never a stub.
        event = self.wait_step(p, "model_started")
        os.kill(event["pid"], 0)
        self.deliver(VALID.replace("12-10T", "12-11T"), "already-in-queue")
        stopped = self.call("emergency-stop")
        self.assertEqual(stopped["step"], "stop_accepted")
        self.assertEqual(stopped["run"], event["run"])
        cancelled = self.wait_step(p, "cancelled")
        self.assertEqual(cancelled["accepted_ns"], stopped["monotonic_ns"])
        self.assertTrue(cancelled["verified_worker_exit"])
        self.assertEqual(cancelled["worker_exit_code"], -9)
        try:
            os.killpg(event["pid"], 0)
        except ProcessLookupError:
            pass
        else:
            self.fail("model process group still exists")
        p.wait(timeout=5)
        self.assertEqual(self.call("status"), baseline)
        self.assertTrue((self.root / "inbox/already-in-queue.notice.txt").is_file())
        self.deliver(VALID.replace("12-10T", "12-12T"), "after-stop")
        fresh = self.watch("0.4")
        self.wait_step(fresh, "watch_paused")
        fresh.wait(timeout=5)
        self.assertEqual(self.call("status"), baseline)
        self.assertEqual(self.rows("SELECT count(*) FROM intake"), [(1,)])
        self.assertEqual(self.call("stop", event["run"])["terminal"], "cancelled")

    def test_model_holds_historical_text_while_policy_accepts_candidate(self):
        p = self.watch("1")
        self.wait_step(p, "watch_ready")
        baseline = self.call("status")
        text = ("ARCHIVE — quoted below solely as an example from a canceled draft. The date is unchanged.\n"
                + VALID.splitlines()[1])
        self.deliver(text)
        policy = self.wait_step(p, "policy")
        self.assertEqual(policy["reason"], "eligible_for_semantic_review")
        result = self.wait_step(p, "model_result")
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual(self.wait_step(p, "hold")["reason"], "HOLD")
        p.wait(timeout=5)
        self.assertEqual(self.call("status"), baseline)

    def test_nonfinal_cases_fail_closed_without_model_and_trace_binds_evidence(self):
        p = self.watch("1")
        self.wait_step(p, "watch_ready")
        baseline = self.call("status")
        for context in ("The change is still awaiting approval from the organizers.",
                        "Would take effect only if the committee approves its proposal.",
                        "The notice below has been withdrawn."):
            self.deliver(context + "\n" + VALID)
            event = self.wait_step(p, "hold")
            self.assertEqual(event["reason"], "conditional_or_withdrawn_notice")
            stream = subprocess.check_output(self.command + ["trace", event["run"]], text=True)
            trace = [json.loads(row) for row in stream.splitlines()]
            self.assertEqual([row["step"] for row in trace], ["started", "policy", "hold", "stored_evidence"])
            self.assertTrue(trace[-1]["digest_matches"])
        p.wait(timeout=5)
        self.assertEqual(self.call("status"), baseline)

    def test_workspace_emergency_stop_closes_idle_admission(self):
        p = self.watch()
        self.wait_step(p, "watch_ready")
        baseline = self.call("status")
        self.assertEqual(self.call("emergency-stop")["step"], "stop_accepted_idle")
        self.wait_step(p, "watch_paused")
        p.wait(timeout=5)
        self.deliver(VALID, "still-pending")
        restarted = self.watch()
        self.wait_step(restarted, "watch_paused")
        restarted.wait(timeout=5)
        self.assertEqual(self.call("status"), baseline)
        self.assertEqual(self.rows("SELECT count(*) FROM intake"), [(0,)])
        self.assertEqual(self.call("emergency-stop")["step"], "already_paused")

    def test_held_out_official_extension_changes_only_submission(self):
        doc = ("The committee's published decision takes effect today.\n"
            "For Fellowship Round A the submission deadline was 2026-12-05T09:00:00Z now "
            "2026-12-13T19:30:00+05:30.\nAll other arrangements remain as published.\n")
        p = self.watch("1")
        self.wait_step(p, "watch_ready")
        baseline = self.call("status")
        self.deliver(doc, "committee-supplement")
        self.wait_step(p, "committed")
        baseline["fellowship-round-a"] = [2,"2026-12-13T14:00:00+00:00"]
        self.assertEqual(self.call("status"), baseline)
        p.wait(timeout=5)
