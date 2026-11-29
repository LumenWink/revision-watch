"""Field-local grant, signed reissue, one-use authority and real model verification."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
import secrets
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from console_core import Store
from approval_fixture import register
from finality import wrap
from policy import MOVE, timestamp

BIN = os.getenv("REVISION_BINARY")
MODEL = os.getenv("REVISION_MODEL")


def instants():
    day = (datetime.now(timezone.utc) + timedelta(days=12)).replace(hour=12,minute=0,second=0,microsecond=0)
    return tuple((day+timedelta(days=delta)).isoformat() for delta in (0,-2,-3,-9,2))


class _AdvancementFixture(unittest.TestCase):
    start_worker = False

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / "state", BIN, MODEL, start_worker=self.start_worker)
        self.addCleanup(self.store.close)
        self.old,self.early,self.earlier,self.too_early,self.later = instants()
        p = self.store.create({
            "name":"Calendar Observatory","source":"Controlled committee",
            "mode":"strict","fields":[
                {"label":"Budget Review","field":"meeting time","baseline":self.old},
                {"label":"Quarterly Work","field":"milestone time","baseline":self.old},
            ]})
        self.p = p["id"]
        self.a, self.b = (f["id"] for f in p["fields"])
        self.finality_key=secrets.token_bytes(32)
        self.store.enroll_finality(self.p,self.finality_key)

    def _signed(self, project, field, body):
        source=self.store.make_envelope(project,field,body)
        with self.store.db() as db:
            f=self.store._select_field(db,project,field)
        pair=MOVE.search(body)
        old,new=(tuple(timestamp(v).isoformat() for v in pair.groups())
                 if pair else (f["current"], self.later))
        now=int(time.time())
        with self.store.db() as db:
            approvals=db.execute("SELECT id,new FROM approval_evidence WHERE field=? AND old=? AND expires>? AND revoked IS NULL",
                                 (field,old,now)).fetchall()
        for existing in approvals:
            if existing["new"]!=new:
                self.store.revoke_approval(project,existing["id"])
        if not any(existing["new"]==new for existing in approvals):
            register(self.store,project,field,old,new,now=now,reference=f"minutes/{field}/{new.replace('+','-')}/{sha256(body.encode()).hexdigest()[:10]}")
        return wrap(self.finality_key,dict(
            project=project,field=field,body_sha256=sha256(body.encode()).hexdigest(),old=old,new=new,
            revision=f["revision"],operative=True,effective_at=now-1,expires_at=now+300,
            advance_nonce=f["advance_nonce"] if new<old else None),source)

    def _publish(self, project, field, body):
        return self.store.ingest(project,field,self._signed(project,field,body))


    def notice(self, old=None, new=None, suffix="", *, second=False):
        label = "Quarterly Work milestone time" if second else "Budget Review meeting time"
        old, new = old or self.old, new or self.early
        direction = "earlier" if new < old else "later"
        return f"The committee officially approved and published this final change to move the schedule {direction}.\n{label} moved from {old} to {new}.\n{suffix}"

    def _field(self, index=0):
        return self.store.detail(self.p)["project"]["fields"][index]

class AdvancementStoreTests(_AdvancementFixture):
    def test_grant_change_quarantines_only_target_and_stop_revokes_both(self):
        self.assertFalse(self._field()["advance_enabled"])
        self.assertRaises(RuntimeError, self.store.set_advancement, self.p, self.a, True, 300)
        self.store.permissions(self.p,True)
        initial = self._publish(self.p,self.a,self.notice())
        sibling = self._publish(self.p,self.b,self.notice(new=self.later,second=True))
        after = self.store.set_advancement(self.p,self.a,True,300)
        self.assertTrue(after["fields"][0]["advance_enabled"])
        self.assertFalse(after["fields"][1]["advance_enabled"])
        self.assertNotIn("advance_nonce",after["fields"][0])
        observed = {row["run"]:row for row in self.store.detail(self.p)["pending"]}
        self.assertEqual((observed[initial["run"]]["state"],observed[sibling["run"]]["state"]),
                         ("quarantined","queued"))
        self.store.set_advancement(self.p,self.b,True,60)
        self.store.permissions(self.p, False, self.a)
        self.assertFalse(self._field()["advance_enabled"])
        self.assertTrue(self._field(1)["advance_enabled"])
        self.store.permissions(self.p,False)
        self.assertFalse(self._field(1)["advance_enabled"])
        self.store.permissions(self.p,True)
        self.store.permissions(self.p,True,self.a)
        self.store.set_advancement(self.p,self.a,True,60)
        self.store.stop(self.p)
        self.assertFalse(self._field()["advance_enabled"])
        self.store.recover(self.p)
        self.store.permissions(self.p,True)
        self.store.set_advancement(self.p,self.a,True,60)
        self.store.stop_all()
        self.assertFalse(self._field()["advance_enabled"])
        self.assertRaises(RuntimeError,self.store.set_advancement,self.p,self.a,True,60)

    def test_commit_rechecks_two_expiries_inside_transaction(self):
        self.store.permissions(self.p,True)
        now = time.time()
        for grant_expires, signed_expires, expected in (
            (now+2, now+120, "advance_permission_expired_or_changed_before_commit"),
            (now+120, now+2, "authenticated_notice_expired_before_commit"),
        ):
            with patch("time.time", return_value=now):
                self.store.set_advancement(self.p,self.a,True,int(grant_expires-now))
                self._publish(self.p,self.a,self.notice(suffix=f"Record-{expected}"))
                j = self.store._claim()
                with self.store.db() as db:
                    f = self.store._select_field(db,self.p,self.a)
                    nonce = f["advance_nonce"]
            with patch("time.time", return_value=now+3):
                self.store._finish(j,"ALLOW",old=self.old,new=self.early,line=2,expires=signed_expires,
                                   advance_proof=nonce)
            item=next(i for i in self.store.detail(self.p)["pending"] if i["run"]==j["id"])
            self.assertEqual((item["state"],item["reason"]),("held",expected))
            self.assertEqual(self._field()["current"],self.old)


@unittest.skipUnless(BIN and MODEL, "set REVISION_BINARY and REVISION_MODEL")
class RealAdvancementTests(_AdvancementFixture):
    start_worker = True

    def settle(self, run, expected):
        deadline=time.monotonic()+14
        while time.monotonic()<deadline:
            d=self.store.detail(self.p)
            for row in d["pending"]+d["changes"]:
                if row["run"]==run and row["state"] not in ("queued","processing","cancelling"):
                    self.assertEqual(row["state"],expected,row)
                    return row,d
            time.sleep(.035)
        self.fail("Model or policy result did not arrive")

    def test_real_meeting_advance_consumes_grant_and_milestone_delay_independent(self):
        self.store.permissions(self.p,True)
        default = self._publish(self.p,self.a,self.notice(suffix="First earlier notice."))
        row,d=self.settle(default["run"],"held")
        self.assertEqual(row["reason"],"advance_requires_fresh_authorization")
        self.assertFalse(d["changes"])
        self.assertEqual(self.store.review_queue(self.p)["items"][0]["candidate"]["proposed"],self.early)
        stale = self._signed(self.p,self.a,self.notice(suffix="Envelope signed before opt-in."))
        self.store.set_advancement(self.p,self.a,True,300)
        row,_=self.settle(self.store.ingest(self.p,self.a,stale)["run"],"held")
        self.assertEqual(row["reason"],"advance_requires_fresh_authorization")
        cancels = "The Budget Review meeting has been cancelled. This is its cancellation notice.\n"
        row,_=self.settle(self._publish(self.p,self.a,cancels)["run"],"held")
        self.assertEqual(row["reason"],"schedule_cancellation_read_only")
        for later_status in ("This amendment was invalidated by the committee.",
                             "The above change is null and void.",
                             "The committee has cancelled the rescheduling."):
            retracted = self.notice(suffix=later_status)
            row,_=self.settle(self._publish(self.p,self.a,retracted)["run"],"held")
            self.assertEqual(row["reason"],"schedule_cancellation_read_only")
        row,_=self.settle(self._publish(self.p,self.a,self.notice(new=self.too_early))["run"],"held")
        self.assertEqual(row["reason"],"advance_exceeds_authorized_range")
        provisional = ("Suggestion for deliberation at next week's committee meeting.\n" +
                       self.notice().splitlines()[1])
        row,d=self.settle(self._publish(self.p,self.a,provisional)["run"],"held")
        self.assertEqual(row["reason"],"schedule_provisional_read_only")
        no_vote = "An option is attached for review; the board has not yet voted on the revision.\n" + self.notice().splitlines()[1]
        no_vote_case,_ = self.settle(self._publish(self.p,self.a,no_vote)["run"],"held")
        self.assertEqual(no_vote_case["reason"],"schedule_provisional_read_only")
        self.assertFalse(any(e["step"]=="model_started" and e["run"]==row["run"] for e in d["events"]))
        body=self.notice(suffix="This operative release adopts an earlier proposal and supersedes the published time.")
        row,d=self.settle(self._publish(self.p,self.a,body)["run"],"committed")
        self.assertEqual((row["current"],row["sha256"]),(self.early,sha256(body.encode()).hexdigest()))
        self.assertTrue(any(e["step"]=="model_result" and e.get("verdict")=="ALLOW"
                            and e["run"]==row["run"] for e in d["events"]))
        self.assertFalse(self._field()["advance_enabled"])
        self.assertEqual(self._field(1)["current"],self.old)
        second=self._publish(self.p,self.a,self.notice(old=self.early,new=self.earlier))
        self.assertEqual(self.settle(second["run"],"held")[0]["reason"],"advance_requires_fresh_authorization")
        later=self._publish(self.p,self.b,self.notice(new=self.later,second=True))
        self.assertEqual(self.settle(later["run"],"committed")[0]["current"],self.later)
        self.assertEqual(self._field()["current"],self.early)

    def test_revoke_mid_inference_cancels_old_authority(self):
        self.store.permissions(self.p,True)
        self.store.set_advancement(self.p,self.a,True,300)
        drafted = self._publish(self.p,self.a,self.notice())
        deadline = time.monotonic()+10
        while time.monotonic()<deadline:
            d = self.store.detail(self.p)
            if any(e["run"]==drafted["run"] and e["step"]=="model_started" for e in d["events"]):
                break
            time.sleep(.01)
        else:
            self.fail("Real model was not observed live.")
        self.store.set_advancement(self.p,self.a,False)
        row,d = self.settle(drafted["run"],"cancelled")
        self.assertEqual(row["reason"],"advance_authority_changed")
        self.assertTrue(any(e["run"]==row["run"] and e.get("verified_worker_exit") for e in d["events"]))
        self.assertFalse(self._field()["advance_enabled"])
        self.assertEqual(self._field()["current"],self.old)
