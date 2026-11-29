# Numerical contract

The native C++17 executable computes indexed-surface diagnostics and planar sections. The browser renders those results; it does not substitute its own numerical answer.

## Input and coordinate identity

The new workbench accepts **binary STL only**, with an exact `84 + 50 × triangles` byte length, 1–20,000 triangles and coordinates of magnitude at most 100,000. Finite vertex coordinates are required. STL has no vertex indices or reliable unit field. The importer creates an index by exact numeric equality of the decoded float32 coordinate triples; signed zero is normalized. It never welds points by a distance tolerance. Coincident triangles from separate intended surfaces can therefore meet in this index; the resulting nonmanifold diagnostics are not an inference about the manufacturer's intended solid.

Stored facet normals, the 80-byte header and colour/attribute words are retained in the original bytes but do not define geometry. Their ignored counts are reported. Users explicitly declare millimetres or unspecified model units. No automatic scaling occurs. NIST's millimetres come from the design paper's Figure 7 caption, not an inferred STL header.

The CLI additionally bounds indexed input at 60,000 vertices, 20,000 triangular faces and 8 MB of JSON. It rejects duplicate keys, trailing JSON, booleans used as numbers, nonfinite values and out-of-range indices. Repeated vertex indices and zero-area faces are accepted as diagnosable defects rather than silently removed.

## Surface audit and correction

An undirected edge stores all incident directed uses. One use means boundary; more than two means nonmanifold. A vertex link must be one cycle for an interior point or one path for a boundary point. Disconnected or branching links are independently diagnosed, including a pinched vertex that an edge-only check misses.

Face-adjacency parity constraints determine orientability. A consistent component has two complementary winding assignments; the algorithm chooses the one requiring fewer changes, retaining the seed assignment on a tie. Correction is unavailable for duplicate or degenerate faces, nonmanifold edges/vertices, or contradictory orientation constraints. It **only swaps face indices**; coordinates, triangle order and original source bytes remain unchanged. Open orientable surfaces may be corrected, but their holes remain open. There is no outward-orientation guarantee.

Area is the sum of triangle cross-product magnitudes. Signed tetrahedral volume uses a component-local reference origin to reduce cancellation; it is reported only for closed, consistently wound, nondegenerate manifold components. It remains an algebraic diagnostic. No global 3D triangle self-intersection test, B-rep validation or manufacturing conformity test is implemented.

## Plane definition and attributed section

The plane is `normalize(normal) · point = offset`. Offset is in the model's declared units and is **not scaled by the input normal's length**. Each normal component lies in `[-1, 1]`; normal length must be at least `1e-12`. Offset magnitude is at most 200,000. The absolute classification epsilon is between `1e-10` and `1e-3` model units.

Distances greater than epsilon and less than negative epsilon define the two sides. A vertex within epsilon is projected onto the plane. Crossing edges use linear interpolation, computed once per canonical indexed edge. Endpoint identities are `v:<vertex>` or `e:<low>:<high>`; nearby points with different topology are not merged. Every segment retains its original zero-based source face IDs. Plane basis vectors are orthonormal, deterministic and recorded, so 2D coordinates and exports can be reconstructed.

Entirely coplanar triangles are reported rather than filled. A lone plane contact is a tangent diagnostic. Segments along a shared plane edge are deduplicated with all contributing faces retained. Graph degree identifies open ends and branch points; only degree-two connected components become closed contours.

## Filled-area eligibility

The reported **even–odd section area** describes the selected plane, not a certified physical solid. All of these conditions must hold:

- No coplanar faces or tangent contacts.
- No open or branched contours and no segment of length at most epsilon.
- No crossing, touching or overlapping nonadjacent segments; adjacent backtracking overlaps are also rejected.
- The sweep's two-million candidate-pair budget and the nesting pass's conservative two-million point/edge-work budget are not exceeded.

Segment intersection comparisons use a length-scaled epsilon. Budget exhaustion withholds the area; it does not claim there are no intersections. Empty, unambiguous sections have area zero.

Closed contour areas use shoelace products **after subtracting a contour-local anchor**. Merely accumulating global products in long double was insufficient for a 1e-6-wide square translated to 10,000; the retained regression uses the actual representable side length. Nesting depth selects alternating add/subtract contributions, so holes are subtracted regardless of winding. Per-contour absolute shoelace areas remain diagnostics when fill is withheld, and nesting depth is then null.

This is a floating-point, tolerance-aware implementation, not an exact-predicate geometry library. Inputs close to a classification threshold can change category with small perturbations. Float32 STL precision is already lost before the double-precision kernel runs. Tiny features should be analysed in sensible model coordinates and units; changing epsilon changes the declared classification policy.

## Independent checks

[verify_reference.py](../scripts/verify_reference.py) imports no application code. It decodes the original STL, reconstructs edge counts, calculates triangle areas and origin-based determinant volumes, reconstructs attributed intersections with a separate weighted-endpoint expression, and integrates even–odd area by vertical strips. The area oracle does not use the native contour traversal, nesting tree or shoelace formula.

The source suite includes ordinary horizontal, oblique and vertical cuts, exact coplanar cuts, reversed windings, a removed base and a duplicate triangle. Analytic tests separately cover a cube, a triangular oblique cut, nested shells, open contours, tangent contacts, touching contours, scaling/translation and tiny translated geometry. Controlled defects and delayed processes are authored tests; they are never presented as observed NIST manufacturing defects.
