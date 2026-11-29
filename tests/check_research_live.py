"""Opt-in actual unattended supervisor, signed local HTTP, and Chromium QA."""
import base64
from datetime import datetime,timedelta,timezone
from hashlib import file_digest, sha256
import json
import os
import threading
import time

from playwright.sync_api import expect, sync_playwright

from console_server import PrivateConsoleServer
from test_finality import FinalityFixture

def main():
    fixture=FinalityFixture()
    fixture.setUp()
    store=fixture.s
    with store.model.open("rb") as f:
        assert file_digest(f,"sha256").hexdigest()=="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
    with store.binary.open("rb") as f:
        assert file_digest(f,"sha256").hexdigest()=="cd80a8dbfc50e56151333560101e9a54239f10edc32c26ef55b5fbcf558de18a"
    store.enable_strict_review_preview()
    assert store.detail(fixture.pid)["project"]["review_only"]
    server=PrivateConsoleServer(store)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        another=(datetime.now(timezone.utc)+timedelta(days=2)).replace(microsecond=0).isoformat()
        second=store.create({"name":"Second project","source":"Second publisher","mode":"strict","fields":[
            {"label":"Progress meeting","field":"meeting time","baseline":another}]})
        store.permissions(second["id"],True)
        store.start_worker()
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ["REVISION_CHROMIUM"],headless=True,
                args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu","--disable-background-networking"])
            page=browser.new_page(viewport={"width":380,"height":900},is_mobile=True,has_touch=True)
            other_requests=[]; js=[]
            page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(server.origin+"/") else
                       (other_requests.append(r.request.url),r.abort()))
            page.on("pageerror",lambda e:js.append(str(e)))
            root=server.origin+"/api/projects/"+fixture.pid
            session=page.request.get(server.origin+"/api/session").json()
            hdr={"Origin":server.origin,"X-Revision-CSRF":session["csrf_token"]}
            def digest(query=""):
                response=page.request.get(root+"/research"+query,headers=hdr)
                assert response.ok,response.text()
                return response.json()
            assert page.request.get(root+"/research").status==403
            assert page.request.post(root+"/research",headers=hdr,data={}).status==404
            assert page.request.get(root+"/research?kind=foo",headers=hdr).status==400
            body_one=fixture.notice()
            different=(datetime.fromisoformat(fixture.new)+timedelta(days=1)).isoformat()
            body_two=fixture.notice(different)
            t0=time.monotonic()
            runs=[]
            before=page.request.get(root).json()["project"]["fields"]
            for body,when in ((body_one,None),(body_two,different)):
                response=page.request.post(root+"/signed",headers=hdr,data={"field_id":fixture.f,
                    "envelope_b64":base64.b64encode(fixture.dual(body,new=when)).decode()})
                assert response.ok,response.text()
                runs.append(response.json()["run"])
            while not (d:=digest())["counts"]["conflicts"] and time.monotonic()-t0<35:
                time.sleep(.1)
            assert d["counts"]["tasks"]==2 and d["counts"]["conflicts"]==1
            assert store.worker.poll() is None
            trace={x["run"]:x for x in d["items"]}
            for run,body in zip(runs,(body_one,body_two)):
                assert trace[run]["notice_sha256"]==sha256(body.encode()).hexdigest()
                assert trace[run]["source_sha256"]==sha256(body.splitlines()[1].encode()).hexdigest()
            report=page.request.get(root).json()
            assert not report["changes"] and report["project"]["fields"]==before
            assert {x["run"] for x in report["events"] if x["step"]=="model_result"}==set(runs)
            page.goto(server.origin)
            page.get_by_role("button",name="Research",exact=True).click()
            expect(page.locator("#research-meta")).to_contain_text("2 open / 2 tasks")
            page.get_by_text("View notice receipt",exact=True).first.click()
            expect(page.locator("#research-items")).to_contain_text(trace[runs[1]]["source_sha256"])
            page.locator("#research-filter [name=kind]").select_option("conflicts")
            expect(page.locator("#research-items")).to_contain_text("Two different proposed dates")
            page.get_by_text("Review earlier receipt",exact=True).click()
            expect(page.locator("#research-items")).to_contain_text(trace[runs[0]]["notice_sha256"])
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            if target:=os.getenv("REVISION_RESEARCH_SCREENSHOT"):
                page.screenshot(path=target,full_page=True)
            resp=page.request.post(root+"/review",headers=hdr,data={"run":runs[0],"outcome":"recorded","note":"Synthetic operator reviewed."})
            assert resp.ok,resp.text()
            assert [x["run"] for x in digest("?status=archived")["items"]]==runs[:1]
            assert len(digest("?kind=conflicts")["items"])==1
            store.close()
            store.worker=None
            store.start_worker()
            t1=time.monotonic()
            time.sleep(1.2)
            assert store.worker.poll() is None and digest()["counts"]["tasks"]==2
            assert not page.request.get(root).json()["changes"]
            page.get_by_role("button",name="Workspace agenda",exact=True).click()
            page.get_by_role("button",name="Research brief",exact=True).click()
            dialog=page.get_by_role("dialog",name="Workspace research brief")
            expect(dialog).to_contain_text("Registered calendar dates")
            expect(dialog).to_contain_text("Second project")
            expect(dialog).to_contain_text("Unconfirmed research candidates")
            expect(dialog).to_contain_text("1 open of 2 receipts")
            with page.expect_download() as export:
                dialog.get_by_role("button",name="Download brief JSON",exact=True).click()
            download=export.value
            assert download.suggested_filename=="revision-watch-research-brief.json"
            with open(download.path(),encoding="utf-8") as file:
                brief=json.load(file)["snapshot"]
            assert brief["registered_calendar"]["total_projects"]==2
            assert brief["registered_calendar"]["upcoming"][0]["registered_at"]==another
            assert brief["unconfirmed_research"]["historical_disagreements"]==1
            assert brief["unconfirmed_research"]["open_receipts"]==1
            assert not js and not other_requests
            print(json.dumps(dict(binary="pinned",model_sha_pinned=True,
                supervised_natural_language_runs=len(runs),research_tasks=2,conflicts=1,
                independently_hashed_original_lines=True,archive_and_restart_persist=True,
                model_runs=2,actual_calendar_writes=0,elapsed_to_digest_s=round(t1-t0,3),
                workspace_brief_export_verified=True,chromium=browser.version,mobile_css_px=380,js_errors=js,non_local_page_requests=other_requests)))
            browser.close()
    finally:
        store.close(); server.shutdown(); server.server_close(); fixture.doCleanups()

if __name__=="__main__":
    main()
