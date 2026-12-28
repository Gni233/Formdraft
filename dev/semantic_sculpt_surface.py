"""Source-independent local displacement. Input coordinates and distances share units.

Only explicit offsets are supported inside Blender without SciPy. No anatomical
labels are inferred. Inspect intersections and contacts separately after applying.
"""
from numbers import Integral, Real

import numpy as np


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def _mesh(points, triangles):
    p = np.asarray(points, dtype=float)
    t = np.asarray(triangles)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        raise ValueError("expected finite Nx3 coordinates")
    if (t.ndim != 2 or t.shape[1] != 3 or not len(t) or t.dtype.kind not in "iu"
            or t.min() < 0 or t.max() >= len(p)):
        raise ValueError("expected valid Mx3 integer triangles")
    t = t.astype(np.intp, copy=False)
    edges = np.sort(np.stack((t, np.roll(t, -1, axis=1)), axis=2).reshape(-1, 2), axis=1)
    edges, count = np.unique(edges, axis=0, return_counts=True)
    if (count > 2).any():
        raise ValueError("nonmanifold edges, separate or repair the skin first")
    a, b, c = p[t].transpose(1, 0, 2)
    norms = np.linalg.norm(np.cross(b-a, c-a), axis=1)
    if (norms <= 1.e-12*np.maximum.reduce([_dot(b-a, b-a), _dot(c-b, c-b), _dot(a-c, a-c)])).any():
        raise ValueError("degenerate triangle")
    return p, t, edges, count


def _field(x, shape):
    a = np.asarray(x, dtype=float)
    if a.shape != shape or not np.isfinite(a).all():
        raise ValueError("expected one finite displacement vector per vertex")
    return a


def _mask(x, n):
    a = np.asarray(x)
    if a.shape != (n,) or a.dtype.kind != "b":
        raise ValueError("expected one boolean per vertex")
    return a.copy()


def _positive(x):
    return isinstance(x, Real) and not isinstance(x, bool) and np.isfinite(x) and x > 0


def _fade(p, edges, count, support, protected, pin_rings, fade):
    if not _positive(fade):
        raise ValueError("positive fade distance required")
    if not isinstance(pin_rings, Integral) or isinstance(pin_rings, bool) or pin_rings < 0:
        raise ValueError("expected a non-negative integer number of pin rings")
    allowed = _mask(support, len(p))
    fixed = _mask(protected, len(p))
    fixed[edges[count == 1]] = True
    i, j = edges.T
    for _ in range(pin_rings):
        fixed[edges[fixed[i] != fixed[j]]] = True
    fixed |= ~allowed
    # Edge-path distances from locks, truncated at the requested fade radius.
    length = np.linalg.norm(p[i]-p[j], axis=1)
    distance = np.where(fixed, 0., float(fade))
    frontier = fixed
    while frontier.any():
        active = (frontier[i] | frontier[j]) & (~fixed[i] | ~fixed[j])
        a, b = edges[active].T
        z = length[active]
        prev = distance.copy()
        np.minimum.at(distance, a, prev[b]+z)
        np.minimum.at(distance, b, prev[a]+z)
        frontier = distance < prev
    u = distance / fade
    return u*u*(3.-2.*u)


def _minimum(linear, quadratic):
    """Minimum of 1 + b t + a t² on the closed interval [0, 1]."""
    end = np.minimum(1., 1.+linear+quadratic)
    inner = (quadratic > 0) & (linear < 0) & (-linear < 2.*quadratic)
    end[inner] = 1.-linear[inner]**2/(4.*quadratic[inner])
    return end


def _audit(p, t, edges, d):
    i, j = edges.T
    e, g = p[i]-p[j], d[i]-d[j]
    den = _dot(e, e)
    b, a = 2.*_dot(e, g)/den, _dot(g, g)/den
    low = np.sqrt(max(0., float(_minimum(b, a).min())))
    high = np.sqrt(max(1., float((1.+b+a).max())))
    i, j, k = t.T
    e1, e2 = p[j]-p[i], p[k]-p[i]
    g1, g2 = d[j]-d[i], d[k]-d[i]
    n = np.cross(e1, e2)
    den = _dot(n, n)
    b = _dot(n, np.cross(e1, g2)+np.cross(g1, e2))/den
    a = _dot(n, np.cross(g1, g2))/den
    return dict(moved=int(np.count_nonzero(d.any(axis=1))),
                max_displacement=float(np.linalg.norm(d, axis=1).max()),
                edge_min=float(low), edge_max=float(high),
                projected_area_min=float(_minimum(b, a).min()))


def audit_offsets(points, triangles, offsets):
    """Closed-interval edge and signed projected area extrema under p+t*d."""
    p, t, edges, _ = _mesh(points, triangles)
    return _audit(p, t, edges, _field(offsets, p.shape))


def protected_offsets(points, triangles, offsets=None, *, support, protected, fade,
                      max_displacement, pin_rings=1, edge_bounds=(.65, 1.35),
                      min_projected_area=.55, fair_length=None, mirror=None):
    """Return an Nx3 array to add to original points with a single weight in [0,1].

    Supply either authored per-vertex offsets or a fair_length, never both.
    The support is explicit on each skin component. Exclude adjacent layers
    from support. Open edges and protected vertices are locked with their
    requested neighbourhood, followed by a smooth fade. Limits are trial
    guards, not universal character quality thresholds. Optional mirror[i] is
    the source-declared counterpart of i or i itself. It synchronizes only
    the fade mask, taking the more restrictive side. It never mirrors vectors.
    """
    if (offsets is None) == (fair_length is None):
        raise ValueError("choose either an authored field or fair_length")
    if not _positive(max_displacement) or not _positive(min_projected_area) or min_projected_area > 1:
        raise ValueError("positive displacement limit and projected area in (0, 1] required")
    lo, hi = edge_bounds
    if not (_positive(lo) and _positive(hi) and lo <= 1 <= hi):
        raise ValueError("positive edge bounds must bracket 1")
    p, t, edges, count = _mesh(points, triangles)
    w = _fade(p, edges, count, support, protected, pin_rings, fade)
    if mirror is not None:
        pair = np.asarray(mirror)
        if (pair.shape != (len(p),) or pair.dtype.kind not in "iu"
                or pair.min() < 0 or pair.max() >= len(p)
                or not np.array_equal(pair[pair], np.arange(len(p)))):
            raise ValueError("expected in-range mutual mirror indices")
        w = np.minimum(w, w[pair])
    if not np.any(w) or np.any((w > 0) & (np.bincount(t.ravel(), minlength=len(p)) == 0)):
        raise ValueError("empty or isolated active support")
    if offsets is not None:
        d = w[:, None]*_field(offsets, p.shape)
    else:
        if __package__:
            from .surface_fair import fair_offsets
        else:
            from surface_fair import fair_offsets
        d = fair_offsets(p, t, w, length=fair_length)
    report = _audit(p, t, edges, d)
    if (not all(np.isfinite(v) for v in report.values()) or report["max_displacement"] > max_displacement
            or report["edge_min"] < lo or report["edge_max"] > hi
            or report["projected_area_min"] < min_projected_area):
        raise ValueError(f"local displacement rejected, no rescaling: {report}")
    return d
