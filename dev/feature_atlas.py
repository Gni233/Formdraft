"""Render numbered source-pixel observations without detection or reconstruction."""
import argparse
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


INK, MUTED, BG = "#163145", "#526977", "#eff4f5"
COLORS = ("#007971", "#b84627", "#564da7", "#935181", "#2666a2", "#866112")
SEEN = ("visible", "partial")
STATES = dict(visible="可见", partial="局部", unknown="未知", occluded="遮挡", lowres="低清")


@lru_cache(maxsize=64)
def font(size, bold=False):
    for face in ("msyhbd.ttc" if bold else "msyh.ttc", "NotoSansCJK-Regular.ttc",
                 "PingFang.ttc", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            pass
    raise OSError("install a local TrueType font for the language in the annotations")


def _bounds(points, lengths, low, high, spacing):
    # At the end of each shorter leader, keep the longer line on the correct side.
    for gap in (9, 6, 3, 1, 0, None):
        lo, hi = [low]*len(points), [high]*len(points)
        if gap is not None:
            for i, a in enumerate(lengths):
                for j, b in enumerate(lengths):
                    if a < b:
                        r = a/b
                        if i < j:
                            lo[j] = max(lo[j], (points[i]+gap-r*points[j])/(1-r))
                        else:
                            hi[j] = min(hi[j], (points[i]-gap-r*points[j])/(1-r))
        for j in range(1, len(points)):
            lo[j] = max(lo[j], lo[j-1]+spacing)
        if all(a <= b for a, b in zip(lo, hi)):
            return lo, hi
    raise ValueError("too many marks for this margin")


def _place(points, low, high, spacing=46, lengths=()):
    """Keep label order and separate adjacent badges on a margin."""
    if high-low < (len(points)-1)*spacing:
        raise ValueError("too many numbered marks for the panel")
    # Subtracting the desired gap converts the layout to bounded isotonic regression.
    lo, hi = _bounds(points, lengths, low, high, spacing)
    blocks = []

    def pool(total, n, a, b):
        return min(b, max(a, total/n)), total, n, a, b

    for i, y in enumerate(points):
        blocks.append(pool(y-i*spacing, 1, lo[i]-i*spacing, hi[i]-i*spacing))
        while len(blocks) > 1 and blocks[-1][0] < blocks[-2][0]:
            _, a, n, l1, h1 = blocks.pop()
            _, b, m, l2, h2 = blocks.pop()
            blocks.append(pool(a+b, n+m, max(l1, l2), min(h1, h2)))
    values = [v for v, _, n, _, _ in blocks for _ in range(n)]
    return [v+i*spacing for i, v in enumerate(values)]


def _fit(d, x, y, text, size, width, color=INK, bold=False, anchor="lm"):
    while size > 12 and d.textlength(text, font=font(size, bold)) > width:
        size -= 1
    if d.textlength(text, font=font(size, bold)) > width:
        raise ValueError(f"shorten the caption: {text}")
    d.text((x, y), text, fill=color, font=font(size, bold), anchor=anchor)


def _load(view, base, features):
    p = Path(base) / view["file"]
    if view.get("sha256") and hashlib.sha256(p.read_bytes()).hexdigest() != view["sha256"].lower():
        raise ValueError(f"source hash changed: {p.name}")
    with Image.open(p) as source:
        l, t, r, b = view.get("crop", (0, 0, *source.size))
        if (not all(type(i) is int for i in (l, t, r, b))
                or not (0 <= l < r <= source.width and 0 <= t < b <= source.height)):
            raise ValueError("crop must lie within source and use integer pixel edges")
        src = source.crop((l, t, r, b)).convert("RGBA")
    image = Image.new("RGB", src.size, "#f7f8fa")
    image.paste(src, mask=src.getchannel("A"))
    marks = {}
    for m in view["marks"]:
        k, state = m["id"], m["certainty"]
        if k in marks or k not in features or state not in STATES:
            raise ValueError(f"duplicate or invalid mark {k} / {state}")
        points = list(m.get("samples", []))
        if m.get("anchor") is not None:
            points.append(m["anchor"])
        for path in m.get("paths", []):
            if len(path) < 2:
                raise ValueError("a line needs at least two points")
            points.extend(path)
        if state not in SEEN and points:
            raise ValueError(f"do not draw unobserved feature {k}")
        if state in SEEN and m.get("anchor") is None:
            raise ValueError(f"missing label anchor for {k}")
        for x, y in points:
            if (not all(type(v) in (float, int) and math.isfinite(v) for v in (x, y))
                    or not (l <= x < r and t <= y < b)):
                raise ValueError(f"point outside crop for {k}: {(x, y)}")
        marks[k] = m
    return image, (l, t), marks


def _annotate(d, box, project, marks, colors):
    left, top, right, bottom = box
    groups = [[], []]
    for m in marks:
        color = colors[m["id"]]
        for path in m.get("paths", []):
            pts = [project(p) for p in path]
            d.line(pts, width=6, fill="white", joint="curve")
            d.line(pts, width=3, fill=color, joint="curve")
        for point in m.get("samples", []):
            x, y = project(point)
            d.ellipse((x-4,y-4,x+4,y+4), fill=color, outline="white", width=2)
        x, y = project(m["anchor"])
        groups[int(x > (left+right)/2)].append((y, x, m["id"]))
    # An off-center detail may put nearly every anchor in one margin.
    if len(marks) >= 8 and min(map(len, groups))*4 < len(marks):
        ranked = sorted(groups[0]+groups[1], key=lambda p: p[1])
        cut = len(ranked)//2
        groups = [ranked[:cut], ranked[cut:]]
    for side, group in enumerate(groups):
        group.sort()
        u = right-26 if side else left+26
        slots = _place([a[0] for a in group], top+24, bottom-24,
                       lengths=[abs(x-u) for y, x, k in group])
        for (y, x, k), slot in zip(group, slots):
            c = colors[k]
            # Thin neutral leaders stay distinct from observed colored contours.
            d.line((u, slot, x, y), fill="white", width=3)
            d.line((u, slot, x, y), fill=MUTED, width=1)
            d.ellipse((x-6,y-6,x+6,y+6), fill="white", outline=c, width=3)
            d.ellipse((u-20,slot-20,u+20,slot+20), fill=c)
            _fit(d, u, slot-1, k, 20, 34, "white", True, "mm")


def _paste(sheet, image, x, y, width, height, origin):
    scale = min(width/image.width, height/image.height)
    w, h = max(1, round(image.width*scale)), max(1, round(image.height*scale))
    left, top = x+(width-w)//2, y+(height-h)//2
    sheet.paste(image.resize((w, h), Image.Resampling.NEAREST), (left, top))

    def project(point):
        return (left + (point[0]-origin[0]+.5)*w/image.width,
                top + (point[1]-origin[1]+.5)*h/image.height)
    return project


def render(doc, base=".", layer=None):
    all_features = {f["id"]: f for f in doc["features"]}
    if (len(all_features) != len(doc["features"]) or not doc["views"]
            or any(not isinstance(k, str) or not k.strip() for k in all_features)):
        raise ValueError("supply unique IDs and at least one view")
    layers = list(dict.fromkeys(f.get("layer", "要素") for f in all_features.values()))
    colors = {k: COLORS[layers.index(f.get("layer", "要素")) % len(COLORS)]
              for k, f in all_features.items()}
    features = {k: f for k, f in all_features.items() if layer is None or f.get("layer", "要素") == layer}
    if not features:
        raise ValueError("no features in selection")
    views = []
    for name, view in doc["views"].items():
        image, origin, marks = _load(view, base, all_features)
        keep = [m for k, m in marks.items() if k in features and m["certainty"] in SEEN]
        views.append((view.get("title", name), image, origin, marks, keep, view.get("note", "")))
    columns = doc.get("columns", 3)
    if type(columns) is not int or columns not in (1, 2, 3):
        raise ValueError("columns must be 1, 2 or 3")
    cols = min(columns, len(views))
    pw = 636 if cols == 3 else 810
    width = cols*pw+32
    aspect = max(im.height/im.width for _, im, *_ in views)
    raw = 172 if doc.get("show_source", aspect < 1.65) else 0
    busiest = 0
    for _, im, (l, _), _, keep, _ in views:
        count = sum(m["anchor"][0]-l+.5 > im.width/2 for m in keep)
        busiest = max(busiest, count, len(keep)-count)
    h = max(285, min(1330, round((pw-128)*aspect)), busiest*46+6)
    step = raw+h+124
    legend = 110+step*math.ceil(len(views)/cols)
    sheet = Image.new("RGB", (width, legend+74+math.ceil(len(features)/cols)*80), BG)
    d = ImageDraw.Draw(sheet)
    title = doc.get("title", "多视图要素图谱")
    _fit(d, 23, 32, title + ("    /    "+layer if layer else ""), 35, width-46, bold=True)
    _fit(d, 23, 79, doc.get("note", "只画可辨的采样与折线，断口留空。"), 22, width-46, MUTED)
    for i, (title, image, origin, marks, keep, note) in enumerate(views):
        x, y = 16+(i % cols)*pw, 110+(i//cols)*step
        d.rounded_rectangle((x+6, y, x+pw-6, y+step-15), radius=12, fill="white")
        _fit(d, x+24, y+30, title, 25, pw-200, bold=True)
        _fit(d, x+pw-21, y+30, f"{image.width} × {image.height} px", 17, 134, MUTED, anchor="rm")
        if raw:
            _paste(sheet, image, x+15, y+55, pw-30, raw-9, origin)
        top = y+55+raw
        project = _paste(sheet, image, x+64, top, pw-128, h, origin)
        _annotate(d, (x+10, top, x+pw-10, top+h), project, keep, colors)
        _fit(d, x+24, top+h+25, note, 19, pw-48, MUTED)
    _fit(d, 23, legend+16, "要素与责任席    /    状态按图序排列，未标、遮挡或低清处不补线", 21, width-46, bold=True)
    for i, (k, f) in enumerate(features.items()):
        x, y = 24+(i % cols)*pw, legend+45+(i//cols)*80
        d.rounded_rectangle((x, y, x+47, y+37), radius=8, fill=colors[k])
        _fit(d, x+23, y+17, k, 20, 42, "white", True, "mm")
        _fit(d, x+61, y+16, f["name"], 22, pw-287, INK, True)
        _fit(d, x+pw-25, y+16, f["owner"], 19, 186, colors[k], anchor="rm")
        states = [STATES[v[3][k]["certainty"]] if k in v[3] else "未标" for v in views]
        _fit(d, x+61, y+48, "  /  ".join(states), 18, pw-92, MUTED)
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--layer")
    args = parser.parse_args()
    try:
        doc = json.loads(args.input.read_text(encoding="utf-8-sig"))
        sheet = render(doc, args.input.parent, args.layer)
        with args.output.open("xb") as out:
            sheet.save(out, format="PNG")
    except (OSError, KeyError, ValueError, TypeError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
