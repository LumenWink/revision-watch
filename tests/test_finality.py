from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import patch

import finality
from console_core import Store
from approval_fixture import register

BIN=os.getenv("REVISION_BINARY")
MODEL=os.getenv("REVISION_MODEL")


class FinalityFixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s=Store(Path(self.tmp.name)/"state", BIN, MODEL)
        future=(datetime.now(timezone.utc)+timedelta(days=20)).replace(hour=12,minute=0,second=0,microsecond=0)
        self.old,self.new,self.early=(x.isoformat() for x in (future,future+timedelta(days=3),future-timedelta(days=2)))
        self.p=self.s.create({"name":"Strict calendar","source":"Local fixture issuer","mode":"strict",
                             "fields":[{"label":"Budget Review","field":"meeting time","baseline":self.old},
                                       {"label":"Summer Program","field":"submission deadline","baseline":self.old}]})
        self.pid=self.p["id"]
        self.f,self.sibling=[f["id"] for f in self.p["fields"]]
        self.key=secrets.token_bytes(32)
        self.s.enroll_finality(self.pid,self.key)
        self.s.permissions(self.pid,True)
        self.now=int(time.time())

    def notice(self,new=None,prefix="The committee officially approved and published this final change to move the schedule later."):
        return prefix+f"\nBudget Review meeting time moved from {self.old} to {new or self.new}."

    def dual(self, body, *, new=None, nonce=None, envelope=None, **claims):
        statement=dict(project=self.pid,field=self.f,body_sha256=sha256(body.encode()).hexdigest(),
                       old=self.old,new=new or self.new,revision=1,operative=True,
                       effective_at=self.now-10,expires_at=self.now+200,advance_nonce=nonce)
        statement.update(claims)
        return finality.wrap(self.key, statement, envelope or self.s.make_envelope(self.pid,self.f,body))

    def row(self, run):
        d=self.s.detail(self.pid)
        return next(r for r in d["pending"]+d["changes"] if r["run"]==run)

    def test_legacy_signature_is_held_and_exact_body_can_receive_finality(self):
        body=self.notice()
        old=self.s.publish(self.pid,self.f,body)
        self.assertEqual((old["state"],old["reason"]),("queued","finality_attestation_required"))
        self.s._run(self.s._claim())
        self.assertEqual(self.row(old["run"])["state"],"held")
        register(self.s,self.pid,self.f,self.old,self.new)
        queued=self.s.ingest(self.pid,self.f,self.dual(body))
        self.assertEqual((queued["state"],queued["sha256"]),("queued",old["sha256"]))
        self.assertNotEqual(queued["run"],old["run"])

    def test_wrong_signed_claims_never_reach_inference(self):
        body=self.notice()
        for extra, expected in (
            ({"field":self.sibling},"finality_scope_or_body_mismatch"),
            ({"project":"a"*32},"finality_scope_or_body_mismatch"),
            ({"body_sha256":"a"*64},"finality_scope_or_body_mismatch"),
            ({"revision":2},"finality_baseline_mismatch"),
            ({"effective_at":self.now+100},"finality_not_yet_effective"),
            ({"effective_at":self.now-20,"expires_at":self.now-2},"finality_attestation_expired"),
            ({"operative":False},"finality_marked_nonoperative"),
        ):
            r=self.s.ingest(self.pid,self.f,self.dual(body+f"\nSynthetic {expected}: {len(self.s.detail(self.pid)['pending'])}.",**extra))
            self.assertEqual((r["state"],r["reason"]),("queued",expected))
            self.s._run(self.s._claim())
            self.assertEqual(self.row(r["run"])["state"],"held")
        # The receipt has a valid second signature, but its new date disagrees
        # with the source line. The independent parser must hold it.
        register(self.s,self.pid,self.f,self.old,self.early)
        r=self.s.ingest(self.pid,self.f,self.dual(body,new=self.early))
        self.s._run(self.s._claim())
        self.assertEqual(self.row(r["run"])["reason"],"finality_date_mismatch")
        self.assertFalse(self.s.detail(self.pid)["changes"])

    def test_credential_is_separate_revoke_cancels_and_retired_key_cannot_return(self):
        self.assertRaises(ValueError,self.s.enroll_finality,self.pid,self.s._key(self.pid))
        body=self.notice()
        register(self.s,self.pid,self.f,self.old,self.new)
        blob=self.dual(body)
        row=self.s.ingest(self.pid,self.f,blob)
        claimed=self.s._claim()
        self.assertEqual(self.s.revoke_finality(self.pid)["enabled"],False)
        self.s._finish(claimed,"ALLOW",old=self.old,new=self.new,line=2,expires=self.now+300)
        self.assertEqual(self.row(row["run"])["state"],"cancelled")
        self.assertRaises(ValueError,self.s.enroll_finality,self.pid,self.key)
        self.s.enroll_finality(self.pid,secrets.token_bytes(32))
        self.s.permissions(self.pid,True)
        self.assertEqual(self.s.ingest(self.pid,self.f,blob)["reason"],"finality_signature_invalid")

    def test_finality_expiry_rechecked_under_transaction(self):
        body=self.notice()
        register(self.s,self.pid,self.f,self.old,self.new)
        r=self.s.ingest(self.pid,self.f,self.dual(body,expires_at=self.now+2))
        j=self.s._claim()
        # Model said ALLOW while the attestation was effective; it expires
        # before the commit lock, while source-MAC validity remains longer.
        with patch("time.time",return_value=self.now+3):
            self.s._finish(j,"ALLOW",old=self.old,new=self.new,line=2,expires=self.now+300)
        self.assertEqual(self.row(r["run"])["reason"],"finality_attestation_expired")
        self.assertEqual(self.s.detail(self.pid)["project"]["fields"][0]["current"],self.old)

    @unittest.skipUnless(BIN and MODEL,"pinned runtime unavailable")
    def test_actual_model_and_strict_advance_use_one_time_grant(self):
        self.s.set_advancement(self.pid,self.f,True,200)
        register(self.s,self.pid,self.f,self.old,self.early)
        with self.s.db() as db:
            nonce=self.s._select_field(db,self.pid,self.f)["advance_nonce"]
        body=self.notice(self.early,"The committee officially approved and published this final change to move the schedule earlier.")
        wrong=self.s.ingest(self.pid,self.f,self.dual(body+"\nRecorded.",new=self.early))
        self.s._run(self.s._claim())
        self.assertEqual(self.row(wrong["run"])["reason"],"finality_advance_mismatch")
        right=self.s.ingest(self.pid,self.f,self.dual(body,new=self.early,nonce=nonce))
        self.s._run(self.s._claim())
        row=self.row(right["run"])
        self.assertEqual((row["state"],row["current"]),("committed",self.early))
        d=self.s.detail(self.pid)
        self.assertFalse(d["project"]["fields"][0]["advance_enabled"])
        self.assertTrue(any(e["step"]=="model_result" and e.get("verdict")=="ALLOW" for e in d["events"]))


if __name__=="__main__":
    unittest.main()
