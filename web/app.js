import "./style.css";
import { MeshScene } from "./scene.js";

const $ = (id) => document.getElementById(id);
const escape = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const format = (n, digits = 2) =>
  n == null
    ? "Can’t say"
    : Number(n).toLocaleString("en-CA", { maximumFractionDigits: digits });
const exact = (n) => String(n);
let catalog = [],
  model = null,
  report = null,
  epoch = 0,
  request = null,
  dirty = false,
  corrected = false,
  busy = true;
let scene;
try {
  scene = new MeshScene($("mesh-canvas"), inspectFace);
} catch (error) {
  showError(
    "The 3D view won’t start here (" +
      error.message +
      "). You can still cut it and see the shape below.",
  );
}

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
}
function activate(loading) {
  busy = loading;
  document.querySelector("main").setAttribute("aria-busy", String(loading));
  for (const node of document.querySelectorAll(
    ".controls input:not(#file),.controls select,.controls button,#source-button,#inspect-face,#face-number",
  ))
    node.disabled = loading || !model;
  $("model").disabled = loading;
  $("import-button").disabled = loading;
  if (!loading && report)
    $("repair").disabled =
      !report.result.audit.repairable ||
      (!corrected && !report.result.audit.flip_faces.length);
  $("compute").textContent = loading ? "Cutting" : "Cut it";
}
async function api(path, options = {}) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw Error(body.error || "That didn’t work. Try again.");
  return body;
}
function parameters() {
  return {
    normal: [$("nx"), $("ny"), $("nz")].map((x) => Number(x.value)),
    offset: Number($("offset").value),
    epsilon: Number($("epsilon").value),
    repair: corrected,
  };
}
function validateControls() {
  for (const id of ["nx", "ny", "nz", "offset"]) {
    if (!$(id).value.trim() || !$(id).checkValidity())
      throw Error(
        "Those numbers don’t work. Try something between -1 and 1 for the angle.",
      );
  }
  const p = parameters();
  if (
    !p.normal.every(Number.isFinite) ||
    Math.hypot(...p.normal) < 1e-12 ||
    !Number.isFinite(p.offset)
  )
    throw Error("At least one of X, Y and Z has to be more than nothing.");
  return p;
}
function changed() {
  dirty = true;
  $("pending").textContent = "Not cut yet.";
  $("compute-note").textContent = "You’re still looking at the last one.";
  updateRange();
}
function updateRange() {
  if (!model) return;
  const normal = parameters().normal,
    len = Math.hypot(...normal);
  if (!len) return;
  let lo = Infinity,
    hi = -Infinity;
  for (const p of model.mesh.vertices) {
    const d = p.reduce((s, x, k) => s + (x * normal[k]) / len, 0);
    lo = Math.min(lo, d);
    hi = Math.max(hi, d);
  }
  $("offset-range").min = lo;
  $("offset-range").max = hi;
  $("offset-range").step = Math.max((hi - lo) / 500, 1e-6);
  $("offset-range").value = $("offset").value;
  $("range-min").textContent = format(lo, 3);
  $("range-max").textContent = format(hi, 3);
}
function chooseNormal(values, midpoint = false) {
  ["nx", "ny", "nz"].forEach((id, i) => ($(id).value = values[i]));
  updateRange();
  if (midpoint)
    $("offset").value =
      (Number($("offset-range").min) + Number($("offset-range").max)) / 2;
  updateRange();
  changed();
}
function refreshCatalog() {
  const select = $("model");
  select.innerHTML = catalog
    .map(
      (x) =>
        `<option value="${escape(x.id)}">${escape(x.metadata.title)}${x.metadata.kind === "broken on purpose" ? ", broken on purpose" : ""}</option>`,
    )
    .join("");
  if (model) select.value = model.id;
}
async function selectModel(id, restore) {
  const token = ++epoch;
  request?.abort();
  request = new AbortController();
  activate(true);
  showError("");
  try {
    const next = await api("/api/models/" + encodeURIComponent(id), {
      signal: request.signal,
    });
    if (token !== epoch) return;
    model = next;
    report = null;
    corrected = false;
    scene?.disposeGroup();
    scene?.render();
    $("exports").innerHTML = "";
    $("section-svg").innerHTML = "";
    $("section-metrics").innerHTML = "";
    $("audit-summary").innerHTML = "";
    $("section-warning").textContent = "";
    $("section-caption").textContent = "";
    $("face-inspector").hidden = true;
    $("model-title").textContent = model.metadata.title;
    $("model-meta").textContent =
      `is made of ${format(model.triangles, 0)} triangles. Drag it to turn it, and press on a face to see its numbers.`;
    document
      .querySelectorAll(".unit-label")
      .forEach((x) => (x.textContent = model.metadata.units));
    $("face-number").max = model.triangles - 1;
    refreshCatalog();
    if (restore) {
      ["nx", "ny", "nz"].forEach((x, i) => ($(x).value = restore.normal[i]));
      $("offset").value = restore.offset;
      $("epsilon").value = restore.epsilon;
      corrected = restore.repair === true;
    } else {
      ["nx", "ny", "nz"].forEach((x, i) => ($(x).value = i === 2 ? 1 : 0));
      $("offset").value = id.startsWith("import-")
        ? (model.mesh.vertices.reduce((s, p) => Math.max(s, p[2]), -Infinity) +
            model.mesh.vertices.reduce((s, p) => Math.min(s, p[2]), Infinity)) /
          2
        : 8.5;
      $("epsilon").value = 1e-7;
    }
    updateRange();
    await compute(true);
  } catch (error) {
    if (error.name !== "AbortError" && token === epoch) {
      showError(error.message);
      activate(false);
    }
  }
}
async function compute(resetCamera = false) {
  let params;
  try {
    params = validateControls();
  } catch (error) {
    showError(error.message);
    activate(false);
    return;
  }
  const token = ++epoch,
    id = model.id;
  request?.abort();
  request = new AbortController();
  activate(true);
  showError("");
  try {
    const next = await api("/api/section", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_id: id, parameters: params }),
      signal: request.signal,
    });
    if (token !== epoch || model.id !== id) return;
    report = next;
    dirty = false;
    $("pending").textContent = "Done.";
    $("compute-note").textContent =
      `Took ${format(next.observed_native_ms, 0)} ms.`;
    renderReport();
    scene?.setModel(model, report, resetCamera);
    $("face-inspector").hidden = true;
    if (!id.startsWith("import-"))
      try {
        localStorage.setItem(
          "mesh-pavilion-study-v1",
          JSON.stringify({ id, params }),
        );
      } catch {}
  } catch (error) {
    if (error.name !== "AbortError" && token === epoch)
      showError(error.message);
  } finally {
    if (token === epoch) activate(false);
  }
}
function renderReport() {
  const a = report.result.effective_audit,
    s = report.result.section,
    unit = model.metadata.units;
  const rows = [
    ["Edges with nothing next to them", a.boundary_edges.length],
    ["Edges shared by too many faces", a.nonmanifold_edges.length],
    ["Edges where one face is inside out", a.winding_edges.length],
    ["Faces with no size", a.degenerate_faces.length],
  ];
  $("audit-summary").innerHTML = rows
    .map(
      ([name, value]) =>
        `<div><dt>${name}</dt><dd class="${value ? "bad" : ""}">${format(value, 0)}</dd></div>`,
    )
    .join("");
  $("repair").textContent = corrected
    ? "Put them back how they were"
    : "Turn the faces the right way";
  $("repair-note").textContent = corrected
    ? `${report.result.applied_flips.length} faces turned round. No corners moved.`
    : report.result.audit.flip_faces.length
      ? `${report.result.audit.flip_faces.length} faces are inside out. A printer can’t tell which side is solid.`
      : "All the faces point the right way.";
  $("section-caption").textContent =
    `n [${s.normal.map((x) => format(x, 3)).join(", ")}] · d ${format(s.offset, 4)} ${unit}`;
  $("section-metrics").innerHTML = [
    ["loops", format(s.loops.length, 0)],
    ["round the edges", `${format(s.length)} ${unit}`],
    [
      "of solid",
      s.even_odd_area == null
        ? "Can’t say"
        : `${format(s.even_odd_area)} ${unit}²`,
    ],
  ]
    .map(([k, v]) => `<div><dd>${v}</dd><dt>${k}</dt></div>`)
    .join("");
  const issues = [];
  if (s.coplanar_faces.length)
    issues.push(`${s.coplanar_faces.length} faces lie flat along the cut`);
  if (s.tangent_faces.length)
    issues.push(`${s.tangent_faces.length} faces only just touch it`);
  if (s.open_nodes.length) issues.push(`${s.open_nodes.length} loose ends`);
  if (s.branch_nodes.length)
    issues.push(`${s.branch_nodes.length} places where it splits`);
  if (s.zero_length_segments.length)
    issues.push(`${s.zero_length_segments.length} lines too short to matter`);
  if (s.intersections)
    issues.push(`${s.intersections} places where it crosses itself`);
  if (s.intersection_check_capped)
    issues.push("too much to check for crossings");
  if (s.nesting_check_capped) issues.push("too many loops inside loops");
  $("section-warning").textContent = issues.length
    ? "There’s no saying how much is solid here: " + issues.join(", ") + "."
    : "Every loop closes, so it’s clear what’s solid and what’s a hole.";
  drawSection(s);
  $("exports").innerHTML =
    "<span>Save it:</span>" +
    [
      ["json", "everything (JSON)"],
      ["csv", "the points (CSV)"],
      ["svg", "the drawing (SVG)"],
      ["obj", "the model (OBJ)"],
    ]
      .map(
        ([ext, label]) =>
          `<a href="/api/reports/${report.report_sha256}.${ext}" download>${label}</a>`,
      )
      .join("");
}
function drawSection(s) {
  const svg = $("section-svg"),
    points = s.nodes.map((x) => x.uv);
  if (!points.length) {
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.innerHTML =
      '<text x="50" y="50" fill="#231a4c" text-anchor="middle" font-size="5">Missed it</text>';
    return;
  }
  const x = points.map((p) => p[0]),
    y = points.map((p) => p[1]),
    lo = [Math.min(...x), Math.min(...y)],
    hi = [Math.max(...x), Math.max(...y)],
    pad = Math.max(hi[0] - lo[0], hi[1] - lo[1], 1) * 0.055;
  svg.setAttribute(
    "viewBox",
    `${lo[0] - pad} ${-hi[1] - pad} ${hi[0] - lo[0] + 2 * pad} ${hi[1] - lo[1] + 2 * pad}`,
  );
  const path = (seg) => {
    const [a, b] = seg.nodes.map((i) => s.nodes[i].uv);
    return `M ${a[0]} ${-a[1]} L ${b[0]} ${-b[1]}`;
  };
  svg.innerHTML =
    `<path class="contour" d="${s.segments.map(path).join(" ")}"/>` +
    s.segments
      .map(
        (seg, i) =>
          `<path class="segment-hit" d="${path(seg)}" data-segment="${i}"><title>From face ${seg.source_faces.join(" and ")}</title></path>`,
      )
      .join("");
}
function inspectFace(index) {
  if (
    !model ||
    !report ||
    !Number.isInteger(index) ||
    index < 0 ||
    index >= model.triangles
  )
    return;
  $("face-number").value = index;
  scene?.selectFace(index);
  const face = model.mesh.faces[index],
    flipped = report.result.applied_flips.includes(index),
    segments = report.result.section.segments.reduce(
      (n, s) => n + Number(s.source_faces.includes(index)),
      0,
    );
  $("face-details").innerHTML =
    `<h2>Face ${index}</h2><p>${flipped ? "It was inside out, and it’s been turned round." : "It’s as it came."} ${segments ? "The cut goes through it." : "The cut misses it."}</p><p>Its corners${model.metadata.units === "mm" ? ", in millimetres" : ""}</p>${face.map((i) => `<code>${i}: ${model.mesh.vertices[i].map(exact).join(", ")}</code>`).join("")}`;
  $("face-inspector").hidden = false;
}
function sourceDialog() {
  const m = model.metadata;
  $("source-details").innerHTML =
    `<h2>${escape(m.title)}</h2>${m.source_url ? "<p>A test piece from NIST, the US measurement lab, made to find out what 3D printers can’t do. Anyone can use it.</p>" : "<p>You opened this one. It stays on your computer and goes when you close the program.</p>"}${m.mutation ? `<p><b>This copy is broken on purpose:</b> ${escape(m.mutation)}. NIST’s own is fine.</p>` : ""}<dl><dt>Sizes are in</dt><dd>${m.units === "mm" ? "millimetres" : "who knows"}</dd><dt>Triangles</dt><dd>${format(model.triangles, 0)}</dd><dt>Corners</dt><dd>${format(model.vertices, 0)}</dd><dt>File’s fingerprint</dt><dd><code>${escape(m.source_sha256)}</code></dd></dl>${m.source_url ? '<div class="links"><a href="' + escape(m.source_url) + '" target="_blank" rel="noreferrer">NIST’s page</a><a href="/source/drawing.pdf" target="_blank">The drawing</a><a href="/source/artifact.stl" download>The original file</a></div>' : ""}`;
  $("source-dialog").showModal();
}
function auditDialog() {
  if (!report) return;
  const a = report.result.effective_audit;
  const faces = [
    ...new Set([
      ...a.duplicate_faces,
      ...a.degenerate_faces,
      ...report.result.audit.flip_faces,
    ]),
  ];
  $("audit-details").innerHTML =
    `<h2>What’s wrong with it</h2><p>${report.parameters.repair ? "This is after turning the faces round." : "This is how it came."}</p><dl><dt>Skin</dt><dd>${format(a.area, 1)} ${escape(model.metadata.units)}²</dd><dt>Corners nobody uses</dt><dd>${a.unused_vertices}</dd><dt>Faces that are there twice</dt><dd>${a.duplicate_faces.length}</dd><dt>Corners where it only just touches itself</dt><dd>${a.nonmanifold_vertices.length}</dd></dl><h3>Separate pieces</h3><table><thead><tr><th>Faces</th><th>Any gaps?</th><th>How much is inside</th></tr></thead><tbody>${a.components.map((c) => `<tr><td>${format(c.faces, 0)}</td><td>${c.closed ? "No" : "Yes"}</td><td>${c.signed_volume == null ? "Can’t say" : `${format(c.signed_volume, 0)} ${escape(model.metadata.units)}³`}</td></tr>`).join("")}</tbody></table>${
      faces.length
        ? `<h3>Have a look at one</h3>${faces
            .slice(0, 24)
            .map((i) => `<button data-highlight="${i}">Face ${i}</button>`)
            .join(" ")}`
        : ""
    }<p>Turning faces round makes neighbours agree, changing as few as it can. It doesn’t fill gaps or move corners.</p>`;
  $("audit-dialog").showModal();
}

$("model").addEventListener("change", () => selectModel($("model").value));
$("compute").addEventListener("click", () => compute());
for (const id of ["nx", "ny", "nz", "offset", "epsilon"])
  $(id).addEventListener("input", changed);
$("offset-range").addEventListener("input", () => {
  $("offset").value = $("offset-range").value;
  changed();
});
document.querySelectorAll("[data-axis]").forEach((button) =>
  button.addEventListener("click", () => {
    document
      .querySelectorAll("[data-axis]")
      .forEach((x) => x.classList.toggle("selected", x === button));
    chooseNormal(
      { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1], oblique: [0.6, 0, 0.8] }[
        button.dataset.axis
      ],
      true,
    );
  }),
);
document.querySelectorAll("[data-camera]").forEach((button) =>
  button.addEventListener("click", () => {
    scene?.view(button.dataset.camera);
    document
      .querySelectorAll("[data-camera]")
      .forEach((x) => x.classList.toggle("selected", x === button));
  }),
);
$("fit").addEventListener("click", () => scene?.view(scene.viewName || "iso"));
for (const [id, key] of [
  ["clip", "clip"],
  ["wire", "showWire"],
  ["plane", "showPlane"],
])
  $(id).addEventListener("change", () => {
    if (scene) {
      scene[key] = $(id).checked;
      scene.applyDisplay();
    }
  });
$("repair").addEventListener("click", () => {
  corrected = !corrected;
  changed();
  compute();
});
$("source-button").addEventListener("click", sourceDialog);
$("audit-button").addEventListener("click", auditDialog);
document
  .querySelectorAll("[data-close]")
  .forEach((x) =>
    x.addEventListener("click", () => $(x.dataset.close).close()),
  );
$("audit-details").addEventListener("click", (e) => {
  const target = e.target.closest("[data-highlight]");
  if (target) {
    $("audit-dialog").close();
    inspectFace(Number(target.dataset.highlight));
  }
});
$("inspect-face").addEventListener("click", () => {
  const value = Number($("face-number").value);
  if (!$("face-number").value || !$("face-number").checkValidity())
    showError(`Faces go from 0 to ${model.triangles - 1}.`);
  else inspectFace(value);
});
$("close-face").addEventListener("click", () => {
  $("face-inspector").hidden = true;
  scene?.clearSelection();
});
$("section-svg").addEventListener("click", (e) => {
  const target = e.target.closest("[data-segment]");
  if (target && report)
    inspectFace(
      report.result.section.segments[Number(target.dataset.segment)]
        .source_faces[0],
    );
});
$("import-button").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", async () => {
  const file = $("file").files[0];
  if (!file) return;
  const token = ++epoch;
  request?.abort();
  activate(true);
  showError("");
  try {
    if (file.size > 1000084)
      throw Error("That’s too big. It can take up to 20,000 triangles.");
    const result = await api("/api/import", {
      method: "POST",
      headers: {
        "Content-Type": "application/octet-stream",
        "X-Mesh-Units": $("units").value,
      },
      body: await file.arrayBuffer(),
    });
    if (token !== epoch) return;
    if (!catalog.some((x) => x.id === result.id)) catalog.push(result);
    await selectModel(result.id);
  } catch (error) {
    if (token === epoch) {
      showError(error.message);
      activate(false);
    }
  } finally {
    $("file").value = "";
  }
});

async function start() {
  try {
    const data = await api("/api/models");
    catalog = data.models;
    refreshCatalog();
    let saved;
    try {
      saved = JSON.parse(localStorage.getItem("mesh-pavilion-study-v1"));
      if (
        !catalog.some((x) => x.id === saved?.id) ||
        !Array.isArray(saved?.params?.normal) ||
        saved.params.normal.length !== 3 ||
        !saved.params.normal.every(
          (x) =>
            typeof x === "number" && Number.isFinite(x) && Math.abs(x) <= 1,
        ) ||
        Math.hypot(...saved.params.normal) < 1e-12 ||
        typeof saved.params.offset !== "number" ||
        !Number.isFinite(saved.params.offset) ||
        Math.abs(saved.params.offset) > 200000 ||
        ![1e-7, 1e-6, 1e-5].includes(saved.params.epsilon) ||
        typeof saved.params.repair !== "boolean"
      )
        saved = null;
    } catch {}
    await selectModel(saved?.id || "nist", saved?.params);
  } catch (error) {
    showError(error.message);
    $("pending").textContent = "Not working.";
    $("compute-note").textContent = "Is it built? See Run it in the README.";
  }
}
start();
