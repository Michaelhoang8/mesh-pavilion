import collections
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import linprog

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import build  # noqa: E402
import step21  # noqa: E402
import tolerances  # noqa: E402
import verdict  # noqa: E402

DATA = json.loads((HERE / "page/parts.json").read_text())
GAUGES = [(p, g) for p in DATA["parts"] for g in p["gauges"]]
NAMES = [g["id"] for _, g in GAUGES]


def as_gauge(g) -> verdict.Gauge:
    return verdict.Gauge(
        np.array([h["at"] for h in g["holes"]]),
        np.array([h["low"] for h in g["holes"]]),
        np.array([h["high"] for h in g["holes"]]),
        tuple(verdict.Check(tuple(c["holes"]), tuple(c["pins"]), c["move"]) for c in g["checks"]),
        None if g["loose"] else (0, 1),
    )


# ---------- reading the file ----------
def test_step_text_is_read_exactly():
    parts = step21._parse(list(step21._tokens("(A('it''s; #5',$,*)B((1,-2.5E-3),#7,.T.,LENGTH_MEASURE(4.)))")))
    assert parts == {"A": ["it's; #5", None, None], "B": [[1, -0.0025], 7, ".T.", ("LENGTH_MEASURE", [4.0])]}
    assert isinstance(parts["B"][1], step21.Ref)
    with pytest.raises(ValueError, match="cannot read"):
        list(step21._tokens("A(@)"))


@pytest.mark.parametrize("name", [p["file"] for p in build.PARTS])
def test_tolerances_match_an_independent_reader(name):
    """OpenCascade reads the same notes by its own route. Kind, value and the M mark must all agree."""
    from OCP.collections import Sequence_TDF_Label
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_GeomTolerance

    path = HERE / "parts" / name
    reader = STEPCAFControl_Reader()
    reader.SetGDTMode(True)
    reader.ReadFile(str(path))
    document = TDocStd_Document(TCollection_ExtendedString("x"))
    reader.Transfer(document)
    labels = Sequence_TDF_Label()
    XCAFDoc_DocumentTool.DimTolTool_s(document.Main()).GetGeomToleranceLabels(labels)
    theirs = collections.Counter()
    for i in range(1, labels.Length() + 1):
        o = XCAFDoc_GeomTolerance.Set_s(labels.Value(i)).GetObject()
        kind = str(o.GetType()).split("_")[-1].lower().replace("profileof", "")[:7]
        theirs[kind, round(o.GetValue(), 4), str(o.GetMaterialRequirementModifier()).endswith("_M")] += 1
    # A note that covers "everything else" names no surfaces, and OpenCascade leaves it out.
    ours = collections.Counter(
        (q.kind.removesuffix(" profile")[:7], round(q.value, 4), q.at_maximum_material)
        for q in tolerances.load(path).requirements
        if q.faces
    )
    assert ours == theirs and sum(ours.values()) > 25


def test_a_known_note_reads_as_printed_on_the_nist_drawing():
    part = tolerances.load(HERE / "parts" / build.PARTS[1]["file"])
    q = next(q for q in part.requirements if q.id == 9006)
    # Printed: 2X diameter .234 +/- .008, position diameter .016 at maximum material, from A, B, C.
    assert part.inches and q.round_zone and q.at_maximum_material and q.datums == ["A", "B", "C"] and len(q.holes) == 2
    assert [round(v / 25.4, 6) for v in (q.value, q.size.nominal, q.size.minus, q.size.plus)] == [0.016, 0.234, -0.008, 0.008]


# ---------- the gauge ----------
@pytest.mark.parametrize("part,g", GAUGES, ids=NAMES)
def test_pins_follow_the_gauge_rule_and_never_pass_a_bad_part(part, g):
    for h in g["holes"]:
        assert h["pin"] == pytest.approx(h["low"] - h["tolerance"], abs=1e-4)
        assert h["made"] >= h["pin"]  # the steel errs towards rejecting
        assert h["made"] < h["low"]
        assert h["length"] >= -h["bottom"]  # reaches right through


@pytest.mark.parametrize("part,g", GAUGES, ids=NAMES)
def test_the_steel_matches_the_table(part, g):
    """Open the STEP file we wrote and look for a pin of the right size at every place in the table."""
    solid = build.load_solid(HERE / "gauges" / f"{part['id']}-{g['id']}.step")
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS

    x, y, _ = np.array(g["axes"])
    found = set()
    for f in build.explore(solid, build.TopAbs_ShapeEnum.TopAbs_FACE):
        s = BRepAdaptor_Surface(TopoDS.Face(f))
        if "Cylinder" in str(s.GetType()):
            p = s.Cylinder().Axis().Location()
            p = np.array([p.X(), p.Y(), p.Z()])
            found.add((round(float(p @ x), 2) + 0.0, round(float(p @ y), 2) + 0.0, round(2 * s.Cylinder().Radius(), 3)))
    for h in g["holes"]:
        assert (round(h["at"][0], 2), round(h["at"][1], 2), round(h["made"], 3)) in found


@pytest.mark.parametrize("part,g", GAUGES, ids=NAMES)
def test_a_perfect_part_fits_and_a_shifted_one_does_not(part, g):
    solid = build.load_solid(HERE / "parts" / part["source"])
    gauge = build.load_solid(HERE / "gauges" / f"{part['id']}-{g['id']}.step")
    overlap = lambda a, b: abs(build.volume(build.BRepAlgoAPI_Common(a, b).Shape()))  # noqa: E731
    assert overlap(solid, gauge) < 1e-3
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf, gp_Vec

    move = gp_Trsf()
    move.SetTranslation(gp_Vec(*map(float, np.array(g["axes"][0]) * 2.0)))
    assert overlap(solid, BRepBuilderAPI_Transform(gauge, move, True).Shape()) > 1


# ---------- the verdict ----------
def test_extra_room_is_exactly_the_extra_size():
    g = as_gauge(GAUGES[1][1])
    check = g.checks[0]
    for extra in (0, 0.1, 0.4):
        limit = (GAUGES[1][1]["holes"][2]["tolerance"] + extra) / 2
        for miss, good in ((limit - 1e-6, True), (limit + 1e-6, False)):
            points, d = g.nominal.copy(), g.low + extra
            points[2] += [miss * math.cos(1), miss * math.sin(1)]
            i = list(check.holes)
            assert (verdict.slack(points[i], d[i], check, g.nominal[i])[0] >= 0) is good


@pytest.mark.parametrize("move", [verdict.SLIDES, verdict.FLOATS])
def test_best_shift_matches_a_different_method(move):
    """Replace each circle by a 360-sided polygon and the question becomes a linear program."""
    rng = np.random.default_rng(3)
    side = np.arange(360) * 2 * np.pi / 360
    unit = np.c_[np.cos(side), np.sin(side)]
    for _ in range(40):
        n = int(rng.integers(3, 11))
        nominal = rng.uniform(-60, 60, (n, 2))
        points, d = nominal + rng.normal(0, 0.2, (n, 2)), 5 + rng.uniform(0, 0.3, n)
        room, _ = verdict.slack(points, d, verdict.Check(tuple(range(n)), (4.6,) * n, move), nominal)
        a, b = [], []
        for i in range(n):
            arm = np.array([-nominal[i, 1], nominal[i, 0]]) * (move == verdict.FLOATS)
            a.append(np.c_[unit, unit @ arm, -np.ones(360)])
            b.append((d[i] - 4.6) / 2 - unit @ (points[i] - nominal[i]))
        best = linprog([0, 0, 0, 1], np.vstack(a), np.hstack(b), bounds=[(None, None)] * 4).x[3]
        assert room == pytest.approx(-best, abs=5e-5)


def test_where_the_part_sits_on_the_bench_does_not_matter():
    g = as_gauge(GAUGES[0][1])
    rng = np.random.default_rng(5)
    for _ in range(20):
        points, d = g.nominal + rng.normal(0, 0.12, g.nominal.shape), rng.uniform(g.low, g.high)
        t = rng.uniform(-3, 3)
        moved = points @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]]) + rng.uniform(-500, 500, 2)
        a, b = verdict.judge(g, points, d), verdict.judge(g, moved, d)
        assert a["ok"] == b["ok"] and a["slack"] == pytest.approx(b["slack"], abs=1e-6)


def test_wrong_size_fails_however_well_placed():
    g = as_gauge(GAUGES[1][1])
    big = g.low.copy()
    big[2] = g.high[2] + 0.001
    assert verdict.judge(g, g.nominal, g.low)["ok"]
    assert verdict.judge(g, g.nominal, big) | {"slack": 0} == {"ok": False, "wrong_size": [2], "slack": 0}


@pytest.mark.parametrize("part,g", GAUGES, ids=NAMES)
def test_the_page_and_python_agree(part, g):
    gauge = as_gauge(g)
    rng = np.random.default_rng(11)
    parts = [(gauge.nominal + rng.normal(0, s, gauge.nominal.shape), rng.uniform(gauge.low, gauge.high)) for s in (0.05, 0.1, 0.2) for _ in range(60)]
    sent = json.dumps({"gauge": g, "parts": [{"points": p.tolist(), "diameters": d.tolist()} for p, d in parts]})
    out = json.loads(subprocess.run(["node", str(HERE / "tests/verdicts.mjs")], input=sent, capture_output=True, text=True, check=True).stdout)
    for (p, d), js in zip(parts, out, strict=True):
        py = verdict.judge(gauge, p, d)
        assert py["ok"] == js["ok"] and py["slack"] == pytest.approx(js["room"], abs=2e-5)
    assert len({r["ok"] for r in out}) == 2


def test_the_readme_figures():
    g = as_gauge(GAUGES[1][1])
    small, large = (verdict.simulate(g, 4000, 0.1, size)["good"] / 4000 for size in (0.05, 0.95))
    assert small == pytest.approx(0.41, abs=0.03) and large == pytest.approx(0.92, abs=0.03)
