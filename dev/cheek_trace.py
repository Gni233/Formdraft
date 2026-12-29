"""Audit a single visible cheek fragment. Image x right, y down, indices from 1."""
import math

from .observations import evidence_points


ENDS = ('free', 'hair', 'shadow', 'neck', 'crop', 'unknown')
IDENTITY = (1, 0, 0, 1, 0, 0)


def template():
    return dict(kind='', entry='', exit='', probes=[], reason='')


def remeasure(edge):
    """Carry station numbers only. The next image needs its own layer and samples."""
    return dict(template(), probes=[[row[0], [], [], []] for row in edge.get('probes', [])])


def _side(code):
    bits = code.split('.')
    if bits[:2] != ['head', 'cheek'] or len(bits) < 3 or bits[2] not in ('left', 'right'):
        raise ValueError('颊弧按画面分 head.cheek.left 与 head.cheek.right')
    return 1 if bits[2] == 'left' else -1


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _stations(path, side, uncertainty):
    """Positive heading points right of down. Positive sag points toward the face."""
    angles = [math.degrees(math.atan2(b[0]-a[0], b[1]-a[1])) for a, b in zip(path, path[1:])]
    rows = []
    for i, p in enumerate(path):
        row = dict(station=i+1, xy=p, in_deg=angles[i-1] if i else None,
                   out_deg=angles[i] if i < len(angles) else None,
                   turn_deg=None, sag_px=None, zone=None)
        if 0 < i < len(path)-1:
            a, b = path[i-1], path[i+1]
            dx, dy = b[0]-a[0], b[1]-a[1]
            sag = side*((p[0]-a[0])*dy - (p[1]-a[1])*dx)/math.dist(a, b)
            span = min(math.dist(a, p), math.dist(p, b))
            zone = ('entry_exit' if len(path) == 3 else 'entry' if i == 1
                    else 'exit' if i == len(path)-2 else 'middle')
            row.update(turn_deg=math.remainder(angles[i]-angles[i-1], 360),
                       zone=zone, sag_px=sag, shorter_arm_px=span,
                       weak=abs(sag) <= 2*uncertainty or span <= 2*uncertainty)
        rows.append(row)
    return rows


def _probe(j, inside, boundary, outside, kind):
    result = dict(station=j, inside=inside, boundary=boundary, outside=outside)
    if kind == 'ink_inner':
        dx = outside[0]-boundary[0]
        result.update(ink_span_px=math.dist(boundary, outside), outer_dx_px=dx, middle_dx_px=dx/2)
    return result


def read(code, path, edge, size, uncertainty_px):
    """Validate independently marked inside → boundary → beyond transects. No pixel inference."""
    side = _side(code)
    if not _number(uncertainty_px) or uncertainty_px <= 0:
        raise ValueError(code+' 需要正的读图误差')
    if not isinstance(edge, dict) or edge.get('kind') not in ('ink_inner', 'plain', 'gray', 'unknown'):
        raise ValueError(code+' 选 edge.kind 为 ink_inner、plain、gray 或 unknown，见 CHEEKS.md')
    kind = edge['kind']
    result = dict(focus=code, kind=kind, entry=edge.get('entry'), exit=edge.get('exit'),
                  uncertainty_px=uncertainty_px, path=[], probes=[], stations=[])
    if kind == 'unknown':
        reason = edge.get('reason')
        if not isinstance(reason, str) or not reason.strip() or edge.get('probes'):
            raise ValueError(code+' 肤缘未知时写 reason，probes 留空，不能沿遮挡物量脸宽')
        return dict(result, reason=reason.strip())
    if any(result[end] not in ENDS for end in ('entry', 'exit')):
        raise ValueError(code+' 在 entry 和 exit 分别说明断口或 free，见 CHEEKS.md')
    evidence_points(path, size, code, False)
    path = [p[:] for p in path]
    if len(set(map(tuple, path))) != len(path):
        raise ValueError(code+' 请沿同一段连续边有序取点，不能重走同一站')
    probes = edge.get('probes')
    if not isinstance(probes, list) or len(probes) < 2:
        raise ValueError(code+' 至少两处有方向的边界取样，见 CHEEKS.md')
    seen = set()
    for probe in probes:
        if not isinstance(probe, list) or len(probe) != 4:
            raise ValueError(code+' 每针为 [站号,内侧点,边界点,外侧点]')
        j, inside, boundary, outside = probe
        if type(j) is not int or not 1 <= j <= len(path) or j in seen:
            raise ValueError(code+' 取样站号从 1 起，不能重复或越界')
        seen.add(j)
        evidence_points(probe[1:], size, code, True)
        if path[j-1] != boundary:
            raise ValueError(f'{code} 第 {j} 站须落在边界点。有描边时用肤墨内缘，不能用墨心或外缘')
        a, b = path[max(0, j-2)], path[min(len(path)-1, j)]
        # Signed area uses the local chord so the test survives a camera roll.
        def inward(q):
            return side*((q[0]-boundary[0])*(b[1]-a[1]) - (q[1]-boundary[1])*(b[0]-a[0]))
        if not inward(inside) > 0 > inward(outside):
            raise ValueError(f'{code} 第 {j} 站按内向外横穿边界，核对画面左右与弧线顺序')
        result['probes'].append(_probe(j, inside[:], boundary[:], outside[:], kind))
    return dict(result, path=path, stations=_stations(path, side, uncertainty_px))


def _aligned(report, matrix, uncertainty):
    if not isinstance(matrix, (list, tuple)) or len(matrix) != 6 or not all(map(_number, matrix)):
        raise ValueError('需传入六项图像配准矩阵')
    a, b, c, d, x, y = matrix
    if not math.hypot(a, b) or not (math.isclose(a, d) and math.isclose(b, -c)):
        raise ValueError('颊弧配准只允许平移、转动和等比缩放')
    def point(p):
        return [a*p[0]+c*p[1]+x, b*p[0]+d*p[1]+y]
    path = list(map(point, report['path']))
    probes = [_probe(r['station'], point(r['inside']), point(r['boundary']),
                     point(r['outside']), report['kind']) for r in report['probes']]
    return dict(report, path=path, probes=probes, uncertainty_px=uncertainty,
                stations=_stations(path, _side(report['focus']), uncertainty))


def compare(code, reference, before, after, uncertainty_px, matrices=None):
    """Compare in reference pixels. Events ask for review, never prescribe a shape."""
    if not _number(uncertainty_px) or uncertainty_px <= 0:
        raise ValueError(code+' 需要参考图像素单位的正读图误差')
    if matrices is None:
        matrices = dict(before=IDENTITY, after=IDENTITY)
    if any(r['focus'] != code for r in (reference, before, after)):
        raise ValueError(code+' 不能换边或换段复测')
    ref = _aligned(reference, IDENTITY, uncertainty_px)
    old = _aligned(before, matrices.get('before'), uncertainty_px)
    new = _aligned(after, matrices.get('after'), uncertainty_px)
    reports = (ref, old, new)
    out = dict(focus=code, reference=ref, before=old, after=new, stations=[], events=[],
               comparable=False, uncertainty_px=uncertainty_px)
    def flag(kind, reason, station=None, **facts):
        out['events'].append(dict(focus=code, kind=kind, reason=reason, station=station, **facts))
    kinds = {r['kind'] for r in reports}
    if 'unknown' in kinds:
        flag('unknown_edge', '边界有未知，当前无可比肤缘。', limits=[r.get('reason') for r in reports])
        return out
    if 'gray' in kinds and len(kinds) > 1:
        flag('gray_only', '灰模可查几何支撑，需另看同层可见边。')
        return out
    if len({len(r['path']) for r in reports}) != 1:
        raise ValueError(code+' 需同名、同序复测。遇遮挡缩小到可比段')
    if any({p['station'] for p in r['probes']} != {p['station'] for p in ref['probes']}
           for r in (old, new)):
        raise ValueError(code+' 复测须回到相同的边界取样站')
    for end in ('entry', 'exit'):
        owners = [r[end] for r in reports]
        if len(set(owners)) > 1:
            flag('changed_visibility', '断口归属改变，先确认仍是同一可见段。', zone=end, owners=owners)
    if out['events']:
        return out
    out['comparable'] = True
    if len(ref['path']) < 3:
        flag('short_fragment', '可比两点位置，第三点不可见，转向未证。')
    for r, a, b in zip(*(v['stations'] for v in reports)):
        row = dict(station=r['station'], zone=r['zone'],
                   before_dx_px=a['xy'][0]-r['xy'][0], after_dx_px=b['xy'][0]-r['xy'][0],
                   before_dy_px=a['xy'][1]-r['xy'][1], after_dy_px=b['xy'][1]-r['xy'][1])
        out['stations'].append(row)
        if r['turn_deg'] is None:
            continue
        turns = [v['turn_deg'] for v in (r, a, b)]
        sag = [v['sag_px'] for v in (r, a, b)]
        row.update(turns_deg=turns, sag_px=sag, weak=r['weak'] or b['weak'])
        # Near either end, compare two local explanations even below pixel precision:
        # is the new turn closer to a straight continuation than to the source?
        mismatch = abs(math.remainder(turns[2]-turns[0], 360))
        short = r['zone'] != 'middle' and mismatch > min(abs(turns[0]), abs(turns[2])) + 1e-9
        drift = abs(sag[2]-sag[0])
        if short or drift > 2*uncertainty_px or drift-abs(sag[1]-sag[0]) > uncertainty_px:
            flag('short_turn' if short else 'local_bend',
                 '短转向与直行需回原图辨认。' if short else '核对相邻两段的转向和弦距。',
                 **row)
    return out
