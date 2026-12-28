"""Facial controls and sample mixing rules, usable without Blender."""
from math import isfinite

SIDES = ("Left", "Right")
CHANNELS = tuple(stem + side for stem in (
    "eyeBlink", "eyeSquint", "eyeWide", "browOuterUp", "browDown",
    "mouthSmile", "mouthFrown"
) for side in SIDES) + (
    "browInnerUp", "lookLeft", "lookRight", "lookUp", "lookDown", "jawOpen",
    "mouthPucker", "mouthStretch", "mouthClose", "cheekPuff", "aa", "ih",
    "ou", "ee", "oh"
)

# Input poses, not serialized VRM bindings. Emotion recipes are artistic choices.
PRESETS = {k: {k: 1.0} for k in (
    "aa", "ih", "ou", "ee", "oh", "lookUp", "lookDown", "lookLeft", "lookRight"
)}
PRESETS.update({
    "neutral": {},
    "blink": {"eyeBlinkLeft": 1., "eyeBlinkRight": 1.},
    "blinkLeft": {"eyeBlinkLeft": 1.},
    "blinkRight": {"eyeBlinkRight": 1.},
    "happy": {"mouthSmileLeft": .9, "mouthSmileRight": .9,
              "eyeSquintLeft": .55, "eyeSquintRight": .55},
    "angry": {"browDownLeft": .95, "browDownRight": .95,
              "mouthFrownLeft": .65, "mouthFrownRight": .65},
    "sad": {"browInnerUp": .9, "mouthFrownLeft": .8, "mouthFrownRight": .8,
            "lookDown": .28},
    "relaxed": {"eyeBlinkLeft": .3, "eyeBlinkRight": .3,
                "mouthSmileLeft": .3, "mouthSmileRight": .3},
    "surprised": {"browOuterUpLeft": .85, "browOuterUpRight": .85, "browInnerUp": .9,
                  "eyeWideLeft": .9, "eyeWideRight": .9, "oh": .62},
})


def normalized(pose):
    """Reject unknown names and non-finite values. Fill missing channels with zero."""
    unknown = set(pose) - set(CHANNELS)
    if unknown:
        raise ValueError(f"Unknown facial controls: {sorted(unknown)}")
    result = {}
    for name in CHANNELS:
        value = float(pose.get(name, 0.))
        if not isfinite(value):
            raise ValueError(f"Non-finite value for {name}")
        result[name] = min(1., max(0., value))
    return result


def _mix(p, peak):
    """Use positive and negative parts so opposing controls cancel."""
    h = p["lookLeft"] - p["lookRight"]
    v = p["lookUp"] - p["lookDown"]
    a, i, u, e, o = (p[k] for k in ("aa", "ih", "ou", "ee", "oh"))
    total = peak(1, a+i+u+e+o)
    gape = peak(p["jawOpen"], (a+.23*i+.26*u+.48*e+.68*o)/total)
    rounded = peak(p["mouthPucker"], (u+.72*o)/total)
    spread = peak(p["mouthStretch"], (.92*i+.55*e)/total)
    result = {
        "jawOpen": gape*(1-p["mouthClose"]),
        "mouthPucker": rounded,
        "mouthStretch": spread*(1-rounded),
        "cheekPuff": p["cheekPuff"],
        "browInnerUp": p["browInnerUp"],
        "lookLeft": peak(0, h),
        "lookRight": peak(0, 0-h),
        "lookUp": peak(0, v),
        "lookDown": peak(0, 0-v),
        "curveX": h*h,
        "curveZ": v*v,
    }
    for side in SIDES:
        blink = p["eyeBlink"+side]
        narrow = p["eyeSquint"+side] - p["eyeWide"+side]
        grin = p["mouthSmile"+side] - p["mouthFrown"+side]
        result.update({
            "eyeBlink"+side: blink,
            "eyeSquint"+side: (1-blink)*peak(0, narrow),
            "eyeWide"+side: (1-blink)*peak(0, 0-narrow),
            "followUp"+side: (1-blink)*result["lookUp"],
            "followDown"+side: (1-blink)*result["lookDown"],
            "browOuterUp"+side: p["browOuterUp"+side],
            "browDown"+side: (1-p["browInnerUp"])*p["browDown"+side],
            "mouthSmile"+side: peak(0, grin)*(1-.46*rounded),
            "mouthFrown"+side: peak(0, 0-grin)*(1-.32*rounded),
        })
    return result


def weights(pose):
    """Return mesh key weights for a complete input pose."""
    return _mix(normalized(pose), max)


class _Expr:
    """Trace the same arithmetic into Blender's simple driver expressions."""
    def __init__(self, text, sources):
        self.text = text
        self.sources = sources

    def __str__(self):
        return self.text

    def op(self, other, op, reverse=False):
        a, b = (other, self) if reverse else (self, other)
        return _Expr(f"({a}{op}{b})", self.sources | getattr(other, "sources", {}))

    def __add__(self, b):
        return self.op(b, "+")

    def __sub__(self, b):
        return self.op(b, "-")

    def __rsub__(self, a):
        return self.op(a, "-", True)

    def __mul__(self, b):
        return self.op(b, "*")

    __rmul__ = __mul__

    def __truediv__(self, b):
        return self.op(b, "/")


def drivers():
    """Map each expression key to (simple expression, variable-to-control map)."""
    def peak(a, b):
        return _Expr(f"max({a},{b})", getattr(a, "sources", {}) | getattr(b, "sources", {}))

    inputs = {k: _Expr(f"v{i}", {f"v{i}": k}) for i, k in enumerate(CHANNELS)}
    return {k: (v.text, v.sources) for k, v in _mix(inputs, peak).items()}
