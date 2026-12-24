import {
  ACESFilmicToneMapping, AmbientLight, BufferAttribute, BufferGeometry, Color, DirectionalLight, DoubleSide, Group, HemisphereLight,
  LineBasicMaterial, LineSegments, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, Scene, SphereGeometry, Vector3, WebGLRenderer,
} from "three";
import data from "./parts.json";
import { drill, judge, random } from "./verdict.js";

const $ = (id) => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const bytes = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer;
const NS = "http://www.w3.org/2000/svg";
const put = (p, n, a, t) => {
  const e = document.createElementNS(NS, n);
  for (const k in a) e.setAttribute(k, a[k]);
  if (t != null) e.textContent = t;
  p.append(e);
  return e;
};

// ---------- 3D ----------
const renderer = new WebGLRenderer({ canvas: $("gl"), antialias: true, alpha: true });
renderer.toneMapping = ACESFilmicToneMapping;
const scene = new Scene(), camera = new PerspectiveCamera(30, 1, 10, 5000), world = new Group();
scene.add(world, new HemisphereLight(0xdfe3ff, 0x1a1c60, 1.5), new AmbientLight(0xffffff, 0.35));
const sun = new DirectionalLight(0xfff3e0, 2.6), rim = new DirectionalLight(0x9aa4ff, 1.6);
sun.position.set(-300, 600, 350);
rim.position.set(400, 150, -400);
scene.add(sun, rim);
const LIT = new Color(0xffa13d);

function unpack(m, colour, { edge = 0x1a1d5c, lineOpacity = 0.75, ...look } = {}) {
  const raw = new Uint16Array(bytes(m.points)), at = new Float32Array(raw.length);
  for (let i = 0; i < raw.length; i++) at[i] = raw[i] * m.step + m.low[i % 3];
  const index = m.wide ? new Uint32Array(bytes(m.triangles)) : new Uint16Array(bytes(m.triangles));
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(at, 3));
  g.setIndex(new BufferAttribute(index, 1));
  g.computeVertexNormals();
  const mesh = new Mesh(g, new MeshStandardMaterial({ color: colour, metalness: 0.35, roughness: 0.48, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, ...look }));
  const l = new Uint16Array(bytes(m.lines)), la = new Float32Array(l.length);
  for (let i = 0; i < l.length; i++) la[i] = l[i] * m.step + m.low[i % 3];
  const lg = new BufferGeometry();
  lg.setAttribute("position", new BufferAttribute(la, 3));
  const lines = new LineSegments(lg, new LineBasicMaterial({ color: edge, transparent: true, opacity: lineOpacity }));
  const group = new Group();
  group.add(mesh, lines);
  group.mesh = mesh;
  // Which corners belong to which face of the design, so a rule can light its own surfaces.
  group.faces = new Map();
  let t = 0;
  for (const [id, n] of m.faces) {
    const list = group.faces.get(id) ?? [];
    list.push([t * 3, (t + n) * 3]);
    group.faces.set(id, list);
    t += n;
  }
  return group;
}

const gauges = data.parts.flatMap((part) => part.gauges.map((gauge) => ({ part, gauge })));
const solids = new Map(data.parts.map((p) => [p.id, unpack(p.mesh, 0xb9bdc9)]));
let now, partMesh, plate, pins, marks, lift = 1, drop = 0, turn = 0.62, tilt = 0.62, dragging, lights = new Set(), glow;

function choose(i) {
  now = gauges[i];
  const { part, gauge } = now;
  world.clear();
  const [x, y, up] = gauge.axes.map((a) => new Vector3(...a));
  partMesh = solids.get(part.id);
  plate = unpack(gauge.body, 0xffd9a6, { transparent: true, opacity: 0.2, depthWrite: false, edge: 0xf2b56b, lineOpacity: 1, metalness: 0.1 });
  pins = unpack(gauge.pins, 0xe8a552, { metalness: 0.55, roughness: 0.3, edge: 0x6b3c10, lineOpacity: 0.6 });
  marks = gauge.holes.map((h) => {
    const m = new Mesh(new SphereGeometry(Math.max(3.4, h.pin * 0.72), 20, 14), new MeshStandardMaterial({ color: 0xff5a4d, emissive: 0xff3a2c, emissiveIntensity: 0.9, transparent: true, opacity: 0.85, depthTest: false }));
    m.position.copy(x.clone().multiplyScalar(h.at[0]).addScaledVector(y, h.at[1]).addScaledVector(up, gauge.touch));
    m.visible = false;
    m.renderOrder = 5;
    return m;
  });
  const inner = new Group();
  inner.add(partMesh, plate, pins, ...marks);
  // Stand the part up so the gauge comes down from above, centred on the holes.
  const [x0, y0, x1, y1] = gauge.plate, span = Math.max(x1 - x0, (y1 - y0) * 1.25);
  const small = span < 120;
  const mid = small ? [(x0 + x1) / 2, (y0 + y1) / 2] : [0, 0];
  const basis = new Matrix4().makeBasis(x, up, y.clone().negate()).invert();
  inner.applyMatrix4(basis);
  inner.position.set(-mid[0], -gauge.touch, mid[1]);
  world.add(inner);
  world.size = small ? 125 : Math.max(330, span);
  lift = small ? 26 : gauge.id === "panel" ? 74 : 60;
  drop = 0;
  [...$("pick").children].forEach((b, k) => b.setAttribute("aria-pressed", k === i));
  paint(new Set());
  rules();
  $("sheet").src = `gauges/${part.id}-${gauge.id}.svg`;
  $("gd").innerHTML = `The gauge was designed from those rules. Take the <a href="gauges/${part.id}-${gauge.id}.step" download>3D file</a> or the <a href="gauges/${part.id}-${gauge.id}.svg">drawing</a>.`;
  one();
  curve();
}

function paint(ids) {
  lights = ids;
  plate.visible = pins.visible = !ids.size;
  glow?.removeFromParent();
  glow = null;
  if (!ids.size) return;
  // Shown through the metal, or the walls of small holes would be too hard to find.
  const { index, attributes } = partMesh.mesh.geometry, corners = [];
  for (const id of ids) for (const [a, b] of partMesh.faces.get(id) ?? []) for (let k = a; k < b; k++) corners.push(index.getX(k));
  const g = new BufferGeometry();
  g.setAttribute("position", attributes.position);
  g.setIndex(corners);
  glow = new Mesh(g, new MeshBasicMaterial({ color: LIT, transparent: true, opacity: 0.85, depthTest: false, side: DoubleSide, toneMapped: false }));
  glow.renderOrder = 4;
  partMesh.add(glow);
}

function resize() {
  const v = $("gl"), w = v.clientWidth, h = v.clientHeight;
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
function render() {
  const d = (world.size * 1.35) / Math.tan((camera.fov * Math.PI) / 360) / Math.min(1, camera.aspect) / 1.55;
  camera.position.set(Math.sin(turn) * Math.cos(tilt) * d, Math.sin(tilt) * d, Math.cos(turn) * Math.cos(tilt) * d);
  camera.lookAt(0, world.size * 0.045, 0);
  const up = new Vector3(...now.gauge.axes[2]);
  for (const g of [plate, pins]) g.position.copy(up).multiplyScalar(lift * (1 - drop));
  renderer.render(scene, camera);
}

// ---------- one part ----------
let seed = 7, part, verdict, timer;
const normal = random(20261);
const settings = () => [+$("spread").value, +$("size").value];
const letter = (i) => String.fromCharCode(65 + i);
const mm = (v) => `${v.toFixed(2)} mm`;

function one(keep) {
  if (lights.size) {
    paint(new Set());
    document.querySelectorAll("#rules button").forEach((x) => x.setAttribute("aria-pressed", "false"));
  }
  if (!keep) part = drill(now.gauge, ...settings(), normal);
  verdict = judge(now.gauge, part.points, part.diameters);
  cancelAnimationFrame(timer);
  marks.forEach((m) => (m.visible = false));
  $("verdict").textContent = "";
  $("why").textContent = "";
  targets();
  // Pins that jam land on the surface, so the gauge stops as high as its longest jammed pin.
  const jammed = blocked();
  const rest = verdict.checks[0].room >= 0 ? 1 : jammed.length ? 1 - Math.max(...jammed.map((i) => Math.min(now.gauge.holes[i].length, 7))) / lift : 1;
  const begin = performance.now();
  const fall = (t) => {
    const f = still ? 1 : Math.min(1, (t - begin) / 900);
    drop = rest * (f < 1 ? f * f * (3 - 2 * f) : 1);
    render();
    if (f < 1) timer = requestAnimationFrame(fall);
    else {
      marks.forEach((m, i) => (m.visible = jammed.includes(i)));
      say(jammed);
      render();
    }
  };
  timer = requestAnimationFrame(fall);
}

function blocked() {
  const out = new Set();
  // Only the first check is this steel gauge. The others need a second gauge, for spacing alone.
  now.gauge.checks.slice(0, 1).forEach((c, k) => {
    if (verdict.checks[k].room >= 0) return;
    const { shift } = verdict.checks[k];
    c.holes.forEach((h, j) => {
      const n = now.gauge.holes[h].at, p = verdict.held[h];
      const off = Math.hypot(p[0] - n[0] + shift[0] - n[1] * shift[2], p[1] - n[1] + shift[1] + n[0] * shift[2]);
      if (off - (part.diameters[h] - c.pins[j]) / 2 > -0.002) out.add(h);
    });
  });
  return [...out].sort((a, b) => a - b);
}

function say(jammed) {
  const v = $("verdict"), w = $("why");
  v.className = verdict.ok ? "go" : "no";
  v.textContent = verdict.ok ? "Go" : "No go";
  const failed = now.gauge.checks.filter((_, k) => verdict.checks[k].room < 0);
  const failing = verdict.checks[0].room < 0 ? verdict.checks.slice(0, 1) : verdict.checks;
  const tight = Math.min(...failing.map((c) => c.room));
  if (verdict.ok) w.textContent = `Every pin drops in. The tightest has ${mm(tight)} to spare.`;
  else if (failed.every((c) => c.what === "spacing")) w.textContent = `This gauge drops in, but the holes are not close enough to each other. The second gauge, which checks spacing, jams by ${mm(-tight)}.`;
  else if (jammed.length === 1) w.textContent = `Hole ${letter(jammed[0])} is ${mm(-tight)} too far out for its pin.`;
  else w.textContent = `${jammed.length} pins jam: holes ${jammed.map(letter).join(", ")}. The worst is ${mm(-tight)} too far out.`;
}

function targets() {
  const box = $("targets");
  box.replaceChildren();
  const main = now.gauge.checks[0], bad = new Set(blocked()), { shift } = verdict.checks[0];
  main.holes.forEach((h, j) => {
    const hole = now.gauge.holes[h], n = hole.at, p = verdict.held[h];
    const dx = p[0] - n[0] + shift[0] - n[1] * shift[2], dy = p[1] - n[1] + shift[1] + n[0] * shift[2];
    const base = hole.tolerance / 2, room = (part.diameters[h] - main.pins[j]) / 2, k = 27 / Math.max(base * 1.35, room);
    const div = document.createElement("div"), s = put(div, "svg", { viewBox: "-36 -36 72 72" }), colour = bad.has(h) ? "#ff7d72" : "#5fe0a0";
    put(s, "circle", { r: room * k, fill: "#ffffff14", stroke: "#f2b56b", "stroke-width": 1.4, "stroke-dasharray": "3 3" });
    put(s, "circle", { r: base * k, fill: "#ffffff14", stroke: "#f2b56b", "stroke-width": 1.8 });
    put(s, "path", { d: "M-5 0H5M0 -5V5", stroke: "#cdd2ff", "stroke-width": 1 });
    const far = Math.hypot(dx, dy) * k, c = far > 33 ? 33 / far : 1;
    put(s, "circle", { cx: dx * k * c, cy: -dy * k * c, r: 4.4, fill: colour });
    div.append(letter(h));
    box.append(div);
  });
}

// ---------- a thousand parts ----------
let job = 0;
function batch(gauge, spread, size, count) {
  const r = random(99);
  let ok = 0;
  for (let i = 0; i < count; i++) {
    const p = drill(gauge, spread, size, r);
    ok += judge(gauge, p.points, p.diameters).ok;
  }
  return ok / count;
}
function curve() {
  const mine = ++job, { gauge } = now, spread = settings()[0], out = [];
  const steps = Array.from({ length: 10 }, (_, i) => 0.05 + i * 0.1);
  const next = () => {
    if (mine !== job) return;
    out.push([steps[out.length], batch(gauge, spread, steps[out.length], 1000)]);
    chart(out, steps.length);
    if (out.length < steps.length) setTimeout(next, 0);
  };
  setTimeout(next, 30);
}
function chart(points, total) {
  const s = $("yield"), h = now.gauge.holes[now.gauge.checks[0].holes.at(-1)];
  s.replaceChildren();
  const X = (v) => 60 + v * 560, Y = (v) => 320 - v * 290;
  for (const v of [0, 0.25, 0.5, 0.75, 1]) {
    put(s, "path", { d: `M60 ${Y(v)}H620`, stroke: "#ffffff26" });
    put(s, "text", { x: 50, y: Y(v) + 5, "text-anchor": "end" }, `${v * 100}%`);
  }
  put(s, "text", { x: 60, y: 348 }, `Smallest allowed, ${h.low.toFixed(2)} mm`);
  put(s, "text", { x: 620, y: 348, "text-anchor": "end" }, `Largest allowed, ${h.high.toFixed(2)} mm`);
  put(s, "text", { x: 340, y: 374, "text-anchor": "middle" }, "Hole size the drill aims for");
  put(s, "path", { d: "M" + points.map(([a, b]) => `${X(a)} ${Y(b)}`).join("L"), fill: "none", stroke: "#5fe0a0", "stroke-width": 4, "stroke-linejoin": "round" });
  for (const [a, b] of points) put(s, "circle", { cx: X(a), cy: Y(b), r: 5, fill: "#5fe0a0" });
  const size = settings()[1];
  put(s, "path", { d: `M${X(size)} 30V320`, stroke: "#f2b56b", "stroke-width": 2, "stroke-dasharray": "5 5" });
  put(s, "text", { x: X(size) + (size > 0.7 ? -8 : 8), y: 24, "text-anchor": size > 0.7 ? "end" : "start", style: "fill:#f2b56b" }, "Your drill");
  if (points.length === total) {
    const a = Math.round(points[0][1] * 100), b = Math.round(points.at(-1)[1] * 100), more = ((h.high - h.low) * 0.9).toFixed(2);
    $("yh").textContent = b > a + 1 ? `A bigger drill bit takes good parts from ${a}% to ${b}%` : a > 97 ? "This drill is accurate enough at any size" : "This drill wanders too far for size to help";
    $("yp").textContent = b > a + 1 ? `Same machine, same drawing. Aiming ${more} mm larger, still inside the allowed size, gives every pin more room. The circled M on the drawing is what permits it.` : "Change how far the drill wanders and watch the curve.";
  }
}

// ---------- the rules ----------
const SIGN = { position: "⌖", flatness: "⏥", perpendicularity: "⟂", parallelism: "∥", "surface profile": "⌓" };
function rules() {
  const list = $("rules");
  list.replaceChildren();
  const [first] = now.gauge.checks.flatMap((c) => c.holes.map((h) => now.gauge.holes[h].requirement)).slice(-1);
  const sorted = [...now.part.requirements].sort((a, b) => (b.id === first) - (a.id === first));
  for (const q of sorted) {
    const li = document.createElement("li"), b = document.createElement("button"), f = document.createElement("div"), say = document.createElement("span");
    f.className = "fcf";
    const cells = [SIGN[q.kind] ?? q.kind, `${q.round ? "⌀" : ""}${+q.value.toPrecision(3)}${q.mmc ? " Ⓜ" : ""}`, ...q.datums.map((d) => d.replace(/ at maximum material/g, " Ⓜ"))];
    for (const c of cells) f.append(Object.assign(document.createElement("i"), { textContent: c }));
    say.textContent = q.say;
    b.append(f, say);
    b.setAttribute("aria-pressed", "false");
    b.onclick = () => {
      const on = b.getAttribute("aria-pressed") !== "true";
      list.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", "false"));
      b.setAttribute("aria-pressed", on);
      paint(new Set(on ? q.faces : []));
      if (on) {
        drop = 0;
        marks.forEach((m) => (m.visible = false));
        $("gl").scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
        $("verdict").className = "";
        $("verdict").textContent = cells.join("  ");
        $("why").textContent = q.say;
      }
      render();
    };
    li.append(b);
    list.append(li);
  }
}

// ---------- controls ----------
gauges.forEach(({ part, gauge }, i) => {
  const b = document.createElement("button");
  b.innerHTML = `${gauge.title}<small>${part.title}</small>`;
  b.onclick = () => choose(i);
  $("pick").append(b);
});
function show() {
  const [spread, size] = settings(), h = now.gauge.holes[now.gauge.checks[0].holes.at(-1)];
  $("spreadv").textContent = mm(spread);
  $("sizev").textContent = mm(h.low + (h.high - h.low) * size);
}
$("one").onclick = () => one();
$("many").onclick = () => {
  const [spread, size] = settings(), share = batch(now.gauge, spread, size, 1000);
  cancelAnimationFrame(timer);
  marks.forEach((m) => (m.visible = false));
  drop = 0;
  render();
  $("verdict").className = share > 0.9 ? "go" : "no";
  $("verdict").textContent = `${Math.round(share * 1000)} of 1,000`;
  $("why").textContent = "parts pass. The rest are scrap. Try a larger hole size before buying a better machine.";
};
let wait;
$("spread").oninput = $("size").oninput = (e) => {
  show();
  clearTimeout(wait);
  wait = setTimeout(() => {
    one();
    if (e.target.id === "spread") curve();
    else chart([...document.querySelectorAll("#yield circle")].map((c) => [(+c.getAttribute("cx") - 60) / 560, (320 - +c.getAttribute("cy")) / 290]), 10);
  }, 160);
};
$("gl").onpointerdown = (e) => {
  dragging = [e.clientX, e.clientY, turn, tilt];
  $("gl").setPointerCapture(e.pointerId);
};
$("gl").onpointermove = (e) => {
  if (!dragging) return;
  turn = dragging[2] - (e.clientX - dragging[0]) * 0.008;
  tilt = Math.max(-1.2, Math.min(1.45, dragging[3] + (e.clientY - dragging[1]) * 0.006));
  render();
};
$("gl").onpointerup = $("gl").onpointercancel = () => (dragging = null);
addEventListener("resize", () => {
  resize();
  render();
});
resize();
now = gauges[0];
choose(+(new URLSearchParams(location.search).get("gauge") ?? 0));
show();
$("pick").addEventListener("click", show);
window.bench = { set: (o) => { if (o.turn != null) turn = o.turn; if (o.tilt != null) tilt = o.tilt; if (o.drop != null) drop = o.drop; render(); }, one, judge: () => verdict, points: (p, d) => { part = { points: p, diameters: d }; one(true); }, now: () => now };
