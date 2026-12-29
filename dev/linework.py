"""Measure the visible stroke across a selected normal in three registered RGB views.

The caller owns image validation, source registration and file fingerprints.
This module measures display pixels. It cannot establish which shader made them.
"""
import math
from pathlib import PurePosixPath
from statistics import median

from . import comparison
from .observations import evidence_points


REGIONS = ('face', 'skin', 'hair_outer', 'hair_inner', 'outfit')
PHASES = ('after', 'export')
MIN_WIDTH_RATIO = .65
MIN_CONTRAST_RATIO = .5


def template():
    return dict(style='', source='', native_method='', export_method='', scale='',
                axis=[], witness=[], regions={k: dict(kind='', where='', cuts=[]) for k in REGIONS})


def remeasure(spec):
    if spec['style'] == 'none':
        return dict(style='none')
    return dict(after='', export='', native_note='', export_note='',
                after_axis=[], after_witness=[], export_axis=[], export_witness=[],
                regions={k: dict(after=[], export=[]) for k, v in spec['regions'].items()
                         if v['kind'] != 'absent'})


def _need(ok, message):
    if not ok:
        raise ValueError('linework ' + message)


def _text(data, keys):
    _need(isinstance(data, dict), '需填写对象')
    for key in keys.split():
        value = data.get(key)
        _need(isinstance(value, str) and len(value.strip()) >= 2 and
              value.strip().lower() not in ('todo', 'tbd', 'n/a', 'none', '待补', '未知', '...'),
              '请说明 ' + key)


def _path(data, key):
    _text(data, key)
    name = data[key]
    p = PurePosixPath(name)
    _need(not p.is_absolute() and '..' not in p.parts and p.as_posix() == name and
          not any(ch in name for ch in ('\\', ':', '\0')), key + ' 需为工件内相对路径')
    return name


def _point(a, b, t):
    return [x + t * (y - x) for x, y in zip(a, b)]


def _luma(im):
    """Bilinear interpolation in encoded RGB. Integer coordinates are pixel centers."""
    pixels = im.load()
    xmax, ymax = im.width - 1, im.height - 1

    def level(x, y):
        r, g, b = pixels[x, y]
        return .2126 * r + .7152 * g + .0722 * b

    def sample(x, y):
        i, j = math.floor(x), math.floor(y)
        u, v = min(xmax, i + 1), min(ymax, j + 1)
        dx, dy = x - i, y - j
        return ((1 - dy) * ((1 - dx) * level(i, j) + dx * level(u, j)) +
                dy * ((1 - dx) * level(i, v) + dx * level(u, v)))
    return sample


def _edge(values, peak, step, base, sign):
    """Interpolate the nearest crossing of *this* flank's half height."""
    core = values[peak]
    levels = {}
    for fraction in (.2, .4, .5, .6, .8):
        threshold = base + fraction * (core - base)
        i = peak
        while 0 <= i < len(values) and sign * (values[i] - threshold) > 0:
            i += step
        if not 0 <= i < len(values):
            return None
        prev = values[i - step]
        levels[fraction] = i - step + step * (threshold - prev) / (values[i] - prev)
    # A second line in the same window does not establish this one's width.
    boundary = math.ceil(levels[.5]) if step > 0 else math.floor(levels[.5])
    rest = values[boundary::step]
    if any(sign * (value - core) > -.35 * abs(core - base) for value in rest):
        return None
    return levels


def _normal_angle(sample, xy, direction, size):
    x, y = xy
    if not (1 <= x <= size[0] - 2 and 1 <= y <= size[1] - 2):
        return None
    # Smooth across the other dimension before measuring each derivative.
    dx = sum(w * (sample(x + 1, y + i) - sample(x - 1, y + i))
             for i, w in ((-1, 1), (0, 2), (1, 1)))
    dy = sum(w * (sample(x + i, y + 1) - sample(x + i, y - 1))
             for i, w in ((-1, 1), (0, 2), (1, 1)))
    if math.hypot(dx, dy) < 1:
        return None
    cosine = abs(dx * direction[0] + dy * direction[1]) / math.hypot(dx, dy)
    return math.degrees(math.acos(min(1., cosine)))


def _scan(sample, size, cut, scale):
    a, b = cut
    length = math.dist(a, b)
    n = 2 * math.ceil(length * 2)  # <= 0.25 px increments, always include the middle
    step = length / n
    values = [sample(*_point(a, b, i / n)) for i in range(n + 1)]
    margin = n // 6
    ends = (values[:margin + 1], values[-margin - 1:])
    left, right = map(median, ends)
    spread = max(max(v) - min(v) for v in ends)
    result = dict(status='unresolved', background=[round(left, 2), round(right, 2)],
                  spread=round(spread, 2), width_px=None, width_ref_px=None, contrast=None)

    def uncertain(why):
        return dict(result, reason=why)

    if spread > 12 + 1.e-7:
        return uncertain('两端底色未稳定，缩短窗口、避开邻线或换清晰原图')
    # Use the weaker side for visibility. A monotone color step has no such peak.
    center = n // 2
    interior = range(center - n // 8, center + n // 8 + 1)
    def score(i):
        y = values[i]
        return max(min(left, right) - y, y - max(left, right))
    peak = max(interior, key=lambda i: (score(i), -abs(i - center)))
    contrast = max(0., score(peak))
    result['contrast'] = round(contrast, 3)
    if contrast < 4 - 1.e-7:
        if spread >= 4:
            return uncertain('底色波动超过无线判别范围，重新选站')
        if max(map(score, range(margin, n - margin + 1))) >= 12 - 1.e-7:
            return uncertain('线峰偏离法向中点，重新定位')
        return dict(result, status='none', reason='未见同时区别于两侧的线峰')
    if contrast < max(12., 2 * spread) - 1.e-7:
        return uncertain('较弱一侧对比过低或接近底色波动')
    core = values[peak]
    sign = 1 if core > max(left, right) else -1
    result.update(core=round(core, 2), sides=[round(abs(core - v), 2) for v in (left, right)])
    lo = _edge(values, peak, -1, left, sign)
    hi = _edge(values, peak, 1, right, sign)
    if not lo or not hi:
        return uncertain('缺独立的双侧半高交点，检查双线、遮挡和取样窗')
    widths = {f: (hi[f] - lo[f]) * step for f in lo}
    width = widths[.5]
    error = max(.5, widths[.4] - width, width - widths[.6])
    points = [_point(a, b, edge[.5] / n) for edge in (lo, hi)]
    result.update(width_px=round(width, 4), width_ref_px=round(width * scale, 4),
                  error_px=round(error, 4), error_ref_px=round(error * scale, 4),
                  half_xy=[[round(x, 3), round(y, 3)] for x, y in points])
    if width < 1.25:
        return uncertain('线宽接近单像素，需提高实际成像分辨率')
    if abs((lo[.5] + hi[.5]) / 2 - center) * step > max(1., width / 3):
        return uncertain('线峰偏离法向中点，重新定位')
    if width > .48 * length:
        return uncertain('线带占窗过宽，需留足双侧底色')
    if any(abs(edge[.8] - edge[.2]) * step > max(1.75, width * .5) for edge in (lo, hi)):
        return uncertain('边缘过缓，不能把大面积渐暗当描线')
    direction = [(y - x) / length for x, y in zip(a, b)]
    angles = [_normal_angle(sample, pt, direction, size) for pt in points]
    if any(v is None or v > 30 for v in angles):
        return uncertain('无法确认近法向，两端避开画幅边、转角和切向')
    result.update(status='light' if sign > 0 else 'dark',
                  angle_deg=[round(v, 2) for v in angles])
    return result



def locate(im, point, *, width=12., radius=2., kind='dark', direction=None, limit=4):
    """Find *candidate* normal cuts near a named landmark, in native pixels.

    No smoothing or super-resolution. Scanning is local to avoid selecting
    unrelated lines. Never substitute the strongest stroke for a missing one.
    """
    _need(kind in ('dark','light','none') and im.mode=='RGB', '传 RGB 图及 dark/light/none')
    _need(10 <= width <= 256 and 0 <= radius <= 8 and 1 <= limit <= 16, '短窗长 10–256，半径 0–8')
    _need(len(point)==2 and all(math.isfinite(i) and 0 <= i < n for i,n in zip(point,im.size)), '请给图内中心点')
    sample = _luma(im)
    x,y=point
    angles = range(0,180,15) if direction is None else [direction+d for d in (0,-10,10)]
    # Test the centre first. Do not search away a contrast loss on a new version.
    hits=[]
    for angle in angles:
        dx,dy=math.cos(math.radians(angle)),math.sin(math.radians(angle))
        for j in sorted(range(-int(2*radius), int(2*radius)+1), key=abs):
            line=[[round(x+dx*(j+t*width)*.5,7),round(y+dy*(j+t*width)*.5,7)] for t in (-1,1)]
            if any(not 0 <= v <= n-1 for xy in line for v,n in zip(xy,im.size)):
                continue
            result = _scan(sample, im.size, line, 1.)
            if result['status']==kind:
                hits.append(dict(cut=line, angle=angle, shift=j*.5, **result))
                break
    hits.sort(key=lambda r:(abs(r['shift']),r.get('spread',0),-r.get('contrast',0)))
    return hits[:limit]


def _frame(spec, data, phase, read):
    image = _path(data, phase)
    im = read(image)
    _need(im.mode == 'RGB', phase + ' 需为合成到展示底色的 RGB 图')
    prefix = '' if phase == 'source' else phase + '_'
    axis, witness = data.get(prefix + 'axis'), data.get(prefix + 'witness')
    comparison.check_axis(axis, im.size)
    _need(math.dist(*axis) >= 12., phase + ' 的 AB 标尺过短')
    comparison.check_witness(witness, axis, im.size, phase)
    _need(all(x <= im.width - 1 and y <= im.height - 1 for x, y in [*axis, witness]),
          phase + ' 标尺和校验点应在图内')
    matrix = comparison.transform(axis, spec['axis'])
    scale = math.dist(*spec['axis']) / math.dist(*axis)
    drift = math.dist(comparison.register(matrix, [witness])[0], spec['witness'])
    _need(drift <= 2., f'{phase} 第三点偏离 {drift:.2f} 参考像素，先核对视角和标尺')
    frame = dict(image=image, scale_to_ref=round(scale, 6), witness_px=round(drift, 3))
    sample = _luma(im)
    method = dict(axis=axis, witness=witness, uncertainty_px=1.)
    seen = []
    rows = {}
    for region in REGIONS:
        entry = spec['regions'][region]
        if entry['kind'] == 'absent':
            continue
        name = f'{region} {phase}'
        record = data['regions'][region]
        _need(isinstance(record, dict), name + ' 缺复测')
        cuts = record.get('cuts' if phase == 'source' else phase)
        _need(isinstance(cuts, list) and 2 <= len(cuts) <= 12, name + ' 需 2 至 12 条短法向')
        _need(len(cuts) == len(entry['cuts']), name + ' 逐站复测，不可减站')
        rows[region] = []
        for i, (cut, original) in enumerate(zip(cuts, entry['cuts']), 1):
            mark = f'{name} #{i}'
            evidence_points(cut, im.size, mark, False)
            _need(len(cut) == 2 and 10-1.e-6 <= math.dist(*cut) <= 256+1.e-6 and
                  all(x <= im.width - 1 and y <= im.height - 1 for x, y in cut),
                  mark + ' 用图内两点标 10 至 256 px 的法向')
            comparison.check_frame(mark, method, dict(path=cut, kind='curve'), phase)
            mid = _point(*cut, .5)
            _need(all(math.dist(mid, other) >= 3 for other in seen), mark + ' 测站重复或过近')
            seen.append(mid)
            aligned = comparison.register(matrix, cut)
            offset = math.dist(_point(*aligned, .5), _point(*original, .5))
            _need(offset <= max(2., min(8., math.dist(*original) * .15)),
                  mark + ' 偏离原测站，核对顺序和同名位置')
            span = math.dist(*aligned) / math.dist(*original)
            _need(.5 <= span <= 2., mark + ' 取样窗长度不可相差超过一倍')
            row = _scan(sample, im.size, cut, scale)
            # Even a flat sample must cross the same boundary. A tangent lying
            # entirely in an added stripe would otherwise look like no ink.
            dx, dy = (b - a for a, b in zip(*aligned))
            u, v = (b - a for a, b in zip(*original))
            angle = math.degrees(math.atan2(abs(dx * v - dy * u), abs(dx * u + dy * v)))
            if angle > 30 and row['status'] != 'unresolved':
                row.update(status='unresolved', reason='法向相对参考转动超过 30°，确认同一边界')
            row['direction_change_deg'] = round(angle, 2)
            row['offset_ref_px'] = round(offset, 3)
            rows[region].append(row)
    return frame, rows


def survey(spec, read):
    """Reject an unmeasurable reference before committing a construction plan."""
    _need(isinstance(spec, dict), '整角需声明描线方案')
    if spec.get('style') == 'none':
        _text(spec, 'reason')
        blank = template()
        _need(all(v == blank.get(k) for k, v in spec.items() if k not in ('style', 'reason')),
              '无描线声明不可混入有线方案')
        return dict(style='none', reason=spec['reason'], blockers=[])
    _need(spec.get('style') == 'ink', 'style 选择 ink 或明确说明全题无描线 none')
    _text(spec, 'native_method export_method scale')
    regions = spec.get('regions')
    _need(isinstance(regions, dict) and set(regions) == set(REGIONS), '逐区填全 ' + ', '.join(REGIONS))
    summary = {}
    for k in REGIONS:
        item = regions[k]
        _text(item, 'where')
        kind = item.get('kind')
        _need(kind in ('dark', 'light', 'none', 'absent'), k + ' 选 dark、light、none 或 absent')
        if kind == 'absent':
            _need(item.get('cuts', []) == [], k + ' 缺席处不填测线')
        summary[k] = dict(kind=kind, where=item['where'])
    _need(any(v['kind'] in ('dark', 'light') for v in summary.values()), '有线方案至少实测一个有线区域')
    frame, rows = _frame(spec, spec, 'source', read)
    for k, traces in rows.items():
        for i, row in enumerate(traces, 1):
            _need(row['status'] == summary[k]['kind'],
                  f"{k} source #{i} 参考与声明不符，{row.get('reason', row['status'])}")
        summary[k]['source'] = traces
    return dict(style='ink', frames=dict(source=frame), regions=summary, blockers=[])


def _ratios(previous, current, label, blockers):
    width = current['width_ref_px'] / previous['width_ref_px']
    contrast = current['contrast'] / previous['contrast']
    if width < MIN_WIDTH_RATIO:
        lost = previous['width_ref_px'] - current['width_ref_px']
        uncertain = lost <= previous['error_ref_px'] + current['error_ref_px']
        cause = '接近误差，需更高清的同名测站' if uncertain else '严重缩水'
        blockers.append(f'{label} 可见线宽只剩 {width:.1%}，{cause}')
    if contrast < MIN_CONTRAST_RATIO:
        blockers.append(f'{label} 较弱一侧的线对比度只剩 {contrast:.1%}')
    return dict(width_ratio=round(width, 4), contrast_ratio=round(contrast, 4))


def compare(spec, recheck, read):
    """Return actionable blockers for bad pixels. Malformed evidence raises ValueError."""
    report = survey(spec, read)
    if report['style'] == 'none':
        _need(recheck == dict(style='none'), '无描线复测与建前声明不一致')
        return report
    _text(recheck, 'native_note export_note')
    names = [spec['source']] + [_path(recheck, phase) for phase in PHASES]
    _need(len({p.casefold() for p in names}) == 3, '参考、原生和重开 GLB 需分别取图')
    _need(isinstance(recheck.get('regions'), dict) and
          set(recheck['regions']) == set(remeasure(spec)['regions']), '复测区域必须与参考一致')
    blockers = report['blockers']
    for phase in PHASES:
        frame, rows = _frame(spec, recheck, phase, read)
        report['frames'][phase] = frame
        for k, traces in rows.items():
            region = report['regions'][k]
            region[phase] = traces
            for i, row in enumerate(traces):
                label = f'{k} {phase} #{i+1}'
                if row['status'] != region['kind']:
                    detail = row.get('reason', '明暗方向或有无线条与参考不同')
                    blockers.append(f'{label} 应为 {region["kind"]}，实测 {row["status"]}，{detail}')
                elif row['status'] != 'none':
                    row['vs_source'] = _ratios(region['source'][i], row, label + '/source', blockers)
                    if phase == 'export' and region['after'][i]['status'] == row['status']:
                        row['vs_after'] = _ratios(region['after'][i], row, label + '/after', blockers)
    return report
