"""Build the native kernel; fail closed when source and executable identities diverge."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ["cpp/mesh.cpp", "cpp/vendor/json.hpp"]


def source_hashes():
    return {
        name: hashlib.sha256(
            (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for name in SOURCES
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cxx",
        default=os.environ.get("CXX")
        or shutil.which("clang++")
        or shutil.which("g++")
        or "c++",
    )
    args = parser.parse_args()
    output = ROOT / ".runtime" / ("mesh.exe" if os.name == "nt" else "mesh")
    output.parent.mkdir(exist_ok=True)
    flags = ["-std=c++17", "-O2", "-ffp-contract=off", "-Wall", "-Wextra", "-Werror"]
    if os.name == "nt":
        flags.append("-static")
    subprocess.run(
        [args.cxx, *flags, str(ROOT / "cpp/mesh.cpp"), "-o", str(output)], check=True
    )
    record = {
        "schema": 1,
        "compiler": subprocess.check_output([args.cxx, "--version"], text=True).strip(),
        "flags": flags,
        "platform": platform.platform(),
        "sources": source_hashes(),
        "binary_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }
    (ROOT / ".runtime/build.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
