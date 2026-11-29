"""Hosted CI Chromium workflow; local human-facing evidence is captured separately."""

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
            expect(page.locator("#pending")).to_have_text("Computed")
            expect(page.locator("#error")).to_be_hidden()
            expect(page.locator("#section-metrics")).to_contain_text("9,320.56")
            checks.append("Actual default native result and WebGL initialization")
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
                "66 face windings changed"
            )
            expect(page.locator("#audit-summary")).not_to_contain_text("196")
            checks.append("Reversed-face fixture and native correction")
            page.locator("#offset").fill("0")
            expect(page.locator("#pending")).to_have_text("Not computed")
            with page.expect_response(
                lambda r: r.url.endswith("/api/section") and r.request.method == "POST"
            ):
                page.locator("#compute").click()
            expect(page.locator("#section-warning")).to_contain_text("coplanar faces")
            expect(page.locator("#section-metrics")).to_contain_text("Withheld")
            checks.append(
                "Coplanar section with area withheld; draft vs accepted state"
            )
            page.locator("#source-button").click()
            expect(page.locator("#source-dialog")).to_contain_text(
                "Authored fault fixture"
            )
            page.locator('[data-close="source-dialog"]').click()
            page.locator("#offset").fill("8.5")
            with page.expect_response(
                lambda r: r.url.endswith("/api/section") and r.request.method == "POST"
            ):
                page.locator("#compute").click()
            expect(page.locator("#pending")).to_have_text("Computed")
            page.locator(".export summary").click()
            with page.expect_download() as dl:
                page.get_by_role("link", name="Study JSON", exact=True).click()
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "study.json"
                dl.value.save_as(path)
                subprocess.run(
                    [sys.executable, "scripts/verify_reference.py", str(path)],
                    cwd=ROOT,
                    check=True,
                )
                download_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            checks.append("Actual attachment download independently reconciled")
            page.locator(".export summary").click()
            page.locator("#file").set_input_files(
                {
                    "name": "invalid.stl",
                    "mimeType": "application/octet-stream",
                    "buffer": b"not a binary STL",
                }
            )
            expect(page.locator("#error")).to_contain_text("binary STL")
            expect(page.locator("#model")).to_have_value("reversed")
            checks.append("Rejected import retains current model")
            page.reload()
            expect(page.locator("#pending")).to_have_text("Computed")
            expect(page.locator("#model")).to_have_value("reversed")
            expect(page.locator("#repair-note")).to_contain_text(
                "66 face windings changed"
            )
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), "Mobile horizontal overflow"
            assert page.evaluate("document.fonts.check('16px Outfit')"), (
                "Bundled Outfit not loaded"
            )
            checks.append("Saved curated study re-execution and mobile width")
            page.goto(f"http://127.0.0.1:{port}/legacy/")
            expect(page.locator("#repair")).to_be_enabled()
            page.locator("#repair").click()
            expect(page.locator("#winding")).to_have_text("0")
            expect(page.locator("#error")).to_be_empty()
            checks.append("Real legacy worker analysis and winding repair")
            assert not errors, errors
            browser.close()
        output = {
            "passed": True,
            "scope": "Actual hosted Chromium workflow; not a full accessibility audit",
            "checks": checks,
            "download_sha256": download_hash,
            "runner": os.environ.get("RUNNER_OS"),
            "commit": os.environ.get("GITHUB_SHA"),
        }
        (ROOT / "evidence/browser-checks.json").write_text(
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
