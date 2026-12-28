"""Bound a rigid axial pull, a turn at constant extension, then a return.

Only parallel or antiparallel axis and translation directions are supported.
See axial-sweep.zh-CN.md for the proof, precision and conservative failures.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
from fractions import Fraction
from functools import lru_cache
import json
import math

import numpy as np


_S = 1 << 28   # unit vector and projection coefficient denominator
_W = 1 << 24   # edge parameter denominator
_LIMIT = 64    # maximum number of faces to try additional directions on


def _array(x, shape):
    a = np.asarray(x)
    if (a.dtype.kind not in "iuf" or not a.size or a.ndim != len(shape)
            or any(k is not None and k != n for k, n in zip(shape, a.shape))):
        raise ValueError(f"expected a nonempty numeric array of shape {shape}")
    a = a.astype(np.float64, copy=False)
    if not np.isfinite(a).all():
        raise ValueError("expected finite binary64 inputs")
    return a


def _integer_vector(v):
    ratios = [x.as_integer_ratio() for x in v.tolist()]
    grid = max(d for _, d in ratios)
    return tuple(n*(grid//d) for n, d in ratios)


def _cross(u, v):
    x, y, z = u
    a, b, c = v
    return y*c-z*b, z*a-x*c, x*b-y*a


def _ceil_root(n):
    return math.isqrt(n-1)+1 if n else 0


def _unit(v):
    """Enclose S*v/|v| using only integers, including for oblique axes."""
    square = sum(i*i for i in v)
    bounds = []
    for i in v:
        n = (i*_S)**2
        lo = math.isqrt(n//square)
        hi = lo + (lo*lo*square < n)
        bounds.append((lo, hi) if i >= 0 else (-hi, -lo))
    return bounds


def _frame(axis, direction):
    # In the local right-handed frame, every pull is along negative Y.
    a = _integer_vector(axis)
    y = tuple(-v for v in _integer_vector(direction))
    if not any(a) or not any(y) or any(_cross(a, y)):
        return None, None
    j = min(range(3), key=lambda i: abs(y[i]))
    x = _cross(y, tuple(int(i == j) for i in range(3)))
    z = _cross(x, y)
    orientation = 1 if sum(i*k for i, k in zip(a, y)) > 0 else -1
    return [_unit(v) for v in (x, y, z)], orientation


@lru_cache(maxsize=128)
def _trig(degrees):
    """Outward integer intervals for cos and sin in units of 1/S."""
    a = (Fraction(degrees)+180) % 360 - 180
    if not a:
        return (_S, _S), (0, 0)
    # NIST DLMF 3.12.1 gives the first twenty digits after the decimal.
    x = a*Fraction(314159265358979323846, 180*10**20)
    def series(order):
        term = total = x**order
        for n in range(1, 14):
            term *= -x*x / ((2*n+order-1)*(2*n+order))
            total += term
        # Alternating tail decreases here. Both functions are 1-Lipschitz.
        tail = abs(term*x*x/((27+order)*(28+order))) + Fraction(1, 10**20)
        return (max(-_S, math.floor((total-tail)*_S)),
                min(_S, math.ceil((total+tail)*_S)))
    return series(0), series(1)


def _transform(lo, hi, rows):
    """Linear image of coordinate intervals, with coefficient intervals."""
    lower, upper = [], []
    for row in rows:
        a = b = 0
        for i, (p, q) in enumerate(row):
            if not p and not q:
                continue
            x, y = lo[..., i], hi[..., i]
            a = a + np.minimum(np.minimum(p*x, p*y), np.minimum(q*x, q*y))
            b = b + np.maximum(np.maximum(p*x, p*y), np.maximum(q*x, q*y))
        lower.append(a//_S)
        upper.append(-((-b)//_S))
    return np.stack(lower, axis=-1), np.stack(upper, axis=-1)


def _local(delta, exponent, frame):
    # One outward step covers rounded subtraction. Power-of-two scaling
    # preserves the significand. Outward rounding also covers underflow.
    with np.errstate(under="ignore"):
        scaled = np.ldexp(delta, exponent)
        lo = np.floor(np.nextafter(scaled, -np.inf)).astype(np.int64)
        hi = np.ceil(np.nextafter(scaled, np.inf)).astype(np.int64)
    return _transform(lo, hi, frame)


def _rotate(lo, hi, degrees):
    c, s = _trig(degrees)
    zero = (0, 0)
    rows = [(c, zero, s), (zero, (_S, _S), zero), ((-s[1], -s[0]), zero, c)]
    return _transform(lo, hi, rows)


def _horizontal(points, k):
    """Propose integer x,z coefficients with length at most k."""
    x, z = points[:, 0], points[:, 2]
    norm = np.hypot(x, z)
    factor = np.divide(np.maximum(k-1, 0), norm, out=np.zeros_like(norm), where=norm > 0)
    return (x*factor).astype(np.int64), (z*factor).astype(np.int64)


def _minimum(lo, hi, a, b, c):
    """Minimum projection over all vertices of each stationary triangle."""
    a, c = a[:, None], c[:, None]
    return (a*np.where(a >= 0, lo[..., 0], hi[..., 0]) + b*lo[..., 1] +
            c*np.where(c >= 0, lo[..., 2], hi[..., 2])).min(1)


def _propose(vertices, faces, travel, orientation, angles):
    """Try vertex circles against edges. Search errors only weaken the result."""
    start = faces[None, ...]
    edges = np.roll(start, -1, axis=2)-start
    mx, my, mz = vertices.T[:, :, None, None]
    radius = np.hypot(mx, mz)
    left = np.zeros((len(vertices), len(faces), 3))
    right = np.ones_like(left)
    for _ in range(30):
        u = .5*(left+right)
        p = start + u[..., None]*edges
        x, y, z = np.moveaxis(p, -1, 0)
        r = np.hypot(x, z)
        dr, dy = r-radius, y+travel-my
        derivative = dr*(x*edges[..., 0] + z*edges[..., 2]) + dy*edges[..., 1]*r
        left = np.where(derivative < 0, u, left)
        right = np.where(derivative < 0, right, u)

    gap = np.hypot(dr, dy)
    ids = np.arange(len(faces))
    candidate, edge = divmod(gap.transpose(1, 0, 2).reshape(len(faces), -1).argmin(1), 3)
    at = candidate, ids, edge
    lateral, axial = np.maximum(dr[at], 0.), np.maximum(dy[at], 0.)
    norm = np.hypot(lateral, axial)
    k = np.rint(_S*lateral/np.where(norm > 0, norm, 1.)).astype(np.int64)
    b = np.rint(_S*np.where(norm > 0, axial, 1.)/np.where(norm > 0, norm, 1.)).astype(np.int64)
    a, c = _horizontal(p[at], k)

    low, high = sorted(angles)
    phi = -orientation*np.degrees(np.arctan2(mx*z-mz*x, mx*x+mz*z))
    with np.errstate(over="ignore"):
        theta = phi + 360*np.ceil((low-phi)/360)
    valid = np.where((theta >= low) & (theta <= high), gap, np.inf)
    sample = None
    if np.isfinite(valid).any():
        i, j, e = np.unravel_index(valid.argmin(), valid.shape)
        sample = i, j, int(e), round(float(u[i, j, e])*_W), float(theta[i, j, e])
    return np.stack((a, b, c, k), axis=1).tolist(), sample


class AxialSweep:
    """Table for one rigid part and named stationary two-sided triangle arrays.

    angles are signed degrees around axis, relative to the input mesh.
    check(d) means (start,0), (start,d), (stop,d), (stop,0). Direction is
    normalized. Only 0 <= d <= max_travel is covered. No containment test.
    """
    def __init__(self, moving, obstacles, *, axis, pivot, direction, angles,
                 max_travel, margin, error):
        if not isinstance(obstacles, Mapping) or not obstacles:
            raise ValueError("provide named stationary triangle arrays")
        blocks = []
        self._owners = []
        for name, geometry in obstacles.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("empty obstacle name")
            block = _array(geometry, (None, 3, 3))
            blocks.append(block)
            self._owners.extend((name, j) for j in range(len(block)))
        moving = _array(moving, (None, 3, 3))
        pivot = _array(pivot, (3,))
        self._angles = _array(angles, (2,)).tolist()
        self._cap, self._margin, self._error = (
            _array(x, ()).item() for x in (max_travel, margin, error))
        if min(self._cap, self._margin, self._error) < 0:
            raise ValueError("travel limit, margin and error must be nonnegative")
        frame, self._orientation = _frame(_array(axis, (3,)), _array(direction, (3,)))
        self._unsupported = None
        if frame is None:
            self._unsupported = "non_axial_or_zero_direction"
            return
        with np.errstate(over="ignore"):
            m, f = moving-pivot, np.concatenate(blocks)-pivot
        scale = max(float(abs(m).max()), float(abs(f).max()), self._cap,
                    self._margin, self._error)
        exponent = 30-math.frexp(scale)[1]
        if not math.isfinite(scale) or abs(exponent) > 900:
            self._unsupported = "scale_range"
            return
        self._unit = math.ldexp(1., -exponent)
        # Make the returned lower bound strictly greater even after rounding
        # it down to binary64. Other comparisons are done in integer ticks.
        required = Fraction(math.nextafter(self._margin, math.inf))+Fraction(self._error)
        self._target = math.ceil(required/Fraction(self._unit))
        self._ml, self._mh = _local(m, exponent, frame)
        self._fl, self._fh = _local(f, exponent, frame)
        # At most 8e18 for either radius squared, below the signed int64 limit.
        if max(abs(a).max() for a in (self._ml, self._mh, self._fl, self._fh)) > 2_000_000_000:
            self._unsupported = "scale_range"
            return
        self._boxes = []
        for angle in self._angles:
            lo, hi = _rotate(self._ml, self._mh, self._orientation*angle)
            self._boxes.append((lo.min((0, 1)), hi.max((0, 1))))
        self._fixed_box = self._fl.min(1), self._fh.max(1)
        extent = np.maximum(abs(self._ml), abs(self._mh)).reshape(-1, 3)
        r2 = extent[:, 0]**2 + extent[:, 2]**2
        r = np.sqrt(r2).astype(np.int64)
        r += r*r < r2
        if np.any(r*r < r2):
            raise ArithmeticError("invalid upper radius")
        y = self._mh[..., 1].ravel()
        self._r, self._y = r, y
        centres = (self._fl+self._fh).mean(1)
        self._table = []
        supports = set()
        # Fine slope spacing for axial clearances. Failure to separate on
        # this finite set only means the more precise check is needed.
        slopes = [(i*_S//32, _S) for i in range(33)]
        slopes.extend([(_S, _S//2), (_S, _S//4), (_S, 0)])
        for k, b in slopes:
            a, c = _horizontal(centres, k)
            if np.any(a*a+c*c > k*k):
                raise ArithmeticError("invalid projection direction")
            g = _minimum(self._fl, self._fh, a, b, c)
            h = k*r+b*y
            supports.add(int(h.argmax()))
            self._table.append((g-h.max(), b, _ceil_root(k*k+b*b)))
        self._supports = sorted(supports)
        # Dominated pairs cannot maximize k*r + b*y for k,b >= 0.
        ids = np.lexsort((-r, -y))
        front = ids[r[ids] > np.r_[-1, np.maximum.accumulate(r[ids])[:-1]]]
        self._front = r[front], y[front]

    def _ends(self, travel):
        fl, fh = self._fixed_box
        shift = [0, math.ceil(Fraction(travel)/Fraction(self._unit)), 0]
        return [max(0, int(np.maximum(fl-hi, lo-shift-fh).max(1).min()))
                for lo, hi in self._boxes]

    def _unknown(self, reason):
        return dict(status="unknown", reason=reason, lower_bound=None, sample=None)

    def batch(self, travels):
        """Sufficient coarse test only. No hit can be inferred from unknown."""
        ds = _array(travels, (None,))
        reason = self._unsupported
        minimum = None
        if not reason and min(self._ends(self._cap)) < self._target:
            reason = "translation_envelope"
        if not reason:
            need = np.full(len(self._owners), 1 << 31, dtype=np.int64)
            for offset, b, norm in self._table:
                if b:
                    np.minimum(need, -((offset-self._target*norm)//b), out=need)
                else:
                    need[offset >= self._target*norm] = 0
            threshold = max(0, int(need.max()))*self._unit
            if threshold <= self._cap:
                minimum = threshold
            else:
                reason = "no_sufficient_threshold"
        passed = (np.zeros(len(ds), bool) if minimum is None else
                  (ds >= minimum) & (ds <= self._cap))
        return dict(clear_from=minimum, max_travel=self._cap, reason=reason,
                    status=np.where(passed, "clear", "unknown").tolist())

    def check_path(self, path):
        """Accept a signed [angle,extension] plateau or a direct unextended turn."""
        keys = _array(path, (None, 2)).tolist()
        a, b = self._angles
        if keys == [[a, 0], [b, 0]]:
            return self.check(0.)
        if len(keys) == 4:
            d = keys[1][1]
            if keys == [[a, 0], [a, d], [b, d], [b, 0]]:
                return self.check(d)
        return self._unknown("unsupported_path")

    def _sample(self, travel, values):
        i, v, j, e, numerator, angle = values
        if (not all(type(x) is int for x in values[:5]) or
                not 0 <= i < len(self._ml) or not 0 <= v < 3 or
                not 0 <= j < len(self._fl) or not 0 <= e < 3 or
                not 0 <= numerator <= _W or type(angle) is not float or
                not min(self._angles) <= angle <= max(self._angles)):
            raise ValueError("invalid sample")
        lo, hi = _rotate(self._ml[i, v], self._mh[i, v], self._orientation*angle)
        lo[1] -= math.ceil(Fraction(travel)/Fraction(self._unit))
        hi[1] -= math.floor(travel/self._unit)
        def edge(points):
            return (_W-numerator)*points[j, e]+numerator*points[j, (e+1)%3]
        fl, fh = edge(self._fl)//_W, -((-edge(self._fh))//_W)
        lengths = np.maximum(abs(lo-fh), abs(hi-fl))
        upper = _ceil_root(sum(int(x)**2 for x in lengths))*self._unit
        group, row = self._owners[j]
        return dict(angle=angle, moving_triangle=i, vertex=v, group=group, triangle=row,
                    edge=e, edge_fraction=numerator/_W, distance_upper=upper)

    def _coarse(self, travel):
        ticks = math.floor(travel/self._unit)
        # The opposite axial direction is useful when the fixed face lies
        # ahead of the part. Its separation decreases as pull grows, so this
        # additional bound belongs only to individual checks, not batch().
        far = math.ceil(Fraction(travel)/Fraction(self._unit))
        axial = self._ml[..., 1].min()-far-self._fixed_box[1][:, 1]
        lower = np.maximum(axial, 0)
        for offset, b, norm in self._table:
            np.maximum(lower, (offset+b*ticks)//norm, out=lower)
        return lower

    def _finish(self, travel, lower, directions, values, *, replay=False):
        r, y = (self._r, self._y) if replay else self._front
        ticks = math.floor(travel/self._unit)
        if len(directions) > _LIMIT:
            raise ValueError("too many directions")
        for j, a, b, c, k in directions:
            if (not all(type(x) is int for x in (j, a, b, c, k)) or
                    not 0 <= j < len(lower) or not 0 <= b <= _S or not 0 <= k <= _S
                    or not k+b or a*a+c*c > k*k):
                raise ValueError("invalid direction")
            lo, hi = self._fl[j], self._fh[j]
            g = (a*(lo if a >= 0 else hi)[:, 0] + b*lo[:, 1] +
                 c*(lo if c >= 0 else hi)[:, 2]).min()
            h = (k*r+b*y).max()
            lower[j] = max(lower[j], (g-h+b*ticks)//_ceil_root(k*k+b*b))
        ends = self._ends(travel)
        turn = int(lower.min())
        floor = min(*ends, turn)
        sample = self._sample(travel, values) if values is not None else None
        status, reason, bound = "unknown", "turn_envelope", None
        if floor >= self._target:
            exact = Fraction(floor)*Fraction(self._unit) - Fraction(self._error)
            bound = float(exact)
            if bound > exact:
                bound = math.nextafter(bound, -math.inf)
            status, reason = "clear", None
        elif min(ends) < self._target:
            reason = "translation_envelope"
        if sample:
            upper = Fraction(sample["distance_upper"])
            if upper < floor*self._unit:
                raise ArithmeticError("inconsistent distance bounds")
            if upper+Fraction(self._error) < Fraction(self._margin):
                status, reason = "hit", "sample_inside_margin"
            elif status == "unknown" and upper-Fraction(self._error) <= self._margin:
                reason = "distance_uncertainty"
        return dict(status=status, reason=reason, travel=travel, margin=self._margin,
                    error=self._error, lower_bound=bound, sample=sample,
                    proof=dict(unit=self._unit, end_ticks=ends, turn_ticks=turn,
                               directions=directions, sample_inputs=values))

    def check(self, travel):
        """Bound all three segments. A hit is witnessed on the constant turn."""
        d = _array(travel, ()).item()
        if self._unsupported or not 0 <= d <= self._cap:
            return self._unknown(self._unsupported or "travel_range")
        lower = self._coarse(d)
        ids = np.argsort(lower, kind="stable")[:_LIMIT]
        m = (self._ml.reshape(-1, 3)[self._supports]+self._mh.reshape(-1, 3)[self._supports])*.5
        f = (self._fl[ids]+self._fh[ids])*.5
        normals, sample = _propose(m, f, d/self._unit, self._orientation, self._angles)
        directions = [[int(j), *row] for j, row in zip(ids, normals)]
        values = None
        if sample is not None:
            i, j, e, w, angle = sample
            values = [*divmod(self._supports[i], 3), int(ids[j]), e, w, angle]
        return self._finish(d, lower, directions, values)

    def verify(self, travel, result):
        """Replay a detailed result without running the candidate search."""
        try:
            d = _array(travel, ()).item()
            if self._unsupported or not 0 <= d <= self._cap:
                return False
            p = result["proof"]
            actual = self._finish(d, self._coarse(d), p["directions"],
                                  p["sample_inputs"], replay=True)
            return (json.dumps(actual, sort_keys=True, allow_nan=False) ==
                    json.dumps(result, sort_keys=True, allow_nan=False))
        except (KeyError, TypeError, ValueError, IndexError, ArithmeticError):
            return False


def example():
    """A rigid tab passes a stop midway through a quarter turn about Z."""
    m = [[[4, 0, 0], [3.75, -.1, 0], [3.75, .1, 0]]]
    x = math.sqrt(8.)
    f = {"stop": [[[x, x, 0], [x+.5, x, 0], [x, x+.5, 0]]]}
    check = AxialSweep(m, f, axis=[0, 0, 1], pivot=[0, 0, 0], direction=[0, 0, 1],
                       angles=[0, 90], max_travel=.5, margin=.1, error=.0001)
    ds = [0., .1, .25, .5]
    rows = [check.check(d) for d in ds]
    return dict(moving=m, obstacles=f, travels=ds, batch=check.batch(ds), checks=rows,
                verified=[check.verify(d, r) for d, r in zip(ds, rows)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(example(), indent=2, allow_nan=False))
