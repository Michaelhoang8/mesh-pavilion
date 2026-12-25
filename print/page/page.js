// ---- the page ----
const $ = (id) => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const KINDS = { edge: ['Outside wall', '#ff2e88'], wall: ['Inside walls', '#ff7a1a'], solid: ['Solid top and bottom', '#e0a800'], fill: ['Filling', '#6a4be0'], prop: ['Props', '#0f9f8e'], skirt: ['A warm-up lap', '#7d86c9'] };
const hours = (s) => { const m = Math.round(s / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`; };

function theirs() {
  const b = Uint8Array.from(atob(PART), (c) => c.charCodeAt(0)), v = new DataView(b.buffer), n = v.getUint32(0, true), faces = (b.length - 4 - n * 12) / 2, out = new Float64Array(faces * 3);
  for (let i = 0; i < faces; i++) for (let k = 0; k < 3; k++) out[i * 3 + k] = v.getFloat32(4 + v.getUint16(4 + n * 12 + i * 2, true) * 12 + k * 4, true);
  return out;
}
/** How wide it can look, whichever way it's turned. */
function girth(t) { const { lo, hi } = bounds(t), x = (lo[0] + hi[0]) / 2, y = (lo[1] + hi[1]) / 2; let most = 0; for (let i = 0; i < t.length; i += 3) most = Math.max(most, Math.hypot(t[i] - x, t[i + 1] - y)); return most * 2; }
let tri = theirs(), name = 'The NIST test part', job = null, run = 0, turn = 0.5, tip = 0.62, shown = 0, playing = 0, broad = girth(tri);

// ---- looking at it ----
const view = $('view'), pen = view.getContext('2d'), sheet = document.createElement('canvas'), ink = sheet.getContext('2d');
let W = 0, H = 0, dpr = 1, eye = null, drawn = 0, stops = [];
function look() {
  const r = view.getBoundingClientRect();
  W = r.width; H = r.height; dpr = Math.min(2, devicePixelRatio || 1);
  for (const c of [view, sheet]) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
  if (!job) return;
  const { lo, hi } = job.bounds, wide = broad, tall = hi[2] - lo[2];
  const zoom = Math.min((W * 0.94) / wide, (H * 0.86) / (wide * Math.sin(tip) + tall * Math.cos(tip) + 6));
  eye = { zoom, c: Math.cos(turn), s: Math.sin(turn), flat: Math.sin(tip), up: Math.cos(tip), cx: W / 2, cy: H * 0.52 + (tall / 2) * Math.cos(tip) * zoom };
}
// x and y from the middle of the bed.
const spot = (x, y, z) => [eye.cx + (x * eye.c - y * eye.s) * eye.zoom, eye.cy - (x * eye.s + y * eye.c) * eye.flat * eye.zoom - z * eye.up * eye.zoom];

function bed() {
  ink.setTransform(dpr, 0, 0, dpr, 0, 0);
  ink.clearRect(0, 0, W, H);
  const path = (pts) => { ink.beginPath(); pts.forEach((p, i) => ink[i ? 'lineTo' : 'moveTo'](...spot(...p, 0))); };
  path([[-110, -110], [110, -110], [110, 110], [-110, 110]]); ink.closePath(); ink.fillStyle = '#eceeff'; ink.fill();
  ink.strokeStyle = '#c3c9ff'; ink.lineWidth = 1.5;
  for (let v = -110; v <= 110; v += 20) { path([[v, -110], [v, 110]]); ink.stroke(); path([[-110, v], [110, v]]); ink.stroke(); }
}
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
/** Rainbow thread: pink at the bottom, yellow at the top. Lines facing the light are brighter. */
function colour(kind, z, dx, dy) {
  const top = job.bounds.hi[2] - job.bounds.lo[2] || 1, t = Math.min(1, z / top);
  let c = $('show').checked ? [1, 3, 5].map((i) => parseInt(KINDS[kind][1].slice(i, i + 2), 16)) : t < 0.5 ? mix([255, 46, 136], [255, 122, 26], t * 2) : mix([255, 122, 26], [255, 214, 40], t * 2 - 1);
  const d = Math.hypot(dx, dy) || 1, face = Math.abs((dx * eye.c - dy * eye.s) / d), light = kind === 'edge' || kind === 'wall' ? 0.72 + 0.28 * face : 0.9 + 0.1 * face;
  if (kind === 'skirt' || kind === 'prop') c = [1, 3, 5].map((i) => parseInt(KINDS[kind][1].slice(i, i + 2), 16));
  return `rgb(${c.map((v) => Math.round((v * Math.round(light * 14)) / 14)).join(' ')})`;
}
function lines(from, to) {
  const list = job.moves;
  ink.lineCap = 'round'; ink.lineJoin = 'round'; ink.lineWidth = Math.max(1, job.options.width * eye.zoom * 0.92);
  let was = null, at = from ? list[from - 1] : null;
  // Pulling the thread back has no place, so look past it.
  for (let i = from - 1; at && at.x === undefined; i--) at = list[i];
  const stop = () => { if (was) ink.stroke(); was = null; };
  for (let i = from; i < to; i++) {
    const m = list[i];
    if (m.x === undefined) continue;
    if (m.push > 0 && at) {
      const c = colour(m.kind, m.z, m.x - at.x, m.y - at.y);
      if (c !== was) { stop(); ink.beginPath(); ink.strokeStyle = was = c; ink.moveTo(...spot(at.x - 110, at.y - 110, at.z)); }
      ink.lineTo(...spot(m.x - 110, m.y - 110, m.z));
    } else stop();
    at = m;
  }
  stop();
}
/** Draw the print up to a move. Going back starts from the last picture kept. */
function upto(n) {
  if (n < drawn) {
    const s = stops.filter((q) => q.n <= n).at(-1);
    stops = stops.filter((q) => q.n <= n);
    if (s) { ink.setTransform(1, 0, 0, 1, 0, 0); ink.clearRect(0, 0, sheet.width, sheet.height); ink.drawImage(s.pic, 0, 0); ink.setTransform(dpr, 0, 0, dpr, 0, 0); drawn = s.n; } else { bed(); drawn = 0; }
  }
  const every = 14000;
  while (drawn < n) {
    const to = Math.min(n, (Math.floor(drawn / every) + 1) * every);
    lines(drawn, to); drawn = to;
    if (drawn % every === 0 && stops.length < 12) { const pic = document.createElement('canvas'); pic.width = sheet.width; pic.height = sheet.height; pic.getContext('2d').drawImage(sheet, 0, 0); stops.push({ n: drawn, pic }); }
  }
}
function show(n) {
  shown = n; upto(n);
  pen.setTransform(1, 0, 0, 1, 0, 0); pen.clearRect(0, 0, view.width, view.height); pen.drawImage(sheet, 0, 0); pen.setTransform(dpr, 0, 0, dpr, 0, 0);
  if (n && n < job.moves.length) { let i = n - 1; while (i > 0 && job.moves[i].x === undefined) i--; nozzle(job.moves[i]); }
  if (job.times) { const t = n ? job.times[n - 1] : 0; $('clock').textContent = `${hours(t)} of ${hours(job.seconds)}`; $('when').value = Math.round((t / job.seconds) * 1000); }
}
function nozzle(m) {
  const [x, y] = spot(m.x - 110, m.y - 110, m.z), k = Math.max(1, eye.zoom * 0.42);
  pen.save(); pen.translate(x, y); pen.scale(k, k); pen.lineJoin = 'round';
  const part = (d, fill) => { const p = new Path2D(d); pen.fillStyle = fill; pen.fill(p); pen.strokeStyle = '#231a4c'; pen.lineWidth = 1.2; pen.stroke(p); };
  pen.beginPath(); pen.moveTo(0, -34); pen.lineTo(0, -600); pen.strokeStyle = '#ff2e88'; pen.lineWidth = 3.4; pen.stroke();
  part('M-1.600 0h3.200l4.600-8h-12.400Z', '#e6b84c'); part('M-7-14h14v6h-14Z', '#e6b84c'); part('M-13-26h28v12h-28Z', '#aab0cf');
  for (let i = 0; i < 4; i++) part(`M-10${-31 - i * 6}h20v3.500h-20Z`, '#e4e6f7');
  pen.restore();
}
function restart() { look(); if (!job) return; stops = []; drawn = 0; bed(); show(shown); }

let grab = null, due = 0;
view.addEventListener('pointerdown', (e) => { grab = [e.clientX, e.clientY, turn, tip]; view.setPointerCapture(e.pointerId); });
view.addEventListener('pointermove', (e) => { if (!grab || !job?.times) return; turn = grab[2] + (e.clientX - grab[0]) / 200; tip = Math.max(0.3, Math.min(1.5, grab[3] + (e.clientY - grab[1]) / 260)); if (!due) due = requestAnimationFrame(() => { due = 0; restart(); }); });
for (const end of ['pointerup', 'pointercancel']) view.addEventListener(end, () => { grab = null; });

// ---- working it out ----
const breath = () => new Promise((go) => setTimeout(go));
async function work() {
  const me = ++run, o = { height: +$('height').value, fill: +$('fill').value / 100, walls: +$('walls').value, prop: $('prop').checked, name };
  playing = 0; $('play').textContent = 'Print it';
  for (const id of ['play', 'when', 'save', 'layer']) $(id).disabled = true;
  $('clock').textContent = '';
  let s;
  try { s = slicer(tri, o); } catch (e) { $('note').textContent = e.message; return; }
  let last = performance.now();
  const pause = async () => { if (performance.now() - last > 30) { await breath(); last = performance.now(); } return me === run; };
  for (let k = 0; k < s.count; k++) { if (!(await pause())) return; s.prepare(k); if (k % 8 === 0) $('note').textContent = `Cutting it into ${s.count} layers`; }
  job = { ...s, layers: [], moves: [] }; stops = []; drawn = 0; look(); bed();
  for (let k = 0; k < s.count; k++) {
    if (!(await pause())) return;
    job.layers.push(s.layer(k));
    if (k % 6 === 5 || k === s.count - 1) { $('note').textContent = `Drawing layer ${k + 1} of ${s.count}`; job.moves = moves(job.layers, s.bounds, s.options); shown = job.moves.length; show(shown); }
  }
  job.times = clock(job.moves); job.seconds = job.times.at(-1); job.grams = grams(job.moves, job.options);
  stops = []; drawn = 0; bed(); show(job.moves.length);
  for (const id of ['play', 'when', 'save', 'layer']) $(id).disabled = false;
  told();
}
function told() {
  let long = 0, at = null;
  const spent = {};
  job.moves.forEach((m, i) => {
    const t = job.times[i] - (i ? job.times[i - 1] : 0), kind = KINDS[m.kind] ? m.kind : 'going';
    spent[kind] = (spent[kind] ?? 0) + t;
    if (m.x !== undefined) { if (m.push > 0) long += Math.hypot(m.x - at.x, m.y - at.y); at = m; }
  });
  const far = long / 1000;
  $('facts').innerHTML = `<div><b>${hours(job.seconds)}</b>to print</div><div><b>${Math.round(far)} metres</b>of line</div><div><b>${Math.round(job.grams)} grams</b>of plastic</div>`;
  const { lo, hi } = job.bounds, size = [0, 1, 2].map((k) => Math.round(hi[k] - lo[k]));
  const tooBig = size[0] > 200 || size[1] > 200 || size[2] > 250;
  $('note').textContent = tooBig ? `${name} is ${size.join(' × ')} mm, too big for an ordinary printer.` : `${name}, ${size.join(' × ')} mm. Drag it to turn it.`;
  view.setAttribute('aria-label', `${name} drawn as ${job.count} layers of plastic line. ${hours(job.seconds)}, ${Math.round(far)} metres, ${Math.round(job.grams)} grams.`);
  const all = Object.entries({ ...Object.fromEntries(Object.keys(KINDS).map((k) => [k, spent[k] ?? 0])), going: spent.going }).filter(([, t]) => t / job.seconds > 0.0005), most = Math.max(...all.map(([, t]) => t));
  $('key').innerHTML = all.map(([k, t]) => { const [text, c] = KINDS[k] ?? ['Getting from one line to the next', '#231a4c']; return `<li><i style="background:${c}"></i><span>${text}</span><b>${t < 30 ? 'seconds' : hours(t)}</b><div class="bar"><span style="width:${(t / most) * 100}%;background:${c}"></span></div></li>`; }).join('');
  $('layer').max = job.count; $('layer').value = Math.min(job.count, Math.max(1, Math.round(job.count * 0.42)));
  inside();
}

// ---- inside ----
function inside() {
  if (!job?.times) return;
  const c = $('inside'), p = c.getContext('2d'), r = c.getBoundingClientRect(), k = +$('layer').value - 1;
  c.width = Math.round(r.width * dpr); c.height = Math.round(r.height * dpr); p.setTransform(dpr, 0, 0, dpr, 0, 0);
  const { lo, hi } = job.bounds, zoom = Math.min(r.width / (hi[0] - lo[0] + 4), r.height / (hi[1] - lo[1] + 4)), at = ([x, y]) => [r.width / 2 + (x - (lo[0] + hi[0]) / 2) * zoom, r.height / 2 - (y - (lo[1] + hi[1]) / 2) * zoom];
  p.lineCap = p.lineJoin = 'round'; p.lineWidth = Math.max(1, job.options.width * zoom * 0.85);
  for (const l of job.layers[k]) { p.beginPath(); p.strokeStyle = KINDS[l.kind][1]; l.points.forEach((q, i) => p[i ? 'lineTo' : 'moveTo'](...at(q))); p.stroke(); }
  $('layero').textContent = `${k + 1} of ${job.count}, ${((k + 1) * job.options.height).toFixed(1)} mm up`;
  c.setAttribute('aria-label', `Layer ${k + 1} seen from above: ${job.layers[k].length} lines.`);
}
$('layer').addEventListener('input', inside);

// ---- thick or thin ----
function thick(h) {
  const row = AGAINST.find((r) => r.height === h && r.fill === 0.2), R = 5.2, zoom = 48, out = [], n = Math.round(R / h);
  for (let i = 0; i < n; i++) { const z = (i + 0.5) * h, half = Math.sqrt(Math.max(0, R * R - z * z)); out.push(`<rect x="${(320 - half * zoom).toFixed(1)}" y="${(330 - (i + 1) * h * zoom).toFixed(1)}" width="${(half * 2 * zoom).toFixed(1)}" height="${(h * zoom).toFixed(1)}" rx="${((h * zoom) / 2).toFixed(1)}" fill="hsl(${(334 + (76 * i) / n).toFixed(0)} 100% 56%)"/>`); }
  $('steps').innerHTML = `${out.join('')}<path d="M${320 - R * zoom} 330A${R * zoom} ${R * zoom} 0 0 1 ${320 + R * zoom} 330" fill="none" stroke="#231a4c" stroke-width="2.5" stroke-dasharray="6 6"/><path d="M20 332H620" stroke="#231a4c" stroke-width="4"/><text x="320" y="362" text-anchor="middle">A 10 mm dome from the side. The dashes are the shape you wanted.</text>`;
  $('steps').setAttribute('aria-label', `A dome made of ${n} layers, each ${h} mm thick.`);
  $('pick').innerHTML = AGAINST.filter((r) => r.fill === 0.2).map((r) => `<button data-h="${r.height}" aria-pressed="${r.height === h}">${r.height} mm</button>`).join('');
  const thin = AGAINST.find((r) => r.height === 0.1).ours.seconds;
  $('thick').innerHTML = `The test part takes <b>${hours(row.ours.seconds)}</b> like this${h === 0.1 ? '. Curves come out smooth, and you wait for it.' : `, ${Math.round((1 - row.ours.seconds / thin) * 100)}% less than at 0.1 mm.`} ${h >= 0.25 ? 'You can see the steps, and feel them.' : h === 0.2 ? 'It’s what most people pick. You can see the steps if you look.' : ''}<br><br>Three times as thick isn’t three times as fast. The solid top and bottom are always four layers, so thicker ones use more plastic, and the outside goes slowly either way.`;
}
$('pick').addEventListener('click', (e) => { if (e.target.dataset.h) thick(+e.target.dataset.h); });

// ---- buttons ----
function said() { $('heighto').textContent = `${+$('height').value} mm`; $('fillo').textContent = +$('fill').value ? `${$('fill').value}%` : 'Hollow'; $('wallso').textContent = $('walls').value; }
for (const id of ['height', 'fill', 'walls']) { $(id).addEventListener('input', said); $(id).addEventListener('change', work); }
$('prop').addEventListener('change', work);
$('show').addEventListener('change', restart);
$('when').addEventListener('input', () => {
  playing = 0; $('play').textContent = 'Print it';
  const t = (+$('when').value / 1000) * job.seconds;
  let a = 0, b = job.moves.length;
  while (a < b) { const m = (a + b) >> 1; if (job.times[m] < t) a = m + 1; else b = m; }
  show(+$('when').value === 1000 ? job.moves.length : a);
});
$('play').addEventListener('click', () => {
  if (playing) { playing = 0; $('play').textContent = 'Carry on'; return; }
  let n = shown >= job.moves.length ? 0 : shown, last = performance.now();
  const me = ++playing + Math.random(), pace = job.seconds / 45;
  playing = me; $('play').textContent = 'Stop';
  let t = n ? job.times[n - 1] : 0;
  if (!n) { stops = []; drawn = 0; bed(); }
  const step = (now) => {
    if (playing !== me) return;
    // Slowly at first, so you can see it draw, then quicker.
    t += Math.min(0.1, (now - last) / 1000) * pace * Math.min(1.35, 0.012 + (t / job.seconds) * 14); last = now;
    while (n < job.moves.length && job.times[n] <= t) n++;
    show(n);
    if (n < job.moves.length) requestAnimationFrame(step); else { playing = 0; $('play').textContent = 'Print it'; }
  };
  requestAnimationFrame(step);
});
$('file').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    if (file.size > 60e6) throw new Error('That file’s over 60 MB. Try a simpler one.');
    const next = readStl(await file.arrayBuffer()), { lo, hi } = bounds(next);
    if (Math.max(...hi.map((v, k) => v - lo[k])) > 400) throw new Error('That’s over 400 mm across. Is it in millimetres?');
    tri = next; broad = girth(tri); name = file.name.replace(/\.stl$/i, '').slice(0, 60); work();
  } catch (err) { $('note').textContent = err.message; }
});
$('save').addEventListener('click', () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([gcode(job.moves, job.options)], { type: 'text/plain' })); a.download = `${name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'part'}.gcode`; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
});
let wide = 0;
new ResizeObserver(() => { const r = view.getBoundingClientRect(); if (Math.abs(r.width - wide) > 1) { wide = r.width; restart(); inside(); } }).observe(view);
{
  const off = (f) => AGAINST.map((r) => Math.abs(f(r) - 1) * 100), most = (a) => Math.ceil(Math.max(...a));
  $('versus').textContent = `PrusaSlicer, which lots of people print with, was given the same part and the same settings, ${AGAINST.length} different ways. The times came out within ${most(off((r) => r.ours.seconds / r.prusa.seconds))}% of each other and the weights within ${most(off((r) => r.ours.grams / r.prusa.grams))}%. Ours is usually a bit lighter, because it doesn’t lay bridges on thicker or fill every small gap.`;
}
said(); thick(0.2); work();
