"""Trace a dark cheek margin into lighter skin on registered grayscale rows."""
from numbers import Integral, Real

import numpy as np


def mask_from_runs(shape, runs):
    """Each (y, start, stop) marks verified skin in [start, stop). Omitted rows stay empty."""
    h, w = shape
    mask = np.zeros((h, w), dtype=bool)
    for y, start, stop in runs:
        if (any(isinstance(i, bool) or not isinstance(i, Integral) for i in (y, start, stop))
                or not (0 <= y < h and 0 <= start < stop <= w)):
            raise ValueError("expected integer row and in-bounds half-open interval")
        mask[y, start:stop] = True
    return mask


def _scan(row, ids, direction, threshold, guard):
    result = dict(mask_x=None, mask_end_x=None, outer_x=None, inner_x=None, width_px=None)
    if not len(ids):
        return dict(result, state="empty")
    if abs(ids[-1]-ids[0])+1 != len(ids):
        return dict(result, state="split_mask")
    # ids run from the cheek toward the center. Coordinates denote pixel boundaries.
    result["mask_x"] = int(ids[0]) + (direction < 0)
    result["mask_end_x"] = int(ids[-1]) + (direction > 0)
    if len(ids) < 2*guard+4:
        return dict(result, state="too_short")
    ids = ids[guard:-guard]
    values = row[ids]
    dark = values < threshold
    changes = np.flatnonzero(dark[1:] != dark[:-1]) + 1
    if len(changes) > 1:
        return dict(result, state="ambiguous")
    if not len(changes) or not dark[0]:
        return dict(result, state="no_rise")
    i = int(changes[0])
    if i < 2 or len(ids)-i < 2:
        return dict(result, state="short_run")
    # Interpolate between the last dark and first bright pixel centers.
    a, b = float(values[i-1]), float(values[i])
    inner = float(ids[i-1])+.5 + direction*(threshold-a)/(b-a)
    outer = result["mask_x"] + direction*guard
    return dict(result, state="visible", outer_x=outer, inner_x=inner,
                width_px=abs(inner-outer))


def measure(gray, mask, center, thresholds, guard=1):
    """Return independent traces in original screen coordinates, sampled at y + 0.5."""
    a, m = np.asarray(gray), np.asarray(mask)
    if a.ndim != 2 or not a.size or a.dtype.kind not in "uif":
        raise ValueError("expected nonempty 2D grayscale")
    if (m.shape != a.shape or m.dtype.kind not in "bui"
            or not (np.isin(m, [0, 1]).all() or np.isin(m, [0, 255]).all())):
        raise ValueError("supply a matching binary skin mask")
    m = m.astype(bool)
    if not np.all((a[m] >= 0) & (a[m] <= 255)):
        raise ValueError("valid skin needs finite grayscale values in [0, 255]")
    if isinstance(center, bool) or not isinstance(center, Real) or not 0 < center < a.shape[1]:
        raise ValueError("choose the registered center inside the frame")
    if not isinstance(guard, Integral) or isinstance(guard, bool) or guard < 1:
        raise ValueError("exclude at least one pixel on each end")
    levels = list(thresholds)
    if (not levels or any(isinstance(v, bool) or not isinstance(v, Real) or not 0 < v <= 255
                          for v in levels) or len(set(levels)) != len(levels)):
        raise ValueError("choose distinct thresholds in (0, 255]")
    traces = [dict(threshold=float(v), left=[], right=[]) for v in levels]
    for y, row in enumerate(a):
        indices = np.flatnonzero(m[y])
        for side, sign in (("left", 1), ("right", -1)):
            ids = indices[(indices+.5-center)*sign < 0][::sign]
            for trace in traces:
                sample = _scan(row, ids, sign, trace["threshold"], int(guard))
                trace[side].append(dict(y=y, **sample))
    return dict(size=[a.shape[1], a.shape[0]], center=float(center),
                guard=int(guard), traces=traces)


def _continues(a, b):
    """At the seam between two rows both lines must still be inside both masks."""
    if b["state"] != "visible" or b["y"] != a["y"] + 1:
        return False
    l1, r1 = sorted((a["outer_x"], a["inner_x"]))
    l2, r2 = sorted((b["outer_x"], b["inner_x"]))
    if max(l1, l2) >= min(r1, r2):
        return False
    for row in (a, b):
        lo, hi = sorted((row["mask_x"], row["mask_end_x"]))
        if not lo < (l1+l2)/2 < (r1+r2)/2 < hi:
            return False
    return True


def _paths(rows):
    """Group only consecutive, overlapping measured bands. Leave isolated readings in JSON."""
    run = []
    for row in rows:
        if run and not _continues(run[-1], row):
            if len(run) >= 2:
                yield run
            run = []
        if row["state"] == "visible":
            run.append(row)
    if len(run) >= 2:
        yield run


def trace_row(report, file, title, limit, bars=()):
    """Format the first threshold for Draw-FeatureTraces.ps1, retaining all readings."""
    main = report["traces"][0]
    runs = [run for side in ("left", "right") for run in _paths(main[side])]
    if not runs:
        raise ValueError("no continuous trace at primary threshold; inspect measure() states")
    groups = []
    for key, label in (("outer_x", "避开边缘混色后的起点"),
                       ("inner_x", f"转亮处   灰度 {main['threshold']:g}")):
        paths = [[v for p in run for v in (p[key], p["y"]+.5)] for run in runs]
        groups.append(dict(label=label, paths=paths))
    cross = [[p["outer_x"], p["y"]+.5, p["inner_x"], p["y"]+.5]
             for run in runs for p in run if p["y"] in bars]
    if cross:
        groups.append(dict(label="暗段宽度", paths=cross, dashed=True))
    return dict(title=title, file=str(file), clip=[0, 0, *report["size"]],
                limit=limit, groups=groups, readings=report)
