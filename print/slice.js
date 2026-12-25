// Turn a 3D model into the path a 3D printer's nozzle follows.
// Everything is in millimetres. Each layer is a grid of distances to the part's edge, positive inside, so
// moving a wall inwards is just asking for a bigger distance, however odd the shape.

export const PLA = { width: 0.45, height: 0.2, walls: 2, solid: 4, fill: 0.2, thread: 1.75, density: 1.24, hot: 210, bed: 60, prop: true };
export const SPEEDS = { edge: 30, wall: 60, solid: 60, fill: 80, prop: 60, skirt: 30, move: 130, first: 30, speedUp: 1250, jerk: 10, pull: 2, pullSpeed: 40 };

/** A line of plastic is flat on top and bottom and round at the sides, so lines go a bit closer than they're wide. */
const across = (o) => (o.width - o.height) * o.height + Math.PI * (o.height / 2) ** 2;

/** The triangles in an STL file, either kind, nine numbers each. */
export function readStl(buffer) {
  const view = new DataView(buffer), n = buffer.byteLength >= 84 ? view.getUint32(80, true) : 0;
  if (n && buffer.byteLength === 84 + n * 50) {
    const out = new Float64Array(n * 9);
    for (let i = 0; i < n; i++) for (let k = 0; k < 9; k++) out[i * 9 + k] = view.getFloat32(84 + i * 50 + 12 + k * 4, true);
    return out;
  }
  const out = [...new TextDecoder().decode(buffer).matchAll(/vertex\s+(\S+)\s+(\S+)\s+(\S+)/g)].flatMap((m) => [+m[1], +m[2], +m[3]]);
  if (!out.length || out.length % 9 || out.some((v) => !Number.isFinite(v))) throw new Error('That doesn’t look like an STL file.');
  return Float64Array.from(out);
}

export function bounds(tri) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < tri.length; i++) { const k = i % 3; if (tri[i] < lo[k]) lo[k] = tri[i]; if (tri[i] > hi[k]) hi[k] = tri[i]; }
  return { lo, hi };
}

/** Where a flat cut at height z crosses the triangles: x0, y0, x1, y1 for each, with the part on the left. */
export function cut(tri, z, some) {
  const out = [];
  for (const i of some) {
    const h = [tri[i + 2], tri[i + 5], tri[i + 8]], up = h.map((v) => v >= z), n = up[0] + up[1] + up[2];
    if (n === 0 || n === 3) continue;
    // The corner that's on its own side, then the other two in order.
    const a = up.indexOf(n === 1), b = (a + 1) % 3, c = (a + 2) % 3;
    const at = (p, q) => { const t = (z - h[p]) / (h[q] - h[p]); return [0, 1].map((k) => tri[i + p * 3 + k] + t * (tri[i + q * 3 + k] - tri[i + p * 3 + k])); };
    const one = at(a, b), two = at(a, c);
    out.push(n === 1 ? [...one, ...two] : [...two, ...one]);
  }
  return out;
}

/** The slicer. Call layer(i) for each layer from the bottom, after prepare(). */
export function slicer(tri, options = {}) {
  const o = { ...PLA, ...options }, { width: w, height } = o, s = across(o) / height, { lo, hi } = bounds(tri);
  const count = Math.max(1, Math.round((hi[2] - lo[2]) / height - 0.01)), g = Math.min(w / 3, 0.15), pad = 1.2;
  const W = Math.ceil((hi[0] - lo[0] + 2 * pad) / g) + 1, H = Math.ceil((hi[1] - lo[1] + 2 * pad) / g) + 1, x0 = lo[0] - pad, y0 = lo[1] - pad;
  if (W * H * count > 4.5e8) throw new Error('That’s too big to work out here. Try thicker layers.');
  const reach = Math.max(1, (o.walls + 1) * w), unit = reach / 127, fields = [];

  // Which triangles each layer's cut could touch.
  const touch = Array.from({ length: count }, () => []);
  for (let i = 0; i < tri.length; i += 9) {
    const a = Math.min(tri[i + 2], tri[i + 5], tri[i + 8]) - lo[2], b = Math.max(tri[i + 2], tri[i + 5], tri[i + 8]) - lo[2];
    for (let k = Math.max(0, Math.floor(a / height - 0.51)); k <= Math.min(count - 1, Math.ceil(b / height)); k++) touch[k].push(i);
  }

  /** How far every point of a layer is from the edge, up to `reach`. Positive is inside. */
  function field(k) {
    const segs = cut(tri, lo[2] + (k + 0.5) * height, touch[k]), near = new Float32Array(W * H).fill(reach), wind = Array.from({ length: H }, () => []);
    for (const [ax, ay, bx, by] of segs) {
      const dx = bx - ax, dy = by - ay, long = dx * dx + dy * dy || 1e-12;
      const top = Math.min(H - 1, Math.floor((Math.max(ay, by) + reach - y0) / g));
      for (let r = Math.max(0, Math.ceil((Math.min(ay, by) - reach - y0) / g)); r <= top; r++) {
        const y = y0 + r * g;
        // Only the stretch of this row that's near enough to matter.
        let from = Math.min(ax, bx), to = Math.max(ax, bx);
        if (Math.abs(dy) > 1e-9) { const p = ax + (dx * (y - reach - ay)) / dy, q = ax + (dx * (y + reach - ay)) / dy; from = Math.max(from, Math.min(p, q)); to = Math.min(to, Math.max(p, q)); }
        const last = Math.min(W - 1, Math.floor((to + reach - x0) / g));
        for (let c = Math.max(0, Math.ceil((from - reach - x0) / g)); c <= last; c++) {
          const px = x0 + c * g - ax, py = y - ay, t = Math.max(0, Math.min(1, (px * dx + py * dy) / long)), d = Math.hypot(px - t * dx, py - t * dy);
          if (d < near[r * W + c]) near[r * W + c] = d;
        }
        if (ay <= y !== by <= y) wind[r].push([ax + (dx * (y - ay)) / dy, by > ay ? 1 : -1]);
      }
    }
    const out = new Int8Array(W * H);
    for (let r = 0; r < H; r++) {
      const row = wind[r].sort((p, q) => p[0] - q[0]);
      let turns = 0, i = 0;
      for (let c = 0; c < W; c++) {
        const x = x0 + c * g;
        while (i < row.length && row[i][0] <= x) turns += row[i++][1];
        const d = Math.round(near[r * W + c] / unit);
        out[r * W + c] = turns ? Math.max(1, d) : -d;
      }
    }
    return out;
  }

  /** Loops where the distance is exactly `at`, going round with the bigger side on the left. */
  const next = new Int32Array(W * H * 2).fill(-1);
  function loops(f, at) {
    const level = at / unit, starts = [], out = [];
    // An edge between two grid points: 2n is to the right, 2n + 1 is up.
    for (let r = 0; r < H - 1; r++) for (let c = 0; c < W - 1; c++) {
      const n = r * W + c, a = f[n] > level, b = f[n + 1] > level, d = f[n + W] > level, e = f[n + W + 1] > level;
      if (a === b && b === d && d === e) continue;
      const south = 2 * n, west = 2 * n + 1, north = 2 * (n + W), east = 2 * (n + 1) + 1;
      const go = (p, q) => { next[p] = q; starts.push(p); };
      const code = a + 2 * b + 4 * e + 8 * d;
      const one = { 1: [south, west], 2: [east, south], 3: [east, west], 4: [north, east], 6: [north, south], 7: [north, west], 8: [west, north], 9: [south, north], 11: [east, north], 12: [west, east], 13: [south, east], 14: [west, south] }[code];
      if (one) go(...one);
      else if (code === 5) { go(south, east); go(north, west); } else { go(east, north); go(west, south); }
    }
    for (const s of starts) {
      if (next[s] < 0) continue;
      const loop = [];
      for (let e = s; next[e] >= 0; ) {
        const n = e >> 1, m = e & 1 ? n + W : n + 1, t = (level - f[n]) / (f[m] - f[n]);
        loop.push([x0 + ((n % W) + (e & 1 ? 0 : t)) * g, y0 + (Math.floor(n / W) + (e & 1 ? t : 0)) * g]);
        const to = next[e]; next[e] = -1; e = to;
      }
      const neat = tidy(loop, 0.03);
      if (neat.length > 2 && around(neat) > 2 * w) out.push(neat);
    }
    return out;
  }

  /** Straight lines across everywhere `inside(n)` says yes. Odd ones run the other way, so it's one long zigzag. */
  function hatch(f, inside, gap, lean, at) {
    const out = [], c = Math.cos(lean), s = Math.sin(lean), corners = [[0, 0], [W, 0], [0, H], [W, H]].map(([p, q]) => [(x0 + p * g) * c + (y0 + q * g) * s, -(x0 + p * g) * s + (y0 + q * g) * c]);
    const u0 = Math.min(...corners.map((p) => p[0])), u1 = Math.max(...corners.map((p) => p[0])), v0 = Math.min(...corners.map((p) => p[1])), v1 = Math.max(...corners.map((p) => p[1])), step = g * 0.8;
    const deep = (u, v) => {
      const p = (u * c - v * s - x0) / g, q = (u * s + v * c - y0) / g, i = Math.floor(p), j = Math.floor(q);
      if (i < 0 || j < 0 || i >= W - 1 || j >= H - 1) return -1;
      const n = j * W + i;
      if (!inside(Math.round(q) * W + Math.round(p))) return -1;
      const a = p - i, b = q - j;
      return ((f[n] * (1 - a) + f[n + 1] * a) * (1 - b) + (f[n + W] * (1 - a) + f[n + W + 1] * a) * b) * unit - at;
    };
    for (let k = Math.ceil(v0 / gap); k * gap <= v1; k++) {
      const v = k * gap, row = [];
      let from = null, was = -1;
      for (let u = u0; u <= u1 + step; u += step) {
        const d = u > u1 ? -1 : deep(u, v);
        if (d > 0 && from === null) from = was < 0 && was > -g ? u - (step * d) / (d - was) : u;
        else if (d <= 0 && from !== null) { const to = d > -g && was > 0 ? u - step + (step * was) / (was - d) : u - step; if (to - from > w * 0.8) row.push([from, to]); from = null; }
        was = d;
      }
      const back = k & 1;
      for (const [a, b] of back ? row.reverse() : row) out.push((back ? [b, a] : [a, b]).map((u) => [u * c - v * s, u * s + v * c]));
    }
    return out;
  }

  let props = null;
  /** Work out the distances for one layer. Do all of these first. */
  function prepare(k) {
    fields[k] = field(k);
    if (k === count - 1 && o.prop) props = hang();
  }

  /** Where there's nothing underneath to print on, all the way down. */
  function hang() {
    const out = Array(count).fill(null), need = new Uint8Array(W * H), lean = -Math.max(0.35, height * 1.3) / unit;
    for (let k = count - 1; k > 0; k--) {
      const f = fields[k], under = fields[k - 1];
      let any = false;
      for (let n = 0; n < f.length; n++) {
        if (f[n] > 0 && under[n] < lean) need[n] = 1;
        if (under[n] > 0) need[n] = 0;
        if (need[n]) any = true;
      }
      if (any) out[k - 1] = Uint8Array.from(need, (v, n) => v && under[n] * unit < -0.55);
    }
    return out;
  }

  /** Everything the nozzle draws in one layer: { kind, points, loop }. */
  function layer(k) {
    const f = fields[k], paths = [], inner = w / 2 + (o.walls - 0.5) * s, edge = (inner + s * 0.5 - w * 0.25) / unit, turn = k % 2 ? Math.PI * 0.75 : Math.PI * 0.25;
    for (let i = o.walls - 1; i >= 0; i--) for (const points of loops(f, w / 2 + s * i)) paths.push({ kind: i ? 'wall' : 'edge', points, loop: true });
    // Solid wherever the top or the bottom of the part is close.
    const flat = new Uint8Array(f.length), rest = new Uint8Array(f.length), start = Math.floor(edge) - 1;
    for (let n = 0; n < f.length; n++) {
      if (f[n] < start) continue;
      let deep = true;
      for (let j = 1; deep && j <= o.solid; j++) deep = k - j >= 0 && k + j < count && fields[k - j][n] > 0 && fields[k + j][n] > 0;
      if (deep) rest[n] = 1; else flat[n] = 1;
    }
    const at = edge * unit;
    for (const points of join(hatch(f, (n) => flat[n], s, turn, at), s * 2.4, f, at)) paths.push({ kind: 'solid', points });
    if (o.fill > 0) for (const points of join(hatch(f, (n) => rest[n], s / o.fill, turn, at), (s / o.fill) * 2, f, at)) paths.push({ kind: 'fill', points });
    if (props?.[k]) for (const points of hatch(f, (n) => props[k][n], 2.4, Math.PI / 2, -1e9)) paths.push({ kind: 'prop', points });
    return order(paths);
  }

  /** Join lines end to end when the nozzle can go straight across without leaving the part. */
  function join(lines, far, f, at) {
    const out = [];
    for (const l of lines) {
      const last = out.at(-1), a = last?.at(-1), b = l[0];
      if (a && Math.hypot(a[0] - b[0], a[1] - b[1]) <= far && Array.from({ length: 5 }, (_, i) => (i + 0.5) / 5).every((t) => {
        const n = Math.round((a[1] + (b[1] - a[1]) * t - y0) / g) * W + Math.round((a[0] + (b[0] - a[0]) * t - x0) / g);
        return f[n] * unit > at - w * 0.75;
      })) last.push(...l); else out.push([...l]);
    }
    return out;
  }

  return { count, bounds: { lo, hi }, options: o, prepare, layer, field: (k) => ({ f: fields[k], W, H, g, x0, y0, unit }) };
}

const around = (loop) => loop.reduce((s, p, i) => { const q = loop[(i + 1) % loop.length]; return s + Math.hypot(p[0] - q[0], p[1] - q[1]); }, 0);

/** Leave out points that aren't doing anything. */
export function tidy(loop, off) {
  if (loop.length < 4) return loop;
  // Start from the two points furthest apart, so nothing important goes.
  const far = (from) => loop.reduce((best, p, i) => { const d = Math.hypot(p[0] - loop[from][0], p[1] - loop[from][1]); return d > best[0] ? [d, i] : best; }, [-1, 0])[1];
  const a = far(0), b = far(a), keep = new Uint8Array(loop.length), n = loop.length, todo = [[a, b > a ? b : b + n], [b, a > b ? a : a + n]];
  keep[a] = keep[b] = 1;
  while (todo.length) {
    const [i, j] = todo.pop(), [px, py] = loop[i % n], [qx, qy] = loop[j % n], dx = qx - px, dy = qy - py, long = Math.hypot(dx, dy) || 1e-9;
    let worst = off, at = -1;
    for (let k = i + 1; k < j; k++) { const d = Math.abs((loop[k % n][0] - px) * dy - (loop[k % n][1] - py) * dx) / long; if (d > worst) { worst = d; at = k; } }
    if (at >= 0) { keep[at % n] = 1; todo.push([i, at], [at, j]); }
  }
  return loop.filter((_, i) => keep[i]);
}

/** Props, then walls, then what goes inside them, always going to whatever's nearest next. */
function order(paths) {
  const out = [];
  let at = [0, 0];
  for (const kinds of [['prop'], ['edge', 'wall'], ['solid', 'fill']]) {
    const left = paths.filter((p) => kinds.includes(p.kind));
    while (left.length) {
      let best = Infinity, which = 0, from = 0;
      left.forEach((p, i) => {
        const try_ = (q, j) => { const d = (q[0] - at[0]) ** 2 + (q[1] - at[1]) ** 2; if (d < best) { best = d; which = i; from = j; } };
        if (p.loop) p.points.forEach(try_); else { try_(p.points[0], 0); try_(p.points.at(-1), 1); }
      });
      const [p] = left.splice(which, 1);
      const points = p.loop ? [...p.points.slice(from), ...p.points.slice(0, from + 1)] : from ? [...p.points].reverse() : p.points;
      out.push({ kind: p.kind, points });
      at = points.at(-1);
    }
  }
  return out;
}

/** Every move the printer makes: { x, y, z, push, speed, kind }, where push is millimetres of thread. */
export function moves(layers, { lo, hi }, o, speeds = SPEEDS, bed = [220, 220]) {
  const s = { ...SPEEDS, ...speeds }, dx = bed[0] / 2 - (lo[0] + hi[0]) / 2, dy = bed[1] / 2 - (lo[1] + hi[1]) / 2, out = [];
  const area = across(o), thread = Math.PI * (o.thread / 2) ** 2;
  let at = null, out_ = false;
  const draw = (kind, points, z, first) => {
    const [x, y] = points[0], far = at ? Math.hypot(x - at[0], y - at[1]) : Infinity, step = !at || z !== at[2];
    if (far > 1e-6 || step) {
      const pull = out_ && far > 2;
      if (pull) out.push({ kind: 'pull', push: -s.pull, speed: s.pullSpeed });
      out.push({ x: x + dx, y: y + dy, z, push: 0, speed: s.move, kind: 'move' });
      if (pull) out.push({ kind: 'pull', push: s.pull, speed: s.pullSpeed });
    }
    let p = points[0];
    for (const q of points.slice(1)) {
      const d = Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (d < 1e-6) continue;
      out.push({ x: q[0] + dx, y: q[1] + dy, z, push: (d * area) / thread, speed: first ? Math.min(s.first, s[kind]) : s[kind], kind });
      p = q;
    }
    at = [...p, z]; out_ = true;
  };
  layers.forEach((paths, k) => {
    const z = +((k + 1) * o.height).toFixed(4);
    if (k === 0) for (const gap of [5, 5 + o.width]) draw('skirt', [[lo[0] - gap, lo[1] - gap], [hi[0] + gap, lo[1] - gap], [hi[0] + gap, hi[1] + gap], [lo[0] - gap, hi[1] + gap], [lo[0] - gap, lo[1] - gap]], z, true);
    for (const p of paths) draw(p.kind, p.points, z, k === 0);
  });
  return out;
}

/** How long it takes, with speeding up and slowing down. Gives back when each move ends, in seconds. */
export function clock(list, { speedUp = SPEEDS.speedUp, jerk = SPEEDS.jerk, climb = 12 } = {}) {
  const n = list.length, end = new Float64Array(n), long = new Float64Array(n), into = new Float64Array(n + 1), dir = [];
  let at = null;
  // The most speed it can carry into each move, given how sharp the corner is.
  for (let i = 0; i < n; i++) {
    const m = list[i];
    if (m.x === undefined) { dir.push(null); continue; }
    const d = at ? [m.x - at[0], m.y - at[1], m.z - at[2]] : [0, 0, 0], len = Math.hypot(...d);
    long[i] = len; at = [m.x, m.y, m.z];
    const speed = d[2] ? Math.min(m.speed, (climb * len) / Math.abs(d[2])) : m.speed;
    dir.push(len ? { v: d.map((v) => (v / len) * speed), speed } : null);
    const was = dir[i - 1], now = dir[i];
    if (!was || !now) continue;
    let scale = 1;
    const slow = Math.min(was.speed, now.speed);
    for (const k of [0, 1]) { const jump = Math.abs((now.v[k] / now.speed - was.v[k] / was.speed) * slow); if (jump > jerk) scale = Math.min(scale, jerk / jump); }
    if (d[2]) scale = 0;
    into[i] = slow * scale;
  }
  for (let i = n - 1; i >= 0; i--) into[i] = Math.min(into[i], Math.sqrt(into[i + 1] ** 2 + 2 * speedUp * long[i]));
  let t = 0;
  for (let i = 0; i < n; i++) {
    into[i + 1] = Math.min(into[i + 1], Math.sqrt(into[i] ** 2 + 2 * speedUp * long[i]));
    if (!dir[i]) t += list[i].x === undefined ? Math.abs(list[i].push) / list[i].speed : 0;
    else {
      const top = dir[i].speed, a = into[i], b = into[i + 1], ramps = (2 * top * top - a * a - b * b) / (2 * speedUp);
      if (ramps <= long[i]) t += (2 * top - a - b) / speedUp + (long[i] - ramps) / top;
      else t += (2 * Math.sqrt(speedUp * long[i] + (a * a + b * b) / 2) - a - b) / speedUp;
    }
    end[i] = t;
  }
  return end;
}

export const grams = (list, o) => (list.reduce((s, m) => s + m.push, 0) * Math.PI * (o.thread / 2) ** 2 * o.density) / 1000;

/** The file a printer reads. */
export function gcode(list, o) {
  const out = [`; ${o.name ?? 'Part'}, ${o.height} mm layers, ${Math.round(o.fill * 100)}% filled`, 'M140 S' + o.bed, 'M104 S' + o.hot, 'G28 ; go to the corner', 'M190 S' + o.bed, 'M109 S' + o.hot, 'G21', 'G90', 'M83', 'G92 E0', 'M107'];
  let z = 0, speed = 0, layer = 0;
  for (const m of list) {
    const f = Math.round(m.speed * 60), say = f === speed ? '' : ` F${f}`;
    speed = f;
    if (m.x === undefined) { out.push(`G1 E${m.push.toFixed(5)}${say}`); continue; }
    if (m.z !== z) { z = m.z; layer++; out.push(`;LAYER:${layer}`); if (layer === 2) out.push('M106 S255'); out.push(`G1 Z${z.toFixed(3)} F${(speed = 720)}`); }
    out.push(m.push ? `G1 X${m.x.toFixed(3)} Y${m.y.toFixed(3)} E${m.push.toFixed(5)}${speed === f ? say : ` F${(speed = f)}`}` : `G0 X${m.x.toFixed(3)} Y${m.y.toFixed(3)}${speed === f ? say : ` F${(speed = f)}`}`);
  }
  out.push('G1 E-2 F2400', `G1 Z${(z + 10).toFixed(2)} F720`, 'G0 X5 Y200 F7800', 'M104 S0', 'M140 S0', 'M107', 'M84');
  return out.join('\n') + '\n';
}

/** Read moves back out of a printer file, this one's or another program's. */
export function readGcode(text) {
  const out = [];
  let x, y, z = 0, e = 0, speed = 25, near = false;
  for (const line of text.split('\n')) {
    const code = line.split(';')[0].trim();
    if (!code) continue;
    const word = code.split(/\s+/)[0], at = (k) => { const m = code.match(new RegExp(`\\s${k}(-?[\\d.]+)`)); return m ? +m[1] : undefined; };
    if (word === 'M83') near = true;
    else if (word === 'M82') near = false;
    else if (word === 'G92') { if (at('E') !== undefined) e = at('E'); }
    else if (word === 'G0' || word === 'G1') {
      if (at('F')) speed = at('F') / 60;
      const E = at('E'), push = E === undefined ? 0 : near ? E : E - e;
      if (E !== undefined && !near) e = E;
      const moved = ['X', 'Y', 'Z'].some((k) => at(k) !== undefined);
      x = at('X') ?? x; y = at('Y') ?? y; z = at('Z') ?? z;
      if (moved && x !== undefined) out.push({ x, y, z, push, speed, kind: push > 0 ? 'draw' : 'move' });
      else if (push) out.push({ push, speed, kind: 'pull' });
    }
  }
  return out;
}

/** All of it at once. */
export function plan(tri, options = {}, speeds = {}) {
  const s = slicer(tri, options);
  for (let k = 0; k < s.count; k++) s.prepare(k);
  const layers = Array.from({ length: s.count }, (_, k) => s.layer(k)), list = moves(layers, s.bounds, s.options, speeds), times = clock(list, speeds);
  return { ...s, layers, moves: list, times, seconds: times.at(-1) ?? 0, grams: grams(list, s.options) };
}
