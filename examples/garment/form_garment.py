# SPDX-License-Identifier: MIT
"""银杏记录员的可换衣装。使用 Blender 本身的 Python 环境，长度单位为米。"""
from math import atan2, cos, exp, pi, sin, sqrt, tau

import bpy
from mathutils import Vector

import form_body as body


SOLE_Z = -0.021
SKIRT_CHAINS = tuple(tuple(f"skirt.{i:02d}.{j}" for j in range(3)) for i in range(16))
PENDANT_CHAIN = ("pendant.0", "pendant.1")

# sRGB、粗糙度、金属度、织物绒光
PALETTE = {
    "peacock": ("148087", .73, 0, .15),
    "jade":    ("206967", .78, 0, .14),
    "pine":    ("154451", .67, 0, .12),
    "ink":     ("0E303B", .72, 0, .10),
    "celadon": ("67BBB2", .57, 0, .18),
    "silk":    ("FBEDD6", .67, 0, .17),
    "muslin":  ("EED5AB", .72, 0, .20),
    "gold":    ("FFD788", .34, .53, 0),
    "brass":   ("C98845", .38, .60, 0),
    "floss":   ("EABF78", .48, .17, .18),
    "shell":   ("34C4AC", .20, .18, 0),
    "coffee":  ("4A2B2B", .49, 0, 0),
    "walnut":  ("6E3E30", .52, 0, 0),
    "saddle":  ("995236", .47, 0, 0),
    "welt":    ("C38050", .56, 0, 0),
    "cork":    ("39252B", .62, 0, 0),
    "leaf":    ("76AF68", .63, 0, .08),
    "shoot":   ("A9CC70", .55, 0, .10),
}

X, Y, Z = (Vector(axis) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))


def _paint(name, swatch):
    rgb, rough, metal, sheen = swatch

    def linear(byte):
        v = int(byte, 16) / 255
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4

    color = tuple(linear(rgb[i:i+2]) for i in (0, 2, 4)) + (1.,)
    mat = bpy.data.materials.new("Ginkgo / " + name)
    mat.diffuse_color = color
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = color
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Sheen Weight"].default_value = sheen
    shader.inputs["Specular IOR Level"].default_value = .33 if not metal else .52
    return mat


def _span(n):
    return [i / n for i in range(n + 1)]


def _angles(n):
    return [tau * i / n for i in range(n)]


def _smooth(a, b, v):
    t = max(0., min(1., (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _mix(a, b, t):
    return a + (b - a) * t


def _power(v, power):
    return abs(v) ** power if v >= 0 else -(abs(v) ** power)


def _blend(one, two, amount):
    return {k: _mix(one.get(k, 0.), two.get(k, 0.), amount) for k in one.keys() | two.keys()}


def _curve(points, n=6):
    """过给定站位的三次曲线，用于皮带、叶脉和滚边的中心线。"""
    pts = [Vector(p) for p in points]
    result = []
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        xa = (b - pts[max(0, i - 1)]) * .5
        xb = (pts[min(len(pts) - 1, i + 2)] - a) * .5
        for j in range(n):
            t = j / n
            result.append(_mix(a, b, t*t*(3-2*t)) + (xa*(1-t) - xb*t) * t*(1-t))
    return result + [pts[-1]]


def _ellipse(c, u, v, n=32):
    return [c + u * cos(a) + v * sin(a) for a in _angles(n)]


def _fillet(width, height, r, n=5):
    """圆角矩形，局部坐标按逆时针返回。"""
    result = []
    for k, (dx, dy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for t in _span(n):
            a = (k + t) * pi / 2
            result.append((dx*(width/2-r) + r*cos(a), dy*(height/2-r) + r*sin(a)))
    return result


class _Cut:
    """按同一宿主收拢网格。每组 rows 是独立裁片，U 沿横排，V 指向首排。"""

    def __init__(self, suit, name, weights, thickness=0.):
        self.suit, self.name, self.weights, self.thickness = suit, name, weights, thickness
        self.points, self.faces, self.fabric, self.uv = [], [], [], []

    def sheet(self, rows, color, *, wrap=True, flip=False, caps=False):
        """首排在上，横排从前中到人体左侧。color 可按行列返回材质键。"""
        start = len(self.points)
        w, h = len(rows[0]), len(rows)
        cols = w if wrap else w - 1
        if h < 2 or w < 2 or any(len(row) != w for row in rows):
            raise ValueError("每片衣料至少两排，横排的点数需一致")
        self.points.extend(p for row in rows for p in row)
        for j in range(h - 1):
            for i in range(cols):
                i0 = start + j*w + i
                i1 = start + j*w + (i+1) % w
                face = (i0, i0+w, i1+w, i1)
                u, v = i/cols, 1 - j/(h-1)
                uu, vv = (i+1)/cols, 1 - (j+1)/(h-1)
                uv = ((u, v), (u, vv), (uu, vv), (uu, v))
                self.faces.append(face[::-1] if flip else face)
                self.uv.extend(uv[::-1] if flip else uv)
                self.fabric.append(color(j, i) if callable(color) else color)
        if caps and wrap:
            for j in (0, h-1):
                ids = list(range(start + j*w, start + (j+1)*w))
                uv = [(.5+.5*cos(a), .5+.5*sin(a)) for a in _angles(w)]
                rev = flip ^ (j > 0)
                self.faces.append(ids[::-1] if rev else ids)
                self.uv.extend(uv[::-1] if rev else uv)
                self.fabric.append(color(min(j, h-2), 0) if callable(color) else color)

    def cord(self, path, radius, color, loop=False, n=6):
        """沿中心线平移截面，防止经过拐点时突然扭转。"""
        path = [Vector(p) for p in path]
        rings = []
        for i, p in enumerate(path):
            prev = path[i-1] if i or loop else p
            after = path[(i+1) % len(path)] if loop or i+1 < len(path) else p
            tangent = (after - prev).normalized()
            if not i:
                u = Z if abs(tangent.z) < .92 else X
            u = (u - tangent * tangent.dot(u)).normalized()
            r = radius(i/(len(path)-1)) if callable(radius) else radius
            rings.append(_ellipse(p, u*r, tangent.cross(u)*r, n))
        if loop:
            k = min(range(n), key=lambda j: (rings[0][j] - rings[-1][0]).length)
            first = len(self.points)
            rings.append(rings[0][k:] + rings[0][:k])
        self.sheet(rings, color, flip=True, caps=not loop)
        if loop:
            end = len(self.points) - n
            for j in range(-n, 0):
                self.faces[j] = tuple(first + (i-end+k) % n if i >= end else i
                                      for i in self.faces[j])
            del self.points[-n:]

    def bead(self, c, u, v, axis, color, n=16):
        """u、v、axis 为半轴。"""
        if u.cross(v).dot(axis) < 0:
            u = -u
        self.sheet([_ellipse(c + axis*cos(t), u*sin(t), v*sin(t), n)
                    for t in [.035, .4, .85, 1.25, pi/2, 1.89, 2.29, 2.74, pi-.035]],
                   color, caps=True)

    def finish(self):
        if not self.points:
            return
        data = bpy.data.meshes.new(self.name)
        data.from_pydata(self.points, [], self.faces)
        data.update()
        keys = list(dict.fromkeys(self.fabric))
        for key in keys:
            data.materials.append(self.suit.palette[key])
        slot = {key: i for i, key in enumerate(keys)}
        for poly, key in zip(data.polygons, self.fabric):
            poly.material_index = slot[key]
            poly.use_smooth = len(poly.vertices) <= 4
        uv = data.uv_layers.new(name="Panel UV")
        uv.data.foreach_set("uv", [v for pair in self.uv for v in pair])
        obj = bpy.data.objects.new(self.name, data)
        self.suit.collection.objects.link(obj)
        if self.thickness:
            mod = obj.modifiers.new("Facing", "SOLIDIFY")
            mod.thickness, mod.offset = self.thickness, -1.
        if self.suit.rig is not None:
            body.bind(obj, self.suit.rig, [self.weights(p) for p in self.points])
        self.suit.objects.append(obj)
        return obj


def _fan(cut, at, color="gold", vein="brass"):
    """扇形银杏叶，叶片、叶柄与放射状脉纹各自有几何。"""
    def blade(t, u, lift=0.):
        a = u * 1.18
        r = 1 - .21*exp(-(u/.069)**2) - .08*exp(-((abs(u)-.66)/.04)**2)
        r += .021*cos(27*u) - .043*abs(u)
        return at(t*sin(a)*r, t*cos(a)*r, .065*t*cos(6*u) + lift)

    cut.sheet([[blade(t, u*2-1) for u in _span(44)] for t in (1., .75, .42, .18, .025)],
              color, wrap=False)
    unit = (at(1., 0., 0.) - at(0., 0., 0.)).length
    cut.cord(_curve([at(-.15, -.46, 0.), at(-.04, -.23, 0.), at(0, .09, .02)], 4),
             unit*.043, vein)
    for u in (-.84, -.52, -.26, .26, .52, .84):
        cut.cord([blade(t, u, .015) for t in (.05, .26, .58, .90)],
                 lambda f: unit*(.018-.009*f), vein, n=4)


class _Suit:
    def __init__(self, rig, pleats, hem, swing, palette):
        self.rig = rig
        self.objects = []
        self.pleats, self.hem, self.swing = pleats, hem, swing
        self.palette = {k: _paint(k, v) for k, v in palette.items()}
        self.root = bpy.data.collections.new("Ginkgo / Outfit")
        bpy.context.scene.collection.children.link(self.root)

    def layer(self, name):
        self.collection = bpy.data.collections.new(name)
        self.root.children.link(self.collection)

    def cut(self, name, weights, thickness=0.):
        return _Cut(self, name, weights, thickness)


    def skirt_frame(self, t):
        """用同一腰、臀、摆定义里外层和初始骨轴。"""
        z = _mix(1.034, self.hem, t)
        x0, f0, b0 = body.torso(1.034)
        x, f, b = body.torso(z)
        flare = t**.89
        rx = max(x+.014, _mix(x0+.014, .293*self.swing, flare))
        ry = max((b-f)*.5+.015, _mix((b0-f0)*.5+.015, .239*self.swing, flare))
        cy = (f+b)*.5*(1-_smooth(.34, .69, t))
        return rx, ry, cy, z

    def skirt_point(self, t, a, depth=.55, lining=False):
        rx, ry, cy, z = self.skirt_frame(t)
        free = _smooth(.04, .70, t)
        fold = (.003 + .021*t + .008*free) * depth
        if lining:
            fold = -.003 + .001*t*cos(2*self.pleats*a)
            z -= .016*t + .006*free*cos(2*self.pleats*a)
        fold += free * (.006*sin(3*a+.4) + .004*cos(5*a))
        z += free * (.017*cos(a) - .009*cos(2*a) + .008*sin(3*a+.3) + .004*depth)
        return Vector(((rx+fold)*sin(a), cy-(ry+fold)*cos(a), z))

    def skirt_weight(self, p):
        t = max(0., (1.034-p.z)/(1.034-self.hem))
        rx, ry, cy, _ = self.skirt_frame(t)
        a = (atan2(p.x/rx, (cy-p.y)/ry) / tau % 1) * len(SKIRT_CHAINS)
        group = int(a)
        f = a-group
        if t < .11:
            return body.weights(p)
        # 每点最多两条相邻经线，各取上下两节，腰头过渡到第一节。
        def column(i):
            chain = SKIRT_CHAINS[i % len(SKIRT_CHAINS)]
            if t < .25:
                return _blend(body.weights(p), {chain[0]: 1.}, _smooth(.11, .25, t))
            j = 0 if t < .592 else 1
            pivot = (.44, .74)[j]
            return _blend({chain[j]: 1.}, {chain[j+1]: 1.}, _smooth(pivot-.13, pivot+.13, t))

        return _blend(column(group), column(group+1), f)

    def bones(self):
        rig = self.rig
        if rig is None:
            return
        active = bpy.context.view_layer.objects.active
        if bpy.context.mode != "OBJECT":
            raise RuntimeError("请先切换到对象模式")
        bpy.context.view_layer.objects.active = rig
        was_selected = rig.select_get()
        rig.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            bones = rig.data.edit_bones

            def chain(names, points, parent):
                for j, name in enumerate(names):
                    bone = bones.get(name) or bones.new(name)
                    bone.head, bone.tail = points[j], points[j+1]
                    bone.parent = bones[parent]
                    bone.use_connect = (j > 0)
                    bone.use_deform = True
                    parent = name

            for i, names in enumerate(SKIRT_CHAINS):
                points = [self.skirt_point(t, tau*i/len(SKIRT_CHAINS))
                          for t in (.125, .44, .74, 1.035)]
                chain(names, points, "pelvis")
            chain(PENDANT_CHAIN, [(0,-.112,1.327), (0,-.136,1.277), (0,-.155,1.222)], "chest")
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
            rig.select_set(was_selected)
            bpy.context.view_layer.objects.active = active

    def skirt(self):
        self.layer("02 / Pleats")
        # 横向一份的角位置和褶高。角位置在 .398 至 .348 之间回折。
        section = [(-.5,.08), (-.427,.16), (-.365,.46), (-.322,.78),
                   (-.26,.90), (-.10,.97), (.08,1.), (.22,1.), (.335,.99),
                   (.378,.97), (.398,.90), (.397,.82), (.36,.62), (.348,.51),
                   (.364,.36), (.395,.23), (.458,.10)]
        ts = sorted(set(_span(22) + [.867,.873,.910,.924,.940,.985,.992]))
        row_keys = []
        for i in range(self.pleats):
            for u, depth in section:
                a = tau*(i+u)/self.pleats
                row_keys.append((a, depth, u))

        def layer(t, a, d, u):
            drift = t * (.018 + .027*sin(3*a+.3))
            swing = .012*t*t*cos(2*a)
            return self.skirt_point(t, a+drift+swing, d)

        def band(j, i):
            t = (ts[j]+ts[j+1])/2
            deep = row_keys[i][1] < .60
            if .867 < t < .873 or .910 < t < .924 or .985 < t < .992:
                return "brass" if deep else "floss"
            if t > .924:
                return "ink" if deep else "pine"
            return "jade" if deep else "peacock"

        outer = self.cut("Skirt / pressed folds", self.skirt_weight, .0013)
        outer.sheet([[layer(t, *r) for r in row_keys] for t in ts], band)
        outer.finish()
        interior = self.cut("Skirt / scalloped petticoat", self.skirt_weight, .001)
        lin_t = [0, .05, .14, .21, .30, .4, .56, .70, .82, .92, .97, .989, 1.]
        interior.sheet([[self.skirt_point(t, a, .08, True) for a in _angles(self.pleats*10)]
                        for t in lin_t], lambda j, i: "muslin" if j == 10 else "silk")
        interior.finish()

        # 每个外褶有一枚落在褶面上的菱形针脚。
        stitch = self.cut("Skirt / leaf tip stitches", self.skirt_weight)
        for i in range(self.pleats):
            def motif(t, u):
                return layer(t, tau*(i+u)/self.pleats, 1.045, u)
            stitch.sheet([[motif(t,-w), motif(t,0), motif(t,w)]
                          for t,w in ((.830,.002),(.847,.047),(.867,.002))],
                         "floss", wrap=False)
            stitch.cord([motif(.835,0), motif(.850,0), motif(.874,0)], .00056, "floss")
        stitch.finish()


    @staticmethod
    def shirt_point(z, a, add=0.):
        w, yf, yb = body.torso(z)
        # 胸部留量偏向前片，余褶集中在收腰上缘和领座下面。
        chest = exp(-((z-1.211)/.070)**2)
        gathered = exp(-((z-1.133)/.047)**2) + .55*exp(-((z-1.34)/.041)**2)
        crease = .0024*gathered*(cos(14*a+2*z) + .5*sin(21*a+6*z))
        ease = .0086 + crease + add + .0045*exp(-((z-1.319)/.04)**2)*abs(sin(a))**2
        sx, fy = sin(a), cos(a)
        x = (w+ease)*sx
        y = (yf+yb)/2 - ((yb-yf)/2+ease)*fy
        if fy > 0:
            y -= (chest*.007 + .004*exp(-((z-1.18)/.14)**2)) * sin(2*a)**2
        else:
            y += .004*exp(-((z-1.26)/.14)**2)*sin(2*a)**2
        return Vector((x,y,z))

    @staticmethod
    def shirt_weight(p):
        shoulder = _smooth(.126,.186, abs(p.x))
        return _blend(body.weights(p), body.weights(p, "arm"), shoulder)

    @staticmethod
    def sleeve_point(z, a, side, extra=0.):
        cuff = exp(-((z-.991)/.027)**2)
        elbow = exp(-((z-1.056)/.047)**2)
        pleat = sin(9*a+6*z)+.52*cos(14*a+2*z)
        fold = .0025*pleat*(.8+1.3*cuff) + .0011*cos(4*a+12*z)
        drag = .003*elbow*cos(126*z+2.4*sin(a)+.6*cos(a))
        ease = .014 + .007*elbow + .010*cuff + fold + drag
        ease = _mix(.006, ease, _smooth(.964,.992,z)) + extra
        z = z + (.010*sin(a)+.003*cos(a))*_smooth(1.106, .964, z)
        x,y,rx,ry = body.arm(z)
        return Vector((side*(x+(rx+ease)*sin(a)), y-(ry+ease)*cos(a), z))

    def blouse(self):
        self.layer("01 / Blouse")
        cloth = self.cut("Blouse / set-in sleeves", self.shirt_weight, .0013)
        zlist = [1.394,1.385,1.377,1.366,1.354,1.346,1.333,1.317,1.299,
                 1.281,1.263,1.244,1.222,1.213,1.196,1.182,1.172,1.16,
                 1.145,1.135,1.118,1.1,1.078,1.054,1.042]
        # 同一边界环顺次接上袖山、前后腋点、袖底。先为两个袖窿留口。
        width = 96
        cloth.sheet([[self.shirt_point(z,a) for a in _angles(width)] for z in zlist], "silk")
        slots = [(j*width+i) for j in range(4,12)
                 for i in (*range(16,32),*range(64,80))]
        for k in reversed(slots):
            del cloth.faces[k], cloth.fabric[k], cloth.uv[k*4:k*4+4]
        for side in (1,-1):
            rim = ([(j,16) for j in range(8,4,-1)] + [(4,i) for i in range(16,32)]
                   + [(j,32) for j in range(4,12)] + [(12,i) for i in range(32,16,-1)]
                   + [(j,16) for j in range(12,8,-1)])
            ids = [j*width+(i*side)%width for j,i in rim]
            rows = [[cloth.points[k] for k in ids]]
            for cx,cy,cz,rx,ry,rz in [(.173,.006,1.284,.025,.068,.079),
                                     (.188,.008,1.263,.049,.069,.075),
                                     (.193,.009,1.238,.055,.065,.045)]:
                rows.append([Vector((side*(cx+rx*sin(a)),cy-ry*cos(a),cz+rz*sin(a)))
                             for a in _angles(48)])
            for z in (1.182,1.169,1.156,1.142,1.128,1.114,1.1,1.086,1.072,1.061,1.05,
                      1.039,1.028,1.019,1.010,1.003,.997,.991,.986,.980,.974,.969,.963):
                rows.append([self.sleeve_point(z,a,side) for a in _angles(48)])
            count, offset = len(cloth.faces), len(cloth.points)
            cloth.sheet(rows, "silk", flip=side < 0)
            for i in range(count,count+48):
                cloth.faces[i] = tuple(ids[v-offset] if v < offset+48 else v for v in cloth.faces[i])
        used = sorted({v for f in cloth.faces for v in f})
        remap = {v:i for i,v in enumerate(used)}
        cloth.points = [cloth.points[i] for i in used]
        cloth.faces = [tuple(remap[v] for v in f) for f in cloth.faces]
        cloth.finish()

        facings = self.cut("Blouse / cuffs and placket", self.shirt_weight, .0015)
        trims = self.cut("Blouse / seams and studs", self.shirt_weight)
        zs = [z for z in zlist if z >= 1.1]
        facings.sheet([[self.shirt_point(z,a,.0019) for a in (-.085,-.06,0.,.06,.085)]
                       for z in zs], "muslin", wrap=False)
        for z in (1.310,1.27,1.228,1.186,1.144):
            c = self.shirt_point(z, 0., .004)
            trims.bead(c, X*.0048, Y*.0029, Z*.0048, "brass", n=10)
        for side in (1,-1):
            trims.cord([self.shirt_point(z, .080*side, .002) for z in zs], .00067, "silk")
            cuff_z = [.978,.974,.969,.957,.934,.929,.926,.920,.917,.911]
            cuff_mat = ["pine","floss","pine","jade","pine","floss","pine","silk","muslin"]

            def cuff(z, a, off=0.):
                return self.sleeve_point(z, a, side, .005+off)

            facings.sheet([[cuff(z,a) for a in _angles(48)] for z in cuff_z],
                          lambda j,i: cuff_mat[j], flip=side < 0)
            for z in (.961,.940):
                c = cuff(z, 1.02, .002)
                trims.bead(c,X*.0043,Y*.0043,Z*.0043, "gold", n=10)
            trims.cord([self.sleeve_point(1.17-.18*t, 4.15+.2*t, side) for t in _span(20)],
                       .0007, "muslin")
        facings.finish()
        trims.finish()

    @staticmethod
    def waist(z, a, ease):
        x, yf, yb = body.torso(z)
        return Vector(((x+ease)*sin(a), (yf+yb)/2 - ((yb-yf)/2+ease)*cos(a), z))

    def belt(self):
        self.layer("03 / Waist")
        band = self.cut("Waist / pointed basque", body.weights, .0018)
        leather = self.cut("Waist / saddle belt", body.weights, .0027)
        brass = self.cut("Waist / buckle and stitching", body.weights)

        def panel(t,a,off=0.):
            z = _mix(1.119 + .020*abs(sin(2*a))**1.6 + .008*abs(sin(a)),
                     1.015 - .010*cos(4*a), t)
            return self.waist(z,a,.020+.014*t**3+off)

        ts = [0,.016,.043,.085,.17,.28,.36,.48,.62,.71,.83,.94,.973,1.]
        band.sheet([[panel(t,a) for a in _angles(96)] for t in ts],
                   lambda j,i: "floss" if j in (1,11) else "ink" if j in (0,12) else "pine")
        for side in (-1,1):
            for a in (.53,1.26,2.25,2.82):
                brass.cord([panel(t,side*(a-.15*sin(pi*t)),.0004) for t in ts],
                           .001, "jade")
            for z in (1.105,1.087):
                c = self.waist(z,.18*side,.022)
                brass.bead(c,X*.0038,Y*.003,Z*.0038, "gold", n=8)

        def belt(t,a,off=0.):
            z = 1.072 - .042*t + .008*sin(a-.4)
            return self.waist(z,a,.025 + .008*t*t + off)

        levels = [0,.05,.10,.28,.5,.74,.90,.95,1.]
        leather.sheet([[belt(t,a) for a in _angles(96)] for t in levels],
                      lambda j,i: "coffee" if j in (0,7) else "walnut")
        for t in (.115,.895):
            brass.cord([belt(t,a,.0002) for a in _angles(96)],.00065, "welt",True)
        for a in (-2.57,-1.31,-.48,.46,1.32,2.54):
            leather.sheet([[belt(t,a+u,.005*sin((t+.1)*pi/1.2)**.45)
                            for u in (-.071,-.06,0,.06,.071)]
                           for t in (-.095,0,.12,.5,.88,1.,1.095)],
                          lambda j,i: "saddle" if 0 < i < 3 else "welt", wrap=False)
        center = belt(.50,0,.005)
        brass.cord([center+X*u+Z*v for u,v in _fillet(.066,.046,.009)], .0032, "gold", True, 8)
        brass.cord([center-X*.032, center-Y*.003, center+X*.035],.0023, "brass")
        brass.bead(center - Y*.004, X*.011,Y*.0038,Z*.012, "brass")
        brass.bead(center - Y*.007, X*.0078,Y*.003,Z*.009, "shell")
        for a in (.68,.85,1.02):
            c = belt(.5, a, .0013)
            brass.bead(c, X*.0024, Y*.0024, Z*.0024, "brass", n=8)
        band.finish()
        leather.finish()
        brass.finish()


    @staticmethod
    def cape_weight(p):
        return _blend(body.weights(p), body.weights(p,"arm"),
                      _smooth(.139,.256,abs(p.x))*_smooth(1.380,1.256,p.z))

    @staticmethod
    def cape_point(t,u,off=0.):
        # 领窝到肩峰先横向放量，肩峰以外再垂落。前片开口和后片长度分别控制。
        rows = [
            (.064,-.045,.071,1.386,1.395,1.392),
            (.106,-.064,.089,1.371,1.387,1.381),
            (.161,-.085,.106,1.350,1.380,1.360),
            (.203,-.104,.119,1.327,1.367,1.333),
            (.231,-.118,.128,1.304,1.345,1.303),
            (.251,-.135,.138,1.279,1.309,1.272),
            (.270,-.148,.146,1.253,1.263,1.235),
            (.282,-.159,.156,1.221,1.221,1.200),
            (.298,-.166,.163,1.177,1.180,1.163),
        ]
        i = min(7,int(t*8))
        f = t*8 - i
        w,yf,yb,zf,zs,zb = [_mix(v,v1,f) for v,v1 in zip(rows[i],rows[i+1])]
        gap = .033+.274*t**1.62
        a = _mix(gap,tau-gap,u)
        sx,fy = sin(a),cos(a)
        fall = _smooth(.24,1.,t)
        soft = (.007*sin(9*a-.6*t)+.004*cos(14*a)+.003*sin(6*a))*fall
        power = .97-.19*_smooth(.14,.64,t)
        x = (w+soft+off)*_power(sx,power)
        y = (yf+yb)/2 - ((yb-yf)/2+soft+off)*_power(fy,power)
        z = _mix(zs,zf if fy > 0 else zb, abs(fy)**1.75)
        z += fall*(.017*sin(3*a)**2-.015*cos(2*a)**8-.014*cos(4*a))
        return Vector((x,y,z+off*(1-t)))

    def cape(self):
        self.layer("04 / Mantle")
        main = self.cut("Mantle / split cape", self.cape_weight,.0023)
        upper = self.cut("Mantle / storm yoke", self.cape_weight,.0019)
        braid = self.cut("Mantle / braid", self.cape_weight)
        leaf = self.cut("Mantle / engraved corners", self.cape_weight)
        us = _span(144)
        ts = sorted(set(_span(32)+[.847,.864,.894,.919,.972,.989]))
        p = self.cape_point

        def band(j,i):
            t = (ts[j]+ts[j+1])*.5
            if .847 < t < .864 or .894 < t < .919:
                return "floss"
            if .972 < t < .989:
                return "celadon"
            return "ink" if t > .919 else "pine"

        main.sheet([[p(t,u) for u in us] for t in ts],band,wrap=False)
        for u in (0,1):
            braid.cord([p(t,u,.00015) for t in ts],.002,"floss")
        braid.cord([p(1,u) for u in us],.0023,"ink")

        def shoulder(t,u):
            short = .610-.047*cos(4*pi*u) + .024*cos(12*pi*u)
            return p(t*short,u,.004+.005*t**2)

        st = sorted(set(_span(15)+[.912,.956,.98]))
        upper.sheet([[shoulder(t,u) for u in us] for t in st],
                    lambda j,i: "peacock" if st[j]<.912 else "celadon"
                    if st[j]<.956 else "jade", wrap=False)
        braid.cord([shoulder(1.,u) for u in us],.00165,"floss")
        for u in (0,1):
            braid.cord([shoulder(t,u) for t in st],.0016,"floss")
        for u in (.135,.38,.62,.865):
            braid.cord([p(t,u,.00085) for t in ts if .53 < t < .901], .00085, "jade")
            braid.cord([shoulder(t,u) for t in st],.00094,"jade")

        # 在外层前角、后中各排一枚叶形刺绣，沿局部曲面逐点贴合。
        for u0,spin in ((.026,-.40),(.974,.40),(.50,0)):
            def stitch(x,y,z):
                du = (x*cos(spin)-y*sin(spin))*.0125
                dt = (x*sin(spin)+y*cos(spin))*.078
                return p(.800-dt,u0+du,.0026+z*.015)
            _fan(leaf,stitch,"floss","brass")

        for part in (main,upper,braid,leaf):
            part.finish()

    def collar(self):
        self.layer("05 / Ginkgo")
        collar = self.cut("Collar / standing band", body.weights,.0016)
        trim = self.cut("Collar / braided loop", body.weights)
        levels = [(1.405,.057,-.041,.068),(1.403,.058,-.042,.069),
                  (1.400,.058,-.042,.069),(1.396,.059,-.043,.070),
                  (1.390,.064,-.050,.076),(1.383,.076,-.055,.081),
                  (1.379,.086,-.059,.084)]
        collar.sheet([[Vector((w*sin(a),(f+b)/2-(b-f)/2*cos(a),z-.003*cos(a)))
                       for a in _angles(72)] for z,w,f,b in levels],
                     lambda j,i: ("pine","floss","ink","pine","pine","jade")[j])
        for s in (-1,1):
            trim.cord(_curve([(.038*s,-.048,1.379),(.034*s,-.075,1.359),
                              (.020*s,-.101,1.342),(.005*s,-.114,1.337)]),.0033,"floss")
        c = Vector((0,-.115,1.339))
        trim.bead(c, X*.022, Y*.010, Z*.022,"ink")
        trim.cord(_ellipse(c-Y*.006,X*.020,Z*.020), .0025,"brass",True)
        _fan(trim,lambda x,y,z: c + Vector((x*.037,-.013+.012*y-.034*z,y*.036-.006)))
        trim.bead(c-Z*.007-Y*.014, X*.010, Y*.006, Z*.010,"gold")
        trim.bead(c-Z*.007-Y*.018, X*.0076, Y*.004, Z*.0076,"shell")
        collar.finish()
        trim.finish()

        def swing(p):
            amount = _smooth(1.331,1.295,p.z)
            split = _smooth(1.300,1.260,p.z)
            return {"chest":1.-amount,PENDANT_CHAIN[0]:amount*(1-split),
                    PENDANT_CHAIN[1]:amount*split}

        ends = self.cut("Collar / split ribbon",swing,.0018)
        charm = self.cut("Collar / drop",swing)
        for s in (-1,1):
            def end(t,u):
                w = .013+.004*sin(pi*t)+.002*t
                z = 1.336 - (.097-.014*s)*t - .014*abs(u)*t**4
                y = -.122 - .036*sin(t*pi*.49) - .003*cos(pi*u)
                return Vector((s*(.008+.020*t+.010*sin(3*t))+w*u,y,z))

            us = (-1,-.83,-.7,-.5,0,.5,.7,.83,1)
            ends.sheet([[end(t,u) for u in us] for t in _span(16)],
                       lambda j,i: "floss" if i in (1,6) or j == 14 else "jade"
                       if i in (0,7) else "peacock",wrap=False)
        charm.cord(_curve([(0,-.126,1.321),(.001,-.151,1.275),
                           (0,-.162,1.249)]), .0013,"gold")
        tip = Vector((0,-.162,1.245))
        charm.bead(tip, X*.005, Y*.005,Z*.008,"gold")
        charm.bead(tip-Z*.011,X*.005,Y*.005,Z*.009,"shell")
        ends.finish()
        charm.finish()


    def bag(self):
        self.layer("06 / Herbarium")
        # 包底稍向外倾，预留裙褶的体积。局部坐标 u 沿口宽，v 朝外，h 指向袋口。
        a, lean = .865,.385
        radial = Vector((sin(a),-cos(a),0.))
        along = Vector((cos(a),sin(a),0.))
        out = radial*cos(lean)+Z*sin(lean)
        up = -radial*sin(lean)+Z*cos(lean)
        r = self.skirt_frame((1.034-.835)/(1.034-self.hem))
        radius = 1./sqrt((sin(a)/r[0])**2+(cos(a)/r[1])**2)
        origin = radial*(radius+.062)+Vector((0,r[2],.835))

        def p(u,v,h):
            return origin + along*u + out*v + up*h

        def fixed(point):
            return {"pelvis":1.}

        pouch = self.cut("Herbarium / gusset and lining",fixed,.0021)
        flap = self.cut("Herbarium / flap",fixed,.0024)
        detail = self.cut("Herbarium / piping and clasp",fixed)
        herbs = self.cut("Herbarium / sample sprig",fixed)

        def size(w,d,h):
            return [p(u,-v,h) for u,v in _fillet(w,d,.012,7)]

        bag_rows = [( .164,.057,.059),(.164,.057,.056),(.166,.060,.050),
                    (.170,.066,.025),(.170,.067,-.040),(.169,.066,-.057),
                    (.165,.063,-.064),(.157,.056,-.068),(.145,.045,-.070)]
        pouch.sheet([size(*row) for row in bag_rows],
                    lambda j,i: "saddle" if j == 0 else "coffee",caps=True)
        pocket = [( .155,.050,.064),(.155,.050,.060),(.153,.048,.054)]
        pouch.sheet([size(*row) for row in pocket],"muslin",caps=True)

        def lid(k,u,d=0.):
            v,z,width = [(-.033,.029,.076),(-.033,.056,.076),(-.030,.065,.078),
                         (-.024,.069,.080),(-.015,.071,.080),(.016,.071,.081),
                         (.027,.069,.081),(.034,.063,.081),(.037,.055,.081),
                         (.038,.037,.081),(.039,.018,.080),(.039,.004,.079),
                         (.039,-.006,.077),(.039,-.011,.074),(.039,-.014,.071)][k]
            return p(width*u,v+d*max(0.,sin(k*pi/16))+.0015*(1-u*u),
                     z+.021*_smooth(8,14,k)*abs(u)**1.5)

        flap.sheet([[lid(k,2*t-1) for t in _span(32)] for k in range(15)],
                   lambda j,i: "saddle" if j>=13 else "walnut", wrap=False)
        for v in (-1,1):
            detail.cord([lid(k,v,.001) for k in range(15)],.00145,"welt")
        detail.cord([lid(14,t*2-1,.001) for t in _span(32)],.0016,"welt")
        # 前片双侧及翻盖的缉线按实弧分段。
        for side in (-1,1):
            seam = _curve([p(.074*side,.034,.014),p(.075*side,.034,-.039),
                           p(.065*side,.034,-.058),p(.034*side,.034,-.061),
                           p(0,.034,-.061)],8)
            detail.cord(seam,.0012,"saddle")
            for j in range(0,32,2):
                detail.cord(seam[j:j+2],.00060,"floss",n=4)
        for j in range(18):
            detail.cord([lid(13,-.96+(j+i)*1.92/18,.003) for i in (0,.58)],
                        .0006,"floss",n=4)

        # 铜扣带、奶油色嵌片、叶徽。
        tongue = [(.048,.044,.012),(.019,.045,.012),(-.019,.046,.012),
                  (-.039,.043,.011),(-.049,.041,.007),(-.052,.040,.002)]
        flap.sheet([[p(w*u,d,h) for u in (-1,-.84,0,.84,1)] for h,d,w in tongue],
                   lambda j,i: "coffee" if i in (1,2) else "saddle",wrap=False)
        detail.cord([p(u,.048,v-.025) for u,v in _fillet(.031,.022,.005)],
                    .00215,"gold",True)
        detail.bead(p(0,.049,-.039),along*.0036,out*.0029,up*.0036,"brass")
        detail.bead(p(0,.046,.027),along*.023,out*.005,up*.023,"brass")
        detail.bead(p(0,.050,.027),along*.020,out*.003,up*.020,"muslin")
        _fan(detail,lambda x,y,z:p(x*.017,.055+z*.017,.021+y*.019),"pine","brass")
        for side in (-1,1):
            detail.bead(p(side*.060,.041,.033),along*.0037,out*.0026,up*.0037,"gold",n=10)

        ring_centers = []
        for side in (-1,1):
            c = p(side*.085,-.007,.067)
            ring_centers.append(c)
            detail.cord(_ellipse(c,out*.015,up*.013),.002,"gold",True)
            detail.cord([p(side*.085,-.007,.029),p(side*.085,-.007,.057)],
                        .0057,"saddle")
            detail.bead(p(side*.088,-.007,.034),along*.003,out*.004,up*.004,"gold")
        self.strap(ring_centers, out)

        # 一束从侧袢伸出的采样枝，叶基接枝，叶面用中脊分开。
        stem = _curve([p(-.069,.031,.000),p(-.078,.036,.032),p(-.091,.042,.070),
                       p(-.109,.042,.099),p(-.123,.038,.128)],6)
        herbs.cord(stem,lambda t:.0016-.001*t,"jade")
        for j,side,length,shade in ((7,-1,.037,"leaf"),(10,1,.034,"shoot"),
                                    (14,-1,.040,"jade"),(17,1,.032,"leaf"),
                                    (19,-1,.032,"leaf"),(22,1,.024,"shoot")):
            root = stem[j]
            d = (up*(.80 if side>0 else .42) + along*side*.84).normalized()
            across = d.cross(out).normalized()

            def blade(t,u):
                width = length*.27*(.025+sin(pi*t)**.79)
                return root + d*(length*t) + across*(width*u) + out*(.006*sin(pi*t)-.003*abs(u)*sin(pi*t))

            herbs.sheet([[blade(t,u) for u in (-1,-.5,0,.5,1)] for t in _span(9)],
                        shade,wrap=False,flip=True)
            herbs.cord([blade(t,0) for t in _span(8)],.00045,"shoot",n=4)

        # 奶油色标本签与系绳。
        label = p(-.051,.041,-.026)
        def tag(u,v):
            return label + (along*.95-up*.31)*u + (along*.31+up*.95)*v
        herbs.sheet([[tag(u,v) for u in (-.013,.013)] for v in (.021,-.021)],
                    "silk",wrap=False)
        for h,w in ((.002,.008),(-.004,.006),(-.010,.009)):
            herbs.cord([tag(-.009,h)+out*.0006, tag(w,h)+out*.0006],.0007,"walnut",n=4)
        herbs.cord(_curve([stem[6],p(-.086,.049,.007),tag(0,.015)]),.00082,"floss")
        herbs.bead(tag(0,.015),along*.003,out*.002,up*.003,"brass",n=8)
        for panel in (pouch,flap,detail,herbs):
            panel.finish()

    def strap(self, centers, ring_axis):
        # 起点、肩顶、背面与终点都给带宽朝向，避免肩顶翻面。
        a,b = centers
        knots = [
            (a+Z*.012,-Y), ((.071,-.162,.967),-Y),
            ((.043,-.135,1.038),-Y), ((.013,-.119,1.111),-Y),
            ((-.006,-.121,1.161),-Y), ((-.029,-.143,1.213),-Y),
            ((-.052,-.128,1.251),-Y), ((-.077,-.105,1.296),-Y),
            ((-.097,-.081,1.333),-Y+Z*.35), ((-.114,-.046,1.365),-Y+Z),
            ((-.115,.005,1.377),Z), ((-.112,.054,1.367),Y+Z),
            ((-.103,.084,1.339),Y+Z*.48), ((-.081,.104,1.285),Y),
            ((-.052,.109,1.223),Y), ((-.012,.108,1.158),Y),
            ((.028,.112,1.101),Y), ((.069,.108,1.053),Y+X*.4),
            ((.137,.085,.998),Y+X), ((.192,.039,.958),X+Y*.45),
            (b+Z*.012,X),
        ]
        path = _curve([k[0] for k in knots],5)
        hints = _curve([k[1] for k in knots],5)
        rows = []
        us = [-1,-.84,-.72,0,.72,.84,1]
        for i,(c,normal) in enumerate(zip(path,hints)):
            axis = (path[min(len(path)-1,i+1)] - path[max(i-1,0)]).normalized()
            width = normal.cross(axis).normalized()
            if i < 4 or i > len(path)-5:
                d = min(i,len(path)-1-i)
                u = ring_axis * (1 if width.dot(ring_axis)>0 else -1)
                width = _mix(u,width,.25*d).normalized()
            rows.append([c+width*(.012*u)+normal.normalized()*(.001*(1-u*u)) for u in us])

        def follow(p):
            return _blend({"pelvis":1.},body.weights(p),_smooth(.921,1.059,p.z))

        strap = self.cut("Herbarium / shoulder strap",follow,.0025)
        strap.sheet(rows,lambda j,i:"saddle" if i in (0,5) else "walnut",wrap=False)
        trim = self.cut("Herbarium / strap seams",follow)
        for index in (1,-2):
            trim.cord([row[index] for row in rows],.00062,"welt")
        for j in (1,2,len(rows)-3,len(rows)-2):
            c = rows[j][3]+hints[j].normalized()*.001
            trim.bead(c,X*.0027,Y*.0027,Z*.0027,"gold",n=8)
        strap.finish()
        trim.finish()


def build(rig, *, pleats=16, hem=.585, swing=1., satchel=True, cape=True):
    """在静置骨架上追加衬衫、腰封、褶裙、领饰及可选披肩和挎包，返回新对象。"""
    suit = _Suit(rig, pleats, hem, swing, PALETTE)
    suit.bones()
    suit.blouse()
    suit.belt()
    suit.skirt()
    suit.collar()
    if cape:
        suit.cape()
    if satchel:
        suit.bag()
    return suit.objects

