"""Shared prerequisites, always re-evaluated from the files on disk."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

import cw as c
from . import guided as g, findings, paired_eyes

FORM = ('face','body')
VIEWS = ('front','near','turn','side')
OPPOSITE = tuple(name+'-opposite' for name in VIEWS[1:])


def requested(spec):
    return VIEWS+OPPOSITE if spec.get('opposite') else VIEWS


QUESTIONS = {
    'face': ('从额颞沿外眶下至两侧下颌和颏尖，转向区与参考是什么关系？',
             '眼下到耳前有无台阶、短凸、反向折线？',
             '远侧颊缘与近侧明暗是否连续？横截最宽点如何移动？',
             '鼻前、口周、颏底至颌下如何回转？'),
    'body': ('肩、胸侧、肋腹收束和髋展如何连续？',
             '胸前在哪一段转入胸侧和腋前？',
             '胸下支承怎样接入肋弓和腰侧？截面有无突变？',
             '胸前、腹前、腰背和骨盆的深浅是否符合设计？')
}


def return_record(k,stamp):
    return 'survey-review/returns/'+k+'-'+stamp+'.json'


def not_returned(w,k,stamp):
    name=return_record(k,stamp)
    if g.local(w,name).exists():
        reason=g.load(w,name)['finding']
        raise ValueError(k+' 此版测绘已退回。请制作者按意见修订再提交。'+reason)


def sign_survey(w,a):
    c.require(not (w/'review.json').exists(),'已冻结首造，不能在下游改写首读。')
    k=g.key(a.query)
    c.require(a.by==g.crew(w)['reviewer'],'请由复核人检查本题测绘图')
    digest=g.accepted_survey(w,k,g.scope(w)[k])
    c.require(c.filled(a.finding),'写明独立确认的关键走向、遮挡和第一项构造取舍')
    record=dict(part=k,reviewer=a.by,survey=digest,finding=a.finding,verdict=a.verdict)
    c.require(a.verdict in ('adopt','reject'),'用 --verdict adopt 或 reject 给出判断')
    if a.verdict=='adopt':
        record['omissions']=g.omissions.reviewed(w,k)
    else:
        stamp=g.load(w,'surveys/'+k+'.json')['digest']
        g.save(w,return_record(k,stamp),record)
    g.save(w,'survey-review/'+k+'.json',record,replace=True)
    return record


def surveyed(w,k,item):
    receipt=g.accepted_survey(w,k,item)
    r=g.load(w,'survey-review/'+k+'.json')
    c.require(r['part']==k and r['reviewer']==g.crew(w)['reviewer']
              and r['survey']==receipt and c.filled(r['finding']) and r['verdict']=='adopt'
              and r['omissions']==g.omissions.reviewed(w,k),
              k+' 的建前造型尚未认可或测绘已改变。复查原图，执行 review-survey。')
    return g.signature(r)


def regions(w):
    return [k for k in FORM if k in g.scope(w)]


def forelocks(w):
    """Require native sections only where the view actually identifies forelocks."""
    if 'hair' not in g.scope(w):
        return False
    obs=g.packet(w,'hair')['focus']
    return any(code in obs and 'absent' not in obs[code] for code in g.comparison.fringe.CODES)


def configure(w):
    g.local(w,'staging').mkdir(exist_ok=True)
    setup={k:dict(object='',frame='') for k in regions(w)}
    if 'face' in setup:
        setup['face']['eye_z']=None
        if 'eyes' in g.scope(w):
            setup['face']['eye_pairs']=paired_eyes.selection()
        if forelocks(w):
            setup['face']['fringe']=dict(levels=[],rays=[],parts={})
    if setup and not (w/'forms.json').exists():
        g.save(w,'forms.json',setup)


def inputs(w):
    cfg=g.load(w,'forms.json')
    required=regions(w)
    c.require(required and set(cfg)==set(required),'forms.json 含且只含本题必做形体 '+str(required))
    for k,t in cfg.items():
        g.textfields(t,'object frame',k+' 需要实际主体与解剖坐标对象')
    if 'face' in cfg and 'eyes' in g.scope(w):
        c.require('eye_pairs' in cfg['face'],'forms.json 缺 face.eye_pairs，需填原生双瞳和内外眦的三对顶点。见 EYES.md。')
    if 'face' in cfg and forelocks(w):
        c.require('fringe' in cfg['face'],'forms.json 缺 face.fringe，额发需独立横切。见 PROFILES.md。')
    return dict(model=c.digest(g.evidence(w,'staging/character.blend')),
                config=g.signature(cfg),baseline=g.signature(g.load(w,'review.json')['baseline']))


def run_probe(w,a,out):
    exe=a.blender or os.environ.get('BLENDER') or shutil.which('blender')
    c.require(exe,'用 --blender 指向本机 Blender，或设置 BLENDER')
    command=[exe,'-b','--factory-startup','--disable-autoexec','-t','8',
             str(g.evidence(w,'staging/character.blend')),'--python-exit-code','1',
             '-P',str(Path(__file__).with_name('native_forms.py')),'--',
             str(g.evidence(w,'forms.json')),str(out)]
    result=subprocess.run(command,capture_output=True)
    if result.returncode:
        err=(result.stdout+result.stderr).decode('utf8','replace')
        raise ValueError('原生形体提取失败，未开启复核。\n'+err[-1700:])


def evidence(w,folder,src):
    c.require(folder.startswith('evidence/forms-') and Path(folder).parent==Path('evidence'),
              '灰模证据目录不符')
    report=folder+'/report.json'
    doc=g.load(w,report)
    cfg=g.load(w,'forms.json')
    c.require(doc['model_sha256']==src['model'] and
              doc['config_sha256']==c.digest(g.evidence(w,'forms.json')) and
              set(doc['regions'])==set(cfg),'灰模、对象选择与当前工程不对应')
    files={report:c.digest(g.evidence(w,report))}
    seen=set()
    for k,region in doc['regions'].items():
        if k=='face' and 'fringe' in cfg[k]:
            from . import strand_plates
            strand_plates.checked(region.get('fringe'),cfg[k]['fringe'])
            for i in range(0,len(cfg[k]['fringe']['levels']),3):
                path=folder+f'/fringe-{1+i//3}.png'
                f=g.evidence(w,path)
                c.require(c.valid_image(f) not in seen and g.pic(w,path)[0]>=1600,
                          '额发横截面证据尺寸不足或重复')
                seen.add(c.valid_image(f))
                files[path]=c.digest(f)
        directions=requested(cfg[k])
        views={k+'-'+v+'.png' for v in directions}
        c.require(set(region['yaw_deg'])==set(directions) and
                  all(a['view'] in directions for a in region['alerts']),k+' 灰模视角和切面指向不一致')
        c.require(region['selection']==cfg[k] and set(region['views'])==views
                  and len(region['views'])==len(views) and region['triangles']>0
                  and len(region['sections'])==95 and isinstance(region['alerts'],list),
                  k+' 缺原生视图、截面或对象选择错误')
        c.require(sum(bool(row['segments']) for row in region['sections'])>=48,
                  k+' 截面大量断开，请核实主体选择和坐标')
        for name in views:
            rel=folder+'/'+name
            path=g.evidence(w,rel)
            c.require(g.pic(w,rel)==(region['size_px'],)*2 and region['size_px']>=600,
                      k+' 灰模尺寸不符')
            stamp=c.valid_image(path)
            c.require(stamp not in seen and c.digest(path)==region['view_sha256'][name],
                      k+' 灰模重复或已替换 '+name)
            seen.add(stamp)
            files[rel]=c.digest(path)
    return dict(input=src,folder=folder,files=files)


def inspect_form(w,a):
    c.freeze(w,existing=True)
    src=inputs(w)
    base=g.local(w,'evidence')
    base.mkdir(exist_ok=True)
    out=Path(tempfile.mkdtemp(dir=base,prefix='forms-'))
    run_probe(w,a,out)
    if 'fringe' in g.load(w,'forms.json').get('face',{}):
        from . import strand_plates
        strand_plates.export(w,out)
    c._digest.cache_clear()
    c.freeze(w,existing=True)
    c.require(inputs(w)==src,'提取期间工程或依据发生变化，重新提取')
    record=evidence(w,out.relative_to(w).as_posix(),src)
    for k in regions(w):
        findings.open_sheet(w,k,record,findings.hotspots(w,k,record))
    g.save(w,'evidence/forms.json',record,replace=True)
    return dict(folder=record['folder'],parts=regions(w),next=next_form(w))


def read_form(w):
    rec=g.load(w,'evidence/forms.json')
    src=inputs(w)
    c.require(rec['input']==src and rec==evidence(w,rec['folder'],src),
              '工程、截面或灰模已变，重新 inspect-form')
    return rec


def form_digest(w,k,rec):
    return g.signature([rec,k,g.issue_list(w,k),g.crew(w)])


def eye_report(w,k,report):
    if k!='face' or 'eyes' not in g.scope(w):
        return None
    settings=g.packet(w,'eyes')['focus']['eye.axis']['alignment']
    return paired_eyes.native(report.get('eye_pairs'),report,settings)


def form_notes(w,k,rec):
    r=g.load(w,rec['folder']+'/report.json')['regions'][k]
    alerts=sorted(r['alerts'],key=lambda a:abs(a.get('turn_deg',0)),reverse=True)
    events=findings.hotspots(w,k,rec)
    directions=requested(r['selection'])
    questions=dict(zip(VIEWS,QUESTIONS[k]))
    for view in directions[len(VIEWS):]:
        questions[view]='反向观察，对照另一侧的差异。'+questions[view.split('-')[0]]
    flags=' '.join('--'+v for v in directions)
    fringe={}
    if k=='face' and r.get('fringe'):
        fringe=dict(pages=[f'{rec["folder"]}/fringe-{1+i//3}.png'
                           for i in range(0,len(r['fringe']['rows']),3)],
                    review='先读横截面。用 --fringe 写明束厚、层间空隙、离额距离和斜面遮挡的关系。若为开片，说明厚度未知。')
    return dict(fringe=fringe,eye_levels=eye_report(w,k,r),findings=findings.name(k,rec,events) if events else None,
                views={v:rec['folder']+'/'+k+'-'+v+'.png' for v in directions},
                questions=questions,
                report=rec['folder']+'/report.json',alerts=len(alerts),
                example_alerts=alerts[:2],
                instruction='先亲看原图和全部灰模，填写 findings 所列的每个截面异常。用 '+flags+' 各说明一项可见判断，用 --finding 说明截面位置、原因与取舍。--verdict reject 退回，adopt 认可。')


def validate_notes(w,k,r,rec):
    c.require(r['part']==k and r['reviewer']==g.crew(w)['reviewer']
              and r['input']==form_digest(w,k,rec),k+' 灰模、审图者或反馈已变，请重新审图')
    directions=requested(g.load(w,'forms.json')[k])
    g.textfields(r['views'],' '.join(directions),k+' 灰模')
    c.require(set(r['views'])==set(directions) and
              len({r['views'][v].strip() for v in directions})==len(directions) and c.filled(r['finding']),
              k+' 要有各个实际视角各自的判断和截面结论')
    c.require(r['verdict'] in ('adopt','reject'),'选择 --verdict adopt 或 reject')
    if k=='face' and r['verdict']=='adopt':
        raw=g.load(w,rec['folder']+'/report.json')['regions'][k]
        if raw.get('fringe'):
            c.require(c.filled(r.get('fringe')) and r['fringe'].strip() not in
                      {v.strip() for v in [*r['views'].values(),r['finding']]},
                      '额发截面需要独立判断。用 --fringe 说明占厚、束间和离额空间，复看侧面露肤。')
        levels=eye_report(w,k,raw)
        if levels:
            paired_eyes.checked(levels,'原生头坐标')


def review_form(w,a):
    c.freeze(w,existing=True)
    k=g.key(a.query)
    c.require(k in regions(w),'仅复核本题已有的 face 或 body')
    rec=read_form(w)
    directions=requested(g.load(w,'forms.json')[k])
    receipt=dict(part=k,reviewer=a.by,input=form_digest(w,k,rec),verdict=a.verdict,
                 finding=a.finding,views={v:getattr(a,v.replace('-','_')) for v in directions})
    if k=='face' and getattr(a,'fringe',None):
        receipt['fringe']=a.fringe
    validate_notes(w,k,receipt,rec)
    if receipt['verdict']=='adopt':
        receipt['findings']=findings.verified(w,k,rec,findings.hotspots(w,k,rec))
    g.save(w,'forms-review/'+k+'.json',receipt,replace=True)
    return dict(part=k,verdict=a.verdict)


def approved(w,k,rec):
    r=g.load(w,'forms-review/'+k+'.json')
    validate_notes(w,k,r,rec)
    c.require(r['verdict']=='adopt',k+' 灰模未采用。'+r['finding'])
    c.require(r['findings']==findings.verified(w,k,rec,findings.hotspots(w,k,rec)),k+' 形体疑点复核记录已更改')
    return g.signature(r)


def approved_forms(w):
    required=regions(w)
    if not required:
        return {}
    rec=read_form(w)
    return {k:approved(w,k,rec) for k in required}


def next_form(w):
    if not regions(w):
        return None
    try:
        rec=read_form(w)
    except g.ERRORS as e:
        return dict(action='inspect-form',why='填 forms.json 后，从原生场景提取四向灰模与截面。'+str(e))
    for k in regions(w):
        try:
            approved(w,k,rec)
        except g.ERRORS as e:
            reason=str(e) if (w/'forms-review'/f'{k}.json').exists() else '复核原图、逐方向灰模和对应横切，记录判断。'
            return dict(action='review-form',part=k,why=reason,inspection=form_notes(w,k,rec))
    return None


def level(k):
    if k in FORM:
        return 0
    if k=='whole':
        return 3
    return 2 if k in ('skin','expression','motion') else 1


def batches(topics):
    for stage in range(4):
        batch=[k for k in topics if level(k)==stage]
        if batch:
            yield batch


def prior(w,k,ctx):
    """Revalidate earlier stages and the resolutions they depend on before writing."""
    items=g.load(w,'review.json')['items']
    by=g.crew(w)['reviewer']
    decisions={}
    for batch in batches(g.scope(w)):
        if k in batch:
            return
        for part in batch:
            decisions[part]=g.reviewed(w,part,items[part],ctx,by)
        pending,_=g.flags(w,decisions)
        c.require(not any(f['topic'] in decisions for f in pending),'前一关仍有未解决反馈')
    raise ValueError('当前工件没有这一项 '+k)


def chain(w,k):
    return {p:g.signature(g.load(w,'reviews/'+p+'.json')) for p in g.scope(w) if level(p)<level(k)}
