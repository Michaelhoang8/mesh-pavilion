# Talking about Mesh Pavilion

“I rebuilt an earlier topology demo into a small geometry inspection tool. I used NIST's public-domain additive-manufacturing test artifact, kept the original STL and drawing, and wrote a C++ kernel that audits the surface and cuts attributed planar sections. The browser lets you see the mesh, move the plane and trace a section back to its source triangles. I made the numerical boundaries explicit: a coplanar or branched section doesn't quietly get a filled-area answer. I also wrote a separate Python checker that reconstructs intersections from the raw STL and calculates area by vertical strips, rather than reusing the native contour algorithm.”

## What is real?

The 7,392 triangles are NIST's actual published design geometry. They are not a scan of a printed part and not newly generated sample data. The paper establishes millimetres. The deliberately reversed windings, removed base and duplicate face are clearly labelled test mutations. The executable really runs locally; this is not a browser mock of a native computation.

## What was difficult?

Section endpoints need stable identity. If every triangle independently emits nearby floating-point points and a later tolerance weld joins them, unrelated surfaces can be connected accidentally. I identify endpoints using the original vertex or undirected edge and retain each contributing face. That makes the contour graph and the evidence traceable.

Area also needs more than a closed-looking line. I check open and branching nodes, tangencies, coplanar faces, short segments, crossings and overlaps, then apply an even–odd nesting rule. The area is withheld if the required checks exhaust their work budget. It still describes one section, not proof that the whole 3D model is a valid solid.

## A bug worth explaining

Independent review found that a tiny square translated far from the origin could lose its area through cancellation. Long-double accumulation alone did not fix it because the global coordinate products were already enormous compared with the area. I changed the formula to subtract a local contour anchor before multiplication and added tests based on the coordinates actually representable in floating point. The failure and correction are retained in the numerical review.

Another review found that a native subprocess timeout could escape as an uncaught HTTP exception. The wrapper now kills and reaps its owned child, returns a structured recoverable response and releases the worker slot. A real delayed child is used as an explicitly authored lifecycle test.

## What does winding repair mean?

It solves parity constraints between adjacent faces and chooses the smaller of the two complementary flip sets per orientable manifold component. It changes only index order. It does not fill holes, move coordinates, remove duplicate faces, weld points or guarantee outward normals. Those limits matter because a “repair” button can otherwise imply much more than the implementation proves.

## Why this stack?

C++ owns the geometry and exercises the compiled numerical work described by Metafold's intermediate Canadian role. Python owns bounded requests, source verification and reproducibility. Three.js provides a genuine 3D interaction surface, while the SVG section keeps the numerical output inspectable. I kept the original worker/OBJ engine and tests under a separate legacy route instead of deleting useful earlier work.

## Claims to avoid

This is not a production CAD kernel, a GD&T tool, a printer-performance study or NIST-endorsed software. No manufactured measurements or tolerance-compliance decisions were made. The role is an intermediate stretch reference, not evidence that the project replaces professional experience. Local observed timings include process startup and are not claimed as a speedup or service-level guarantee.
