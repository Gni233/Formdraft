"""Check one intended taper, sampled at regular image rows, without inferring a hidden side."""
import argparse
import json
import math
from pathlib import Path
import sys


def example():
    return dict(layer="skin", step_px=1, arm_steps=1, max_outward_px=.2,
                max_relax_deg=10, max_turn_deg=25,
                rows=[[0, 10, 30], [1, 11, 29], [2, 10.5, None],
                      [3, 11, 27], [4, 12, 26]])


def _number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("expected a finite number or null for a missing x")
    return value


def _runs(xs, missing):
    start = None
    for i, x in enumerate(xs):
        if (x is None) == missing:
            if start is None:
                start = i
        elif start is not None:
            yield start, i
            start = None
    if start is not None:
        yield start, len(xs)


def _excursions(y, x, start, stop):
    """One loss from each running maximum, including gradual and flat-topped reversals."""
    low = peak = bottom = start
    for i in range(start + 1, stop + 1):
        if i == stop or x[i] >= x[peak]:
            if x[bottom] < x[peak]:
                yield dict(start_y=y[peak], bottom_y=y[bottom],
                           outward_px=x[peak]-x[bottom], prior_inward_px=x[peak]-x[low])
                low = bottom
            peak = bottom = i
        elif x[i] < x[bottom]:
            bottom = i


def _side(y, x, arm, outward, relax, turn):
    gaps = [[y[a], y[b-1]] for a, b in _runs(x, True)]
    events, angles = [], []
    has_pair = False
    for lo, end in _runs(x, False):
        has_pair |= end - lo > 1
        events.extend(_excursions(y, x, lo, end))
        for i in range(lo + arm, end - arm):
            before = math.degrees(math.atan2(x[i]-x[i-arm], y[i]-y[i-arm]))
            after = math.degrees(math.atan2(x[i+arm]-x[i], y[i+arm]-y[i]))
            angles.append(dict(y=y[i], before_deg=before, after_deg=after,
                               change_deg=after-before))
    n = sum(a is not None for a in x)
    state = ("missing" if not n else "short" if not angles else
             "partial" if gaps else "complete")
    checked = []
    for event in events:
        if event["outward_px"] > outward:
            event["kind"] = ("in_then_out" if event["prior_inward_px"] > outward
                             else "outward")
            checked.append(event)
    largest = max((e["outward_px"] for e in events), default=0.)
    return dict(coverage=state, measured=n, gaps_y=gaps, checked_turns=len(angles),
                max_outward_px=largest if has_pair else None,
                excursions=checked,
                min_change=min(angles, key=lambda r: r["change_deg"], default=None),
                max_change=max(angles, key=lambda r: r["change_deg"], default=None),
                easing=[r for r in angles if r["change_deg"] < -relax
                        and r["after_deg"] >= 0],
                corners=[r for r in angles if abs(r["change_deg"]) > turn])


def measure(*, layer, rows, step_px, arm_steps, max_outward_px, max_relax_deg, max_turn_deg):
    """rows are [y, screen_left_x, screen_right_x]; each layer is measured separately."""
    if layer not in ("skin", "visible", "color"):
        raise ValueError("identify skin, visible or color; never insert a mirrored edge")
    if type(arm_steps) is not int or arm_steps < 1 or _number(step_px) <= 0:
        raise ValueError("use a positive row spacing and positive integral arm_steps")
    if any(_number(t) < 0 for t in (max_outward_px, max_relax_deg, max_turn_deg)):
        raise ValueError("provide nonnegative project tolerances")
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("supply rows, retaining nulls for missing measurements")
    ys, left, right = [], [], []
    for v, a, b in rows:
        _number(v)
        if ys and (v <= ys[-1] or not math.isclose(v-ys[-1], step_px, rel_tol=1e-8)):
            raise ValueError("rows must increase by step_px; mark missing x with null")
        ys.append(v)
        left.append(None if a is None else _number(a))
        right.append(None if b is None else -_number(b))
        if a is not None and b is not None and a >= b:
            raise ValueError("screen left and right must be ordered across a nonzero width")
    limits = dict(outward_px=max_outward_px, relax_deg=max_relax_deg, turn_deg=max_turn_deg)
    report = dict(layer=layer, y_range=[ys[0], ys[-1]], step_px=step_px,
                  arm_px=arm_steps*step_px, limits=limits)
    for side, x in (("left", left), ("right", right)):
        report[side] = _side(ys, x, arm_steps, max_outward_px, max_relax_deg, max_turn_deg)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--example", action="store_true")
    src.add_argument("input", nargs="?", help="JSON file, or - for stdin")
    args = parser.parse_args()
    if args.example:
        result = example()
    else:
        data = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        result = measure(**json.loads(data))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, OverflowError) as exc:
        sys.exit(str(exc))
