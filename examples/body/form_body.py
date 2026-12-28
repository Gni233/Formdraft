# SPDX-License-Identifier: MIT
"""米制原创人体与 FK 骨架。+Z 向上，-Y 向前，解剖左为 +X。

截面与权重函数可在普通 Python 中导入。仅创建、控制场景时需要 Blender。
改体型先 configure，再 build，最后按相同截面重建衣物。
"""
from bisect import bisect_right
from math import cos, exp, pi, radians, sin, sqrt

# 设计量统一用毫米填写，公开查询一律返回米。
# 躯干列为 z, X 半宽, 最前 Y, 最后 Y。
_TORSO = (
    (792,149,-77,73), (817,152,-81,84), (841,155,-85,95),
    (867,159,-89,109), (902,160,-91,115), (931,152,-91,112),
    (963,138,-87,104), (990,127,-83,95), (1025,109,-77,84),
    (1054,102,-73,78), (1078,103,-73,78), (1118,111,-81,79),
    (1145,116,-88,81), (1172,124,-100,85), (1196,134,-118,87),
    (1213,139,-121,89), (1241,141,-110,93), (1260,141,-96,94),
    (1293,155,-84,92), (1324,172,-75,89), (1346,146,-64,84),
    (1353,128,-59,81), (1366,91,-50,76), (1385,60,-41,70),
    (1402,47,-34,63), (1420,43,-31,58), (1447,42,-30,54),
    (1466,43,-30,54), (1485,44,-30,54),
)
# 肢体列为 z, 中心 x, 中心 y, X 半径, Y 半径。
_ARM = (
    (818,312,-13,21,26), (844,305,-9,21,26), (880,296,-4,23,27),
    (921,285,2,27,31), (961,274,9,32,35), (994,263,15,35,38),
    (1022,255,20,34,36), (1041,251,22,32,35), (1058,247,24,33,35),
    (1076,242,23,32,35), (1098,233,21,33,37), (1135,220,18,37,42),
    (1173,207,15,40,45), (1204,197,12,41,46), (1228,190,11,43,48),
    (1261,182,9,46,52), (1297,171,6,48,55), (1311,163,5,51,55),
    (1331,157,5,47,49), (1344,155,6,34,35), (1351,155,6,9,10),
)
_LEG = (
    (77,98,13,31,40), (97,98,15,29,36), (120,98,16,27,34),
    (169,98,16,30,37), (225,98,14,37,45), (280,98,11,45,54),
    (326,97,8,48,57), (362,96,2,47,55), (405,93,-9,43,47),
    (438,91,-13,42,45), (459,90,-16,44,46), (474,90,-16,46,48),
    (490,90,-15,47,49), (512,89,-14,48,52), (541,88,-12,51,56),
    (581,87,-10,56,62), (629,85,-7,62,68), (684,84,-4,69,73),
    (726,83,-2,74,78), (760,82,1,77,79), (785,81,3,78,80),
    (817,80,5,79,84), (847,81,7,79,90), (885,83,8,78,99),
)
# 足列为 y, 中心 x, X 半宽, 下缘 z, 上缘 z。包含袜底，鞋另建。
_FOOT = (
    (-173,92,3,12,20), (-169,96,17,6,29), (-162,101,28,3,34),
    (-152,105,36,1,37), (-130,108,42,0,41), (-111,108,44,0,45),
    (-95,108,44,0,48), (-67,105,40,3,59), (-45,103,36,6,75),
    (-22,100,33,4,89), (0,98,32,0,98), (22,98,32,0,102),
    (41,97,32,0,93), (57,97,29,2,78), (67,97,20,8,49), (70,97,6,18,35),
)
_JOINTS = dict(shoulder=(157,5,1311), elbow=(247,24,1058), wrist=(312,-13,818),
               hip=(83,8,885), knee=(90,-16,474), ankle=(98,13,77))
_FORM = {}


def configure(*, waist=1.0, hips=1.0, limbs=1.0):
    """相对于原设计的腰、胯、四肢围度系数。空调用恢复默认。"""
    ratio = dict(waist=float(waist), hips=float(hips), limbs=float(limbs))
    if not all(0.92 <= r <= 1.08 for r in ratio.values()):
        raise ValueError("体型系数须在 0.92 到 1.08 之间，超出时请重设截面与关节")
    _FORM.update(ratio)
    return _FORM.copy()


configure()


def _smooth(x, a, b):
    t = min(1., max(0., (x - a) / (b - a)))
    return t*t*(3.-2.*t)


def _section(table, v):
    k = max(table[0][0], min(v * 1000., table[-1][0]))
    j = min(len(table)-1, bisect_right(table, (k, float('inf'))))
    a, b = table[j-1], table[j]
    t = (k - a[0]) / (b[0] - a[0])
    return tuple((p + t * (q - p)) * .001 for p,q in zip(a[1:], b[1:]))


def _sign(side):
    if side not in (1,-1):
        raise ValueError("side 只能是 1（左）或 -1（右）")
    return side


def joint(name, side=1):
    """肩、肘、腕、髋、膝或踝的中性骨轴起点。"""
    x,y,z = _JOINTS[name]
    return (_sign(side) * x * .001, y * .001, z * .001)


def torso(z):
    """返回半宽、前缘 y、后缘 y。腋窝及裆桥用局部曲面衔接。"""
    x, yf, yb = _section(_TORSO, z)
    waist = _smooth(z,.915,1.049) * _smooth(z,1.192,1.067)
    hip = _smooth(z,1.045,.918)
    f = 1. + waist * (_FORM['waist']-1.) + hip * (_FORM['hips']-1.)
    return x*f, yf*f, yb*f


def arm(z, side=1):
    """水平截面的中心 x、中心 y、横深两个半径。"""
    x,y,rx,ry = _section(_ARM, z)
    f = 1. + (_FORM['limbs']-1.) * _smooth(z,.82,.93) * _smooth(z,1.34,1.25)
    return _sign(side)*x, y, rx*f, ry*f


def leg(z, side=1):
    x,y,rx,ry = _section(_LEG, z)
    u = _smooth(z,.646,.83)
    f = 1. + ((_FORM['limbs']-1.)*(1.-u) + (_FORM['hips']-1.)*u) * _smooth(z,.090,.230)
    x += u*rx*(f-1.)*.5
    rx = min(rx*f, x-.001)
    return _sign(side)*x, y, rx, ry*f


def foot(y, side=1):
    x,r,lo,hi = _section(_FOOT,y)
    return _sign(side)*x, r, lo, hi


def _blend(a, b, t):
    out = {k: v*(1.-t) for k,v in a.items() if v*(1.-t) > 1e-8}
    for k,v in b.items():
        if v*t > 1e-8:
            out[k] = out.get(k, 0.) + v*t
    return out


def _pair(a, b, t):
    return _blend({a: 1.}, {b: 1.}, t)


def weights(point, region='torso', side=None):
    """世界静置点 -> 归一化骨权重。分区可选 torso、arm、leg、foot。"""
    x,y,z = point
    s = (1 if x >= 0. else -1) if side is None else _sign(side)
    suffix = '.L' if s == 1 else '.R'
    if region == 'foot':
        return _pair('foot'+suffix, 'toe'+suffix, _smooth(y,-.076,-.132))
    if region == 'leg':
        if z < .21:
            return _pair('foot'+suffix, 'shin'+suffix, _smooth(z,.046,.118))
        if z < .68:
            return _pair('shin'+suffix, 'thigh'+suffix, _smooth(z,.407,.538))
        return _pair('thigh'+suffix, 'pelvis', _smooth(z,.792,.955))
    if region == 'arm':
        if z < .924:
            return _pair('hand'+suffix, 'forearm'+suffix, _smooth(z,.784,.852))
        if z < 1.166:
            return _pair('forearm'+suffix, 'upper_arm'+suffix, _smooth(z,1.003,1.113))
        shoulder = _smooth(z,1.234,1.369) * _smooth(abs(x),.236,.113)
        return _pair('upper_arm'+suffix, 'clavicle'+suffix, shoulder)
    if region != 'torso':
        raise ValueError("未知绑定分区 " + str(region))
    if z < 1.042:
        return _pair('pelvis', 'spine', _smooth(z,.923,1.04))
    if z < 1.224:
        return _pair('spine', 'chest', _smooth(z,1.07,1.21))
    if z < 1.38:
        shoulder = _smooth(abs(x),.055,.164) * _smooth(z,1.223,1.348)
        return _pair('chest', 'clavicle'+suffix, shoulder)
    if z < 1.43:
        return _pair('chest', 'neck', _smooth(z,1.38,1.423))
    return _pair('neck', 'head', _smooth(z,1.43,1.47))


def bind(obj, rig, weight_maps):
    """为新网格写权重并追加保体积骨架修改器。点须处于骨架静置坐标。"""
    from math import isfinite
    maps = list(weight_maps)
    if len(maps) != len(obj.data.vertices):
        raise ValueError("每个顶点必须提供一份权重")
    for w in maps:
        if (not w or any(n not in rig.data.bones or v < 0 or not isfinite(v) for n,v in w.items())
                or sum(w.values()) <= 0.):
            raise ValueError(f"无效骨名或权重 {w}")
    groups = {k: obj.vertex_groups.get(k) or obj.vertex_groups.new(name=k)
              for k in sorted({name for m in maps for name in m})}
    for i,w in enumerate(maps):
        total = sum(w.values())
        for name,value in w.items():
            if value > 0:
                groups[name].add([i], value / total, 'REPLACE')
    mod = obj.modifiers.new('Skeleton', 'ARMATURE')
    mod.object = rig
    mod.use_deform_preserve_volume = True
    obj.parent = rig
    return mod


# 面片构造时分区各用方便的顺序，闭合后按公共边统一朝外。
class _Surface:
    def __init__(self):
        self.vertices = []
        self.influences = []
        self.faces = []
        self.materials = []

    def add(self, point, weight_map):
        self.vertices.append(tuple(point))
        self.influences.append(weight_map)
        return len(self.vertices)-1

    def point(self, point, region='torso', side=None):
        return self.add(point, weights(point, region, side))

    def face(self, ids, mat=0):
        self.faces.append(tuple(ids))
        self.materials.append(mat)

    def strip(self, a, b, mat=0, skip=()):
        assert len(a) == len(b)
        for j in range(len(a)):
            if j not in skip:
                k = (j+1) % len(a)
                self.face((a[j], a[k], b[k], b[j]), mat)

    def cap(self, ring, point, w, mat=0):
        pole = self.add(point, w)
        for i, p in enumerate(ring):
            self.face((ring[i-1], p, pole), mat)

    def orient(self):
        """连通性、闭合、可定向性和有向体积检查。"""
        import numpy as np
        edges = {}
        neighbors = [[] for _ in self.faces]
        for i, ids in enumerate(self.faces):
            for a,b in zip(ids, ids[1:]+ids[:1]):
                key = (min(a,b), max(a,b))
                edges.setdefault(key, []).append((i,a<b))
        for edge, refs in edges.items():
            if len(refs) != 2:
                raise ValueError(f"非流形边 {edge}，邻面数 {len(refs)}")
            (i,a),(j,b) = refs
            neighbors[i].append((j, a == b))
            neighbors[j].append((i, a == b))
        flips, stack = {0: False}, [0]
        while stack:
            i = stack.pop()
            for j, toggle in neighbors[i]:
                change = flips[i] ^ toggle
                if j not in flips:
                    flips[j] = change
                    stack.append(j)
                elif change != flips[j]:
                    raise ValueError("面绕序冲突")
        if len(flips) != len(self.faces) or len(self.vertices)-len(edges)+len(flips) != 2:
            raise ValueError("预期一个完整的闭合人体表面")
        self.faces = [f[::-1] if flips[i] else f for i,f in enumerate(self.faces)]
        points = np.asarray(self.vertices)
        triangles = [(f[0],f[i],f[i+1]) for f in self.faces for i in range(1,len(f)-1)]
        a,b,c = points[np.asarray(triangles)].transpose(1,0,2)
        if np.sum(a*np.cross(b,c)) < 0.:
            self.faces = [f[::-1] for f in self.faces]


_SKIN, _LAYER, _BAND, _SOCK, _NAIL = range(5)


def _torso_point(z, i):
    # 前胸的量分配到中轴两侧，后背留中沟与两肩胛转折。
    a = pi*i/24.
    sx, front = sin(a), cos(a)
    w, yf, yb = torso(z)
    # 腋下保留手臂内收时所需的空隙，正面胸宽与肩峰不随之缩窄。
    x = w*sx - .009*sx**7*exp(-((z-1.228)/.047)**2)
    y = (yf+yb)*.5 - (yb-yf)*.5*front
    if front > 0:
        chest = exp(-((z-1.214)/.057)**2)
        y += .015*chest*front*exp(-(x/.041)**2)
        y -= .007*chest*front*exp(-((abs(x)-.062)/.040)**2)
        clavicle = 1.331 + .010 * abs(sx)
        y -= .0028*exp(-((z-clavicle)/.012)**2) * abs(sin(2*a))
    else:
        back = exp(-((z-1.262)/.089)**2)
        pelvis = exp(-((z-.884)/.071)**2)
        y -= (.006*back+.009*pelvis) * exp(-(x/.026)**2)
        y += (.006*back+.005*pelvis) * exp(-((abs(x)-.062)/.043)**2)
    neckline = .018*max(front,0.)**3 + .004*max(-front,0.)**3
    z -= neckline * exp(-((z-1.346)/.034)**2)
    return (x,y,z)


def _trunk(mesh):
    # 48 边腰环。两处肩口各去掉 8×4 个面，空出的 24 边接手臂。
    rings = {}
    prev = None
    openings = set(range(8,16)) | set(range(32,40))
    for mm, *_ in _TORSO[2:]:
        z = mm*.001
        row = []
        for i in range(48):
            if 1241 < mm < 1346 and i in openings and i-1 in openings:
                row.append(None)
            else:
                row.append(mesh.point(_torso_point(z,i)))
        rings[mm] = row
        if prev:
            mat = _LAYER if mm <= 1324 else _SKIN
            if mm in (1025,1346):
                mat = _BAND
            mesh.strip(prev, row, mat, openings if 1241 < mm <= 1346 else ())
        prev = row
    mesh.cap(prev, (0.,.012,1.485), {'head':1.})
    # 腿根的内侧共用这条弧，外侧沿半圈骨盆轮廓向下延伸。
    crotch = []
    for k in range(1,8):
        a = pi*k/8.
        p = (0., .005+.090*cos(a)*_FORM['hips'], .841-.049*sin(a))
        crotch.append(mesh.point(p))
    return rings, crotch


def _legs(mesh, rings, crotch, side):
    rim = [rings[841][(side*j)%48] for j in range(25)] + crotch
    # 过渡环从骨盆外侧较高处下行，在内侧避开腿根过桥。
    for blend, center in ((.52,.802),(1.,.777)):
        row = []
        for j in range(32):
            a = pi*(j-4)/16.
            u, v = sin(a), -cos(a)
            z = center + (.017 if blend < 1. else .009)*u
            x,y,rx,ry = leg(z)
            p = (side*(x+rx*u), y+ry*v, z)
            old = mesh.vertices[rim[j]]
            if blend < 1.:
                p = tuple(old[k]*(1.-blend)+p[k]*blend for k in range(3))
            row.append(mesh.point(p,'leg',side))
        mesh.strip(rim,row,_LAYER)
        rim = row
    for mm, *_ in reversed(_LEG):
        if mm > 760:
            continue
        z = .001*mm
        x,y,rx,ry = leg(z)
        row = []
        for j in range(32):
            a = pi*(j-4)/16.
            u, v = sin(a), -cos(a)
            # 前侧髌骨、内侧膝上收束，后侧小腿隆起略偏内下。
            patella = exp(-((z-.472)/.022)**2)
            front = max(-v,0.)
            inner = max(-u,0.)
            dx = -.003*inner*exp(-((z-.529)/.047)**2)
            dy = -.004*front**5*patella + .0027*max(v,0.)**2*inner*exp(-((z-.295)/.08)**2)
            p = (side*(x+rx*u+dx), y+ry*v+dy, z)
            row.append(mesh.point(p,'leg',side))
        mat = _LAYER if mm >= 726 else _SKIN
        if mm == 684:
            mat = _BAND
        if mm <= 169:
            mat = _SOCK if mm < 169 else _BAND
        mesh.strip(rim,row,mat)
        rim = row
    _socks(mesh, rim[4:]+rim[:4], side)


def _socks(mesh, rim, side):
    # 穿短袜的足。沿高度逐圈放开足背，底面沿纵弓、前掌垫和跟垫收合。
    for mm, front, heel in ((68,-54,60),(56,-70,65),(45,-111,68),(37,-152,69),
                             (29,-169,70),(21,-173,70),(14,-173,69),(8,-170,66),(0,-159,60)):
        row = []
        for i in range(32):
            a = pi*i/16.
            y = (front+heel-(heel-front)*cos(a))*.0005
            x,rx,lo,hi = foot(y)
            z = max(.001*mm, lo+.0006*mm)
            # 趾前和足跟分别绕回中线。
            h = (z-lo)/max(hi-lo,.001)
            k = sqrt(max(.05, 1.-abs(2.*min(1.,h)-1.)**4))
            if mm == 0:
                k = .70
            k *= min(1.,abs(sin(a))*(1.1 if mm >= 56 else 2.2))
            x += (1. if i < 16 else -1.)*rx*k
            p = (side*x,y,z)
            w = weights(p,'foot',side)
            if mm >= 45:
                w = _blend(w, weights(p,'leg',side), _smooth(y,-.07,-.022))
            row.append(mesh.add(p,w))
        mesh.strip(rim,row,_SOCK)
        rim = row
    # 再留一圈同高支撑面，细分后前掌和脚跟都能着地。
    sole = []
    for k in rim:
        x,y,z = mesh.vertices[k]
        y = -.050 + .95*(y+.050)
        center,_,low,_ = foot(y,side)
        p = (center+.64*(x-center),y,low)
        sole.append(mesh.point(p,'foot',side))
    mesh.strip(rim,sole,_SOCK)
    rim = sole
    for i in range(16):
        ids = [rim[i],rim[i+1]]
        if i != 15:
            ids.append(rim[-i-1])
        if i:
            ids.append(rim[-i])
        mesh.face(ids,_SOCK)


def _armhole(rings, side):
    window = [rings[h] for h in (1241,1260,1293,1324,1346)]

    def p(i,j):
        return window[j][(side*(12+i))%48]
    return ([p(i,0) for i in range(0,-4,-1)] +
            [p(-4,j) for j in range(4)] +
            [p(i,4) for i in range(-4,4)] +
            [p(4,j) for j in range(4,0,-1)] +
            [p(i,0) for i in range(4,0,-1)])


def _arms(mesh, rings, side):
    rim = _armhole(rings,side)
    # 肩口先沿斜环向外引出，再转成与上臂截面相近的环。
    for cx,cy,cz,rx,ry,tilt in ((166,6,1294,23,57,57), (181,8,1276,34,54,42),
                                (188,10,1251,40,51,24)):
        row = []
        for j in range(24):
            a = j*pi/12.
            u,v = -cos(a), -sin(a)
            p = (side*(cx+rx*u)*.001, (cy+ry*v)*.001, (cz+tilt*u)*.001)
            w = weights(p,'arm',side)
            root = _smooth(abs(p[0]),.170,.132)*.75
            row.append(mesh.add(p, _blend(w, weights(p,'torso',side), root)))
        mesh.strip(rim,row,_LAYER if cx==166 else _BAND if cx==181 else _SKIN)
        rim = row
    for mm, *_ in reversed(_ARM):
        if mm > 1228:
            continue
        z = mm*.001
        x,y,rx,ry = arm(z)
        row = []
        for j in range(24):
            a = j*pi/12.
            u,v = -cos(a), -sin(a)
            dz = .008*u*_smooth(z,1.175,1.230)
            dy = .003*max(v,0.)**5*exp(-((z-1.057)/.019)**2)
            dx = .002*max(u,0.)**3*exp(-((z-.985)/.06)**2)
            p = (side*(x+rx*u+dx),y+ry*v+dy,z+dz)
            w = weights(p,'arm',side)
            space = _smooth(z,1.167,1.24) * _smooth(abs(p[0]),.179,.130)
            row.append(mesh.add(p, _blend(w,weights(p,'torso',side),.42*space)))
        mesh.strip(rim,row)
        rim = row
    return _palm(mesh, rim, side)


def _hand_xyz(side, u,v,d):
    # 局部毫米轴指向手背、小指侧和指尖。手掌稍向内转。
    a = .31*_smooth(d,0.,45.)
    x = 312. + .21*min(d,87.) + u*cos(a)-v*sin(a)
    y = -13. - .10*min(d,87.) + u*sin(a)+v*cos(a)
    return (side*x*.001, y*.001, .818-d*.001)


# 名称，掌指关节纵距，指长，根部中心，指尖略微分开，根部半径。
_DIGITS = (
    ('index', 83., 72., -27., -5., 8.4),
    ('middle', 86., 79., -8., -1., 8.8),
    ('ring', 84., 74., 11., 2., 8.2),
    ('little', 78., 61., 28., 5., 7.0),
)


def _axis(side, name, t):
    if name == 'thumb':
        return _hand_xyz(side,-8.-28.*t,-22.-33.*(1.-exp(-3.9*t)),22.+76.*t)
    _,d,l,v,spread,_ = next(spec for spec in _DIGITS if spec[0] == name)
    return _hand_xyz(side, -1.-3.*(v/30.)**2-13.*t*t, v+spread*t, d+l*t)


def _digit_names(side, name):
    return [f"{name}.{j:02d}."+('L' if side==1 else 'R') for j in range(1,4)]


def _digit(mesh, rim, side, name, radius):
    names = _digit_names(side,name)
    first,second = (.44,.73) if name == 'thumb' else (.43,.74)
    start = .16 if name != 'thumb' else .22
    # 关节前后均保留环线，在末节背侧标出甲面。
    for t, scale in ((start,1.),(.32,.94),(first,.99),(.52,.92),(.64,.86),
                     (second,.90),(.81,.85),(.915,.76),(.964,.58),(.986,.34)):
        if name == 'thumb' and t < .35:
            w = _pair('hand.'+('L' if side==1 else 'R'),names[0],_smooth(t,.10,.37))
        elif t < .6:
            w = _pair(names[0],names[1],_smooth(t,first-.11,first+.11))
        else:
            w = _pair(names[1],names[2],_smooth(t,second-.105,second+.105))
        center = _axis(side,name,t)
        row = []
        for j in range(12):
            a = pi*j/6.
            r = radius*scale
            if name == 'thumb':
                b = a-pi/3.
                u,v = r*sin(b), r*cos(b)
                local = (.92*u-.21*v, -.38*u-.53*v, -.82*v)
            else:
                u,v = -r*cos(a), -r*sin(a)
                local = (u,v,.31*t*u)
            # 末节向掌心微屈，圈平面随指轴转动。
            base = _hand_xyz(side,0.,0.,85.)
            q = _hand_xyz(side,local[0],local[1],85.+local[2])
            p = tuple(center[i]+q[i]-base[i] for i in range(3))
            row.append(mesh.add(p,w))
        nail = (4,5) if name == 'thumb' else (5,6)
        for j in range(12):
            k = (j+1)%12
            mat = _NAIL if j in nail and .81 <= t <= .964 else _SKIN
            mesh.face((rim[j],rim[k],row[k],row[j]),mat)
        rim = row
    mesh.cap(rim,_axis(side,name,1.),{names[-1]:1.})


def _palm(mesh, rim, side):
    # 虎口开在桡侧，四指根从掌缘和三条共用指蹼分出。
    hand = 'hand.'+('L' if side==1 else 'R')
    palm = {}
    for d, ru, rv in ((14,20,27),(29,19,31),(47,17,35),(62,15,37),(72,13,37)):
        row = []
        for j in range(24):
            a = pi*j/12.
            u,v = -ru*cos(a), -rv*sin(a)
            if d == 29 and 3 < j < 7:
                row.append(None)
                continue
            u -= 2.5 * (v/39.)**2
            p = _hand_xyz(side,u,v,d)
            row.append(mesh.point(p,'arm',side))
        mesh.strip(rim,row,skip=range(3,7) if d in (29,47) else ())
        palm[d] = row
        rim = row
    thumb = palm[14][3:8]+[palm[29][7]]+palm[47][3:8][::-1]+[palm[29][3]]
    _digit(mesh,thumb,side,'thumb',10.4)
    webs = []
    edges = ((-35.,85.),(-17.5,89.),(1.5,90.),(20.,86.),(35.,80.))
    for k, (v, d) in enumerate(edges):
        web = []
        for i in range(5):
            t = (i-2)*.5
            u = 10.*t-1.-3.*(v/30.)**2
            local_v = v + (-2 if k==0 else 2 if k==4 else 0)*(1.-t*t)
            p = _hand_xyz(side,u,local_v,d+2.*(1.-t*t))
            web.append(mesh.add(p,{hand:1.}))
        webs.append(web)
    inner,outer = [],[]
    for i,(name,d,_,v,_,r) in enumerate(_DIGITS):
        ends = []
        for u in (-11.,10.):
            p = _hand_xyz(side,u-1.-3.*(v/30.)**2,v,d+1.)
            w = _pair(hand,_digit_names(side,name)[0],.43)
            ends.append(mesh.add(p,w))
        inner.append(ends[0])
        outer.append(ends[1])
        base = [ends[0]] + webs[i] + [ends[1]] + list(reversed(webs[i+1]))
        _digit(mesh,base,side,name,r)
    mcp = ([webs[2][0],inner[1],webs[1][0],inner[0]] + webs[0] +
           [outer[0],webs[1][4],outer[1],webs[2][4],outer[2],webs[3][4],outer[3]] +
           list(reversed(webs[4])) + [inner[3],webs[3][0],inner[2]])
    mesh.strip(rim,mcp)


def _surface():
    mesh = _Surface()
    rings, crotch = _trunk(mesh)
    for side in (1,-1):
        _legs(mesh,rings,crotch,side)
        _arms(mesh,rings,side)
    mesh.orient()
    return mesh


def _skeleton():
    import bpy
    data = bpy.data.armatures.new('Body skeleton')
    rig = bpy.data.objects.new('Rig',data)
    bpy.context.collection.objects.link(rig)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')

    def bone(name, head, tail, parent=None, connected=False):
        b = data.edit_bones.new(name)
        b.head, b.tail = head, tail
        if parent:
            b.parent = data.edit_bones[parent]
            b.use_connect = connected
        else:
            b.use_deform = False
        return name

    try:
        bone('root',(0,0,0),(0,0,.14))
        bone('pelvis',(0,.008,.85),(0,.009,.966),'root')
        bone('spine',(0,.009,.966),(0,.012,1.123),'pelvis',True)
        bone('chest',(0,.012,1.123),(0,.012,1.356),'spine',True)
        bone('neck',(0,.012,1.356),(0,.012,1.469),'chest',True)
        bone('head',(0,.012,1.469),(0,.006,1.623),'neck',True)
        for side,s in ((1,'.L'),(-1,'.R')):
            sh,el,wr,hip,knee,ankle = (joint(k,side) for k in _JOINTS)
            bone('clavicle'+s,(.024*side,-.014,1.333),sh,'chest')
            bone('upper_arm'+s,sh,el,'clavicle'+s,True)
            bone('forearm'+s,el,wr,'upper_arm'+s,True)
            bone('hand'+s,wr,_axis(side,'middle',0.),'forearm'+s,True)
            for name in ['thumb']+[spec[0] for spec in _DIGITS]:
                joints = (0.,.44,.73,1.) if name=='thumb' else (0.,.43,.74,1.)
                parent = 'hand'+s
                for j,n in enumerate(_digit_names(side,name)):
                    parent = bone(n,_axis(side,name,joints[j]),_axis(side,name,joints[j+1]),parent,j>0)
            ball = (.108*side,-.105,.022)
            bone('thigh'+s,hip,knee,'pelvis')
            bone('shin'+s,knee,ankle,'thigh'+s,True)
            bone('foot'+s,ankle,ball,'shin'+s,True)
            bone('toe'+s,ball,(.096*side,-.17,.017),'foot'+s,True)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    data.display_type = 'STICK'
    return rig


def reset(rig):
    """将样例的 FK 骨骼恢复静置变换。"""
    import bpy
    from mathutils import Matrix
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def pose(rig, **degrees):
    """从静置起算。arm_L 侧举，reach_L 前摆，elbow_L 屈肘，grip_L 弯指。

    hip_L 抬腿，knee_L 屈膝，ankle_L 勾脚，toe_L 翘趾。右侧用 _R。
    turn 转头，nod 点头，lean 俯身，twist 转胸。角度单位为度。
    """
    import bpy
    from math import isfinite
    from mathutils import Quaternion
    controls = ('arm','reach','elbow','wrist','grip','hip','knee','ankle','toe')
    allowed = {f'{k}_{s}' for k in controls for s in 'LR'} | {'turn','nod','lean','twist'}
    invalid = set(degrees)-allowed
    if invalid or not all(isfinite(v) for v in degrees.values()):
        raise ValueError(f'请核对动作名及角度 {degrees}')
    reset(rig)

    def turn(name, axis, angle):
        if not angle:
            return
        b = rig.pose.bones[name]
        basis = b.bone.matrix_local.to_quaternion()
        q = basis.inverted() @ Quaternion(axis, radians(angle)) @ basis
        b.rotation_mode = 'QUATERNION'
        b.rotation_quaternion = q @ b.rotation_quaternion

    X,Y,Z = (1,0,0),(0,1,0),(0,0,1)
    for name,ratio in (('neck',.40),('head',.60)):
        turn(name,X,degrees.get('nod',0.)*ratio)
        turn(name,Z,degrees.get('turn',0.)*ratio)
    for name,ratio in (('spine',.45),('chest',.55)):
        turn(name,X,degrees.get('lean',0.)*ratio)
        turn(name,Z,degrees.get('twist',0.)*ratio)
    for side,s in ((1,'L'),(-1,'R')):
        def val(k):
            return degrees.get(k+'_'+s,0.)
        turn('clavicle.'+s,Y,-side*.14*val('arm'))
        turn('upper_arm.'+s,Y,-side*.86*val('arm'))
        turn('upper_arm.'+s,X,-val('reach'))
        turn('forearm.'+s,X,-val('elbow'))
        turn('hand.'+s,X,-val('wrist'))
        for spec in _DIGITS:
            for n,r in zip(_digit_names(side,spec[0]),(.67,1.,.57)):
                turn(n,(-sin(.31),cos(.31),0.),side*r*val('grip'))
        for n,r in zip(_digit_names(side,'thumb'),(.11,.15,.14)):
            turn(n,(-1.,side*.25,0.),-r*val('grip'))
        turn('thigh.'+s,X,-val('hip'))
        turn('shin.'+s,X,val('knee'))
        turn('foot.'+s,X,-val('ankle'))
        turn('toe.'+s,X,-val('toe'))
    bpy.context.view_layer.update()
    return rig


def _material(name, rgb, emission=.24):
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*rgb,1.)
    nodes = m.node_tree.nodes
    nodes.clear()
    diffuse = nodes.new('ShaderNodeBsdfDiffuse')
    diffuse.inputs['Color'].default_value = (*rgb,1.)
    diffuse.inputs['Roughness'].default_value = .35
    diffuse.location = (-470,140)
    fill = nodes.new('ShaderNodeEmission')
    fill.inputs['Color'].default_value = (*rgb,1.)
    fill.location = (-470,-100)
    mix = nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = emission
    mix.location = (-180,110)
    out = nodes.new('ShaderNodeOutputMaterial')
    out.location = (60,110)
    links = m.node_tree.links
    links.new(diffuse.outputs[0],mix.inputs[1])
    links.new(fill.outputs[0],mix.inputs[2])
    links.new(mix.outputs[0],out.inputs['Surface'])
    return m


def build():
    """保留现有场景，创建一个带内穿和短袜的连续人体，返回骨架对象。"""
    import bpy
    if bpy.context.mode != 'OBJECT':
        raise RuntimeError('请在 Object Mode 创建样例')
    surface = _surface()
    rig = _skeleton()
    data = bpy.data.meshes.new('Body surface')
    data.from_pydata(surface.vertices,[],surface.faces)
    data.update()
    if data.validate(verbose=False):
        raise ValueError('人体网格含无效元素')
    obj = bpy.data.objects.new('Body',data)
    bpy.context.collection.objects.link(obj)
    for mat in (
        _material('Skin',(.86,.55,.44),.35),
        _material('Base knit',(.028,.079,.085)),
        _material('Knit trim',(.066,.159,.158)),
        _material('Socks',(.052,.104,.109)),
        _material('Nails',(.91,.55,.50),.35),
    ):
        data.materials.append(mat)
    for p,index in zip(data.polygons,surface.materials):
        p.use_smooth = True
        p.material_index = index
    for k,v in _FORM.items():
        rig['form_'+k] = v
    bind(obj,rig,surface.influences)
    sm = obj.modifiers.new("Surface", 'SUBSURF')
    sm.levels = 1
    sm.render_levels = 1
    bpy.context.view_layer.update()
    return rig

