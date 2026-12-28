"""Compare calibrated eye sections and root-to-tip lash tracks. No Blender or mesh I/O."""
import argparse
import json
import math
from pathlib import Path
import sys

if __package__:
    from .eye_chord import eye_chord
else:
    from eye_chord import eye_chord

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ("skin", "sclera", "iris")
AXES = ["outward", "back", "up"]


def number(x):
    if type(x) not in (float, int) or not math.isfinite(x):
        raise ValueError("expected a finite number")
    return float(x)


def pair(value):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("expected a pair of numbers")
    return tuple(map(number, value))


def fields(obj, allowed):
    if not isinstance(obj, dict) or set(obj) - set(allowed):
        raise ValueError("unexpected fields or non-object")


def hold(reason):
    return dict(status="HOLD", reason=reason)


def validate_frame(frame):
    fields(frame, ("verified", "axes", "unit", "meters_per_unit"))
    if frame.get("verified") is not True or frame.get("axes") != AXES:
        raise ValueError("confirm axes outward, back, up and use one isotropic scale")
    unit = frame.get("unit")
    meters = {"m": 1., "cm": .01, "mm": .001}
    if unit not in (*meters, "px"):
        raise ValueError("use m, cm, mm or calibrated px")
    scale = number(frame.get("meters_per_unit", meters.get(unit)))
    if scale <= 0 or (unit in meters and not math.isclose(scale, meters[unit])):
        raise ValueError("inconsistent length scale")
    return dict(verified=True, axes=AXES, unit=unit, meters_per_unit=scale)


def lerp(x, x0, x1, y0, y1):
    return y0 + (x-x0)/(x1-x0)*(y1-y0)


def profile(segments, span):
    """Single-valued, covered depth function on the whole interval. No extrapolation."""
    if segments is None or segments == []:
        return hold("MISSING_LAYER")
    if not isinstance(segments, list):
        raise ValueError("expected list of individual segments")
    lo, hi = span
    eps = (hi-lo)*1e-8
    # A shared triangle edge can be interpolated in opposite directions by
    # its two owners. Treat only round-off at a seam as coincident.
    seam = 8 * max(math.ulp(lo), math.ulp(hi))
    pieces = []
    for seg in segments:
        if seg is None:
            return hold("UNKNOWN_SEGMENT")
        if not isinstance(seg, list) or len(seg) != 2:
            raise ValueError("each segment must contain exactly two points")
        (a, u), (b, v) = sorted(pair(p) for p in seg)
        if b < lo or a > hi:
            continue
        if b == a:
            if abs(v-u) > eps:
                return hold("AMBIGUOUS_VERTICAL")
            continue
        x, y = max(a, lo), min(b, hi)
        pieces.append((x, y, lerp(x,a,b,u,v), lerp(y,a,b,u,v)))
    if not pieces:
        return hold("OUTSIDE_SPAN")
    # The running edge is the previously accepted segment reaching farthest right.
    # Verify both ends of every overlap. This also catches crossing layers.
    edge = None
    hits = [None]*3
    stations = [lo, (lo+hi)/2, hi]
    for a,b,u,v in sorted(pieces):
        if edge is None:
            if a > lo:
                return hold("MISSING_INNER")
        else:
            x,y,f,g = edge
            if a > y + seam:
                return hold("GAP")
            if a > y:
                a = y
            for q in (a, min(y,b)):
                old = f if x == y else lerp(q,x,y,f,g)
                new = u if a == b else lerp(q,a,b,u,v)
                if abs(old-new) > eps:
                    return hold("DEPTH_CONFLICT")
        if edge is None or b > edge[1]:
            edge = (a,b,u,v)
        for i, q in enumerate(stations):
            if a <= q <= b:
                hits[i] = u if a == b else lerp(q,a,b,u,v)
    if edge[1] < hi:
        return hold("MISSING_OUTER")
    if None in hits:
        return hold("MISSING_STATION")
    inner, middle, outer = hits
    angle = eye_chord([[[lo,inner],[hi,outer]]], "L")["angle_deg"]
    sag = (inner+outer)/2-middle
    return dict(status="MEASURED", back=hits, retreat=outer-inner, chord_deg=angle,
                forward_mid_sag=sag, perpendicular_mid_sag=sag*math.cos(math.radians(angle)))



def compare(a, b):
    if a["status"] != "MEASURED" or b["status"] != "MEASURED":
        return hold("INCOMPLETE_PAIR")
    return dict(status="MEASURED", angle_delta_deg=b["chord_deg"]-a["chord_deg"],
                forward_sag_delta=b["forward_mid_sag"]-a["forward_mid_sag"],
                forward_gap=[x-y for x,y in zip(a["back"], b["back"])])


def section(row):
    fields(row, ("id", "span", "height", "layers"))
    lo, hi = pair(row["span"])
    if not 0 < lo < hi:
        raise ValueError("measure positive lateral distance from midline, inner to outer")
    height = number(row["height"])
    layers = row["layers"]
    fields(layers, LAYERS)
    report = {key: profile(layers.get(key), (lo,hi)) for key in LAYERS}
    pairs = {b+"_vs_"+a: compare(report[a],report[b]) for a,b in
             (("skin","sclera"), ("skin","iris"), ("sclera","iris"))}
    return dict(status=status(report), height=height, span=[lo,hi], layers=report, pairs=pairs)


def status(parts):
    good = sum(p["status"]=="MEASURED" for p in parts.values())
    if not good:
        return "HOLD"
    return "MEASURED" if good == len(parts) else "PARTIAL"


def elevation(up, run):
    if up == 0 and run == 0:
        return None
    return math.degrees(math.atan2(up,run))


def subtract(a, b):
    return tuple(i-j for i,j in zip(a,b))


def turn(a,b):
    la,lb = math.hypot(*a),math.hypot(*b)
    if la == 0 or lb == 0:
        return None
    q = sum((x/la)*(y/lb) for x,y in zip(a,b))
    return math.degrees(math.acos(max(-1.,min(1.,q))))


def at(points, t):
    for a,b in zip(points,points[1:]):
        if a[0] <= t <= b[0]:
            return tuple(lerp(t,a[0],b[0],x,y) for x,y in zip(a[1:],b[1:]))
    raise ValueError("sample outside track")


def lash(row):
    """Ordered samples of t, outward, back, up, skin_back at matching lateral/up coordinates."""
    fields(row, ("id","samples"))
    seq = row.get("samples")
    if seq is None or seq == []:
        return hold("MISSING_TRACK")
    if not isinstance(seq,list):
        raise ValueError("expected list of lash samples")
    if None in seq:
        return hold("TRACK_BREAK")
    points = []
    for sample in seq:
        if not isinstance(sample, list) or len(sample) != 5:
            raise ValueError("expected [t, outward, back, up, skin_back]")
        points.append((*map(number,sample[:4]), None if sample[4] is None else number(sample[4])))
    if any(a[0] >= b[0] for a,b in zip(points,points[1:])):
        raise ValueError("t must increase from root to tip")
    if points[0][0] < 0 or points[-1][0] > 1:
        raise ValueError("t must be in the closed interval [0,1]")
    if points[0][0] != 0 or points[-1][0] != 1:
        return hold("MISSING_ROOT_OR_TIP")
    raw = [p[:4] for p in points]
    root,tip = raw[0][1:],raw[-1][1:]
    dx,back,up = subtract(tip,root)
    middle = at(raw,.5)
    mid_dev = subtract(middle,[(x+y)/2 for x,y in zip(root,tip)])
    chord = dict(outward=dx, up=up, retreat=back,
                 elevation_deg=elevation(up,math.hypot(dx,back)),
                 front_angle_deg=elevation(up,dx))
    first = subtract(at(raw,.1),root)
    last = subtract(tip,at(raw,.9))


    if len(points) < 3:
        bend = hold("TOO_FEW_SAMPLES")
    elif math.hypot(*first) == 0 or math.hypot(*last) == 0:
        bend = hold("ZERO_END_SECANT")
    else:
        bend = dict(status="MEASURED", mid_up_vs_chord=mid_dev[2],
                    mid_forward_vs_chord=-mid_dev[1], end_secant_turn_deg=turn(first,last),
                    front_end_angles_deg=[elevation(d[2],d[0]) for d in [first,last]])
    if any(p[4] is None for p in points):
        support = hold("SKIN_GAP")
    else:
        offsets = [(p[0],p[4]-p[2]) for p in points]
        vals = [p[1] for p in offsets]
        gain = vals[-1]-vals[0]
        support = dict(status="MEASURED", gap_root=vals[0], gap_tip=vals[-1],
                       sampled_gap_range=[min(vals),max(vals)],
                       skin_retreat=points[-1][4]-points[0][4],
                       tip_forward_gain_vs_skin=gain,
                       relative_forward_deg=elevation(gain,math.hypot(dx,up)),
                       mid_gap_vs_chord=at(offsets,.5)[0]-(vals[0]+vals[-1])/2 if len(vals)>=3 else None)
    return dict(status=status({"chord":{"status":"MEASURED"}, "bend":bend, "support":support}),
                count=len(seq), max_t_step=max(b[0]-a[0] for a,b in zip(points,points[1:])),
                chord=chord, shape=bend, support=support)


def measure(doc):
    fields(doc, ("frame","sections","lashes"))
    out = dict(frame=validate_frame(doc["frame"]))
    all_rows = {}
    for field,run in [("sections",section),("lashes",lash)]:
        group = doc.get(field,[])
        if not isinstance(group,list):
            raise ValueError("expected list of measurements")
        out[field] = {}
        for row in group:
            key = row.get("id") if isinstance(row,dict) else None
            if not isinstance(key,str) or not key.strip() or key in all_rows:
                raise ValueError("expected unique nonempty id")
            all_rows[key] = out[field][key] = run(row)
    if not all_rows:
        raise ValueError("provide sections or lashes")
    outcomes = {q["status"] for q in all_rows.values()}
    out["status"] = "MEASURED" if outcomes == {"MEASURED"} else "HOLD" if outcomes == {"HOLD"} else "PARTIAL"
    return out


def example():
    def layer(a,b,c):
        return [[[1,a],[3,b]], [[3,b],[5,c]]]
    return dict(
        frame=dict(verified=True, axes=list(AXES), unit="mm"),
        sections=[dict(id="section", height=0, span=[1,5],
                       layers=dict(skin=layer(3,3.5,5), sclera=layer(2.8,3.3,4.8), iris=layer(2.7,3.2,4.7)))],
        lashes=[dict(id="follows_skin", samples=[[0,1,3,0,3.2],[.5,3,2,.25,2.2],[1,5,1,1,1.2]]),
                dict(id="tip_lifts", samples=[[0,1,3,0,3.2],[.5,3,1.9,.25,2.2],[1,5,.5,1,1.2]])])



def main():
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", metavar="FILE", help="project JSON, or - for standard input")
    source.add_argument("--example", action="store_true", help="print synthetic input")
    source.add_argument("--demo", action="store_true", help="measure the synthetic example")
    args = cli.parse_args()
    if args.example:
        payload = example()
    else:
        if args.demo:
            request = example()
        elif args.input == "-":
            request = json.load(sys.stdin)
        else:
            path = Path(args.input).resolve()
            if not path.is_relative_to(ROOT) or path.suffix.lower() != ".json":
                raise ValueError("expected project-local JSON")
            request = json.loads(path.read_bytes())
        payload = measure(request)
    print(json.dumps(payload,indent=2,allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, OverflowError) as exc:
        sys.exit(f"eye_surface: {exc}")
