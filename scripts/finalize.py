"""Inventory review artifacts, preserving any richer actual-browser capture manifest."""

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {
    ".git",
    ".runtime",
    "node_modules",
    "web-dist",
    "__pycache__",
    "test-results",
}


def record(path):
    raw = path.read_bytes()
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def main():
    screenshots = ROOT / "docs/screenshots"
    images = sorted(screenshots.glob("*.jpg")) if screenshots.exists() else []
    manifest = screenshots / "manifest.json"
    if images and not manifest.exists():
        from PIL import Image

        entries = []
        for path in images:
            with Image.open(path) as image:
                entries.append(
                    {**record(path), "width": image.width, "height": image.height}
                )
        manifest.write_text(
            json.dumps(
                {
                    "scope": "Actual running UI captures; see separate browser-session evidence for interactions and provenance",
                    "images": entries,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
    target = ROOT / "evidence/inventory.json"
    names = (
        subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT,
        )
        .decode("utf-8")
        .split("\0")
    )
    paths = [
        p
        for name in sorted(set(names))
        if name
        for p in [ROOT / name]
        if p.is_file()
        and p != target
        and not any(x in EXCLUDED for x in p.relative_to(ROOT).parts)
        and p.suffix not in (".pyc",)
    ]
    data = {
        "schema": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Exact retained source, documentation and evidence bytes; generated build/runtime/dependencies excluded. Inventory does not hash itself.",
        "files": [record(p) for p in sorted(paths)],
    }
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        json.dumps(
            {
                "files": len(paths),
                "bytes": sum(x["bytes"] for x in data["files"]),
                "screenshots": len(images),
            }
        )
    )


if __name__ == "__main__":
    main()
