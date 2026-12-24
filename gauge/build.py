"""Read two real parts, design a gauge for each hole pattern, and write everything the page needs.

    pip install -r requirements.txt
    python build.py

For every gauge this makes a STEP file for a machine shop, a drawing with a hole table, and proves
that a perfect part drops onto it: the two solids are intersected and must share no volume.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import numpy as np
import tolerances
from drawing import draw
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_ReturnStatus
from OCP.Interface import Interface_Static
from OCP.Message import Message, Message_Gravity
from OCP.STEPControl import STEPControl_Reader, STEPControl_StepModelType, STEPControl_Writer
from OCP.TopAbs import TopAbs_Orientation, TopAbs_ShapeEnum
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from step21 import read

HERE = Path(__file__).parent
PLATE = 10.0  # thickness of the gauge plate
WEAR = 0.05  # pins are made this share of the tolerance bigger, so a worn or imperfect gauge never passes a bad part

PARTS = [
    {
        "file": "nist_stc_08_asme1_ap242-e3.stp",
        "id": "tray",
        "title": "Instrument tray",
        "up": (0, 0, 1),
        "x": (1, 0, 0),
        "gauges": [{"id": "panel", "title": "Fourteen screw holes", "touch": 48.26, "origin": "B", "toward": "C", "ids": [98, 100, 102], "spacing": [99, 101, 103], "holds": [130, 96]}],
    },
    {
        "file": "nist_stc_09_asme1_ap242-e4.stp",
        "id": "plate",
        "title": "Mounting plate",
        "up": (0, 1, 0),
        "x": (1, 0, 0),
        "gauges": [
            {"id": "corners", "title": "Corner holes", "touch": 3.03784, "origin": "B", "toward": "C", "ids": [9006], "spacing": [], "holds": [None, None]},
            {"id": "connector", "title": "Connector holes", "touch": 3.03784, "origin": "D", "toward": "E", "ids": [9439], "spacing": [], "holds": "loose"},
        ],
    },
]  # fmt: skip


def explore(shape, kind):
    e = TopExp_Explorer(shape, kind)
    while e.More():
        yield e.Current()
        e.Next()


def volume(shape) -> float:
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, g)
    return g.Mass()


def load_solid(path: Path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_ReturnStatus.IFSelect_RetDone:
        raise ValueError(path)
    reader.TransferRoots()
    return next(explore(reader.OneShape(), TopAbs_ShapeEnum.TopAbs_SOLID))


def face_ids(path: Path, solid) -> list[int]:
    """Which record in the file each face of the solid came from.

    The geometry library keeps faces in the order the file lists them. Every cylinder is checked
    against the radius written in its record, so a library that stopped doing so would be caught.
    """
    model = read(path)
    scale = tolerances.Reader(model).scale
    solid_record = model.of("MANIFOLD_SOLID_BREP")[0]
    ids = [int(f) for f in model[solid_record.args[1]].args[1]]
    faces = list(explore(solid, TopAbs_ShapeEnum.TopAbs_FACE))
    if len(ids) != len(faces):
        raise ValueError("face count differs from the file")
    from OCP.BRepAdaptor import BRepAdaptor_Surface

    for ref, face in zip(ids, faces, strict=True):
        surface = model[model[ref].args[2]]
        found = BRepAdaptor_Surface(TopoDS.Face(face))
        cylinder = "Cylinder" in str(found.GetType())
        if cylinder != ("CYLINDRICAL_SURFACE" in surface) or (
            cylinder and abs(found.Cylinder().Radius() - surface.args[2] * scale) > 1e-6
        ):
            raise ValueError(f"face #{ref} does not match its record")
    return ids


class Packer:
    """Triangles and edges as 16-bit whole numbers, a few hundredths of a millimetre apart."""

    def __init__(self, shape) -> None:
        box = Bnd_Box()
        BRepBndLib.Add_s(shape, box)
        lo, hi = box.CornerMin(), box.CornerMax()
        self.low = np.array([lo.X(), lo.Y(), lo.Z()])
        self.step = float((np.array([hi.X(), hi.Y(), hi.Z()]) - self.low).max()) / 65000
        self.shape = shape

    def pack(self, points) -> str:
        whole = np.clip(np.round((np.asarray(points) - self.low) / self.step), 0, 65535).astype("<u2")
        return base64.b64encode(whole.tobytes()).decode()

    def result(self, ids=None, coarse=0.15) -> dict:
        BRepMesh_IncrementalMesh(self.shape, coarse, False, 0.35, True)
        points, triangles, owner = [], [], []
        for n, f in enumerate(explore(self.shape, TopAbs_ShapeEnum.TopAbs_FACE)):
            face, where = TopoDS.Face(f), TopLoc_Location()
            mesh = BRep_Tool.Triangulation_s(face, where)
            if mesh is None:
                continue
            move, base = where.Transformation(), len(points)
            for i in range(1, mesh.NbNodes() + 1):
                p = mesh.Node(i).Transformed(move)
                points.append((p.X(), p.Y(), p.Z()))
            flip = face.Orientation() == TopAbs_Orientation.TopAbs_REVERSED
            for i in range(1, mesh.NbTriangles() + 1):
                a, b, c = mesh.Triangle(i).Get()
                triangles.append((base + a - 1, base + (c if flip else b) - 1, base + (b if flip else c) - 1))
                owner.append(ids[n] if ids else n)
        lines, seen = [], set()
        for e in explore(self.shape, TopAbs_ShapeEnum.TopAbs_EDGE):
            edge = TopoDS.Edge(e)
            if BRep_Tool.Degenerated_s(edge):
                continue
            curve = BRepAdaptor_Curve(edge)
            walk = GCPnts_QuasiUniformDeflection(curve, 0.12)
            line = [walk.Value(i) for i in range(1, walk.NbPoints() + 1)]
            line = [(round(p.X(), 3), round(p.Y(), 3), round(p.Z(), 3)) for p in line]
            key = frozenset((line[0], line[-1], line[len(line) // 2]))
            if key in seen:
                continue
            seen.add(key)
            for a, b in zip(line, line[1:], strict=False):
                lines += [a, b]
        runs, last = [], None  # faces come out together, so say "the next n triangles are face f"
        for o in owner:
            if o == last:
                runs[-1][1] += 1
            else:
                runs.append([o, 1])
                last = o
        return {
            "low": self.low.round(4).tolist(), "step": self.step, "points": self.pack(points),
            "triangles": base64.b64encode(np.array(triangles, "<u4" if len(points) > 65535 else "<u2").tobytes()).decode(),
            "wide": len(points) > 65535, "faces": runs, "lines": self.pack(lines),
        }  # fmt: skip


def frame(part: dict, touch: float):
    """The gauge's own axes: x along the part, z out of the face it rests on."""
    up, x = np.array(part["up"], float), np.array(part["x"], float)
    return x, np.cross(up, x), up, up * touch


def extent(solid, along: np.ndarray, faces: list[int], ids: list[int]) -> tuple[float, float]:
    """How deep a hole runs, measured along the gauge's upward direction."""
    lows, highs = [], []
    for ref, f in zip(ids, explore(solid, TopAbs_ShapeEnum.TopAbs_FACE), strict=True):
        if ref in faces:
            for v in explore(f, TopAbs_ShapeEnum.TopAbs_VERTEX):
                p = BRep_Tool.Pnt_s(TopoDS.Vertex(v))
                h = float(np.dot(along, (p.X(), p.Y(), p.Z())))
                lows.append(h)
                highs.append(h)
    return min(lows), max(highs)


def design(part: dict, spec: dict, info: tolerances.Part, solid, ids: list[int]) -> dict:
    x, y, up, _ = frame(part, spec["touch"])
    by_id = {q.id: q for q in info.requirements}
    flat = lambda p: (float(np.dot(p, x)), float(np.dot(p, y)))  # noqa: E731

    def datum_hole(letter):
        q = next(q for q in info.requirements if letter in q.names and q.size and q.holes)
        return q

    holes = []

    def add(q, h, role, tolerance):
        same = [f for f in q.faces if (o := reader.hole(f)) and flat(o.at) == flat(h.at)]
        lo, hi = extent(solid, up, same, ids)
        holes.append({
            "at": flat(h.at), "low": round(q.size.smallest, 4), "high": round(q.size.largest, 4), "nominal": q.size.nominal,
            "tolerance": tolerance, "pin": round(q.size.smallest - tolerance, 4), "role": role, "requirement": q.id,
            "bottom": round(lo - spec["touch"], 3), "top": round(hi - spec["touch"], 3), "faces": same,
        })  # fmt: skip

    reader = tolerances.Reader(read(HERE / "parts" / part["file"]))
    loose = spec["holds"] == "loose"
    first, second = datum_hole(spec["origin"]), datum_hole(spec["toward"])
    # The tightest rule that ties a reference hole to the ones before it.
    add(first, first.holes[0], spec["origin"], min(q.value for q in info.requirements if spec["origin"] in q.names and q.datums == ["A"]))
    for h in second.holes:
        t = min(q.value for q in info.requirements if spec["toward"] in q.names and spec["origin"] in " ".join(q.datums) or q is second)
        add(second, h, spec["toward"], t)
    start = len(holes)
    for i in spec["ids"]:
        for h in by_id[i].holes:
            add(by_id[i], h, "hole", by_id[i].value)
    everything = list(range(len(holes)))
    checks = [{"holes": everything if loose else everything[start:], "move": "floats" if loose else "locked", "what": "place"}]
    checks[0]["pins"] = [holes[i]["pin"] for i in checks[0]["holes"]]
    for i in spec["spacing"]:
        group = [k for k in everything if {tuple(h.at) for h in by_id[i].holes} and holes[k]["at"] in [flat(h.at) for h in by_id[i].holes]]
        checks.append({"holes": group, "move": "slides", "what": "spacing", "requirement": i, "pins": [round(holes[k]["low"] - by_id[i].value, 4) for k in group]})

    # Build it: a plate resting on the part, with a pin for every hole.
    pts = np.array([h["at"] for h in holes])
    margin = 11.0
    (x0, y0), (x1, y1) = pts.min(0) - margin, pts.max(0) + margin

    def place(u, v, w):
        p = u * x + v * y + (w + spec["touch"]) * up
        return gp_Pnt(*map(float, p))

    def axes(u, v, w, down=True):
        return gp_Ax2(place(u, v, w), gp_Dir(*map(float, -up if down else up)), gp_Dir(*map(float, x)))

    box = gp_Ax2(place(x0, y0, 0), gp_Dir(*map(float, up)), gp_Dir(*map(float, x)))
    plate = BRepPrimAPI_MakeBox(box, float(x1 - x0), float(y1 - y0), PLATE).Shape()
    fillet = BRepFilletAPI_MakeFillet(plate)
    for e in {hash(e): e for e in explore(plate, TopAbs_ShapeEnum.TopAbs_EDGE)}.values():
        c = BRepAdaptor_Curve(TopoDS.Edge(e))
        a, b = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(abs(np.dot(up, (b.X() - a.X(), b.Y() - a.Y(), b.Z() - a.Z()))) - PLATE) < 1e-6:
            fillet.Add(min(8.0, (y1 - y0) / 4), TopoDS.Edge(e))
    body = fillet.Shape()
    pins = None
    for h in holes:
        locating = not loose and h["role"] != "hole"
        # A locating pin must fill its hole whatever size that is, so a real one expands. Modelled closed.
        made = h["low"] - 0.02 if locating else h["pin"] + WEAR * h["tolerance"]
        h["made"] = round(made, 4)
        depth = -h["bottom"] + 2.0
        h["length"] = round(depth, 3)
        tip = min(1.5, made / 3)
        shaft = BRepPrimAPI_MakeCylinder(axes(*h["at"], 0), made / 2, depth - tip).Shape()
        nose = BRepPrimAPI_MakeCone(axes(*h["at"], -(depth - tip)), made / 2, made / 2 - tip * 0.5, tip).Shape()
        pin = BRepAlgoAPI_Fuse(shaft, nose).Shape()
        pins = pin if pins is None else BRepAlgoAPI_Fuse(pins, pin).Shape()
    # Finger holes where there is room, so it can be lifted straight up.
    for u in (x0 + (x1 - x0) * 0.5,):
        spot = max(((min(np.hypot(*(pts - (u, v)).T)), v) for v in np.linspace(y0 + 16, y1 - 16, 41)), default=(0, 0)) if y1 - y0 > 40 else (0, 0)
        if spot[0] > 18:
            body = BRepAlgoAPI_Cut(body, BRepPrimAPI_MakeCylinder(axes(u, spot[1], PLATE), 11.0, PLATE).Shape()).Shape()
    whole = BRepAlgoAPI_Fuse(body, pins).Shape()
    shared = volume(BRepAlgoAPI_Common(solid, whole).Shape())
    if shared > 1e-3:
        raise ValueError(f"{spec['id']}: the gauge cuts {shared:.3f} cubic mm into a perfect part")
    out = HERE / "gauges"
    out.mkdir(exist_ok=True)
    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.product.name", f"{part['id']}-{spec['id']}-gauge")
    writer.Transfer(whole, STEPControl_StepModelType.STEPControl_AsIs)
    writer.Write(str(out / f"{part['id']}-{spec['id']}.step"))
    result = {
        "id": spec["id"], "title": spec["title"], "origin": spec["origin"], "toward": spec["toward"], "loose": loose,
        "holes": holes, "checks": checks, "plate": [round(float(v), 3) for v in (x0, y0, x1, y1)], "thick": PLATE,
        "axes": [x.tolist(), y.tolist(), up.tolist()], "touch": spec["touch"], "shared_volume": round(abs(shared), 6),
        "body": Packer(body).result(), "pins": Packer(pins).result(), "gauge_volume_cm3": round(volume(whole) / 1000, 2),
    }  # fmt: skip
    draw(part, result, out / f"{part['id']}-{spec['id']}.svg")
    return result


SAY = {
    "flatness": "This face must be flat: every point between two planes {v} apart.",
    "position": "{what} must sit within {v} of where the design puts {it}{from_}.",
    "perpendicularity": "This must stand square{from_}, leaning no more than {v} in all.",
    "parallelism": "This face must stay parallel{from_} to within {v}.",
    "surface profile": "The real surface must stay inside a skin {v} thick around the design shape{from_}.",
}


def sentence(q: tolerances.Requirement) -> str:
    n = len(q.holes)
    what = "The hole" if n == 1 else f"Each of the {n} holes" if n else "This feature"
    names = [d.split(" at ")[0] for d in q.datums]
    from_ = "" if not names else f", measured from {names[0]}" if len(names) == 1 else f", measured from {', then '.join(names)}"
    if q.kind == "position" and q.round_zone:
        text = f"{what} may sit anywhere in a circle {q.value:.3g} mm across, centred where the design puts it{from_}."
    else:
        text = SAY.get(q.kind, "{v}").format(v=f"{q.value:.3g} mm", what=what, it="it", from_=from_)
    if q.at_maximum_material:
        text += " A hole drilled larger earns the same amount of extra room."
    if q.projected:
        text += f" The rule holds {q.projected:.3g} mm above the surface, where the mating part sits."
    return text


def main() -> None:
    for printer in list(Message.DefaultMessenger_s().Printers()):
        printer.SetTraceLevel(Message_Gravity.Message_Fail)  # the library is chatty
    out = {"parts": []}
    for part in PARTS:
        path = HERE / "parts" / part["file"]
        info, solid = tolerances.load(path), load_solid(path)
        ids = face_ids(path, solid)
        wanted = [q for q in info.requirements if q.faces]
        entry = {
            "id": part["id"], "title": part["title"], "source": part["file"], "up": part["up"],
            "faces": len(ids), "mesh": Packer(solid).result(ids), "not_linked": len(info.requirements) - len(wanted),
            "datums": info.datums,
            "requirements": [
                {"id": q.id, "kind": q.kind, "value": q.value, "datums": q.datums, "faces": q.faces, "round": q.round_zone,
                 "mmc": q.at_maximum_material, "holes": len(q.holes), "names": q.names, "say": sentence(q),
                 "size": [q.size.nominal, q.size.minus, q.size.plus] if q.size else None, "projected": q.projected}
                for q in wanted
            ],
            "gauges": [design(part, g, info, solid, ids) for g in part["gauges"]],
        }  # fmt: skip
        out["parts"].append(entry)
        for g in entry["gauges"]:
            print(part["id"], g["id"], len(g["holes"]), "pins; overlap with a perfect part:", g["shared_volume"], "mm3")
    (HERE / "page" / "parts.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print((HERE / "page" / "parts.json").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
