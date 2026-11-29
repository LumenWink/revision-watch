"""Run one deterministic real structured sandbox write via the normal worker and local CLI."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from console_core import Store
import decision_feed as feed

def replay():
    with tempfile.TemporaryDirectory(prefix="rw-structured-lab-") as t:
        temp=Path(t)
        workspace=temp/"workspace"
        app=subprocess.Popen([sys.executable,"console_server.py","--workspace",str(workspace),
            "--binary",str(temp/"no-model-binary"),"--model",str(temp/"no-model-file")],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            assert app.stdout.readline().startswith("Revision Watch private console: http://127.0.0.1:")
            store=Store(workspace)
            start=datetime.now(timezone.utc).replace(microsecond=0)+timedelta(days=12)
            old=start.isoformat()
            new=(start+timedelta(days=4)).isoformat()
            spec=lambda mode:{"name":"Synthetic methods lab "+mode,"source":"Controlled lab publisher","mode":mode,
                "fields":[{"label":"Methods bursary","field":"application deadline","baseline":old},
                          {"label":"Methods bursary","field":"interview date","baseline":old}]}
            project=store.create(spec("sandbox")); p=project["id"]; f=project["fields"][0]["id"]
            store.permissions(p,True)
            strict=store.create(spec("strict")); store.permissions(strict["id"],True)
            assert strict["review_only"]
            binary_cmd=[sys.executable,"console_core.py","--root",str(workspace)]
            def cli(*a):
                return subprocess.check_output([*binary_cmd,*map(str,a)],cwd=ROOT,text=True)
            key=secrets.token_bytes(32); keyfile=temp/"fixture-authority.key"
            keyfile.write_bytes(key); keyfile.chmod(0o600)
            cli("structured-enroll",p,f,keyfile)
            blocked=subprocess.run([*binary_cmd,"structured-enroll",strict["id"],strict["fields"][0]["id"],str(keyfile)],
                                   cwd=ROOT,capture_output=True,text=True)
            assert blocked.returncode!=0 and "only for an enabled synthetic sandbox field" in blocked.stderr
            now=int(time.time())
            s=dict(project=p,field=f,seq=1,prev=None,decision="board/minutes-311",version=1,
                   status="approved",op="extend_deadline",old=old,new=new,revision=1,issued_at=now,
                   effective_at=now+1,expires_at=now+60)
            def publish(x):
                packet=feed.seal(key,x)
                d=temp/"head.rw-decision"
                d.write_bytes(packet)
                r=json.loads(cli("structured-ingest",d))
                assert r["digest"]==sha256(packet).hexdigest()
                return r,sha256(packet.partition(b"\n")[2]).hexdigest()
            allowed,_=publish(s)
            assert allowed["state"]=="observed" and not store.detail(p)["changes"]
            time.sleep(max(.05,now+1.1-time.time()))
            s.update(seq=2,prev=allowed["digest"],version=2,status="active",issued_at=int(time.time()))
            pending,body=publish(s)
            assert pending["state"]=="pending"
            until=time.monotonic()+6
            while time.monotonic()<until:
                d=store.detail(p)
                if d["changes"]:
                    break
                time.sleep(.08)
            [w]=d["changes"]
            replay_result,_=publish(s)
            assert replay_result["reason"]=="duplicate"
            assert w["field_id"]==f and w["current"]==new and w["previous"]==old and w["sha256"]==body
            assert d["project"]["fields"][1]["current"]==old
            assert store.detail(strict["id"])["changes"]==[] and not any(e["step"]=="model_started" for e in d["events"])
            print(json.dumps({"result":"pass","actual_business_writes_in_sandbox":len(d["changes"]),
              "actual_business_writes_in_verified_project":0,"matching_canonical_evidence_sha256":body,
              "sandbox_neighbors_unchanged":True,"model_used_by_structured_channel":False,
              "duplicate_admission":replay_result["reason"],"decision_history":json.loads(cli("structured-status",p,f))},indent=2))
        finally:
            app.send_signal(signal.SIGINT)
            app.wait(timeout=10)

if __name__=="__main__":
    replay()
