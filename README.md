# Mesh Pavilion

A native C++ mesh inspection workbench using NIST's public-domain additive-manufacturing test artifact. Inspect topology, cut attributed planar sections, correct face winding and export reproducible geometry.

![NIST model and its computed section](docs/screenshots/overview.jpg)

The 3D model is the primary workspace. Cutting-plane controls sit beside it; the section drawing, source-face inspector and provenance are available in context. The dark interface uses locally bundled Outfit and Red Hat Mono. The original OBJ/JSON topology tool remains at `/legacy/`, with its engine and tests preserved.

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

## Source and job grounding

[NIST's source page](https://www.nist.gov/el/intelligent-systems-division-73500/production-systems-group/nist-additive-manufacturing-test) explicitly places its files in the public domain. Millimetres are established by the design paper's Figure 7 caption. The three damaged variants are labelled authored test fixtures. [Exact provenance and licences](docs/PROVENANCE.md) include the original archive/model hashes and font/dependency terms.

The rebuild is grounded in Metafold's **Intermediate Software Developer — Geometry & Engineering Applications** role, verified on its [official Canadian careers page](https://www.metafold3d.com/careers) on 29 November 2026. It calls for compiled numerical geometry, coordinate transforms, real-data edge cases, debugging and tests. This is an intermediate stretch reference; the employer page displays no original posting date. [Job record](docs/job-source.json).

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

Read the [numerical contract](docs/NUMERICAL_CONTRACT.md), [architecture](docs/ARCHITECTURE.md), [runbook](docs/RUNBOOK.md), [validation notes](docs/VALIDATION.md), [interview guide](docs/INTERVIEW.md) and [archived original documentation](docs/LEGACY.md).
