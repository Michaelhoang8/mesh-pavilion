"""Slice the same part with PrusaSlicer and with ours, and see how close the time and the plastic come out.

python print/against.py [--save]
Needs prusa-slicer (sudo apt install prusa-slicer) and node.
"""

import json
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).parent
PART = HERE.parent / "sources/nist/artifact.stl"
WAYS = [(0.1, 0.2), (0.15, 0.2), (0.2, 0.2), (0.25, 0.2), (0.3, 0.2), (0.2, 0.1), (0.2, 0.4)]

# The same printer, written the way PrusaSlicer likes it. Its extras are off, so both do the same work.
SETUP = """
nozzle_diameter = 0.4
filament_diameter = 1.75
filament_density = 1.24
perimeters = 2
top_solid_layers = 4
bottom_solid_layers = 4
fill_pattern = rectilinear
top_fill_pattern = rectilinear
bottom_fill_pattern = rectilinear
perimeter_generator = classic
extrusion_width = 0.45
external_perimeter_extrusion_width = 0.45
perimeter_extrusion_width = 0.45
infill_extrusion_width = 0.45
solid_infill_extrusion_width = 0.45
top_infill_extrusion_width = 0.45
first_layer_extrusion_width = 0.45
solid_infill_below_area = 0
extra_perimeters = 0
ensure_vertical_shell_thickness = 0
skirts = 2
skirt_distance = 5
min_skirt_length = 0
external_perimeter_speed = 30
perimeter_speed = 60
small_perimeter_speed = 60
infill_speed = 80
solid_infill_speed = 60
top_solid_infill_speed = 60
bridge_speed = 60
gap_fill_speed = 60
travel_speed = 130
first_layer_speed = 30
cooling = 0
retract_speed = 40
retract_length = 2
gcode_flavor = marlin
bed_shape = 0x0,220x0,220x220,0x220
machine_max_acceleration_extruding = 1250
machine_max_acceleration_travel = 1250
machine_max_acceleration_x = 1250
machine_max_acceleration_y = 1250
machine_max_jerk_x = 10
machine_max_jerk_y = 10
"""

OURS = """
import { readFileSync } from 'node:fs';
import { clock, plan, readGcode, readStl } from './slice.js';
const { part, ways, files } = JSON.parse(readFileSync(0, 'utf8'));
const b = readFileSync(part), tri = readStl(b.buffer.slice(b.byteOffset, b.byteOffset + b.length));
console.log(JSON.stringify(ways.map(([height, fill], i) => {
  const p = plan(tri, { height, fill });
  // Their file, timed by our clock, against the time they say it takes.
  return { seconds: p.seconds, grams: p.grams, theirs: clock(readGcode(readFileSync(files[i], 'utf8'))).at(-1) };
})));
"""


def seconds(text):
    parts = re.search(r"estimated printing time \(normal mode\) = (.*)", text)[1]
    return sum(int(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u] for n, u in re.findall(r"(\d+)([dhms])", parts))


def main():
    with tempfile.TemporaryDirectory() as folder:
        folder = pathlib.Path(folder)
        (folder / "setup.ini").write_text(SETUP)
        files, prusa = [], []
        for i, (height, fill) in enumerate(WAYS):
            out = folder / f"{i}.gcode"
            subprocess.run(
                ["prusa-slicer", "-g", "--load", folder / "setup.ini", "--layer-height", str(height), "--first-layer-height", str(height)]
                + ["--fill-density", f"{round(fill * 100)}%", "--center", "110,110", "-o", out, PART],
                check=True,
                capture_output=True,
            )
            text = out.read_text()
            files.append(str(out))
            prusa.append({"seconds": seconds(text), "grams": float(re.search(r"filament used \[g\] = ([\d.]+)", text)[1])})
        ours = json.loads(
            subprocess.run(
                ["node", "--input-type=module", "-e", OURS],
                input=json.dumps({"part": str(PART), "ways": WAYS, "files": files}),
                cwd=HERE,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        )
    rows = []
    for (height, fill), p, o in zip(WAYS, prusa, ours):
        row = {"height": height, "fill": fill, "ours": {"seconds": round(o["seconds"]), "grams": round(o["grams"], 2)}, "prusa": p, "clock": round(o["theirs"])}
        rows.append(row)
        time, weight, clock = o["seconds"] / p["seconds"] - 1, o["grams"] / p["grams"] - 1, o["theirs"] / p["seconds"] - 1
        print(f"{height} mm, {fill:.0%} full: {o['seconds'] / 60:.0f} and {p['seconds'] / 60:.0f} minutes ({time:+.1%}), {o['grams']:.1f} and {p['grams']:.1f} g ({weight:+.1%}). Their file by our clock: {clock:+.1%}")
        assert abs(time) < 0.1 and abs(weight) < 0.1 and abs(clock) < 0.03
    if "--save" in sys.argv:
        (HERE / "against.json").write_text("[\n" + ",\n".join(json.dumps(r) for r in rows) + "\n]\n")


if __name__ == "__main__":
    main()
