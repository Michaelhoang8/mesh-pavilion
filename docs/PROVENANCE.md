# Source and licensing

## Real source model

[NIST Additive Manufacturing Test Artifact](https://www.nist.gov/el/intelligent-systems-division-73500/production-systems-group/nist-additive-manufacturing-test), retrieved on 29 November 2026. The publisher page was last updated on 29 May 2026; the model is an older experimental design associated with the 2012 paper, not a newly measured part.

The publisher explicitly identifies its files as public domain under 17 USC 105. Credit: Shawn Moylan, John Slotwinski, April Cooke, Kevin Jurrens and M. Alkan Donmez, National Institute of Standards and Technology. NIST does not endorse this application. The source page describes an experimental design and does not represent it as an ASTM standard.

[manifest.json](../sources/nist/manifest.json) records exact retrieval URLs, resolved URLs, lengths and SHA-256 hashes. Original bytes are preserved for the ZIP, extracted STL, two-page engineering drawing and nineteen-page design paper. The retained publisher HTML has embedded Mapbox access-token strings replaced with an explicit redaction marker; its original response hash and length, replacement count, and retained-file hash are recorded separately. Publisher prose and model links remain unchanged. The acquisition script applies the same redaction to future captures. The ZIP contains exactly `NIST Test Artifact online.STL`; the extracted file is 369,684 bytes and contains 7,392 triangles.

The source projects to 3,688 exact coordinate tuples, with bounds `[0,0,0]` to approximately `[141.421402,141.421402,17]`. Millimetres are explicitly established by the paper's Figure 7 caption. The paper describes a height of 17 mm and approximate volume of 101,000 mm³; the tessellated model's computed algebraic volume is about 100,981.049 mm³. This is a useful gross source check, not a claim that the mesh is the exact CAD boundary or that a printed artifact has those dimensions.

The supplied geometry is the only external model. Reversing every 113th triangle, removing triangles entirely at z=0, and duplicating face 0 are deterministic **authored fault fixtures**. Their mutations are labelled in the interface and report. No synthetic geometry is passed off as measured source data.

## Gauge parts

`gauge/parts` holds two unmodified files from [NIST-PMI-STEP-Files.zip](https://github.com/usnistgov/SFA/tree/master/Release) in NIST's STEP File Analyzer repository, retrieved on 24 December 2026: `nist_stc_08_asme1_ap242-e3.stp` and `nist_stc_09_asme1_ap242-e4.stp`. They are test models from the [MBE PMI Validation and Conformance Testing Project](https://www.nist.gov/el/systems-integration-division-73400/mbe-pmi-validation-and-conformance-testing), a work of the U.S. government. The names "Instrument tray" and "Mounting plate" are ours. NIST states these files are not reference files free of errors, and does not endorse this project. The gauge page uses the Archivo typeface under the [SIL OFL 1.1](../gauge/page/archivo-OFL.txt).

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
