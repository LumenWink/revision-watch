"""Inject a synthetic publisher event after the offline watcher is ready."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("--workspace", type=Path, required=True, help="New, empty demo workspace")
cli.add_argument("--deps", type=Path, default=root / "run/deps")
args = cli.parse_args()
workspace = args.workspace.resolve()
deps = args.deps.resolve()
if workspace.exists() and (not workspace.is_dir() or any(workspace.iterdir())):
    cli.error("Use a new, empty sandbox; replay never clears existing data.")
base = [sys.executable, str(root / "agent.py"), "--workspace", str(workspace)]
subprocess.run(base + ["init"], check=True)
before = json.loads(subprocess.check_output(base + ["status"], text=True))
print(json.dumps(dict(step="baseline", registry=before)), flush=True)
with subprocess.Popen(base + ["watch", "--idle-seconds", "2",
        "--binary", str(deps / "runtime/build/bin/llama-cli"), "--model", str(deps / "model.gguf")],
        stdout=subprocess.PIPE, text=True) as proc:
    committed = None
    try:
        for line in proc.stdout:
            print(line, end="", flush=True)
            event = json.loads(line)
            if event["step"] == "watch_ready":
                staging = workspace / "inbox" / ".publisher-staging"
                shutil.copyfile(root / "demo/official-notice.txt", staging)
                staging.replace(workspace / "inbox" / "publisher.notice.txt")
                print(json.dumps(dict(step="fixture_delivered", actor="synthetic publisher")), flush=True)
            if event["step"] == "committed":
                committed = event
        if proc.wait(timeout=5) != 0 or committed is None:
            raise SystemExit("Replay did not commit. Review the recorded status and registry.")
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
after = json.loads(subprocess.check_output(base + ["status"], text=True))
expected = {**before, "fellowship-round-a": [2, "2026-12-10T09:00:00+00:00"]}
if after != expected:
    raise SystemExit("Registry diff does not match the predeclared scope.")
print(json.dumps(dict(step="verified_registry", registry=after,
                      run=committed["run"], unchanged=[key for key in before if before[key] == after[key]])))
