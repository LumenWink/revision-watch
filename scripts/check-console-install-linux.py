#!/usr/bin/env python3
"""Measure first boot from pinned staged archives, and offline warm/failure paths."""
from __future__ import annotations

import argparse
import http.client
import json
import os
import platform
import re
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / "scripts" / "start-console-linux.sh"
URL_RE = re.compile(r"Revision Watch private console: (http://127\.0\.0\.1(?::[0-9]+)?/)")


def launch(args, env, expect_ready=True, sample=False):
    start = time.perf_counter()
    proc = subprocess.Popen([str(START), *map(str, args)], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, bufsize=0, env=env, cwd=ROOT)
    transcript = b""
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ)
            until = start + 30
            match = None
            while time.perf_counter() < until:
                if not sel.select(.3):
                    continue
                block = os.read(proc.stdout.fileno(), 8192)
                transcript += block
                match = URL_RE.search(transcript.decode("utf-8", errors="replace"))
                if not block or match:
                    break
            assert match, transcript.decode("utf-8", errors="replace")
        parsed = urlsplit(match[1])
        port = parsed.port or 80
        seconds_to_url = time.perf_counter() - start

        def req(method, path, data=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            headers = {} if data is None else {
                "Content-Type": "application/json", "Origin": match[1].rstrip("/"),
                "X-Revision-CSRF": session["csrf_token"],
            }
            try:
                conn.request(method, path, None if data is None else json.dumps(data), headers)
                response = conn.getresponse()
                payload = response.read()
                assert response.status == 200, (response.status, payload)
                return json.loads(payload) if path.startswith("/api") else payload
            finally:
                conn.close()

        assert b"Revision Watch" in req("GET", "/")
        session = req("GET", "/api/session")
        assert session["projects"] == [], "This timing check requires a fresh empty state."
        project = req("POST", "/api/console/example", {})["project"]
        p = "/api/projects/" + project["id"]
        data = req("GET", p)
        assert data["model_ready"] is expect_ready
        time_to_api = time.perf_counter() - start
        model_seconds = None
        if sample:
            start_run = time.perf_counter()
            queued = req("POST", p + "/sample", {"scenario": "issued", "field_id": project["fields"][0]["id"]})
            assert queued["state"] == "queued", queued
            until = start_run + 45
            while time.perf_counter() < until:
                view = req("GET", p)
                if any(x["run"] == queued["run"] for x in view["changes"]):
                    model_seconds = time.perf_counter() - start_run
                    assert [x["revision"] for x in view["project"]["fields"]] == [2, 1]
                    break
                time.sleep(.08)
            assert model_seconds is not None, req("GET", p)
        return {"seconds_to_console_url": round(seconds_to_url, 3),
                "seconds_to_readiness_response": round(time_to_api, 3),
                "fixture_seconds_to_verified_model_write": None if model_seconds is None else round(model_seconds, 3),
                "model_ready": data["model_ready"],
                "setup_transcript": transcript.decode("utf-8", errors="replace").splitlines()}
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        try:
            proc.communicate(timeout=7)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()


def check(cache):
    with tempfile.TemporaryDirectory(prefix="revision-watch-install-proof-") as directory:
        scratch = Path(directory)
        sandbox_bin = scratch / "bin"
        sandbox_bin.mkdir()
        curl_audit = scratch / "curl-attempt"
        curl_stub = sandbox_bin / "curl"
        curl_stub.write_text('#!/bin/sh\nprintf attempted > "$RW_TEST_CURL_AUDIT"\nexit 90\n')
        curl_stub.chmod(0o700)
        env = os.environ.copy()
        env["PATH"] = str(sandbox_bin) + os.pathsep + env.get("PATH", "")
        env["RW_TEST_CURL_AUDIT"] = str(curl_audit)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        deps = scratch / "fresh deps"
        deps.mkdir()
        for name in ("runtime.zip", "model.gguf"):
            shutil.copyfile(cache / name, deps / name)
        assert not (deps / "runtime").exists()
        prepared = launch(["--bootstrap-offline", "--deps-dir", deps, "--workspace", scratch / "fresh state"], env,
                          sample=True)
        assert all(any(line.startswith("Verified existing " + name) for line in prepared["setup_transcript"])
                   for name in ("runtime.zip", "model.gguf"))
        assert (deps / "runtime" / "build" / "bin" / "llama-cli").is_file()
        assert not (scratch / "warm state").exists()
        warm = launch(["--deps-dir", deps, "--workspace", scratch / "warm state"], env)
        assert all("Verified existing" not in line for line in warm["setup_transcript"])
        cached_fallback = launch(["--bootstrap", "--deps-dir", deps, "--workspace", scratch / "cached bootstrap state"], env)
        assert all(any(line.startswith("Verified existing " + name) for line in cached_fallback["setup_transcript"])
                   for name in ("runtime.zip", "model.gguf"))
        missing = scratch / "missing deps"
        preview = launch(["--deps-dir", missing, "--workspace", scratch / "preview state"], env, expect_ready=False)
        assert any("no downloads will occur" in line for line in preview["setup_transcript"])
        # Neither missing nor malformed local archives can start offline
        # setup or trigger the staged curl guard.
        broken = scratch / "broken deps"
        broken.mkdir()
        (broken / "runtime.zip").write_bytes(b"invalid test archive\n")
        denied_bootstrap = subprocess.run([str(START), "--bootstrap-offline", "--deps-dir", str(broken),
                                           "--workspace", str(scratch / "denied state")],
                                          cwd=ROOT, env=env, text=True, capture_output=True, timeout=5)
        assert denied_bootstrap.returncode == 3, denied_bootstrap
        assert "missing or checksum mismatch" in denied_bootstrap.stderr
        assert not (scratch / "denied state").exists()
        assert not curl_audit.exists()
        return {"host": platform.platform(), "python": platform.python_version(),
                "staged_first_install_clean_dependency_and_state_dirs": prepared,
                "warm_runtime_new_empty_state": warm,
                "network_opt_in_mode_with_complete_cache_no_download": cached_fallback,
                "missing_runtime_no_download": preview,
                "invalid_offline_archive_blocks_start": True,
                "curl_sentinel_attempted": False,
                "fresh_network_download_run": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="Directory containing verified runtime.zip and model.gguf.")
    args = parser.parse_args()
    print(json.dumps(check(args.cache.resolve()), indent=2))
