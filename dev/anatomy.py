"""Local construction frames and visible width profiles. No character constants."""
import math
from statistics import median


def point(v):
    if not isinstance(v, list) or len(v) != 3 or not all(
            type(x) in (float, int) and math.isfinite(x) for x in v):
        raise ValueError("需要三维坐标 [x,y,z]，同一右手坐标系、同一单位")
    return v


def diff(a, b):
    return [u-v for u, v in zip(point(a), point(b))]


def dot(a, b):
    return sum(u*v for u, v in zip(a, b))


def unit(v):
    size = math.hypot(*v)
    if size < 1e-9 or not math.isfinite(size):
        raise ValueError("掌面锚点重合或共线，请重选")
    return [t/size for t in v]


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return [y*k-z*j, z*i-x*k, x*j-y*i]


def frame(side, wrist, index, little):
    """Use anatomical side. Width runs index→little. +pad is the palm side.

    Canonical hand_axes coordinates are width, pad, distal. Placing a local
    hand may require a reflection. Preserve normals and triangle winding.
    """
    if side not in ('L', 'R'):
        raise ValueError('须按角色本人的 L 或 R，不能按屏幕位置命名')
    across = unit(diff(little, index))
    reach = diff([(a+b)/2 for a, b in zip(index, little)], wrist)
    distal = unit([x-dot(reach, across)*u for x, u in zip(reach, across)])
    normal = unit(cross(across, distal))
    pad = normal if side == 'L' else [-x for x in normal]
    return dict(origin=wrist, width=across, distal=distal, pad=pad,
                flip_faces=dot(cross(across, pad), distal) < 0)


def place(basis, xyz):
    a, b, c = point(xyz)
    return [o+a*u+b*v+c*w for o, u, v, w in zip(
        basis['origin'], basis['width'], basis['pad'], basis['distal'])]


def palm_reading(side, anchors):
    """A neutral pose alone cannot establish a working grasp or condemn extension."""
    basis = frame(side, anchors['wrist'], anchors['index'], anchors['little'])
    pad = basis['pad']
    tip = anchors['thumb_tip']
    root = anchors['thumb_root']
    reach = diff(tip, root)
    facing = unit(diff(anchors['pad'], anchors['nail']))
    p = dot(facing, pad)
    radial = dot(diff(root, anchors['little']), basis['width'])
    angles = {}
    for name in ('index', 'middle', 'ring', 'little'):
        start, near, far, end = anchors['rays'][name]
        def pitch(a, b):
            return math.degrees(math.asin(max(-1., min(1., dot(unit(diff(b,a)), pad)))))
        angles[name] = round(pitch(far, end)-pitch(start, near), 3)
    faults = []
    if radial >= 0:
        faults.append('拇根落在小指外侧，复查左右命名、桡侧和掌骨次序')
    if p <= 0:
        faults.append('掌侧与指甲到指腹方向不一致，重查腕口旋向、末节和镜像绕序')
    conflicts=faults.copy()
    if all(v < 0 for v in angles.values()):
        faults.append('四指一起朝背侧偏转，核对预期手势，在侧视补一次轻屈')
    return dict(frame=basis, conflicts=conflicts, pad_alignment=round(p, 4), bend_change_deg=angles,
                thumb_depth=round(dot(reach,pad),5), questions=faults)


def widths(record):
    """Series of [image row, left, right]. Use separate visible regions, never hidden bones."""
    result = {}
    for name in ('shoulder','waist','lower'):
        rows = record[name]
        if not isinstance(rows, list) or len(rows) < 3:
            raise ValueError(name+' 需要一段逐行轮廓，至少三个不同高度')
        vals = []
        prev = -math.inf
        for row in rows:
            y, left, right = point(row)
            if y <= prev or left >= right:
                raise ValueError(name+' 请按 y 递增排列，保留正宽度')
            vals.append(right-left)
            prev = y
        result[name] = median(vals)
    height = record['height']
    if type(height) not in (int, float) or not math.isfinite(height) or height <= 0:
        raise ValueError('指定可复现的同名基准高度')
    result['shoulder_waist'] = result['shoulder']/result['waist']
    return {**{k:result[k]/height for k in ('shoulder','waist','lower')},
            'ratio':result['shoulder_waist']}


def compare_widths(reference, rendered):
    ref, out = widths(reference), widths(rendered)
    delta = {k:round(100*(out[k]/ref[k]-1), 3) for k in ref}
    return dict(reference=ref, rendered=out, change_percent=delta,
                opposite_drift=delta['shoulder']*delta['lower'] < 0)
