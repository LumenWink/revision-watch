import base64
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from console_server import MAX_BODY, MAX_ENVELOPE, PrivateConsoleServer


class FakeStore:
    def console_state(self):
        return {"paused": False, "busy": False}

    def __init__(self):
        self.calls = []

    def list_projects(self):
        return [{"id": "fixture", "name": "Fixture"}]

    def detail(self, ident):
        if ident != "fixture":
            raise KeyError(ident)
        return {"project": {"id": ident}, "events": [], "queue_count": 0}

    def load_example(self):
        self.calls.append(("load_example",))
        return {"id": "example", "name": "Example workspace"}

    def create(self, spec):
        self.calls.append(("create", spec))
        return {"id": "new", "name": spec["name"]}

    def update(self, ident, spec):
        self.calls.append(("update", ident, spec))
        return {"id": ident, "name": spec["name"]}

    def permissions(self, ident, enabled, field_id=None):
        self.calls.append(("permissions", ident, enabled, field_id))
        return {"enabled": enabled}

    def submit(self, ident, text, field_id=None):
        self.calls.append(("submit", ident, text, field_id))
        return {"status": "held"}

    def ingest(self, ident, field_id, envelope, *, actor):
        self.calls.append(("ingest", ident, field_id, envelope, actor))
        return {"state": "held"}

    def sample(self, ident, scenario="issued", field_id=None):
        self.calls.append(("sample", ident, scenario, field_id))
        return {"queued": True}

    def stop(self, ident):
        self.calls.append(("stop", ident))
        return {"paused": True}

    def stop_all(self):
        self.calls.append(("stop_all",))
        return {"paused": True, "busy": False}

    def recover_all(self):
        self.calls.append(("recover_all",))
        return {"paused": False, "busy": False}

    def recover(self, ident):
        self.calls.append(("recover", ident))
        return {"paused": False}


class ConsoleHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        assets = Path(cls.temp.name)
        (assets / "index.html").write_text("<html>console fixture</html>", encoding="utf-8")
        (assets / "style.css").write_text("body{}", encoding="utf-8")
        (assets / "app.js").write_text("void 0;", encoding="utf-8")
        (assets / "private.txt").write_text("must not be served", encoding="utf-8")
        cls.store = FakeStore()
        cls.server = PrivateConsoleServer(cls.store, asset_dir=assets)
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.server_thread.join(timeout=3)
        cls.temp.cleanup()

    def setUp(self):
        self.store.calls.clear()

    def request(self, method, path, payload=None, headers=None, auth=False):
        req_headers = dict(headers or {})
        if auth:
            req_headers.setdefault("Origin", self.server.origin)
            req_headers.setdefault("X-Revision-CSRF", self.server.csrf)
        if isinstance(payload, dict):
            payload = json.dumps(payload)
            req_headers.setdefault("Content-Type", "application/json")
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request(method, path, payload, req_headers)
            response = conn.getresponse()
            body = response.read()
            return response.status, dict(response.getheaders()), body
        finally:
            conn.close()

    def status(self, *args, **kwargs):
        return self.request(*args, **kwargs)[0]

    def test_numeric_loopback_and_session_headers(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        code, headers, body = self.request("GET", "/api/session")
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertRegex(data["csrf_token"], r"^[A-Za-z0-9_-]{40,}$")
        self.assertEqual(data["projects"][0]["id"], "fixture")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_known_assets_only(self):
        self.assertEqual(self.status("GET", "/"), 200)
        self.assertEqual(self.status("GET", "/app.js"), 200)
        self.assertEqual(self.request("HEAD", "/style.css")[2], b"")
        for p in ("/private.txt", "/console/index.html", "/console/../private.txt", "/%70rivate.txt", "/api/projects/fixture/events", "/api/projects/fixture?x=1"):
            with self.subTest(p=p):
                self.assertEqual(self.status("GET", p), 404)

    def test_host_origin_fetch_checks_apply_even_to_session(self):
        self.assertEqual(self.status("GET", "/api/session", headers={"Host": "localhost"}), 403)
        self.assertEqual(self.status("GET", "/api/session", headers={"Origin": "null"}), 403)
        self.assertEqual(self.status("GET", "/api/session", headers={"Sec-Fetch-Site": "cross-site"}), 403)
        self.assertEqual(self.status("GET", "/api/session", headers={"Sec-Fetch-Site": "same-site"}), 403)
        self.assertEqual(self.status("OPTIONS", "/api/session", headers={"Origin": "https://example.invalid"}), 403)
        self.assertEqual(self.store.calls, [])

    def test_mutations_require_independent_origin_and_token(self):
        url = "/api/projects/fixture/permissions"
        payload = {"enabled": True}
        self.assertEqual(self.status("POST", url, payload), 403)
        self.assertEqual(self.status("POST", url, payload, {"Origin": self.server.origin}), 403)
        self.assertEqual(self.status("POST", url, payload, {"X-Revision-CSRF": self.server.csrf}), 403)
        self.assertEqual(self.status("POST", url, payload, {"X-Revision-CSRF": "incorrect"}, auth=True), 403)
        self.assertEqual(self.status("POST", url, payload, {"Origin": "http://127.0.0.1:1"}, auth=True), 403)
        self.assertEqual(self.store.calls, [])

    def test_api_wire_paths(self):
        root = "/api/projects"
        spec = {"name": "New", "source": "Local", "mode": "strict",
                "fields": [{"label": "Submission cutoff", "baseline": "2026-12-02T14:00:00+08:00"}]}
        c, _, b = self.request("POST", root, spec, auth=True)
        self.assertEqual(c, 201)
        self.assertEqual(json.loads(b)["project"]["id"], "new")
        p = root + "/fixture"
        self.assertEqual(self.status("GET", p), 200)
        self.assertEqual(self.status("GET", root + "/missing"), 404)
        self.assertEqual(self.status("PATCH", p, {"name": "Renamed"}, auth=True), 200)
        self.assertEqual(self.status("POST", p+"/permissions", {"enabled": False, "field_id": "field-1"}, auth=True), 200)
        self.assertEqual(self.status("POST", p+"/submit", {"text": "Unverified copy"}, auth=True), 200)
        self.assertEqual(self.status("POST", p+"/sample", {"scenario": "rehearsal"}, auth=True), 200)
        self.assertEqual(self.status("POST", p+"/stop", {}, auth=True), 200)
        self.assertEqual(self.status("POST", p+"/recover", {}, auth=True), 200)
        self.assertEqual([call[0] for call in self.store.calls],
                         ["create", "update", "permissions", "submit", "sample", "stop", "recover"])

    def test_optional_example_mutation_requires_operator_and_no_extra_fields(self):
        endpoint = "/api/console/example"
        self.assertEqual(self.status("GET", endpoint), 404)
        self.assertEqual(self.status("POST", endpoint, {}), 403)
        self.assertEqual(self.status("POST", endpoint, {"force": True}, auth=True), 400)
        self.assertEqual(self.store.calls, [])
        code, _, body = self.request("POST", endpoint, {}, auth=True)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["project"]["id"], "example")
        self.assertEqual(self.store.calls, [("load_example",)])

    def test_console_wide_control_requires_operator_and_no_extra_fields(self):
        self.assertEqual(self.status("POST", "/api/console/stop", {}), 403)
        self.assertEqual(self.status("POST", "/api/console/recover", {"force": True}, auth=True), 400)
        code, _, body = self.request("POST", "/api/console/stop", {}, auth=True)
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["paused"])
        code, _, body = self.request("POST", "/api/console/recover", {}, auth=True)
        self.assertEqual(code, 200)
        self.assertFalse(json.loads(body)["paused"])
        self.assertEqual(self.store.calls, [("stop_all",), ("recover_all",)])

    def test_validation_prevents_unexpected_authority_fields(self):
        p = "/api/projects/fixture"
        for endpoint, payload in (("/permissions", {"enabled": 1}),
                                  ("/permissions", {"enabled": True, "path": "local path"}),
                                  ("/permissions", {"enabled": True, "field_id": "unknown/id"}),
                                  ("/submit", {"text": "copy", "verified": True}),
                                  ("/sample", {"scenario": "unknown"}),
                                  ("/recover", {"force": True})):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.status("POST", p + endpoint, payload, auth=True), 400)
        self.assertEqual(self.status("PATCH", p, {"source": "different"}, auth=True), 400)
        self.assertEqual(self.store.calls, [])

    def test_strict_json_limits(self):
        p = "/api/projects/fixture/submit"
        json_headers = {"Content-Type": "application/json"}
        for raw in (b'[]', b'{"text":"a","text":"b"}', b'{"text":NaN}', b'{"text":"\\ud800"}', b'\xff'):
            with self.subTest(raw=raw):
                self.assertEqual(self.status("POST", p, raw, json_headers, auth=True), 400)
        self.assertEqual(self.status("POST", p, "text", {"Content-Type": "text/plain"}, auth=True), 415)
        self.assertEqual(self.status("POST", p, b"x" * (MAX_BODY + 1), json_headers, auth=True), 413)
        self.assertEqual(self.store.calls, [])

    def test_signed_intake_passes_exact_bytes_with_no_claimed_authority(self):
        p = "/api/projects/fixture/signed"
        raw = b"opaque fixture\r\n\xef\xbb\xbf no rewriting\r\n"
        encoded = base64.b64encode(raw).decode()
        self.assertEqual(self.status("POST", p, {"field_id": "field-1", "envelope_b64": encoded}, auth=True), 200)
        self.assertEqual(self.store.calls, [("ingest", "fixture", "field-1", raw, "browser_envelope_upload")])
        for data in ({"field_id": "field-1", "envelope_b64": encoded, "trusted": True},
                     {"envelope_b64": encoded},
                     {"field_id": "field-1", "envelope_b64": encoded + "\n"},
                     {"field_id": "field-1", "envelope_b64": "YR=="},
                     {"field_id": "field-1", "envelope_b64": base64.b64encode(b"X" * (MAX_ENVELOPE + 1)).decode()}):
            self.assertEqual(self.status("POST", p, data, auth=True), 400)
        self.assertEqual(len(self.store.calls), 1)


if __name__ == "__main__":
    unittest.main()
