"""Turn the tolerance records in a STEP AP242 file into requirements a person can read.

A designer writes "position, 0.4 mm, at maximum material, from A, B and C" beside a row of holes.
In the file that note is a chain of a dozen linked records ending at the exact faces it controls.
This follows the chain and brings back the note, the hole sizes and the faces. All in millimetres.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from step21 import Model, Ref, read, refs

KINDS = {
    "POSITION_TOLERANCE": "position",
    "SURFACE_PROFILE_TOLERANCE": "surface profile",
    "LINE_PROFILE_TOLERANCE": "line profile",
    "FLATNESS_TOLERANCE": "flatness",
    "STRAIGHTNESS_TOLERANCE": "straightness",
    "CYLINDRICITY_TOLERANCE": "cylindricity",
    "ROUNDNESS_TOLERANCE": "roundness",
    "PERPENDICULARITY_TOLERANCE": "perpendicularity",
    "PARALLELISM_TOLERANCE": "parallelism",
    "ANGULARITY_TOLERANCE": "angularity",
    "SYMMETRY_TOLERANCE": "symmetry",
    "COAXIALITY_TOLERANCE": "coaxiality",
    "CIRCULAR_RUNOUT_TOLERANCE": "circular runout",
    "TOTAL_RUNOUT_TOLERANCE": "total runout",
}


@dataclass
class Size:
    nominal: float
    minus: float
    plus: float

    @property
    def smallest(self) -> float:
        return self.nominal + self.minus

    @property
    def largest(self) -> float:
        return self.nominal + self.plus


@dataclass
class Hole:
    face: int
    diameter: float
    at: tuple[float, float, float]
    axis: tuple[float, float, float]


@dataclass
class Requirement:
    id: int
    kind: str
    value: float
    datums: list[str]
    faces: list[int]
    round_zone: bool
    at_maximum_material: bool
    at_least_material: bool
    projected: float | None
    size: Size | None = None
    holes: list[Hole] = field(default_factory=list)
    names: list[str] = field(default_factory=list)  # datum letters this feature itself carries


@dataclass
class Part:
    name: str
    inches: bool
    requirements: list[Requirement]
    datums: dict[str, list[int]]
    sizes: list[tuple[Size, list[int]]]


class Reader:
    def __init__(self, model: Model) -> None:
        self.m = model
        m = model
        self.scale = self._length_scale()
        # A shape aspect is "a named piece of the part". These say which faces it is, and which
        # smaller pieces it is made of.
        self.faces_of: dict[int, list[int]] = {}
        for kind in ("GEOMETRIC_ITEM_SPECIFIC_USAGE", "ITEM_IDENTIFIED_REPRESENTATION_USAGE"):
            for r in m.of(kind):
                args = r.parts[kind] or r.parts.get("ITEM_IDENTIFIED_REPRESENTATION_USAGE", [])
                if len(args) < 5 or not isinstance(args[2], Ref):
                    continue
                items = [i for i in refs(args[4]) if "ADVANCED_FACE" in m[i]]
                self.faces_of.setdefault(int(args[2]), []).extend(int(i) for i in items)
        self.pieces: dict[int, list[int]] = {}
        for r in m.of("SHAPE_ASPECT_RELATIONSHIP"):
            whole, piece = r.parts["SHAPE_ASPECT_RELATIONSHIP"][2:4]
            if "DATUM" not in m[piece] and "TOLERANCE_ZONE" not in m[piece]:
                self.pieces.setdefault(int(whole), []).append(int(piece))

    def _length_scale(self) -> float:
        """Millimetres per file unit, for the geometry."""
        for r in self.m.of("GLOBAL_UNIT_ASSIGNED_CONTEXT"):
            for u in refs(r.parts["GLOBAL_UNIT_ASSIGNED_CONTEXT"]):
                if "LENGTH_UNIT" in self.m[u]:
                    return self._unit(u)
        raise ValueError("the file does not say what length unit it uses")

    def _unit(self, ref: int) -> float:
        u = self.m[ref]
        if "SI_UNIT" in u:
            prefix = u.parts["SI_UNIT"][0]
            return {None: 1000.0, ".MILLI.": 1.0, ".CENTI.": 10.0, ".MICRO.": 0.001}[prefix]
        factor = self.m[u.parts["CONVERSION_BASED_UNIT"][1]]
        value, base = factor.parts[next(k for k in factor.parts if factor.parts[k])]
        return value[1][0] * self._unit(base)

    def length(self, ref: int) -> float:
        r = self.m[ref]
        value, unit = next(a for a in r.parts.values() if len(a) >= 2 and isinstance(a[0], tuple))[:2]
        return round(value[1][0] * self._unit(unit), 6)

    def faces(self, aspect: int, seen: frozenset = frozenset()) -> list[int]:
        """Every face of a named piece, going down through the pieces it is made of."""
        if aspect in seen:
            return []
        found = list(self.faces_of.get(aspect, []))
        for piece in self.pieces.get(aspect, []):
            found += self.faces(piece, seen | {aspect})
        return list(dict.fromkeys(found))

    def letter(self, ref: int) -> list[str]:
        """The datum letters named by a reference such as A or A-B, with any size modifier."""
        r = self.m[ref]
        if "DATUM" in r:
            return [str(r.parts["DATUM"][-1] if r.parts["DATUM"] else r.args[-1])]
        for kind in ("DATUM_REFERENCE_COMPARTMENT", "DATUM_REFERENCE_ELEMENT"):
            if kind in r:
                args = r.parts[kind]
                names = [n for x in refs(args[4]) for n in self.letter(x)]
                mods = str(args[5]) if len(args) > 5 else ""
                mark = " at maximum material" if "MAXIMUM_MATERIAL" in mods else ""
                return ["-".join(names) + mark]
        return []

    def datums(self) -> dict[str, list[int]]:
        out: dict[str, list[int]] = {}
        for d in self.m.of("DATUM"):
            name = str(d.args[-1] if d.args else d.parts["DATUM"][-1])
            for r in self.m.using(d.id, "SHAPE_ASPECT_RELATIONSHIP"):
                whole, piece = r.parts["SHAPE_ASPECT_RELATIONSHIP"][2:4]
                other = whole if int(piece) == d.id else piece
                if "DATUM_FEATURE" in self.m[other]:
                    out.setdefault(name, []).extend(self.faces(int(other)))
        return {k: list(dict.fromkeys(v)) for k, v in sorted(out.items())}

    def sizes(self) -> list[tuple[Size, list[int]]]:
        out = []
        for r in self.m.of("PLUS_MINUS_TOLERANCE"):
            limits, dimension = r.args
            d = self.m[dimension]
            if "DIMENSIONAL_SIZE" not in d or "TOLERANCE_VALUE" not in self.m[limits]:
                continue
            aspect, what = d.parts["DIMENSIONAL_SIZE"]
            if "diameter" not in str(what):
                continue
            low, high = (self.length(x) for x in self.m[limits].args)
            nominal = None
            for c in self.m.using(dimension, "DIMENSIONAL_CHARACTERISTIC_REPRESENTATION"):
                for item in refs(self.m[c.args[1]].parts["SHAPE_DIMENSION_REPRESENTATION"][1]):
                    if any("MEASURE_WITH_UNIT" in k for k in self.m[item].parts):
                        nominal = self.length(item)
            if nominal is not None:
                out.append((Size(nominal, low, high), self.faces(int(aspect))))
        return out

    def hole(self, face: int) -> Hole | None:
        m = self.m
        surface = m[m[face].args[2]]
        if "CYLINDRICAL_SURFACE" not in surface:
            return None
        place = m[surface.args[1]]
        point, direction = m[place.args[1]].args[1], m[place.args[2]].args[1]
        at = tuple(round(float(x) * self.scale, 6) for x in point)
        return Hole(face, round(2 * surface.args[2] * self.scale, 6), at, tuple(float(x) for x in direction))

    def requirements(self) -> list[Requirement]:
        sizes, datums, out = self.sizes(), self.datums(), []
        for kind, name in KINDS.items():
            for r in self.m.of(kind):
                _, _, value, aspect = r.parts.get("GEOMETRIC_TOLERANCE") or r.parts[kind][:4]
                systems = refs(r.parts.get("GEOMETRIC_TOLERANCE_WITH_DATUM_REFERENCE") or r.parts[kind][4:])
                letters = []
                for s in systems:
                    if "DATUM_SYSTEM" in self.m[s]:
                        for c in refs(self.m[s].parts["DATUM_SYSTEM"][-1]):
                            letters += self.letter(c)
                mods = str(r.parts.get("GEOMETRIC_TOLERANCE_WITH_MODIFIERS", ""))
                zones = [z for z in self.m.using(r.id, "TOLERANCE_ZONE")]
                forms = " ".join(str(self.m[x].args) for z in zones for x in refs(z.args) if "TOLERANCE_ZONE_FORM" in self.m[x])
                projected = None
                for z in zones:
                    for p in self.m.using(z.id, "PROJECTED_ZONE_DEFINITION"):
                        projected = self.length(p.args[3])
                faces = self.faces(int(aspect)) if isinstance(aspect, Ref) else []
                q = Requirement(
                    r.id, name, self.length(value), letters, faces, "cylindrical" in forms.lower() or "circular" in forms.lower(),
                    "MAXIMUM_MATERIAL" in mods, "LEAST_MATERIAL" in mods, projected,
                )  # fmt: skip
                q.names = [k for k, v in datums.items() if v and set(v) <= set(faces)]
                q.size = next((s for s, f in sizes if f and set(f) == set(faces)), None) or next(
                    (s for s, f in sizes if f and set(faces) and set(faces) <= set(f)), None
                )
                seen = set()
                for f in faces:
                    h = self.hole(f)
                    if h is None:
                        continue
                    # A hole is usually two half-cylinders. Count it once, by the line it runs along.
                    along = sum(a * b for a, b in zip(h.at, h.axis, strict=True))
                    foot = tuple(round(a - along * b, 3) + 0.0 for a, b in zip(h.at, h.axis, strict=True))
                    line = (foot, tuple(abs(round(x, 4)) for x in h.axis), round(h.diameter, 3))
                    if line not in seen:
                        seen.add(line)
                        q.holes.append(h)
                out.append(q)
        return sorted(out, key=lambda q: q.id)


def load(path: Path | str) -> Part:
    model = read(path)
    reader = Reader(model)
    name = next((r.args[1] or r.args[0] for r in model.of("PRODUCT")), Path(path).stem)
    return Part(name, abs(reader.scale - 25.4) < 1e-6, reader.requirements(), reader.datums(), reader.sizes())
