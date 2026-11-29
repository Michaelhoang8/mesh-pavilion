# Run and reproduce

Requirements: Python 3.13, Node 24.20, and a C++17 compiler. The retained local run used LLVM-MinGW 20261117 / Clang 23.1.6. CI also compiles with GCC 13 on Ubuntu 24.04. The compiler version, flags, source hashes and executable hash are recorded on each build. No Python package is required for the service or numerical checks.

```sh
npm ci --ignore-scripts
python scripts/build_native.py --cxx g++-13
npm run build
python serve.py --port 8914
```

On Windows, either supply an existing LLVM-MinGW compiler or download the pinned official archive:

```powershell
$compiler = python scripts/fetch_windows_toolchain.py
python scripts/build_native.py --cxx $compiler
npm ci --ignore-scripts
npm run build
python serve.py --port 8914
```

The compiler bootstrap verifies the archive hash before extracting into `.runtime/toolchain`. It does not change the global toolchain. The executable, build output and transient logs are ignored. If an archive download is interrupted, remove only the incomplete archive named in the error and rerun the bootstrap.

Open `http://127.0.0.1:8914`. Keep the service bound to loopback. The workbench needs WebGL2 for its 3D view; if unavailable, the native result and SVG section remain the useful non-3D artifacts. Internet access is unnecessary after dependencies are installed.

## Review a useful workflow

1. Inspect the original NIST model at Z=8.5. Open **Source** for exact bytes, licence and the engineering drawing.
2. Choose **Oblique**, compute, and inspect a section segment or enter a zero-based source face number. Coordinates and face provenance refer to the original indexed model.
3. Select **Reversed faces**. The fixture introduces 196 winding-edge conflicts. Apply the 66-face winding correction, inspect the result and export OBJ. Source vertices remain identical.
4. Set a horizontal plane at Z=0. The coplanar diagnostic withholds filled area rather than inventing a value.
5. Export the accepted study JSON, section endpoint CSV, SVG or effective OBJ. Uncomputed controls do not silently change an export.
6. Import a bounded binary STL and declare units. Imported models are session-only; curated settings survive reload and are re-executed.

## Checks

```sh
python scripts/validate.py
python scripts/verify_reference.py evidence/native-cases.json --output evidence/independent-reconciliation.json
```

The validator builds the frontend, runs the original nine Node tests and all Python checks, executes thirteen native source/fault cases and runs the independent reference. It writes exact commands and normalized source hashes to `evidence/local-checks.json`. It expects the native build to be current. After editing C++, rebuild first.

To independently verify a JSON downloaded through the actual interface:

```sh
python scripts/verify_reference.py path/to/mesh-pavilion-study.json --output evidence/browser-download-verification.json
```

That oracle accepts the original NIST model and its three declared fault fixtures. It intentionally does not certify an arbitrary imported model merely because its JSON parses.

## Recovery and limits

- **Source/build mismatch:** restore the frozen source if accidentally changed, or rebuild and regenerate evidence after an intentional change. The service rejects stale native code.
- **Native timeout / 503:** the owned process is killed and reaped. Retry after the slot is released or use a smaller mesh. This differs from a 408 request-body deadline.
- **Report expired:** only the last 24 results are retained. Compute again; deterministic content gets the same identity, while observed local timing may differ.
- **Server restart:** user imports and reports are lost by design. Reimport the original STL. No cloud storage or hidden persistent upload directory is used.
- **Invalid local saved settings:** the browser falls back to the source default; it does not execute arbitrary saved structures.
- **Legacy:** `/legacy/` retains the original OBJ/JSON topology tool. `python run.py --port 8000` remains its standalone static entry point.

Hosted CI additionally executes a real Chromium workflow with Playwright 1.58.0. It checks initial native rendering, fixture correction, area withholding, source inspection, actual downloaded JSON reconciliation, rejected import, reload, mobile width and the legacy worker. This is targeted browser testing, not a blanket accessibility certification.
