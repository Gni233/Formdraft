"""Bounded silhouette optimization on a native triangulated surface, Z up.

A target is a linear combination of measured section extrema. All dimensions
and y_max use the input units. The camera's horizontal axis is (cos,sin,0).
The optimizer receives no holdout observations. Use measure() afterwards.
"""
from dataclasses import dataclass
import math
import numpy as np

if __package__:
    from .semantic_sculpt_surface import _audit, _field, _mask, _mesh, _positive
else:
    from semantic_sculpt_surface import _audit, _field, _mask, _mesh, _positive


@dataclass(frozen=True)
class Target:
    name: str
    terms: tuple  # ((kind, station, multiplier), ...)
    interval: tuple
    sigma: float
    relative: bool = False  # interval around the undeformed reading
    hard: bool = False      # refuse to return a displacement outside the interval


@dataclass(frozen=True)
class Group:
    name: str
    angle: float
    source: str  # reference, design, preserve
    targets: tuple
    y_max: float = None  # optional world-Y clipping plane, e.g. exclude neck
    weight: float = 1.
    track_z: int = None  # section offset follows the Z change of this native point


def _axis(theta):
    if not math.isfinite(theta):
        raise ValueError("nonfinite angle")
    a = math.radians(theta)
    return (round(math.cos(a), 15), round(math.sin(a), 15))


def _check(groups, blind):
    if not groups or len({g.name for g in groups}) != len(groups):
        raise ValueError("expected uniquely named nonempty groups")
    for theta in blind:
        _axis(theta)
    for g in groups:
        _axis(g.angle)
        if any(abs(math.remainder(g.angle-x, 180.)) < 1.e-7 for x in blind):
            raise ValueError("blind angle in objective: " + g.name)
        if (not g.name or not _positive(g.weight) or not g.targets
                or g.source not in {"reference", "design", "preserve"}
                or (g.y_max is not None and not math.isfinite(g.y_max))
                or len({t.name for t in g.targets}) != len(g.targets)):
            raise ValueError("invalid group")
        for t in g.targets:
            lo, hi = t.interval
            if (not t.name or not t.terms or not _positive(t.sigma) or lo > hi
                    or math.isnan(lo) or math.isnan(hi)
                    or not (math.isfinite(lo) or math.isfinite(hi))):
                raise ValueError("invalid target " + t.name)
            for op, at, scale in t.terms:
                if (op not in {"width", "left", "right", "bottom", "top"}
                        or not math.isfinite(at) or not math.isfinite(scale) or scale == 0):
                    raise ValueError("invalid section term")


class _Bank:
    """Compile candidate triangles once. Recompute intersections on every trial.

    Each section hits two edges of each crossing triangle. Clipping happens on
    the resulting segment, including an exact intersection with y_max.
    """
    def __init__(self, p, tri, extent, groups):
        keys = {}
        rows, cols, values = [], [], []
        n = 0
        for g in groups:
            for t in g.targets:
                for kind, at, factor in t.terms:
                    vertical = kind in ("bottom", "top")
                    if g.track_z is not None and (vertical or type(g.track_z) is not int
                                                  or not 0 <= g.track_z < len(p)):
                        raise ValueError("track_z needs a valid vertex and horizontal cuts")
                    key = (vertical, g.angle, g.y_max, at, g.track_z)
                    j = keys.setdefault(key, len(keys))
                    for ix, sign in {"bottom": [(0, 1)], "top": [(1, 1)],
                                     "left": [(0, 1)], "right": [(1, 1)],
                                     "width": [(1, 1), (0, -1)]}[kind]:
                        rows.append(n)
                        cols.append(2*j+ix)
                        values.append(factor*sign)
                n += 1
        self.count = n
        self.labels = tuple(keys)
        self.linear = np.array(rows), np.array(cols), np.array(values)
        self.batches = []
        for vertical, angle, cap in dict.fromkeys(k[:3] for k in keys):
            c, s = _axis(angle)
            if vertical:
                h = p[:, 0]*c + p[:, 1]*s
                e = extent[:, 0]*abs(c) + extent[:, 1]*abs(s)
            else:
                h, e = p[:, 2], extent[:, 2]
            candidates = tri
            if cap is not None:
                candidates = tri[(p[:, 1]-extent[:, 1])[tri].min(axis=1) <= cap]
            low = (h-e)[candidates].min(axis=1)
            high = (h+e)[candidates].max(axis=1)
            faces, ids = [], []
            for key, index in keys.items():
                if key[:3] != (vertical, angle, cap):
                    continue
                pad = 0. if key[4] is None else extent[key[4], 2]
                selected = (low <= key[3]+pad) & (high >= key[3]-pad)
                faces.append(candidates[selected])
                ids.append(np.full(len(faces[-1]), index, dtype=np.int32))
            self.batches.append((vertical, c, s, cap, np.vstack(faces), np.concatenate(ids)))
        self.level = np.array([k[3] for k in keys], dtype=float)
        self.tracking = [(j, k[4], p[k[4], 2]) for k, j in keys.items() if k[4] is not None]

    def read(self, p):
        levels = self.level.copy()
        for j, point, h0 in self.tracking:
            levels[j] += p[point, 2]-h0
        limits = np.empty((len(self.labels), 2))
        limits[:, 0], limits[:, 1] = np.inf, -np.inf
        for vertical, c, s, cap, tri, ids in self.batches:
            horizontal = c*p[:, 0]+s*p[:, 1]
            h, u = (horizontal, p[:, 2]) if vertical else (p[:, 2], horizontal)
            under = h[tri] < levels[ids, None]
            # Identify the odd vertex on one side of the cutting plane.
            code = under[:, 0]+2*under[:, 1]+4*under[:, 2]
            hit = (code > 0) & (code < 7)
            row = np.flatnonzero(hit)
            j = np.array([0, 0, 1, 2, 2, 1, 0, 0])[code[hit]]
            i, a, b = tri[row, j], tri[row, (j+1)%3], tri[row, (j+2)%3]
            slot = ids[hit]
            num = levels[slot]-h[i]
            f, g = num/(h[a]-h[i]), num/(h[b]-h[i])
            left, right = u[i]+f*(u[a]-u[i]), u[i]+g*(u[b]-u[i])
            if cap is not None:
                y = p[:, 1]
                ya, yb = y[i]+f*(y[a]-y[i]), y[i]+g*(y[b]-y[i])
                ia, ib = ya <= cap, yb <= cap
                cross = ia ^ ib
                at = left[cross]+(right[cross]-left[cross])*(cap-ya[cross])/(yb[cross]-ya[cross])
                left[cross] = np.where(ia[cross], left[cross], at)
                right[cross] = np.where(ib[cross], right[cross], at)
                keep = ia | ib
                slot, left, right = slot[keep], left[keep], right[keep]
            np.minimum.at(limits[:, 0], slot, np.minimum(left, right))
            np.maximum.at(limits[:, 1], slot, np.maximum(left, right))
        if not np.isfinite(limits).all():
            i = np.flatnonzero(~np.isfinite(limits).all(axis=1))[0]
            raise ValueError("empty section, refusing extrapolation: " + str(self.labels[i]))
        rows, cols, weights = self.linear
        return np.bincount(rows, weights=weights*limits.ravel()[cols], minlength=self.count)


def measure(points, triangles, groups, *, reference_points=None):
    """Read projected metrics. Supply the undeformed host when tracking a moving cut."""
    groups = tuple(groups)
    _check(groups, ())
    p, tri, _, _ = _mesh(points, triangles)
    rest = p if reference_points is None else _field(reference_points, p.shape)
    vals = iter(_Bank(rest, tri, abs(p-rest), groups).read(p))
    return {g.name: {t.name: float(next(vals)) for t in g.targets} for g in groups}


def _signed_error(v, lo, hi):
    return v-np.clip(v, lo, hi)


def _report(groups, base, end, lower, upper, scales, issues):
    data = {}
    n = 0
    for g in groups:
        rec = {}
        a, b = np.zeros(2)
        for t in g.targets:
            i = n
            n += 1
            v = np.array([base[i], end[i]])
            r = _signed_error(v, lower[i], upper[i])
            a += (r[0]*scales[i])**2
            b += (r[1]*scales[i])**2
            if t.hard and abs(r[1]) > 1.e-8*max(1., t.sigma):
                issues.append(g.name+"/"+t.name)
            rec[t.name] = dict(before=float(v[0]), after=float(v[1]),
                               limits=[float(x) if np.isfinite(x) else None for x in (lower[i], upper[i])],
                               residual=r.tolist(), sigma=float(t.sigma), hard=t.hard)
        data[g.name] = dict(angle=float(g.angle), source=g.source, weight=float(g.weight),
                            sumsq=[float(a), float(b)], terms=rec)
    return data


class _Normals:
    """Compare local changes of unit normals across shared edges, not absolute curvature."""
    def __init__(self, p, tri, active):
        u = tri.ravel()
        v = np.roll(tri, -1, axis=1).ravel()
        keys = np.minimum(u, v)*len(p)+np.maximum(u, v)
        order = keys.argsort()
        indices = np.flatnonzero(np.diff(keys[order]) == 0)
        pair = np.column_stack((order[indices], order[indices+1]))//3
        keep = active[tri].any(axis=1)[pair].any(axis=1)
        faces, index = np.unique(pair[keep].ravel(), return_inverse=True)
        self.tri = tri[faces]
        self.i, self.j = index.reshape(-1, 2).T
        self.ref = self._unit(p)

    def _unit(self, p):
        a, b, c = p[self.tri].transpose(1, 0, 2)
        n = np.cross(b-a, c-a)
        return n/np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1.e-30)

    def values(self, p):
        if not len(self.i):
            return np.zeros(1)
        dn = self._unit(p)-self.ref
        return np.linalg.norm(dn[self.i]-dn[self.j], axis=1)

    def penalties(self, p):
        d = self.values(p)
        return np.array([np.mean(d**4)**.25, np.mean(d**8)**.125])

    def report(self, p):
        d = self.values(p)
        r4, r8 = self.penalties(p)
        return dict(pairs=len(self.i), rms4=float(r4), rms8=float(r8),
                    p99=float(np.percentile(d, 99)), peak=float(d.max()))


def normal_change(points, triangles, offsets, active):
    """Dimensionless variation of normal deltas over a fixed evaluation mask."""
    p, tri, _, _ = _mesh(points, triangles)
    return _Normals(p, tri, _mask(active, len(p))).report(p+_field(offsets, p.shape))


def solve(points, triangles, groups, *, bounds, protected, max_displacement,
          blind_angles, basis=None, displacement=None, regularization=.1,
          start=None, max_nfev=80, edge_bounds=(.65, 1.35), min_projected_area=.55,
          normal_sigma=None):
    """Fit bounded coefficients. A failed guard returns d=None and attempted report.

    Basis has shape K×N×3. Alternatively displacement(x) must be deterministic,
    return N×3, map zero to zero and preserve every locked point. Missing
    sections and malformed inputs raise ValueError, never a fabricated reading.
    """
    from scipy.optimize import least_squares
    groups, blind_angles = tuple(groups), tuple(blind_angles)
    _check(groups, blind_angles)
    if (basis is None) == (displacement is None):
        raise ValueError("choose one basis or a displacement callback")
    p, tri, edges, _ = _mesh(points, triangles)
    fixed = _mask(protected, len(p))
    lo, hi = (np.asarray(v, dtype=float) for v in bounds)
    if (lo.ndim != 1 or not len(lo) or lo.shape != hi.shape
            or not np.isfinite([lo, hi]).all() or (lo >= hi).any()
            or (lo > 0).any() or (hi < 0).any()):
        raise ValueError("finite coefficient bounds must contain zero")
    initial = np.zeros_like(lo) if start is None else np.array(start, dtype=float)
    if (initial.shape != lo.shape or not np.isfinite(initial).all()
            or (initial < lo).any() or (initial > hi).any()):
        raise ValueError("starting coefficients outside bounds")
    if (not _positive(max_displacement) or not _positive(min_projected_area)
            or not _positive(regularization) or min_projected_area > 1.
            or not all(_positive(x) for x in edge_bounds)
            or not edge_bounds[0] <= 1. <= edge_bounds[1]):
        raise ValueError("invalid geometric guard or regularization")
    if basis is not None:
        b = np.asarray(basis, dtype=float)
        if b.shape != (len(lo), *p.shape) or not np.isfinite(b).all():
            raise ValueError("expected KxNx3 finite basis")
        if np.any(b[:, fixed]):
            raise ValueError("basis moves protected vertices")
        extent = np.einsum('i,ijk->jk', np.maximum(-lo, hi), abs(b))
        def delta(x):
            return np.einsum('i,ijk->jk', x, b)
    else:
        extent = np.full_like(p, max_displacement)
        extent[fixed] = 0.
        def delta(x):
            d = _field(displacement(x.copy()), p.shape).copy()
            if np.any(d[fixed]):
                raise ValueError("callback moves protected vertices")
            if np.max(np.abs(d)) > max_displacement:
                raise ValueError("callback exceeded section search domain")
            return d
        if delta(np.zeros_like(lo)).any() or not np.array_equal(delta(initial), delta(initial)):
            raise ValueError("callback must be deterministic with zero rest offset")
    bank = _Bank(p, tri, extent, groups)
    base = bank.read(p)
    targets = [t for g in groups for t in g.targets]
    rel = np.array([t.relative for t in targets])*base
    lower, upper = np.asarray([t.interval for t in targets], dtype=float).T + rel
    scales = np.asarray([math.sqrt(g.weight/len(g.targets))/t.sigma
                         for g in groups for t in g.targets])
    reg = math.sqrt(regularization)/(hi-lo)

    if normal_sigma is not None and not _positive(normal_sigma):
        raise ValueError("positive normal-change scale required")
    normals = _Normals(p, tri, ~fixed)

    def residual(x):
        candidate = p+delta(x)
        err = _signed_error(bank.read(candidate), lower, upper)
        variation = [] if normal_sigma is None else normals.penalties(candidate)/normal_sigma
        return np.concatenate((err*scales, reg*x, variation))

    opt = least_squares(residual, initial, bounds=(lo, hi), method='dogbox',
                        max_nfev=max_nfev, ftol=1.e-7, xtol=1.e-7, gtol=1.e-7)
    x = opt.x
    d = delta(x)
    if not np.array_equal(d, delta(x)):
        raise ValueError("nondeterministic result")
    end = bank.read(p+d)
    issues = []
    if not opt.success:
        issues.append("not converged")
    if (x < lo).any() or (x > hi).any() or not np.isfinite(x).all():
        issues.append("coefficient bounds")
    if d[fixed].any():
        issues.append("protected vertices")
    audit = _audit(p, tri, edges, d)
    if not np.isfinite(list(audit.values())).all():
        issues.append("nonfinite audit")
    if audit["max_displacement"] > max_displacement:
        issues.append("max_displacement")
    if audit["edge_min"] < edge_bounds[0] or audit["edge_max"] > edge_bounds[1]:
        issues.append("edge_bounds")
    if audit["projected_area_min"] < min_projected_area:
        issues.append("projected_area")
    metrics = _report(groups, base, end, lower, upper, scales, issues)
    report = dict(accepted=not issues, failures=issues, groups=metrics, audit=audit,
                  normal_change=normals.report(p+d), normal_sigma=normal_sigma,
                  initial=initial.tolist(), coeff=x.tolist(), bounds=[lo.tolist(), hi.tolist()],
                  limits=dict(max_displacement=max_displacement, edge_bounds=list(edge_bounds),
                              min_projected_area=min_projected_area),
                  blind_angles=list(blind_angles), locked=int(fixed.sum()),
                  regularization=float(regularization), penalty=float(np.sum((reg*x)**2)),
                  nfev=opt.nfev, status=int(opt.status), message=str(opt.message))
    return dict(d=d if not issues else None, coeff=x, report=report)
