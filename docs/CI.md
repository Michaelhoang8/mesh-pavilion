# Hosted execution

[GitHub Actions run 46325127602](https://github.com/Michaelhoang8/mesh-pavilion/actions/runs/46325127602) passed all three jobs for commit `9b0a82569610381f168e10325a366870de8841f6` on 29 November 2026. [Run metadata and retained-file hashes](../evidence/ci/run.json) bind the files below to that execution.

| Job | Retained evidence |
| --- | --- |
| Ubuntu 24.04 native build and checks | [Checks](../evidence/ci/linux/local-checks.json), [13 native cases](../evidence/ci/linux/native-cases.json), [independent reconciliation](../evidence/ci/linux/independent-reconciliation.json) |
| Windows 2022 native build and checks | [Checks](../evidence/ci/windows/local-checks.json), [13 native cases](../evidence/ci/windows/native-cases.json), [independent reconciliation](../evidence/ci/windows/independent-reconciliation.json) |
| Chromium application workflow | [Executed browser assertions](../evidence/ci/browser-checks.json) |

Each platform reconciled 10,059 attributed section segments. The largest endpoint difference was approximately `2.84e-14` model units. After downloading the original artifacts, `scripts/verify_reference.py` independently recomputed both sets of native cases; each result exactly matched its hosted reconciliation JSON. The verifier decodes the original STL and calculates section area by vertical-strip integration without importing application geometry helpers.

The browser job exercised the native model, reversible winding correction, coplanar area withholding, an actual downloaded report and its independent reconciliation, rejected-import state retention, saved-study reload, mobile width, and the preserved legacy worker. Its JSON records the download hash; the downloaded attachment itself was not included in this CI artifact. Separate [manual browser exports](../evidence/browser-session.json) and [nine runtime screenshots](../README.md#actual-application-views) are retained in the repository.

The seven hosted result files were copied without modification. Build logs remain available through the linked run while GitHub retains them. This run did not produce a recording. Passing these bounded checks does not establish robustness for every possible mesh or replace the documented numerical limitations.
