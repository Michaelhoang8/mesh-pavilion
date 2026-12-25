"""Use every page in a real browser: python scripts/browser_checks.py"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    port = 18914
    log = tempfile.TemporaryFile(mode="w+b")
    server = subprocess.Popen(
        [sys.executable, "serve.py", "--port", str(port)],
        cwd=ROOT,
        stdout=log,
        stderr=log,
    )
    checks = []
    try:
        for _ in range(80):
            if server.poll() is not None:
                raise RuntimeError("Preview failed to start")
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/models", timeout=1
                ):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Preview readiness deadline")
        with sync_playwright() as p:
            browser = p.chromium.launch(
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                ]
            )
            page = browser.new_page(
                viewport={"width": 1440, "height": 1000}, reduced_motion="reduce"
            )
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{port}/")
            expect(page.locator("#pending")).to_have_text("Done.")
            expect(page.locator("#error")).to_be_hidden()
            expect(page.locator("#section-metrics")).to_contain_text("9,320.56")
            checks.append("Opens, and cuts the NIST part")
            with page.expect_response(
                lambda r: r.url.endswith("/api/section") and r.request.method == "POST"
            ):
                page.locator("#model").select_option("reversed")
            expect(page.locator("#compute")).to_be_enabled()
            expect(page.locator("#audit-summary")).to_contain_text("196")
            with page.expect_response(
                lambda r: r.url.endswith("/api/section") and r.request.method == "POST"
            ):
                page.locator("#repair").click()
            expect(page.locator("#repair-note")).to_contain_text(
                "66 faces turned round"
            )
            expect(page.locator("#audit-summary")).not_to_contain_text("196")
            checks.append("Finds and turns round inside-out faces")
            page.locator("#offset").fill("0")
            expect(page.locator("#pending")).to_have_text("Not cut yet.")
            with page.expect_response(
                lambda r: r.url.endswith("/api/section") and r.request.method == "POST"
            ):
                page.locator("#compute").click()
            expect(page.locator("#section-warning")).to_contain_text("lie flat along the cut")
            expect(page.locator("#section-metrics")).to_contain_text("Can’t say")
            checks.append(
                "Won't guess when a cut lies along a face"
            )
            page.locator("#source-button").click()
            expect(page.locator("#source-dialog")).to_contain_text(
                "broken on purpose"
            )
            page.locator('[data-close="source-dialog"]').click()
            page.locator("#offset").fill("8.5")
            with page.expect_response(
                lambda r: r.url.endswith("/api/section") and r.request.method == "POST"
            ):
                page.locator("#compute").click()
            expect(page.locator("#pending")).to_have_text("Done.")
            with page.expect_download() as dl:
                page.get_by_role("link", name="everything (JSON)", exact=True).click()
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "study.json"
                dl.value.save_as(path)
                subprocess.run(
                    [sys.executable, "scripts/verify_reference.py", str(path)],
                    cwd=ROOT,
                    check=True,
                )
                download_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            checks.append("A saved file, worked out again separately")
            page.locator("#file").set_input_files(
                {
                    "name": "invalid.stl",
                    "mimeType": "application/octet-stream",
                    "buffer": b"not a binary STL",
                }
            )
            expect(page.locator("#error")).to_contain_text("binary STL")
            expect(page.locator("#model")).to_have_value("reversed")
            checks.append("Says no to a bad file and keeps the model")
            page.reload()
            expect(page.locator("#pending")).to_have_text("Done.")
            expect(page.locator("#model")).to_have_value("reversed")
            expect(page.locator("#repair-note")).to_contain_text(
                "66 faces turned round"
            )
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), "Mobile horizontal overflow"
            assert page.evaluate("document.fonts.check('16px Lines')"), (
                "Our font did not load"
            )
            checks.append("Remembers after a reload, and fits a phone")
            page.set_viewport_size({"width": 1300, "height": 1000})
            page.goto(f"http://127.0.0.1:{port}/print")
            expect(page.locator("#save")).to_be_enabled(timeout=90000)
            expect(page.locator("#facts")).to_contain_text("2 h 54")
            assert page.evaluate("document.fonts.check('16px Lines')")
            page.locator("#when").fill("500")
            expect(page.locator("#clock")).to_have_text("1 h 27 of 2 h 54")
            page.locator("#layer").fill("1")
            expect(page.locator("#layero")).to_contain_text("1 of 85")
            # A 10 mm cube of our own.
            corners = [(x, y, z) for z in (0, 10) for y in (0, 10) for x in (0, 10)]
            sides = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
            text = "solid cube\n" + "".join(
                "vertex {} {} {}\n".format(*corners[i])
                for a, b, c, d in sides
                for i in (a, b, c, a, c, d)
            )
            page.locator("#file").set_input_files(
                {"name": "cube.stl", "mimeType": "model/stl", "buffer": text.encode()}
            )
            expect(page.locator("#note")).to_contain_text(
                "cube, 10 × 10 × 10 mm", timeout=60000
            )
            with page.expect_download() as dl:
                page.locator("#save").click()
            assert dl.value.suggested_filename == "cube.gcode"
            lines = Path(dl.value.path()).read_text().splitlines()
            assert sum(line.startswith(";LAYER:") for line in lines) == 50
            page.locator("#file").set_input_files(
                {"name": "no.stl", "mimeType": "model/stl", "buffer": b"not a model"}
            )
            expect(page.locator("#note")).to_contain_text("doesn’t look like an STL")
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            checks.append("Slices the NIST part and one of our own, and saves the printer file")
            page.goto(f"http://127.0.0.1:{port}/gauge")
            expect(page.locator("h1").first).to_be_visible()
            checks.append("The gauge page opens")
            assert not errors, errors
            browser.close()
        output = {
            "passed": True,
            "checks": checks,
            "download_sha256": download_hash,
            "runner": os.environ.get("RUNNER_OS"),
            "commit": os.environ.get("GITHUB_SHA"),
        }
        (ROOT / ".runtime/browser-checks.json").write_text(
            json.dumps(output, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        print(json.dumps(output))
    finally:
        server.terminate()
        try:
            server.wait(timeout=6)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
        log.seek(0)
        (ROOT / ".runtime/browser-server.log").write_bytes(log.read())
        log.close()


if __name__ == "__main__":
    main()
