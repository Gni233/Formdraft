"""Check whether a segment difference survives two choices of scale."""
import argparse
import json
import math
import sys
from collections.abc import Mapping
from numbers import Real
from pathlib import Path


def example():
    """Invented metre measurements in the layout of rig_proportions.measure."""
    return {
        "side": "L", "tolerance": .01,
        "candidate": dict(trunk_chord_m=.48, shoulder_span_m=.36, hip_span_m=None,
                          sides={"L": dict(upper_arm_m=.325, forearm_m=.23,
                                           thigh_m=.42, shank_m=.42)}),
        "reference": dict(trunk_chord_m=.40, shoulder_span_m=.34, hip_span_m=.16,
                          sides={"L": dict(upper_arm_m=.25, forearm_m=.20,
                                           thigh_m=.40, shank_m=.40)}),
    }


def _positive(x, name):
    if isinstance(x, bool) or not isinstance(x, Real) or not 0 < x < math.inf:
        raise ValueError(f"expected a positive finite length for {name}")
    return float(x)


def _read(sample, side):
    if not isinstance(sample, Mapping) or not isinstance(sample.get("sides"), Mapping):
        raise ValueError("expected a rig measurement with sides")
    limb = sample["sides"].get(side)
    if not isinstance(limb, Mapping):
        raise ValueError(f"missing side {side}")
    trunk = _positive(sample.get("trunk_chord_m"), "trunk_chord_m")
    segments = {}
    for key in ("shoulder_span_m", "hip_span_m", "upper_arm_m", "forearm_m", "thigh_m", "shank_m"):
        x = (sample if key.endswith("_span_m") else limb).get(key)
        if x is None and key not in ("thigh_m", "shank_m"):
            segments[key] = None
        else:
            segments[key] = _positive(x, key)
    chain = math.fsum((trunk, segments["thigh_m"], segments["shank_m"]))
    return segments, dict(chain=_positive(chain, "chain"), trunk=trunk)


def compare(candidate, reference, side, tolerance=0.0):
    """Compare rig_proportions.measure outputs on one side. Tolerance is fractional."""
    if side not in ("L", "R"):
        raise ValueError("side must be L or R")
    if isinstance(tolerance, bool) or not isinstance(tolerance, Real) or not 0 <= tolerance < 1:
        raise ValueError("tolerance must be a fraction in [0, 1)")
    a, da = _read(candidate, side)
    b, db = _read(reference, side)
    rows = {}
    for key, x in a.items():
        y = b[key]
        if x is None or y is None:
            rows[key] = dict(state="unavailable", chain=None, trunk=None)
            continue
        row = {}
        signs = []
        for scale in ("chain", "trunk"):
            left = _positive(x / da[scale], key)
            right = _positive(y / db[scale], key)
            delta = _positive(left / right, key) - 1
            row[scale] = dict(candidate=left, reference=right, delta=delta)
            # Absorb floating-point roundoff at the boundary, including uniform scaling.
            near = abs(delta) <= tolerance + 1e-14
            signs.append(0 if near else (1 if delta > 0 else -1))
        row["state"] = {(1, 1): "larger", (-1, -1): "smaller", (0, 0): "within",
                        (-1, 1): "reversed", (1, -1): "reversed"}.get(tuple(signs), "one_scale")
        rows[key] = row
    return dict(side=side, tolerance=float(tolerance),
                denominators_m=dict(candidate=da, reference=db), segments=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON comparison request, or - for stdin")
    parser.add_argument("--example", action="store_true", help="print synthetic input JSON")
    args = parser.parse_args()
    if args.example == (args.input is not None):
        parser.error("provide a JSON file, - for stdin, or --example")
    if args.example:
        result = example()
    else:
        try:
            raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
            result = compare(**json.loads(raw.decode("utf-8-sig")))
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
