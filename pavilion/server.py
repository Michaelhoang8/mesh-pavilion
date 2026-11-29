"""Loopback-only, same-origin service with bounded body and native work budgets."""

import copy
import mimetypes
import re
import socket
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .engine import Engine, strict_json
from .export import obj, report_json, section_csv, section_svg
from .source import (
    MAX_BYTES,
    ROOT,
    canonical,
    digest,
    parse_stl,
    presets,
    verified_source,
)


class Service:
    def __init__(self):
        self.engine = Engine()
        snapshot = verified_source()
        self.models = presets(snapshot)
        self.source_files = snapshot[4]
        self.reports = OrderedDict()
        self.lock = threading.Lock()

    def model(self, model_id):
        with self.lock:
            if model_id not in self.models:
                raise KeyError(
                    "Model no longer available; reimport the STL if this server restarted."
                )
            return copy.deepcopy(self.models[model_id])

    def imported(self, raw, units):
        if units not in ("mm", "unit"):
            raise ValueError(
                "Declare X-Mesh-Units as mm or unit; STL does not specify units."
            )
        mesh, interpretation = parse_stl(raw)
        raw_hash = digest(raw)
        model_id = "import-" + digest(raw + units.encode())
        model = {
            "id": model_id,
            "mesh": mesh,
            "raw": raw,
            "mesh_sha256": digest(canonical(mesh)),
            "metadata": {
                "title": "Imported STL " + raw_hash[:8],
                "kind": "user import — session only",
                "units": units,
                "source_sha256": raw_hash,
                "interpretation": interpretation,
                "licence": "User-supplied file; no third-party rights assertion.",
            },
        }
        with self.lock:
            if model_id not in self.models and len(self.models) >= 12:
                raise ValueError(
                    "Eight imported models per server session; restart to clear them."
                )
            self.models[model_id] = model
        return self.summary(model)

    @staticmethod
    def summary(model):
        return {
            "id": model["id"],
            "mesh_sha256": model["mesh_sha256"],
            "metadata": model["metadata"],
            "triangles": len(model["mesh"]["faces"]),
            "vertices": len(model["mesh"]["vertices"]),
        }

    def evaluate(self, model_id, params):
        report = self.engine.evaluate(self.model(model_id), params)
        with self.lock:
            self.reports[report["report_sha256"]] = copy.deepcopy(report)
            self.reports.move_to_end(report["report_sha256"])
            while len(self.reports) > 24:
                self.reports.popitem(last=False)
        return report


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, service=None):
        self.service = service or Service()
        self.connections = threading.BoundedSemaphore(12)
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        if not self.connections.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connections.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connections.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "MeshPavilion/2"
    body_seconds = 5.0

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def safe_host(self):
        values = self.headers.get_all("Host", [])
        return len(values) == 1 and values[0] in (
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        )

    def send(self, status, body, content_type="application/json", filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        if filename:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def fail(self, status, message):
        self.send(status, canonical({"error": message}))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.safe_host():
            self.fail(400, "Use the exact loopback Host and port")
            return
        path = urlsplit(self.path).path
        service = self.server.service
        try:
            if path == "/api/models":
                with service.lock:
                    body = {
                        "models": [service.summary(m) for m in service.models.values()],
                        "kernel": service.engine.build,
                    }
                self.send(200, canonical(body))
            elif re.fullmatch(r"/api/models/[a-z0-9-]+", path):
                model = service.model(path.rsplit("/", 1)[1])
                self.send(
                    200, canonical({**service.summary(model), "mesh": model["mesh"]})
                )
            elif re.fullmatch(r"/api/reports/[a-f0-9]{64}\.(json|csv|svg|obj)", path):
                name = path.rsplit("/", 1)[1]
                report_id, extension = name.split(".")
                with service.lock:
                    report = copy.deepcopy(service.reports[report_id])
                if extension == "obj":
                    body, mime = (
                        obj(service.model(report["model_id"]), report),
                        "text/plain; charset=utf-8",
                    )
                else:
                    fn, mime = {
                        "json": (report_json, "application/json"),
                        "csv": (section_csv, "text/csv; charset=utf-8"),
                        "svg": (section_svg, "image/svg+xml"),
                    }[extension]
                    body = fn(report)
                self.send(200, body, mime, "mesh-pavilion-" + name)
            elif path == "/legacy":
                self.send_response(308)
                self.send_header("Location", "/legacy/")
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self.static(path)
        except KeyError:
            self.fail(
                404, "Model/report not retained in this session; run the section again."
            )
        except (ValueError, OSError) as exc:
            self.fail(500, str(exc))

    def static(self, path):
        source_names = {
            "/source/artifact.stl": "artifact.stl",
            "/source/drawing.pdf": "engineering-drawing.pdf",
            "/source/manifest.json": "manifest.json",
        }
        if path in source_names:
            name = source_names[path]
            body = self.server.service.source_files[name]
            mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
            self.send(
                200, body, mime, "nist-artifact.stl" if name == "artifact.stl" else None
            )
            return
        legacy = {
            "/legacy/": "index.html",
            **{
                f"/legacy/{name}": name
                for name in ("core.js", "worker.js", "app.js", "style.css")
            },
        }
        fixed = {
            "/legacy/theme.css": "web/legacy.css",
        }
        if path in legacy:
            file = ROOT / legacy[path]
        elif path in fixed:
            file = ROOT / fixed[path]
        elif path.startswith("/fonts/") and re.fullmatch(r"/fonts/[a-z0-9.-]+", path):
            file = ROOT / "web" / path.lstrip("/")
        elif path == "/":
            file = ROOT / "web-dist/index.html"
        elif re.fullmatch(r"/assets/[A-Za-z0-9_.-]+", path):
            file = ROOT / "web-dist" / path.lstrip("/")
        else:
            self.fail(404, "Not found")
            return
        if not file.is_file():
            self.fail(404, "Asset unavailable; run npm run build")
            return
        body = file.read_bytes()
        if path == "/legacy/":
            body = body.replace(
                b"</head>", b'<link rel="stylesheet" href="/legacy/theme.css"></head>'
            )
        mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        self.send(
            200, body, mime, "nist-artifact.stl" if path.endswith(".stl") else None
        )

    def body(self, limit):
        if (
            self.headers.get_all("Transfer-Encoding")
            or len(self.headers.get_all("Content-Length", [])) != 1
        ):
            raise ValueError(
                "One Content-Length is required; transfer encoding is unsupported"
            )
        text = self.headers["Content-Length"]
        if not re.fullmatch(r"[0-9]{1,8}", text) or not 0 < int(text) <= limit:
            raise ValueError("Request body length outside bound")
        size, result = int(text), bytearray()
        deadline = time.monotonic() + self.body_seconds
        while len(result) < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Absolute body deadline exceeded")
            self.connection.settimeout(remaining)
            chunk = self.rfile.read1(min(65536, size - len(result)))
            if not chunk:
                raise ValueError("Incomplete body")
            result.extend(chunk)
            if time.monotonic() > deadline:
                raise TimeoutError("Absolute body deadline exceeded")
        return bytes(result)

    def do_POST(self):
        try:
            if not self.safe_host():
                self.fail(400, "Use the exact loopback Host and port")
                return
            origins = self.headers.get_all("Origin", [])
            if (
                origins
                and (
                    len(origins) != 1 or origins[0] != "http://" + self.headers["Host"]
                )
            ) or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.fail(403, "Same-origin requests only")
                return
            path = urlsplit(self.path).path
            if path == "/api/import":
                if self.headers.get("Content-Type") != "application/octet-stream":
                    raise ValueError(
                        "Import Content-Type must be application/octet-stream"
                    )
                result = self.server.service.imported(
                    self.body(MAX_BYTES), self.headers.get("X-Mesh-Units")
                )
            elif path == "/api/section":
                if self.headers.get("Content-Type") != "application/json":
                    raise ValueError("Content-Type must be application/json")
                request = strict_json(self.body(4096))
                if (
                    not isinstance(request, dict)
                    or set(request) != {"model_id", "parameters"}
                    or not isinstance(request["model_id"], str)
                ):
                    raise ValueError("Expected model_id and parameters")
                result = self.server.service.evaluate(
                    request["model_id"], request["parameters"]
                )
            else:
                self.fail(404, "Not found")
                return
            self.send(200, canonical(result))
        except (TimeoutError, socket.timeout):
            self.fail(408, "Absolute body deadline exceeded")
        except (ValueError, KeyError, RecursionError, UnicodeError) as exc:
            self.fail(400, str(exc))
        except RuntimeError as exc:
            self.fail(503, str(exc))
        except BrokenPipeError:
            pass
        finally:
            self.close_connection = True
