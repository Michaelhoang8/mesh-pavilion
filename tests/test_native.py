import copy
import json
import math
import random
import subprocess
import sys
import unittest
from unittest.mock import patch

from pavilion.engine import Engine, settings, strict_json
from pavilion.source import canonical, digest, parse_stl, presets


def cube(scale=1, shift=(0, 0, 0)):
    vertices = [
        [scale * x + shift[0], scale * y + shift[1], scale * z + shift[2]]
        for x, y, z in [
            (0, 0, 0),
            (1, 0, 0),
            (1, 1, 0),
            (0, 1, 0),
            (0, 0, 1),
            (1, 0, 1),
            (1, 1, 1),
            (0, 1, 1),
        ]
    ]
    faces = [
        [0, 2, 1],
        [0, 3, 2],
        [4, 5, 6],
        [4, 6, 7],
        [0, 1, 5],
        [0, 5, 4],
        [1, 2, 6],
        [1, 6, 5],
        [2, 3, 7],
        [2, 7, 6],
        [3, 0, 4],
        [3, 4, 7],
    ]
    return {"vertices": vertices, "faces": faces}


def model(mesh):
    return {
        "id": "analytic-fixture",
        "mesh": mesh,
        "metadata": {"kind": "authored analytic fixture", "units": "unit"},
        "mesh_sha256": digest(canonical(mesh)),
    }


class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine()

    def evaluate(self, mesh=None, normal=None, offset=0.5, repair=False, epsilon=1e-7):
        return self.engine.evaluate(
            model(mesh or cube()),
            {
                "normal": normal or [0, 0, 1],
                "offset": offset,
                "epsilon": epsilon,
                "repair": repair,
            },
        )["result"]

    def test_cube_metric_section_and_exact_edge_attribution(self):
        r = self.evaluate()
        self.assertEqual(r["audit"]["edges"], 18)
        self.assertEqual(r["audit"]["components"][0]["euler"], 2)
        self.assertAlmostEqual(r["audit"]["area"], 6)
        self.assertAlmostEqual(r["audit"]["components"][0]["signed_volume"], 1)
        s = r["section"]
        self.assertAlmostEqual(s["even_odd_area"], 1)
        self.assertAlmostEqual(s["length"], 4)
        self.assertEqual(len(s["loops"]), 1)
        self.assertEqual(len(s["segments"]), 8)
        self.assertEqual(
            sorted(f for segment in s["segments"] for f in segment["source_faces"]),
            list(range(4, 12)),
        )

    def test_oblique_triangle_and_normal_magnitude_contract(self):
        s = self.evaluate(normal=[1, 1, 1], offset=0.5 / math.sqrt(3))["section"]
        self.assertAlmostEqual(s["even_odd_area"], math.sqrt(3) / 8)
        self.assertAlmostEqual(s["length"], 3 / math.sqrt(2))
        other = self.evaluate(normal=[0.25, 0.25, 0.25], offset=0.5 / math.sqrt(3))[
            "section"
        ]
        self.assertAlmostEqual(s["even_odd_area"], other["even_odd_area"])

    def test_translation_and_scale_preserve_expected_dimensions(self):
        r = self.evaluate(cube(7, (2000, -3000, 1000)), offset=1003.5)
        self.assertAlmostEqual(r["section"]["even_odd_area"], 49)
        self.assertAlmostEqual(r["section"]["length"], 28)
        self.assertAlmostEqual(r["audit"]["components"][0]["signed_volume"], 343)

    def test_nested_disconnected_contours_use_even_odd_hole_area(self):
        outer, inner = cube(2), cube(1, (0.5, 0.5, 0.5))
        outer["faces"] += [[i + 8 for i in f] for f in inner["faces"]]
        outer["vertices"] += inner["vertices"]
        s = self.evaluate(outer, offset=1)["section"]
        self.assertEqual(len(s["loops"]), 2)
        self.assertEqual(sorted(x["nesting_depth"] for x in s["loops"]), [0, 1])
        self.assertAlmostEqual(s["even_odd_area"], 3)
        self.assertAlmostEqual(s["length"], 12)

    def test_tiny_translated_section_uses_local_products(self):
        for size in (1e-6, 1e-4):
            mesh = cube(size, (10000, 10000, 0))
            side = mesh["vertices"][1][0] - mesh["vertices"][0][0]
            section = self.evaluate(mesh, offset=size / 2, epsilon=1e-10)["section"]
            self.assertTrue(
                math.isclose(
                    section["even_odd_area"], side * side, rel_tol=1e-10, abs_tol=1e-24
                )
            )
            self.assertTrue(
                math.isclose(section["length"], 4 * side, rel_tol=1e-10, abs_tol=1e-20)
            )

    def test_coplanar_tangent_and_epsilon_cases_withhold_area(self):
        for d in (0, 1, 1e-8):
            s = self.evaluate(offset=d)["section"]
            self.assertTrue(s["coplanar_faces"])
            self.assertIsNone(s["even_odd_area"])
        s = self.evaluate(normal=[1, 1, 1], offset=0)["section"]
        self.assertTrue(s["tangent_faces"])
        self.assertIsNone(s["even_odd_area"])
        self.assertEqual(self.evaluate(offset=2)["section"]["even_odd_area"], 0)

    def test_open_contour_and_nonmanifold_repair_rejection(self):
        m = cube()
        m["faces"].pop(4)
        r = self.evaluate(m)
        self.assertEqual(len(r["section"]["open_nodes"]), 2)
        self.assertIsNone(r["section"]["even_odd_area"])
        self.assertIsNone(r["audit"]["components"][0]["signed_volume"])
        m = cube()
        m["faces"].append(m["faces"][0][:])
        r = self.evaluate(m)
        self.assertEqual(len(r["audit"]["nonmanifold_edges"]), 3)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.evaluate(m, repair=True)

    def test_touching_disconnected_contours_do_not_claim_simple_fill(self):
        a, b = cube(), cube(1, (1, 1, 0))
        a["vertices"] += b["vertices"]
        a["faces"] += [[x + 8 for x in f] for f in b["faces"]]
        r = self.evaluate(a)["section"]
        self.assertGreater(r["intersections"], 0)
        self.assertIsNone(r["even_odd_area"])

    def test_randomized_winding_correction_is_minimal_and_coordinates_unchanged(self):
        rng = random.Random(113)
        for _ in range(32):
            mesh = cube()
            changed = []
            for i, f in enumerate(mesh["faces"]):
                if rng.randrange(2):
                    f[1], f[2] = f[2], f[1]
                    changed.append(i)
            before = copy.deepcopy(mesh)
            r = self.evaluate(mesh, repair=True)
            self.assertEqual(
                len(r["applied_flips"]), min(len(changed), 12 - len(changed))
            )
            self.assertFalse(r["effective_audit"]["winding_edges"])
            self.assertAlmostEqual(
                abs(r["effective_audit"]["components"][0]["signed_volume"]), 1
            )
            self.assertEqual(mesh, before)

    def test_publisher_exact_bytes_and_declared_faults(self):
        data = presets()
        self.assertEqual(len(data["nist"]["mesh"]["faces"]), 7392)
        self.assertEqual(len(data["nist"]["mesh"]["vertices"]), 3688)
        self.assertEqual(
            sum(
                a != b
                for a, b in zip(
                    data["nist"]["mesh"]["faces"], data["reversed"]["mesh"]["faces"]
                )
            ),
            66,
        )
        self.assertEqual(
            data["nist"]["mesh"]["vertices"], data["reversed"]["mesh"]["vertices"]
        )

    def test_strict_request_and_binary_stl_boundaries(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b"{} {}"):
            with self.assertRaises(ValueError):
                strict_json(raw)
        for key, value in [
            ("normal", [0, 0, 0]),
            ("normal", [True, 0, 1]),
            ("offset", 10**10000),
            ("epsilon", 0),
            ("repair", 1),
        ]:
            p = {"normal": [0, 0, 1], "offset": 0.5, "epsilon": 1e-7, "repair": False}
            p[key] = value
            with self.assertRaises(ValueError):
                settings(p)
        raw = presets()["nist"]["raw"]
        for changed in (
            raw[:-1],
            raw + b"x",
            b"solid ascii STL\n",
            raw[:80] + b"\xff\xff\xff\xff" + raw[84:],
        ):
            with self.assertRaises(ValueError):
                parse_stl(changed)

    def test_native_rejects_duplicate_and_trailing_json_and_releases_slot(self):
        base = {
            **cube(),
            "normal": [0, 0, 1],
            "offset": 0.5,
            "epsilon": 1e-7,
            "repair": False,
        }
        for raw in (
            canonical(base) + b"{}",
            b'{"vertices":[],"vertices":[]}',
            canonical({**base, "repair": 0}),
            canonical({**base, "faces": [[0, 1, 99]]}),
        ):
            child = subprocess.run(
                [str(self.engine.binary)], input=raw, capture_output=True, timeout=3
            )
            self.assertEqual(child.returncode, 2)
            self.assertIn("error", json.loads(child.stderr))
        self.assertTrue(self.evaluate()["audit"]["repairable"])

    def test_native_timeout_kills_and_reaps_owned_child_and_recovers(self):
        # Real delayed child: an authored lifecycle fixture, not a native timing measurement.
        child = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        with (
            patch("pavilion.engine.subprocess.Popen", return_value=child),
            patch("pavilion.engine.NATIVE_TIMEOUT", 0.1),
        ):
            with self.assertRaisesRegex(RuntimeError, "budget"):
                self.evaluate()
        self.assertIsNotNone(child.poll())
        self.assertTrue(self.evaluate()["audit"]["repairable"])


if __name__ == "__main__":
    unittest.main()
