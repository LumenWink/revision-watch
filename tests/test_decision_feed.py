from datetime import datetime,timedelta,timezone
from hashlib import sha256
import tempfile
from pathlib import Path
import secrets
import time
import unittest
from unittest.mock import patch

import decision_feed as feed
from console_core import Store

class FeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s=Store(Path(self.tmp.name)/"data")
        self.now=int(time.time())
        old=datetime.now(timezone.utc).replace(microsecond=0)+timedelta(days=8)
        self.old=old.isoformat()
        self.new=(old+timedelta(days=5)).isoformat()
        self.p,self.f,self.neighbor=self.scope("sandbox")
        self.k=secrets.token_bytes(32)
        feed.enroll(self.s,self.p,self.f,self.k)

    def scope(self,mode):
        result=self.s.create({"name":mode+" test","source":"synthetic source","mode":mode,
            "fields":[{"label":"First award","field":"application deadline","baseline":self.old},
                      {"label":"Second award","field":"submission deadline","baseline":self.old}]})
        p=result["id"]
        self.s.permissions(p,True)
        return p,*(f["id"] for f in result["fields"])

    def packet(self,**updates):
        value=dict(project=self.p,field=self.f,seq=1,decision="council-1",prev=None,version=1,
                   status="active",op="extend_deadline",old=self.old,new=self.new,revision=1,
                   issued_at=self.now-1,effective_at=self.now-2,expires_at=self.now+100)
        return feed.seal(self.k,{**value,**updates})

    def states(self):
        with self.s.db() as db:
            return [tuple(row) for row in db.execute(
                "SELECT seq,state,reason FROM decision_snapshots WHERE field=? ORDER BY seq",(self.f,))]

    def test_current_authority_commits_once_and_source_hash_matches_body(self):
        self.s.enable_strict_review_preview()
        packet=self.packet()
        self.assertEqual(feed.ingest(self.s,packet)["state"],"pending")
        self.assertTrue(feed.tick(self.s))
        self.assertFalse(feed.tick(self.s))
        self.assertEqual(feed.ingest(self.s,packet)["reason"],"duplicate")
        [r]=self.s.detail(self.p)["changes"]
        self.assertEqual((r["field_id"],r["previous"],r["current"],r["revision"]),(self.f,self.old,self.new,2))
        self.assertEqual(r["sha256"],sha256(packet.partition(b"\n")[2]).hexdigest())
        self.assertEqual(self.s.detail(self.p)["project"]["fields"][1]["current"],self.old)
        redirect=self.packet(seq=2,prev=sha256(packet).hexdigest(),version=2,old=self.new,
                             new=(datetime.fromisoformat(self.new)+timedelta(days=4)).isoformat(),revision=2)
        feed.ingest(self.s,redirect)
        feed.tick(self.s)
        self.assertEqual(self.states()[-1][-1],"structured_decision_already_consumed")

    def test_terminal_before_commit_blocks_and_never_rearms_same_decision(self):
        a=self.packet()
        b=self.packet(seq=2,prev=sha256(a).hexdigest(),version=2,status="revoked")
        feed.ingest(self.s,a)
        feed.ingest(self.s,b)
        self.assertFalse(feed.tick(self.s))
        self.assertEqual(self.states()[0][1],"quarantined")
        new=self.packet(seq=3,prev=sha256(b).hexdigest(),version=3)
        self.assertEqual(feed.ingest(self.s,new)["reason"],"structured_invalid_transition")
        self.assertFalse(feed.tick(self.s))

    def test_report_pending_future_and_stale_snapshot_do_not_write(self):
        for updates,admit,reason in [
            ({"op":"circulate_report"},"observed","structured_nonwriting_operation"),
            ({"status":"approved"},"observed","structured_nonoperative_status"),
            ({"effective_at":self.now+40},"pending","structured_not_currently_effective")]:
            with self.subTest(updates=updates):
                self.p,self.f,_=self.scope("sandbox")
                self.k=secrets.token_bytes(32);feed.enroll(self.s,self.p,self.f,self.k)
                r=feed.ingest(self.s,self.packet(**updates))
                self.assertEqual(r["state"],admit)
                feed.tick(self.s)
                self.assertEqual(self.states()[0][2],reason)
                self.assertEqual(self.s.detail(self.p)["changes"],[])

    def test_permissions_gap_and_restart_fail_closed(self):
        a=self.packet()
        feed.ingest(self.s,a)
        self.s.permissions(self.p,False,self.f)
        self.s.permissions(self.p,True,self.f)
        self.assertFalse(feed.tick(self.s))
        self.assertEqual(self.states()[0][2],"field_permission_revoked")
        gap=self.packet(seq=3,prev="b"*64,version=3)
        self.assertEqual(feed.ingest(self.s,gap)["reason"],"structured_chain_gap")
        b=self.packet(seq=2,prev=sha256(a).hexdigest(),version=2)
        self.assertEqual(feed.ingest(self.s,b)["reason"],"structured_missing_versions")
        c=self.packet(seq=3,prev=sha256(b).hexdigest(),version=3)
        feed.ingest(self.s,c)
        feed.recover(self.s)
        self.assertFalse(feed.tick(self.s))
        self.assertEqual(self.states()[-1][2],"structured_supervisor_restarted")
        self.assertEqual(self.s.detail(self.p)["changes"],[])

    def test_strict_cannot_enroll_and_source_credential_does_not_count(self):
        strict,field,_=self.scope("strict")
        with self.assertRaises(ValueError):
            feed.enroll(self.s,strict,field,secrets.token_bytes(32))
        with self.assertRaises(ValueError):
            feed.ingest(self.s,self.packet(project=strict,field=field))
        with self.assertRaises(ValueError):
            feed.enroll(self.s,self.p,self.neighbor,self.s._key(self.p))

    def test_expiry_while_pending(self):
        a=self.packet(expires_at=self.now+2)
        self.assertEqual(feed.ingest(self.s,a)["state"],"pending")
        with patch("decision_feed.time.time",return_value=self.now+3):
            feed.tick(self.s)
        self.assertEqual(self.states()[0][-1],"structured_not_currently_effective")
        self.assertEqual(self.s.detail(self.p)["changes"],[])

    def test_enrolled_field_cannot_write_from_natural_language_lane(self):
        result=self.s.publish(self.p,self.f,"Synthetic notice with a clearly named impressive new date")
        self.assertEqual(result["state"],"held")
        self.assertEqual(result["reason"],"structured_field_requires_structured_authority")
        self.assertEqual(self.s.detail(self.p)["changes"],[])
