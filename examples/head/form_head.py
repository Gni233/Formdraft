"""Construct a stylized, editable adult head. All private geometry math uses mm.

Public build() appends an independent set of objects to the active collection.
There are no runtime dependencies beyond Blender's built-in shape key drivers.
"""
from collections import defaultdict
from math import asin, cos, exp, pi, sin, sqrt

import bpy

if __package__:
    from . import key_tools, scalp, signals
else:
    import key_tools, scalp, signals

CHANNELS = signals.CHANNELS
PRESETS = signals.PRESETS
weights = signals.weights
SKIN = (.86, .55, .44)
INK = (.032, .009, .014)
BROW = (.097, .024, .020)
RULES = signals.drivers()


def clamp(v):
    return max(0., min(1., v))


def smooth(v):
    v = clamp(v)
    return v*v*(3.-2.*v)


def bell(v, width):
    return exp(-(v/width)**2)


def mix(a, b, f):
    t = clamp(f)
    return tuple(x+(y-x)*t for x, y in zip(a, b))


def side_name(sign):
    return "Left" if sign > 0 else "Right"


def material(name, base, glow):
    """Linear vertex colours and a soft ambient floor for Standard display."""
    mat = bpy.data.materials.new("Face." + name)
    mat.diffuse_color = (*base, 1.)
    mat.use_nodes = True
    graph = mat.node_tree
    graph.nodes.clear()
    def node(kind, x, y):
        n = graph.nodes.new(kind)
        n.location = x, y
        return n
    tone = node('ShaderNodeVertexColor', -560, 80)
    tone.layer_name = "Tones"
    diffuse = node('ShaderNodeBsdfDiffuse', -320, 130)
    diffuse.inputs["Roughness"].default_value = .35
    light = node('ShaderNodeEmission', -320, -80)
    blend = node('ShaderNodeMixShader', -60, 110)
    blend.inputs[0].default_value = glow
    output = node('ShaderNodeOutputMaterial', 160, 110)
    graph.links.new(tone.outputs["Color"], diffuse.inputs["Color"])
    graph.links.new(tone.outputs["Color"], light.inputs["Color"])
    graph.links.new(diffuse.outputs[0], blend.inputs[1])
    graph.links.new(light.outputs[0], blend.inputs[2])
    graph.links.new(blend.outputs[0], output.inputs["Surface"])
    return mat


class Part:
    """Coordinate, pigment and sparse motion samples on one mesh."""
    def __init__(self):
        self.verts = []
        self.faces = []
        self.tones = []
        self.motion = defaultdict(dict)

    def point(self, xyz, tone, changes=None):
        index = len(self.verts)
        self.verts.append(tuple(x*.001 for x in xyz))
        self.tones.extend((*tone, 1.))
        for key, delta in (changes or {}).items():
            if any(abs(v) > .0001 for v in delta):
                self.motion[key][index] = tuple(v*.001 for v in delta)
        return index

    def bridge(self, row, next_row, *, wrap=False, reverse=False):
        if len(row) != len(next_row):
            raise ValueError("Unequal row lengths")
        for i in range(0 if wrap else 1, len(row)):
            f = tuple(dict.fromkeys((row[i-1], row[i], next_row[i], next_row[i-1])))
            if len(f) > 2:
                self.faces.append(f[::-1] if reverse else f)

    def finish(self, name, mat, ctrl):
        mesh = bpy.data.meshes.new("Face." + name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update()
        mesh.polygons.foreach_set("use_smooth", [True]*len(mesh.polygons))
        tone = mesh.color_attributes.new(name="Tones", type='FLOAT_COLOR', domain='POINT')
        tone.data.foreach_set("color", self.tones)
        mesh.color_attributes.active_color = tone
        obj = bpy.data.objects.new("Face." + name, mesh)
        ctrl.users_collection[0].objects.link(obj)
        obj.parent = ctrl
        mesh.materials.append(mat)
        for key, offsets in self.motion.items():
            key_tools.add_relative(obj, key, offsets, ctrl, RULES[key])
        return obj


def optical_surface(x, z):
    """Parabolic section of the eye support, x measured outwards on either side."""
    d = x-32
    return -72.30 + .57*d + .0170*d*d + .037*(z-1542)**2


def skin_y(x, z):
    """The nose, mouth support, orbit and zygoma share a continuous face."""
    x = abs(x)
    radius, front, side, _ = scalp.section(z)
    y = side + (front-side)*max(0., 1.-(x/max(radius, .01))**2)**.44
    # Gentle fullness below the orbital rim, then a taper into the jaw.
    y -= 4.2*bell(x-35, 20)*bell(z-1514, 18)
    y -= 2.0*bell(x-31, 24)*bell(z-1561, 11)
    y -= 2.3*bell(x, 24)*bell(z-1479, 12)
    y += 1.5*bell(x, 14)*bell(z-1464, 4.5)
    y -= .8*bell(x, 18)*bell(z-1453, 7)
    y += .65*bell(x, 2.4)*bell(z-1489, 5)
    # Bridge, tip, columella and wings have different front-to-side profiles.
    y -= 5.4*bell(x, 9.8)*bell(z-1534, 23)
    y -= 10.1*bell(x, 6.8)*bell(z-1517, 15)
    y -= 12.6*bell(x, 7.0)*bell(z-1506, 7.2)
    y -= 3.2*bell(x, 3.0)*bell(z-1500, 4.3)
    y -= 5.6*bell(x-8.3, 4.4)*bell(z-1503.0, 5.3)
    y += 1.4*bell(x-6.9, 2.8)*bell(z-1500, 1.9)
    if 4 < x < 62 and 1520 < z < 1564:
        # Keep the eyelid surface in front of all gaze targets, even on a blink.
        shelf = optical_surface(x, 1542) - 1.15 + .011*(z-1542)**2
        y = .5*(y+shelf-sqrt((y-shelf)**2+1.5))
    return y


def complexion(x, z):
    x = abs(x)
    col = mix(SKIN, (1., .365, .314), .40*bell(x-39, 16)*bell(z-1516, 9))
    col = mix(col, (.89, .355, .29), .54*bell(x, 12)*bell(z-1505, 7.2))
    col = mix(col, (.545, .182, .134), .55*bell(x, 12)*bell(z-1500, 2.9))
    col = mix(col, (.68, .296, .253), .26*bell(x, 20)*bell(z-1464, 4.7))
    col = mix(col, (.99, .735, .58), .30*bell(x, 3.3)*bell(z-1508, 2.4))
    return col


def jaw(y, z=1454.):
    f = smooth((14-y)/65) * (1-smooth((z-1454)/34))
    return (0, 3.6*f, -8.5*f)


def cheeks(x, z, scale=1.):
    f = scale*bell(abs(x)-36, 16)*bell(z-1499, 19)*smooth((abs(x)-17)/14)
    return (4.3*f*(1 if x >= 0 else -1), -5.5*f, .8*f)


def plain(x, z):
    y = skin_y(x, z)
    moves = {}
    if z <= 1454:
        moves["jawOpen"] = jaw(y)
    if 1498 <= z <= 1522:
        moves["cheekPuff"] = cheeks(x, z, smooth((1522-z)/9))
    return (x, y, z), complexion(x, z), moves


def lid(x, upper, t):
    """t=0 at the mobile eyelid rim, t=1 at the fixed top or bottom ring."""
    sign = 1 if x >= 0 else -1
    side = side_name(sign)
    u = max(-1., min(1., (abs(x)-32)/20))
    shape = max(0., 1-u*u)**.74
    tilt = 1541.2 + 1.98*u
    arch = tilt + (8.45*(1+.13*u) if upper else -6.20*(1-.07*u))*shape
    contact = tilt - 1.72*shape
    z = arch + ((1564 if upper else 1522)-arch)*t
    y = skin_y(x, z)
    # Every lash and fold uses the same motion as its point on the lid.
    f = (1-t)**1.28
    motions = {}
    for key, dz in (
        ("eyeBlink", contact-arch),
        ("eyeSquint", shape*(-2.15 if upper else 3.15)),
        ("eyeWide", shape*(2.24 if upper else -1.4)),
        ("followUp", shape*(1.92 if upper else .72)),
        ("followDown", shape*(-2.28 if upper else -.93)),
    ):
        dz *= f
        if dz:
            motions[key+side] = (0, skin_y(x, z+dz)-y, dz)
    c = complexion(x, z)
    warm = (.595, .186, .149)
    shadow = smooth((abs(x)-7)/11)*smooth((59-abs(x))/11)
    d = abs(z-arch)
    if upper:
        c = mix(c, warm, shadow*(.25+.30*(u+1)/2)*bell(d, 5.4))
        c = mix(c, (.98, .69, .53), .31*shape*bell(d-2.2, 1.05))
    else:
        c = mix(c, (.79, .255, .202), shadow*.41*bell(d, 4.4))
        c = mix(c, (.98, .66, .49), .50*shape*bell(d-1.35, .58))
    return (x, y, z), c, motions


def lips(x, upper, t):
    """Shared lip margins. Jaw, pucker, width and each corner have separate fields."""
    d = abs(x)
    s = 1 if x >= 0 else -1
    u = min(1., d/19.5)
    a = (1-u*u)**.85
    edge = 1477.65 + .96*u**2 - .48*bell(d-7.7, 4.2) - .10*bell(d, 2.2)
    z = edge + t*((1498 if upper else 1454)-edge)
    h = abs(z-edge)
    volume = a*(3.5*bell(h-1.6, 2.48) if upper else 3.9*bell(h-2.45, 3.18))
    volume = volume if h else 2.2*a
    y = skin_y(x, z)-volume
    taper = 1-smooth((d-19.5)/19)
    bend = (1-smooth(t)) * taper
    # Lateral displacement falls off over the cheek instead of sharing a seam.
    base = jaw(y, z)
    gape = (0, 1.95*(1-a) + (.1 if upper else 1.9)*a,
            -1.65 + (3.52 if upper else -11.65)*a)
    moves = {
        "jawOpen": mix(base, gape, bend),
        "mouthPucker": (-s*7.85*u*bend, -4.4*bend*(1-.28*u), -.55*a*bend),
        "mouthStretch": (s*4.4*u*bend, 2.35*u*u*bend, .45*u*u*bend),
        "cheekPuff": cheeks(x, z, smooth((z-1454)/24)),
    }
    corner = u**1.66*bend
    moves["mouthSmile"+side_name(s)] = (s*3.05*corner, 2.35*corner, 5.55*corner)
    moves["mouthFrown"+side_name(s)] = (s*.45*corner, .32*corner, -4.35*corner)
    c = complexion(x, z)
    height = ((3.5+1.1*bell(d-5, 3.3)) if upper else 5.05)*a
    lipstick = (.635, .166, .177) if upper else (.927, .30, .298)
    c = mix(c, lipstick, .84*smooth((height+1.8-h)/3)*smooth((21.-d)/4))
    if not upper:
        glint = bell(h-2.75, .48)*bell(d-3.5, 3.9)
        c = mix(c, (1., .77, .66), .67*glint)
    c = mix(c, (.145, .031, .041), smooth((.80-h)/.66)*smooth((20.8-d)/3.2))
    return (x, y, z), c, moves



def make_skin():
    """Row loops meet at the canthi and mouth corners. The apertures are real."""
    p = Part()
    columns = (
        list(range(-72, -54)) + [v*.5 for v in range(-108, 109)]
        + list(range(55, 152))
    )
    bottom = p.point((0, -63, 1435), SKIN, {"jawOpen": jaw(-63)})
    prev = [bottom]*len(columns)

    def row(kind, t, upper=False):
        nonlocal prev
        rim = []
        for i, col in enumerate(columns):
            d = abs(col)
            if upper and not t:
                # All but the inside of the opening share the same margin.
                if not (d < 19.5 if kind == "lip" else 12 < d < 52):
                    rim.append(prev[i])
                    continue
            if kind == "lip":
                base_z = 1478.61 + ((1498 if upper else 1454)-1478.61)*t
            elif kind == "lid":
                edge = 1543.18 if d > 32 else 1539.22
                base_z = edge + ((1564 if upper else 1522)-edge)*t
            else:
                base_z = t
            rx, _, side, back = scalp.section(base_z)
            if col > 72:
                angle = pi*(.5+(col-72)/80)
                y = side + (back-side)*abs(cos(angle))**.88
                xyz = (rx*sin(angle), y, base_z)
                moves = {"jawOpen": jaw(y, base_z)} if base_z < 1488 else {}
                rim.append(p.point(xyz, SKIN, moves))
                continue
            x = col
            limit = min(.79*rx, 55.)
            if d > limit:
                a = asin(limit/rx)
                angle = a + (pi*.5-a)*(d-limit)/(72-limit)
                x = rx*sin(angle)*(-1 if col < 0 else 1)
            if kind == "lip":
                action = lips(x, upper, t)
            elif kind == "lid":
                action = lid(x, upper, t)
            else:
                action = plain(x, t)
            rim.append(p.point(*action))
        if not upper or t:
            p.bridge(prev, rim, wrap=True)
        prev = rim

    for z in (1435.3, 1435.7, 1436.3, 1437.1, 1438.2, 1439.6, 1441.2,
              1443.2, 1445.2, 1447.5, 1450, 1452, 1454):
        row("plain", z)
    steps = [0, .013, .03, .05, .072, .096, .12, .15, .185, .22, .26,
             .31, .37, .44, .51, .58, .65, .72, .79, .85, .91, .96]
    for t in reversed(steps):
        row("lip", t)
    for t in steps:
        row("lip", t, True)
    for z in [1498+i*.5 for i in range(25)]+list(range(1511, 1523)):
        row("plain", z)
    steps = [0, .018, .042, .075, .115, .16, .21, .26, .32, .38, .45,
             .53, .62, .72, .82, .92]
    for t in reversed(steps):
        row("lid", t)
    for t in steps:
        row("lid", t, True)
    for z in list(range(1564, 1584, 2))+list(range(1584, 1640, 3))+[
        1640, 1642, 1643.5, 1644.7, 1645.5, 1646, 1646.5, 1646.83
    ]:
        row("plain", z)
    top = p.point((0, 12, 1647), SKIN)
    p.bridge(prev, [top]*len(columns), wrap=True)
    return p


def iris_pigment(r, theta, x, z):
    """Embedded limbal rim, pupils, radial fibres and warm reflected light."""
    if r > 1.:
        warm = .52*smooth((abs(x-32)-10)/10)
        c = mix((.958, .925, .885), (.852, .53, .49), warm)
        return mix(c, (.38, .34, .402), .72*smooth((z-1541)/8.3))
    if r < .38:
        return mix((.009, .019, .036), (.038, .129, .135), .56*smooth((1542-z)/4.5))
    q = smooth((1547-z)/13)
    c = mix((.019, .047, .071), (.213, .664, .627), q)
    rays = .48 + .17*cos(19*theta) + .15*cos(29*theta+.5) + .15*cos(38*theta)
    c = mix(c, (.54, .826, .731), (.17+.36*q)*rays*bell(r-.66, .18))
    c = mix(c, (.725, .753, .404), .71*q*bell(r-.44, .047))
    c = mix(c, (.018, .051, .077), .92*smooth((r-.81)/.14))
    c = mix(c, (.007, .021, .043), .85*smooth((.46-r)/.08))
    return c


def eye_point(p, sign, x, z, color, follow, lift=0.):
    """Translate the iris along an exactly quadratic support, incl. diagonals."""
    y = optical_surface(x, z) - lift
    dx, dz = 6.65*follow, 4.35*follow
    dyx = (.57 + .034*(x-32))*dx*sign
    dyz = .074*(z-1542)*dz
    moves = {
        "lookLeft": (dx, dyx, 0),
        "lookRight": (-dx, -dyx, 0),
        "lookUp": (0, dyz, dz),
        "lookDown": (0, -dyz, -dz),
        "curveX": (0, .017*dx*dx, 0),
        "curveZ": (0, .037*dz*dz, 0),
    }
    return p.point((x*sign, y, z), color, moves)


def eye(sign):
    p = Part()
    count = 112
    prev = [eye_point(p, sign, 31.75, 1542, (.009, .019, .036), 1.)]*count
    rings = [.22, .35, .376, .387, .418, .45, .5, .56, .65, .73, .81, .87, .92,
             .96, 1., 1.009]+[1.075+.077*i for i in range(21)]
    for r in rings:
        row = []
        for i in range(count):
            theta = 2*pi*i/count
            x = 31.75 + 8.7*r*cos(theta)
            z = 1542 + 9.88*r*sin(theta)
            color = iris_pigment(r, theta, x, z)
            follow = clamp(1-(r-1.01)/1.55)
            row.append(eye_point(p, sign, x, z, color, follow))
        p.bridge(prev, row, wrap=True, reverse=sign > 0)
        prev = row
    # A medial wall stops lateral rays traversing both eye sockets. It stays
    # inside the nasal sidewall, separate from the active corneal surface.
    prev = []
    for j in range(23):
        z = 1520.0+2*j
        front = skin_y(7.55, z)+.43
        row = []
        for i in range(9):
            t = i/8
            y = front + (-58-front)*t
            pigment = mix((.665, .264, .236), (.932, .788, .748), smooth(t*4))
            row.append(p.point((7.55*sign, y, z), pigment))
        if prev:
            p.bridge(prev, row, reverse=sign < 0)
        prev = row
    # Shared catchlight direction across both eyes, with a smaller lower spark.
    for dx, dz, w, h, pigment in (
        (-3.02, 3.37, 1.60, 1.34, (1., 1., 1.)),
        (-.77, 4.45, .53, .45, (.958, .989, 1.)),
        (3.62, -3.50, .85, .57, (.88, 1., .973)),
        (-2.95, -6.31, .41, .53, (.82, .965, .86)),
        (.83, -6.57, .38, .32, (.71, .998, .968)),
    ):
        center = 31.75 + dx*sign
        point = eye_point(p, sign, center, 1542+dz, pigment, 1., .23)
        row = []
        for j in range(16):
            t = 2*pi*j/16
            row.append(eye_point(p, sign, center+w*cos(t), 1542+dz+h*sin(t),
                                 pigment, 1., .23))
        p.bridge([point]*16, row, wrap=True, reverse=sign > 0)
    return p



def eyelash(sign):
    p = Part()

    def sample(x, upper, distance, color, lift=.44):
        X = sign*x
        edge = lid(X, upper, 0.)[0][2]
        t = max(0., distance)/abs((1564 if upper else 1522)-edge)
        (_, y, z), _, moves = lid(X, upper, t)
        return p.point((X, y-lift, z), color, moves)

    for kind, first, last, count in (
        ("line", 12, 57.4, 140), ("fold", 15., 49., 92),
        ("waterline", 12.1, 51.9, 100), ("lower", 33., 51.7, 70),
    ):
        base = []
        tip = []
        upper = kind in ("line", "fold")
        for i in range(count+1):
            r = i/count
            x = first+(last-first)*r
            end = sin(pi*r)**.66
            if kind == "line":
                start = max(0., x-52.)*1.00
                width = (.62+1.83*r**1.24)*smooth(r*5.9)
                width *= 1-smooth((x-51.0)/6.4)
                tone = mix((.18, .037, .028), INK, smooth(r*4))
                lift = .75
            elif kind == "waterline":
                start, width = 0., .40*end
                tone = mix((.598, .216, .153), (.414, .095, .086), r)
                lift = .33
            elif kind == "lower":
                start, width = .15, (.12+.66*r)*end
                tone, lift = (.195, .044, .041), .54
            else:
                start = 3.0+1.25*sin(pi*r) + r
                width = .54*end
                tone, lift = (.425, .121, .086), .32
            a = sample(x, upper, start, tone, lift)
            base.append(a)
            tip.append(sample(x, upper, start+width, tone, lift) if width > .001 else a)
        p.bridge(base, tip, reverse=sign < 0 if upper else sign > 0)

    for x, le, rise in ((42.8, 1.9, 1.3), (45.9, 2.8, 1.9), (48.6, 3.9, 2.8),
                        (50.4, 4.6, 3.0), (52.2, 4.0, 3.45)):
        start = 1.48 + max(0., x-52.)*.82
        a, b = [], []
        for j in range(7):
            t = j/6
            ds = start + rise*(t**1.30) + max(0., min(52., x+le*t)-x)*.73
            # The tufts continue out of the thick stripe, following lid motion.
            root = sample(x+le*t, True, ds, INK, .99+.72*t)
            a.append(root)
            b.append(sample(x+le*t, True, ds+.88*(1-t), INK, .99+.72*t)
                     if j < 6 else root)
        p.bridge(a, b, reverse=sign < 0)
    return p


def eyebrow(sign):
    p = Part()
    prev = []
    for j in range(5):
        row = []
        for i in range(81):
            t = i/80
            x = 12.3 + 42.3*t
            arch = 1561.45 + 5.2*sin(pi*t*.80) + 1.20*t - 1.05*t**5
            width = (.45+3.4*sin(pi*t**.68)**.76)*(1-.34*t) + .81*(1-t)**7
            z = arch + (j/4-.5)*width
            y = skin_y(x, z)
            shifts = {}
            for name, dx, dz in (
                ("browOuterUp"+side_name(sign), .45*t, 6.4*smooth(t)),
                ("browInnerUp", -1.6*(1-t), 7.2*(1-smooth(t))),
                ("browDown"+side_name(sign), -2.35*(1-t), -5.35*(1-smooth(t))),
            ):
                shifts[name] = (sign*dx, skin_y(x+dx, z+dz)-y, dz)
            tone = mix(BROW, (.324, .114, .067), .54*(1-smooth(t*5))+.27*abs(1-j/2))
            row.append(p.point((sign*x, y-.87, z), tone, shifts))
        if prev:
            p.bridge(prev, row, reverse=sign < 0)
        prev = row
    return p


def nostrils():
    p = Part()
    for sign in (-1, 1):
        prev = []
        for j in range(4):
            row = []
            for i in range(33):
                t = i/32
                x = 4.66 + 5.21*t
                z = 1499.64 + 1.44*t + .35*sin(pi*t)
                z += 1.12*(j/3-.5)*(sin(pi*t)**.67+.05)
                tone = mix((.276, .059, .048), (.626, .206, .153), (2*t-1)**2)
                row.append(p.point((x*sign, skin_y(x, z)-.23, z), tone))
            if prev:
                p.bridge(prev, row, reverse=sign < 0)
            prev = row
    return p


def oral_cavity():
    p = Part()
    # Inner lip returns and a dark backing; no exterior, flat mouth decal.
    for upper in (False, True):
        prev = []
        for k in range(6):
            row = []
            for i in range(-39, 40):
                x = i*.5
                (_, y, z), _, moves = lips(x, upper, 0.)
                t = k/5
                tone = mix((.207, .034, .047), (.125, .020, .034), t)
                row.append(p.point((x, y+6*t, z+(1 if upper else -1)*1.5*t), tone, moves))
            if prev:
                p.bridge(prev, row, reverse=not upper)
            prev = row

    # Recessed oral wall, upper incisors and the animated tongue.
    for kind in ("wall", "teeth", "tongue"):
        prev = []
        for j in range(7):
            t = j/6
            row = []
            for i in range(65):
                u = i/32-1
                h = 1-u*u
                moves = {}
                if kind == "wall":
                    x = 27*u
                    y = -63.2+8.7*u*u
                    z = 1454+36*t
                    tone = mix((.086, .008, .024), (.233, .028, .046), .85*h*(1-t))
                elif kind == "teeth":
                    x = 20.9*u
                    scallop = .24*cos(2*pi*(abs(x)/6.5 + .018*max(abs(x)-8, 0)))
                    y = -78.65+10.9*u*u+.6*(1-t)**3 + .3*scallop
                    z = 1476.3 + 2.92*u*u + .58*scallop + 6.85*t
                    tone = mix((.986, .854, .771), (.526, .268, .21), .84*u*u+.56*t)
                else:
                    x = 16*u
                    y = -72.4+8.1*u*u+3.15*(1-t)**2
                    z = 1461.+(11.05-3.7*u*u-.35*bell(u, .19))*t
                    tone = mix((.46, .072, .102), (.816, .186, .199), h*t)
                    moves = {"jawOpen": (0, .37, -2.18)}
                row.append(p.point((x, y, z), tone, moves))
            if prev:
                p.bridge(prev, row)
            prev = row
    return p


def ear(sign):
    """A shallow ear bowl, rolled helix, concha, antihelix and fleshy lobe."""
    p = Part()
    prev = []
    N = 80
    rings = [
        (.00, 1.3), (.17, 1.0), (.31, 1.55), (.37, 2.5), (.47, 4.65),
        (.53, 5.3), (.59, 4.7), (.68, 3.0), (.72, 2.95), (.77, 4.0),
        (.84, 6.1), (.90, 6.75), (.94, 6.05), (.98, 4.40), (1., 2.2),
        (.97, .30), (.90, -1.5), (.73, -3.), (.45, -6.25), (.0, -12.),
    ]
    for j, (r, depth) in enumerate(rings):
        row = []
        for i in range(N if r else 1):
            theta = 2*pi*i/N
            v = r*sin(theta)
            u = r*cos(theta)*(.90+.16*v)
            d = depth + 3.2*bell(v+.68, .33)*bell(u, .48)
            if j < 10:
                d += 3.75*bell(u+.34, .18)*bell(v+.13, .22)
            x = 73.25 + 9.42*u + 3.9*v + .81*d
            y = 5.45 + 14.2*u + 4.75*v - .59*d
            z = 1531.25 + 26.45*v + .9*u
            tone = mix(SKIN, (.813, .268, .218), .42)
            if j < 13:
                tone = mix(tone, (.461, .126, .089), .74*bell(d-1.8, 2.2))
                tone = mix(tone, (.95, .648, .497), .58*bell(d-6.6, .94))
            row.append(p.point((sign*x, y, z), tone))
        if not r:
            row *= N
        if prev:
            p.bridge(prev, row, wrap=True, reverse=sign > 0)
        prev = row
    return p


def build():
    """Append the head to the current collection. Return the slider controller."""
    ctrl = key_tools.controls(CHANNELS)
    skin = material("Skin", SKIN, .35)
    eyes = material("Iris", (.15, .41, .394), .78)
    lashes = material("Liner", INK, .68)
    brows = material("Brow", BROW, .56)
    inner = material("Mouth", (.21, .037, .055), .51)
    make_skin().finish("Skin", skin, ctrl)
    for sign in (1, -1):
        suffix = "."+side_name(sign)
        eye(sign).finish("Eye"+suffix, eyes, ctrl)
        eyelash(sign).finish("Lashes"+suffix, lashes, ctrl)
        eyebrow(sign).finish("Brow"+suffix, brows, ctrl)
        ear(sign).finish("Ear"+suffix, skin, ctrl)
    nostrils().finish("Nostrils", skin, ctrl)
    oral_cavity().finish("Cavity", inner, ctrl)
    return ctrl


def pose(ctrl, **values):
    """Set all controls in one pass. Missing values reset to neutral."""
    for name, value in signals.normalized(values).items():
        ctrl[name] = value
    ctrl.update_tag()
    bpy.context.view_layer.update()

