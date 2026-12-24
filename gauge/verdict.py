"""Decide whether a drilled part passes its hole tolerances, the way a steel gauge would.

The rule behind the circled M on a drawing: a hole that comes out bigger than its smallest allowed
size may also be further out of place by the same amount, because the bolt still goes through.
A gauge makes that rule physical. It is a plate of fixed pins, one per hole, each as wide as

    pin = smallest allowed hole - position tolerance

If every pin drops in, every hole is good enough. All lengths in millimetres.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

LOCKED, SLIDES, FLOATS = "locked", "slides", "floats"


@dataclass(frozen=True)
class Check:
    """One gauge pass over a group of holes.

    move: `locked`  the part is held exactly by its reference holes
          `slides`  the pattern may shift but not turn (the spacing half of a two-line tolerance)
          `floats`  the reference holes are loose on their pins, so the part may shift and turn
    """

    holes: tuple[int, ...]
    pins: tuple[float, ...]
    move: str


def slack(points: np.ndarray, diameters: np.ndarray, check: Check, nominal: np.ndarray) -> tuple[float, tuple[float, float, float]]:
    """How much room the tightest pin has left (negative means it jams), after the best shift.

    points and nominal are (n, 2) positions of this check's holes. Finding the best shift means
    making the worst hole as good as possible. That is a convex problem, so walking downhill
    from the middle always ends at the true answer.
    """
    room = (diameters - np.asarray(check.pins)) / 2
    error = points - nominal
    if check.move == LOCKED:
        return float(np.min(room - np.hypot(*error.T))), (0.0, 0.0, 0.0)
    arm = np.c_[-nominal[:, 1], nominal[:, 0]]
    reach = max(1.0, float(np.abs(arm).max()))
    turns = check.move == FLOATS

    def worst(p):
        d = error + p[:2] + (arm / reach) * p[2]
        return float(np.max(np.hypot(*d.T) - room))

    # Newton steps on a smooth stand-in for "the worst hole", sharpened until it is exact enough.
    p = np.zeros(3)
    n = 3 if turns else 2
    best, best_p = worst(p), p.copy()
    for sharp in (30, 100, 300, 1_000, 3_000, 10_000, 30_000, 100_000):
        for _ in range(12):
            d = error + p[:2] + (arm / reach) * p[2]
            length = np.sqrt((d**2).sum(1) + 1e-12)
            value = length - room
            w = np.exp(sharp * (value - value.max()))
            w /= w.sum()
            unit = d / length[:, None]
            g = np.c_[unit, (unit * arm / reach).sum(1)][:, :n]
            grad = w @ g
            hess = sharp * ((g * w[:, None]).T @ g - np.outer(grad, grad))
            jac = np.zeros((len(d), 2, 3))
            jac[:, 0, 0] = jac[:, 1, 1] = 1
            jac[:, :, 2] = arm / reach
            curve = (np.eye(2)[None] - unit[:, :, None] * unit[:, None, :]) / length[:, None, None]
            hess = hess + np.einsum("i,iab,iac,ibd->cd", w, curve, jac, jac)[:n, :n] + 1e-9 * np.eye(n)
            step = np.zeros(3)
            step[:n] = -np.linalg.solve(hess, grad)
            size = 1.0
            now = _soft(error, arm / reach, room, p, sharp)
            while size > 1e-6 and _soft(error, arm / reach, room, p + size * step, sharp) > now:
                size /= 2
            p = p + size * step
            if worst(p) < best:
                best, best_p = worst(p), p.copy()
            if np.abs(size * step).max() < 1e-9:
                break
    return -best, (float(best_p[0]), float(best_p[1]), float(best_p[2] / reach))


def _soft(error, arm, room, p, sharp):
    value = np.sqrt(((error + p[:2] + arm * p[2]) ** 2).sum(1) + 1e-12) - room
    top = value.max()
    return top + math.log(np.exp(sharp * (value - top)).sum()) / sharp


def seat(points: np.ndarray, nominal: np.ndarray, origin: int, toward: int) -> np.ndarray:
    """Hold the part the way the drawing says: on one reference hole, turned to face the other."""
    a, b = points[toward] - points[origin], nominal[toward] - nominal[origin]
    turn = math.atan2(b[1], b[0]) - math.atan2(a[1], a[0])
    c, s = math.cos(turn), math.sin(turn)
    return (points - points[origin]) @ np.array([[c, s], [-s, c]]) + nominal[origin]


@dataclass(frozen=True)
class Gauge:
    nominal: np.ndarray  # (n, 2)
    low: np.ndarray  # smallest and largest allowed diameters
    high: np.ndarray
    checks: tuple[Check, ...]
    seat: tuple[int, int] | None  # reference holes that hold the part, or None if it floats


def judge(gauge: Gauge, points: np.ndarray, diameters: np.ndarray) -> dict:
    wrong_size = np.flatnonzero((diameters < gauge.low) | (diameters > gauge.high)).tolist()
    held = seat(points, gauge.nominal, *gauge.seat) if gauge.seat else points
    rooms = []
    for c in gauge.checks:
        i = list(c.holes)
        rooms.append(slack(held[i], diameters[i], c, gauge.nominal[i])[0])
    return {"ok": not wrong_size and min(rooms) >= 0, "wrong_size": wrong_size, "slack": rooms}


def simulate(gauge: Gauge, parts: int, spread: float, size: float, seed: int = 1, size_spread: float = 0.02) -> dict:
    """Drill many parts on a machine whose holes miss by `spread` (one standard deviation, each way).

    size: where the drill aims between the smallest (0) and largest (1) allowed hole.
    """
    rng = np.random.default_rng(seed)
    n = len(gauge.nominal)
    good = strict = 0
    for _ in range(parts):
        points = gauge.nominal + rng.normal(0, spread, (n, 2))
        d = gauge.low + (gauge.high - gauge.low) * size + rng.normal(0, size_spread, n)
        d = np.clip(d, gauge.low, gauge.high)
        result = judge(gauge, points, d)
        good += result["ok"]
        if result["ok"]:
            strict += judge(gauge, points, gauge.low)["ok"]
    return {"parts": parts, "good": good, "good_without_bonus": strict}
