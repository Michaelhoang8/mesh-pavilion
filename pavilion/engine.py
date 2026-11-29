"""Owned bounded native invocations and independently bound report identities."""

import copy
import json
import math
import os
import subprocess
import threading
import time
from pathlib import Path

from .source import ROOT, canonical, digest

SOURCES = ["cpp/mesh.cpp", "cpp/vendor/json.hpp"]
NATIVE_TIMEOUT = 12.0


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON keys are not accepted")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f"Nonfinite JSON value: {value}")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def settings(value):
    if not isinstance(value, dict) or set(value) != {
        "normal",
        "offset",
        "epsilon",
        "repair",
    }:
        raise ValueError("Expected normal, offset, epsilon and repair only")
    n = value["normal"]
    if not isinstance(n, list) or len(n) != 3:
        raise ValueError("Normal must have three finite components")

    def finite(x, bound):
        return type(x) in (int, float) and abs(x) <= bound and math.isfinite(x)

    if not all(finite(x, 1) for x in n) or sum(x * x for x in n) < 1e-24:
        raise ValueError("Normal components must be within ±1 and have nonzero length")
    if (
        not finite(value["offset"], 200000)
        or not finite(value["epsilon"], 0.001)
        or value["epsilon"] < 1e-10
        or type(value["repair"]) is not bool
    ):
        raise ValueError("Invalid plane offset, epsilon or repair setting")
    return copy.deepcopy(value)


class Engine:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.binary = (
            self.root / ".runtime" / ("mesh.exe" if os.name == "nt" else "mesh")
        )
        self.build = json.loads(
            (self.root / ".runtime/build.json").read_text(encoding="utf-8")
        )
        self.slots = threading.BoundedSemaphore(2)
        self.verify()

    def verify(self):
        observed = {
            name: digest((self.root / name).read_bytes().replace(b"\r\n", b"\n"))
            for name in SOURCES
        }
        if (
            observed != self.build["sources"]
            or digest(self.binary.read_bytes()) != self.build["binary_sha256"]
        ):
            raise ValueError(
                "Native source/build integrity mismatch. Rebuild before serving."
            )

    def evaluate(self, model, parameters):
        model = copy.deepcopy(model)
        params = settings(parameters)
        if not self.slots.acquire(blocking=False):
            raise RuntimeError(
                "Both native workers are busy; retry when a section completes."
            )
        try:
            self.verify()
            request = canonical({**model["mesh"], **params})
            started = time.perf_counter()
            child = subprocess.Popen(
                [str(self.binary)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                out, err = child.communicate(request, timeout=NATIVE_TIMEOUT)
            except subprocess.TimeoutExpired as exc:
                child.kill()
                child.communicate(timeout=5)
                raise RuntimeError(
                    f"Native execution exceeded its {NATIVE_TIMEOUT:g}-second budget; the owned worker was stopped. Retry with a smaller mesh."
                ) from exc
            except BaseException:
                child.kill()
                child.communicate(timeout=5)
                raise
            elapsed = (time.perf_counter() - started) * 1000
            if child.returncode:
                raise ValueError(
                    "Native analysis rejected the mesh or settings: "
                    + err.decode("utf-8", errors="replace")[:300]
                )
            if len(out) > 16_000_000:
                raise ValueError("Native report exceeded output bound")
            result = strict_json(out)
            content = {
                "schema": "mesh-pavilion-study-v1",
                "model_id": model["id"],
                "model": model["metadata"],
                "mesh_sha256": model["mesh_sha256"],
                "parameters": params,
                "kernel_sources": self.build["sources"],
                "result": result,
            }
            return {
                **content,
                "report_sha256": digest(canonical(content)),
                "observed_native_ms": elapsed,
                "timing_scope": "One local subprocess including startup, JSON parse, audit and section; not a benchmark or SLA.",
            }
        finally:
            self.slots.release()
