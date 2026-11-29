from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from console_core import Store
import research_brief
import research_digest
import research_library as L

class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.s=Store(Path(temp.name)/"lib")
        self.s.enable_strict_review_preview()
        self.p,self.f=self.setup_scope("strict")
        self.other,self.of=self.setup_scope("strict")

    def setup_scope(self,mode):
        p=self.s.create(dict(name="Project "+mode,source="Local test",mode=mode,
           fields=[{"label":"Alder travel fund","field":"application deadline","baseline":"2028-03-15T17:00:00Z"},
                   {"label":"Birch seminar","field":"event time","baseline":"2028-03-18T17:00:00Z"}]))
        self.s.permissions(p["id"],True)
        return p["id"],p["fields"][0]["id"]

    def submit(self,name,text,origin="user"):
        return L.submit(self.s,self.p,[dict(name=name,text=text,kind="md",origin=origin)])["items"][0]

    def test_version_duplicates_conflict_literal_evidence_and_readonly(self):
        a="Alder travel fund application deadline is 2028-03-22T17:00:00Z."
        b="Alder travel fund application deadline is 2028-03-26T17:00:00+01:00."
        first=self.submit("agenda.md",a)
        self.assertTrue(self.submit("agenda.md",a)["duplicate"])
        second=self.submit("agenda.md",b)
        third=self.submit("reported.md",a,"public")
        with patch.object(self.s,"app_ready",return_value=True),patch("semantic_review.classify",return_value=("ALLOW",0)):
            for _ in range(3): self.assertTrue(L.tick(self.s))
        d=L.detail(self.s,self.p,second["id"]); c=L.detail(self.s,self.p,third["id"])
        self.assertEqual(d["previous_sha256"],sha256(a.encode()).hexdigest())
        self.assertEqual(d["revision"],2)
        self.assertEqual(d["findings"][0]["value"],"2028-03-26T16:00:00+00:00")
        self.assertEqual(d["findings"][0]["quote"],b)
        self.assertEqual(d["findings"][0]["line_sha256"],sha256(b.encode()).hexdigest())
        self.assertEqual(c["conflicts"][0]["other_id"],second["id"])
        self.assertEqual(c["trust"],"unverified")
        self.assertEqual(c["origin"],"public")
        with self.assertRaises(KeyError): L.detail(self.s,self.other,third["id"])
        self.assertEqual(self.s.detail(self.p)["changes"],[])
        self.assertEqual(L.resolve(self.s,self.p,third["id"],"checked")["trust"],"unverified")
        research_digest.tick(self.s)
        self.assertEqual(research_brief.latest(self.s)["snapshot"]["unconfirmed_research"]["library"]["documents"],3)
        self.assertIn("Unverified library research",L.workspace_markdown(self.s))

    def test_mixed_scope_date_only_status_and_requirement(self):
        text=("Alder travel fund and Birch seminar application deadline 2028-03-25T11:00:00Z.\n"
              "Birch seminar event time 2028-04-15.\nAlder travel fund has reopened.\nAlder travel fund eligibility requires a portfolio.")
        x=self.submit("fixture.md",text)["id"]
        self.assertTrue(L.tick(self.s))
        got=L.detail(self.s,self.p,x)["findings"]
        self.assertEqual([(z["kind"],z["field_id"]) for z in got],
                         [("candidate_instant",None),("date_unqualified",self.s.detail(self.p)["project"]["fields"][1]["id"]),
                          ("status_excerpt",None),("requirement_excerpt",None)])
        self.assertEqual(L.detail(self.s,self.p,x)["advisory"],"model_unavailable")
        self.assertEqual(self.s.detail(self.p)["changes"],[])

    def test_stop_no_replay_restart_and_refuse_grants(self):
        pid=self.p
        self.assertFalse(self.submit("hold.md","Alder travel fund eligibility requires identity.")["duplicate"])
        self.s.stop_all()
        self.assertFalse(L.tick(self.s));self.assertEqual(L.browse(self.s,pid)["items"][0]["state"],"quarantined")
        s=Store(self.s.root); L.recover(s)
        self.assertFalse(L.tick(s)); self.assertEqual(s.detail(pid)["changes"],[])
        with self.assertRaises(RuntimeError): self.submit("hold.md","Alder travel fund updated.")
        s.recover_all();s.recover(pid);s.permissions(pid,True)
        self.assertTrue(self.submit("hold.md","Alder travel fund eligibility requires identity.")["duplicate"])
        self.assertFalse(L.tick(s))
        with self.assertRaises(ValueError): self.submit("fake.md","Alder travel fund eligibility required.","authenticated")
        sandbox,field=self.setup_scope("sandbox")
        with self.assertRaises(RuntimeError):
            L.submit(self.s,sandbox,[dict(name="x",kind="md",origin="user",text="Example source data")])

    def test_actual_artifact_is_never_mutable_and_markdown_is_literal(self):
        raw="Alder travel fund application deadline is 2028-03-22T17:00:00Z."
        i=self.submit("<notice>.md",raw)["id"]
        self.assertTrue(L.tick(self.s))
        text=L.markdown(self.s,self.p,i)
        self.assertIn(r"\<notice\>",text)
        self.assertIn("      "+raw,text)
        self.assertFalse(L.detail(self.s,self.p,i)["write_authority"])
        from sqlite3 import IntegrityError
        with self.s.db() as db, self.assertRaises(IntegrityError):
            db.execute("DELETE FROM library_documents WHERE id=?",(i,))
        with self.s.db() as db, self.assertRaises(IntegrityError):
            db.execute("UPDATE library_documents SET body=X'30' WHERE id=?",(i,))

    def test_recovery_cancels_only_inherited_pending_not_fresh_admissions(self):
        old=self.submit("older.txt","Alder travel fund requires a short note.")
        with self.s.db() as db:
            frontier=db.execute("SELECT max(rowid) FROM library_documents").fetchone()[0]
        new=self.submit("newer.txt","Alder travel fund requires a revised note.")
        L.recover(self.s,through=frontier)
        self.assertEqual(L.detail(self.s,self.p,old["id"])["state"],"quarantined")
        self.assertEqual(L.detail(self.s,self.p,new["id"])["state"],"pending")
        self.assertTrue(L.tick(self.s))
        self.assertEqual(L.detail(self.s,self.p,new["id"])["state"],"ready")

    def test_distinct_provenance_is_kept_without_duplicate_conflict_evidence(self):
        a="Alder travel fund application deadline is 2028-03-22T17:00:00Z."
        b="Alder travel fund application deadline is 2028-03-25T13:00:00Z."
        self.submit("first.txt",a,"public")
        self.submit("second.txt",a,"public")
        newest=self.submit("third.txt",b+"\nAlder travel fund is paused.\nAlder travel fund requires an identity.");
        for _ in range(3): self.assertTrue(L.tick(self.s))
        d=L.detail(self.s,self.p,newest["id"])
        self.assertEqual(L.browse(self.s,self.p)["total"],3)
        self.assertEqual(len(d["conflicts"]),1)
        self.assertEqual(d["conflicts"][0]["other_sha256"],sha256(a.encode()).hexdigest())
        self.assertEqual({f["kind"] for f in d["findings"]},
                         {"candidate_instant","status_excerpt","requirement_excerpt"})
