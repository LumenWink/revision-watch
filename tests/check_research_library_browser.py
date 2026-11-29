"""Opt-in local HTTP/Chromium qualification of the actual research-library UI."""
from datetime import datetime,timedelta
from hashlib import file_digest,sha256
import json
import os
from pathlib import Path
import threading

from playwright.sync_api import expect,sync_playwright
from console_server import PrivateConsoleServer
from test_finality import FinalityFixture


def main():
    fx=FinalityFixture()
    fx.setUp(); s=fx.s
    with s.binary.open("rb") as f:
        assert file_digest(f,"sha256").hexdigest()=="cd80a8dbfc50e56151333560101e9a54239f10edc32c26ef55b5fbcf558de18a"
    with s.model.open("rb") as f:
        assert file_digest(f,"sha256").hexdigest()=="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
    s.enable_strict_review_preview()
    s.start_worker()
    server=PrivateConsoleServer(s)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["REVISION_CHROMIUM"],headless=True,
                args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu","--disable-background-networking"])
            page=browser.new_page(viewport={"width":390,"height":920},is_mobile=True,has_touch=True)
            errors=[]; non_local=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(server.origin+"/")
                       else (non_local.append(r.request.url),r.abort()))
            prefix=server.origin+"/api/projects/"+fx.pid
            other=s.create({"name":"Unrelated project","source":"Other","mode":"strict","fields":[
                {"label":"Separate", "field":"meeting time","baseline":fx.old}]})
            token=page.request.get(server.origin+"/api/session").json()["csrf_token"]
            hdr={"X-Revision-CSRF":token,"Origin":server.origin}
            assert page.request.get(prefix+"/library").status==403
            assert page.request.post(prefix+"/library",data={"items":[]}).status==403
            assert page.request.get(prefix+"/library?offset=1&offset=2",headers=hdr).status==400
            later=(datetime.fromisoformat(fx.new)+timedelta(days=1)).isoformat()
            first=("# Public material\r\nBudget Review meeting time is scheduled for "+fx.new+".\r\n"
                   "![Illustration](https://example.invalid/private-render-check.png)\r\n").encode("utf-8-sig")
            second=("Second source context.\nBudget Review meeting time is scheduled for "+later+".\n").encode()
            baseline=s.detail(fx.pid)["project"]["fields"]
            click=lambda x:page.get_by_role("button",name=x,exact=True).click(timeout=10000)
            page.goto(server.origin)
            click("Research library")
            click("Import notes")
            dlg=page.get_by_role("dialog",name="Import unverified research")
            dlg.locator("[name=source]").select_option("public")
            dlg.locator("[name=files]").set_input_files([
                {"name":"public-note.md","mimeType":"text/markdown","buffer":first},
                {"name":"independent.txt","mimeType":"text/plain","buffer":second}])
            click("Save as unverified")
            rows=page.locator("#library-items")
            expect(rows).to_contain_text("public-note.md")
            expect(rows).to_contain_text("independent.txt")
            expect(rows.get_by_text("Research ready",exact=True)).to_have_count(2,timeout=25000)
            api=page.request.get(prefix+"/library",headers=hdr).json()
            items={x["name"]:x for x in api["items"]}
            first_id=items["public-note.md"]["id"]
            assert items["public-note.md"]["sha256"]==sha256(first).hexdigest()
            first_detail=page.request.get(prefix+"/library-item?id="+first_id,headers=hdr).json()
            assert first_detail["text"].encode()==first
            assert first_detail["findings"][0]["line_sha256"]==sha256(first.decode("utf-8").splitlines()[1].encode()).hexdigest()
            assert first_detail["trust"]=="unverified" and first_detail["write_authority"] is False
            assert page.request.get(server.origin+"/api/projects/"+other["id"]+"/library-item?id="+first_id,headers=hdr).status==404
            # Narrow exact display to one format.
            page.locator("#library-filter [name=kind]").select_option("md")
            expect(rows).not_to_contain_text("independent.txt")
            click("View note")
            note=page.get_by_role("dialog",name="Unverified research note")
            expect(note).to_contain_text(items["public-note.md"]["sha256"])
            expect(note.locator(".library-original")).to_contain_text("example.invalid")
            assert not note.locator(".library-original img, .library-original a").count()
            with page.expect_download() as dl:
                click("Download Markdown")
            data=Path(dl.value.path()).read_text()
            assert "**Unverified research only.**" in data and items["public-note.md"]["sha256"] in data
            assert first_detail["findings"][0]["line_sha256"] in data and dl.value.suggested_filename.endswith(".md")
            click("Mark checked")
            expect(note).to_contain_text("Checked by operator")
            click("Archive note")
            expect(note).to_contain_text("Archived")
            click("Close")
            page.locator("#library-filter [name=kind]").select_option("")
            click("Import notes")
            dlg.locator("[name=method]").select_option("paste")
            dlg.locator("[name=source]").select_option("public")
            dlg.locator("[name=name]").fill("public-note.md")
            dlg.locator("[name=text]").fill("Updated context.\nBudget Review meeting time was provisionally listed at "+later+".")
            click("Save as unverified")
            expect(rows).to_contain_text("Revision 2")
            history=page.request.get(prefix+"/library?query=public-note",headers=hdr).json()
            revised=next(x for x in history["items"] if x["revision"]==2)
            prior=page.request.get(prefix+"/library-item?id="+revised["id"],headers=hdr).json()
            assert prior["previous_id"]==first_id and prior["previous_sha256"]==items["public-note.md"]["sha256"]
            page.locator("#library-filter [name=query]").fill(revised["sha256"][:15])
            click("Search")
            expect(rows.get_by_role("button",name="View note")).to_have_count(1)
            click("View note")
            expect(note).to_contain_text("Revision 2")
            click("Open previous revision")
            expect(note).to_contain_text("Revision 1")
            click("Close")
            if target:=os.getenv("REVISION_LIBRARY_SCREENSHOT"):
                page.screenshot(path=target,full_page=True)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            click("Workspace agenda")
            click("Research brief")
            brief=page.get_by_role("dialog",name="Workspace research brief")
            expect(brief).to_contain_text("Unverified research library")
            expect(brief).to_contain_text("Registered calendar dates")
            with page.expect_download() as export:
                click("Download latest brief Markdown")
            bundle=Path(export.value.path()).read_text()
            assert "## Registered schedule: next seven days" in bundle and "## Unverified library research" in bundle
            assert "independent.txt" in bundle and items["independent.txt"]["sha256"] in bundle
            assert export.value.suggested_filename=="revision-watch-research-brief.md"
            assert not errors and not non_local,(errors,non_local)
            final=s.detail(fx.pid)
            assert final["project"]["fields"]==baseline and not final["changes"]
            assert s.worker.poll() is None
            print(json.dumps(dict(scope_isolation=True,valid_batch_utf8_byte_provenance=True,revision_link=True,project_calendar_writes=0,
                workspace_markdown=True,source_status_checked_and_archived=True,forced_plain_text=True,safe_export=True,search_and_format_filter=True,
                chromium=browser.version,mobile_css_px=390,js_errors=errors,non_local_page_requests=non_local)))
            browser.close()
    finally:
        s.close();server.shutdown();server.server_close();fx.doCleanups()

if __name__=="__main__":
    main()
