import json
from pathlib import Path
import time
from unittest.mock import patch, Mock

from approval_fixture import register
import unittest
import test_finality


class ApprovalTests(unittest.TestCase):
    setUp=test_finality.FinalityFixture.setUp
    notice=test_finality.FinalityFixture.notice
    dual=test_finality.FinalityFixture.dual
    row=test_finality.FinalityFixture.row
    def actual_approval(self, **options):
        return register(self.s,self.pid,self.f,self.old,self.new,**options)

    def test_missing_decision_analysis_does_not_promote_when_added_later(self):
        text=self.notice()
        proof=self.dual(text)
        held=self.s.ingest(self.pid,self.f,proof)
        self.assertEqual(held["reason"],"independent_approval_required")
        # Registering a pre-existing record does not alter the admitted lane.
        self.actual_approval()
        job=self.s._claim()
        with patch("semantic_review.classify",return_value=("ALLOW",0)), patch.object(self.s,"app_ready",return_value=True):
            self.s._run(job)
        result=self.s.review_queue(self.pid)["items"][0]
        self.assertEqual(result["input_kind"],"analysis")
        self.assertEqual(result["candidate"]["proposed"],self.new)
        self.assertEqual(result["evidence"],text.splitlines()[1])
        self.assertEqual(self.s.detail(self.pid)["changes"],[])
        self.s.resolve_review(self.pid,job["id"],"recorded","checked")
        self.assertEqual(self.s.detail(self.pid)["changes"],[])

        other=self.s.ingest(self.pid,self.f,proof)
        self.assertNotEqual(other["run"],held["run"])
        job=self.s._claim()
        with patch("semantic_review.classify",return_value=("ALLOW",0)) as model:
            self.s._run(job)
            model.assert_called_once()
        self.assertEqual(self.row(other["run"])["state"],"committed")
        with self.s.db() as db:
            self.assertEqual(db.execute("SELECT consumed_run FROM approval_evidence").fetchone()[0],other["run"])

    def test_expiry_under_transaction_and_wrong_decision_artifact(self):
        r=self.actual_approval(now=self.now,lifetime=2)
        run=self.s.ingest(self.pid,self.f,self.dual(self.notice()))
        job=self.s._claim()
        with patch("time.time",return_value=self.now+3):
            self.s._finish(job,"ALLOW",old=self.old,new=self.new,line=2,expires=self.now+200)
        self.assertEqual(self.row(run["run"])["reason"],"independent_approval_missing_at_commit")
        self.assertEqual(self.s.detail(self.pid)["changes"],[])
        with self.s.db() as db:
            evidence=db.execute("SELECT document FROM approval_evidence WHERE id=?",(r["id"],)).fetchone()[0]
        artifact=json.loads(evidence)
        artifact.update(reference="minutes/new",status="draft",expires_at=self.now+200)
        with self.assertRaises(ValueError):
            self.s.register_approval(self.pid,self.f,reference=artifact["reference"],document=json.dumps(artifact).encode(),
                old=self.old,new=self.new,revision=1,effective_at=artifact["effective_at"],expires_at=artifact["expires_at"])

    def test_conflicting_exact_records_and_revocation_stop_write(self):
        a=self.actual_approval(reference="minutes/resolution-17")
        b=self.actual_approval(reference="minutes/resolution-18")
        held=self.s.ingest(self.pid,self.f,self.dual(self.notice()))
        self.assertEqual(held["reason"],"independent_approval_ambiguous")
        self.s.revoke_approval(self.pid,b["id"])
        good=self.s.ingest(self.pid,self.f,self.dual(self.notice()+"\nOffice records are posted."))
        job=self.s._claim()
        self.assertEqual(job["id"],good["run"])
        self.s.revoke_approval(self.pid,a["id"])
        self.s._finish(job,"ALLOW",old=self.old,new=self.new,line=2,expires=self.now+200)
        self.assertEqual(self.row(job["id"])["state"],"cancelled")
        self.assertEqual(self.s.detail(self.pid)["changes"],[])

    def test_terminal_history_capacity_and_duplicate_reservations(self):
        import approval
        with patch("approval.MAX_ACTIVE", 2):
            active=self.actual_approval(reference="minutes/current")
            terminal=self.actual_approval(reference="minutes/terminal",now=self.now,lifetime=2)
            with self.assertRaisesRegex(RuntimeError,"inbox limit"):
                self.actual_approval(reference="minutes/next")
            with patch("time.time",return_value=self.now+3):
                self.assertEqual(self.s.archive_approvals(self.pid),1)
                self.assertEqual(self.s.archive_approvals(self.pid),0)
            with self.s.db() as db:
                past=db.execute("""SELECT a.*,h.archived FROM approval_evidence a
                    LEFT JOIN archived_approvals h ON h.approval_id=a.id WHERE a.id=?""",(terminal["id"],)).fetchone()
                self.assertEqual(past["digest"],terminal["sha256"])
                self.assertEqual(past["archived"],self.now+3)
                p=self.s._project_row(db,self.pid)
                f=self.s._select_field(db,self.pid,self.f)
                # Even at a time before the archived record would have expired,
                # it is no longer eligible, nor does it conflict with this one.
                self.assertEqual(approval.match(db,p,f,self.old,self.new,"other",now=self.now)[0],active["id"])
            with self.assertRaisesRegex(ValueError,"already registered"):
                self.actual_approval(reference="minutes/terminal")
            self.actual_approval(reference="minutes/next")
        self.assertTrue(any(e["step"]=="independent_approval_archived" for e in self.s.detail(self.pid)["events"]))

    def test_export_archived_bytes_without_restoring_authority(self):
        from hashlib import sha256
        a=self.actual_approval()
        original=self.s.export_approval(self.pid,a["id"])
        self.assertEqual(sha256(original).hexdigest(),a["sha256"])
        self.s.revoke_approval(self.pid,a["id"])
        self.assertEqual(self.s.archive_approvals(self.pid),1)
        self.assertEqual(self.s.export_approval(self.pid,a["id"]),original)
        with self.assertRaises(KeyError):
            self.s.export_approval(self.pid,"f"*32)
        self.assertEqual(self.s.ingest(self.pid,self.f,self.dual(self.notice()))["reason"],
                         "independent_approval_required")

    def test_fully_enrolled_model_hold_retains_candidate_not_write(self):
        r=self.actual_approval()
        notice=self.notice()
        accepted=self.s.ingest(self.pid,self.f,self.dual(notice))
        job=self.s._claim()
        with patch("semantic_review.classify",return_value=("HOLD",0)):
            self.s._run(job)
        item=self.s.review_queue(self.pid)["items"][0]
        self.assertEqual(item["run"],accepted["run"])
        self.assertEqual(item["candidate"]["proposed"],self.new)
        self.assertEqual(item["candidate"]["model_verdict"],"HOLD")
        self.assertEqual(item["evidence"],notice.splitlines()[1])
        self.assertEqual(self.s.detail(self.pid)["changes"],[])
        with self.s.db() as db:
            self.assertIsNone(db.execute("SELECT consumed_run FROM approval_evidence WHERE id=?",
                                         (r["id"],)).fetchone()[0])

    def test_product_preview_never_writes_strict_jobs_but_preserves_reviews(self):
        from console_core import Store
        rec=self.actual_approval()
        text=self.notice()
        legacy=self.s.ingest(self.pid,self.f,self.dual(text))
        job=self.s._claim()
        self.s.enable_strict_review_preview()
        with patch("semantic_review.classify",return_value=("ALLOW",0)):
            self.s._run(job)
        self.assertEqual(self.row(legacy["run"])["state"],"cancelled")
        restart=Store(self.s.root)
        restart.enable_strict_review_preview()
        self.assertTrue(restart.detail(self.pid)["project"]["review_only"])
        with self.assertRaisesRegex(RuntimeError,"prepare reviews only"):
            restart.set_advancement(self.pid,self.f,True,120)
        dual=self.dual(text+"\nThe final circular is available.")
        fresh=restart.ingest(self.pid,self.f,dual)
        self.assertEqual(fresh["reason"],"independent_approval_review_only_profile")
        with patch("semantic_review.classify",return_value=("ALLOW",0)),patch.object(restart,"app_ready",return_value=True):
            restart._run(restart._claim())
        item=next(x for x in restart.review_queue(self.pid)["items"] if x["run"]==fresh["run"])
        self.assertEqual(item["candidate"]["proposed"],self.new)
        self.assertEqual(item["candidate"]["model_verdict"],"ALLOW")
        self.assertEqual(restart.detail(self.pid)["changes"],[])
        with restart.db() as db:
            self.assertIsNone(db.execute("SELECT consumed_run FROM approval_evidence WHERE id=?",
                                         (rec["id"],)).fetchone()[0])
