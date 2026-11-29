import http.client
import json
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from approval_fixture import register
from console_server import PrivateConsoleServer
import test_finality


class ApprovalViewsHTTP(unittest.TestCase):
    notice=test_finality.FinalityFixture.notice
    dual=test_finality.FinalityFixture.dual

    def setUp(self):
        test_finality.FinalityFixture.setUp(self)
        self.http=PrivateConsoleServer(self.s)
        thread=threading.Thread(target=self.http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.token=json.loads(self.http_call("/api/session")[1])["csrf_token"]
        self.home=f"/api/projects/{self.pid}/"
        other=self.s.create({"name":"Separate project","source":"Separate issuer","mode":"strict","fields":[
            {"label":"Budget Review","field":"meeting time","baseline":self.old}]})
        self.other=f"/api/projects/{other['id']}/"

    def http_call(self, path, method="GET", headers=None, body=None):
        c=http.client.HTTPConnection("127.0.0.1",self.http.server_address[1],timeout=2)
        try:
            c.request(method,path,headers=headers or {},body=body)
            r=c.getresponse()
            return r.status,r.read(),dict(r.getheaders())
        finally:
            c.close()

    def read(self, action, expected=200, *, path=None, **params):
        code,data,headers=self.http_call((path or self.home)+action+("?"+urlencode(params) if params else ""),
                                         headers={"X-Revision-CSRF":self.token})
        self.assertEqual(code,expected,data)
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertNotIn("Access-Control-Allow-Origin",headers)
        return json.loads(data)

    def add(self, reference, **kw):
        return register(self.s,self.pid,self.f,self.old,self.new,reference=reference,**kw)

    def test_real_lists_search_page_status_archive_project_scope(self):
        for i in range(21): self.add(f"minutes/record-{i:02}")
        revoked=self.add("minutes/archival")
        self.s.revoke_approval(self.pid,revoked["id"])
        self.assertEqual(self.s.archive_approvals(self.pid),1)
        pages=[self.read("approvals",page=i) for i in ("1","2")]
        self.assertEqual([len(x["items"]) for x in pages],[20,2])
        self.assertEqual([x["more"] for x in pages],[True,False])
        self.assertEqual(len({i["id"] for x in pages for i in x["items"]}),22)
        for kw in ({"q":"ARCHIVAL"},{"q":revoked["sha256"][:12]},{"status":"archived"},{"status":"revoked"}):
            [item]=self.read("approvals",**kw)["items"]
            self.assertEqual((item["id"],item["status"]),(revoked["id"],"revoked"))
            self.assertIsInstance(item["archived"],int)
            self.assertNotIn("issuer",item)
        item=self.read("approval",id=revoked["id"])
        self.assertEqual(item["issuer"],"Synthetic/minutes")
        self.assertEqual(item["digest"],revoked["sha256"])
        self.assertEqual((item["old"],item["new"],item["current_revision"]),(self.old,self.new,1))
        self.assertTrue(item["evidence_integrity"])
        for not_shown in ("document","key","envelope","publisher_key"):
            self.assertNotIn(not_shown,item)
        self.assertEqual(self.read("approvals",q="%")["items"],[])
        self.assertEqual(self.read("approvals",field=self.sibling)["items"],[])
        self.read("approval",expected=404,path=self.other,id=revoked["id"])
        self.read("approvals",expected=404,path=self.other,field=self.f)

    def test_read_only_match_tracks_missing_ambiguous_verified_and_consumed(self):
        envelope=self.dual(self.notice())
        held=self.s.ingest(self.pid,self.f,envelope)["run"]
        with patch("semantic_review.classify",return_value=("ALLOW",0)), patch.object(self.s,"app_ready",return_value=True):
            self.s._run(self.s._claim())
            self.assertEqual(self.read("approval-match",run=held)["match_status"],"independent_approval_required")
            r=self.add("minutes/operative")
            r2=self.add("minutes/conflict")
            self.assertEqual(self.read("approval-match",run=held)["match_status"],"independent_approval_ambiguous")
            self.s.revoke_approval(self.pid,r2["id"])
            m=self.read("approval-match",run=held)
            self.assertEqual((m["kind"],m["state"],m["match_status"]),("analysis","held","independent_approval_verified"))
            self.assertEqual(m["current_match_id"],r["id"])
            self.assertEqual(self.s.detail(self.pid)["changes"],[])
            new=self.s.ingest(self.pid,self.f,envelope)["run"]
            self.assertNotEqual(new,held)
            self.assertEqual(self.read("approval-match",run=new)["match_status"],"admitted_at_intake")
            self.s._run(self.s._claim())
        match=self.read("approval-match",run=new)
        self.assertEqual((match["match_status"],match["admitted_reference"]),("consumed_by_this_run","minutes/operative"))
        self.assertEqual(self.read("approval-match",run=held)["match_status"],"candidate_baseline_changed")
        self.read("approval-match",expected=404,path=self.other,run=new)
        self.s.stop(self.pid)
        self.assertEqual(self.read("approval",id=r["id"])["status"],"consumed")

    def test_session_controls_query_bounds_and_no_authority_route(self):
        self.assertEqual(self.http_call(self.home+"approvals")[0],403)
        self.assertEqual(self.http_call(self.home+"approvals",headers={"X-Revision-CSRF":"invalid"})[0],403)
        self.assertEqual(self.http_call(self.home+"approvals",headers={"X-Revision-CSRF":self.token,
                    "Origin":"https://example.invalid"})[0],403)
        for q in ("q=one&q=two","page=0","page=501","status=unknown","unknown=1",
                  "q=%FF","q=%", "q="+"x"*121,"q=%0A","q="+"x"*1700):
            self.assertEqual(self.http_call(self.home+"approvals?"+q,headers={"X-Revision-CSRF":self.token})[0],400)
        self.read("approval",expected=400,id="invalid")
        self.read("approval-match",expected=400,run="invalid")
        headers={"X-Revision-CSRF":self.token,"Origin":self.http.origin,"Content-Type":"application/json"}
        for verb in ("POST","PATCH"):
            for route in ("approvals","approval","approval-match","revoke-approval","import-approval","archive-approvals"):
                self.assertEqual(self.http_call(self.home+route,verb,headers,b"{}")[0],404)
        self.assertEqual(self.read("approvals")["total"],0)


if __name__=="__main__":
    unittest.main()
