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
import sqlite3
import sys
import traceback
from urllib.parse import parse_qs, unquote, urlparse

from studio import (
    analytics,
    catalog,
    compare,
    forward_api,
    instruments,
    jobs,
    market,
    market_proxy,
    preferences,
    presets,
    research as research_api,
    research_store,
    run_metadata,
    search_history,
    storage,
)


STATIC_ROOT = (Path(__file__).resolve().parent / "static").resolve()
MAX_REQUEST_BYTES = 1_000_000
RUN_ROUTE = re.compile(
    r"^/api/runs/(search|replay|studio|legacy)/([^/]+)(?:/(equity|operations|analytics|research|inspection))?/?$"
)
JOB_ROUTE = re.compile(r"^/api/jobs/([^/]+)(?:/(log))?/?$")
JOB_ACTION_ROUTE = re.compile(r"^/api/jobs/([^/]+)/(retry|cancel)/?$")
FORWARD_GET_ROUTE = re.compile(
    r"^/api/forward-tests/([^/]+)(?:/(inspect|positions|orders|executions|signals|sessions|trades|report|analytics|export|corrections|engine-compatibility))?/?$"
)
FORWARD_POST_ROUTE = re.compile(
    r"^/api/forward-tests/([^/]+)/(start|pause|resume|stop|archive|run|clone|export|upgrade-engine)/?$"
)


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
        extra_headers=None,
    ):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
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

    def _read_json_body(self, max_bytes=MAX_REQUEST_BYTES):
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip()
        if content_type.lower() != "application/json":
            raise ValueError("Content-Type must be application/json")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid Content-Length") from error
        if length < 0 or length > max_bytes:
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
            if route.startswith("/api/ml/"):
                from .ml import api as ml_api
                ml_api.handle_get(self, route, query)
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
            if route == "/api/forward-tests":
                self._json(forward_api.list_instances())
                return
            if route == "/api/forward-tests/ingestion":
                self._json(forward_api.ingestion_history())
                return
            forward_match = FORWARD_GET_ROUTE.match(route)
            if forward_match:
                instance_id, action = forward_match.groups()
                self._json(
                    forward_api.instance_get(
                        unquote(instance_id),
                        action,
                        query,
                    )
                )
                return
            if route == "/api/runs":
                metadata = run_metadata.load_all().get("runs", {})
                runs = []
                for run in catalog.list_runs(trashed=query.get("trash") == ["1"]):
                    identity = f"{run['source']}:{run['id']}"
                    runs.append(
                        {
                            **run,
                            "metadata": {
                                **run_metadata.empty(),
                                **metadata.get(identity, {}),
                            },
                        }
                    )
                self._json({"runs": runs})
                return
            match = RUN_ROUTE.match(route)
            if match:
                source, run_id, action = match.groups()
                run_id = unquote(run_id)
                if action is None:
                    detail = catalog.run_detail(source, run_id, (query.get("candidate") or [None])[0])
                    detail["run"]["metadata"] = run_metadata.get(source, run_id)
                    self._json(detail)
                else:
                    candidate = None
                    if query.get("candidate"):
                        try:
                            candidate = int(query["candidate"][0])
                        except ValueError as error:
                            raise ValueError("candidate must be an integer") from error
                    if action == "inspection":
                        data = analytics.inspect_run(source, run_id, candidate)
                        data["detail"]["run"]["metadata"] = run_metadata.get(source, run_id)
                        self._json(data)
                    elif action == "equity":
                        self._json(
                            catalog.run_equity(
                                source,
                                run_id,
                                candidate_run=candidate,
                            )
                        )
                    elif action == "operations":
                        self._json(
                            catalog.run_operations(
                                source,
                                run_id,
                                candidate_run=candidate,
                            )
                        )
                    elif action == "analytics":
                        self._json(
                            analytics.analyze_run(
                                source,
                                run_id,
                                candidate=candidate,
                            )
                        )
                    else:
                        self._json(
                            research_api.analyze(
                                source,
                                run_id,
                                candidate=candidate,
                                start_date=(query.get("start_date") or [None])[0],
                                end_date=(query.get("end_date") or [None])[0],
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
                self._json({**catalog.defaults_catalog(), **jobs.job_settings()})
                return
            if route == "/api/job-settings":
                self._json(jobs.job_settings())
                return
            if route == "/api/tpe-history":
                job_id = (query.get("job_id") or [None])[0]
                self._json(search_history.load(job_id) if job_id else {"searches": search_history.summaries()})
                return
            if route == "/api/storage":
                self._json(storage.describe())
                return
            if route == "/api/market-proxy":
                self._json(market_proxy.describe())
                return
            if route == "/api/preferences":
                self._json(
                    {
                        "preferences": preferences.load(),
                        "defaults": preferences.defaults(),
                    }
                )
                return
            if route == "/api/market/overview":
                self._json(market.overview((query.get("provider") or ["yfinance"])[0]))
                return
            if route == "/api/market/series":
                key = (query.get("key") or [""])[0]
                range_name = (query.get("range") or ["6m"])[0]
                self._json(market.series(key, range_name, (query.get("provider") or ["yfinance"])[0]))
                return
            if route == "/api/datasets":
                self._json(market.datasets((query.get("provider") or ["yfinance"])[0]))
                return
            if route == "/api/presets":
                self._json(presets.load())
                return
            if route == "/api/research-store":
                self._json(research_store.load())
                return
            if route == "/api/jobs":
                self._json({"jobs": jobs.list_jobs()})
                return
            match = JOB_ROUTE.match(route)
            if match:
                job_id, action = match.groups()
                job = jobs.get_job(unquote(job_id))
                if action == "log":
                    before = int(query["before"][0]) if "before" in query else None
                    self._json({"job": job, **jobs.read_log_page(job["job_id"], before=before)})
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
        if route.startswith("/api/ml/"):
            from .ml import api as ml_api
            ml_api.handle_post(self, route)
            return
        if route in {"/api/runs/trash", "/api/runs/restore"}:
            try:
                data = self._read_json_body()
                if data.get("confirm") is not True:
                    raise ValueError("Confirm the selected run first")
                self._json(catalog.move_local_run(
                    str(data.get("source")), str(data.get("id")), restore=route.endswith("/restore")
                ))
            except (ValueError, KeyError, OSError) as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        if route in {"/api/forward-tests", "/api/forward-tests/delete"}:
            try:
                body = self._read_json_body()
                if route.endswith("/delete"):
                    self._json(forward_api.delete_instances(body))
                    return
                self._json(
                    {"instance": forward_api.create_instance(body)},
                    status=HTTPStatus.CREATED,
                )
            except (ValueError, KeyError) as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except Exception as error:
                traceback.print_exc()
                self._error(
                    f"{type(error).__name__}: {error}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return
        if route in {
            "/api/forward-tests/ingest",
            "/api/forward-tests/run-due",
        }:
            try:
                body = self._read_json_body()
                handler = (
                    forward_api.ingest
                    if route.endswith("/ingest")
                    else forward_api.run_due
                )
                self._json(handler(body))
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except Exception as error:
                traceback.print_exc()
                self._error(
                    f"{type(error).__name__}: {error}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return
        forward_action = FORWARD_POST_ROUTE.match(route)
        if forward_action:
            try:
                instance_id, action = forward_action.groups()
                if action == "upgrade-engine" and urlparse(self.path).query:
                    raise ValueError("Engine upgrades do not accept query parameters")
                body = self._read_json_body()
                self._json(
                    forward_api.instance_post(
                        unquote(instance_id),
                        action,
                        body,
                    )
                )
            except KeyError as error:
                self._error(str(error), HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.CONFLICT)
            except Exception as error:
                traceback.print_exc()
                self._error(
                    f"{type(error).__name__}: {error}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return
        if route in {"/api/storage", "/api/storage/ensure", "/api/storage/browse", "/api/storage/open", "/api/storage/export"}:
            try:
                if route == "/api/storage":
                    body = self._read_json_body()
                    if isinstance(body, dict) and "paths" in body:
                        response = storage.save(body["paths"], create_missing=body.get("create_missing") is True)
                    else:
                        response = storage.save(body)
                elif route.endswith("/export"):
                    response = storage.save_export(self._read_json_body(max_bytes=64 * 1024 * 1024))
                else:
                    response = storage.directory_action(route.rsplit("/", 1)[-1], self._read_json_body())
                self._json(response)
            except storage.MissingDirectories as error:
                self._json({"error": str(error), "missing_directories": error.paths}, HTTPStatus.CONFLICT)
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except OSError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/universe":
            try:
                self._json(instruments.change(self._read_json_body()))
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/job-settings":
            try:
                self._json(jobs.save_job_settings(self._read_json_body(max_bytes=2048)))
            except (ValueError, OSError) as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/market-proxy":
            try:
                self._json(market_proxy.save(self._read_json_body(max_bytes=2048)))
            except (ValueError, OSError) as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/preferences":
            try:
                body = self._read_json_body()
                values = body.get("preferences", body) if isinstance(body, dict) else body
                saved = preferences.save(values)
                self._json(
                    {
                        "preferences": saved,
                        "defaults": preferences.defaults(),
                    }
                )
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except Exception as error:
                traceback.print_exc()
                self._error(
                    f"{type(error).__name__}: {error}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return
        if route == "/api/compare":
            try:
                body = self._read_json_body()
                if not isinstance(body, dict):
                    raise ValueError("Request body must be a JSON object")
                self._json(compare.compare_runs(body.get("runs")))
            except KeyError as error:
                self._error(str(error), HTTPStatus.NOT_FOUND)
            except (ValueError, FileNotFoundError) as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except Exception as error:
                traceback.print_exc()
                self._error(
                    f"{type(error).__name__}: {error}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return
        research_route = {
            "/api/research/collection": research_store.save_collection,
            "/api/research/notebook": research_store.save_notebook,
            "/api/research/lineage": research_store.save_lineage,
        }.get(route)
        if research_route is not None:
            try:
                body = self._read_json_body()
                self._json({"item": research_route(body)})
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except Exception as error:
                traceback.print_exc()
                self._error(
                    f"{type(error).__name__}: {error}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return
        if route == "/api/research/delete":
            try:
                body = self._read_json_body()
                self._json(
                    research_store.delete_item(
                        body.get("store"),
                        body.get("id"),
                    )
                )
            except KeyError as error:
                self._error(str(error), HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/presets":
            try:
                body = self._read_json_body()
                if not isinstance(body, dict):
                    raise ValueError("Request body must be a JSON object")
                saved = presets.save_preset(
                    body.get("name"),
                    body.get("kind"),
                    body.get("options"),
                )
                self._json({"preset": saved}, status=HTTPStatus.CREATED)
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except Exception as error:
                traceback.print_exc()
                self._error(
                    f"{type(error).__name__}: {error}",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return
        if route == "/api/presets/delete":
            try:
                body = self._read_json_body()
                self._json(presets.delete_preset(body.get("id")))
            except KeyError as error:
                self._error(str(error), HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/run-meta":
            try:
                body = self._read_json_body()
                metadata = run_metadata.update(
                    body.get("source"),
                    body.get("id"),
                    body.get("changes", {}),
                )
                self._json({"metadata": metadata})
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            return
        job_action = JOB_ACTION_ROUTE.match(route)
        if job_action:
            job_id, action = job_action.groups()
            try:
                if action == "retry":
                    job = jobs.retry_job(unquote(job_id))
                    self._json({"job": job}, status=HTTPStatus.ACCEPTED)
                elif action == "cancel":
                    job = jobs.cancel_job(unquote(job_id))
                    self._json({"job": job}, status=HTTPStatus.ACCEPTED)
            except KeyError as error:
                self._error(str(error), HTTPStatus.NOT_FOUND)
            except ValueError as error:
                self._error(str(error), HTTPStatus.BAD_REQUEST)
            except RuntimeError as error:
                self._error(str(error), HTTPStatus.CONFLICT)
            return
        job_kind = {
            "/api/jobs/quick": "quick",
            "/api/jobs/replay": "replay",
            "/api/jobs/search": "search",
            "/api/jobs/refresh": "refresh",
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
