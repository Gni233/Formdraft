"""Analytic envelope for fitting hair. Inputs and outputs of ring are in metres."""
from bisect import bisect_right
from functools import lru_cache
from math import sin, cos

# Horizontal sections in millimetres, from chin to crown.
# Height, half breadth, anterior limit, lateral Y, posterior limit.
SECTIONS = (
    (1435,    0, -63, -63, -63),
    (1435.6,  6, -68, -62, -56),
    (1437,   11, -72, -60, -45),
    (1440,   17, -75, -55, -32),
    (1447,   25, -78, -45, -12),
    (1455, 33.5, -79, -34,   8),
    (1464,   41, -79, -20,  25),
    (1475,   49, -82,   1,  47),
    (1495,   62, -82,   4,  76),
    (1520,   69, -81,   5,  90),
    (1542,   71, -79,   6,  96),
    (1562,   72, -81,   7,  97),
    (1582,   73, -78,   8,  95),
    (1600,   70, -72,   9,  90),
    (1615,   63, -62,  10,  81),
    (1630,   50, -46,  11,  68),
    (1640,   33, -25,  12,  50),
    (1645,   18,  -8,  12,  32),
    (1646.5,  9,   2,  12,  22),
    (1647,    0,  12,  12,  12),
)
_HEIGHTS = tuple(row[0] for row in SECTIONS)


@lru_cache(maxsize=2048)
def section(z):
    """Return the four interpolated dimensions at height z in mm."""
    z = min(max(_HEIGHTS[0], z), _HEIGHTS[-1])
    i = min(bisect_right(_HEIGHTS, z)-1, len(SECTIONS)-2)
    a, b = SECTIONS[i:i+2]
    before = SECTIONS[max(0, i-1)]
    after = SECTIONS[min(i+2, len(SECTIONS)-1)]
    h = b[0] - a[0]
    t = (z-a[0])/h
    result = []
    for j in range(1, 5):
        m = h * (b[j]-before[j]) / (b[0]-before[0])
        n = h * (after[j]-a[j]) / (after[0]-a[0])
        result.append(a[j] + (b[j]-a[j])*t*t*(3-2*t)
                      + t*(1-t)*((1-t)*m-t*n))
    return tuple(result)


def ring(z, angle):
    """Sample the bare head. Radians run from front towards character left.

    Ignores the features, ears and relief around the cheeks and jaw.
    """
    if not 1.435 <= z <= 1.647:
        raise ValueError("z must be in the head envelope [1.435, 1.647] m")
    rx, front, side, back = section(z*1000)
    c = cos(angle)
    y = side + ((front if c >= 0 else back)-side)*abs(c)**.88
    return (rx*sin(angle)/1000, y/1000, z)
