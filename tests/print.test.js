import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { clock, cut, gcode, plan, readGcode, readStl, slicer, tidy } from "../print/slice.js";

const at = (name) => new URL(`../print/${name}`, import.meta.url);
const file = readFileSync(new URL("../sources/nist/artifact.stl", import.meta.url));
const part = readStl(file.buffer.slice(file.byteOffset, file.byteOffset + file.length));
const PLASTIC = (Math.PI * 1.75 ** 2) / 4;

/** A box as twelve triangles, facing outwards. */
function box([x, y, z], [a, b, c]) {
  const p = (i) => [x + (i & 1 ? a : 0), y + (i & 2 ? b : 0), z + (i & 4 ? c : 0)];
  return [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]].flatMap(([q, r, s, t]) => [q, r, s, q, s, t].flatMap(p));
}
const cube = Float64Array.from(box([0, 0, 0], [20, 20, 10]));

test("a cut through a box goes once around it", () => {
  const segs = cut(cube, 5, Array.from({ length: 12 }, (_, i) => i * 9));
  assert.equal(segs.reduce((s, [a, b, c, d]) => s + Math.hypot(c - a, d - b), 0), 80);
  // With the part on the left, the area comes out positive.
  assert.equal(segs.reduce((s, [a, b, c, d]) => s + (a * d - c * b) / 2, 0), 400);
});

test("printed solid, the plastic adds up to the size of the part", () => {
  const p = plan(cube, { fill: 1 }), used = p.moves.filter((m) => m.kind !== "skirt").reduce((s, m) => s + m.push, 0) * PLASTIC;
  assert.ok(Math.abs(used / 4000 - 1) < 0.03, `${used} of 4000`);
  const whole = plan(part, { fill: 1 }), real = 100981.05, laid = whole.moves.filter((m) => !["skirt", "prop"].includes(m.kind)).reduce((s, m) => s + m.push, 0) * PLASTIC;
  assert.ok(Math.abs(laid / real - 1) < 0.03, `${laid} of ${real}`);
});

test("every line stays inside the part", () => {
  const s = slicer(part, { height: 0.3 });
  for (let k = 0; k < s.count; k++) s.prepare(k);
  for (let k = 0; k < s.count; k += 5) {
    const { f, W, g, x0, y0, unit } = s.field(k);
    for (const { kind, points } of s.layer(k)) {
      if (kind === "prop") continue;
      for (const [i, [x, y]] of points.entries()) {
        const [u, v] = points[i + 1] ?? [x, y];
        for (const t of [0, 0.5]) {
          const deep = f[Math.round((y + (v - y) * t - y0) / g) * W + Math.round((x + (u - x) * t - x0) / g)] * unit;
          assert.ok(deep > 0.225 - g * 1.1, `${kind} on layer ${k} is ${deep.toFixed(3)} from the edge`);
        }
      }
    }
  }
});

test("walls sit half a line in from the edge, and a line apart", () => {
  const s = slicer(cube);
  for (let k = 0; k < s.count; k++) s.prepare(k);
  const [inner, outer] = ["wall", "edge"].map((kind) => s.layer(25).find((p) => p.kind === kind).points.map((q) => q[0]));
  assert.ok(Math.abs(Math.min(...outer) - 0.225) < 0.01 && Math.abs(Math.max(...outer) - 19.775) < 0.01);
  assert.ok(Math.abs(Math.min(...inner) - 0.225 - 0.4071) < 0.01);
});

test("props go under things in the air, and nowhere else", () => {
  const kinds = (t, o) => plan(Float64Array.from(t), o).layers.map((l) => l.some((p) => p.kind === "prop"));
  assert.ok(!kinds(cube).includes(true));
  const table = [...box([0, 0, 0], [5, 20, 10]), ...box([0, 0, 10], [25, 20, 3])], layers = kinds(table);
  assert.ok(layers.slice(0, 49).every(Boolean) && !layers.slice(50).includes(true));
  assert.ok(!kinds(table, { prop: false }).includes(true));
});

test("the clock matches sums done by hand", () => {
  const go = (x, y, speed) => ({ x, y, z: 0, push: 1, speed, kind: "fill" }), o = { speedUp: 1000, jerk: 0 };
  // 100 mm at 50 mm/s: 1.25 mm to speed up, the same to stop, 97.5 mm in between.
  assert.ok(Math.abs(clock([go(0, 0, 50), go(100, 0, 50)], o)[1] - (0.05 + 1.95 + 0.05)) < 1e-9);
  // Too short to get to full speed: 0.1 mm each way.
  assert.ok(Math.abs(clock([go(0, 0, 50), go(0.2, 0, 50)], o)[1] - 2 * Math.sqrt(0.2 / 1000)) < 1e-9);
  // Straight on doesn't slow down. A square corner stops.
  assert.ok(Math.abs(clock([go(0, 0, 50), go(50, 0, 50), go(100, 0, 50)], o)[2] - 2.05) < 1e-9);
  assert.ok(Math.abs(clock([go(0, 0, 50), go(50, 0, 50), go(50, 50, 50)], o)[2] - 2.1) < 1e-9);
});

test("the printer file says the same thing when it's read back", () => {
  const p = plan(cube), text = gcode(p.moves, p.options), back = readGcode(text), sum = (l) => l.reduce((s, m) => s + m.push, 0);
  assert.ok(Math.abs(clock(back).at(-1) / p.seconds - 1) < 0.03);
  assert.ok(Math.abs(sum(back.slice(0, -1)) - sum(p.moves)) < 2.1);
  assert.equal(text.match(/^;LAYER:/gm).length, p.count);
  for (const m of back) if (m.x !== undefined) assert.ok(m.x >= 0 && m.x <= 220 && m.y >= 0 && m.y <= 220 && m.z >= 0);
  assert.ok(text.indexOf("M109") < text.indexOf("G1 X") && text.trimEnd().endsWith("M84"));
});

test("tidying a loop keeps its shape", () => {
  const round = Array.from({ length: 400 }, (_, i) => [10 * Math.cos((i / 200) * Math.PI), 10 * Math.sin((i / 200) * Math.PI)]), less = tidy(round, 0.03);
  assert.ok(less.length < 80);
  for (const [x, y] of less) assert.ok(Math.abs(Math.hypot(x, y) - 10) < 1e-9);
});

test("it reads text STL files too, and says no to anything else", () => {
  const words = Array.from({ length: 36 }, (_, i) => `vertex ${cube[i * 3]} ${cube[i * 3 + 1]} ${cube[i * 3 + 2]}`).join("\n");
  assert.deepEqual(readStl(new TextEncoder().encode(`solid box\n${words}\nendsolid`).buffer), cube);
  assert.throws(() => readStl(new TextEncoder().encode("a shopping list").buffer), /doesn’t look like/);
});

test("the committed page is current", () => {
  const read = () => readFileSync(at("index.html"), "utf8").replaceAll("\r\n", "\n"), before = read();
  execFileSync(process.execPath, [fileURLToPath(at("build.mjs"))]);
  assert.equal(read(), before);
  assert.ok(!/@@[A-Z]+@@|https?:\/\/(?!www\.w3\.org)/.test(before));
});
