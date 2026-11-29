# Source, role and licensing

## Real source model

[NIST Additive Manufacturing Test Artifact](https://www.nist.gov/el/intelligent-systems-division-73500/production-systems-group/nist-additive-manufacturing-test), retrieved on 29 November 2026. The publisher page was last updated on 29 May 2026; the model is an older experimental design associated with the 2012 paper, not a newly measured part.

The publisher explicitly identifies its files as public domain under 17 USC 105. Credit: Shawn Moylan, John Slotwinski, April Cooke, Kevin Jurrens and M. Alkan Donmez, National Institute of Standards and Technology. NIST does not endorse this application. The source page describes an experimental design and does not represent it as an ASTM standard.

[manifest.json](../sources/nist/manifest.json) records exact retrieval URLs, resolved URLs, lengths and SHA-256 hashes. Original bytes are preserved for the ZIP, extracted STL, two-page engineering drawing and nineteen-page design paper. The retained publisher HTML has embedded Mapbox access-token strings replaced with an explicit redaction marker; its original response hash and length, replacement count, and retained-file hash are recorded separately. Publisher prose and model links remain unchanged. The acquisition script applies the same redaction to future captures. The ZIP contains exactly `NIST Test Artifact online.STL`; the extracted file is 369,684 bytes and contains 7,392 triangles.

The source projects to 3,688 exact coordinate tuples, with bounds `[0,0,0]` to approximately `[141.421402,141.421402,17]`. Millimetres are explicitly established by the paper's Figure 7 caption. The paper describes a height of 17 mm and approximate volume of 101,000 mm³; the tessellated model's computed algebraic volume is about 100,981.049 mm³. This is a useful gross source check, not a claim that the mesh is the exact CAD boundary or that a printed artifact has those dimensions.

The supplied geometry is the only external model. Reversing every 113th triangle, removing triangles entirely at z=0, and duplicating face 0 are deterministic **authored fault fixtures**. Their mutations are labelled in the interface and report. No synthetic geometry is passed off as measured source data.

## Job grounding

[Metafold careers](https://www.metafold3d.com/careers) listed **Intermediate Software Developer — Geometry & Engineering Applications** when its full employer page was verified on 29 November 2026. Hybrid Toronto is preferred; candidates elsewhere in Canada are considered. The page does not display an original posting date. The saved [job record](job-source.json) distinguishes verification date from publication date and retains the original page hash.

This is an **intermediate stretch reference**, requiring several years of professional experience. Relevant duties include compiled-language numerical geometry, coordinate transforms, dependable handling of real engineering data, profiling/debugging, tests and delivery. The project demonstrates those bounded technical responsibilities. It does not implement Metafold's product, GD&T/tolerance analysis, CAE simulation or a commercial CAD kernel. No employer was contacted and no application was submitted.

Autodesk requisition 26WD100579 was considered but not used as a verified-live primary role: indexed official text was available, while the live branded read yielded no text and the official API was throttled. No recency or current-opening claim is based on that cache.

## Software and fonts

| Asset                 | Pinned identity                                                                        | Terms                                                                  |
| --------------------- | -------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Application code      | This repository                                                                        | [MIT](../LICENSE)                                                      |
| NIST files            | Exact [source hashes](../sources/nist/manifest.json)                                   | Public domain; original disclaimer retained                            |
| nlohmann JSON         | v3.12.0, header SHA `aaf127c04cb31c406e5b04a63f1ae89369fccde6d8fa7cdda1ed4f32dfc5de63` | [MIT](../cpp/vendor/JSON-LICENSE)                                      |
| Three.js              | 0.187.0, npm lockfile                                                                  | [MIT](THREE-LICENSE)                                                   |
| Outfit / Red Hat Mono | Exact [font records](../web/fonts/sources.json) from Google Fonts                      | Original SIL OFL 1.1 files retained beside fonts                       |
| Windows LLVM-MinGW    | 20261117 UCRT x86_64 official archive, exact hash in bootstrap script                  | Upstream compiler distribution licences retained in downloaded archive |

Normal application use and offline tests read only frozen source files. `scripts/acquire.py` is an explicit online operation that creates a new source snapshot; updating that snapshot requires rerunning numerical reconciliation and review. Model size is chosen for coherent inspection, not padded for row count.
