# Architecture

`NIST source bytes / uploaded binary STL → exact coordinate index → native C++ audit + section → immutable result → WebGL + SVG inspection / exports`

The Python standard-library HTTP service owns the importer, bounded native child processes and session state. The C++17 executable owns geometry. Three.js renders the full mesh and attributed section; the SVG drawing uses native plane coordinates. Outfit and Red Hat Mono are bundled locally. There are no cloud services, API keys or runtime requests to external model hosts.

## Source and executable ownership

The frozen ZIP, extracted STL, engineering drawing, design paper and publisher HTML have exact SHA-256/size records. Source verification occurs when the service initializes; the same accepted bytes feed the model parser and source downloads, with no later disk reread. The model dictionary and report store are private to the service; callers receive deep copies. Native requests are serialized snapshots, preventing caller mutation during evaluation.

The build manifest binds `cpp/mesh.cpp`, the pinned JSON header, compiler identity, flags and executable bytes. Source and executable hashes are checked before every evaluation. Old binaries fail closed after source changes. This is integrity checking for an owned local build, not a signature scheme that makes arbitrary downloaded executables trustworthy.

## Bounded work

The service accepts at most twelve active connections and two native workers. Uploads are at most 1,000,084 bytes; section requests at most 4,096 bytes. Bodies have a five-second **absolute** deadline, recalculated before each read and checked after it. Exact loopback Host/port and same-origin mutation checks reduce accidental cross-site access. There is no remote deployment authentication model.

Native work has a twelve-second subprocess budget. Timeout kills and reaps only that owned child, returns a structured 503 and releases the slot. The delayed-child test is an explicit fault fixture, separate from measured native timings. A browser abort suppresses stale rendering; an already-started server calculation may finish within its bound. The UI does not claim a server cancellation that it cannot prove.

The section kernel has fixed face/vertex/input bounds plus explicit pair/nesting limits. Output is capped at 16 MB by the wrapper after the bounded native process finishes. These are local resource limits, not an internet-service denial-of-service guarantee. Header parsing retains the standard-library HTTP implementation's own limits.

## Session and report semantics

The four curated models are the original NIST mesh and three explicitly labelled authored derivatives. Up to eight user imports are retained **only in server memory**. They require reimport after a server restart. The original uploaded bytes are retained during the session; model IDs bind those bytes and the declared units. An identical reimport is idempotent. No source content is overwritten.

Reports are content-addressed from model identity, numerical parameters, native source hashes and full numerical results. Observed wall time is excluded from that deterministic identity. The last 24 reports are retained in memory. Exports use a specific accepted report, never the current uncomputed controls. JSON includes provenance and settings; CSV contains every segment endpoint and contributing face IDs; SVG uses the recorded plane coordinates; OBJ applies only the recorded winding flips.

The browser uses a monotonic request epoch and an AbortController. Model changes clear the prior geometry/results before another model is shown. Stale completions cannot replace the current model. Controls distinguish changed parameters from the last computed result. A validated curated study is saved locally and **re-executed** on reload; an old saved result is not treated as newly computed.

## Legacy boundary

The original `core.js`, `worker.js` and its nine tests remain in place. `/legacy/` serves that topology/OBJ/JSON application with a dark presentation override; its numerical code is unchanged. The original `python run.py` static server and original HTTP test still work independently. `serve.py` is the new entry point and additionally tests the actual legacy route, worker asset, redirect and HEAD response.

The old worker uses explicit OBJ/JSON vertex indices. The new binary STL importer reconstructs an index from equal coordinate tuples because STL has no index; these are deliberately different input contracts.
