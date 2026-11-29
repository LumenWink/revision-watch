"""Reproduce a real unattended change through an optionally authenticated local publisher."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from agent import SOURCE
from source_trust import ISSUED_REVISION, seal


def case(args, workspace, deps, credential_dir):
    base = [sys.executable, str(root / "agent.py"), "--workspace", str(workspace)]
    proof_args = []
    if args.signed:
        key_file = Path(credential_dir) / "synthetic-publisher.key"
        key_file.touch(mode=0o600)
        key_file.write_bytes(os.urandom(32))
        key = key_file.read_bytes()
        proof_args = ["--source-key", str(key_file)]
    subprocess.run(base + ["init"] + proof_args, check=True)
    before = json.loads(subprocess.check_output(base + ["status"], text=True))
    print(json.dumps(dict(step="baseline", registry=before)), flush=True)
    notice = (root / "demo/official-notice.txt").read_bytes()

    def deliver(name, contents, actor):
        staging = workspace / "inbox" / ".publisher-staging"
        staging.write_bytes(contents)
        staging.replace(workspace / "inbox" / (name + ".notice.txt"))
        print(json.dumps(dict(step="fixture_delivered", actor=actor)), flush=True)

    with subprocess.Popen(base + ["watch", "--idle-seconds", "2",
            "--binary", str(deps / "runtime/build/bin/llama-cli"), "--model", str(deps / "model.gguf")]
            + proof_args, stdout=subprocess.PIPE, text=True) as proc:
        committed = None
        rejected_unsigned = False
        try:
            for line in proc.stdout:
                print(line, end="", flush=True)
                event = json.loads(line)
                if event["step"] == "watch_ready":
                    deliver("publisher", notice, "unverified synthetic input" if args.signed else "synthetic publisher")
                if event["step"] == "hold" and args.signed and event["reason"] == "source_authentication_required":
                    rejected_unsigned = True
                    deliver("publisher-confirmed",
                            seal(key, SOURCE, notice, valid_until=int(time.time()) + 300,
                                 purpose=ISSUED_REVISION), "synthetic enrolled publisher")
                if event["step"] == "committed":
                    committed = event
            if proc.wait(timeout=5) != 0 or committed is None or (args.signed and not rejected_unsigned):
                raise SystemExit("Replay did not match its expected authenticated and committed states.")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
    after = json.loads(subprocess.check_output(base + ["status"], text=True))
    expected = {**before, "fellowship-round-a": [2, "2026-12-10T09:00:00+00:00"]}
    if after != expected:
        raise SystemExit("Registry diff does not match the predeclared scope.")
    print(json.dumps(dict(step="verified_registry", registry=after, run=committed["run"],
                          rejected_unsigned=rejected_unsigned,
                          unchanged=[key for key in before if before[key] == after[key]])))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", type=Path, required=True, help="New, empty demo workspace")
    cli.add_argument("--deps", type=Path, default=root / "run/deps")
    cli.add_argument("--signed", action="store_true", help="Require a synthetic authenticated publisher")
    args = cli.parse_args()
    workspace = args.workspace.resolve()
    if workspace.exists() and (not workspace.is_dir() or any(workspace.iterdir())):
        cli.error("Use a new, empty sandbox; replay never clears existing data.")
    with tempfile.TemporaryDirectory(prefix="revision-watch-synthetic-key-") as temp:
        case(args, workspace, args.deps.resolve(), temp)


if __name__ == "__main__":
    main()
