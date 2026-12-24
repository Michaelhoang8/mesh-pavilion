# Mesh Pavilion

Tools for checking 3D parts: a workbench that finds and fixes faults in a 3D model, and a gauge that decides whether a drilled part is good enough to use. Both run on real parts published by the U.S. National Institute of Standards and Technology (NIST).

![NIST model and its computed section](docs/screenshots/overview.jpg)

The workbench is written in C++. It inspects how a model is joined up, cuts it with a plane, corrects faces that point the wrong way and exports the result. The 3D model is the primary workspace. Cutting-plane controls sit beside it; the section drawing, source-face inspector and provenance are available in context. The dark interface uses locally bundled Outfit and Red Hat Mono. The original OBJ/JSON topology tool remains at `/legacy/`, with its engine and tests preserved.

## Will the gauge go in?

<p align="center"><img src="docs/screenshots/gauge.webp" alt="A gauge with one pin per hole drops into a good part, then jams on a part with one hole out of place" width="100%"></p>

No hole is ever drilled exactly where the drawing says. In a factory, a steel **gauge** settles whether it is close enough: a plate with one pin for every hole. If all the pins drop in, the part is good.

**Download the repo and open [`gauge/index.html`](gauge/index.html) in a browser.** Nothing to install. Drill a part, watch the gauge drop or jam, and see which hole is to blame.

- **Real parts, real tolerances.** Two parts published by the U.S. National Institute of Standards and Technology. The designer's tolerances (GD&T) are read straight out of their 3D files, 56 of them, and explained in plain words.
- **Gauges a shop could make.** Three gauges are designed from those tolerances, each with a [3D file and a dimensioned drawing](gauge/gauges). Every gauge is tested as a solid against a perfect part: the two must not overlap anywhere.
- **What it shows.** On the mounting plate, the same simulated drill makes 41% good parts when it aims for the smallest allowed hole, and 92% when it aims for the largest. A bigger hole leaves the pin more room, and the drawing allows it.

<p align="center"><img src="docs/screenshots/gauge-drawing.png" alt="Workshop drawing of the tray gauge with a table of pin positions and sizes" width="80%"></p>

<details>
<summary>How it works, and how it is checked</summary>

- [`step21.py`](gauge/step21.py) reads the STEP file format from scratch, and [`tolerances.py`](gauge/tolerances.py) follows each tolerance to the surfaces it controls. Kinds, values and modifiers all match the reading made by OpenCascade, a separate CAD library.
- A pin is as wide as the smallest allowed hole minus the position tolerance (the "virtual condition"). Pins are then made 5% of the tolerance larger, so an imperfect gauge rejects a good part rather than passing a bad one.
- [`verdict.py`](gauge/verdict.py) finds the best way to seat a part on loose reference pins. Its answer is compared with a linear program that solves the same problem another way, and with the page's own JavaScript.
- `python gauge/build.py` rebuilds the gauges, drawings and page data with [OpenCascade](https://pypi.org/project/cadquery-ocp/). `node gauge/bundle.mjs` packs the page. `pytest gauge/tests` runs 22 tests.

**Limits.** The two reference pins on the tray and corner gauges have to expand to fill their holes; the 3D files show them closed. The drill is simulated: each hole misses by a random amount, and holes are taken to be straight and square to the face. The gauge drawings have not been reviewed by a gauge maker.
</details>

## What works

- **Real geometry:** original NIST ZIP, STL, engineering drawing and paper retained with exact hashes. 7,392 triangles become 3,688 exact coordinate vertices. No generated geometry is presented as measured data.
- **Native audit:** indexed edge incidence, vertex-link manifold checks, duplicate/degenerate faces, orientation constraints, component area and conditional algebraic volume.
- **Attributed sections:** arbitrary plane normals, explicit epsilon, source-face references, closed/open/branched contour diagnostics and even–odd area with ambiguity withholding.
- **Bounded correction:** minimum winding flips per orientable manifold component. Coordinates and original bytes remain unchanged; no automatic hole filling or outward-normal claim.
- **Useful local workflow:** binary STL import with explicit units, fixed cameras/orbit/cutaway, source-face selection, accepted-result JSON/CSV/SVG/OBJ downloads and curated study reload/re-execution.
- **Verification:** an independent raw-STL Python oracle, analytic/adversarial geometry, exact source/build binding, actual owned-process timeout recovery and HTTP boundary tests.

At the default Z=8.5 mm plane, the original model produces 22 closed contours and 1,084 attributed segments. Its section length is approximately 702.050450 mm and even–odd area 9,320.563851 mm². These describe the tessellated design, not measurements of a printed part.

## Run

Python 3.13, Node 24.20 and a C++17 compiler are required. No paid API, account or cloud service is used.

```sh
npm ci --ignore-scripts
python scripts/build_native.py --cxx g++-13
npm run build
python serve.py --port 8914
```

For Windows, [the runbook](docs/RUNBOOK.md) includes a hash-verified LLVM-MinGW bootstrap. Open `http://127.0.0.1:8914` after the service starts. User imports and the last 24 reports live in memory; curated settings are saved locally and recomputed on reload.

```sh
python scripts/validate.py
python scripts/verify_reference.py evidence/native-cases.json --output evidence/independent-reconciliation.json
```

The retained run passes **21 Python checks and 9 original Node tests**. Thirteen native source/fault cases reconcile **10,059 attributed segments** against an independent implementation. The largest retained endpoint difference is approximately **2.84e-14 model units**. The independent area calculation integrates vertical strips rather than reusing the native contour/nesting algorithm. [Executed checks](evidence/local-checks.json), [numerical reconciliation](evidence/independent-reconciliation.json), [independent numerical review](evidence/numerical-review.json) and [request/ownership review](evidence/ownership-review.json) distinguish execution from source-only review.

Actual browser downloads also pass [original-model JSON/CSV/SVG reconciliation](evidence/browser-nist-verification.json) and [corrected-model JSON/CSV/OBJ reconciliation](evidence/browser-repaired-verification.json). The corrected OBJ preserves every source coordinate and restores the original NIST winding.

Hosted CI passed on Linux and Windows, along with a separate Chromium workflow for default boot, correction, ambiguous cuts, actual download verification, import rejection, reload, mobile width and the legacy worker. [Retained hosted results](docs/CI.md) identify the exact tested commit and preserve the original result files. The native outputs from both platforms also passed an independent local recheck.

## Source data

[NIST's source page](https://www.nist.gov/el/intelligent-systems-division-73500/production-systems-group/nist-additive-manufacturing-test) explicitly places its files in the public domain. Millimetres are established by the design paper's Figure 7 caption. The three damaged variants are labelled authored test fixtures. [Exact provenance and licences](docs/PROVENANCE.md) include the original archive/model hashes and font/dependency terms.

## Actual application views

The gallery records running workflows, not rendered mockups. Source originals and controlled defects are identified in the interface.

<details>
<summary>Open the workflow gallery</summary>

![Oblique section inspection](docs/screenshots/oblique.jpg)

![Source-face coordinates and attribution](docs/screenshots/face-inspector.jpg)

![Original source and provenance](docs/screenshots/source.jpg)

![Winding audit of the authored reversal fixture](docs/screenshots/winding-audit.jpg)

![Authored reversed-winding fixture and correction](docs/screenshots/repair.jpg)

![Coplanar cut with area withheld](docs/screenshots/coplanar.jpg)

![Mobile mesh and section view](docs/screenshots/mobile.jpg)

![Preserved original topology workflow](docs/screenshots/legacy.jpg)

</details>

## Scope

This is a bounded inspection tool, not a production CAD kernel, exact-predicate geometry library, manufacturing certification or NIST-endorsed product. It does not test global 3D triangle self-intersection, measure physical tolerances, infer print quality or authenticate remote users. STL units require an explicit source or user declaration. Floating-point classification near epsilon is sensitive to perturbations. Observed local timings include process startup and are not a claimed performance improvement.

Read the [numerical contract](docs/NUMERICAL_CONTRACT.md), [architecture](docs/ARCHITECTURE.md), [runbook](docs/RUNBOOK.md), [validation notes](docs/VALIDATION.md) and [archived original documentation](docs/LEGACY.md).
