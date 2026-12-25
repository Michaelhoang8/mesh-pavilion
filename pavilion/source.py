"""Exact binary STL projection; no tolerance welding, scaling or inferred normals."""

import hashlib
import json
import math
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_TRIANGLES = 20000
MAX_BYTES = 84 + 50 * MAX_TRIANGLES


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def parse_stl(raw):
    if not isinstance(raw, bytes) or len(raw) < 134 or len(raw) > MAX_BYTES:
        raise ValueError(
            "Use a binary STL with 1–20,000 triangles (at most 1,000,084 bytes)."
        )
    count = struct.unpack_from("<I", raw, 80)[0]
    if not 1 <= count <= MAX_TRIANGLES or len(raw) != 84 + 50 * count:
        raise ValueError(
            "Binary STL triangle count must match the exact file length; ASCII STL is not supported here."
        )
    vertices, faces, lookup = [], [], {}
    nonzero_attributes = 0
    nonfinite_normals = 0
    for i in range(count):
        values = struct.unpack_from("<12fH", raw, 84 + 50 * i)
        nonzero_attributes += values[12] != 0
        nonfinite_normals += any(not math.isfinite(x) for x in values[:3])
        face = []
        for k in (3, 6, 9):
            point = tuple(0.0 if x == 0 else x for x in values[k : k + 3])
            if any(not math.isfinite(x) or abs(x) > 100000 for x in point):
                raise ValueError(
                    f"Triangle {i} has a nonfinite coordinate or magnitude above 100,000."
                )
            if point not in lookup:
                lookup[point] = len(vertices)
                vertices.append(list(point))
            face.append(lookup[point])
        faces.append(face)
    if len(vertices) < 3:
        raise ValueError("At least three distinct coordinate tuples are required.")
    return {"vertices": vertices, "faces": faces}, {
        "triangles": count,
        "exact_coordinate_vertices": len(vertices),
        "ignored_nonzero_attribute_words": nonzero_attributes,
        "ignored_nonfinite_stored_normals": nonfinite_normals,
        "projection": "Exact numeric float32 coordinate equality; +0/-0 normalized. No tolerance welding. Stored normals/header/colour attributes are not geometry.",
    }


def verified_source():
    directory = ROOT / "sources/nist"
    manifest_raw = (directory / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    files = {"manifest.json": manifest_raw}
    for entry in manifest["files"]:
        path = directory / entry["file"]
        if path.parent != directory or not path.is_file():
            raise ValueError("Invalid source manifest path")
        raw = path.read_bytes()
        if len(raw) != entry["bytes"] or digest(raw) != entry["sha256"]:
            raise ValueError(f"Frozen NIST source integrity failure: {entry['file']}")
        files[entry["file"]] = raw
    raw = files["artifact.stl"]
    mesh, interpretation = parse_stl(raw)
    return raw, mesh, interpretation, manifest, files


def presets(snapshot=None):
    raw, mesh, interpretation, manifest, _ = snapshot or verified_source()
    source_hash = digest(raw)
    source = {
        "title": "NIST test part",
        "kind": "publisher",
        "units": "mm",
        "source_sha256": source_hash,
        "source_url": manifest["publisher_page"],
        "interpretation": interpretation,
        "licence": manifest["licence"],
    }
    result = {"nist": {"mesh": mesh, "metadata": source, "raw": raw}}
    for slug, title, mutation in [
        ("reversed", "Some faces inside out", "every 113th face was turned inside out"),
        ("opening", "No bottom", "everything at the very bottom was taken away"),
        ("duplicate", "One face twice", "face 0 is in there twice"),
    ]:
        changed = json.loads(canonical(mesh))
        if slug == "reversed":
            for i in range(0, len(changed["faces"]), 113):
                changed["faces"][i][1:] = changed["faces"][i][1:][::-1]
        elif slug == "opening":
            changed["faces"] = [
                f
                for f in changed["faces"]
                if not all(changed["vertices"][i][2] == 0 for i in f)
            ]
        else:
            changed["faces"].append(changed["faces"][0][:])
        result[slug] = {
            "mesh": changed,
            "metadata": {
                **source,
                "title": title,
                "kind": "broken on purpose",
                "mutation": mutation,
            },
        }
    for key, model in result.items():
        model["id"] = key
        model["mesh_sha256"] = digest(canonical(model["mesh"]))
    return result
