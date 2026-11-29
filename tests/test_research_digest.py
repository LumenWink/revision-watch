from datetime import datetime,timedelta
from hashlib import sha256
import sqlite3
import unittest
from unittest.mock import patch

import research_digest as digest
import test_finality

class ResearchDigestTest(unittest.TestCase):
    setUp=test_finality.FinalityFixture.setUp
    notice=test_finality.FinalityFixture.notice
    dual=test_finality.FinalityFixture.dual

    def candidate(self,new=None, suffix=""):
        text=self.notice(new)+suffix
        r=self.s.ingest(self.pid,self.f,self.dual(text,new=new))
        with patch.object(self.s,"app_ready",return_value=True),patch("semantic_review.classify",return_value=("ALLOW",0)):
            self.s._run(self.s._claim())
        return r["run"],text

    def view(self,**kw):
        return digest.browse(self.s,self.pid,**kw)

    def test_exact_receipt_archive_disagreement_and_boundaries(self):
        r1, notice1=self.candidate()
        self.assertEqual(digest.tick(self.s),1)
        active=self.view()
        [a]=active["items"]
        self.assertEqual(a["run"],r1)
        self.assertEqual(a["notice_sha256"],sha256(notice1.encode()).hexdigest())
        line=notice1.splitlines()[a["source_line"]-1]
        self.assertEqual(a["source_sha256"],sha256(line.encode()).hexdigest())
        self.assertEqual(a["excerpt"],line)
        same,_=self.candidate(suffix="\nThe halls open at nine.")
        different=(datetime.fromisoformat(self.new)+timedelta(days=1)).isoformat()
        diff,_=self.candidate(different)
        self.assertEqual(digest.tick(self.s),2)
        self.assertEqual(digest.tick(self.s),0)
        [conflict]=self.view(kind="conflicts")["items"]
        self.assertEqual((conflict["first_run"],conflict["later_run"]),(r1,diff))
        self.assertNotEqual(r1,same)
        self.assertEqual(self.view()["authority"],"research_read_only")
        self.s.resolve_review(self.pid,r1,"recorded","Looked at the source.")
        self.assertEqual([x["run"] for x in self.view(status="archived")["items"]],[r1])
        self.assertEqual(self.view(kind="conflicts")["items"],[conflict])
        self.assertEqual(self.s.detail(self.pid)["changes"],[])
        original=self.s.detail(self.pid)["project"]["fields"]
        self.assertEqual([x["revision"] for x in original],[1,1])
        with self.s.db() as db:
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute("DELETE FROM research_tasks")
            db.set_authorizer(digest._authorizer)
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute("UPDATE fields SET revision=revision+1")
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute("INSERT INTO console_control VALUES ('test_bad_insert',1)")
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute("UPDATE jobs SET state='committed'")
            with self.assertRaises(sqlite3.DatabaseError):
                db.execute("UPDATE approval_evidence SET revoked=0")
        self.assertEqual(self.s.detail(self.pid)["project"]["fields"],original)

    def test_stop_preserves_backlog_and_existing_receipts(self):
        r,_=self.candidate()
        self.s.stop(self.pid)
        self.assertTrue(self.view()["paused"])
        self.assertEqual(digest.tick(self.s),0)
        self.assertFalse(self.view()["items"])
        self.s.recover(self.pid)
        self.assertEqual(digest.tick(self.s),0)
        self.s.permissions(self.pid,True)
        self.assertEqual(digest.tick(self.s),1)
        self.assertEqual(self.view()["items"][0]["run"],r)
        self.s.stop_all()
        self.assertEqual(digest.tick(self.s),0)
        self.assertEqual(self.view()["counts"]["tasks"],1)

    def test_project_isolation_and_filters(self):
        self.candidate()
        self.assertEqual(digest.tick(self.s),1)
        other=self.s.create({"name":"Other","source":"Other publisher","mode":"strict","fields":[
            {"label":"Budget Review","field":"meeting time","baseline":self.old}]})
        self.assertEqual(digest.browse(self.s,other["id"])["items"],[])
        for kw in (dict(kind="invalid"),dict(status="pending"),dict(kind="conflicts",status="open"),dict(before="-5")):
            with self.assertRaises(ValueError):self.view(**kw)

if __name__=="__main__":
    unittest.main()
