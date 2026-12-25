# Run and reproduce

Requirements: Python 3.13, Node 24.20, and a C++17 compiler. CI builds it with GCC 13 on Ubuntu 24.04 and with LLVM-MinGW on Windows. The compiler version, flags, source hashes and executable hash are recorded on each build. No Python package is required for the service or numerical checks.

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

## Try it

1. Cut the NIST part at 8.5 mm. **Where this model's from** has the original file and its drawing.
2. Choose **Slanted** and cut again, then press on the cut or a face to see its numbers.
3. Pick **Some faces inside out**. It finds 196 bad edges. Turn the 66 faces round and save the model. No corners move.
4. Cut at exactly 0. The bottom lies flat along the cut, so it says it can't tell what's solid instead of guessing.
5. Open your own STL. It's gone when the program closes.

## Checks

```sh
python scripts/validate.py
python scripts/browser_checks.py   # needs playwright
python print/against.py            # needs prusa-slicer
```

The first builds the page, runs every test, makes thirteen cuts and works them out again with separate code. Rebuild first if you've changed the C++. To check a JSON file saved from the page:

```sh
python scripts/verify_reference.py path/to/saved.json
```

It only accepts the NIST part and the three broken copies.

## Recovery and limits

- **Source/build mismatch:** restore the frozen source if accidentally changed, or rebuild and regenerate evidence after an intentional change. The service rejects stale native code.
- **Native timeout / 503:** the owned process is killed and reaped. Retry after the slot is released or use a smaller mesh. This differs from a 408 request-body deadline.
- **Report expired:** only the last 24 results are retained. Compute again; deterministic content gets the same identity, while observed local timing may differ.
- **Server restart:** user imports and reports are lost by design. Reimport the original STL. No cloud storage or hidden persistent upload directory is used.
- **Invalid local saved settings:** the browser falls back to the source default; it does not execute arbitrary saved structures.
