"""Exports use accepted report geometry, never the current unsolved form."""

import csv
import io
import json


def obj(model, report):
    flipped = set(report["result"]["applied_flips"])
    lines = [
        "# Mesh Pavilion; coordinate values retained",
        "# mesh_sha256 " + model["mesh_sha256"],
        "# units " + model["metadata"]["units"],
    ]
    lines += [
        "v " + " ".join(format(x, ".17g") for x in p) for p in model["mesh"]["vertices"]
    ]
    for i, f in enumerate(model["mesh"]["faces"]):
        face = [f[0], f[2], f[1]] if i in flipped else f
        lines.append("f " + " ".join(str(x + 1) for x in face))
    return ("\n".join(lines) + "\n").encode()


def section_csv(report):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "segment",
            "endpoint",
            "topological_key",
            "x",
            "y",
            "z",
            "u",
            "v",
            "source_faces",
        ]
    )
    section = report["result"]["section"]
    for i, segment in enumerate(section["segments"]):
        for k, node_id in enumerate(segment["nodes"]):
            node = section["nodes"][node_id]
            writer.writerow(
                [
                    i,
                    k,
                    node["key"],
                    *[format(x, ".17g") for x in node["point"] + node["uv"]],
                    ";".join(map(str, segment["source_faces"])),
                ]
            )
    return stream.getvalue().encode()


def section_svg(report):
    section = report["result"]["section"]
    nodes = section["nodes"]
    lo = [min((n["uv"][k] for n in nodes), default=0) for k in (0, 1)]
    hi = [max((n["uv"][k] for n in nodes), default=1) for k in (0, 1)]
    pad = max(hi[0] - lo[0], hi[1] - lo[1], 1) * 0.05
    view = [lo[0] - pad, -hi[1] - pad, hi[0] - lo[0] + 2 * pad, hi[1] - lo[1] + 2 * pad]
    paths = []
    for segment in section["segments"]:
        a, b = (nodes[i]["uv"] for i in segment["nodes"])
        paths.append(f"M {a[0]:.17g} {-a[1]:.17g} L {b[0]:.17g} {-b[1]:.17g}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(map(str, view))}"><title>Accepted Mesh Pavilion section</title>'
        f'<metadata>{report["report_sha256"]}</metadata><path d="{" ".join(paths)}" fill="none" stroke="#111" stroke-width="{pad / 30}"/></svg>\n'
    ).encode()


def report_json(report):
    return (
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    ).encode("utf-8")
