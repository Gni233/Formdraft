"""A local two-control corrective for matching, pre-skin XYZ samples.

No Blender dependency. Inputs are resolved action amounts on [0, 1].
A peak at the lower or upper endpoint defines a one-sided ramp.
"""
from math import isfinite


def tent(value, knots):
    """Linear interpolation on either side of one authored sample."""
    lo, peak, hi = knots
    if not (0 <= lo <= peak <= hi <= 1 and lo < hi and 0 <= value <= 1):
        raise ValueError("Expected normalized input and ordered knots of nonzero width")
    if (lo == peak != 0) or (hi == peak != 1):
        raise ValueError("Only a domain endpoint may use a one-sided ramp")
    if value == peak:
        return 1.0
    if value <= lo or value >= hi:
        return 0.0
    if value < peak:
        return (value - lo) / (peak - lo)
    return (hi - value) / (hi - peak)


def weight(a, b, a_knots, b_knots):
    """Weight of one corrective, not the base action weights."""
    return tent(a, a_knots) * tent(b, b_knots)


def corrective_key(basis, mixed, sculpt):
    """Return absolute coordinates for a key relative to basis.

    mixed is the existing combination at the chosen peak, excluding this key.
    sculpt is the desired result there. All three use the same local coordinates
    and point identities. The caller owns correspondence and all other controls.
    """
    if not len(basis) or not len(basis) == len(mixed) == len(sculpt):
        raise ValueError("Match all three nonempty point sets")
    out = []
    for base, old, goal in zip(basis, mixed, sculpt):
        if any(len(p) != 3 for p in (base, old, goal)):
            raise ValueError("Expected XYZ triples")
        xyz = tuple(x + (z - y) for x, y, z in zip(base, old, goal))
        if not all(map(isfinite, xyz)):
            raise ValueError("Nonfinite corrective point")
        out.append(xyz)
    return out


def mouth_example(smile, opening, press=0.0):
    """Synthetic section. Smaller Y is in front. Single movable ink point."""
    if not all(0 <= v <= 1 for v in (smile, opening, press)):
        raise ValueError("Expected action amounts in [0,1]")
    a = opening * (1 - press)
    # At the selected section the support bulges early in the combined action.
    # This polynomial defines just the fixture, never a production lip model.
    support_y = -0.8 * smile * a * (1 - a)**3
    ink_y = -0.065
    # A hand-authored repair at full smile, quarter opening. Protect the
    # existing rise of the corner and the independently driven jaw height.
    basis = [(0, ink_y, 0), (0, 0, -1)]
    old = [(1, ink_y, 1), (0, 0, -1.25)]
    goal = [(1, -0.149375, 1), old[1]]
    key = corrective_key(basis, old, goal)
    w = weight(smile, a, (0, 1, 1), (0, .25, .5))
    after = ink_y + w * (key[0][1] - ink_y)
    return dict(open_effective=a, weight=w, gap_before=support_y - ink_y,
                gap_after=support_y - after, jaw_delta=key[1][2] - basis[1][2])


def eye_example(blink, gaze):
    """Synthetic vertical section. Gaze is signed, blink is per eye."""
    if not (0 <= blink <= 1 and -1 <= gaze <= 1):
        raise ValueError("Expected blink in [0,1] and gaze in [-1,1]")
    # Peaks for the two directions remain independent. One local adjustment
    # lifts the upper edge only during a partial blink looking up.
    up, down = max(gaze, 0), max(-gaze, 0)
    w = weight(blink, up, (0, .5, 1), (0, 1, 1))
    upper = (1 - blink) * (2 + .25 * up - .5 * down) + .2 * w
    lower = (1 - blink) * (-1 + .10 * up - .1 * down)
    return dict(upper=upper, lower=lower, weight=w, gap=upper - lower, disc_z=gaze)


if __name__ == "__main__":
    for opening in (0, .125, .25, .375, .5, 1):
        q = mouth_example(1, opening)
        print(f"open={opening:g}  w={q['weight']:g}  "
              f"gap={q['gap_before']:.6f} -> {q['gap_after']:.6f}")
    for blink in (0, .5, 1):
        for gaze in (-1, 0, 1):
            q = eye_example(blink, gaze)
            print(f"blink={blink:g}  gaze={gaze:g}  w={q['weight']:g}  "
                  f"gap={q['gap']:g}  disc={q['disc_z']:g}")
