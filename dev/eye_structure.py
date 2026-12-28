"""Diagnose one eye from calibrated topology evidence and independently split section summaries."""
import argparse
import json
import math
from pathlib import Path
import sys

if __package__:
    from .eye_surface import AXES, fields, lerp, number, pair, validate_frame
else:
    from eye_surface import AXES, fields, lerp, number, pair, validate_frame

LAYERS = ("sclera", "iris")
DOMAINS = ("own", "window", "common")


def example():
    def cut(w, h):
        def arcs(s):
            return {key: dict(span=[-w,w], sag=s, angle=0) for key in DOMAINS}
        return dict(face_hits=[], rim=[[-w,0],[w,0]], sclera=arcs(h), iris=arcs(h))
    return dict(frame=dict(verified=True, axes=AXES.copy(), unit="mm"), side="L",
                ring_edges=24, axis=dict(sclera=2, iris=1, decor={"spot":.8}),
                H=cut(6, .2), V=cut(3, -.4))


def _line(points, depths):
    if points is None:
        return None
    if not isinstance(points, list) or len(points) != 2:
        raise ValueError("expected two edge points")
    (a, u), (b, v) = map(pair, points)
    if not a < 0 < b:
        raise ValueError("edge must bracket eye axis in outward or up order")
    d = lerp(0, a, b, u, v)
    return dict(points=points, half_spans=[-a,b], width=b-a, back=d,
                chord_deg=math.degrees(math.atan2(v-u,b-a)),
                setback={k: None if x is None else x-d for k,x in depths.items()})


def _hits(hits):
    if hits is None:
        return None
    if not isinstance(hits, list):
        raise ValueError("face_hits is null, [] for a verified miss or a list of depths")
    return [number(x) for x in hits]


def _arc(row, window, expected=None):
    if row is None:
        return None
    fields(row, ("span", "sag", "angle"))
    a, b = pair(row["span"])
    if not a < 0 < b:
        raise ValueError("use the isolated central component, crossing the axis")
    if expected is not None and not all(math.isclose(x,y,abs_tol=1e-8)
                                        for x,y in zip((a,b),expected)):
        raise ValueError("inconsistent own/window/common spans")
    sag, angle = number(row["sag"]), number(row["angle"])
    if not -90 < angle < 90:
        raise ValueError("expected signed chord angle in degrees")
    return dict(span=[a,b], angle=angle, sag=sag, sag_over_span=sag/(b-a),
                sag_over_window=None if window is None else sag/window["width"])


def _section(cut, topology, depths):
    fields(cut, ("face_hits", "rim", "proxy", "lash", *LAYERS))
    rim, proxy, lash = [_line(cut.get(k),depths) for k in ("rim","proxy","lash")]
    source = {"OPEN":"rim", "CONTINUOUS":"proxy"}.get(topology)
    window = {"rim":rim, "proxy":proxy}.get(source)
    if not window:
        source = None
    out = dict(face_hits=_hits(cut.get("face_hits")), rim=rim, proxy=proxy,
               lash=lash, window_source=source)
    bounds = [p[0] for p in window["points"]] if window else None
    for k in LAYERS:
        data = {} if cut.get(k) is None else cut[k]
        fields(data, DOMAINS)
        own = _arc(data.get("own"), window)
        if own and bounds:
            a,b = own["span"]
            clip = [max(a,bounds[0]), min(b,bounds[1])]
            clipped = _arc(data.get("window"), window, clip)
        else:
            clipped = None
        out[k] = dict(own=own, window=clipped, common=None)
    white, iris = [out[k]["window"] for k in LAYERS]
    if white and iris:
        (a,b),(c,d) = white["span"],iris["span"]
        for k in LAYERS:
            out[k]["common"] = _arc(cut[k].get("common"), window, [max(a,c),min(b,d)])
    return out


def measure(doc):
    fields(doc, ("frame","side","ring_edges","axis","H","V"))
    frame = validate_frame(doc["frame"])
    if doc["side"] not in ("L","R"):
        raise ValueError("provide one anatomical side")
    ring = doc.get("ring_edges")
    if ring is not None and (type(ring) is not int or (ring != 0 and ring < 3)):
        raise ValueError("ring_edges must be null, zero or the size of one verified eye loop")
    cuts = [{} if doc.get(k) is None else doc[k] for k in ("H","V")]
    hits = [_hits(c.get("face_hits")) for c in cuts]
    topology = "UNKNOWN"
    if ring and hits == [[],[]] and all(c.get("rim") is not None for c in cuts):
        topology = "OPEN"
    elif (ring == 0 and all(hits) and all(c.get("rim") is None for c in cuts)
          and math.isclose(min(hits[0]), min(hits[1]), abs_tol=1e-7/frame["meters_per_unit"])):
        topology = "CONTINUOUS"

    axis = {} if doc.get("axis") is None else doc["axis"]
    fields(axis, (*LAYERS,"decor"))
    depths = {k: None if axis.get(k) is None else number(axis[k]) for k in LAYERS}
    decor = axis.get("decor")
    if decor is not None:
        if not isinstance(decor,dict) or any(not k.strip() for k in decor):
            raise ValueError("decor is a name-to-depth map of geometry crossing the axis")
        decor = {k:number(d) for k,d in decor.items()}
    nearest = min(decor.values()) if decor else None
    depths["decor"] = nearest
    axis_report = dict(back=depths, decor=decor,
                       nearest_decor=None if decor is None else sorted(k for k in decor if decor[k]==nearest))
    w,i = (depths[k] for k in LAYERS)
    axis_report["iris_forward_of_sclera"] = None if None in (w,i) else w-i
    axis_report["decor_forward_of_iris"] = None if None in (i,nearest) else i-nearest
    result = dict(frame=frame, side=doc["side"], ring_edges=ring, topology=topology, axis=axis_report)
    for k, cut in zip(("H","V"),cuts):
        result[k] = _section(cut,topology,depths)
    return result


def compare(a, b, *, tolerance_mm, tolerance_deg):
    """Compare diagnostic samples, never certify interchangeability."""
    if min(number(tolerance_mm),number(tolerance_deg)) < 0 or a["side"] != b["side"]:
        raise ValueError("use nonnegative tolerances and the same anatomical side")
    scales = [d["frame"]["meters_per_unit"]*1000 for d in (a,b)]
    different, unknown = [], []

    def test(name,x,y,angular=False):
        if x is None or y is None:
            unknown.append(name)
        elif (abs(x-y)>tolerance_deg if angular else abs(x*scales[0]-y*scales[1])>tolerance_mm):
            different.append(name)

    if "UNKNOWN" in (a["topology"], b["topology"]):
        unknown.append("topology")
    elif a["topology"] != b["topology"]:
        different.append("topology")
    elif a["ring_edges"] != b["ring_edges"]:
        different.append("ring_edges")
    if a["axis"]["decor"] is None or b["axis"]["decor"] is None:
        unknown.append("decor")
    elif bool(a["axis"]["decor"]) != bool(b["axis"]["decor"]):
        different.append("decor")
    elif a["axis"]["decor"]:
        test("decor_forward", a["axis"]["decor_forward_of_iris"], b["axis"]["decor_forward_of_iris"])
    test("iris_forward", a["axis"]["iris_forward_of_sclera"], b["axis"]["iris_forward_of_sclera"])
    for key in ("H","V"):
        u,v = a[key], b[key]
        if u["lash"] and v["lash"]:
            test(key+".lash_width", u["lash"]["width"], v["lash"]["width"])
            test(key+".lash_setback", u["lash"]["setback"]["iris"], v["lash"]["setback"]["iris"])
        elif u["lash"] or v["lash"]:
            unknown.append(key+".lash")
        source = u["window_source"]
        if not source or source != v["window_source"]:
            unknown.append(key+".unmatched_window")
        else:
            for i in (0,1):
                test(f"{key}.half{i}", u[source]["half_spans"][i], v[source]["half_spans"][i])
            test(key+".edge_angle", u[source]["chord_deg"], v[source]["chord_deg"], True)
            test(key+".iris_setback", u[source]["setback"]["iris"], v[source]["setback"]["iris"])
        for layer in LAYERS:
            for domain in DOMAINS:
                name = f"{key}.{layer}.{domain}"
                if domain != "own" and (not source or source != v["window_source"]):
                    continue
                x,y = u[layer][domain], v[layer][domain]
                if x is None or y is None:
                    unknown.append(name)
                    continue
                for i in (0,1):
                    test(name+f".end{i}", x["span"][i],y["span"][i])
                test(name+".angle", x["angle"], y["angle"], True)
                test(name+".sag", x["sag"], y["sag"])
    return dict(status="DIFFERENT" if different else "HOLD" if unknown else "NO_SAMPLED_DIFFERENCE",
                different=different, unknown=unknown, equivalent=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--example", action="store_true")
    src.add_argument("--input", help="local JSON file or - for stdin")
    args = parser.parse_args()
    if args.example:
        out = example()
    else:
        data = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        out = measure(json.loads(data))
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, OverflowError, AttributeError) as exc:
        sys.exit(f"eye_structure: {exc}")
