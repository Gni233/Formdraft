"""Solve marked static points in calibrated orthographic views.
Bounds include digitization errors with fixed cameras only.
"""
from html import escape
from math import cos, radians, sin


def _number(x, low=-1e7, high=1e7):
    if type(x) not in (int, float) or not low <= x <= high:
        raise ValueError("Expected a finite number in range")
    return float(x)


def _array(x, n):
    if not isinstance(x, list) or len(x) != n:
        raise ValueError(f"Expected {n} coordinates")
    return [_number(i) for i in x]


def _label(x):
    if (not isinstance(x, str) or not x.strip() or len(x) > 40
            or any(not c.isprintable() for c in x)):
        raise ValueError("Use short printable identifiers")
    return x


def _camera(view):
    import numpy as np
    if (not isinstance(view, dict) or set(view) != {
            "role", "azimuth", "elevation", "center", "aim", "units_per_px", "error_px"
    } or view["role"] not in ("fit", "check")):
        raise ValueError("Specify fit or check and every calibrated view parameter")
    a = radians(_number(view["azimuth"], -180, 180))
    b = radians(_number(view["elevation"], -90, 90))
    px = _number(view["units_per_px"], 1e-6, 1e5)
    eps = _number(view["error_px"], 1e-4, 1e4)
    # Camera right and down. Front looks along positive Y.
    A = np.array([[cos(a), sin(a), 0.],
                  [sin(a)*sin(b), -cos(a)*sin(b), -cos(b)]]) / px
    offset = np.array(_array(view["center"], 2)) - A @ _array(view["aim"], 3)
    return view["role"], A, offset, eps

def _solve(mark, cameras):
    import numpy as np
    if not isinstance(mark, dict) or set(mark) - set(cameras):
        raise ValueError("Use a view name and [u,v] or null for each mark")
    obs = {k: np.array(_array(mark[k], 2)) for k in cameras if mark.get(k) is not None}
    fit = [k for k in obs if cameras[k][0] == "fit"]
    check = [k for k in obs if k not in fit]
    result = dict(fit=fit, check=check, missing=[k for k in cameras if k not in obs],
                  xyz=None, bound=None, residuals={}, state="insufficient_views")
    if len(fit) < 2:
        return result
    A = np.vstack([cameras[k][1]/cameras[k][3] for k in fit])
    b = np.concatenate([(obs[k]-cameras[k][2])/cameras[k][3] for k in fit])
    U, s, Vt = np.linalg.svd(A, full_matrices=False)
    if s[-1] <= .02*s[0]:
        return dict(result, state="ill_conditioned")
    inv = (Vt.T/s) @ U.T
    x = inv @ b
    result.update(xyz=x.tolist(), bound=np.abs(inv).sum(1).tolist(),
                  condition=float(s[0]/s[-1]))
    conflict = False
    for k, uv in obs.items():
        role, P, origin, error = cameras[k]
        predicted = P @ x + origin
        residual = uv - predicted
        # For a fitted observation, subtract the same sample's contribution.
        M = P @ inv
        extra = error
        if k in fit:
            i = 2*fit.index(k)
            M[:, i:i+2] -= error*np.eye(2)
            extra = 0.
        bound = np.abs(M).sum(1) + extra
        ok = bool((np.abs(residual) <= bound + 1.e-7).all())
        conflict |= not ok
        result["residuals"][k] = dict(role=role, observed_px=uv.tolist(),
            predicted_px=predicted.tolist(), delta_px=residual.tolist(),
            bound_px=bound.tolist(), consistent=ok)
    state = "conflict" if conflict else "checked" if check else "fit_only"
    return dict(result, state=state)


def _pair(pair, points):
    if (not isinstance(pair, list) or len(pair) != 2
            or not all(_label(k) in points for k in pair) or pair[0] == pair[1]):
        raise ValueError("Use two different point identifiers")
    a, b = [points[k] for k in pair]
    if any(p["xyz"] is None or p["state"] == "conflict" for p in (a, b)):
        return dict(pair=pair, dy=None, interval=None, state="unresolved")
    delta = b["xyz"][1] - a["xyz"][1]
    e = a["bound"][1] + b["bound"][1]
    state = "checked" if a["check"] and b["check"] else "fit_only"
    return dict(pair=pair, dy=delta, interval=[delta-e, delta+e], state=state)


def measure_document(doc):
    expected = {"projection", "units", "views", "points", "front_back", "pairs"}
    if (not isinstance(doc, dict) or set(doc) != expected or
            doc["projection"] != "orthographic"):
        raise ValueError("Supply a calibrated orthographic document")
    units = _label(doc["units"])
    if not isinstance(doc["views"], dict) or not 2 <= len(doc["views"]) <= 32:
        raise ValueError("Supply 2 to 32 views")
    cams = {_label(k): _camera(v) for k, v in doc["views"].items()}
    if sum(v[0] == "fit" for v in cams.values()) < 2:
        raise ValueError("Need at least two fitted views")
    if not isinstance(doc["points"], dict) or not 1 <= len(doc["points"]) <= 256:
        raise ValueError("Supply 1 to 256 marked points")
    points = {_label(k): _solve(v, cams) for k,v in doc["points"].items()}
    sign = "unverified"
    anchor = None
    if doc["front_back"] is not None:
        anchor = _pair(doc["front_back"], points)
        if anchor["dy"] is not None:
            lo, hi = anchor["interval"]
            sign = "established" if lo > 0 else "reversed" if hi < 0 else "ambiguous"
    if not isinstance(doc["pairs"], list) or len(doc["pairs"]) > 128:
        raise ValueError("Expected a short list of point pairs")
    pairs = []
    for names in doc["pairs"]:
        p = _pair(names, points)
        p["front"] = None
        if p["dy"] is not None and sign == "established":
            lo, hi = p["interval"]
            if lo > 0:
                p["front"] = names[0]
            elif hi < 0:
                p["front"] = names[1]
        pairs.append(p)
    return dict(units=units, points=points, orientation=sign,
                front_back=anchor, pairs=pairs,
                scope="Fixed point observations only. Moving silhouettes, reflections and pose changes need separate evidence.")


def example():
    def view(a, role):
        return dict(role=role, azimuth=a, elevation=0., center=[400.,300.],
                    aim=[0.,0.,0.], units_per_px=.25, error_px=.6)
    views = dict(left=view(-45, "fit"), right=view(45, "fit"),
                 front=view(0, "check"), oblique=view(32, "check"))
    coords = {"Tip":[0.,-49.,0.], "Side stud":[60.,7.,5.],
              "Dot":[25.,-34.,6.], "Disc":[25.,-31.,6.], "Hidden":[14.,-28.,4.]}
    marks = {}
    for name, (x,y,z) in coords.items():
        marks[name] = {}
        for k, v in views.items():
            a = radians(v["azimuth"])
            marks[name][k] = [round(400 + 4*(cos(a)*x+sin(a)*y), 1), 300-4*z]
    marks["Hidden"]["left"] = None
    return dict(projection="orthographic", units="mm", views=views, points=marks,
                front_back=["Tip", "Side stud"], pairs=[["Dot", "Disc"], ["Tip", "Hidden"]])


def overlay(report):
    """Draw depth intervals next to independently held view errors."""
    points = report["points"]
    height = 157 + len(points)*49 + len(report["pairs"])*35
    edges = [p["xyz"][1]+s*p["bound"][1] for p in points.values()
             if p["xyz"] is not None for s in (-1,1)]
    lo, hi = (min(edges)-.1, max(edges)+.1) if edges else (0., 1.)
    def x(y):
        return 358+413*(y-lo)/(hi-lo)
    def short(s, n=22):
        return escape(s if len(s) <= n else s[:n-1]+"…")
    def text(px,py,s,size=15,color="#16384a"):
        return f'<text x="{px}" y="{py}" font-size="{size}" fill="{color}">{s}</text>'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1220" height="{height}" '
             f'viewBox="0 0 1220 {height}"><rect width="100%" height="100%" fill="#fbfaf6"/>',
             '<g font-family="sans-serif">',
             text(18,34,"Depth by point  /  "+short(report["units"])+"  ·  orientation "+report["orientation"],22),
             text(18,71,"Mark"),text(212,71,"Y ± bound"),
             text(358,71,f"−Y     {lo:.3g}"),text(713,71,f"{hi:.3g}   +Y"),
             text(806,71,"Observation"),text(1004,71,"Max check error (px)")]
    y=109
    for name,p in points.items():
        c = "#007565" if p["state"] == "checked" else "#9b4828"
        parts.extend([text(18,y,short(name,14)),text(806,y,p["state"],15,c)])
        if p["xyz"] is not None:
            d, b = p["xyz"][1],p["bound"][1]
            parts.extend([text(212,y,f"{d:.4g} ± {b:.3g}"),
                          f'<path d="M358,{y-6}h413" stroke="#d7dfe2"/>',
                          f'<path d="M{x(d-b)},{y-6}H{x(d+b)}" stroke="{c}" stroke-width="7"/>',
                          f'<circle cx="{x(d)}" cy="{y-6}" r="4" fill="{c}"/>'])
            if p["check"]:
                val = max(abs(r) for k in p["check"] for r in p["residuals"][k]["delta_px"])
                parts.append(text(1004,y,f"{val:.3g}"))
        y+=49
    for p in report["pairs"]:
        ids = "  /  ".join(short(k,16) for k in p["pair"])
        span = "unknown" if p["dy"] is None else " to ".join(f"{n:+.4g}" for n in p["interval"])
        parts.append(text(18,y,ids))
        parts.append(text(415,y,"ΔY  "+span+"  ·  "+p["state"]))
        parts.append(text(861,y,"nearer   "+short(p["front"] or "unresolved",16)))
        y+=35
    parts.append(text(18,y+12,"Intervals cover the stated mark errors. Camera, correspondence and surface assumptions are separate."))
    return "".join(parts)+"</g></svg>"
