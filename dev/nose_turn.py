"""Orthographic takeover of a far cheek by a nasal contour.

Input: XY segments cut at ONE head-local height (dev.section_profile.section).
Axes: X anatomical left, Y back, midline X=0. No ears, outline hull or hair.
Positive camera yaw looks from the character's left. Use consistent length units.
"""
import math
import numpy as np


def _hits(projected, column, eps):
    """Depths on a ray, largest toward camera. Count shared endpoints once."""
    p, q = projected.transpose(1, 0, 2)
    a, b = p[:, 0] - column, q[:, 0] - column
    at_p, at_q = abs(a) <= eps, abs(b) <= eps
    cuts = ((a < -eps) & (b > eps)) | ((b < -eps) & (a > eps))
    frac = a[cuts] / (a[cuts] - b[cuts])
    mid = p[cuts, 1] + frac * (q[cuts, 1] - p[cuts, 1])
    hits = np.sort(np.r_[p[at_p, 1], q[at_q, 1], mid])[::-1]
    return hits[np.r_[True, -np.diff(hits) > eps]] if len(hits) else hits


def _prepare(lines, nose_half, cheek_from, far_side):
    p = np.asarray(lines, dtype=float)
    if p.ndim != 3 or p.shape[1:] != (2, 2) or not p.size or not np.isfinite(p).all():
        raise ValueError("expected finite XY segments [n,2,2]")
    if not 0 < nose_half < cheek_from < math.inf or far_side not in ('R','L'):
        raise ValueError("need 0 < nose_half < cheek_from, and far_side L or R")
    sign = 1 if far_side == 'L' else -1
    p = p * [sign, 1.]
    flat = p.reshape(-1, 2)
    eps = max(float(np.ptp(flat, axis=0).max())*1.e-9, 1.e-12)
    mask = abs(flat[:, 0]) <= nose_half
    cheek = flat[:, 0] >= cheek_from
    if not mask.any() or not cheek.any():
        raise ValueError("section misses one of the two regions")
    return p, flat, mask, cheek, eps, sign


def _basis(deg):
    s, c = math.sin(math.radians(deg)), math.cos(math.radians(deg))
    return np.array([[c, -s], [-s, -c]])


def _peak(segments, p, h, eps):
    """Interior contour extremum, not a cropped edge or a monotone bridge."""
    at = np.linalg.norm(segments - p, axis=2) <= eps
    neighbors = segments[:, ::-1][at] - p
    offsets = neighbors @ h
    return bool(len(offsets) >= 2 and offsets.max() <= eps and offsets.min() < -eps)


def takeover(lines, *, nose_half, cheek_from, far_side):
    """Find a common supporting ray of two disjoint surface patches.

    Raises ValueError for a smooth drift, a competing silhouette, an open
    boundary or a missing witness. Returned angle is signed *camera* yaw.
    """
    seg, pts, nose, cheek, eps, sign = _prepare(lines,nose_half,cheek_from,far_side)
    a, b = pts[nose], pts[cheek]
    if a[:,1].min() >= b[:,1].min() - eps:
        raise ValueError("nose does not take over at profile")
    # Divide horizontal projection by sin(theta). Supports become maxima
    # of X*cot(theta)-Y. Disjoint X ranges guarantee exactly one crossing.
    lo, hi = 0., 90.
    for _ in range(43):
        deg = (lo + hi)*.5
        u = _basis(deg)[0]
        if (a @ u).max() < (b @ u).max():
            lo = deg
        else:
            hi = deg
    frame = _basis(deg)
    u, d = frame
    n = a[(a @ u).argmax()]
    c = b[(b @ u).argmax()]
    rim = float((pts @ u).max())
    if min(n @ u, c @ u) < rim - eps:
        raise ValueError("an unassigned patch owns the outline")
    if not all(_peak(seg, q, u, eps) for q in (n, c)):
        raise ValueError("open or ambiguous contour at contact")
    depths = _hits(seg @ frame.T, rim, eps)
    if len(depths) < 2 or abs(depths[0] - n @ d) > eps:
        raise ValueError("nose is not the front contour")
    # A straight, continuous surface joining two labels is not a takeover.
    xmid, ymid = (n + c)*.5
    ys = _hits(seg, xmid, eps)
    if not len(ys) or ys[-1] <= ymid + eps:
        raise ValueError("missing or flat bridge between patches")
    return dict(yaw_deg=-sign*deg, nose_xy=(n*[sign,1]).tolist(),
                cheek_xy=(c*[sign,1]).tolist(), depth_gap=float((n-c) @ d),
                bridge_recess_y=float(ys[-1]-ymid), edge_u=rim)


def view(lines, *, yaw_deg, nose_half, cheek_from):
    """Check both local crests and ray order at one non-frontal pose.

    u grows toward the far cheek. gap is clear *projected* far skin width.
    None means a needed crest or witness cannot be verified, not zero.
    """
    if not 0 < abs(yaw_deg) <= 90:
        raise ValueError("use 0 < abs(yaw_deg) <= 90")
    side = 'L' if yaw_deg < 0 else 'R'
    seg, pts, nose, cheek, eps, sign = _prepare(lines,nose_half,cheek_from,side)
    frame = _basis(abs(yaw_deg))
    u, d = frame
    screen = seg @ frame.T
    widths = pts @ u
    a,b = pts[nose],pts[cheek]
    n, c = a[(a @ u).argmax()], b[(b @ u).argmax()]
    rim = float(widths.max())
    un, uc = float(n@u),float(c@u)
    npk = _peak(seg,n,u,eps)
    cpk = _peak(seg,c,u,eps)
    out = dict(yaw_deg=float(yaw_deg),edge_u=rim, nose_u=un if npk else None,
               cheek_u=uc if cpk else None, owner='unresolved', gap=None,
               nose_xy=(n*[sign,1]).tolist() if npk else None,
               cheek_xy=(c*[sign,1]).tolist() if cpk else None)
    if npk and un >= rim-eps:
        if cpk and uc >= rim-eps:
            try:
                takeover(lines,nose_half=nose_half,cheek_from=cheek_from,far_side=side)
            except ValueError:
                return out
            out.update(owner='joint', gap=0.)
        else:
            out.update(owner='nose', gap=0.)
    elif cpk and uc >= rim-eps:
        out.update(owner='cheek')
        if npk:
            hits = _hits(screen,un,eps)
            mid = (un+uc)*.5
            probe = _hits(screen,mid,eps)
            if len(probe) and len(hits) and abs(hits[0]-n@d) <= eps:
                first = np.array([mid,probe[0]]) @ frame
                out['mid_first_xy'] = (first*[sign,1]).tolist()
                if first[0] >= cheek_from:
                    out['gap'] = uc-un
    return out
