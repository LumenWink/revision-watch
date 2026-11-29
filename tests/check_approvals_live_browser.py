"""Opt-in real pinned model HTTP/browser smoke. Requires locally installed Playwright + Chromium."""
import hashlib
import json
import os
import threading

from playwright.sync_api import expect, sync_playwright

from approval_fixture import register
from console_server import PrivateConsoleServer
from test_finality import FinalityFixture


def main():
    fixture=FinalityFixture()
    fixture.setUp()
    server=PrivateConsoleServer(fixture.s)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        s=fixture.s; pid=fixture.pid; field=fixture.f
        assert s.app_ready()
        with open(s.model,"rb") as f: assert hashlib.file_digest(f,"sha256").hexdigest()=="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
        with open(s.binary,"rb") as f: assert hashlib.file_digest(f,"sha256").hexdigest()=="cd80a8dbfc50e56151333560101e9a54239f10edc32c26ef55b5fbcf558de18a"
        body=fixture.notice()
        envelope=fixture.dual(body)
        held=s.ingest(pid,field,envelope)["run"]
        s._run(s._claim())
        active=register(s,pid,field,fixture.old,fixture.new,reference="minutes/independent-decision")
        archived=register(s,pid,field,fixture.old,fixture.new,reference="minutes/old-withdrawn")
        s.revoke_approval(pid,archived["id"])
        assert s.archive_approvals(pid)==1
        assert not s.detail(pid)["changes"]
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ["REVISION_CHROMIUM"],headless=True,
                args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu","--disable-background-networking"])
            for width,mobile in ((1280,False),(360,True)):
                page=browser.new_page(viewport={"width":width,"height":900},is_mobile=mobile,has_touch=mobile)
                remote_requests=[]
                page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(server.origin+"/") else
                           (remote_requests.append(r.request.url),r.abort()))
                errors=[]; page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(server.origin)
                click=lambda title:page.get_by_role("button",name=title,exact=True).click(timeout=7000)
                click("Approvals")
                expect(page.locator("#approval-items")).to_contain_text("minutes/independent-decision")
                expect(page.locator("#approval-items")).to_contain_text("minutes/old-withdrawn")
                page.locator("#approval-filter [name=status]").select_option("archived")
                expect(page.locator("#approval-items")).not_to_contain_text("minutes/independent-decision")
                expect(page.locator("#approval-items")).to_contain_text("Archived")
                click("View evidence")
                dlg=page.get_by_role("dialog",name="Approval evidence")
                expect(dlg).to_contain_text(archived["sha256"])
                expect(dlg).to_contain_text("operator-recorded claim")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                click("Close")
                page.locator("#approval-filter [name=status]").select_option("all")
                page.locator("#approval-filter [name=q]").fill(active["sha256"][:12])
                click("Search")
                expect(page.locator("#approval-items")).not_to_contain_text("minutes/old-withdrawn")
                expect(page.locator("#approval-items")).to_contain_text("minutes/independent-decision")
                click("Needs review")
                page.get_by_text("View evidence and trace",exact=True).click()
                click("Check approval match")
                expect(page.get_by_role("dialog",name="Approval match")).to_contain_text("matches a currently active approval")
                click("View approval evidence")
                expect(page.get_by_role("dialog",name="Approval evidence")).to_contain_text(active["sha256"])
                click("Close")
                assert not s.detail(pid)["changes"] and not errors and not remote_requests
                page.close()
                print(json.dumps(dict(width=width,browser=browser.version,archive_filter=True,sha_search=True,
                    matches_baseline=True,does_not_replay=True,remote_browser_requests=remote_requests,js_errors=errors)),flush=True)
            new=s.ingest(pid,field,envelope)["run"]
            assert new!=held
            s._run(s._claim())
            [committed]=s.detail(pid)["changes"]
            assert committed["run"]==new
            page=browser.new_page(viewport={"width":1280,"height":800})
            page.goto(server.origin)
            page.get_by_text("View change receipt",exact=True).click()
            page.get_by_role("button",name="View approval match",exact=True).click()
            expect(page.get_by_role("dialog",name="Approval match")).to_contain_text("This revision used the recorded approval.")
            expect(page.get_by_role("dialog",name="Approval match")).to_contain_text("minutes/independent-decision")
            if target:=os.getenv("REVISION_APPROVAL_SCREENSHOT"):
                page.screenshot(path=target)
            print(json.dumps(dict(real_committed_approval_visible=True,final_date=committed["current"],
                browser_version=browser.version)),flush=True)
            browser.close()
    finally:
        server.shutdown(); server.server_close(); fixture.doCleanups()


if __name__=="__main__":
    main()
