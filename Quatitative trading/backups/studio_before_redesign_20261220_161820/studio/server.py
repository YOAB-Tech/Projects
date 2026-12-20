"""Local HTTP API and static server for Quant Trading Studio.

The service binds to loopback only and exposes no arbitrary command endpoint.
Execution requests are validated options submitted to the fixed workers in
``studio.worker``.
"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import sys
import traceback
from urllib.parse import parse_qs, unquote, urlparse

from studio import catalog, jobs


STATIC_ROOT = (Path(__file__).resolve().parent / "static").resolve()
MAX_REQUEST_BYTES = 1_000_000
RUN_ROUTE = re.compile(
    r"^/api/runs/(search|replay|studio|legacy)/([^/]+)(?:/(equity|operations))?/?$"
)
JOB_ROUTE = re.compile(r"^/api/jobs/([^/]+)(?:/(log))?/?$")


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class StudioHandler(BaseHTTPRequestHandler):
    server_version = "QuantStudio/1.0"

    def log_message(self, format_string, *args):
        if getattr(self.server, "verbose", False):
            super().log_message(format_string, *args)

    def _send_bytes(
        self,
        data: bytes,
        status=HTTPStatus.OK,
        content_type="application/octet-stream",
        cache_control="no-store",
    ):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, payload, status=HTTPStatus.OK):
        strict_payload = catalog._json_safe(payload)
        data = json.dumps(
            strict_payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
        self._send_bytes(
            data,
            status=status,
            content_type="application/json; charset=utf-8",
        )

    def _error(self, message: str, status=HTTPStatus.BAD_REQUEST):
        self._json({"error": message}, status=status)

    def _host_is_local(self) -> bool:
        host = self.headers.get("Host", "")
        hostname = host.strip().lower()
        if hostname.startswith("["):
            hostname = hostname.split("]", 1)[0].lstrip("[")
        else:
            hostname = hostname.split(":", 1)[0]
        return hostname in {"127.0.0.1", "localhost", "::1"}

    def _origin_is_local(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        parsed = urlparse(origin)
        return parsed.scheme == "http" and parsed.hostname in {
            "127.0.0.1",
            "localhost",
            "::1",
        }

    def _read_json_body(self):
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if content_type.lower() != "application/json":
            raise ValueError("Content-Type must be application/json")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid Content-Length") from error
        if length < 0 or length > MAX_REQUEST_BYTES:
            raise ValueError("Request body is too large")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Request body is not valid JSON") from error

    def _serve_static(self, route: str):
        relative = "index.html" if route == "/" else unquote(route.removeprefix("/static/"))
        candidate = (STATIC_ROOT / relative).resolve()
        try:
            candidate.relative_to(STATIC_ROOT)
        except ValueError:
            self._error("Invalid static path", HTTPStatus.NOT_FOUND)
            return
        if not candidate.is_file():
            self._error("Static file not found", HTTPStatus.NOT_FOUND)
            return
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if candidate.suffix == ".js":
            content_type = "text/javascript"
        if content_type.startswith("text/") or candidate.suffix in {".js", ".css", ".svg"}:
            content_type += "; charset=utf-8"
        cache = (
            "public, max-age=86400"
            if candidate.name.startswith("lightweight-charts")
            else "no-cache"
        )
        self._send_bytes(candidate.read_bytes(), content_type=content_type, cache_control=cache)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_is_local():
            self._error("This server only accepts local requests", HTTPStatus.FORBIDDEN)
            return
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        try:
            if route in {"/", "/favicon.ico"} or route.startswith("/static/"):
                if route == "/favicon.ico":
                    self._send_bytes(b"", status=HTTPStatus.NO_CONTENT)
                else:
                    self._serve_static(route)
                return
            if route == "/api/health":
                self._json(
                    {
                        "ok": True,
                        "service": "Quant Trading Studio",
                        "mode": "local-only",
                    }
                )
                return
            if route == "/api/runs":
                self._json({"runs": catalog.list_runs()})
                return
            match = RUN_ROUTE.match(route)
            if match:
                source, run_id, action = match.groups()
                run_id = unquote(run_id)
                if action is None:
                    self._json(catalog.run_detail(source, run_id))
                else:
                    candidate = None
                    if query.get("candidate"):
                        try:
                            candidate = int(query["candidate"][0])
                        except ValueError as error:
                            raise ValueError("candidate must be an integer") from error
                    if action == "equity":
                        self._json(
                            catalog.run_equity(
                                source,
                                run_id,
                                candidate_run=candidate,
                            )
                        )
                    else:
                        self._json(
                            catalog.run_operations(
                                source,
                                run_id,
                                candidate_run=candidate,
                            )
                        )
                return
            if route == "/api/products":
                self._json({"products": catalog.products_catalog()})
                return
            if route == "/api/strategies":
                self._json({"strategies": catalog.strategy_catalog()})
                return
            if route == "/api/defaults":
                self._json(catalog.defaults_catalog())
                return
            if route == "/api/jobs":
                self._json({"jobs": jobs.list_jobs()})
                return
            match = JOB_ROUTE.match(route)
            if match:
                job_id, action = match.groups()
                job = jobs.get_job(unquote(job_id))
                if action == "log":
                    self._json(
                        {
                            "job": job,
                            "log": jobs.read_log(job["job_id"]),
                        }
                    )
                else:
                    self._json({"job": job})
                return
            self._error("Endpoint not found", HTTPStatus.NOT_FOUND)
        except KeyError as error:
            self._error(str(error), HTTPStatus.NOT_FOUND)
        except FileNotFoundError as error:
            self._error(str(error), HTTPStatus.NOT_FOUND)
        except ValueError as error:
            self._error(str(error), HTTPStatus.BAD_REQUEST)
        except Exception as error:
            traceback.print_exc()
            self._error(f"{type(error).__name__}: {error}", HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self):
        if not self._host_is_local():
            self._error("This server only accepts local requests", HTTPStatus.FORBIDDEN)
            return
        if not self._origin_is_local():
            self._error("Cross-origin requests are not allowed", HTTPStatus.FORBIDDEN)
            return
        route = urlparse(self.path).path
        job_kind = {
            "/api/jobs/quick": "quick",
            "/api/jobs/replay": "replay",
            "/api/jobs/search": "search",
        }.get(route)
        if job_kind is None:
            self._error("Endpoint not found", HTTPStatus.NOT_FOUND)
            return
        try:
            body = self._read_json_body()
            if not isinstance(body, dict):
                raise ValueError("Request body must be a JSON object")
            options = body.get("options", body)
            if not isinstance(options, dict):
                raise ValueError("options must be a JSON object")
            if job_kind == "search" and options.get("confirmed") is not True:
                raise ValueError("Confirm that you want to start a full strategy search")
            if job_kind == "search":
                registered = [
                    run
                    for run in catalog.list_runs()
                    if run.get("source") == "search"
                    and run.get("status") == "running"
                ]
                if registered:
                    raise RuntimeError(
                        f"Search run {registered[0]['id']} is still marked running. "
                        "Wait for it to finish before starting another search."
                    )
            job = jobs.create_job(job_kind, options)
            self._json({"job": job}, status=HTTPStatus.ACCEPTED)
        except ValueError as error:
            self._error(str(error), HTTPStatus.BAD_REQUEST)
        except RuntimeError as error:
            self._error(str(error), HTTPStatus.CONFLICT)
        except Exception as error:
            traceback.print_exc()
            self._error(f"{type(error).__name__}: {error}", HTTPStatus.INTERNAL_SERVER_ERROR)


def create_server(host="127.0.0.1", port=8765, verbose=False):
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Quant Trading Studio may bind only to a loopback address")
    server = StudioServer((host, int(port)), StudioHandler)
    server.verbose = bool(verbose)
    return server


def serve(host="127.0.0.1", port=8765, verbose=False):
    server = create_server(host=host, port=port, verbose=verbose)
    print(f"Quant Trading Studio: http://{host}:{server.server_address[1]}", flush=True)
    print("Press Ctrl+C to stop the web server. Running background jobs continue.", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()


if __name__ == "__main__":
    serve(verbose="--verbose" in sys.argv)
