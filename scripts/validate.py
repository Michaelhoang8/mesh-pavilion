"""Execute required checks once and retain commands, output identities and source binding."""

import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    commands = [
        [npm, "run", "build"],
        ["node", "--test"],
        [npm, "run", "check"],
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        [sys.executable, "scripts/qualify_native.py"],
        [
            sys.executable,
            "scripts/verify_reference.py",
            "evidence/native-cases.json",
            "--output",
            "evidence/independent-reconciliation.json",
        ],
    ]
    results = []
    for i, command in enumerate(commands):
        run = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=180)
        output = run.stdout + run.stderr
        (ROOT / f".runtime/check-{i}.log").write_bytes(output)
        results.append(
            {
                "command": command,
                "exit_code": run.returncode,
                "output_sha256": hashlib.sha256(output).hexdigest(),
                "output_tail": output.decode("utf-8", errors="replace")[-1800:],
            }
        )
        print("PASS" if run.returncode == 0 else "FAIL", command)
        if run.returncode:
            raise RuntimeError(output.decode("utf-8", errors="replace")[-8000:])
    paths = []
    for directory in ("pavilion", "cpp", "web", "scripts", "tests"):
        paths.extend(
            p
            for p in (ROOT / directory).rglob("*")
            if p.is_file()
            and p.suffix in (".py", ".cpp", ".hpp", ".js", ".html", ".css")
        )
    paths += [
        ROOT / x
        for x in (
            "serve.py",
            "run.py",
            "core.js",
            "app.js",
            "worker.js",
            "package.json",
            "package-lock.json",
            "vite.config.js",
        )
    ]
    record = {
        "passed": True,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "checks": results,
        "native_build": json.loads(
            (ROOT / ".runtime/build.json").read_text(encoding="utf-8")
        ),
        "source_sha256": {
            p.relative_to(ROOT).as_posix(): hashlib.sha256(
                p.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            for p in sorted(paths)
        },
    }
    (ROOT / "evidence/local-checks.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
