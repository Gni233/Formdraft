"""Trace a visible lid margin into editable pixel-space cubic Béziers.

Stations run from the inner to the outer canthus on both sides. All distances
use the caller's registered image frame. No image, camera or depth is inferred.
"""
import math


def template():
    return dict(layer='', spans=[])


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _uncertainty(u):
    if not _number(u) or u <= 0:
        raise ValueError('uncertainty_px 需为正的有限像素读图误差')


def _xy(z):
    return [z.real, z.imag]


def _unit(z):
    return z / abs(z)


def _angle(z):
    return math.degrees(math.atan2(z.imag, z.real))


def _limit(length, u):
    # Each endpoint may move by u. Very short arms have no reliable heading.
    return math.degrees(math.asin(2*u/length)) if length > 2*u else None


def evaluate(controls, t):
    """Position along one cubic at parameter t, in 2D or lifted to 3D."""
    if (not _number(t) or not 0 <= t <= 1 or len(controls) != 4
            or len(controls[0]) not in (2, 3)
            or any(len(p) != len(controls[0]) or not all(map(_number, p)) for p in controls)):
        raise ValueError('需要四个同维控制点和 0 至 1 内的参数')
    s = 1-t
    return [s**3*a + 3*s*s*t*b + 3*s*t*t*c + t**3*d for a,b,c,d in zip(*controls)]


def _length(a, b, c, d, tol):
    """Bound arc length by chord and control polygon at each subdivision."""
    low = abs(d-a)
    high = abs(b-a) + abs(c-b) + abs(d-c)
    if high-low <= 2*tol:
        return (high+low)/2
    x, y, z = (a+b)/2, (b+c)/2, (c+d)/2
    l, r = (x+y)/2, (y+z)/2
    m = (l+r)/2
    return _length(a,x,l,m,tol/2) + _length(m,r,z,d,tol/2)


def _validate(code, path, lid):
    if not isinstance(path, (list, tuple)) or len(path) < 2:
        raise ValueError(code+' 从内眦向外眦提供可见站位')
    if any(not isinstance(p, (list, tuple)) or len(p) != 2 or not all(map(_number,p))
           for p in path):
        raise ValueError(code+' 站位需为有限像素坐标 [x,y]')
    pts = [complex(*p) for p in path]
    if any(a == b for a,b in zip(pts,pts[1:])):
        raise ValueError(code+' 相邻站位重合，无法读方向')
    if (not isinstance(lid,dict) or not isinstance(lid.get('layer'),str)
            or not lid['layer'].strip() or not isinstance(lid.get('spans'),list)
            or not lid['spans']):
        raise ValueError(code+' 需要 lid.layer 和 lid.spans，见 LIDS.md')
    start = 1
    known = False
    for row in lid['spans']:
        pair = row.get('stations') if isinstance(row,dict) else None
        if (not isinstance(pair,list) or len(pair) != 2 or any(type(i) != int for i in pair)
                or pair[0] != start or not start < pair[1] <= len(pts)):
            raise ValueError(code+' stations 从 1 起，相邻段共用端点，按序覆盖所有站位')
        end = pair[1]
        k = row.get('kind')
        if k not in ('line','curve','uncertain','gap'):
            raise ValueError(code+' kind 用 line、curve、uncertain 或 gap')
        visible = k in ('line','curve')
        if 'join' in row and (not known or not visible or row['join'] not in ('smooth','turn')):
            raise ValueError(code+' join 只在两段可见边界的交接点用 smooth 或 turn')
        if visible:
            if end-start < 2 or pts[start-1] == pts[end-1]:
                raise ValueError(code+' 可判形段需两个相异端点和至少一个实测中点')
        elif (not isinstance(row.get('reason'),str) or not row['reason'].strip()
              or (k == 'gap' and end-start != 1)):
            raise ValueError(code+' 模糊或遮挡段写明 reason，gap 只跨断口两侧相邻站号')
        start, known = end, visible
    if start != len(pts):
        raise ValueError(code+' spans 未覆盖最后一个站位')
    return pts


def _measure(code, index, row, pts, u, observed):
    i,j = row['stations']
    k = row['kind']
    part = dict(span=index, stations=[i,j], kind=k, join=None, fit_kind=None)
    if k in ('gap','uncertain'):
        return dict(part, reason=row['reason'])
    p = pts[i-1:j]
    chord = p[-1]-p[0]
    local = [(v-p[0])*_unit(chord).conjugate() for v in p]
    sag = [v.imag for v in local[1:-1]]
    bow = max(sag,key=abs)
    forward = all(b.real > a.real for a,b in zip(local,local[1:]))
    # Re-read bowed candidates from the actual stations, even on a line target.
    eps = 1e-12*abs(chord)
    straight = k == 'line' and forward and abs(bow) <= (eps if observed else u+eps)
    if k == 'line' and not straight and not observed:
        raise ValueError(f'{code} {i}–{j} 直段有折返或离弦 {abs(bow):.3g} px 超过读图误差。'
                         '核对中点、分段或改用 curve')
    return dict(part, fit_kind='line' if straight else 'curve',
                chord_px=abs(chord), direction_deg=_angle(chord),
                direction_error_deg=_limit(abs(chord),u),
                sampled_px=sum(abs(b-a) for a,b in zip(p,p[1:])),
                offsets_px=sag, bow_px=bow, fit_error_px=abs(bow) if straight else 0.)


def _endpoint(a,b,c):
    """Tangent of the quadratic interpolant in chord-length parameter."""
    x,y = b-a,c-b
    return _unit(_unit(x) + abs(x)/(abs(x)+abs(y))*(_unit(x)-_unit(y)))


def _pieces(part, pts):
    i,j = part['stations']
    if part['fit_kind'] is None:
        return []
    p = pts[i-1:j]
    if part['fit_kind'] == 'line':
        t = _unit(p[-1]-p[0])
        return [[i,j,t,t]]
    edges = [_unit(b-a) for a,b in zip(p,p[1:])]
    tangents = [_endpoint(*p[:3])]
    for a,b in zip(edges,edges[1:]):
        # A reversal has no common tangent. Keep it visible for review.
        tangents.append(_unit(a+b) if abs(a+b) > 1e-12 else None)
    tangents.append(-_endpoint(*p[-3:][::-1]))
    return [[i+n,i+n+1,tangents[n] or d,tangents[n+1] or d] for n,d in enumerate(edges)]


def _smooth(code, left, right, pts, p, q, observed):
    """Share the tangent direction, leaving each short segment its own handle length."""
    a,b = left[0],right[1]
    knot = left[1]
    u,v = pts[knot-1]-pts[a-1],pts[b-1]-pts[knot-1]
    x,y = _unit(u),_unit(v)
    if p == q == 'line':
        if abs(x-y) <= 1e-12:
            return True
    else:
        direction = x if p == 'line' else y if q == 'line' else x+y
        if abs(direction) > 1e-12 and all((d.conjugate()*direction).real >= 0 for d in (x,y)):
            left[3] = right[2] = _unit(direction)
            return True
    if not observed:
        raise ValueError(f'{code} 第 {knot} 站无法保持 smooth。复核转向，必要时用 turn 或补一段过渡')
    return False


def read(code, path, lid, uncertainty_px, *, observed=False):
    """Build cubic controls and measure raw stations. Input coordinates are never mutated."""
    u = uncertainty_px
    _uncertainty(u)
    pts = _validate(code,path,lid)
    spans = [_measure(code,n,row,pts,u,observed) for n,row in enumerate(lid['spans'],1)]
    pieces = [_pieces(s,pts) for s in spans]
    events, curves, turns = [], [], []
    joins = {}
    known = set()
    for n,(row,s,group) in enumerate(zip(lid['spans'],spans,pieces)):
        i,j = s['stations']
        if not group:
            events.append(dict(focus=code,kind=s['kind'],stations=[i,j],reason=s['reason']))
            continue
        known.update(range(i,j))
        if n and pieces[n-1]:
            s['join'] = joins[i] = row.get('join','smooth')
            if s['join'] == 'smooth' and not _smooth(code,pieces[n-1][-1],group[0],pts,
                    spans[n-1]['fit_kind'],s['fit_kind'],observed):
                events.append(dict(focus=code,kind='broken_tangent',stations=[i]))
    for s,group in zip(spans,pieces):
        if not group:
            continue
        s['arc_px'] = 0.
        for i,j,x,y in group:
            a,d = pts[i-1],pts[j-1]
            h = abs(d-a)/3
            controls = [a,a+x*h,d-y*h,d]
            # Subdivide about the first station so a large image origin
            # cannot dominate the relative length tolerance of a short stroke.
            arc = _length(0j,x*h,d-a-y*h,d-a,tol=h*3e-6)
            s['arc_px'] += arc
            curves.append(dict(stations=[i,j],span=s['span'],kind=s['fit_kind'],
                               controls=list(map(_xy,controls)),arc_px=arc))
    for i in range(2,len(pts)):
        if i-1 not in known or i not in known:
            continue
        a,b,c = pts[i-2:i+1]
        x,y = b-a,c-b
        in_err,out_err = _limit(abs(x),u),_limit(abs(y),u)
        err = None if None in (in_err,out_err) else in_err+out_err
        turns.append(dict(station=i,join=joins.get(i),in_deg=_angle(x),out_deg=_angle(y),
                          turn_deg=_angle(_unit(y)*_unit(x).conjugate()),error_deg=err))
        if abs(_unit(x)+_unit(y)) < 1e-12:
            events.append(dict(focus=code,kind='reversal',stations=[i-1,i,i+1]))
    return dict(focus=code,layer=lid['layer'],station_count=len(pts),observed=observed,
                uncertainty_px=u,spans=spans,curves=curves,turns=turns,events=events)


def _difference(a,b):
    return (a-b+180) % 360-180


def _angle_change(rows, key, error, result, events, code, stations, kind):
    values = [r[key] for r in rows]
    bounds = [r[error] for r in rows]
    result[key] = values
    offsets = [_difference(v,values[0]) for v in values[1:]]
    result[kind+'_delta_deg'] = offsets
    bound = None if None in (bounds[0],bounds[2]) else bounds[0]+bounds[2]
    result[kind+'_limit_deg'] = bound
    if bound is not None and abs(offsets[1]) > bound:
        events.append(dict(focus=code,kind=kind,stations=stations,
                           before_deg=offsets[0],after_deg=offsets[1],limit_deg=bound))


def compare(code, reference, before, after, uncertainty_px):
    """Compare registered read() reports in reference, before, after order."""
    u = uncertainty_px
    _uncertainty(u)
    reports = reference,before,after
    def signature(r):
        return (r['layer'],r['station_count'],
                [(p['stations'],p['kind'],p['join']) for p in r['spans']],
                [t['station'] for t in r['turns']])
    if any(r['focus'] != code or signature(r) != signature(reference)
           or r['uncertainty_px'] != u for r in reports):
        raise ValueError(code+' 三份读数须共用同一层、站号、分段法和配准后的像素误差')
    spans, turns, events = [], [], []
    for event in reference['events']+after['events']:
        if event not in events:
            events.append(event)
    for rows in zip(*(r['spans'] for r in reports)):
        source = rows[0]
        i,j = source['stations']
        result = dict(stations=[i,j],kind=source['kind'])
        spans.append(result)
        if source['fit_kind'] is None:
            result['reason'] = source['reason']
            continue
        for key in ('sampled_px','arc_px','chord_px','bow_px'):
            result[key] = [s[key] for s in rows]
        base,old,new = result['chord_px']
        # Two endpoints, measured twice. A pure extension need not change any angle.
        if abs(new-base) > 4*u:
            events.append(dict(focus=code,kind='chord',stations=[i,j],
                               before_px=old-base,after_px=new-base,limit_px=4*u))
        _angle_change(rows,'direction_deg','direction_error_deg',result,events,code,[i,j],'direction')
        # Subtract at the same interior stations. Equal peak heights may hide a shifted bend.
        offsets = [[b-a,c-a] for a,b,c in zip(*(s['offsets_px'] for s in rows))]
        result['offset_delta_px'] = offsets
        for n,(old,new) in enumerate(offsets,i+1):
            if abs(new) > 2*u or abs(new)-abs(old) > u:
                events.append(dict(focus=code,kind='bow',stations=[i,n,j],
                                   before_px=old,after_px=new,uncertainty_px=u))
    for rows in zip(*(r['turns'] for r in reports)):
        i = rows[0]['station']
        result = dict(station=i,join=rows[0]['join'])
        _angle_change(rows,'turn_deg','error_deg',result,events,code,[i-1,i,i+1],'turn')
        turns.append(result)
    return dict(focus=code,layer=reference['layer'],order=['reference','before','after'],
                uncertainty_px=u,spans=spans,turns=turns,events=events)
