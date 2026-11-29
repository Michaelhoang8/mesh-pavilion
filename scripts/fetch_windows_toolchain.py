"""Optional standalone Windows compiler bootstrap; exact official release archive."""

import hashlib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "llvm-mingw-20261117-ucrt-x86_64"
SHA256 = "4d002e330a0f703625aa5ccbc37e96f8f824413e163bfc7336774aabd2c3a412"
URL = f"https://github.com/mstorsjo/llvm-mingw/releases/download/20261117/{NAME}.zip"


def main():
    target = ROOT / ".runtime/toolchain"
    target.mkdir(parents=True, exist_ok=True)
    archive = target / (NAME + ".zip")
    if not archive.exists():
        with (
            urllib.request.urlopen(URL, timeout=90) as response,
            archive.open("wb") as stream,
        ):
            total = 0
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > 500_000_000:
                    raise ValueError("Toolchain archive too large")
                stream.write(chunk)
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError(
                "Toolchain archive hash mismatch; remove only the incomplete owned archive and retry"
            )
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            if not (target / entry.filename).resolve().is_relative_to(target.resolve()):
                raise ValueError("Archive path escapes owned toolchain directory")
        bundle.extractall(target)
    print(target / NAME / "bin/clang++.exe")


if __name__ == "__main__":
    main()
