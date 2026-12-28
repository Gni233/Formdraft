"""Local surface fairing on a triangle mesh using one fixed cotangent operator."""
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve


def fair_offsets(points, triangles, freedom, *, length):
    """Return offsets, in the input units, for a soft, pinned local edit.

    The operator and lumped barycentric areas use the original positions.
    A vertex with freedom zero is fixed. Open mesh boundaries and their
    immediate neighbours should be pinned to keep silhouette edges intact.
    The caller must check thickness, orientation and intersections afterwards.
    """
    p = np.asarray(points, dtype=float)
    t = np.asarray(triangles)
    w = np.asarray(freedom, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        raise ValueError("expected finite xyz coordinates")
    n = len(p)
    if (t.ndim != 2 or t.shape[1] != 3 or not len(t) or t.dtype.kind not in "iu"
            or t.min() < 0 or t.max() >= n):
        raise ValueError("expected valid integer triangle indices")
    if w.shape != (n,) or not np.all((0 <= w) & (w <= 1)):
        raise ValueError("one freedom in [0, 1] per vertex")
    if not np.isfinite(length) or length <= 0:
        raise ValueError("length must be positive and finite")
    t = t.astype(np.intp, copy=False)
    v = p[t]
    e = np.roll(v, -1, axis=1) - v
    area2 = np.linalg.norm(np.cross(e[:, 0], e[:, 1]), axis=1)
    if np.any(area2 <= 1e-12 * np.max(np.sum(e * e, axis=2), axis=1)):
        raise ValueError("degenerate triangle")
    mass = np.bincount(t.ravel(), np.repeat(area2 / 6, 3), minlength=n)
    free = np.flatnonzero(w > 0)
    out = np.zeros_like(p)
    if not len(free):
        return out
    if (mass[free] == 0).any():
        raise ValueError("isolated free vertex")

    # Edge opposite each corner receives half the cotangent at that corner.
    half = -np.sum(e * np.roll(e, 1, axis=1), axis=2) / (2 * area2[:, None])
    i = np.roll(t, -1, axis=1).ravel()
    j = np.roll(t, 1, axis=1).ravel()
    adj = sparse.csr_matrix((half.ravel(), (i, j)), shape=(n, n))
    adj = adj + adj.T
    lap = sparse.diags(np.asarray(adj.sum(axis=1)).ravel()) - adj

    # Minimize area-weighted squared curvature of p+d and fidelity of d.
    # Parameterize d = w*u, avoiding division by tiny mask values at a seam.
    inv = np.divide(1., mass, out=np.zeros_like(mass), where=mass > 0)
    basis = lap[:, free] @ sparse.diags(w[free])
    gram = basis.T @ sparse.diags(inv)
    system = gram @ basis + sparse.diags(mass[free] / float(length)**4)
    rhs = -(gram @ (lap @ (p - p[free[0]])))
    out[free] = w[free, None] * spsolve(system.tocsc(), rhs)
    if not np.isfinite(out).all():
        raise ArithmeticError("nonfinite surface edit")
    return out
