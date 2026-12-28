"""Measure identified torso layers from section_profile cuts in world mm, front -Y."""
import json
import math
from numbers import Real

import numpy as np

if __package__:
    from .section_profile import depths
else:
    from section_profile import depths


def _number(v):
    if isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v):
        raise ValueError("expected a finite number")
    return float(v)


def _lines(section):
    # Keep booleans distinguishable from 0 and 1 until every coordinate passes.
    a = np.asarray(section["segments_xy_mm"], dtype=object)
    if a.shape == (0,):
        return np.empty((0, 2, 2))
    if a.ndim != 3 or a.shape[1:] != (2, 2):
        raise ValueError("expected finite XY segments")
    return np.fromiter(map(_number, a.flat), dtype=float, count=a.size).reshape(a.shape)


def _difference(a, b):
    return None if a is None or b is None else a - b


def _neck(row, eye_y, eye_z, eye_span):
    """Width and depth require independent confirmation. A collar can hide either."""
    x = _number(row["x_mm"])
    width = depth = center = None
    if row.get("edges_x_mm") is not None:
        lo, hi = map(_number, row["edges_x_mm"])
        if not lo < x < hi:
            raise ValueError("neck axis must lie between the two neck edges")
        width = hi-lo
    verified = row.get("depth_verified", False)
    if not isinstance(verified, bool):
        raise ValueError("confirm that the section at this X contains only neck")
    state = "unknown"
    if verified:
        hits = depths(_lines(row), x)["hits_mm"]
        state = "pair" if len(hits) == 2 else "hit_mismatch"
        if state == "pair":
            depth, center = hits[1]-hits[0], sum(hits)/2
    z = _number(row["z_mm"])
    drop = (eye_z-z)/eye_span if eye_z is not None and eye_span is not None else None
    return dict(z_mm=z, drop_E=drop, width_mm=width, depth_mm=depth,
                behind_eye_mm=_difference(center, eye_y), depth_state=state)


def _scan(offsets, layer, shoulder_mm, hip_mm, sections,
          shoulder_width_mm=None, eye_span_mm=None, eye_mid_mm=None, neck=()):
    if not isinstance(layer, str) or not layer.strip() or not sections:
        raise ValueError("name one layer and supply its sections")
    sx, sy, sz = map(_number, shoulder_mm)
    hx, hy, hz = map(_number, hip_mm)
    D = sz - hz
    scales = dict(vertical=D, shoulders=shoulder_width_mm, eyes=eye_span_mm)
    if any(v is not None and _number(v) <= 0 for v in scales.values()):
        raise ValueError("shoulder must be above hip; spans must be positive")
    rows = []
    previous = [None] * len(offsets)
    for section in sections:
        z = _number(section["z_mm"])
        if not hz <= z <= sz or rows and z >= rows[-1]["z_mm"]:
            raise ValueError("order sections from shoulder down to hip")
        t = (sz-z)/D
        cx, cy = sx + t*(hx-sx), sy + t*(hy-sy)
        lines = _lines(section)
        tags = section.get("use", ["unknown"] * len(offsets))
        if len(tags) != len(offsets):
            raise ValueError("one use tag per offset required")
        front, states = [], []
        for offset, tag in zip(offsets, tags):
            value = None
            if tag in ("front", "pair"):
                hits = depths(lines, cx + offset*D)["hits_mm"]
                if len(hits) == (1 if tag == "front" else 2):
                    value = cy - hits[0]
                else:
                    tag = "hit_mismatch"
            elif tag not in ("unknown", "hidden", "sleeve", "mixed"):
                raise ValueError("unknown use tag")
            front.append(value)
            states.append(tag)
        center = front[offsets.index(0)]
        rows.append(dict(z_mm=z, t=t, axis_xy_mm=[cx, cy], state=states, front_mm=front,
                         over_center_mm=[_difference(v, center) for v in front],
                         step_mm=[_difference(v, p) for v, p in zip(front, previous)]))
        previous = front
    eye_y = eye_z = None
    if eye_mid_mm is not None:
        _, eye_y, eye_z = map(_number, eye_mid_mm)
    return dict(layer=layer, scales_mm=scales, rows=rows,
                neck=[_neck(r, eye_y, eye_z, eye_span_mm) for r in neck])


def _contrast(a, b, da, db, tolerance):
    """Signed differences in normalized units remain defined for zero relief."""
    delta, signs = {}, set()
    for key in da:
        delta[key] = None
        if None not in (a, b, da[key], db[key]):
            v = a/da[key] - b/db[key]
            delta[key] = v
            signs.add(0 if abs(v) <= tolerance+1e-14 else (1 if v > 0 else -1))
    if {-1, 1} <= signs:
        state = "reversed"
    elif not signs:
        state = "unavailable"
    elif None in delta.values() or len(signs) > 1:
        state = "partial"
    else:
        state = {0: "within", 1: "larger", -1: "smaller"}[signs.pop()]
    return dict(delta=delta, state=state)


def measure(offsets_D, candidate, reference=None, tolerance=0):
    """Sample one named layer and optionally compare corresponding rows at three scales."""
    offsets = list(map(_number, offsets_D))
    if offsets != sorted(set(offsets)) or 0 not in offsets or not offsets[0] < 0 < offsets[-1]:
        raise ValueError("include zero with ascending, distinct offsets on both sides")
    if _number(tolerance) < 0:
        raise ValueError("use a nonnegative normalized tolerance")
    a = _scan(offsets, **candidate)
    result = dict(offsets_D=offsets, candidate=a, tolerance=tolerance)
    if reference is None:
        return result
    b = _scan(offsets, **reference)
    if a["layer"] != b["layer"] or len(a["rows"]) != len(b["rows"]):
        raise ValueError("match layers and section counts")
    comparisons = []
    for u, v in zip(a["rows"], b["rows"]):
        if not math.isclose(u["t"], v["t"], rel_tol=0, abs_tol=1e-7):
            raise ValueError("match shoulder-to-hip stations before comparison")
        row = dict(t=u["t"])
        for key in ("front_mm", "over_center_mm", "step_mm"):
            row[key[:-3]] = [_contrast(x, y, a["scales_mm"], b["scales_mm"], tolerance)
                             for x, y in zip(u[key], v[key])]
        comparisons.append(row)
    neck = []
    for u in a["neck"]:
        if u["drop_E"] is None:
            continue
        matches = [v for v in b["neck"] if v["drop_E"] is not None and
                   math.isclose(v["drop_E"], u["drop_E"], rel_tol=0, abs_tol=1e-7)]
        if len(matches) == 1:
            row = dict(drop_E=u["drop_E"])
            for key in ("width_mm", "depth_mm", "behind_eye_mm"):
                row[key[:-3]] = _contrast(u[key], matches[0][key],
                                          a["scales_mm"], b["scales_mm"], tolerance)
            neck.append(row)
    return dict(result, reference=b, comparisons=comparisons, neck_comparisons=neck)


def example():
    """Invented front strips with a joined sleeve and an obscured lower neck."""
    def sample(width, middle, radius):
        rows = []
        for z, values in [(360, [42, 50, 92]), (300, middle), (240, [47, 45, 52])]:
            points = [[x, -v] for x, v in zip([-80, -50, 0, 50, 80], [36, *values, 80])]
            rows.append(dict(z_mm=z, segments_xy_mm=[[p, q] for p, q in zip(points, points[1:])],
                             use=["front", "front", "sleeve" if z == 360 else "front"]))
        ring = [[[-radius, y], [radius, y]] for y in (-28, 32)]
        neck = [dict(z_mm=460, x_mm=0, edges_x_mm=[-radius, radius], depth_verified=True,
                     segments_xy_mm=ring),
                dict(z_mm=430, x_mm=0, edges_x_mm=None, depth_verified=False)]
        return dict(layer="shell", shoulder_mm=[0, 0, 400], hip_mm=[0, 0, 0], sections=rows,
                    shoulder_width_mm=width, eye_span_mm=60, eye_mid_mm=[0, -60, 520], neck=neck)

    return dict(offsets_D=[-.125, 0, .125], candidate=sample(320, [65, 55, 72], 25),
                reference=sample(240, [52, 55, 64], 21), tolerance=.001)


def overlay(report):
    """Plot sampled chords in two orthogonal projections, at equal aspect within each."""
    xs = report["offsets_D"]
    ts = [r["t"] for r in report["candidate"]["rows"]]
    height = 130 + 214*max(len(xs), len(ts))
    chart = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" '
             f'viewBox="0 0 1000 {height}" font-family="sans-serif" font-size="17" fill="#153348">',
             '<rect width="100%" height="100%" fill="#f3f6f5"/>',
             '<text x="30" y="36" font-size="22">横切 · 上方朝前</text>',
             '<text x="530" y="36" font-size="22">纵向取样 · 右方朝前</text>',
             '<text x="202" y="70">D 为肩髋竖距。各列等比例，同列同尺。只连相邻采样点，缺测留空。</text>']
    series = []
    for name, color, label in [("reference", "#08766d", "参考"), ("candidate", "#c45325", "候选")]:
        if name in report:
            chart.append(f'<text x="{30+70*len(series)}" y="70" fill="{color}">{label}</text>')
            d = report[name]["scales_mm"]["vertical"]
            rows = [[v/d if v is not None else None for v in row["front_mm"]]
                    for row in report[name]["rows"]]
            series.append((color, rows))
    values = [v for _, grid in series for row in grid for v in row if v is not None]
    mid = (min(values)+max(values))/2 if values else 0
    span = max(.001, max(values)-min(values)) if values else 1
    for vertical, stations in enumerate((ts, xs)):
        radius = (ts[-1]-ts[0])/2 if vertical else max(abs(x) for x in xs)
        scale = min(70/max(radius, .001), 300/span) if vertical else min(200/radius, 140/span)
        for i, station in enumerate(stations):
            x0, y0 = 25+500*vertical, 94+214*i
            label = "横偏" if vertical else "肩下"
            chart.extend([f'<rect x="{x0}" y="{y0}" width="448" height="202" fill="white"/>',
                          f'<text x="{x0+14}" y="{y0+25}">{label} {station:g} D</text>'])
            if 16 <= .05*scale <= 160:
                chart.append(f'<path d="M{x0+368} {y0+19} h{-.05*scale}" stroke="#54677a" stroke-width="2"/>')
                chart.append(f'<text x="{x0+375}" y="{y0+25}" fill="#54677a">0.05 D</text>')
            for t in ts if vertical else xs:
                axis = (f'M{x0+38} {y0+115+scale*(t-(ts[0]+ts[-1])/2)} h372' if vertical
                        else f'M{x0+224+scale*t} {y0+41} v148')
                chart.append(f'<path d="{axis}" stroke="#dae4e8"/>')
            for color, grid in series:
                prev = None
                samples = [r[i] for r in grid] if vertical else grid[i]
                for k, v in enumerate(samples):
                    if v is None:
                        prev = None
                        continue
                    dx, dy = (v-mid, ts[k]-(ts[0]+ts[-1])/2) if vertical else (xs[k], mid-v)
                    x, y = x0+224+scale*dx, y0+115+scale*dy
                    if prev is not None:
                        chart.append(f'<path d="M{prev} L{x} {y}" stroke="{color}" stroke-width="2"/>')
                    prev = f"{x} {y}"
                    size = 6 if color == series[0][0] else 3
                    chart.append(f'<circle cx="{x}" cy="{y}" r="{size}" fill="{color}"/>')
    return "".join(chart) + "</svg>"


if __name__ == "__main__":
    print(json.dumps(measure(**example()), indent=2, allow_nan=False))
