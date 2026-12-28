"""Measure a visible light or dark run around a human-selected point.

Inputs are display-space samples. No segmentation, inpainting or inference of
a physical object. The output keeps missing bounds and the original trace.
"""
from html import escape
import statistics


def example():
    row = dict(name="Window", x=[10, 22], y=5, seed=15, radius=0, unit_px=20,
               samples=[20, 30, 40, 88, 128, 145, 162, 152, 140, 125, 88, 30, 15])
    partial = dict(row, name="Same window with an occluder",
                   samples=[20, 30, 40, 88, 128, 145, 162, None, 140, 125, 88, 30, 15])
    return dict(channel="G", direction="bright", levels=[120, 100, 140], rows=[row, partial])


def _integer(v, lo, hi):
    if type(v) is not int or not lo <= v <= hi:
        raise ValueError(f"Expected an integer from {lo} to {hi}")
    return v


def _number(v, lo=0, hi=255):
    if type(v) not in (int, float) or not lo <= v <= hi:
        raise ValueError("Expected a finite measurement in range")
    return float(v)


def _mark(row):
    mandatory = {"name", "x", "y", "seed", "radius", "unit_px"}
    if (not isinstance(row, dict) or not mandatory <= row.keys()
            or row.keys() - mandatory not in ({"file"}, {"samples"})):
        raise ValueError("Mark each row and supply either a file or its samples")
    a = row["name"]
    if not isinstance(a, str) or not a.strip() or len(a) > 60 or any(
            ord(c) < 32 or 0xd800 <= ord(c) <= 0xdfff or ord(c) in (65534, 65535) for c in a):
        raise ValueError("Use a short single-line name")
    span = row["x"]
    if not isinstance(span, list) or len(span) != 2:
        raise ValueError("Give inclusive [left, right] bounds in pixels")
    left = _integer(span[0], 0, 10**7)
    right = _integer(span[1], left + 2, left + 8191)
    _integer(row["seed"], left + 1, right - 1)
    radius = _integer(row["radius"], 0, 32)
    _integer(row["y"], radius, 10**7)
    _number(row["unit_px"], 1.e-6, 1e8)
    if "file" in row:
        if not isinstance(row["file"], str) or not row["file"]:
            raise ValueError("Select a local image")
    else:
        s = row["samples"]
        if not isinstance(s, list) or len(s) != right-left+1:
            raise ValueError("Provide one sample per column, including both ends")
        for v in s:
            if v is not None:
                _number(v)


def _sample(image, row, channel):
    if (image.mode not in ("RGB", "RGBA", "L") or getattr(image, "is_animated", False)
            or "transparency" in image.info or image.getexif().get(274, 1) != 1):
        raise ValueError("Use an unrotated, single-frame RGB, RGBA or L source")
    left, right = row["x"]
    y, r = row["y"], row["radius"]
    if right >= image.width or y + r >= image.height:
        raise ValueError("The full marked strip must fit inside the source")
    pixel = image.load()
    k = "RGB".index(channel)
    out = []
    for x in range(left, right+1):
        samples = [pixel[x, j] for j in range(y-r, y+r+1)]
        if image.mode == "RGBA" and any(p[3] != 255 for p in samples):
            out.append(None)
        else:
            out.append(statistics.median(samples if image.mode == "L" else [p[k] for p in samples]))
    return out


def _span(row, level, bright):
    points = row["samples"]
    left = row["x"][0]
    first = row["seed"] - left

    def lit(sample):
        return sample is not None and (sample >= level if bright else sample <= level)

    def end(delta):
        i = first
        while 0 <= i+delta < len(points):
            j = i+delta
            if points[j] is None:
                return None, "missing"
            if not lit(points[j]):
                t = (level-points[i])/(points[j]-points[i])
                return left+i+delta*t, "found"
            i = j
        return None, "clipped"

    if not lit(points[first]):
        status = "missing" if points[first] is None else "outside_level"
        a, b, sa, sb = None, None, status, status
    else:
        a, sa = end(-1)
        b, sb = end(1)
    width = None if a is None or b is None else b-a
    return dict(level=level, left=a, right=b, left_state=sa, right_state=sb,
                width_px=width, fraction=None if width is None else width/row["unit_px"])


def measure_document(doc, locate=None):
    if not isinstance(doc, dict) or set(doc) != {"channel", "direction", "levels", "rows"}:
        raise ValueError("Expected channel, direction, levels and rows")
    if doc["channel"] not in ("R","G","B") or doc["direction"] not in ("bright","dark"):
        raise ValueError("Choose R/G/B and bright/dark")
    levels, rows = doc["levels"], doc["rows"]
    if not isinstance(levels, list) or not 1 <= len(levels) <= 8:
        raise ValueError("Use one to eight display levels")
    if len(set(map(_number, levels))) != len(levels):
        raise ValueError("Use distinct display levels")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 256:
        raise ValueError("Specify one to 256 marked bands")
    groups = {}
    for row in rows:
        _mark(row)
        if "file" in row:
            if locate is None:
                raise ValueError("Use the measurement entry point with a local source file")
            groups.setdefault(locate(row["file"]), []).append(row)
    sampled = {}
    if groups:
        from PIL import Image
        for filename, group in groups.items():
            with Image.open(filename, formats=["JPEG", "PNG", "WEBP"]) as im:
                for row in group:
                    sampled[id(row)] = _sample(im, row, doc["channel"])
    result = []
    for row in rows:
        entry = {k:v for k,v in row.items() if k != "file"}
        if "file" in row:
            entry["samples"] = sampled[id(row)]
        entry["runs"] = [_span(entry, lev, doc["direction"] == "bright") for lev in levels]
        result.append(entry)
    return dict(channel=doc["channel"], direction=doc["direction"], levels=levels, rows=result)


def replay_data(report):
    rows = [{k:v for k,v in row.items() if k != "runs"} for row in report["rows"]]
    return dict(report, rows=rows)


def overlay(report):
    """A graph of measured signal, never a reconstructed image."""
    rows = report["rows"]
    height = 80 + 170 * len(rows)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="{height}" '
             f'viewBox="0 0 1020 {height}"><rect width="100%" height="100%" fill="#faf8f2"/>',
             '<g font-family="sans-serif" fill="#183340"><text x="24" y="32" font-size="21">'
             f'Visible band · {report["channel"]} / {report["direction"]}</text>',
             '<text x="24" y="56" font-size="14">Width in source pixels. Dotted lines show '
             'display levels. Unknown edges remain open.</text>']
    for j, row in enumerate(rows):
        y = 76+170*j
        lo, hi = row["x"]
        scale = 570/(hi-lo)
        base = y+149
        parts.append(f'<text x="24" y="{y+15}" font-size="15">{escape(row["name"])} '
                     f'· x {lo}–{hi} / y {row["y"]}</text>')
        marker = 24 + scale*(row["seed"]-lo)
        parts.append(f'<path d="M{marker:.2f},{y+28}v124" stroke="#cc9973" stroke-width="1.3"/>')
        for i, s in enumerate(row["runs"]):
            line = base-.46*s["level"]
            color = "#007462" if i == 0 else "#879a9e"
            parts.append(f'<path d="M24,{line:.2f}h570" stroke="{color}" stroke-dasharray="4 5"/>')
            for bound in ("left","right"):
                if s[bound] is not None:
                    cx = 24 + scale*(s[bound]-lo)
                    parts.append(f'<circle cx="{cx:.2f}" cy="{line:.2f}" r="4" fill="{color}"/>')
            width = (f'{s["width_px"]:.2f} px' if s["width_px"] is not None
                     else f'{s["left_state"]} / {s["right_state"]}')
            parts.append(f'<text x="630" y="{y+19+i*18}" font-size="14">'
                         f'{s["level"]:g}    ·    {width}</text>')
        path, pen = [], "M"
        for i, v in enumerate(row["samples"]):
            if v is None:
                pen = "M"
            else:
                path.append(f"{pen}{24+scale*i:.2f},{base-.46*v:.2f}")
                pen = "L"
        if path:
            parts.append('<path d="'+" ".join(path)+'" stroke="#233f50" stroke-width="1.6" fill="none"/>')
    return "".join(parts)+"</g></svg>"
