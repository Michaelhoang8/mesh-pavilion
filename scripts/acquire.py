"""Explicit online acquisition; normal tests use the frozen original files."""

import hashlib
import json
import re
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = "https://www.nist.gov/el/intelligent-systems-division-73500/production-systems-group/nist-additive-manufacturing-test"
FILES = {
    "artifact.zip": "https://www.nist.gov/system/files/documents/el/isd/sbm/NIST-Test-Artifact-stl.zip",
    "engineering-drawing.pdf": "https://www.nist.gov/system/files/documents/el/isd/sbm/EngineeringDrawing.pdf",
    "design-paper.pdf": "https://www.nist.gov/system/files/documents/el/isd/sbm/Moylan-SFF-Test-Artifact.pdf",
    "publisher.html": PAGE,
}


def sanitize_publisher(data):
    """Retain source prose without redistributing embedded map-service credentials."""
    original = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    retained, count = re.subn(
        rb"(?<![A-Za-z0-9_])(?:sk|pk)\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
        b"[REDACTED_MAPBOX_ACCESS_TOKEN]",
        data,
    )
    return retained, {
        "original_response": original,
        "redaction": {
            "kind": "Embedded Mapbox access-token strings",
            "replacements": count,
            "scope": "Only matched credential strings are replaced; publisher prose and source-file links are unchanged.",
        },
    }


def main():
    directory = ROOT / "sources/nist"
    directory.mkdir(parents=True, exist_ok=True)
    records = []
    for name, url in FILES.items():
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=40) as response:
            data = response.read(8_000_001)
            if len(data) > 8_000_000:
                raise ValueError("Publisher file exceeds acquisition bound")
            record = {"file": name, "url": url, "resolved_url": response.url}
        if name == "publisher.html":
            data, metadata = sanitize_publisher(data)
            record.update(metadata)
        (directory / name).write_bytes(data)
        records.append(
            {**record, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        )
    with zipfile.ZipFile(directory / "artifact.zip") as archive:
        member = "NIST Test Artifact online.STL"
        if archive.namelist() != [member]:
            raise ValueError("Unexpected archive membership")
        raw = archive.read(member)
    (directory / "artifact.stl").write_bytes(raw)
    records.append(
        {
            "file": "artifact.stl",
            "archive_member": member,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    )
    manifest = {
        "schema": 1,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "publisher": "National Institute of Standards and Technology (NIST)",
        "title": "NIST Additive Manufacturing Test Artifact",
        "publisher_page": PAGE,
        "licence": "Public domain under 17 USC 105; see original publisher disclaimer.",
        "attribution": "Moylan, Slotwinski, Cooke, Jurrens and Donmez, NIST. Experimental design; no NIST endorsement or certification.",
        "units": "millimetres, established by Figure 7 caption in the design paper; STL itself has no unit metadata",
        "files": records,
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
