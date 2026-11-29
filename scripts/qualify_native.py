"""Retain actual native executions against source and explicitly authored faults."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pavilion.engine import Engine  # noqa: E402
from pavilion.source import presets  # noqa: E402


def main():
    engine = Engine()
    models = presets()
    cases = [("nist", [0, 0, 1], z, False) for z in (0, 1.25, 8.5, 10, 16.25, 17)]
    cases += [
        ("nist", [1, 0, 0], 70.25, False),
        ("nist", [0.6, 0, 0.8], 46.25, False),
        ("nist", [0.2, -0.4, 0.8], 5.25, False),
        ("reversed", [0, 0, 1], 8.5, False),
        ("reversed", [0, 0, 1], 8.5, True),
        ("opening", [1, 0, 0], 70.25, False),
        ("duplicate", [0, 0, 1], 8.5, False),
    ]
    reports = [
        engine.evaluate(
            models[key], {"normal": n, "offset": d, "epsilon": 1e-7, "repair": repair}
        )
        for key, n, d, repair in cases
    ]
    target = ROOT / "evidence/native-cases.json"
    target.write_text(
        json.dumps(
            {
                "schema": 1,
                "scope": "Executed native source cases and declared source-derived fault fixtures; local subprocess times are observations, not benchmarks.",
                "build": engine.build,
                "reports": reports,
            },
            separators=(",", ":"),
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Retained {len(reports)} native reports; {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
