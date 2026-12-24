// The same rules as verdict.py, so the page can judge parts by itself. A test holds the two together.
const hyp = Math.hypot;

// Room left on the tightest pin after the best shift. Negative means it jams. Convex, so descent finds the true best.
export function slack(points, diameters, check, nominal) {
  const n = points.length;
  const room = diameters.map((d, i) => (d - check.pins[i]) / 2);
  const ex = points.map((p, i) => p[0] - nominal[i][0]);
  const ey = points.map((p, i) => p[1] - nominal[i][1]);
  if (check.move === "locked") {
    let best = Infinity;
    for (let i = 0; i < n; i++) best = Math.min(best, room[i] - hyp(ex[i], ey[i]));
    return { room: best, shift: [0, 0, 0] };
  }
  const reach = Math.max(1, ...nominal.flat().map(Math.abs));
  const ax = nominal.map((p) => -p[1] / reach);
  const ay = nominal.map((p) => p[0] / reach);
  const free = check.move === "floats" ? 3 : 2;
  const worst = (p) => {
    let w = -Infinity;
    for (let i = 0; i < n; i++) w = Math.max(w, hyp(ex[i] + p[0] + ax[i] * p[2], ey[i] + p[1] + ay[i] * p[2]) - room[i]);
    return w;
  };
  const value = new Float64Array(n), ux = new Float64Array(n), uy = new Float64Array(n), len = new Float64Array(n);
  const soft = (p, sharp) => {
    let top = -Infinity, sum = 0;
    for (let i = 0; i < n; i++) {
      const x = ex[i] + p[0] + ax[i] * p[2], y = ey[i] + p[1] + ay[i] * p[2];
      len[i] = Math.sqrt(x * x + y * y + 1e-12);
      ux[i] = x / len[i];
      uy[i] = y / len[i];
      value[i] = len[i] - room[i];
      if (value[i] > top) top = value[i];
    }
    for (let i = 0; i < n; i++) sum += Math.exp(sharp * (value[i] - top));
    return top + Math.log(sum) / sharp;
  };
  let p = [0, 0, 0], best = worst(p), bestAt = p;
  for (const sharp of [30, 100, 300, 1e3, 3e3, 1e4, 3e4, 1e5]) {
    for (let step = 0; step < 12; step++) {
      const now = soft(p, sharp);
      let top = -Infinity, sum = 0;
      for (let i = 0; i < n; i++) if (value[i] > top) top = value[i];
      const w = Array.from(value, (v) => Math.exp(sharp * (v - top)));
      for (const v of w) sum += v;
      const g = [0, 0, 0], h = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
      for (let i = 0; i < n; i++) {
        const k = w[i] / sum, u = [ux[i], uy[i], ux[i] * ax[i] + uy[i] * ay[i]];
        const across = [-uy[i], ux[i], -uy[i] * ax[i] + ux[i] * ay[i]];
        for (let a = 0; a < free; a++) {
          g[a] += k * u[a];
          for (let b = 0; b < free; b++) h[a][b] += k * (sharp * u[a] * u[b] + (across[a] * across[b]) / len[i]);
        }
      }
      for (let a = 0; a < free; a++) for (let b = 0; b < free; b++) h[a][b] += (a === b ? 1e-9 : 0) - sharp * g[a] * g[b];
      const d = solve(h, g, free);
      let size = 1;
      const move = () => p.map((v, a) => v - size * d[a]);
      while (size > 1e-6 && soft(move(), sharp) > now) size /= 2;
      p = move();
      const at = worst(p);
      if (at < best) [best, bestAt] = [at, p];
      if (Math.max(...d.map(Math.abs)) * size < 1e-9) break;
    }
  }
  return { room: -best, shift: [bestAt[0], bestAt[1], bestAt[2] / reach] };
}

function solve(a, b, n) {
  const m = a.slice(0, n).map((r, i) => [...r.slice(0, n), b[i]]);
  for (let i = 0; i < n; i++) {
    let p = i;
    for (let r = i + 1; r < n; r++) if (Math.abs(m[r][i]) > Math.abs(m[p][i])) p = r;
    [m[i], m[p]] = [m[p], m[i]];
    for (let r = 0; r < n; r++) {
      if (r === i) continue;
      const f = m[r][i] / m[i][i];
      for (let c = i; c <= n; c++) m[r][c] -= f * m[i][c];
    }
  }
  return [0, 1, 2].map((i) => (i < n ? m[i][n] / m[i][i] : 0));
}

// Hold the part on one reference hole, turned to face the other.
export function seat(points, nominal, origin, toward) {
  const [o, t, no, nt] = [points[origin], points[toward], nominal[origin], nominal[toward]];
  const turn = Math.atan2(nt[1] - no[1], nt[0] - no[0]) - Math.atan2(t[1] - o[1], t[0] - o[0]);
  const c = Math.cos(turn), s = Math.sin(turn);
  return points.map(([x, y]) => [c * (x - o[0]) - s * (y - o[1]) + no[0], s * (x - o[0]) + c * (y - o[1]) + no[1]]);
}

export function judge(gauge, points, diameters) {
  const nominal = gauge.holes.map((h) => h.at);
  const wrongSize = gauge.holes.flatMap((h, i) => (diameters[i] < h.low || diameters[i] > h.high ? [i] : []));
  const held = gauge.loose ? points : seat(points, nominal, 0, 1);
  const pick = (list, c) => c.holes.map((i) => list[i]);
  const checks = gauge.checks.map((c) => slack(pick(held, c), pick(diameters, c), c, pick(nominal, c)));
  return { ok: !wrongSize.length && checks.every((c) => c.room >= 0), wrongSize, checks, held };
}

export function random(seed) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
}

// One part from a drill that misses by `spread` and aims `size` of the way from smallest to largest hole.
export function drill(gauge, spread, size, normal) {
  const points = gauge.holes.map((h) => [h.at[0] + spread * normal(), h.at[1] + spread * normal()]);
  const diameters = gauge.holes.map((h) => Math.min(h.high, Math.max(h.low, h.low + (h.high - h.low) * size + 0.02 * normal())));
  return { points, diameters };
}
