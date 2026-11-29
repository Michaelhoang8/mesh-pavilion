# Validation evidence

## Executed locally

[local-checks.json](../evidence/local-checks.json) records commands, exit codes, transcript hashes, compiler/build identity and normalized source hashes. The current check set is 21 Python tests and 9 original Node tests, plus frontend build/syntax, thirteen native case executions and independent reconciliation. The original 4,096 cube-winding assignment test remains in the Node suite.

The independent native review ran the earlier twenty-test set and five additional tiny translated-cube probes. The subsequent source-download snapshot test raises the total to twenty-one; it does not change geometry. The ownership review is explicitly source-read-only. Neither record claims browser execution.

The retained native cases cover six horizontal offsets including exact face planes, two oblique cuts, a vertical cut, the reversed-winding fixture before/after correction, an open-base fixture and a duplicate triangle. Their [reference report](../evidence/independent-reconciliation.json) independently reconstructs all source-face/segment relationships and numerical results. [native-cases.json](../evidence/native-cases.json) contains the actual executable outputs, not prewritten expected answers.

## Failure coverage

- Analytic cube, oblique triangle, nested shells, nonmanifold duplication, open contour, tangent/coplanar cuts, touching/overlapping contours and tiny translated dimensions.
- Thirty-two seeded winding assignments choose the minimum number of flips without moving coordinates. The original engine separately retains its exhaustive 4,096 assignments.
- Strict JSON, finite numeric bounds, STL byte/count mismatches, unsupported ASCII STL, wrong units, foreign Origin/Host and unserved private paths.
- A real delayed Python child exercises the worker deadline, kill/reap and slot recovery. This is an authored lifecycle fixture, not a measured slow C++ workload.
- Actual temporary HTTP requests exercise body-drip deadline 408, native-budget error 503, next-request recovery, legacy redirects/worker/HEAD, and attachment exports.
- Source downloads use the exact accepted byte snapshot; the regression forbids any new file read after startup.
- Oracle mutations change source binding, kernel identity, area, endpoint coordinates and face attribution while recomputing report hashes. Independent reconciliation still rejects them.

## Resolved review findings

1. **Translated tiny-section cancellation:** global UV shoelace products could erase a 1e-12-scale area. Local-anchor products now preserve the represented shape; independent probes cover sizes from 1e-8 to 1e-4 and translations up to 99,999.
2. **Execution timeout response:** the subprocess timeout exception originally escaped the HTTP handler's recognized classes. It now kills/reaps its owned child and becomes a structured 503; request-body timeout remains 408.
3. **Default epsilon selector:** JavaScript's `1e-7` string did not match the original decimal option value, leaving epsilon zero on initial boot. The option now has the canonical value and hosted browser testing explicitly checks the initial native result.
4. **Source download reread:** computations used verified memory while downloads reread disk. Both now use one accepted byte snapshot, avoiding a replacement race without changing model coordinates.

## Evidence boundaries

The source model is genuine public-domain design geometry. Fault meshes, analytic shapes, malformed requests and delayed children are controlled tests. Local subprocess milliseconds are observations including startup and JSON processing; no speedup, cloud throughput or SLA is claimed. The numerical oracle checks the frozen NIST source and declared derivatives, not every possible imported mesh.

Actual browser captures and downloads are recorded separately under `docs/screenshots/` and `evidence/`. The CI workflow runs real Chromium on Ubuntu 24.04, but its passing status must be established by the hosted run rather than inferred from source inspection or a locally passing build.
