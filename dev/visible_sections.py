"""Cut a marked *visible interval* perpendicular to a projected limb axis.

Each side is a list of continuous polylines in source pixels. Keep gaps between
them for cuffs, bracelets, foreground hair or other occluders.
"""
import json
import math
from pathlib import Path
import sys

if __package__:
    from .guide_axis import point
else:
    from guide_axis import point


def sections(axis, sides, fractions):
    a, b = map(point, axis)
    length = math.dist(a, b)
    if length < 1e-8:
        raise ValueError("zero length axis")
    ux, uy = (b[0]-a[0])/length, (b[1]-a[1])/length

    def local(p):
        x, y = point(p)
        dx, dy = x-a[0], y-a[1]
        return ux*dx+uy*dy, -uy*dx+ux*dy

    curves = [[[local(p) for p in path] for path in edge] for edge in sides]
    if len(curves) != 2 or any(len(path) < 2 for edge in curves for path in edge):
        raise ValueError("expected two edges, each composed of visible polylines")

    def hits(edge, t):
        values = []
        for path in edge:
            for (u, v), (w, z) in zip(path, path[1:]):
                if t < min(u, w)-1e-8 or t > max(u, w)+1e-8:
                    continue
                if abs(w-u) < 1e-8:
                    values.extend((v, z))
                else:
                    values.append(v + (t-u)*(z-v)/(w-u))
        return sorted(set(round(v, 8) for v in values))

    out = []
    for f in fractions:
        if not 0 < f < 1:
            raise ValueError("fractions must lie inside the visible axis")
        t = f*length
        x, y = a[0]+t*ux, a[1]+t*uy
        left, right = (hits(edge, t) for edge in curves)
        row = dict(fraction=f, center=[x, y], width_px=None, line=None)
        if not left or not right:
            row["state"] = "missing_edge"
        elif len(left) != 1 or len(right) != 1:
            row["state"] = "ambiguous_edge"
        elif left[0]*right[0] >= 0:
            row["state"] = "axis_outside"
        else:
            ends = sorted((left[0], right[0]))
            row.update(state="visible", width_px=ends[1]-ends[0],
                       line=[[x-u*uy, y+u*ux] for u in ends])
        out.append(row)
    return out


def trace_row(row):
    """Produce a Draw-FeatureTraces row and a per-station audit record."""
    if not row.get("id") or not row.get("limit"):
        raise ValueError("name the shot and its limits")
    if not 1 <= len(row["fractions"]) <= 6:
        raise ValueError("choose one to six stations per panel")
    results = sections(row["axis"], row["sides"], row["fractions"])
    groups = []
    paths = [[n for p in path for n in p] for edge in row["sides"] for path in edge]
    if paths:
        groups.append(dict(label="可辨认的轮廓", paths=paths))
    groups.append(dict(label="同一可见段的方向", dashed=True, paths=[
        [n for p in row["axis"] for n in p]]))
    lines = [r for r in results if r["line"] is not None]
    for part in range(0, len(lines), 3):
        batch = lines[part:part+3]
        label = " / ".join(f"{r['fraction']:.0%}  {r['width_px']:.1f}" for r in batch)
        groups.append(dict(label=label+" px", dashed=True,
                           paths=[[n for p in r["line"] for n in p] for r in batch]))
    return dict(file=row["file"], clip=row["clip"], limit=row["limit"],
                title=row["id"], groups=groups, readings=results)


if __name__ == "__main__":
    samples = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    plate = dict(title="沿可见段量宽度    /    横截线垂直于局部轴",
                 note="百分比从可见段起点计算。未画出的截线请看 readings。像素宽度只描述该机位，不能换算成实际围度。",
                 rows=[trace_row(row) for row in samples])
    print(json.dumps(plate, indent=2, allow_nan=False))
