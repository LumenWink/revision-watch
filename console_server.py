"""Serve the private Revision Watch operator console on numeric loopback only."""
from __future__ import annotations

import argparse
import base64
import binascii
import hmac
import json
import os
import re
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, parse_qs
import watch_service
import workbench
import approval_views
import research_digest
import research_library
import research_brief

from finality import MAX_HEADER_BYTES as FINALITY_HEADER_BYTES
from policy import MAX_SOURCE_BYTES
from source_trust import MAX_HEADER_BYTES

HERE = Path(__file__).resolve().parent
MAX_BODY = 128 * 1024
MAX_ENVELOPE = MAX_SOURCE_BYTES + MAX_HEADER_BYTES + FINALITY_HEADER_BYTES
PROJECT_PATH = re.compile(r"/api/projects/([a-zA-Z0-9_-]{1,80})(?:/([a-z-]{1,30}))?\Z", re.ASCII)
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/lumenwink-icon.svg": ("lumenwink-icon.svg", "image/svg+xml"),
    "/lumenwink-favicon.png": ("lumenwink-favicon.png", "image/png"),
}
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "img-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'none'"
)


class BadRequest(Exception):
    def __init__(self, status: int, message: str):
        self.status, self.message = status, message


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON keys.")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    raise ValueError("Non-finite JSON number.")


def _validate_json_text(value: Any, depth: int = 0) -> None:
    if depth > 8:
        raise ValueError("Excessively nested JSON.")
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
    elif isinstance(value, list):
        for item in value:
            _validate_json_text(item, depth + 1)
    elif isinstance(value, dict):
        for key, item in value.items():
            _validate_json_text(key, depth + 1)
            _validate_json_text(item, depth + 1)


def exact_keys(data: dict, required: set[str], optional: set[str] | None = None) -> None:
    allowed = required | (optional or set())
    if not required <= set(data) or not set(data) <= allowed:
        raise BadRequest(400, "Unexpected or missing request fields.")


class PrivateConsoleServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, store: Any, port: int = 0, asset_dir: Path = HERE / "console"):
        self.store = store
        self.asset_dir = Path(asset_dir)
        self.csrf = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), ConsoleHandler)
        live_port = self.server_address[1]
        self.host_value = "127.0.0.1" if live_port == 80 else f"127.0.0.1:{live_port}"
        self.origin = f"http://{self.host_value}"


class ConsoleHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "RevisionWatchConsole"
    sys_version = ""
    timeout = 8

    def log_message(self, *_: Any) -> None:
        # Do not log URLs, tokens, request headers, or operator-entered text.
        return

    def _one_header(self, key: str) -> str | None:
        values = self.headers.get_all(key, [])
        if len(values) > 1:
            raise BadRequest(400, f"Duplicate {key} header.")
        return values[0] if values else None

    def _admit(self, mutation: bool) -> None:
        # Binding alone does not stop a different website reaching local sockets.
        if self.client_address[0] != "127.0.0.1":
            raise BadRequest(403, "Loopback client required.")
        if self._one_header("Host") != self.server.host_value:
            raise BadRequest(403, "Use the numeric loopback URL shown in the terminal.")
        origin = self._one_header("Origin")
        if origin is not None and origin != self.server.origin:
            raise BadRequest(403, "Cross-origin requests are not permitted.")
        fetch_site = self._one_header("Sec-Fetch-Site")
        if fetch_site not in (None, "none", "same-origin"):
            raise BadRequest(403, "Cross-site requests are not permitted.")
        if self._one_header("Transfer-Encoding") is not None:
            raise BadRequest(400, "Transfer-Encoding is not accepted.")
        if self._one_header("Expect") is not None:
            raise BadRequest(417, "Expect is not accepted.")
        raw_target = self.requestline.split()[1]
        if not raw_target.startswith("/") or raw_target.startswith("//") or "\\" in raw_target:
            raise BadRequest(400, "Invalid request target.")
        if mutation:
            if origin != self.server.origin:
                raise BadRequest(403, "A same-origin request is required.")
            token = self._one_header("X-Revision-CSRF")
            if not token or not token.isascii() or not hmac.compare_digest(token, self.server.csrf):
                raise BadRequest(403, "Session token missing or invalid. Reload the console.")
        elif self._one_header("Content-Length") not in (None, "0"):
            raise BadRequest(400, "This request does not accept a body.")

    def _body(self) -> dict:
        if self._one_header("Content-Type") not in ("application/json", "application/json; charset=utf-8"):
            raise BadRequest(415, "Content-Type must be application/json.")
        size = self._one_header("Content-Length")
        if not size or not re.fullmatch(r"[0-9]{1,9}", size, re.ASCII):
            raise BadRequest(411, "A valid Content-Length is required.")
        n = int(size)
        if not 1 <= n <= MAX_BODY:
            raise BadRequest(413, "Request is empty or too large.")
        raw = self.rfile.read(n)
        if len(raw) != n:
            raise BadRequest(400, "Request body was incomplete.")
        try:
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
            _validate_json_text(data)
        except (ValueError, RecursionError) as exc:
            raise BadRequest(400, "Request is not a valid UTF-8 JSON object.") from exc
        if type(data) is not dict:
            raise BadRequest(400, "Request must be a JSON object.")
        return data

    def _write(self, status: int, content_type: str, content: bytes, *, filename=None) -> None:
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        if filename is not None:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def _json(self, status: int, value: Any) -> None:
        payload = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("ascii")
        self._write(status, "application/json; charset=utf-8", payload)

    def _projects(self) -> list:
        data = self.server.store.list_projects()
        return data["projects"] if isinstance(data, dict) else data

    def _get(self) -> None:
        if self.path == "/api/session":
            self._json(200, {"csrf_token": self.server.csrf, "projects": self._projects(), "console": self.server.store.console_state()})
            return
        if self.path == "/api/projects":
            self._json(200, {"projects": self._projects()})
            return
        if self.path == "/api/workbench":
            self._json(200,workbench.overview(self.server.store))
            return
        if self.path == "/api/schedule.csv":
            self._write(200,"text/csv; charset=utf-8",workbench.dates_csv(self.server.store),
                        filename="revision-watch-schedule.csv")
            return
        url = urlsplit(self.path)
        if url.path == "/api/research-brief":
            token = self._one_header("X-Revision-CSRF")
            if not token or not token.isascii() or not hmac.compare_digest(token, self.server.csrf):
                raise BadRequest(403, "Open the local console to view the research brief.")
            if len(url.query)>45 or re.search(r"%(?![0-9a-fA-F]{2})", url.query):
                raise BadRequest(400, "Invalid research brief query.")
            args = parse_qs(url.query, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=2)
            if args == {"markdown":["1"]}:
                body=research_library.workspace_markdown(self.server.store)
                self._write(200,"text/markdown; charset=utf-8",body.encode("utf-8"),
                            filename="revision-watch-research-brief.md")
                return
            if not set(args)<={"id","download"} or any(len(v)!=1 for v in args.values()):
                raise BadRequest(400, "Invalid research brief query.")
            if "download" in args and args["download"]!=["1"]:
                raise BadRequest(400, "Invalid download flag.")
            if "id" in args and not re.fullmatch(r"[1-9][0-9]{0,17}",args["id"][0],re.ASCII):
                raise BadRequest(400, "Invalid brief identifier.")
            try:
                view=research_brief.latest(self.server.store,history_id=int(args["id"][0]) if "id" in args else None)
            except KeyError:
                raise BadRequest(404,"Research brief is not retained.") from None
            if "download" in args:
                data=(json.dumps(view,ensure_ascii=True,indent=2,allow_nan=False)+"\n").encode("ascii")
                self._write(200,"application/json; charset=utf-8",data,filename="revision-watch-research-brief.json")
            else:
                self._json(200,view)
            return
        item = PROJECT_PATH.fullmatch(url.path)
        if item and item[2] in ("library", "library-item", "library-export"):
            token = self._one_header("X-Revision-CSRF")
            if not token or not token.isascii() or not hmac.compare_digest(token, self.server.csrf):
                raise BadRequest(403, "Open the local console to view the research library.")
            if len(url.query)>1600 or re.search(r"%(?![0-9a-fA-F]{2})", url.query):
                raise BadRequest(400, "Invalid research library query.")
            args = parse_qs(url.query, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=3)
            if any(len(v)!=1 for v in args.values()):
                raise BadRequest(400, "Use one value per parameter.")
            params = {k:v[0] for k,v in args.items()}
            project, action = item.groups()
            try:
                if action == "library":
                    if not set(params)<={"query","kind","offset"}:
                        raise BadRequest(400, "Invalid research library filters.")
                    offset=params.get("offset","0")
                    if not re.fullmatch(r"[0-9]{1,4}",offset,re.ASCII):
                        raise BadRequest(400, "Invalid research library offset.")
                    self._json(200,research_library.browse(self.server.store,project,
                        query=params.get("query",""),kind=params.get("kind",""),offset=int(offset)))
                elif not set(params)<={"id"} or (action=="library-item" and "id" not in params):
                    raise BadRequest(400, "Provide the scoped note identifier.")
                else:
                    note=params.get("id")
                    if note is not None and not re.fullmatch(r"[a-f0-9]{32}",note,re.ASCII):
                        raise BadRequest(400, "Invalid note identifier.")
                    if action=="library-item":
                        self._json(200,research_library.detail(self.server.store,project,note))
                    else:
                        content=research_library.markdown(self.server.store,project,note)
                        filename="revision-watch-research-note.md" if note else "revision-watch-research-library.md"
                        self._write(200,"text/markdown; charset=utf-8",content.encode("utf-8"),filename=filename)
            except KeyError:
                raise BadRequest(404, "Research note or project not found in this scope.") from None
            return
        if item and item[2] == "research":
            token = self._one_header("X-Revision-CSRF")
            if not token or not token.isascii() or not hmac.compare_digest(token, self.server.csrf):
                raise BadRequest(403, "Open the local console to view the research digest.")
            if len(url.query)>200 or re.search(r"%(?![0-9a-fA-F]{2})", url.query):
                raise BadRequest(400, "Invalid research query.")
            args = parse_qs(url.query, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=3)
            if not set(args)<={"kind","status","before"} or any(len(v)!=1 for v in args.values()):
                raise BadRequest(400, "Invalid research query.")
            self._json(200,research_digest.browse(self.server.store,item[1],**{k:v[0] for k,v in args.items()}))
            return
        if item and item[2] in ("approvals", "approval", "approval-match"):
            token = self._one_header("X-Revision-CSRF")
            if not token or not token.isascii() or not hmac.compare_digest(token, self.server.csrf):
                raise BadRequest(403, "Open the local console to view approval records.")
            if len(url.query)>1600 or re.search(r"%(?![0-9a-fA-F]{2})", url.query):
                raise BadRequest(400, "Invalid approval query.")
            args = parse_qs(url.query, keep_blank_values=True, strict_parsing=True,
                            errors="strict", max_num_fields=4)
            if any(len(v)!=1 for v in args.values()):
                raise BadRequest(400, "Use one value per parameter.")
            params = {k:v[0] for k,v in args.items()}
            method, allowed = {
                "approvals": (approval_views.browse, {"q","status","field","page"}),
                "approval": (approval_views.record, {"id"}),
                "approval-match": (approval_views.match_status, {"run"}),
            }[item[2]]
            if not set(params)<=allowed or item[2]!="approvals" and set(params)!=allowed:
                raise BadRequest(400, "Invalid approval query.")
            try:
                view=method(self.server.store,item[1],**params)
            except KeyError:
                raise BadRequest(404, "Approval, field or notice not found in this project.") from None
            self._json(200, view)
            return
        if item and item[2] in ("review","sources","snapshot"):
            args = parse_qs(url.query, keep_blank_values=True, max_num_fields=4)
            if any(len(v)!=1 for v in args.values()):
                raise BadRequest(400, "Use one value per parameter.")
            params = {k:v[0] for k,v in args.items()}
            if item[2] == "sources" and set(params) <= {"offset"}:
                self._json(200,watch_service.status(self.server.store,item[1],int(params.get("offset","0"))))
            elif item[2] == "snapshot" and set(params) == {"seq"}:
                self._json(200,watch_service.snapshot(self.server.store,item[1],int(params["seq"])))
            elif item[2] == "review" and set(params) <= {"status","query","offset","limit"}:
                self._json(200,self.server.store.review_queue(item[1],status=params.get("status","active"),
                           query=params.get("query",""),offset=int(params.get("offset","0")),
                           limit=int(params.get("limit","25"))))
            else:
                raise BadRequest(400,"Invalid query parameters.")
            return
        if item and item[2] is None and self.path == url.path:
            self._json(200, self.server.store.detail(item[1]))
            return
        static = ASSETS.get(self.path)
        if static is None:
            raise BadRequest(404, "Not found.")
        filename, content_type = static
        try:
            root = self.server.asset_dir.resolve()
            asset = root / filename
            if asset.is_symlink() or not asset.is_file():
                raise FileNotFoundError(filename)
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
            with os.fdopen(os.open(asset, flags), "rb") as handle:
                content = handle.read(1024 * 1024 + 1)
            if len(content) > 1024 * 1024:
                raise BadRequest(500, "Console asset is too large.")
        except (FileNotFoundError, IsADirectoryError):
            raise BadRequest(404, "Console asset is not available.") from None
        self._write(200, content_type, content)

    @staticmethod
    def _wrapped_project(p: Any) -> dict:
        return p if isinstance(p, dict) and "project" in p else {"project": p}

    def _mutate(self) -> None:
        store = self.server.store
        if self.path == "/api/console/example" and self.command == "POST":
            exact_keys(self._body(), set())
            self._json(200, self._wrapped_project(store.load_example()))
            return
        if self.path in ("/api/console/stop", "/api/console/recover") and self.command == "POST":
            exact_keys(self._body(), set())
            method = store.stop_all if self.path.endswith("/stop") else store.recover_all
            self._json(200, method())
            return
        if self.path == "/api/projects" and self.command == "POST":
            spec = self._body()
            if "fields" in spec:
                exact_keys(spec, {"name", "source", "fields"}, {"mode"})
                fields = spec["fields"]
                if type(fields) is not list or not fields or len(fields) > 5:
                    raise BadRequest(400, "Provide between one and five tracked fields.")
                for field in fields:
                    if type(field) is not dict:
                        raise BadRequest(400, "Tracked fields must be objects.")
                    exact_keys(field, {"label", "baseline"}, {"field"})
                    if not all(isinstance(v, str) for v in field.values()):
                        raise BadRequest(400, "Tracked field values must be text.")
            else:
                exact_keys(spec, {"name", "label", "baseline", "source"}, {"mode"})
            if not all(isinstance(v, str) for k, v in spec.items() if k != "fields"):
                raise BadRequest(400, "Project values must be text.")
            self._json(201, self._wrapped_project(store.create(spec)))
            return
        match = PROJECT_PATH.fullmatch(self.path)
        if not match:
            raise BadRequest(404, "Not found.")
        ident, action = match.groups()
        if self.command == "PATCH" and action is None:
            fn = getattr(store, "update", None)
            if fn is None:
                raise BadRequest(501, "Project editing is not available.")
            spec = self._body()
            exact_keys(spec, {"name"})
            if not isinstance(spec["name"], str):
                raise BadRequest(400, "Project name must be text.")
            self._json(200, self._wrapped_project(fn(ident, spec)))
            return
        if self.command != "POST" or action not in {"permissions", "submit", "signed", "sample", "stop", "recover", "review", "sources", "source-state", "observation-review", "advance", "library", "library-item"}:
            raise BadRequest(404, "Not found.")
        data = self._body()
        if "field_id" in data and (
            type(data["field_id"]) is not str or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", data["field_id"], re.ASCII)
        ):
            raise BadRequest(400, "Field identifier is invalid.")
        if action == "library":
            exact_keys(data,{"items"})
            if type(data["items"]) is not list:
                raise BadRequest(400, "Send a batch of note objects.")
            for x in data["items"]:
                if type(x) is not dict:
                    raise BadRequest(400, "Every note must be an object.")
                exact_keys(x,{"name","kind","text","origin"})
                if not all(type(v) is str for v in x.values()):
                    raise BadRequest(400, "All note fields must be text.")
            result = research_library.submit(store,ident,data["items"])
        elif action == "library-item":
            exact_keys(data,{"id","status"})
            if type(data["id"]) is not str or not re.fullmatch(r"[a-f0-9]{32}",data["id"],re.ASCII) or data["status"] not in ("checked","archived"):
                raise BadRequest(400, "Invalid note identifier or research status.")
            try:
                result = research_library.resolve(store,ident,data["id"],data["status"])
            except KeyError:
                raise BadRequest(404, "Research note or project not found in this scope.") from None
        elif action == "advance":

            exact_keys(data, {"field_id","enabled"}, {"ttl_seconds"})
            result = store.set_advancement(ident,data["field_id"],data["enabled"],data.get("ttl_seconds"))
        elif action == "observation-review":
            exact_keys(data, {"seq","outcome"}, {"note"})
            result = watch_service.resolve(store,ident,data["seq"],data["outcome"],data.get("note",""))
        elif action == "review":
            exact_keys(data, {"run","outcome"}, {"note","supplemental_evidence"})
            result = store.resolve_review(ident, data["run"], data["outcome"],
                                          data.get("note",""),data.get("supplemental_evidence",""))
        elif action == "sources":
            exact_keys(data, {"url","seconds"})
            watch_service.setup(store,ident,data["url"],data["seconds"])
            result = watch_service.status(store,ident)
        elif action == "source-state":
            exact_keys(data, {"source_id","enabled"})
            if not isinstance(data["source_id"],str):
                raise BadRequest(400,"Invalid source.")
            watch_service.enable(store,ident,data["source_id"],data["enabled"])
            result = watch_service.status(store,ident)
        elif action == "permissions":
            exact_keys(data, {"enabled"}, {"field_id"})
            if type(data["enabled"]) is not bool:
                raise BadRequest(400, "The enabled field must be true or false.")
            result = store.permissions(ident, data["enabled"], data.get("field_id"))
        elif action == "submit":
            exact_keys(data, {"text"}, {"field_id"})
            if not isinstance(data["text"], str):
                raise BadRequest(400, "Notice text must be a string.")
            result = store.submit(ident, data["text"], data.get("field_id"))
        elif action == "signed":
            exact_keys(data, {"field_id", "envelope_b64"})
            encoded = data["envelope_b64"]
            cap = 4 * ((MAX_ENVELOPE + 2) // 3)
            if type(encoded) is not str or not encoded.isascii() or not 1 <= len(encoded) <= cap:
                raise BadRequest(400, "Signed envelope is invalid or too large.")
            try:
                envelope = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise BadRequest(400, "Signed envelope is not valid base64.") from exc
            if not 1 <= len(envelope) <= MAX_ENVELOPE or base64.b64encode(envelope).decode("ascii") != encoded:
                raise BadRequest(400, "Signed envelope is too large or not canonical base64.")
            result = store.ingest(ident, data["field_id"], envelope, actor="browser_envelope_upload")
        elif action == "sample":
            exact_keys(data, set(), {"scenario", "field_id"})
            scenario = data.get("scenario", "issued")
            if type(scenario) is not str or scenario not in {"issued", "unsigned", "rehearsal"}:
                raise BadRequest(400, "Unknown synthetic scenario.")
            result = store.sample(ident, scenario, data.get("field_id"))
        else:
            exact_keys(data, set())
            fn = getattr(store, action, None)
            if fn is None:
                raise BadRequest(501, "This operation is not available.")
            result = fn(ident)
        self._json(200, result)

    def _run(self, mutation: bool) -> None:
        try:
            self._admit(mutation)
            if mutation:
                self._mutate()
            else:
                self._get()
        except BadRequest as exc:
            self._json(exc.status, {"error": exc.message})
        except KeyError:
            self._json(404, {"error": "Project not found."})
        except (ValueError, RuntimeError) as exc:
            self._json(409 if isinstance(exc, RuntimeError) else 400, {"error": str(exc)[:300]})
        except TimeoutError:
            self.close_connection = True
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            self._json(500, {"error": "Local console operation failed."})

    def do_GET(self) -> None:
        self._run(False)

    def do_HEAD(self) -> None:
        self._run(False)

    def do_POST(self) -> None:
        self._run(True)

    def do_PATCH(self) -> None:
        self._run(True)

    def do_OPTIONS(self) -> None:
        try:
            self._admit(False)
            self._json(405, {"error": "OPTIONS is not supported."})
        except BadRequest as exc:
            self._json(exc.status, {"error": exc.message})


def main(*, synthetic_trial=False) -> int:
    from console_core import Store

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=HERE / "run" / "operator-console")
    parser.add_argument("--binary", type=Path, default=HERE / "run/deps/runtime/build/bin/llama-cli",
                        help="Pinned local model executable; optional override.")
    parser.add_argument("--model", type=Path, default=HERE / "run/deps/model.gguf",
                        help="Pinned local GGUF model; optional override.")
    parser.add_argument("--port", type=int, default=0, help="Use 0 to select a free loopback port.")
    cfg = parser.parse_args()
    if not 0 <= cfg.port <= 65535:
        parser.error("--port must be between 0 and 65535.")
    store = Store(cfg.workspace, cfg.binary, cfg.model)
    if not synthetic_trial:
        store.enable_strict_review_preview()
    store.start_worker()
    try:
        with PrivateConsoleServer(store, cfg.port) as server:
            print(f"Revision Watch private console: {server.origin}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
