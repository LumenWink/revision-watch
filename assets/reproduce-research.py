"""Controlled, fully local competition workflow. Names and dates are synthetic."""
import json
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from hashlib import sha256

repo=Path(sys.argv[1]).resolve(); deps=Path(sys.argv[2]).resolve(); out=Path(sys.argv[3]).resolve()
out.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(repo))
from console_core import Store
import research_library as L, research_brief as B, note_inbox

def wait(fn,timeout=60):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        val=fn()
        if val:return val
        time.sleep(.08)
    raise AssertionError("Timed out awaiting persisted research")

fixtures={
 "Harbour Code Challenge": {
  "field":"submission deadline","baseline":"2027-02-02T16:00:00Z",
  "docs":{
   "organizer.txt":"Harbour Code Challenge submission deadline is 2027-02-09T16:00:00Z.\nHarbour Code Challenge eligibility requires a short methods note.\n",
   "community.md":"# Community roundup (synthetic)\n\nHarbour Code Challenge submission deadline is 2027-02-10T16:00:00Z.\n"}},
 "Juniper Design Invitational":{
  "field":"registration deadline","baseline":"2027-01-12T10:00:00Z",
  "docs":{"schedule.txt":"Juniper Design Invitational registration deadline is 2027-01-13T10:00:00+02:00.\nJuniper Design Invitational has reopened.\n"}},
 "Bay Methods Exchange":{
  "field":"application deadline","baseline":"2027-03-11T12:00:00Z",
  "docs":{"working.md":"# Methods exchange memo (synthetic)\n\nBay Methods Exchange application deadline is 2027-03-12.\nBay Methods Exchange eligibility requires an abstract.\n"}}
}
with tempfile.TemporaryDirectory() as data:
    ws=Path(data)/"workspace"
    srv=subprocess.Popen([sys.executable,"console_server.py","--workspace",str(ws),
          "--binary",str(deps/"runtime/build/bin/llama-cli"),"--model",str(deps/"model.gguf")],cwd=repo,
          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    try:
        assert srv.stdout.readline().startswith("Revision Watch private console: http://127.0.0.1:")
        st=Store(ws); projects={}
        def deposit(folder,filename,body):
            raw=body.encode("utf-8")
            (folder/(filename+".stage")).write_bytes(raw)
            (folder/(filename+".stage")).replace(folder/filename)
            return sha256(raw).hexdigest()
        for i,(name,spec) in enumerate(fixtures.items(),1):
            p=st.create({"name":name,"source":"Controlled test materials","mode":"strict","fields":[
               {"label":name,"field":spec["field"],"baseline":spec["baseline"]}]})
            assert p["review_only"]
            st.permissions(p["id"],True)
            inbox=Path(note_inbox.enable(st,p["id"])["inbox"])
            projects[name]=(p,inbox)
        start=time.monotonic(); arrivals=[]
        for idx,(name,spec) in enumerate(fixtures.items(),1):
            for filename,body in spec["docs"].items():
                digest=deposit(projects[name][1],filename,body)
                f=out/f"{idx}-{filename}"; f.write_text(body,encoding="utf-8")
                arrivals.append(dict(project=name,file=f.name,sha256=digest))
        def complete(p,minimum):
            docs=L.browse(st,p["id"])["items"]
            return docs if len(docs)==minimum and all(d["state"]=="ready" for d in docs) else None
        for name,spec in fixtures.items():
            wait(lambda:complete(projects[name][0],len(spec["docs"])))
        a_name=next(iter(fixtures));p,inbox=projects[a_name]
        newest="Harbour Code Challenge submission deadline is 2027-02-11T16:00:00Z.\nHarbour Code Challenge eligibility requires a short methods note.\n"
        newest_sha=deposit(inbox,"organizer.txt",newest)
        (out/"1-organizer-update.txt").write_text(newest,encoding="utf-8")
        arrivals.append(dict(project=a_name,file="1-organizer-update.txt",sha256=newest_sha))
        wait(lambda:complete(p,3))
        # Republish unchanged bytes. No duplicate archive, task, or source record should appear.
        deposit(inbox,"organizer.txt",newest)
        def aggregate_ready():
            view=B.latest(st)["snapshot"]
            return view if view and view["unconfirmed_research"].get("library",{}).get("ready")==5 else None
        brief=wait(aggregate_ready)
        time.sleep(1.2)
        inspected=[]; fields=[]
        for name,(p,_) in projects.items():
            p_d=st.detail(p["id"])
            assert not p_d["changes"]
            assert p_d["project"]["fields"][0]["current"]==p["fields"][0]["current"]
            fields.append({"project":name,"formal_value":p_d["project"]["fields"][0]["current"],
                "revision":p_d["project"]["fields"][0]["revision"]})
            for d in L.browse(st,p["id"])["items"]:
                r=L.detail(st,p["id"],d["id"]); r["fixture_project"]=name
                assert r["trust"]=="unverified" and sha256(r["text"].encode()).hexdigest()==r["sha256"]
                assert r["advisory"] in ("ALLOW","HOLD"),r["advisory"]
                for f in r["findings"]:
                    assert f["quote"]==r["text"].splitlines()[f["line"]-1] and sha256(f["quote"].encode()).hexdigest()==f["line_sha256"]
                inspected.append(r)
        assert len(inspected)==5
        updated=next(r for r in inspected if r["sha256"]==newest_sha)
        assert updated["revision"]==2 and updated["previous_sha256"] and updated["conflicts"]
        (out/"review-receipts.json").write_text(json.dumps(inspected,indent=2))
        (out/"brief.json").write_text(json.dumps(brief,indent=2))
        (out/"brief.md").write_text(L.workspace_markdown(st))
        (out/"run.json").write_text(json.dumps(dict(synthetic=True,projects=3,admitted_revisions=5,
            unchanged_duplicate_added=0,human_approvals_during_work=0,operator_work="initial scope enrollment and fixture supplier",
            formal_writes=0,exact_anchored_receipts=sum(bool(i["findings"]) for i in inspected),
            potential_disagreement_in_final_revision=len(updated["conflicts"]),arrivals=arrivals,
            formal_fields=fields,elapsed_seconds=round(time.monotonic()-start,3)),indent=2))
        print((out/"run.json").read_text())
    finally:
        if srv.poll() is None:
            srv.send_signal(signal.SIGINT)
            srv.wait(timeout=10)
