"""Synthetic CLI fixtures only. Use a fresh, non-existent work path under a test tempdir.

Call stages separately. The caller runs prepare, inspect-model, measure, check and
finish. No character, Blender scene, human observations or artistic sign-off.
"""
import io
import json
import struct
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageDraw

import cw
from dev.assignments import TASKS, routes


PARTS = ('whole', 'face', 'body')
LEAD, MAKER, REVIEWER = 'test-lead', 'test-maker', 'test-reviewer'
OWNERS = dict(whole=LEAD, face=MAKER, body=MAKER)
SCOPE = '只测 whole、face、body 三项，其余专项全部排除。'
BRIEF = '合成流程单元测试，只使用测试标线和文件头。' + SCOPE
REF = 'inputs/ref-0.png'
AXIS = [[20, 8], [120, 8]]
STATIONS = ['top', 'a', 'upper', 'b', 'middle', 'c', 'lower', 'd', 'end']
CODES = [code for k in PARTS for code, _ in routes(TASKS[k])]


def run(w, *args):
    """Run the actual parser and command. Propagate errors, including exit 3."""
    argv = ['cw.py', *map(str, args), '--work', str(w), '--json']
    with patch.object(sys, 'argv', argv), redirect_stdout(io.StringIO()) as out:
        cw.main()
    text = out.getvalue().strip()
    return json.loads(text) if text.startswith('{') else text


def _fixture(w):
    w = Path(w)
    if cw.read(w / 'brief.json')['brief'] != BRIEF:
        raise ValueError('Only use synthetic fixtures created by flow_seed.start')
    return w


def _line(code, shift):
    i = CODES.index(code)
    x = 20 + 24 * i
    sign = 1 if i % 2 else -1
    offsets = (0, 1, 2, 3, 4 + i % 3 + shift, 4, 3, 2, 1)
    if code=='face.corner':
        return [(x-10+j*2.5,85-dy) for j,dy in enumerate(offsets)]
    return [(x + sign * dx, 20 + 15 * j) for j, dx in enumerate(offsets)]


def plain(code,path):
    s=1 if '.left' in code else -1
    return dict(kind='plain',entry='free',exit='free',
                probes=[[j,[x+2*s,y],[x,y],[x-2*s,y]]
                        for j,(x,y) in enumerate(path,1) if j in (1,len(path))])


def _widths():
    return dict(height=180, **{
        zone: [[y + j, 20, right] for j in range(3)]
        for zone, y, right in [('shoulder', 152, 170), ('waist', 170, 120), ('lower', 188, 150)]
    })


def _board(shift):
    im = Image.new('RGB', (24 * len(CODES) + 20, 204), 'white')
    pen = ImageDraw.Draw(im)
    pen.line(AXIS, fill='black')
    pen.line([(6, 10), (6, 190)], fill='black')
    for code in CODES:
        pen.line(_line(code, shift), fill='#1b557a', width=2)
    bands = _widths()
    for zone in ('shoulder', 'waist', 'lower'):
        for y, left, right in bands[zone]:
            pen.line([(left, y), (right, y)], fill='#446655')
    return im


def start(w):
    """Create a scoped plan, assign two makers and fill the three survey packets."""
    w = Path(w)
    w.parent.mkdir(parents=True, exist_ok=True)
    ref = _board(0)
    with TemporaryDirectory(dir=w.parent) as tmp:
        src = Path(tmp) / 'test-lines.png'
        ref.save(src)
        run(w, 'start', '--brief', BRIEF, '--ref', src, '--rights', '自绘标线，仅作测试')
    run(w, 'team', '--lead', LEAD, '--reviewer', REVIEWER)
    obs = w / 'observations'
    (obs / 'first.md').write_text('合成图从上往下有五行采样站，左右交替转折。', encoding='utf8')
    (obs / 'second.md').write_text('合成图下方三条色带各占三行，左边与纵尺分开。', encoding='utf8')
    run(w, 'plan')
    plan = cw.read(w / 'plan.json')
    for k, item in plan['scope'].items():
        if k not in PARTS:
            plan['scope'][k] = dict(exclude=k + ' 超出测试范围', brief_constraint=SCOPE)
            continue
        item.update(basis='observed', source=REF, ref=REF, feature=k + ' 五站线',
                    construction=k + ' 调整第三站横坐标', protect='两端位置',
                    challenge='反向偏移时检查端点', rollback='两端任一移动即撤回')
    cw.dump(w / 'plan.json', plan)
    for k in PARTS:
        run(w, 'claim', k, '--by', OWNERS[k])
        path = obs / (k + '.json')
        p = cw.read(path)
        p.update(scale='上方横尺 100 px，笔宽 2 px，取中心误差 1 px',
                 view='合成正投影', detail=f'evidence/{k}-crop.png')
        method = p['method']
        if k == 'whole':
            method['focus'] = 'body.ratio'
            p['linework']=dict(style='none',reason='此图仅测试定位，不设计成片墨线')
            p['coverage']['frame']=[0,0,*ref.size]
            p.update(widths=_widths(), alignment='同尺色带两端各容许 1 px',
                     width_source=REF, tolerance_percent=2)
        method.update(application=k + ' 用横尺注册后测第三站偏移',
                      axis=AXIS, axis_names=['left ruler','right ruler'], witness=[6,190],
                      witness_name='lower mark', landmarks=STATIONS, uncertainty_px=1)
        x = _line(method['focus'], 0)[0][0]
        ref.crop((x - 18, 12, x + 18, 150)).save(w / p['detail'])
        for code, item in p['focus'].items():
            item.update(source=REF, feature=code + ' 五站转折', control=code + ' 中点位移',
                        path=_line(code, 0),landmarks=STATIONS)
            if code=='look.stroke':
                item['absent']='合成标尺不代替人物描线'
            if code in ('face.teeth','face.lowerlip','face.ink'):
                item['absent']='合成标尺无独立牙弓、唇面或鼻口笔触'
            if 'arc' in item:
                item['arc'].update(basis='observed', layer='ink', turn=[2, 3],
                                   volume='平面测试笔迹，无体积推断', axis=AXIS,
                                   landmarks=STATIONS, uncertainty_px=1)
            if 'edge' in item:
                item['edge']=plain(code,item['path'])
            if 'profile' in item:
                item['profile'].update(facing='left' if CODES.index(code)%2 else 'right',extent='full',
                                       upper='start mark',lower='end mark',support='flat ink')
        from dev.coverage import classify
        pending=list(classify(k,p)['missing'])
        check=p['coverage']
        if pending:
            check['limits']=[dict(ids=pending,state='absent',why='测试标尺无人物其他结构')]
        check['use']='比较缩小标尺的间隔'
        for station,kind in enumerate(('region','joint','detail'),1):
            check[kind]=dict(focus=method['focus'],station=station,look=kind+' 上侧标线',
                             near=dict(focus=method['focus'],station=5))
        cw.dump(path, p)


def survey(w):
    w = _fixture(w)
    for k in PARTS:
        run(w, 'submit-survey', k, '--by', OWNERS[k])


def make_model(w):
    """A single triangle and a deliberately invalid, header-only Blender test double."""
    out = _fixture(w) / 'staging'
    vertices = struct.pack('<9f', 0, 0, 0, 1, 0, 0, 0, 1, 0)
    scene = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0])],
                 nodes=[dict(mesh=0, name='test-triangle')],
                 meshes=[dict(primitives=[dict(attributes=dict(POSITION=0))])],
                 buffers=[dict(byteLength=len(vertices))],
                 bufferViews=[dict(buffer=0, byteLength=len(vertices))],
                 accessors=[dict(bufferView=0, componentType=5126, count=3,
                                 type='VEC3', min=[0, 0, 0], max=[1, 1, 0])])
    data = json.dumps(scene, separators=(',', ':')).encode()
    data += b' ' * (-len(data) % 4)
    chunks = (struct.pack('<I4s', len(data), b'JSON') + data +
              struct.pack('<I4s', len(vertices), b'BIN\x00') + vertices)
    with (out / 'character.glb').open('xb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, 12 + len(chunks)) + chunks)
    with (out / 'character.blend').open('xb') as f:
        f.write(b'BLENDER TEST ONLY - INVALID SCENE'.ljust(4097, b'\0'))


def look(w,submit=True):
    """Exercise the two-step visual pass with synthetic ruler images."""
    from dev import first_look
    w=_fixture(w)
    ids=cw.read(w/'evidence/model.json')['digests']
    name=first_look.paths(ids)[0]
    doc=cw.read(w/name)
    for k,row in doc['items'].items():
        x=_line(row['focus'],0)[0][0]
        box=[0,0,*_board(0).size] if k=='whole' else [x-18,12,x+18,150]
        row['reference']['box']=box
        row.update(current=dict(file='evidence/after.png',box=box),
                   counter=dict(file='evidence/other.png',box=box),state='match',decision='retain',
                   lost=k+' 两端均可辨',added=k+' 中段没有重复线',
                   shape=k+' 第五站略有偏移',other=k+' 反向偏移仍见两端')
    cw.dump(w/name,doc)
    if submit:
        run(w,'review-look','--by',REVIEWER)
        run(w,'review-look','--by',REVIEWER,'--verdict','adopt','--finding','测试折线均能追到两端')
    return w/name


def review_data(w,first=True):
    """Write evidence, optionally sign the visual pass, leave part decisions open."""
    w = _fixture(w)
    review = cw.read(w / 'review.json')
    for name, shift in [('before', 4), ('after', 1), ('other', -3)]:
        _board(shift).save(w / 'evidence' / (name + '.png'))
    for k in PARTS:
        p = cw.read(w / 'observations' / (k + '.json'))
        r = review['items'][k]
        r['revisit']={key:key+' 合成标线可复测' for key in r['revisit']}
        r.update(before='evidence/before.png', after='evidence/after.png',
                 other_view='evidence/other.png', decision='adopt',
                 response=k + ' 第三站偏移从 4 px 减至 1 px', protection='两端保持原位',
                 challenge_result='反向偏移时两端仍在原位', rollback_result='未触发端点移动',
                 limit='仅测试合成标线，无真实场景')
        if k == 'whole':
            r.update(after_widths=_widths(), width_render=r['after'], width_explanation='三带宽度不变')
            other=_board(1)
            other.putpixel((20,21),(10,78,103))
            other.save(w/'evidence/reopen.png')
            r['display'].update(export='evidence/reopen.png',setup='合成画幅相同',
                assessment='合成测试仅一个像素变化',glb_sha256=cw.digest(w/'staging/character.glb'),
                sites={'skin':dict(at=[20,21],feature='合成标线')})
        for code, answer in r['answers'].items():
            answer.update(proof=r['after'], result=code + ' 第三站残差 1 px')
        samples = r['remeasure']
        tracks = {p['method']['focus']: samples, **samples.get('arcs', {}), **samples.get('features', {})}
        for code, track in tracks.items():
            for phase, shift in [('before', 4), ('after', 1)]:
                track[phase].update(axis=AXIS, witness=[6,190],path=_line(code, shift))
                if 'layer' in track[phase]:
                    track[phase]['layer'] = 'ink'
                if 'edge' in track[phase]:
                    track[phase]['edge']=plain(code,track[phase]['path'])
    cw.dump(w / 'review.json', review)
    if first:
        look(w)
    (w / 'evidence/inspection.md').write_text(
        '合成测试，GLB 仅含一个三角形。原生文件只有模拟字节，未冷开，无人物或美术验收。', encoding='utf8')


def approve(w, k):
    w = _fixture(w)
    run(w, 'map', k, '--compare')
    return run(w, 'review-part', k, '--by', REVIEWER,
               '--finding', k + ' 合成标线中点回到 1 px 内，反向偏移时端点不变。')
