"""Pigment along a rest polyline. Standard library only. Geometry and arc lengths in mm."""
from bisect import bisect_right
from copy import copy
from dataclasses import dataclass
from math import dist, isfinite
from typing import NamedTuple, Tuple

Vec3 = Tuple[float, float, float]


def _number(x):
    if isinstance(x, (bool, str, bytes)):
        raise ValueError("expected a finite number")
    x = float(x)
    if not isfinite(x):
        raise ValueError("expected a finite number")
    return x


def _triple(values):
    xyz = tuple(_number(x) for x in values)
    if len(xyz) != 3:
        raise ValueError("expected exactly three components")
    return xyz


def _mix(a, b, t):
    return tuple((1 - t) * x + t * y for x, y in zip(a, b))


class Sample(NamedTuple):
    xyz_mm: Vec3
    s_mm: float  # Original rest arc measured from the root, even after resampling.


class RestCurve:
    """Root identity is mandatory. Public sample lists follow the supplied point order."""

    __slots__ = ("_points", "_arc", "_root_at")

    def __init__(self, points_mm, *, root_at):
        if root_at not in ("first", "last"):
            raise ValueError("root_at must be 'first' or 'last'")
        points = tuple(map(_triple, points_mm))
        if len(points) < 2:
            raise ValueError("a strand requires at least two points")
        if root_at == "last":
            points = points[::-1]
        arc = [0.]
        for a, b in zip(points, points[1:]):
            arc.append(arc[-1] + dist(a, b))
        if not 0 < arc[-1] < float("inf"):
            raise ValueError("rest length must be finite and positive")
        self._root_at = root_at
        self._points = points
        self._arc = tuple(arc)

    @property
    def root_at(self):
        return self._root_at

    @property
    def length_mm(self):
        return self._arc[-1]

    def _ordered(self, sequence):
        return sequence if self.root_at == "first" else sequence[::-1]

    def vertices(self):
        """One record per original point, including coincident neighbours."""
        return self._ordered(tuple(map(Sample, self._points, self._arc)))

    def at(self, s_mm):
        """Locate a material station by distance from the root in the rest pose."""
        s = _number(s_mm)
        if not 0 <= s <= self.length_mm:
            raise ValueError("station outside strand")
        i = bisect_right(self._arc, s) - 1
        if self._arc[i] == s:
            return Sample(self._points[i], s)
        t = (s - self._arc[i]) / (self._arc[i + 1] - self._arc[i])
        return Sample(_mix(self._points[i], self._points[i + 1], t), s)

    def resample(self, count):
        """Uniform rest-arc stations. Keep s_mm instead of measuring the new chords."""
        if type(count) is not int or count < 2:
            raise ValueError("count must be an integer of at least two")
        return self._ordered(tuple(self.at(self.length_mm * (i / (count - 1)))
                                   for i in range(count)))

    def cut_to(self, keep_mm):
        """Keep the root-side prefix. The supplied curve remains untouched."""
        s = _number(keep_mm)
        if not 0 < s <= self.length_mm:
            raise ValueError("cut requires a positive length no greater than the original")
        i = bisect_right(self._arc, s)
        # Preserve exact material distances. Remeasuring the new endpoint can flip
        # a hard boundary by a single floating-point increment on diagonal cuts.
        kept = copy(self)
        kept._points = self._points[:i]
        kept._arc = self._arc[:i]
        if self._arc[i - 1] != s:
            kept._points += (self.at(s).xyz_mm,)
            kept._arc += (s,)
        return kept


@dataclass(frozen=True)
class RootBand:
    """Solid root span followed by a smooth feather, both in the same unit."""
    unit: str
    span: float
    feather: float = 0.

    def __post_init__(self):
        if self.unit not in ("mm", "fraction"):
            raise ValueError("unit must be 'mm' or 'fraction'")
        for key in ("span", "feather"):
            x = _number(getattr(self, key))
            if x < 0 or (self.unit == "fraction" and x > 1):
                raise ValueError("length must be nonnegative, fraction between 0 and 1")
            object.__setattr__(self, key, x)

    def freeze(self, curve):
        """Use before cutting to retain the original physical boundary of a fraction band."""
        if self.unit == "mm":
            return self
        return RootBand("mm", self.span * curve.length_mm, self.feather * curve.length_mm)

    def weight(self, curve, s_mm):
        """Root weight, 0 for shaft pigment and 1 for root pigment."""
        s = _number(s_mm)
        if not 0 <= s <= curve.length_mm:
            raise ValueError("station outside strand")
        if self.span == self.feather == 0:
            return 0.
        scale = curve.length_mm if self.unit == "fraction" else 1.
        remaining = s - self.span * scale
        if remaining <= 0:
            return 1.
        width = self.feather * scale
        if remaining >= width:
            return 0.
        t = remaining / width
        return (1 - t)**2 * (1 + 2 * t)

    def paint(self, curve, root_rgb, shaft_rgb, *, samples=None):
        """Linear RGB interpolation. No display transform or light response."""
        root, shaft = _triple(root_rgb), _triple(shaft_rgb)
        if min(root + shaft) < 0:
            raise ValueError("linear pigment values cannot be negative")
        records = curve.vertices() if samples is None else samples
        return tuple(_mix(shaft, root, self.weight(curve, p.s_mm)) for p in records)
