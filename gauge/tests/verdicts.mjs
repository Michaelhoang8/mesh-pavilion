// Judge the parts given on stdin with the page's own code, so Python can compare.
import { readFileSync } from "node:fs";
import { judge } from "../page/verdict.js";

const { gauge, parts } = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(parts.map((p) => {
  const r = judge(gauge, p.points, p.diameters);
  return { ok: r.ok, room: r.checks.map((c) => c.room) };
})));
