"""Run a disposable, real-model HTTP acceptance check. No Internet or browser required."""
import argparse
import base64
import http.client
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from console_core import Store
from console_server import PrivateConsoleServer
from source_trust import ISSUED_REVISION, seal


def wait_until(callback, secs=50, every=.035):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        value = callback()
        if value:
            return value
        time.sleep(every)
    raise AssertionError("Expected local event did not arrive before timeout.")


def check(directory, binary, model):
    store = Store(directory, binary, model, start_worker=True)
    try:
        with PrivateConsoleServer(store) as server:
            service = threading.Thread(target=server.serve_forever, daemon=True)
            service.start()

            def req(method, path, body=None, expected=200):
                connection = http.client.HTTPConnection(*server.server_address, timeout=6)
                headers = {}
                if body is not None:
                    headers = {"Content-Type": "application/json", "Origin": server.origin,
                               "X-Revision-CSRF": server.csrf}
                try:
                    connection.request(method, path, None if body is None else json.dumps(body), headers)
                    response = connection.getresponse()
                    raw = response.read()
                    assert response.status == expected, (response.status, raw)
                    return json.loads(raw) if path.startswith("/api") else raw
                finally:
                    connection.close()

            try:
                assert b"Revision Watch" in req("GET", "/")
                assert req("GET", "/app.js")
                assert req("GET", "/style.css")
                session = req("GET", "/api/session")
                assert session["projects"] == []
                sandbox = req("POST", "/api/console/example", {})["project"]
                assert req("POST", "/api/console/example", {})["project"]["id"] == sandbox["id"]
                assert sandbox["built_in"] and sandbox["mode"] == "sandbox"
                sb = "/api/projects/" + sandbox["id"]
                assert req("GET", sb)["model_ready"]
                strict = req("POST", "/api/projects", {
                    "name": "Independent local publisher test",
                    "mode": "strict",
                    "source": "Disposable publisher fixture",
                    "fields": [
                        {"label": "Meridian Fellowship", "baseline": "2026-12-05T09:00:00Z"},
                        {"label": "Meridian Registration", "baseline": "2026-12-07T09:00:00Z"},
                    ],
                }, 201)["project"]
                sp = "/api/projects/" + strict["id"]
                field = strict["fields"][0]["id"]
                assert not strict["enabled"]
                assert req("PATCH", sp, {"name": "Renamed local publisher test"})["project"]["id"] == strict["id"]
                req("POST", sp + "/permissions", {"enabled": True})
                unsigned = req("POST", sp + "/submit", {"field_id": field, "text": "Unverified copy."})
                assert unsigned["state"] == "held"
                malformed = req("POST", sp + "/signed", {
                    "field_id": field, "envelope_b64": base64.b64encode(b"unsigned input").decode("ascii"),
                })
                assert malformed["state"] == "held"
                body = ("The governing board approved and published the official deadline amendment today.\n"
                        "Meridian Fellowship submission deadline moved from 2026-12-05T09:00:00+00:00 "
                        "to 2026-12-08T09:00:00+00:00.\n").encode()
                # A disposable publisher uses the operator-controlled key outside HTTP.
                binding = ":".join(("revision-watch-console", strict["id"], field, strict["source"]))
                envelope = seal(store._key(strict["id"]), binding, body,
                                valid_until=int(time.time()) + 180, purpose=ISSUED_REVISION)
                queued = req("POST", sp + "/signed", {
                    "field_id": field, "envelope_b64": base64.b64encode(envelope).decode("ascii"),
                })
                assert queued["state"] == "queued", queued
                updated = wait_until(lambda: (d := req("GET", sp))["changes"] and d)
                assert updated["changes"][0]["run"] == queued["run"]
                assert updated["project"]["fields"][0]["revision"] == 2
                assert updated["project"]["fields"][1]["current"] == strict["fields"][1]["current"]
                replay = req("POST", sp + "/signed", {
                    "field_id": field, "envelope_b64": base64.b64encode(envelope).decode("ascii"),
                })
                assert replay["reason"] == "duplicate_ignored"
                absent_proof = req("POST", sb + "/sample", {
                    "scenario": "unsigned", "field_id": sandbox["fields"][0]["id"],
                })
                first = req("POST", sb + "/sample", {"scenario": "issued", "field_id": sandbox["fields"][0]["id"]})
                assert absent_proof["reason"] == "source_authentication_required"
                assert absent_proof["sha256"] == first["sha256"]
                second = req("POST", sb + "/sample", {"scenario": "issued", "field_id": sandbox["fields"][1]["id"]})
                assert first["state"] == second["state"] == "queued"
                wait_until(lambda: any(x["run"] == first["run"] and x["step"] == "model_started"
                                       for x in req("GET", sb)["events"]))
                assert req("POST", sb + "/stop", {})["paused"]
                final = wait_until(lambda: (d := req("GET", sb)) and
                                   any(x["run"] == first["run"] and x["state"] == "cancelled" for x in d["pending"]) and d)
                assert not final["changes"]
                assert any(x["run"] == second["run"] and x["state"] == "quarantined" for x in final["pending"])
                assert any(x["run"] == first["run"] and x.get("verified_worker_exit") for x in final["events"])
                recovered = req("POST", sb + "/recover", {})
                assert not recovered["paused"] and not recovered["enabled"]
                after = req("GET", sb)
                assert not after["changes"] and after["queue_count"] == 0
                assert [f["current"] for f in after["project"]["fields"]] == [f["current"] for f in sandbox["fields"]]
                return {"initial_onboarding": "empty_then_explicit_idempotent_sandbox",
                        "same_body": "unsigned_held_signed_queued",
                        "signed_import": "committed_target_only", "unverified_and_bad_envelope": "held",
                        "modified_project": "rename_only", "dedupe": "verified_duplicate_ignored",
                        "stop": "active_model_exit_confirmed_and_queued_sibling_quarantined",
                        "recovery": "writes_disabled_queue_not_replayed"}
            finally:
                server.shutdown()
                service.join()
    finally:
        store.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=REPO / "run/deps/runtime/build/bin/llama-cli")
    parser.add_argument("--model", type=Path, default=REPO / "run/deps/model.gguf")
    cfg = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="revision-watch-http-check-") as directory:
        print(json.dumps(check(Path(directory), cfg.binary, cfg.model), indent=2))
