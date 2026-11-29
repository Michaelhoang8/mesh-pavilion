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
    ? "Withheld"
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
    "3D rendering is unavailable: " +
      error.message +
      ". Native analysis and the section drawing remain available.",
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
  $("compute").textContent = loading ? "Computing…" : "Compute section";
}
async function api(path, options = {}) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw Error(body.error || "Request failed");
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
      throw Error("Enter valid finite plane coordinates.");
  }
  const p = parameters();
  if (
    !p.normal.every(Number.isFinite) ||
    Math.hypot(...p.normal) < 1e-12 ||
    !Number.isFinite(p.offset)
  )
    throw Error("Use a nonzero normal and finite offset.");
  return p;
}
function changed() {
  dirty = true;
  $("pending").textContent = "Not computed";
  $("compute-note").textContent =
    "Controls changed. Drawing shows the last accepted result.";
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
        `<option value="${escape(x.id)}">${escape(x.metadata.title)}${x.metadata.kind.includes("fixture") ? " · test fixture" : ""}</option>`,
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
    $("exports").innerHTML = "<span>Compute a section first.</span>";
    $("section-svg").innerHTML = "";
    $("section-metrics").innerHTML = "";
    $("audit-summary").innerHTML = "";
    $("section-warning").textContent = "";
    $("report-id").textContent = "";
    $("section-caption").textContent = "Waiting for native result";
    $("face-inspector").hidden = true;
    $("model-title").textContent = model.metadata.title;
    $("kind").textContent = model.metadata.kind.toUpperCase();
    $("model-meta").textContent =
      `${format(model.triangles, 0)} triangles · ${format(model.vertices, 0)} exact vertices`;
    document
      .querySelectorAll(".unit-label")
      .forEach((x) => (x.textContent = model.metadata.units));
    $("mesh-count").textContent =
      `${format(model.triangles, 0)} triangles · ${model.metadata.units}`;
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
    $("pending").textContent = "Computed";
    $("compute-note").textContent =
      `Native result · ${format(next.observed_native_ms, 1)} ms including process startup`;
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
    ["Boundary edges", a.boundary_edges.length],
    ["Nonmanifold edges", a.nonmanifold_edges.length],
    ["Winding conflicts", a.winding_edges.length],
    ["Degenerate faces", a.degenerate_faces.length],
  ];
  $("audit-summary").innerHTML = rows
    .map(
      ([name, value]) =>
        `<div><dt>${name}</dt><dd class="${value ? "bad" : ""}">${format(value, 0)}</dd></div>`,
    )
    .join("");
  $("repair").textContent = corrected
    ? "Revert winding correction"
    : "Apply winding correction";
  $("repair-note").textContent = corrected
    ? `${report.result.applied_flips.length} face windings changed; no coordinates changed.`
    : report.result.audit.flip_faces.length
      ? `${report.result.audit.flip_faces.length} proposed flips. Source file remains unchanged.`
      : "Source file remains unchanged.";
  $("section-caption").textContent =
    `n [${s.normal.map((x) => format(x, 3)).join(", ")}] · d ${format(s.offset, 4)} ${unit}`;
  $("section-metrics").innerHTML = [
    ["Closed contours", format(s.loops.length, 0)],
    ["Total length", `${format(s.length)} ${unit}`],
    [
      "Even–odd area",
      s.even_odd_area == null
        ? "Withheld"
        : `${format(s.even_odd_area)} ${unit}²`,
    ],
  ]
    .map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");
  const issues = [];
  if (s.coplanar_faces.length)
    issues.push(`${s.coplanar_faces.length} coplanar faces`);
  if (s.tangent_faces.length)
    issues.push(`${s.tangent_faces.length} tangent contacts`);
  if (s.open_nodes.length) issues.push(`${s.open_nodes.length} open endpoints`);
  if (s.branch_nodes.length)
    issues.push(`${s.branch_nodes.length} branch nodes`);
  if (s.zero_length_segments.length)
    issues.push(
      `${s.zero_length_segments.length} segments no longer than epsilon`,
    );
  if (s.intersections)
    issues.push(`${s.intersections} intersecting segment pairs`);
  if (s.intersection_check_capped)
    issues.push("intersection check budget reached");
  if (s.nesting_check_capped) issues.push("contour nesting budget reached");
  $("section-warning").textContent = issues.length
    ? issues.join("; ") + ". Filled area withheld."
    : "Closed contours; even–odd fill. Not a solid-validity or manufacturing check.";
  $("report-id").textContent = "Report " + report.report_sha256.slice(0, 20);
  drawSection(s);
  $("exports").innerHTML =
    '<span class="secondary">Last computed result</span>' +
    [
      ["json", "Study JSON"],
      ["csv", "Section endpoints CSV"],
      ["svg", "Section SVG"],
      ["obj", "Effective mesh OBJ"],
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
      '<text x="50" y="50" fill="#aaa6b7" text-anchor="middle" font-size="5">No intersection</text>';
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
          `<path class="segment-hit" d="${path(seg)}" data-segment="${i}"><title>Segment ${i}; source faces ${seg.source_faces.join(", ")}</title></path>`,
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
    `<h2>Face ${index}</h2><p><strong>${flipped ? "Corrected winding" : "Source winding"}</strong> · ${segments} attributed section segment${segments === 1 ? "" : "s"}</p><p>Source vertex indices</p><code>[${face.join(", ")}]</code><p>Source coordinates (${escape(model.metadata.units)})</p>${face.map((i) => `<code>${i}: [${model.mesh.vertices[i].map(exact).join(", ")}]</code>`).join("")}<p class="secondary">Zero-based face order matches the imported triangle order. The original source bytes remain unchanged.</p>`;
  $("face-inspector").hidden = false;
}
function sourceDialog() {
  const m = model.metadata;
  $("source-details").innerHTML =
    `<p class="eyebrow">${escape(m.kind)}</p><h3>${escape(m.title)}</h3><dl><dt>Raw source SHA-256</dt><dd><code>${escape(m.source_sha256)}</code></dd><dt>Indexed mesh SHA-256</dt><dd><code>${escape(model.mesh_sha256)}</code></dd><dt>Units</dt><dd>${escape(m.units)}${m.kind === "publisher" ? "; design paper Figure 7. STL itself has no units." : "; inherited source or explicit import declaration."}</dd><dt>Triangles</dt><dd>${format(model.triangles, 0)}</dd><dt>Exact vertices</dt><dd>${format(model.vertices, 0)}</dd></dl><p>${escape(m.interpretation.projection)}</p>${m.mutation ? `<p class="note">Authored fault fixture: ${escape(m.mutation)}. This is not a publisher defect.</p>` : ""}<p>${escape(m.licence)}</p>${m.source_url ? '<div class="links"><a href="' + escape(m.source_url) + '" target="_blank" rel="noreferrer">NIST source page</a><a href="/source/drawing.pdf" target="_blank">Engineering drawing</a><a href="/source/artifact.stl" download>Original STL</a><a href="/source/manifest.json" target="_blank">Acquisition manifest</a></div>' : ""}<p class="secondary">Native calculations inspect a tessellated model. They do not measure a manufactured part, infer printing accuracy, or certify a solid.</p>`;
  $("source-dialog").showModal();
}
function auditDialog() {
  if (!report) return;
  const a = report.result.effective_audit;
  $("audit-details").innerHTML =
    `<p>Exact indexed topology · ${report.parameters.repair ? "winding correction applied" : "source winding"}</p><dl><dt>Surface area</dt><dd>${format(a.area, 6)} ${escape(model.metadata.units)}²</dd><dt>Unused vertices</dt><dd>${a.unused_vertices}</dd><dt>Duplicate faces</dt><dd>${a.duplicate_faces.length}</dd><dt>Nonmanifold vertices</dt><dd>${a.nonmanifold_vertices.length}</dd></dl><h3>Connected surface components</h3><table><thead><tr><th>Faces</th><th>Euler</th><th>Closed</th><th>Signed volume</th></tr></thead><tbody>${a.components.map((c) => `<tr><td>${c.faces}</td><td>${c.euler}</td><td>${c.closed ? "Yes" : "No"}</td><td>${c.signed_volume == null ? "Withheld" : format(c.signed_volume, 6)}</td></tr>`).join("")}</tbody></table><p class="secondary">Volume is an algebraic diagnostic, withheld for open, inconsistent or nonmanifold components. No global triangle self-intersection test is performed.</p><h3>Inspect a diagnosed face</h3>${
      [
        ...new Set([
          ...a.duplicate_faces,
          ...a.degenerate_faces,
          ...report.result.audit.flip_faces,
        ]),
      ]
        .slice(0, 24)
        .map((i) => `<button data-highlight="${i}">Face ${i}</button>`)
        .join("") ||
      '<p class="secondary">No flagged faces in these categories.</p>'
    }<h3>Winding correction</h3><p>Minimum flips per edge-connected orientable manifold component. Ties retain the seed face. This does not choose an outward direction, fill holes or weld vertices.</p><p class="secondary">Source identity ${model.mesh_sha256}</p>`;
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
    showError("Enter an existing integer face index.");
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
      throw Error(
        "Binary STL is limited to 20,000 triangles / 1,000,084 bytes.",
      );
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
    $("pending").textContent = "Unavailable";
    $("compute-note").textContent =
      "Initialization failed. Check the native build and reload.";
  }
}
start();
