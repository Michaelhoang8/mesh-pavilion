import copy
import csv
import io
import json
import socket
import threading
import time
import unittest
from pathlib import Path
from http.client import HTTPConnection
from unittest.mock import patch

from pavilion.server import Handler, Server
from pavilion.source import ROOT, canonical
from scripts.verify_reference import verify


class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server(("127.0.0.1", 0))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, method, path, body=None, headers=None):
        connection = HTTPConnection(*self.server.server_address, timeout=15)
        connection.request(method, path, body, headers or {})
        r = connection.getresponse()
        result = r.status, dict(r.getheaders()), r.read()
        connection.close()
        return result

    def section(self):
        request = {
            "model_id": "nist",
            "parameters": {
                "normal": [0, 0, 1],
                "offset": 8.5,
                "epsilon": 1e-7,
                "repair": False,
            },
        }
        status, _, body = self.request(
            "POST",
            "/api/section",
            canonical(request),
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def test_actual_native_http_exports_and_independent_reconciliation(self):
        report = self.section()
        verify(report)
        for extension in ("json", "csv", "obj", "svg"):
            path = f"/api/reports/{report['report_sha256']}.{extension}"
            status, headers, body = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertIn("attachment", headers["Content-Disposition"])
            hs, hh, hb = self.request("HEAD", path)
            self.assertEqual((hs, hh["Content-Length"], hb), (200, str(len(body)), b""))
            if extension == "json":
                self.assertEqual(json.loads(body), report)
            if extension == "csv":
                self.assertEqual(
                    len(list(csv.DictReader(io.StringIO(body.decode())))),
                    2 * len(report["result"]["section"]["segments"]),
                )
            if extension == "obj":
                self.assertEqual(
                    sum(x.startswith(b"f ") for x in body.splitlines()), 7392
                )

    def test_closed_pages_and_nothing_else(self):
        for path, title in (("/print", b"One long line"), ("/gauge", b"<title>")):
            status, headers, body = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertIn(title, body)
            self.assertTrue(headers["Content-Security-Policy"].startswith("default-src 'none'"))
            hs, hh, hb = self.request("HEAD", path)
            self.assertEqual((hs, hh["Content-Length"], hb), (200, str(len(body)), b""))
        for path in (
            "/.git/config",
            "/cpp/mesh.cpp",
            "/assets/../../serve.py",
            "/sources/nist/publisher.html",
        ):
            self.assertEqual(self.request("GET", path)[0], 404)

    def test_source_download_uses_accepted_verified_bytes_without_disk_reread(self):
        expected = self.server.service.models["nist"]["raw"]
        with patch.object(
            Path, "read_bytes", side_effect=AssertionError("Unexpected disk reread")
        ):
            status, headers, body = self.request("GET", "/source/artifact.stl")
        self.assertEqual(status, 200)
        self.assertEqual(body, expected)
        self.assertIn("attachment", headers["Content-Disposition"])

    def test_import_types_deterministic_identity_and_bounded_count(self):
        raw = (ROOT / "sources/nist/artifact.stl").read_bytes()
        headers = {"Content-Type": "application/octet-stream", "X-Mesh-Units": "mm"}
        a = self.request("POST", "/api/import", raw, headers)
        b = self.request("POST", "/api/import", raw, headers)
        self.assertEqual(a[0], 200)
        self.assertEqual(a[2], b[2])
        self.assertEqual(
            self.request(
                "POST", "/api/import", raw, {**headers, "X-Mesh-Units": "guess"}
            )[0],
            400,
        )
        self.assertEqual(self.request("POST", "/api/import", raw[:-1], headers)[0], 400)

    def test_foreign_origin_host_duplicate_json_and_body_deadline(self):
        for headers, status in [
            ({"Host": "evil.invalid"}, 400),
            ({"Origin": "https://evil.invalid"}, 403),
        ]:
            self.assertEqual(
                self.request(
                    "POST",
                    "/api/section",
                    b"{}",
                    {"Content-Type": "application/json", **headers},
                )[0],
                status,
            )
        self.assertEqual(
            self.request(
                "POST",
                "/api/section",
                b'{"model_id":"nist","model_id":"x"}',
                {"Content-Type": "application/json"},
            )[0],
            400,
        )
        with patch.object(Handler, "body_seconds", 0.15):
            sock = socket.create_connection(self.server.server_address, timeout=2)
            port = self.server.server_port
            sock.sendall(
                f"POST /api/section HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: 20\r\n\r\n{{".encode()
            )
            time.sleep(0.08)
            sock.sendall(b" ")
            time.sleep(0.10)
            response = sock.recv(4096)
            sock.close()
            self.assertIn(b"408", response)
        self.assertEqual(self.request("GET", "/api/models")[0], 200)

    def test_native_budget_failure_is_structured_http_and_next_run_succeeds(self):
        with patch.object(
            self.server.service.engine,
            "evaluate",
            side_effect=RuntimeError("Native execution exceeded its 12-second budget"),
        ):
            req = {"model_id": "nist", "parameters": {}}
            status, _, body = self.request(
                "POST",
                "/api/section",
                canonical(req),
                {"Content-Type": "application/json"},
            )
            self.assertEqual(status, 503)
            self.assertIn("budget", json.loads(body)["error"])
        self.assertEqual(self.section()["model_id"], "nist")

    def test_oracle_rejects_attribution_geometry_source_and_hash_mutations(self):
        original = self.section()
        mutations = [
            lambda r: r["result"]["section"]["segments"][0]["source_faces"].append(999),
            lambda r: r["result"]["section"]["nodes"][0]["point"].__setitem__(0, 0),
            lambda r: r["result"]["audit"].__setitem__("area", 1),
            lambda r: r.__setitem__("mesh_sha256", "0" * 64),
            lambda r: r["kernel_sources"].__setitem__("cpp/mesh.cpp", "0" * 64),
        ]
        from pavilion.source import digest

        for mutate in mutations:
            changed = copy.deepcopy(original)
            mutate(changed)
            content = {
                k: v
                for k, v in changed.items()
                if k not in {"report_sha256", "observed_native_ms", "timing_scope"}
            }
            changed["report_sha256"] = digest(canonical(content))
            with self.assertRaises(ValueError):
                verify(changed)


if __name__ == "__main__":
    unittest.main()
