"""Posterior relief from attributed section_profile cuts. World mm, +Y posterior."""
import argparse
import json
from pathlib import Path

if __package__:
    from .section_profile import depths
    from .torso_sections import _difference, _lines, _number
else:
    from section_profile import depths
    from torso_sections import _difference, _lines, _number


def _read(cut, xs, *, strap=False):
    lines = _lines(cut)
    tags = cut.get("use", ["unknown"] * len(xs))
    if not isinstance(tags, list) or len(tags) != len(xs):
        raise ValueError("one attribution per signed offset required")
    expected = {"pair": 2} if strap else {"pair": 2, "back": 1}
    for x, tag in zip(xs, tags):
        if tag in ("unknown", "hidden", "mixed"):
            yield tag, None
        elif tag in expected:
            hits = depths(lines, x)["hits_mm"]
            if len(hits) != expected[tag]:
                yield "hit_mismatch", None
            else:
                yield tag, hits
        else:
            raise ValueError("invalid layer attribution")


def _row(cut):
    z = _number(cut["z_mm"])
    center = _number(cut["center_x_mm"])
    offsets = list(map(_number, cut["offsets_mm"]))
    if offsets != sorted(set(offsets)) or 0 not in offsets or not offsets[0] < 0 < offsets[-1]:
        raise ValueError("include zero and ascending distinct offsets on both sides")
    xs = [center + x for x in offsets]
    samples = []
    for dx, (state, hits) in zip(offsets, _read(cut, xs)):
        samples.append(dict(dx_mm=dx, state=state, back_y_mm=hits[-1] if hits else None))
    ys = {s["dx_mm"]: s["back_y_mm"] for s in samples}
    for s in samples:
        s["above_center_mm"] = _difference(s["back_y_mm"], ys[0])
    if "strap" in cut:
        strap = cut["strap"]
        if _number(strap["z_mm"]) != z:
            raise ValueError("body and strap cuts must share height")
        for s, (state, hits) in zip(samples, _read(strap, xs, strap=True)):
            inner, outer = hits or (None, None)
            s.update(strap_state=state, inner_y_mm=inner, outer_y_mm=outer,
                     inner_gap_y_mm=_difference(inner, s["back_y_mm"]),
                     outer_gap_y_mm=_difference(outer, s["back_y_mm"]))

    # Match equal distances only. Never reflect a known side into an unknown one.
    pairs = []
    for dx in offsets:
        if dx <= 0 or -dx not in ys:
            continue
        a, b = ys[-dx], ys[dx]
        chord = None if a is None or b is None else (a+b)/2
        pairs.append(dict(radius_mm=dx, chord_over_center_mm=_difference(chord, ys[0]),
                          plus_minus_mm=_difference(b, a)))
    known = [(dx, y) for dx, y in ys.items() if y is not None]
    return dict(z_mm=z, center_x_mm=center, center_y_mm=ys[0],
                sampled_max_y_mm=max((y for _, y in known), default=None),
                complete=len(known) == len(xs), samples=samples, pairs=pairs)


def measure(*, pose, layer, sections, units="mm"):
    """One actual pose and one identified back layer. Optional same-plane strap per cut."""
    if units != "mm" or not all(isinstance(s, str) and s.strip() for s in (pose, layer)):
        raise ValueError("require millimetres and nonempty pose and layer labels")
    rows = [_row(cut) for cut in sections]
    if not rows or len({r["z_mm"] for r in rows}) != len(rows):
        raise ValueError("supply one or more distinct heights for this pose")
    return dict(units=units, pose=pose, layer=layer, rows=rows)


def example():
    """Two synthetic slices with the same outer depth and different central relief."""
    def line(y):
        return [[-3, y], [3, y]]

    def cut(z, middle):
        return dict(z_mm=z, center_x_mm=0, offsets_mm=[-2, 0, 2],
                    use=["back"]*3, segments_xy_mm=[
                        [[-3, 3], [-2, 4]], [[-2, 4], [0, middle]],
                        [[0, middle], [2, 4]], [[2, 4], [3, 3]]],
                    strap=dict(z_mm=z, use=["pair"]*3, segments_xy_mm=[line(5), line(6)]))
    return dict(units="mm", pose="rest", layer="surface", sections=[cut(2, 4), cut(1, 2)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--demo", action="store_true")
    choice.add_argument("--example", action="store_true")
    choice.add_argument("--input", type=Path)
    parser.add_argument("--out", type=Path, help="new JSON file, otherwise stdout")
    cfg = parser.parse_args()
    data = json.loads(cfg.input.read_text(encoding="utf-8-sig")) if cfg.input else example()
    result = data if cfg.example else measure(**data)
    text = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
    if cfg.out:
        with cfg.out.open("x", encoding="utf-8") as stream:
            print(text, file=stream)
    else:
        print(text)
