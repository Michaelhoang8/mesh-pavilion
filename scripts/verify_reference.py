"""Independent STL/section reconciliation; imports no application or C++ implementation."""

import argparse
import collections
import hashlib
import json
import math
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close(a, b, context, atol=2e-8, rtol=2e-11):
    require(
        type(a) in (float, int) and math.isfinite(a),
        context + ": nonfinite/missing value",
    )
    require(abs(a - b) <= atol + rtol * abs(b), f"{context}: {a} != {b}")


def source(model_id):
    manifest = json.loads(
        (ROOT / "sources/nist/manifest.json").read_text(encoding="utf-8")
    )
    for entry in manifest["files"]:
        raw = (ROOT / "sources/nist" / entry["file"]).read_bytes()
        require(
            sha(raw) == entry["sha256"] and len(raw) == entry["bytes"],
            "Source bytes changed",
        )
    raw = (ROOT / "sources/nist/artifact.stl").read_bytes()
    with zipfile.ZipFile(ROOT / "sources/nist/artifact.zip") as archive:
        require(
            archive.read("NIST Test Artifact online.STL") == raw,
            "STL differs from archive",
        )
    (count,) = struct.unpack_from("<I", raw, 80)
    require(
        count == 7392 and len(raw) == 84 + 50 * count, "Pinned STL count/length changed"
    )
    vertices, faces, seen = [], [], {}
    for row in struct.iter_unpack("<12fH", raw[84:]):
        face = []
        for start in (3, 6, 9):
            point = tuple(float(x) + 0.0 for x in row[start : start + 3])
            require(
                all(math.isfinite(x) for x in point), "Invalid publisher coordinate"
            )
            if point not in seen:
                seen[point] = len(vertices)
                vertices.append(list(point))
            face.append(seen[point])
        faces.append(face)
    require(len(vertices) == 3688, "Pinned source vertex count changed")
    if model_id == "reversed":
        faces = [[f[0], f[2], f[1]] if i % 113 == 0 else f for i, f in enumerate(faces)]
    elif model_id == "opening":
        faces = [f for f in faces if not all(vertices[x][2] == 0 for x in f)]
    elif model_id == "duplicate":
        faces.append(faces[0][:])
    else:
        require(
            model_id == "nist",
            "Independent oracle accepts only frozen source/declared fixtures",
        )
    return vertices, faces, sha(raw)


def subtract(a, b):
    return [x - y for x, y in zip(a, b)]


def determinant(a, b, c):
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def projected_nodes(vertices, faces, normal, offset, epsilon):
    distances = [sum(x * y for x, y in zip(normal, p)) - offset for p in vertices]
    signs = [1 if x > epsilon else -1 if x < -epsilon else 0 for x in distances]
    positions = {}
    segments = collections.defaultdict(list)
    coplanar, tangent = [], []
    for fi, face in enumerate(faces):
        if all(signs[x] == 0 for x in face):
            coplanar.append(fi)
            continue
        keys = set()
        for vertex in face:
            if signs[vertex] == 0:
                key = f"v:{vertex}"
                positions[key] = [
                    x - normal[k] * distances[vertex]
                    for k, x in enumerate(vertices[vertex])
                ]
                keys.add(key)
        for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            if signs[a] * signs[b] >= 0:
                continue
            a, b = sorted((a, b))
            key = f"e:{a}:{b}"
            # Weighted endpoint formulation, separate from native lerp expression.
            da, db = distances[a], distances[b]
            positions[key] = [
                (da * y - db * x) / (da - db) for x, y in zip(vertices[a], vertices[b])
            ]
            keys.add(key)
        if len(keys) == 2:
            segments[tuple(sorted(keys))].append(fi)
        elif len(keys) == 1:
            tangent.append(fi)
    return positions, dict(segments), coplanar, tangent


def vertical_strip_area(segments):
    """Integrate even–odd vertical intersections; no contour tracing or nesting tree."""
    cuts = sorted({p[0] for pair in segments for p in pair})
    pieces = []
    for left, right in zip(cuts, cuts[1:]):
        mid = (left + right) / 2
        if not left < mid < right:
            continue
        ys = []
        for a, b in segments:
            if min(a[0], b[0]) < mid < max(a[0], b[0]):
                ys.append(a[1] + (mid - a[0]) * (b[1] - a[1]) / (b[0] - a[0]))
        ys.sort()
        require(len(ys) % 2 == 0, "Odd independent strip intersection count")
        pieces.append(
            (right - left) * math.fsum(ys[k + 1] - ys[k] for k in range(0, len(ys), 2))
        )
    return math.fsum(pieces)


def verify(report):
    require(report["schema"] == "mesh-pavilion-study-v1", "Wrong report schema")
    content = {
        k: v
        for k, v in report.items()
        if k not in {"report_sha256", "observed_native_ms", "timing_scope"}
    }
    require(
        sha(encoded(content)) == report["report_sha256"], "Report content hash mismatch"
    )
    require(
        set(report["kernel_sources"]) == {"cpp/mesh.cpp", "cpp/vendor/json.hpp"},
        "Kernel inventory mismatch",
    )
    for name, expected in report["kernel_sources"].items():
        require(
            sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) == expected,
            "Kernel source binding mismatch",
        )
    vertices, faces, raw_hash = source(report["model_id"])
    require(report["model"]["source_sha256"] == raw_hash, "Source binding mismatch")
    require(
        report["mesh_sha256"] == sha(encoded({"vertices": vertices, "faces": faces})),
        "Indexed model hash mismatch",
    )
    a = report["result"]["audit"]
    require(
        (a["vertices"], a["triangles"]) == (len(vertices), len(faces)),
        "Audit row count mismatch",
    )
    edges = collections.Counter(
        tuple(sorted((f[k], f[(k + 1) % 3]))) for f in faces for k in range(3)
    )
    require(a["edges"] == len(edges), "Edge count mismatch")
    require(
        {tuple(x) for x in a["boundary_edges"]}
        == {x for x, n in edges.items() if n == 1},
        "Boundary edges mismatch",
    )
    require(
        {tuple(x) for x in a["nonmanifold_edges"]}
        == {x for x, n in edges.items() if n > 2},
        "Nonmanifold edges mismatch",
    )
    areas, volumes = [], []
    applied = set(report["result"]["applied_flips"])
    require(
        len(applied) == len(report["result"]["applied_flips"]),
        "Duplicate repair indices",
    )
    require(
        all(type(i) is int and 0 <= i < len(faces) for i in applied),
        "Repair indices out of range",
    )
    if report["parameters"]["repair"]:
        require(
            applied == set(report["result"]["audit"]["flip_faces"]),
            "Applied correction differs from proposal",
        )
    else:
        require(not applied, "Unexpected repair")
    for i, face in enumerate(faces):
        p, q, r = [vertices[x] for x in face]
        x, y = subtract(q, p), subtract(r, p)
        areas.append(
            math.hypot(
                x[1] * y[2] - x[2] * y[1],
                x[2] * y[0] - x[0] * y[2],
                x[0] * y[1] - x[1] * y[0],
            )
            / 2
        )
        volumes.append(determinant(p, q, r) / 6 * (-1 if i in applied else 1))
    close(a["area"], math.fsum(areas), "Surface area")
    components = report["result"]["effective_audit"]["components"]
    if len(components) == 1 and components[0]["signed_volume"] is not None:
        close(
            components[0]["signed_volume"],
            math.fsum(volumes),
            "Algebraic volume",
            atol=2e-7,
        )
    params = report["parameters"]
    normal = params["normal"]
    magnitude = math.sqrt(sum(x * x for x in normal))
    normal = [x / magnitude for x in normal]
    positions, expected, coplanar, tangent = projected_nodes(
        vertices, faces, normal, params["offset"], params["epsilon"]
    )
    section = report["result"]["section"]
    for x, y in zip(section["normal"], normal):
        close(x, y, "Normalized plane", atol=1e-14)
    require(
        section["coplanar_faces"] == coplanar and section["tangent_faces"] == tangent,
        "Plane degeneracy attribution mismatch",
    )
    actual = {}
    for segment in section["segments"]:
        keys = tuple(sorted(section["nodes"][i]["key"] for i in segment["nodes"]))
        require(keys not in actual, "Duplicate reported section segment")
        actual[keys] = segment["source_faces"]
    require(actual == expected, "Independent face/segment attribution mismatch")
    max_delta = 0.0
    for node in section["nodes"]:
        require(node["key"] in positions, "Unknown section endpoint")
        for x, y in zip(node["point"], positions[node["key"]]):
            close(x, y, "Section endpoint")
            max_delta = max(max_delta, abs(x - y))
        close(
            sum(x * y for x, y in zip(normal, node["point"])),
            params["offset"],
            "Point lies on plane",
        )
    total = math.fsum(math.dist(positions[a], positions[b]) for a, b in expected)
    close(section["length"], total, "Section length")
    # Independently form a stable plane basis, not the report's UV values.
    pivot = min(range(3), key=lambda k: abs(normal[k]))
    axis = [float(k == pivot) for k in range(3)]
    u = [
        axis[1] * normal[2] - axis[2] * normal[1],
        axis[2] * normal[0] - axis[0] * normal[2],
        axis[0] * normal[1] - axis[1] * normal[0],
    ]
    length = math.hypot(*u)
    u = [x / length for x in u]
    v = [
        normal[1] * u[2] - normal[2] * u[1],
        normal[2] * u[0] - normal[0] * u[2],
        normal[0] * u[1] - normal[1] * u[0],
    ]
    uv = {
        key: [math.fsum(x * y for x, y in zip(p, axis)) for axis in (u, v)]
        for key, p in positions.items()
    }
    for node in section["nodes"]:
        for x, y in zip(node["uv"], uv[node["key"]]):
            close(x, y, "Section coordinate frame")
    area = None
    if section["even_odd_area"] is not None:
        require(
            not coplanar
            and not tangent
            and not section["open_nodes"]
            and not section["branch_nodes"]
            and not section["zero_length_segments"]
            and section["intersections"] == 0
            and not section["intersection_check_capped"]
            and not section["nesting_check_capped"],
            "Area reported despite declared ambiguity",
        )
        area = vertical_strip_area([(uv[a], uv[b]) for a, b in expected])
        close(
            section["even_odd_area"], area, "Independent even–odd strip area", atol=5e-7
        )
    return {
        "model_id": report["model_id"],
        "report_sha256": report["report_sha256"],
        "triangles": len(faces),
        "exact_segments": len(expected),
        "independent_even_odd_area": area,
        "max_endpoint_delta": max_delta,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    results = []
    for path in args.reports:
        value = json.loads(path.read_text(encoding="utf-8"))
        reports = value["reports"] if "reports" in value else [value]
        results.extend(verify(r) for r in reports)
    output = {
        "passed": True,
        "method": "Independent original binary STL decode, edge counter, determinant/area sums, weighted plane intersections and vertical-strip even–odd integration; no application imports.",
        "cases": results,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(output, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    print(
        json.dumps(
            {
                "passed": True,
                "cases": len(results),
                "segments": sum(x["exact_segments"] for x in results),
                "max_endpoint_delta": max(x["max_endpoint_delta"] for x in results),
            }
        )
    )


if __name__ == "__main__":
    main()
