# SPDX-License-Identifier: MIT
"""Chestnut pageboy with swept fringe, short nape, and a ginkgo slide.

Call build() once in Blender. For a deformable hairstyle call bind(rig, objects)
after constructing the head bone. Authored coordinates below use millimetres.
"""
from math import cos, sin, pi

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from dev.lock_children import branch
from head.scalp import ring

# Names, then pivot, hinge and end in the neutral, unscaled character space.
_JOINTS = {
    ("HairTempleRoot.L", "HairTempleTip.L"): ((78,-44,1521),(77,-45,1481),(60,-38,1435)),
    ("HairTempleRoot.R", "HairTempleTip.R"): ((-79,-44,1521),(-77,-48,1470),(-53,-39,1421)),
    ("HairSideRoot.L", "HairSideTip.L"): ((92,22,1510),(91,24,1468),(68,27,1421)),
    ("HairSideRoot.R", "HairSideTip.R"): ((-94,16,1510),(-94,22,1468),(-70,21,1421)),
    ("HairNapeRoot", "HairNapeTip"): ((0,103,1507),(0,97,1472),(0,77,1433)),
}
CHAINS = tuple(_JOINTS)


def _unit(v):
    norm = np.linalg.norm(v, axis=-1, keepdims=True)
    if np.any(norm < 1.e-8):
        raise ValueError("Zero tangent or ambiguous width axis in hair guide")
    return v / norm


def _envelope():
    """Read the same bare-head sections as the face, with dense samples at the pole."""
    n,m = 96,64
    v = [np.array(ring(z*.001,2*pi*j/n))*1000. for z in 1490.+157.*np.sin(np.linspace(0.,1.569,m))
         for j in range(n)]
    return BVHTree.FromPolygons(v,_faces(m,n))


def _seat(rings, head):
    """Lift the entire section wherever its inner rim would cut through the skull."""
    centers = rings.mean(axis=1)
    directions = _unit((centers-(0.,8.,1549.))*(1.16,1.,.91))
    rise = np.zeros(len(rings))
    for i,(center,row,direction) in enumerate(zip(centers,rings,directions)):
        if center[2] < 1510:
            continue
        for point in row:
            p,n,_,_ = head.find_nearest(Vector(point))
            projection = max(.5,np.dot(n,direction))
            rise[i] = max(rise[i], (.65-np.dot(point-p,n))/projection)
    # Spread each positive correction smoothly over neighbouring stations.
    t = np.r_[0.,np.linalg.norm(np.diff(centers,axis=0),axis=1).cumsum()]
    delta = (t[:,None]-t[None,:])/18.
    smooth = np.max(rise[None,:] * np.exp(-delta*delta),axis=1)
    return rings + (smooth[:,None]*directions)[:,None,:]


def _loft(keys, steps=6, cols=24):
    """Piecewise Hermite path. Width is perpendicular to the direction and scalp normal."""
    p = np.asarray(keys, float)
    arc = np.r_[0., np.linalg.norm(np.diff(p[:, :3], axis=0), axis=1).cumsum()]
    slopes = np.gradient(p, arc, axis=0)
    # Keep tapered ends positive, including a deliberately short final interval.
    for j in range(3, 5):
        slopes[1:-1,j][np.diff(p[:,j])[:-1]*np.diff(p[:,j])[1:] <= 0.] = 0.
    i = np.arange(len(p)-1).repeat(steps)
    u = np.tile(np.arange(steps) / steps, len(p)-1)[:,None]
    a = u*u*(3. - 2.*u)
    b = u*(1.-u) * np.diff(arc)[i,None]
    q = p[i]*(1-a) + p[i+1]*a + b*((1-u)*slopes[i] - u*slopes[i+1])
    q = np.vstack((q,p[-1]))
    if q[:,3:].min() <= 0:
        raise ValueError("Negative radius on hair guide")
    line = q[:,:3]
    tangent = _unit(np.gradient(line, axis=0))
    hint = (line - (0., 8., 1550.)) * (1.12, 1., .89)
    hint[:,2] = np.maximum(hint[:,2], 0.)
    width = _unit(np.cross(hint, tangent))
    out = np.cross(tangent, width)
    phi = np.arange(cols) * (2.*pi / cols)
    w = q[:,3,None] * np.cos(phi)
    # Broad sheets cup the cranium. The last narrow sections become elliptical.
    h = q[:,4,None]*np.sin(phi)*(1.-.135*np.sin(phi)+.109*np.cos(phi)) - (w*w)/227.
    return line[:,None] + w[...,None]*width[:,None] + h[...,None]*out[:,None]


def _faces(count, cols):
    i = np.arange((count-1)*cols)
    j = i + 1 - (i % cols == cols-1)*cols
    return (np.stack((i,j,j+cols,i+cols),axis=1).tolist() +
            [list(reversed(range(cols))), list(range(len(i), len(i)+cols))])


def _material(name, rgb, rough=.48, metal=0., spec=.26, tint=False):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.)
    m.use_nodes = True
    shader = m.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1.)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Specular IOR Level"].default_value = spec
    if tint:
        color = m.node_tree.nodes.new("ShaderNodeVertexColor")
        color.layer_name = "Chestnut"
        color.location = (-260.,240.)
        m.node_tree.links.new(color.outputs["Color"], shader.inputs["Base Color"])
    return m


def _mesh(name, points, faces, mat, colors=None):
    data = bpy.data.meshes.new(name)
    xyz = np.asarray(points).reshape(-1,3) * .001
    data.from_pydata(xyz.tolist(), [], faces)
    data.materials.append(mat)
    data.polygons.foreach_set("use_smooth", np.ones(len(data.polygons), bool))
    if colors is not None:
        layer = data.color_attributes.new(name="Chestnut", domain="POINT", type="FLOAT_COLOR")
        rgba = np.ones((len(xyz),4), np.float32)
        rgba[:, :3] = colors.reshape(-1,3)
        layer.data.foreach_set("color", rgba.ravel())
    data.update()
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    return ob


def _undercoat(mat):
    # Keep the base inside the locks. A recess at the ear leaves room for the helix.
    n, m = 128, 42
    points = []
    for j in range(m):
        for k in range(n):
            angle = 2*pi*k/n
            az = abs(180 - abs(180 - 360*k/n))
            hem = np.interp(az, [0,18,35,48,57,66,73,77,85,95,102,111,128,180],
                            [1607,1605,1602,1591,1572,1546,1516,1544,1559,1559,1549,1492,1467,1462])
            t = .5 - .5*cos(pi * j/m)
            z = hem + (1647.-hem)*t
            scalp = np.array(ring(z*.001,angle))*1000.
            base = np.array([0., 8., 1550.])
            lift = (scalp-base) * (1.,1.,.94)
            lift[2] = max(0.,lift[2])
            scalp += _unit(lift) * (1.2 + 4.*sin(.55*pi*t))
            # Ease in over the occiput, keeping the central hairline out of the neck.
            below = np.clip((1542.-z)/78., 0.,1.)
            if az > 102:
                contour = np.array((78.*sin(angle), 9.-86.*cos(angle), z))
                scalp += (contour-scalp) * below
            points.append(scalp)
    points.append((0.,12.,1652.))
    faces = _faces(m,n)[:-2]
    faces += [[(m-1)*n+i, (m-1)*n+(i+1)%n, m*n] for i in range(n)]
    return _mesh("Hair.Undercoat",points,faces,mat)


def _pigment(rings, s, value, rgb):
    # Shared band across adjacent locks, with local strand breakup and a cooler underface.
    phase = np.arange(rings.shape[1])*2*pi/rings.shape[1]
    side = np.sin(phase)[None,:]
    x,y,z = rings.transpose((2,0,1))
    arc = np.asarray(s)[:,None]
    root = .42 + .58*np.clip(arc*4.2,0.,1.)
    edge = .58 + .42*np.maximum(side,0.)
    gleam = np.exp(-((z - 1591. + .06*x + .17*y)/12.)**2)
    fiber = .079*np.sin(7*phase + 3.*arc) + .033*np.cos(4*phase - 1.2*arc)
    fade = .65 + .35*np.clip((z-1445.)/72., 0.,1.)
    diffuse = (edge+fiber)*root*fade
    warmth = gleam * (.04 + .53*np.maximum(side,0.)**2)
    return value*np.asarray(rgb)*(diffuse[...,None] + warmth[...,None]*(1.,1.25,1.22))


def _bindings(rings, chain):
    if chain is None:
        return [{"head": 1.} for _ in rings]
    root, tip = CHAINS[chain]
    a,b,c = np.asarray(_JOINTS[root,tip])[:,2]
    z = rings[:,:,2].mean(axis=1)
    def rise(u):
        u = np.clip(u,0.,1.)
        return u*u*(3.-2.*u)
    moving = rise((a+9.-z)/31.)
    free = rise((b+11.-z)/(.68*(b-c)))
    return [{"head": 1.-w, root: w*(1.-v), tip: w*v} for w,v in zip(moving,free)]


def _groups(ob, profiles, cols):
    groups = {}
    for i, row in enumerate(profiles):
        ids = list(range(i*cols, (i+1)*cols))
        for name, weight in row.items():
            if weight <= 0.:
                continue
            if name not in groups:
                groups[name] = ob.vertex_groups.new(name=name)
            groups[name].add(ids, float(weight), "REPLACE")


def _primary(name, keys, value, chain, mat, rgb, children, head):
    rings = _seat(_loft(keys),head)
    n,cols = rings.shape[:2]
    length = np.linalg.norm(np.diff(rings.mean(1),axis=0),axis=1)
    s = np.r_[0.,length.cumsum()] / length.sum()
    weights = _bindings(rings,chain)
    parent = _mesh("Hair."+name, rings, _faces(n,cols), mat, _pigment(rings,s,value,rgb))
    _groups(parent,weights,cols)
    result = [parent]
    for j,(factor, keys) in enumerate(children):
        # Vote from a station inside the child span, including for returning tips.
        row = rings[np.argmin(abs(s - (keys[0][0] + keys[-1][0])*.5))]
        hint = row[cols//4] - row[3*cols//4]
        child = branch(rings, keys, outward=hint, weights=weights, steps=33, columns=12)
        shade = _pigment(child.rings,child.s,value*factor,rgb)
        ob = _mesh(parent.name+".Curl"+str(j+1),child.rings,child.faces,mat,shade)
        ob["hair_guide"] = parent.name
        _groups(ob,child.weights,child.rings.shape[1])
        result.append(ob)
    return result

def _wisp(h, drift, start=.32, end=.98, span=3., air=2., side=1.):
    """One child grows out of the volume, then leaves the silhouette asymmetrically."""
    u = .58*side
    key = ((start, .26*side,-.95,0.,.28,.15),
           (start+.31*(end-start),u*.83,-.26,0.,span*.8,span*.37),
           (start+.67*(end-start),u,.5*air,drift*.13,span,span*.36),
           (start+.88*(end-start),u*1.26,air,drift*.64,span*.52,span*.24),
           (end,u*1.38,air*.62,drift,.13,.09))
    return h, key


def _inlay(value, side, start=.14, end=.79, width=2.6):
    """Short, nearly flush ridge which returns into the parent."""
    return value, ((start,side*.65,-1.2,0.,.22,.13),
                   (start+.28*(end-start),side*.94,-.27,0.,width,.46*width),
                   (start+.67*(end-start),side,-.05,0.,.71*width,.29*width),
                   (end,side*.84,-.61,0.,.2,.12))


def _cut():
    # Station = x, y, z, half-width, half-depth. Deliberately different root heights
    # at the two sides of the part. .L and .R refer to the wearer.
    yield "Sweep.R", [
        (19,-65,1611,5.5,1.5),(10,-76,1617,10,4.6),(-9,-87,1614,15,6.4),
        (-32,-83,1596,14,6),(-53,-68,1584,11.4,4.5),(-69,-42,1566,8,3.6),
        (-76,-30,1549,3.8,2),(-76,-23,1538,.26,.19)], 1.1,None,(
        (1.17, ((.08,.04,-1.,0.,.35,.16),(.32,.32,-.28,0.,3.,1.25),
                (.51,.56,.46,1.,3.8,1.23),(.67,.61,2.,5.2,1.8,.82),(.74,.68,1.,6.,.15,.12))),
        _inlay(1.11,-.64,.11,.7,2.35))
    yield "Arc.R", [
        (18,-60,1617,5.,1.7),(14,-71,1612,8.,3.7),(3,-81,1602,10,4.),
        (-16,-85,1592,8.,3.5),(-33,-81,1583,5.,2.),(-50,-70,1579,.23,.16)], .97,None,(
        _wisp(1.16,4.,.22,.93,1.37,.55),)
    yield "Sweep.L", [
        (20,-64,1610,6.,1.4),(31,-74,1615,11.,4.5),(46,-71,1612,15.,6.1),
        (63,-59,1597,17,7),(76,-40,1577,13,6.2),(83,-21,1569,9.,4.1),
        (82,2,1568,4.7,2.2),(80,21,1561,.28,.16)], 1.06,None,(
        _inlay(1.2,.56,.09,.65,2.7), _wisp(1.26,-3.6,.17,.79,2.6,.79,-1))
    yield "Arc.L", [
        (22,-66,1612,4,1.6),(29,-71,1608,8.7,3.),(43,-72,1596,10,4.7),
        (56,-62,1582,8,3.5),(68,-47,1572,4.5,2.5),(73,-31,1575,.26,.19)], .94,None,(
        _inlay(1.08,-.52,.11,.9,2.),)
    # Low interior of the cut, bridging only the valleys behind the ear and nape.
    yield "Under.Nape", [
        (18,91,1531,22,5),(14,92,1508,25,8),(14,89,1481,26,7.8),
        (14,82,1455,24,7),(11,74,1436,15,4.6),(5,73,1427,.3,.22)], .63,4,()
    yield "Under.Nape.R", [
        (-35,77,1531,16,5),(-30,87,1502,21,7.5),(-27,86,1479,24,7.8),
        (-28,79,1451,23,7),(-34,70,1435,13,4.6),(-39,64,1428,.3,.22)], .68,4,()
    yield "Under.Ear.L", [
        (74,30,1539,8.,4.),(81,26,1517,13,6.2),(80,15,1490,19,7.4),
        (77,4,1460,20,7.5),(69,-3,1434,15,4.3),(55,-8,1426,.28,.18)], .71,2,()
    yield "Under.Ear.R", [
        (-76,32,1542,7.,3.),(-80,24,1517,13,6.),(-80,13,1491,19,7.1),
        (-80,1,1458,21,7.),(-73,-4,1435,15,4.3),(-59,-9,1428,.28,.18)], .66,3,()
    # Cheek-facing inner curtains. The right side turns in towards the chin first.
    yield "Temple.R", [
        (-47,-49,1614,11,5),(-60,-51,1597,13.8,6),(-71,-49,1578,14.5,6.2),
        (-79,-43,1544,15,7.),(-82,-43,1502,16.8,7.8),(-76,-49,1463,13,6.1),
        (-66,-52,1439,8.6,4),(-54,-47,1424,3.6,2.),(-51,-40,1419,.24,.14)], 1.03,1,(
        _wisp(1.24,10,.26,.94,3.4,2.4), _inlay(1.16,-.48,.17,.78,3.7))
    yield "Temple.L", [
        (45,-51,1609,9,4),(59,-49,1592,13,5.6),(70,-47,1570,12.6,5.7),
        (77,-43,1542,12.9,6),(79,-41,1510,13,6.2),(76,-45,1477,10.5,5.),
        (69,-49,1456,7.2,3.25),(59,-43,1440,3.,1.6),(58,-36,1434,.28,.14)], .97,0,(
        _wisp(1.22,-7.,.32,.975,2.75,1.75,-1.),_inlay(1.17,.48,.17,.75,3.25))
    yield "Crown.R", [
        (16,-50,1626,8.,2.),(3,-60,1634,18.,6.),(-20,-65,1633,23,8),
        (-48,-61,1616,24.,9.),(-71,-45,1591,22.,9.2),(-86,-28,1555,21.,8.8),
        (-92,-23,1519,22.,9.5),(-91,-25,1482,20.,8.),(-83,-32,1451,16.,6.),
        (-69,-35,1428,10.,4.5),(-54,-27,1416,.3,.16)], 1.,1,(
        _wisp(1.16,9.,.38,.99,4.3,2.8),_inlay(1.18,-.52,.12,.63,3.4))
    yield "Crown.L", [
        (17,-48,1625,7.3,2.),(31,-54,1628,13,5.3),(49,-51,1625,19.,7.),
        (69,-39,1612,22,8.8),(82,-24,1586,21,8.6),(88,-15,1555,17.,6.5),
        (90,-18,1519,16,6.),(87,-22,1483,14,5.3),(78,-29,1452,10.3,4.5),
        (66,-30,1434,5.,2.9),(58,-23,1426,.22,.14)], 1.01,0,(
        _wisp(1.13,7.2,.27,.94,3.,2.7),_inlay(1.21,-.42,.06,.58,3.))
    # Outer body and nape. Each bundle changes breadth, direction and tip height
    # independently. The highlights can be switched off without erasing this relief.
    yield "Mantle.R", [
        (13,-28,1640,8.,2.),(-3,-33,1649,18,6.5),(-31,-34,1649,24,9),
        (-59,-28,1631,25.,10.),(-80,-13,1601,25,10),(-96,0,1565,23,9.),
        (-97,5,1524,21.,9.),(-96,2,1481,20,9),(-89,-6,1448,17.,7.8),
        (-77,-14,1428,11.,4.7),(-63,-12,1419,.34,.21)], .94,3,(
        _inlay(1.15,.39,.11,.74,4.),_wisp(1.14,-8.,.54,.965,4.,2.4,-1.))
    yield "Mantle.L", [
        (13,-29,1641,7.,1.7),(28,-33,1645,16,6.),(49,-25,1635,23,8.6),
        (70,-13,1616,22.,9.),(86,3,1591,22.,8.2),(96,15,1559,22.,7.6),
        (96,25,1523,23.,9.),(95,24,1487,22.,9.),(87,17,1455,19.,8.),
        (75,7,1431,12,5.2),(61,10,1420,.3,.18)], .94,2,(
        _inlay(1.18,-.32,.17,.62,3.7),_wisp(1.22,8.,.37,.99,4.4,2.7))
    yield "Vault.R", [
        (9,-3,1648,9,4),(-12,-4,1659,19.,7.),(-42,-1,1651,25,10.),
        (-70,12,1626,26,11.),(-87,29,1587,24,10.),(-93,35,1545,24,10.),
        (-93,40,1500,23.,10.),(-89,37,1464,20,9.),(-81,28,1439,15.,6.),
        (-66,17,1424,6.,3.3),(-56,11,1421,.3,.15)], .97,3,(
        _inlay(1.21,-.45,.18,.84,4.),_wisp(1.15,7.,.42,.978,3.6,2.5))
    yield "Vault.L", [
        (9,-4,1648,9.,3.),(27,-4,1653,17.,7.),(54,6,1640,23.,8.9),
        (75,25,1612,24,10.),(85,47,1578,25,10.),(87,56,1539,23,9.3),
        (86,57,1500,22.,9.),(83,53,1469,20,8.8),(78,43,1447,15.2,6.3),
        (70,30,1428,9.,4.5),(58,29,1418,.28,.16)], .99,2,(
        _wisp(1.12,-7.,.31,.97,3.4,1.45,-1.),_inlay(1.18,.53,.16,.73,3.9))
    yield "Occiput.R", [
        (5,18,1648,8,4.),(-17,26,1655,18,8),(-45,39,1640,23.,9.7),
        (-68,55,1612,24.,10.),(-78,68,1573,25.,10.),(-80,71,1533,24.,9.),
        (-76,74,1490,22,9.),(-70,68,1455,17.,7.),(-63,55,1432,11,4.),
        (-56,47,1425,.27,.16)], .9,3,(
        _wisp(1.24,-7.,.28,.988,4.,2.5,-1.),_inlay(1.2,.56,.14,.66,3.9))
    yield "Occiput.L", [
        (5,20,1648,9.,3.),(25,22,1652,16,6.8),(52,41,1632,22.,9.5),
        (66,66,1599,23.,10.),(69,80,1554,25.,10.),(67,87,1515,24,9.),
        (66,83,1481,20.,8.2),(61,73,1452,16.,7.),(56,60,1436,10.,4.3),
        (48,49,1429,.33,.16)], .96,2,(
        _inlay(1.15,-.36,.13,.66,4.1),_wisp(1.19,8.,.4,.97,3.7,1.6))
    yield "Nape.R", [
        (7,24,1649,7.,3.),(-6,45,1649,15.,7.),(-26,68,1632,23.,9.2),
        (-45,88,1600,24.,10.),(-51,97,1560,24.,10.),(-50,100,1521,22.,9.),
        (-51,96,1481,21.,9.),(-48,86,1451,17.,7.),(-37,71,1431,9.,3.8),
        (-26,66,1428,.25,.14)], .99,4,(
        _wisp(1.17,8.,.31,.92,3.9,1.7),_inlay(1.12,-.45,.31,.72,3.6))
    yield "Nape.L", [
        (5,26,1649,7.,2.8),(17,43,1647,13.,7.),(32,69,1627,20.,9.5),
        (39,93,1594,24.,10.),(40,105,1552,24.,9.6),(38,107,1512,23.,9.),
        (33,101,1476,21.,8.5),(30,89,1449,17.,6.7),(27,73,1431,8.,4.1),
        (24,65,1425,.3,.16)], .96,4,(
        _wisp(1.15,-6.,.27,.955,4.2,2.2,-1.), _inlay(1.13,.38,.15,.68,3.5))
    yield "Nape.Center", [
        (4,27,1646,6.,3.),(4,49,1647,14,6.9),(2,79,1629,21,9.),
        (-6,102,1594,25.,9.8),(-12,111,1557,27.,10.),(-11,114,1517,26.,9.),
        (-6,107,1478,24.,9.),(-4,95,1453,19.,7.6),(-8,81,1436,12.,5.4),
        (-21,73,1429,.38,.19)], 1.,4,(
        _inlay(1.17,-.57,.23,.68,4.7),_wisp(1.16,8.,.36,.986,4.6,2.6))

def build(*, chestnut=(.159,.031,.020), children=True, slide=True):
    """Return independent mesh objects with per-ring skin weights, in metres."""
    dark = _material("Hair • Umber",(.047,.008,.007),.58,spec=.17)
    gloss = _material("Hair • Chestnut",chestnut,rough=.52,spec=.168,tint=True)
    objects = [_undercoat(dark)]
    head = _envelope()
    for name, keys, value, chain, detail in _cut():
        objects.extend(_primary(name,keys,value,chain,gloss,chestnut,detail if children else (),head))
    if slide:
        objects.extend(_slide(objects))
    for ob in objects:
        if not ob.vertex_groups:
            ob.vertex_groups.new(name="head").add(list(range(len(ob.data.vertices))),1.,"REPLACE")
    return objects


def bind(rig, objects, head="head"):
    """Add two-bone chains and one armature modifier per supplied object."""
    if head not in rig.data.bones:
        raise ValueError("Expected a head bone before binding hair")
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        local = rig.matrix_world.inverted()
        bones = rig.data.edit_bones
        for names,line in _JOINTS.items():
            parent = bones[head]
            for j,name in enumerate(names):
                b = bones.get(name) or bones.new(name)
                b.head = local @ (Vector(line[j])*.001)
                b.tail = local @ (Vector(line[j+1])*.001)
                b.parent = parent
                b.use_connect = (j > 0)
                parent = b
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    for ob in objects:
        if head != "head" and "head" in ob.vertex_groups:
            ob.vertex_groups["head"].name = head
        world = ob.matrix_world.copy()
        ob.parent = rig
        ob.matrix_world = world
        modifier = ob.modifiers.get("Hair follow") or ob.modifiers.new("Hair follow","ARMATURE")
        modifier.object = rig
    return CHAINS


def _slide(objects):
    """Sculpt two lobed ginkgo leaves above a curved metal bar seated on the hair."""
    skin = [ob for ob in objects if ob.name.startswith("Hair.") and "Undercoat" not in ob.name]
    trees = [BVHTree.FromPolygons([v.co*1000. for v in ob.data.vertices],
                                  [p.vertices[:] for p in ob.data.polygons]) for ob in skin]
    normal = np.array([.8,-.6,0.])
    u_axis, up = np.array([.6,.8,0.]), np.array([0.,0.,1.])
    origin = 1.5*u_axis + 1574.*up

    def contact(x,z):
        start = 145.*normal + origin + x*u_axis + z*up
        hits = [t.ray_cast(Vector(start),Vector(-normal),85.)[3] for t in trees]
        return 145.-min(t for t in hits if t is not None)

    # The spring bar, including both of its ends, follows the actual silhouette.
    bar = np.array([(x,-.27*x,contact(x,-.27*x)) for x in np.linspace(-12.,15.,19)])
    base = np.max(bar[:,2])
    def place(x,z,h):
        return origin + u_axis*x + up*z + normal*h

    verts,faces,tones = [],[],[]
    def tube(path,radius,color):
        q = np.asarray(path)
        t = _unit(np.gradient(q,axis=0))
        f = _unit(np.cross(t,normal))
        g = np.cross(t,f)
        phase = np.arange(8)*pi/4.
        tube = (q[:,None] + radius*(f[:,None]*np.cos(phase)[None,:,None] +
                                    g[:,None]*np.sin(phase)[None,:,None]))
        start = len(verts)
        verts.extend(tube.reshape(-1,3))
        faces.extend([[start+i for i in row] for row in _faces(len(path),8)])
        tones.extend([color]*(len(path)*8))

    brass = (.65,.275,.062)
    pearl = (1.,.76,.32)
    gild = (.82,.435,.09)
    tube([place(x,z,d+.32) for x,z,d in bar],1.02,brass)
    tube([place(x,z,base+1.1-(x*x+z*z)/200.) for x,z,_ in bar[1:-1]],.53,pearl)
    for x,z,d in bar[1:-1:6]:
        tube([place(x,z,d-.22),place(x+.3,z,base+1.15-(x*x+z*z)/200.)],.86,gild)

    def fan(x,z,angle,size,lift):
        def blade(r,t):
            # Slightly pleated rim with a notch between the two lobes.
            beta = angle+.79*t
            radius = r*size*(1.-.175*np.exp(-(t/.12)**2) + .033*cos(12.*t) - .05*t*t)
            a,b = x+cos(beta)*radius, z+sin(beta)*radius
            d = base+lift+.86*r-.54*r*r-.21*r*cos(13.*t) - (a*a+b*b)/188.
            return place(a,b,d)
        colors = [brass,gild,pearl]
        j0 = len(verts)
        rows,cols = 8,41
        for side in (0,1):
            for i,r in enumerate(np.linspace(.05,1.,rows)):
                for j,t in enumerate(np.linspace(-1.,1.,cols)):
                    verts.append(blade(r,t)-normal*side*.65)
                    tones.append(colors[0 if side else (2 if i==rows-1 else 1)])
                    if i and j:
                        end = len(verts)-1
                        face = [end-cols-1,end-1,end,end-cols]
                        faces.append(face[::-1] if side else face)
        border = (list(range(cols)) + [i*cols+cols-1 for i in range(1,rows)]
                  + list(range(rows*cols-2,(rows-1)*cols-1,-1))
                  + [i*cols for i in reversed(range(1,rows-1))])
        for a,b in zip(border,border[1:]+[border[0]]):
            a,b = j0+a,j0+b
            faces.append([a,b,b+rows*cols,a+rows*cols])
        for t in (-.76,-.47,-.22,.21,.48,.73):
            tube([blade(r,t) for r in np.linspace(.16,.92,9)],.125,pearl)
        tube([place(1.,-.4,base+1.), blade(.061,0.),blade(.17,0.)],.58,gild)

    fan(-2.,1.5,2.32,16.5,2.05)
    fan(3.,1.8,1.02,12.6,2.65)
    center = place(.8,-.35,base+2.25)
    circle = [center+3.64*(u_axis*cos(q)+up*sin(q)) for q in np.linspace(0.,2*pi,29)]
    tube(circle,.67,pearl)
    metal = _material("Hair • Ginkgo",gild,.32,.52,.36,True)
    clip = _mesh("Hair.Ginkgo",verts,faces,metal,np.asarray(tones))
    gem = _material("Hair • Enamel",(.011,.237,.223),.21,.18,.47)
    center += normal*.76
    ball = [center+3.45*cos(phi)*(u_axis*cos(q)+up*sin(q))+2.33*sin(phi)*normal
            for phi in np.linspace(-1.54,1.54,17) for q in np.arange(24)*pi/12.]
    stone = _mesh("Hair.Jade",ball,_faces(17,24),gem)
    return [clip,stone]
