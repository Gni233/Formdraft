"""Connect two compatible open front sheets. Python 3, standard library only.

X right in the front image, -Y forward, Z up. Pass *point functions*,
not the face lists of two finished meshes. No private assets or face presets.
"""
from math import asin, cos, dist, isfinite, pi, sin, sqrt


def _ring(points):
    row = [tuple(map(float, p)) for p in points]
    if not all(len(p) == 3 and all(map(isfinite, p)) for p in row):
        raise ValueError("Supply finite XYZ positions")
    if any(p[2] != row[0][2] for p in row):
        raise ValueError("A station must share one physical height")
    if any(a[0] >= b[0] for a, b in zip(row, row[1:])):
        raise ValueError("Columns reversed or collapsed. Revisit the physical rails")
    return row


def _between(prev, low, high, after, t):
    # Cubic Hermite evaluated in physical Z. Tangents come from the adjacent
    # *spatial secants*. The sampled mesh need not be continuously differentiable.
    gap = high[0][2] - low[0][2]
    l = t * (1-t)**2 * gap / (low[0][2] - prev[0][2])
    r = -t*t * (1-t) * gap / (after[0][2] - high[0][2])
    m = t*t * (3-2*t)
    z = low[0][2] + t*gap
    for p, a, b, q in zip(prev, low, high, after):
        x, y = (a[i] + m*(b[i]-a[i]) + l*(a[i]-p[i]) + r*(q[i]-b[i])
                for i in (0, 1))
        yield x, y, z


def join(upper_point, lower_point, z_tip, z_low, *, half=24, lower=24, gap=12, upper=32):
    """Return vertices and zero-based faces ordered from a single pole upwards.

    upper_point(u,h) covers signed columns u=-1..1 and top-to-bottom h=0..1.
    lower_point(z,t) uses X=W(z)*sin(t), t in [-pi/2, pi/2], W(tip)=0.
    At z_low the lower sheet stops *below* the bottom of the upper sheet.
    A shared width fraction is an explicit design assumption at these two cuts.
    """
    if any(type(k) is not int or k < 2 for k in (half, lower, gap, upper)):
        raise ValueError("Use at least two segments per range")
    if not z_tip < z_low:
        raise ValueError("A rounded bottom needs a positive height")
    cols = range(-half, half+1)
    top = [_ring(upper_point(k/half, 1-j/upper) for k in cols)
           for j in range(upper+1)]
    rim = top[0]
    width = rim[-1][0]
    if not (z_low < rim[0][2] and width > 0 and rim[half][0] == 0
            and all(abs(a[0] + b[0]) <= 1e-10*width for a,b in zip(rim,reversed(rim)))):
        raise ValueError("Leave a gap and use a centred, X-symmetric upper cut")
    angles = [-pi/2] + [asin(x/width) for x, _, _ in rim[1:-1]] + [pi/2]
    pole = tuple(map(float, lower_point(z_tip, 0.)))
    if (len(pole) != 3 or not all(map(isfinite, pole)) or pole[2] != z_tip
            or pole[0] != 0 or not all(dist(lower_point(z_tip,a), pole) <= 1e-10*width
                                       for a in angles)):
        raise ValueError("A flat or multi-point bottom needs its own construction")
    bottom = []
    for j in range(1, lower+1):
        z = z_low if j == lower else z_tip + (z_low-z_tip)*(j/lower)**2
        row = _ring(lower_point(z,a) for a in angles)
        if row[0][2] != z or any(abs(p[0] - row[-1][0]*sin(a)) > 1e-10*abs(row[-1][0])
                                  for p,a in zip(row,angles)):
            raise ValueError("Check lower height and transverse angle convention")
        bottom.append(row)
    if any(a[0][2] >= b[0][2] for band in (bottom,top) for a,b in zip(band,band[1:])):
        raise ValueError("Stations must rise without folding")
    bridge = [_ring(_between(*bottom[-2:], *top[:2], j/gap)) for j in range(1,gap)]
    rows = bottom + bridge + top
    if any(a[0][2] >= b[0][2] for a,b in zip([[pole]]+rows,rows)):
        raise ValueError("Resolution exceeds the available vertical precision")
    n = len(rim)
    vertices = [pole] + [p for row in rows for p in row]
    faces = [(0, k+2, k+1) for k in range(n-1)]
    for j in range(len(rows)-1):
        for i in range(n-1):
            k = 1 + j*n + i
            faces.append((k, k+1, k+1+n, k+n))
    return vertices, faces


def example():
    """Unitless, non-anatomical cap. The two halves use different spacing."""
    def upper(u,h):
        a = pi/2 * (u + .15*u*(1-u*u))
        z = 4 - 2*h
        return (2.4+.3*(z-2))*sin(a), -(1.8+.2*(z-2))*cos(a), z

    def lower(z,a):
        return 1.8*sqrt(z)*sin(a), -1.5*sqrt(z)*cos(a), z

    return join(upper, lower, 0., 1.)


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new OBJ for an abstract cap")
    args = parser.parse_args()
    vertices, faces = example()
    with args.output.open("x", encoding="ascii") as file:
        file.write("# Open surface example, -Y forward and Z up, arbitrary units\n")
        for point in vertices:
            file.write("v %.15g %.15g %.15g\n" % point)
        for face in faces:
            file.write("f " + " ".join(str(i+1) for i in face) + "\n")
    print(len(vertices), "vertices,", len(faces), "faces")
