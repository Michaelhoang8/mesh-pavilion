"""Independent reconciliation of actual UI downloads; imports no application helper."""

import argparse
import csv
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from verify_reference import require, source, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stem", type=Path, required=True)
    parser.add_argument(
        "--formats", nargs="+", choices=("json", "csv", "svg", "obj"), required=True
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.stem.with_suffix(".json").read_text(encoding="utf-8"))
    checked = verify(report)
    section = report["result"]["section"]
    results = {}
    for extension in args.formats:
        path = args.stem.with_suffix("." + extension)
        raw = path.read_bytes()
        results[extension] = {
            "file": path.as_posix(),
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        if extension == "csv":
            with path.open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                require(
                    reader.fieldnames
                    == [
                        "segment",
                        "endpoint",
                        "topological_key",
                        "x",
                        "y",
                        "z",
                        "u",
                        "v",
                        "source_faces",
                    ],
                    "CSV schema mismatch",
                )
                rows = list(reader)
            require(len(rows) == 2 * len(section["segments"]), "CSV row count mismatch")
            for i, segment in enumerate(section["segments"]):
                for k, node_id in enumerate(segment["nodes"]):
                    node = section["nodes"][node_id]
                    row = rows[2 * i + k]
                    require(
                        row["segment"] == str(i)
                        and row["endpoint"] == str(k)
                        and row["topological_key"] == node["key"],
                        "CSV endpoint identity mismatch",
                    )
                    require(
                        [float(row[x]) for x in ("x", "y", "z", "u", "v")]
                        == node["point"] + node["uv"],
                        "CSV round-trip coordinate mismatch",
                    )
                    require(
                        row["source_faces"]
                        == ";".join(map(str, segment["source_faces"])),
                        "CSV attribution mismatch",
                    )
            results[extension]["exact_rows"] = len(rows)
        elif extension == "obj":
            vertices, faces, _ = source(report["model_id"])
            observed_vertices = []
            observed_faces = []
            for line in raw.decode("utf-8").splitlines():
                parts = line.split()
                if not parts or parts[0] == "#":
                    continue
                if parts[0] == "v":
                    require(len(parts) == 4, "OBJ vertex shape")
                    p = [float(x) for x in parts[1:]]
                    require(all(math.isfinite(x) for x in p), "OBJ nonfinite")
                    observed_vertices.append(p)
                elif parts[0] == "f":
                    require(len(parts) == 4, "OBJ triangle shape")
                    observed_faces.append([int(x) - 1 for x in parts[1:]])
                else:
                    raise ValueError("Unexpected OBJ statement")
            flips = set(report["result"]["applied_flips"])
            expected_faces = [
                [f[0], f[2], f[1]] if i in flips else f for i, f in enumerate(faces)
            ]
            require(observed_vertices == vertices, "OBJ source coordinates changed")
            require(
                observed_faces == expected_faces,
                "OBJ faces differ from the accepted correction",
            )
            if report["model_id"] == "reversed" and report["parameters"]["repair"]:
                require(
                    flips == set(range(0, 7392, 113)),
                    "NIST fixture correction not exactly the authored reversal set",
                )
                require(
                    observed_faces == source("nist")[1],
                    "Corrected fixture differs from original NIST winding",
                )
            results[extension].update(
                {
                    "exact_vertices": len(vertices),
                    "exact_faces": len(faces),
                    "applied_flips": len(flips),
                }
            )
        elif extension == "svg":
            root = ET.fromstring(raw)
            namespace = "{http://www.w3.org/2000/svg}"
            require(
                root.tag == namespace + "svg" and set(root.attrib) == {"viewBox"},
                "SVG root contract",
            )
            require(
                [x.tag for x in root]
                == [namespace + "title", namespace + "metadata", namespace + "path"],
                "Unexpected SVG elements",
            )
            require(root[1].text == report["report_sha256"], "SVG report binding")
            require(
                set(root[2].attrib) == {"d", "fill", "stroke", "stroke-width"},
                "SVG path contract",
            )
            tokens = root[2].attrib["d"].split()
            require(len(tokens) == 6 * len(section["segments"]), "SVG segment count")
            for i, segment in enumerate(section["segments"]):
                part = tokens[6 * i : 6 * i + 6]
                require(part[0] == "M" and part[3] == "L", "SVG path command")
                a, b = [section["nodes"][x]["uv"] for x in segment["nodes"]]
                require(
                    [float(part[k]) for k in (1, 2, 4, 5)]
                    == [a[0], -a[1], b[0], -b[1]],
                    "SVG accepted coordinates mismatch",
                )
            values = [float(x) for x in re.split(r"\s+", root.attrib["viewBox"])]
            require(
                len(values) == 4
                and all(math.isfinite(x) for x in values)
                and values[2] > 0
                and values[3] > 0,
                "SVG viewBox invalid",
            )
            coordinates = [n["uv"] for n in section["nodes"]]
            low = [min((p[k] for p in coordinates), default=0) for k in (0, 1)]
            high = [max((p[k] for p in coordinates), default=1) for k in (0, 1)]
            pad = max(high[0] - low[0], high[1] - low[1], 1) * 0.05
            require(
                values
                == [
                    low[0] - pad,
                    -high[1] - pad,
                    high[0] - low[0] + 2 * pad,
                    high[1] - low[1] + 2 * pad,
                ],
                "SVG viewBox differs from section bounds",
            )
            require(
                root[2].attrib["fill"] == "none"
                and root[2].attrib["stroke"] == "#111"
                and float(root[2].attrib["stroke-width"]) == pad / 30,
                "SVG presentation contract",
            )
            results[extension]["exact_segments"] = len(section["segments"])
            results[extension]["viewbox_matches_section_bounds"] = True
    output = {
        "passed": True,
        "scope": "Actual browser download bytes independently reconciled against the original STL, attributed plane oracle and accepted native report; no application export helper imported.",
        "report": checked,
        "downloads": results,
    }
    args.output.write_text(
        json.dumps(output, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(output))


if __name__ == "__main__":
    main()
