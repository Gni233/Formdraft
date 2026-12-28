"""Support lines of one registered horizontal section at several yaw angles.

Projected extrema are inequalities on a set. They are not correspondences.
Only the optional trial assumes two half ellipses with a common widest chord.
"""
from html import escape
from itertools import product
import math


def _axes(angle):
    a = math.radians(angle)
    return math.cos(a), math.sin(a)


def _project(x, w, front, back, y, angle):
    """Signed min and max U. Each radius may be independently unknown."""
    c, s = _axes(angle)
    m = x*c + y*s
    lo, hi = (front, back) if s > 0 else (back, front)
    return [None if lo is None else m-math.hypot(w*c, (y-lo)*s),
            None if hi is None else m+math.hypot(w*c, (hi-y)*s)]


def example():
    """Invented dimensions, with a translated chord, a hidden edge and an outlier."""
    def level(z, x, w, f, b, y):
        views = []
        for angle, role in ((32, "fit"), (-48, "bound"), (61, "holdout")):
            lo, hi = _project(x, w, f, b, y, angle)
            views.append(dict(angle=angle, u_min=lo, u_max=hi, role=role))
        return dict(z=z, x_min=x-w, x_max=x+w, y_min=f, y_max=b, views=views)

    rows = [level(4, 2, 16, -13, 9, -4), level(8, 1, 20, -16, 16, -3),
            level(12, 0, 25, -17, 20, -1)]
    rows[1]["y_max"] = None
    for v in rows[1]["views"]:
        v["u_max" if v["angle"] > 0 else "u_min"] = None
    rows[2]["views"][-1]["u_min"] -= 3
    return dict(projection="orthographic", alignment="fixed", units="mm",
                edge_error=.04, tolerance=.6, rows=rows)


def _keys(data, fields):
    if not isinstance(data, dict) or set(data) != set(fields.split()):
        raise ValueError("Expected exactly: " + fields)


def _number(v, name):
    if type(v) not in (int, float) or not -1.e90 < v < 1.e90:
        raise ValueError(name + " must be a finite measurement")
    return float(v)


def _span(d, axis):
    lo, hi = (d[axis + "_" + end] for end in ("min", "max"))
    for value in (lo, hi):
        if value is not None:
            _number(value, axis)
    if lo is not None and hi is not None and lo > hi:
        raise ValueError(axis + "_min must not exceed " + axis + "_max")
    return lo, hi


def _views(items):
    if not isinstance(items, list) or len(items) > 64:
        raise ValueError("Use a list of up to 64 oblique views per row")
    angles = set()
    result = []
    for item in items:
        _keys(item, "angle u_min u_max role")
        angle = _number(item["angle"], "angle")
        if not 1.e-9 <= abs(angle) <= 90-1.e-9 or angle in angles:
            raise ValueError("Use distinct oblique angles at least 1e-9 degree away from 0 and +/-90")
        angles.add(angle)
        if item["role"] not in ("fit", "bound", "holdout"):
            raise ValueError("Each role must be fit, bound or holdout")
        lo, hi = _span(item, "u")
        near, far = (lo, hi) if angle > 0 else (hi, lo)
        result.append(dict(item, front_u=near, back_u=far))
    if sum(v["role"] == "fit" for v in result) > 1:
        raise ValueError("Use at most one fit view per row")
    return result


def _limits(left, right, front, back, views, error=0.):
    """Necessary Y bounds at each measured X, without any shape hypothesis."""
    def side(x):
        if x is None:
            return [None, None]
        lowers = [] if front is None else [front-error]
        uppers = [] if back is None else [back+error]
        for v in views:
            if v["role"] == "holdout":
                continue
            c, s = _axes(v["angle"])
            # Both the normal coordinate U and the measured X may vary.
            pad = (1+c)*error/abs(s)
            if v["front_u"] is not None:
                lowers.append((v["front_u"]-x*c)/s-pad)
            if v["back_u"] is not None:
                uppers.append((v["back_u"]-x*c)/s+pad)
        return [max(lowers, default=None), min(uppers, default=None)]

    l, r = side(left), side(right)
    common = [None, None]
    if left is not None and right is not None:
        common = [max((v for v in (l[0], r[0]) if v is not None), default=None),
                  min((v for v in (l[1], r[1]) if v is not None), default=None)]
    return dict(left=l, right=r, common=common)


def _cannot_touch(left, right, front, back, views, eps):
    """Each reported support line must meet the other measured half-planes."""
    edges = []

    def add(label, c, s, lo, hi):
        if lo is not None:
            edges.append((-c, -s, -lo, label + "_min"))
        if hi is not None:
            edges.append((c, s, hi, label + "_max"))

    add("x", 1., 0., left, right)
    add("y", 0., 1., front, back)
    for v in views:
        if v["role"] != "holdout":
            add(str(v["angle"]), *_axes(v["angle"]), v["u_min"], v["u_max"])
    failed = []
    for c, s, h, name in edges:
        # The line is (c,s)*h + t*(-s,c). Each half-plane clips the t interval.
        low, high = -math.inf, math.inf
        for a, b, k, label in edges:
            if label == name:
                continue
            slope = b*c-a*s
            gap = k-h*(a*c+b*s)
            if slope > 0:
                high = min(high, (gap+eps)/slope)
            elif slope < 0:
                low = max(low, (gap+eps)/slope)
            elif gap < -eps:
                low, high = 1., 0.
            if low > high:
                failed.append(name)
                break
    return failed


def _invert(left, right, front, angle, u, eps):
    """Solve only for the trial widest Y, never for the tangent point."""
    c, s = _axes(angle)
    w, x = (right-left)*.5, (left+right)*.5
    d = abs(s)
    a = (x*c-u if s > 0 else u-x*c) + front*d
    if w <= eps or a <= eps or w*c-a <= eps or d < 1.e-12:
        return None
    # Factored form avoids squaring nearly equal terms and subtracting.
    return front + ((w*c-a)/(2*d)) * (1+w*c/a)


def _trial(left, right, front, view, error, eps):
    """Extremal inverses over the independent reading-error box."""
    angle, u = view["angle"], view["front_u"]
    y = _invert(left, right, front, angle, u, eps)
    if y is None:
        return None
    # A and W*c-A are affine in the four readings. If either can vanish,
    # no robust interior trial is available. On the physical domain, C is
    # monotone in each reading, so the extrema occur at corners.
    values = [_invert(left+a, right+b, front+f, angle, u+h, eps)
              for a, b, f, h in product((-error, error), repeat=4)]
    interval, shift = None, None
    if None not in values:
        interval = [min(values), max(values)]
        shift = max(y-interval[0], interval[1]-y)
    return dict(angle=angle, y=y, interval=interval, max_shift=shift)


def _conflict(span, eps):
    a, b = span
    return None not in span and a > b+eps


def _outside(y, span, eps):
    lo, hi = span
    return (lo is not None and y < lo-eps) or (hi is not None and y > hi+eps)


def _residuals(views, trial, x, w, f, b, error):
    rows = []
    for v in views:
        prediction = [None, None]
        delta = [None, None]
        margin = None
        if trial is not None:
            c, s = _axes(v["angle"])
            prediction = _project(x, w, f, b, trial["y"], v["angle"])
            if trial["max_shift"] is not None:
                # For a fixed arc parameter, X is a convex combination of
                # left and right. Y combines C with one of the depth limits.
                # Extremizing U cannot increase this uniform perturbation.
                margin = error*(1+c) + abs(s)*max(error, trial["max_shift"])
            for i, key in enumerate(("u_min", "u_max")):
                if prediction[i] is not None and v[key] is not None:
                    delta[i] = prediction[i]-v[key]
        rows.append(dict(v, predicted=prediction, delta=delta, error_bound=margin))
    return rows


def _row(row, calibrated, error, tolerance):
    _keys(row, "z x_min x_max y_min y_max views")
    z = _number(row["z"], "z")
    l, r = _span(row, "x")
    f, b = _span(row, "y")
    views = _views(row["views"])
    fit = next((v for v in views if v["role"] == "fit"), None)
    x, w = ((l+r)*.5, (r-l)*.5) if None not in (l, r) else (None, None)
    halves = [None if l is None else -l, r]
    flags = []
    if any(v is not None and v < 0 for v in halves):
        halves = [None, None]
        flags.append("axis_outside")
    result = dict(z=z, x_range=[l, r], front=f, back=b, half_widths=halves,
                  width=None if w is None else 2*w, midpoint=x, flags=flags,
                  bounds=None, expanded_bounds=None, missed_supports=None,
                  trial=None, usable_y=None)
    trial = None

    def finish(state):
        result["state"] = state
        if "residuals" not in result:
            result["residuals"] = _residuals(views, trial, x, w, f, b, error)
        return result

    if not calibrated:
        return finish("uncalibrated")
    eps = 64*math.ulp(max([1.] + [abs(v) for v in (l, r, f, b) if v is not None]))
    limits = _limits(l, r, f, b, views)
    expanded = _limits(l, r, f, b, views, error)
    result.update(bounds=limits, expanded_bounds=expanded)
    missed = _cannot_touch(l, r, f, b, views, eps)
    result["missed_supports"] = missed
    if w is None:
        flags.append("missing_width")
    if f is None:
        flags.append("missing_front")
    if b is None:
        flags.append("missing_back")
    if any(_conflict(limits[side], eps) for side in ("left", "right")):
        flags.append("edge_conflict")
    if _conflict(limits["common"], eps):
        flags.append("no_common_y")
    if missed:
        flags.append("unreachable_support")
    if missed or "edge_conflict" in flags or "no_common_y" in flags:
        # Moving a contact at most e onto its reported line can consume a
        # second e at other edges. This enlarged check never approves a fit.
        if not _conflict(expanded["common"], eps) and not _cannot_touch(
                l, r, f, b, views, eps+2*error):
            flags.append("sensitive_to_error")
        return finish("conflict")
    if fit is None:
        return finish("bounds_only")
    if fit["front_u"] is None:
        flags.append("missing_fit_edge")
    if w is None or f is None or fit["front_u"] is None:
        return finish("unknown")
    trial = _trial(l, r, f, fit, error, eps)
    if trial is None:
        flags.append("invalid_front_arc")
        return finish("unstable")
    result["trial"] = trial
    y, interval = trial["y"], trial["interval"]
    if _outside(y, limits["common"], eps):
        flags.append("trial_outside_bounds")
        # An inadmissible centre need not lie between the two depth limits.
        # Extending its rear arc by an absolute radius would fabricate a fit.
        trial = None
        return finish("outside_bounds")
    if interval is None:
        flags.append("error_crosses_domain")
    elif (trial["max_shift"] > tolerance+eps or
          any(_outside(t, expanded["common"], eps) for t in interval) or
          (b is not None and interval[1]+error >= b-eps)):
        flags.append("sensitive_to_error")
    measured = _residuals(views, trial, x, w, f, b, error)
    result["residuals"] = measured
    checked = False
    for v in measured:
        for i, residual in enumerate(v["delta"]):
            if residual is None:
                continue
            is_front = (i == 0) == (v["angle"] > 0)
            if v["role"] == "fit" and is_front:
                continue
            if (is_front and v["role"] == "holdout" and
                    not math.isclose(abs(fit["angle"]), abs(v["angle"]))):
                checked = True
            if abs(residual) > tolerance+eps:
                flag = "holdout_failed" if v["role"] == "holdout" else "projection_failed"
                if flag not in flags:
                    flags.append(flag)
            elif v["error_bound"] is not None and abs(residual)+v["error_bound"] > tolerance+eps:
                if "residual_uncertain" not in flags:
                    flags.append("residual_uncertain")
    if "holdout_failed" in flags or "projection_failed" in flags:
        return finish("residual_failed")
    if {"error_crosses_domain", "sensitive_to_error", "residual_uncertain"} & set(flags):
        return finish("unstable")
    if b is None:
        return finish("partial")
    if not checked:
        flags.append("need_independent_holdout")
        return finish("unverified")
    result["usable_y"] = y
    return finish("candidate")


def measure_document(doc):
    """Return signed supports, depth ranges and explicitly conditional estimates."""
    _keys(doc, "projection alignment units edge_error tolerance rows")
    if doc["projection"] not in ("orthographic", "perspective", "unknown"):
        raise ValueError("Specify orthographic, perspective or unknown projection")
    if doc["alignment"] not in ("fixed", "estimated", "unknown"):
        raise ValueError("Specify fixed, estimated or unknown alignment")
    units = doc["units"]
    if not isinstance(units, str) or not units.strip() or len(units) > 24 or not units.isprintable():
        raise ValueError("Supply a short common unit of length")
    error = _number(doc["edge_error"], "edge_error")
    tolerance = _number(doc["tolerance"], "tolerance")
    if error < 0 or tolerance <= 0:
        raise ValueError("Use a nonnegative edge error and a positive tolerance")
    data = doc["rows"]
    if not isinstance(data, list) or not 1 <= len(data) <= 128:
        raise ValueError("Supply 1 to 128 measured horizontal sections")
    calibrated = doc["projection"] == "orthographic" and doc["alignment"] == "fixed"
    rows = [_row(d, calibrated, error, tolerance) for d in data]
    return dict(projection=doc["projection"], alignment=doc["alignment"], units=units,
                edge_error=error, tolerance=tolerance, rows=rows,
                convention="U = X cos(a) + Y sin(a), degrees. +X screen right at zero, +Y back, +Z up.",
                scope="Projected limits and a two-arc trial only. Unknown edges remain null. "
                      "No correspondence of extrema, concavity or topology inferred.")

def _fmt(v):
    return "?" if v is None else f"{v:.4g}"


def overlay(report):
    """Show the first complete candidate and all rows, including refusal states."""
    rows = report["rows"]
    height = 356+34*len(rows)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1140 {height}" '
           f'width="1140" height="{height}">',
           '<rect width="100%" height="100%" fill="#f8f8f4"/>',
           '<g font-family="Segoe UI, sans-serif" fill="#213c4b">']

    def label(x, y, text, size=15, color="#213c4b"):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}">'
                   f'{escape(str(text))}</text>')

    def line(x1, y1, x2, y2, color, width=1.5):
        out.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                   f'stroke="{color}" stroke-width="{width}"/>')

    teal, red = "#006b62", "#a93a22"
    label(22, 34, "Horizontal sections    /    Projection limits", 23)
    label(22, 72, f'{report["projection"]}   •   {report["alignment"]}   •   {report["units"]}', 17)
    label(22, 106, "Front at zero degrees. Positive Y points toward the back.")
    label(22, 136, "Gold marks the allowed Y of the widest chord. Blue lines")
    label(22, 157, "show measured limits. The green trial uses two half ellipses.")
    label(22, 192, "A candidate needs an independent view and stable readings.", 15, teal)
    label(22, 222, f'Edge error    {_fmt(report["edge_error"])}       Tolerance    {_fmt(report["tolerance"])}')
    chosen = next((r for r in rows if r["usable_y"] is not None), None)
    if chosen is None:
        label(658, 138, "No checked depth candidate.", 20, red)
    else:
        r = chosen
        l, h = r["x_range"]
        m, w = r["midpoint"], r["width"]*.5
        f, b, y = r["front"], r["back"], r["usable_y"]
        scale = min(352/(h-l), 172/(b-f))

        def pt(x, depth):
            return 855+scale*(x-m), 131-scale*(depth-(b+f)*.5)

        label(615, 34, "Z  " + _fmt(r["z"]) + "     /     front below", 16)
        label(615, 245, "Measured limits exclude the held-out views.", 14)
        blue = "#829aaa"
        for x in (l, h):
            line(*pt(x, f), *pt(x, b), blue)
        for depth in (f, b):
            line(*pt(l, depth), *pt(h, depth), blue)
        for v in r["residuals"]:
            if v["role"] == "holdout":
                continue
            c, s = _axes(v["angle"])
            for u in (v["u_min"], v["u_max"]):
                if u is None:
                    continue
                # Project the plot centre onto this line and draw along its tangent.
                d = (u-m*c-(b+f)*.5*s)*scale
                a, g = 855+d*c, 131-d*s
                # Trim explicitly for SVG viewers without clip-path support.
                t0, t1 = sorted(((612-a)/s, (1098-a)/s))
                t0, t1 = max(t0, (42-g)/c), min(t1, (220-g)/c)
                if t0 < t1:
                    line(a+t0*s, g+t0*c, a+t1*s, g+t1*c, blue)
        low, high = r["bounds"]["common"]
        for x in (l, h):
            line(*pt(x, low), *pt(x, high), "#d79035", 6)
        points = []
        for i in range(121):
            t = math.tau*i/120
            depth = y+((b-y) if i <= 60 else (y-f))*math.sin(t)
            u, v = pt(m+w*math.cos(t), depth)
            points.append(f"{u:.2f},{v:.2f}")
        out.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{teal}" '
                   'stroke-width="2.3" stroke-dasharray="6 3"/>')

    for x, heading in zip((22, 129, 309, 489, 676, 824, 955),
                          ("Z", "-X  /  +X span", "Front  /  Back", "Common Y", "Usable Y",
                           "Holdout |du|", "State")):
        label(x, 282, heading, 15, teal)
    def pair(ab):
        return " / ".join(_fmt(n) for n in ab)

    for i, r in enumerate(rows):
        v = 314+i*34
        line(20, v-22, 1110, v-22, "#d5dedc", 1)
        bounds = r["bounds"]
        err = max((abs(d) for a in r["residuals"] if a["role"] == "holdout"
                   for d in a["delta"] if d is not None), default=None)
        if err is not None and err < 64*math.ulp(max(1., r["width"] or 0.)):
            err = 0.
        for x, text in zip((22, 129, 309, 489, 676, 824),
                           (_fmt(r["z"]), pair(r["half_widths"]), pair([r["front"], r["back"]]),
                            pair(bounds["common"]) if bounds else "?", _fmt(r["usable_y"]), _fmt(err))):
            label(x, v, text, 14)
        label(955, v, r["state"], 14, teal if r["usable_y"] is not None else red)
    label(22, height-15, "Unknown or withheld values use ?. Read individual angle residuals and flags before editing.", 14)
    out += ['</g></svg>', '']
    return "\n".join(out)
