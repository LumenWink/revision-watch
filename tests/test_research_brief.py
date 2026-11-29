from datetime import datetime, timedelta, timezone
from hashlib import sha256
import http.client
import json
import threading
import time
import unittest
from unittest.mock import patch

import research_brief as brief
import research_digest as digest
from console_server import PrivateConsoleServer
import test_finality

class ResearchBriefTest(unittest.TestCase):
    setUp=test_finality.FinalityFixture.setUp
    notice=test_finality.FinalityFixture.notice
    dual=test_finality.FinalityFixture.dual

    def update(self,now):
        with self.s.db() as db,self.s.write(db):
            db.set_authorizer(brief.authorizer)
            try:
                return brief.update(db,now=now)
            finally:
                db.set_authorizer(None)

    def test_hour_dedupe_trim_and_receipts_retained_while_paused(self):
        start=int(time.time()//3600)*3600
        utc=lambda s:datetime.fromtimestamp(s,tz=timezone.utc).isoformat()
        other=self.s.create({"name":"Other project","source":"Other publisher","mode":"strict","fields":[
            {"label":"Apex abstract","field":"submission deadline","baseline":utc(start+1)}]})
        oid=other["id"]
        self.s.permissions(oid,True)
        self.assertTrue(self.update(start))
        first=brief.latest(self.s)["snapshot"]
        calendar=first["registered_calendar"]
        self.assertEqual(calendar["total_projects"],2)
        self.assertEqual([x["registered_at"] for x in calendar["upcoming"]],[utc(start+1)])
        self.assertFalse(self.update(start+3599))
        self.assertTrue(self.update(start+3600))
        second=brief.latest(self.s)["snapshot"]
        self.assertEqual(second["registered_calendar"]["upcoming"],[])
        self.assertEqual(brief.latest(self.s,history_id=first["id"])["snapshot"],first)
        self.assertFalse(self.update(start-9000))
        self.s.permissions(oid,False)
        self.s.permissions(self.pid,False)
        self.assertEqual(digest.tick(self.s),0)
        view=brief.latest(self.s)
        self.assertFalse(view["active_registered_scope"])
        self.assertEqual(view["snapshot"],second)
        self.s.stop_all()
        self.assertEqual(digest.tick(self.s),0)
        self.assertTrue(brief.latest(self.s)["collection_paused"])
        self.assertEqual(brief.latest(self.s)["snapshot"],second)

    def test_disabled_candidate_excluded_from_worker_and_brief(self):
        body=self.notice()
        r=self.s.ingest(self.pid,self.f,self.dual(body))["run"]
        with patch("semantic_review.classify",return_value=("ALLOW",0)), patch.object(self.s,"app_ready",return_value=True):
            self.s._run(self.s._claim())
        self.s.permissions(self.pid,False,self.f)
        self.assertEqual(digest.tick(self.s),0)
        self.assertEqual(brief.latest(self.s)["snapshot"]["unconfirmed_research"]["candidate_receipts"],0)
        self.s.permissions(self.pid,True,self.f)
        self.assertEqual(digest.tick(self.s),1)
        self.assertEqual(digest.browse(self.s,self.pid)["items"][0]["run"],r)
        current=brief.latest(self.s)["snapshot"]
        self.assertEqual(current["unconfirmed_research"]["candidate_receipts"],1)
        self.assertEqual(current["unconfirmed_research"]["open_receipts"],1)
        self.assertFalse(self.s.detail(self.pid)["changes"])
        self.s.permissions(self.pid,False,self.f)
        self.assertEqual(digest.tick(self.s),0)
        self.assertEqual(brief.latest(self.s)["snapshot"]["unconfirmed_research"]["candidate_receipts"],0)
        self.assertEqual(brief.latest(self.s,history_id=current["id"])["snapshot"],current)

    def test_retention_and_http_export(self):
        with patch.object(brief,"MAX_SNAPSHOTS",3):
            for i in range(4):
                self.s.update(self.pid,{"name":f"Project {i}"})
                self.assertEqual(digest.tick(self.s),0)
        self.assertRaises(KeyError,brief.latest,self.s,history_id=1)
        server=PrivateConsoleServer(self.s)
        runner=threading.Thread(target=server.serve_forever,daemon=True);runner.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        def call(path,headers={},method="GET",body=None):
            conn=http.client.HTTPConnection("127.0.0.1",server.server_address[1],timeout=2)
            try:
                conn.request(method,path,headers=headers,body=body);response=conn.getresponse()
                data=response.read()
                return response.status,dict(response.getheaders()),json.loads(data)
            finally:
                conn.close()
        endpoint="/api/research-brief"
        self.assertEqual(call(endpoint)[0],403)
        token=call("/api/session")[2]["csrf_token"]
        hdr={"X-Revision-CSRF":token,"Origin":server.origin}
        status,meta,data=call(endpoint+"?download=1&id=4",hdr)
        self.assertEqual(status,200)
        self.assertEqual(meta["Content-Disposition"],'attachment; filename="revision-watch-research-brief.json"')
        self.assertEqual(meta["Cache-Control"],"no-store")
        self.assertEqual(data["snapshot"],brief.latest(self.s)["snapshot"])
        payload={k:data["snapshot"][k] for k in ("registered_calendar","unconfirmed_research")}
        self.assertEqual(sha256(json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest(),
                         data["snapshot"]["sha256"])
        self.assertEqual(call(endpoint+"?id=1",hdr)[0],404)
        for query in ("?id=foo","?download=2","?id=4&id=5","?x=1","?download=1&id=%FF"):
            self.assertEqual(call(endpoint+query,hdr)[0],400)
        self.assertEqual(call(endpoint,dict(hdr,**{"Content-Type":"application/json"}),"POST",b"{}")[0],404)

if __name__=="__main__":
    unittest.main()
