"""Reproduce one real, in-flight workspace stop, including a restart."""
import argparse
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time

root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--workspace",type=Path,required=True,help="An empty sandbox, never the successful-run workspace")
p.add_argument("--deps",type=Path,default=root/"run/deps")
a=p.parse_args()
s=a.workspace.resolve()
deps=a.deps.resolve()
if s.exists() and (not s.is_dir() or any(s.iterdir())):
    p.error("Use an empty sandbox; this check does not clear or reset an existing one.")
command=[sys.executable,str(root/"agent.py"),"--workspace",str(s)]
model=["--binary",str(deps/"runtime/build/bin/llama-cli"),
       "--model",str(deps/"model.gguf")]

def call(*args):
    return subprocess.check_output(command+list(args),text=True,timeout=8)

def put(name,content):
    waiting=s/"inbox"/("."+name)
    waiting.write_text(content)
    waiting.replace(s/"inbox"/(name+".notice.txt"))

def show(event):
    print(json.dumps(event,sort_keys=True),flush=True)

def until(proc,step):
    end=time.monotonic()+8
    with selectors.DefaultSelector() as sel:
        sel.register(proc.stdout,selectors.EVENT_READ)
        while time.monotonic()<end and sel.select(max(0,end-time.monotonic())):
            data=proc.stdout.readline()
            if not data: break
            event=json.loads(data)
            show(event)
            if event["step"]==step: return event
    raise RuntimeError("Live step missing: "+step)

def main():
    call("init")
    before=json.loads(call("status"))
    show(dict(step="registry_before_stop_replay",registry=before))
    valid=(root/"demo/official-notice.txt").read_text()
    with subprocess.Popen(command+["watch"]+model,stdout=subprocess.PIPE,bufsize=0) as watcher:
        try:
            until(watcher,"watch_ready")
            put("a-active",valid)
            started=until(watcher,"model_started")
            os.kill(started["pid"],0)
            put("b-queued",valid.replace("12-10T","12-11T"))
            show(dict(step="queued_file_arrived",inference_pid=started["pid"]))
            stop=json.loads(call("emergency-stop"))
            show(stop)
            cancelled=until(watcher,"cancelled")
            until(watcher,"watch_paused")
            if (stop["step"],cancelled["worker_exit_code"],cancelled["verified_worker_exit"]) != (
                    "stop_accepted",-9,True):
                raise RuntimeError("This attempt did not interrupt genuine in-flight inference.")
            try:
                os.killpg(started["pid"],0)
            except ProcessLookupError:
                pass
            else:
                raise RuntimeError("Model process group remains alive.")
            if watcher.wait(timeout=5) != 0:
                raise RuntimeError("Watcher did not exit cleanly.")
        finally:
            if watcher.poll() is None:
                watcher.terminate()
                watcher.wait(timeout=5)
    restart=[json.loads(line) for line in call("watch","--idle-seconds","1",*model).splitlines()]
    for event in restart:
        show(event)
    if [e["step"] for e in restart] != ["watch_paused"] or json.loads(call("status")) != before:
        raise RuntimeError("Restart did not preserve the frozen registry.")
    if not (s/"inbox/b-queued.notice.txt").is_file():
        raise RuntimeError("The queued input did not remain available for inspection.")
    show(dict(step="verified_stop",worker_group_absent=True,registry_unchanged=True,
              queued_input_remains=True,restart_stayed_paused=True,
              run=stop["run"],measured_accepted_to_group_exit_ms=cancelled["stop_to_exit_ms"]))

if __name__=="__main__":
    main()
