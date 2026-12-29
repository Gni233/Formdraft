"""Guided authoring with per-part ownership, evidence and independent decisions."""
import hashlib
import json
import math
import re
import shutil
import struct
from . import atlas, comparison, plates, stages, release, session_plates as session, findings as exceptions
from . import paired_eyes, cheek_trace, lid_profile, linework, locks, coverage, origins, display_match
from . import first_look, omissions
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image=None
import cw as c
from .assignments import tasks, cards, routes, is_arc
from .observations import (Scene, profile, evidence_points, hand_example,
                           width_example, compare_widths)

GUIDED = ['team','add-source','claim','submit-survey','inspect-model','review-part',
          'finish','next','status','flag','resolve','map','measure','review-survey','inspect-form',
          'review-form','show-maps','record-show','deliver','verify-seal','verify-package','sample-line',
          'sample-curve','sample-display','sample-space','coverage','review-look']
PROTOCOL = 6
RULE = '建前与复测的合格图版必须全部直接展示在用户会话。无章一律在制。只有 deliver 当次退出 0 且 can_deliver=true，才可把 attachments 中的完成章原图和同编号包一起发给用户。'


def signature(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
                                    allow_nan=False).encode()).hexdigest()


def local(w, name):
    p=w/name
    c.require(not p.is_symlink() and p.resolve().is_relative_to(w),'拒绝外部路径 '+name)
    return p


def save(w,name,data,replace=False):
    p=local(w,name)
    c.require(replace or not p.exists(),name+' 已存在，保留旧文件')
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w' if replace else 'x',encoding='utf8') as f:
        json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write('\n')


def evidence(w,name):
    c.require(isinstance(name,str) and name.strip(),'缺文件路径')
    return c.safe(w,name)


def load(w,name):
    return c.read(evidence(w,name))


def pic(w,name):
    c.require(Image is not None,'制作需 Pillow，请先在项目环境按 requirements.txt 安装')
    p=evidence(w,name)
    c.valid_image(p)
    with Image.open(p) as im:
        return im.size


def textfields(data, keys, context):
    c.require(isinstance(data,dict),context+' 应为对象')
    for k in keys.split():
        c.require(c.filled(data.get(k)),context+' 缺 '+k)


def key(s):
    c.require(isinstance(s,str) and re.fullmatch(r'[a-z][a-z0-9_-]{0,47}',s),'专项 ID 请用小写英文、数字或连字符')
    return s


def team(w,a):
    c.require(c.filled(a.lead),'用 --lead 标明负责人')
    single = bool(a.solo_reason)
    if single:
        c.require(c.filled(a.solo_reason) and not a.reviewer,'单席需记明实际限制，不能冒称已调度团队')
    else:
        c.require(c.filled(a.reviewer) and a.lead!=a.reviewer,'安排独立审图者 --reviewer，确实不可用时填 --solo-reason')
    save(w,'team.json',dict(lead=a.lead,reviewer=a.reviewer or a.lead,solo_reason=a.solo_reason))


def crew(w):
    t=load(w,'team.json')
    textfields(t,'lead reviewer','team.json')
    c.require((t['lead']==t['reviewer'] and c.filled(t.get('solo_reason'))) or
              (t['lead']!=t['reviewer'] and not t.get('solo_reason')),'团队与单席声明冲突')
    return t


def sources(w):
    b=c.read(c.safe(w,'brief.json'))
    inputs=dict(b['references'])
    for name,h in inputs.items():
        c.require(c.digest(evidence(w,name))==h,'原始参考已变化 '+name)
    extra=load(w,'sources.json') if (w/'sources.json').exists() else []
    for item in extra:
        textfields(item,'origin rights role file hash','补充参考')
        name=item['file']
        c.require(name not in inputs and c.digest(evidence(w,name))==item['hash'],'补充来源摘要冲突')
        if item['role']=='generated':
            c.require(all(x in inputs for x in item['conditioned_on']),'生成条件图未先登记')
            c.require(item['conditioned_on'] or c.filled(item.get('text_only_reason')),'记录仅用文字的原因')
            textfields(item,'difference','生成图偏差')
        inputs[name]=item['hash']
    return inputs,extra


def add_source(w,a):
    c.require(not (w/'review.json').exists(),'已冻结，请在独立修订目录纳入新图并重测受影响项')
    inputs,extra=sources(w)
    c.require(len(a.ref)==1,'每次只登记一份 --ref')
    p=Path(a.ref[0]).resolve(strict=True)
    c.valid_image(p)
    with Image.open(p) as im:
        suffix={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}.get(im.format)
    c.require(suffix,'补充图支持 PNG、JPEG、WebP')
    h=c.digest(p)
    name='inputs/source-'+h[:16]+suffix
    entry=dict(file=name,hash=h,role=a.role,origin=a.origin,rights=a.rights,
               conditioned_on=a.conditioned_on,text_only_reason=a.text_only_reason,difference=a.difference)
    textfields(entry,'rights origin role','补充图')
    c.require(h not in inputs.values(),'该图已登记')
    if a.role=='generated':
        c.require(all(x in inputs for x in a.conditioned_on),'列出实际传入的已登记图相对路径')
        c.require(a.conditioned_on or c.filled(a.text_only_reason),'请说明为何没将获准的图传给生成器')
        textfields(entry,'difference','生成图与原身份依据的偏差')
    else:
        c.require(not a.conditioned_on,'只有生成稿登记生成工具的实际输入')
    dest=local(w,name)
    with p.open('rb') as inp, dest.open('xb') as out:
        shutil.copyfileobj(inp,out)
    save(w,'sources.json',extra+[entry],replace=True)
    return name


def readings(w):
    b=c.initial(w)
    a=evidence(w,'observations/first.md')
    z=evidence(w,'observations/second.md')
    texts=[p.read_text(encoding='utf8').strip() for p in (a,z)]
    c.require(all(c.filled(s) for s in texts) and texts[0]!=texts[1],'需要两次不同的整角观察，单人第二遍换方向核对')
    return b,texts


def open_plan(w,a):
    crew(w)
    b,notes=readings(w)
    all_parts=tasks(b['brief']+'\n'+'\n'.join(notes),brief=b['brief'])
    for arg in a.extra:
        k,_,question=arg.partition('=')
        c.require(key(k) not in all_parts and c.filled(question),'额外项目用 --extra id=构造问题')
        all_parts[k]=[('custom.'+k,question)]
    # Give makers instructive counterexamples even in a brand new checkout.
    # Practice outputs are isolated from evidence and cannot be submitted.
    practice=local(w,'practice')
    if Image is not None and not practice.exists():
        from examples import measurements
        measurements.build(practice)
    c.plan(w,tuple(all_parts))
    for k,items in all_parts.items():
        focus={code:dict(question=q,source='',path=[],feature='',control='') for code,q in routes(items)}
        for code,item in focus.items():
            if is_arc(code):
                item['arc']=comparison.arc_template()
                if code==comparison.side_profile.CODE:
                    item['profile']=comparison.side_profile.template()
            else:
                item['landmarks']=[]
            if code=='eye.axis':
                item['alignment']=paired_eyes.policy()
                item['grid']=paired_eyes.grid_template()
                item['landmarks']=['左瞳','右瞳','左内眦','右内眦','左外眦','右外眦']
            if code in (*comparison.facial_marks.EYES,comparison.facial_marks.TEETH):
                item['detail']=comparison.facial_marks.template()
            if comparison.is_lid(code):
                item['lid']=lid_profile.template()
            if code.startswith('head.cheek.'):
                item['edge']=cheek_trace.template()
        packet=dict(view='',scale='',detail='',focus=focus,coverage=coverage.template())
        packet['method']=comparison.first_method(atlas.for_part(k)[0]['id'])
        if k in ('face','body'):
            packet['method']['focus']=next(code for code in focus if is_arc(code))
        if k=='eyes':
            packet['method'].update(focus='eye.axis',landmarks=focus['eye.axis']['landmarks'])
        if k=='hair':
            three=session.three_view(b['brief'])
            packet['locks']=locks.template(three)
            focus[comparison.hair_flow.CODE]['bands']=comparison.hair_flow.template()
            focus['hair.fringe']['fringe']=comparison.fringe.template()
            if three:
                focus['hair.fringe.side']=dict(question='纯侧微测。额发的近眼梢和鬓发各挡多少？沿眉上和近眼高度重测露出宽度。',
                                               source='',path=[],feature='',control='',landmarks=[],
                                               fringe=comparison.fringe.template())
                focus['hair.back']=dict(question='后脑至各层回钩、发尾高差和束间留白怎样衔接？',
                                        source='',path=[],feature='',control='',landmarks=[],kind='curve')
        if k=='whole':
            packet['linework']=linework.template()
            packet['coverage']['frame']=[]
            packet.update(widths=width_example(),width_source='',alignment='',tolerance_percent=None)
            if session.three_view(b['brief']):
                packet['turnaround']=session.template()
        if k=='hands':
            packet['orientation']={side:dict(visible='',radial_side='',palm_direction='',gesture='') for side in ('L','R')}
        save(w,'observations/'+k+'.json',packet)


def scope(w):
    plan=load(w,'plan.json')
    c.require(plan.get('protocol')==PROTOCOL,
              '保留旧原件，在新目录重新 plan。按 PROCESS.md 核对来源并补上每个观察尺度的同图邻点 near。旧签章只对应原版本。')
    b,notes=readings(w)
    c.require(plan['second']==c.digest(w/'observations/second.md'),'复读已改，重新分解任务')
    required=set(tasks(b['brief']+'\n'+'\n'.join(notes),brief=b['brief']))|set(plan['required'])
    c.require(required<=plan['scope'].keys(),'缺专项 '+str(sorted(required-plan['scope'].keys())))
    result={}
    for k,v in plan['scope'].items():
        key(k)
        if 'exclude' in v:
            c.require(k!='whole' and c.filled(v['exclude']) and c.filled(v.get('brief_constraint'))
                      and v['brief_constraint'] in b['brief']
                      and re.search(r'仅|只|不[需要做用含包考]|无需|无须|排除|省略|暂缓|静[态止]|[半头胸]像|'
                                    r'\b(?:only|without|exclude|skip|no|static|portrait|bust)\b',
                                    v['brief_constraint'],re.I),'排除 '+k+' 须引用原委托中明确缩小范围的完整短句')
        else:
            result[k]=v
    return result


def claim(w,a):
    c.require(key(a.query) in scope(w) and c.filled(a.by),'指定专项和 --by')
    t=crew(w)
    if t.get('solo_reason'):
        c.require(a.by==t['lead'],'单席不能代签')
    else:
        c.require(a.by!=t['reviewer'],'独立审图者不可认领制作')
    save(w,'claims/'+a.query+'.json',dict(owner=a.by,part=a.query))


def owner(w,k):
    receipt=load(w,'claims/'+key(k)+'.json')
    textfields(receipt,'owner','认领记录')
    c.require(receipt['part']==k,'认领范围不一致')
    t=crew(w)
    c.require(receipt['owner']==t['lead'] if t.get('solo_reason') else receipt['owner']!=t['reviewer'],
              '制作与独立复核冲突')
    return receipt['owner']


def packet(w,k):
    return load(w,'observations/'+key(k)+'.json')


def line_check(w,code,detail,sources_,files):
    if 'absent' in detail:
        textfields(detail,'absent source','不适用项 '+code)
        c.require(detail['source'] in sources_,code+' 请用具体参考或设计图说明为何不适用')
        c.require(coverage.filled(detail['absent']),code+' 指明附近可见结构和本项无法测量的具体原因')
        if detail['source'] not in files:
            files[detail['source']]=pic(w,detail['source'])
        return
    textfields(detail,'source feature control',code)
    name=detail['source']
    c.require(name in sources_,code+' 请登记该图为输入，标明真实来历')
    if name not in files:
        files[name]=pic(w,name)
    comparison.trace(code,detail,files[name])


def survey(w,k,plan_item,*,preview=False):
    user=owner(w,k)
    c.validate_item(w,k,plan_item,sources(w)[0])
    p=packet(w,k)
    available,extra=sources(w)
    textfields(p,'view scale detail',k)
    detail=p['detail']
    pic(w,detail)
    guide=plan_item['guide']
    guide_sha=None if guide=='auto' else c.digest(evidence(w,guide))
    c.require(c.digest(evidence(w,detail))!=guide_sha,k+' 需要独立的近看证据')
    b,notes=readings(w)
    expected=tasks(b['brief']+'\n'+'\n'.join(notes),brief=b['brief']).get(k,[('custom.'+k,'')])
    focus=p['focus']
    for code,q in routes(expected):
        c.require(code in focus,code+' '+q)
    files={}
    actual=[]
    for code,item in focus.items():
        if code=='eye.axis':
            c.require(item.get('kind','points')=='points','eye.axis 是三对离散点，不能连成眼睑轮廓。')
            c.require('absent' not in item,'eye.axis 需独立正面中性设计，遮挡处用另行登记的设计方案。')
            paired_eyes.validate(item.get('alignment'),load(w,'brief.json')['brief'])
        if is_arc(code):
            c.require('arc' in item and 'absent' not in item,code+' 缺弧。遮挡处断开，全遮时用自绘方案标明假设。')
            arc=item['arc']
            textfields(arc,'volume',code+' 说明横截支撑假设、斜面预期及反证')
            c.require(arc.get('layer') in ('skin','cloth','ink'),code+' 分清 skin、cloth、ink，每段只取一层')
            design=any(x['file']==item['source'] and x['role'] in ('design','generated') for x in extra)
            c.require(arc.get('basis')==('designed' if design else 'observed'),code+' 原图 observed，自绘或生成方案 designed')
            if code.startswith('head.cheek.'):
                c.require(isinstance(item.get('edge'),dict),code+' 缺颊颌内缘取样，见 CHEEKS.md。')
            if comparison.is_lid(code):
                c.require(isinstance(item.get('lid'),dict),code+' 按 LIDS.md 拆开直弯段。')
            if design or (arc.get('turn')==[] and not comparison.is_lid(code)):
                textfields(item,'occlusion',code+' 写明源图未知处或自设原因')
        line_check(w,code,item,available,files)
        if 'absent' not in item:
            actual.append(item)
    c.require(actual,k+' 不可把全部子项写成缺席')
    if k in ('whole','hands'):
        required={'whole':['body.ratio'],'hands':['body.palm','body.thumb','body.fingers']}[k]
        for code in required:
            c.require('absent' not in focus[code],code+' 是本专项必要构造。遮挡须列设计假设，确实不在委托范围时按范围声明。')
    how=p['method']
    textfields(how,'plate focus application',k+' 从示例中选能改变构造的具体方法')
    c.require(how['plate'] in atlas.NOTES and how['focus'] in focus and 'absent' not in focus[how['focus']],
              k+' 方法必须落在本题实际测量的子项，指定图册 ID 和 focus 编号')
    c.require(how['application'].strip() not in {v for row in atlas.NOTES.values() for v in row}
              and how['application']!=focus[how['focus']].get('question'),k+' 请用本题的实际发现说明如何应用该方法')
    for code,one,_ in comparison.profiles(p):
        dimensions=files[focus[code]['source']]
        comparison.calibrate(one,dimensions)
        method=one['method']
        c.require('witness' in method,code+' 需要稳定的独立第三点 witness')
        marks=method.get('axis_names',[])
        c.require(isinstance(marks,list) and len(marks)==2 and all(c.filled(v) for v in marks)
                  and c.filled(method.get('witness_name')) and len(set(marks+[method['witness_name']]))==3,
                  code+' 写明两个稳定锚点 axis_names 与独立校验点 witness_name 的身份')
    session.precision(k,p)
    coverage.survey(k,p,files)
    if k=='face':
        comparison.facial_marks.mouth_pair({code:(focus[code],one['method']['uncertainty_px'])
                                             for code,one,_ in comparison.profiles(p)})
    if k=='hair':
        three=session.three_view(load(w,'brief.json')['brief'])
        locks.survey(p,lambda name:files[name],three)
        comparison.fringe.inventory(p,three)
        crown=comparison.hair_flow.CODE
        if not preview and crown in focus and 'absent' not in focus[crown]:
            from . import crown_scan, transects
            entry=focus[crown]
            u=entry.get('registration',{}).get('uncertainty_px',p['method']['uncertainty_px'])
            bands=comparison.hair_flow.read(entry,entry['path'],u)
            with transects.samples(w) as read:
                crown_scan.reviewed(entry,crown_scan.sweep(read(entry['source']),bands,bands,u))
    paths=[signature([item['source'],item['path']]) for item in actual]
    c.require(len(set(paths))==len(paths),k+' 多个子项使用相同路径，需分别测量')
    if k=='whole':
        session.check_turnaround(w,p,available)
        stroke_report(w,p)
        textfields(p,'alignment width_source',k)
        c.require(p['width_source'] in available,'未登记横宽参考')
        profile(p['widths'],pic(w,p['width_source']))
        coverage.frame(p,pic(w,p['focus']['body.ratio']['source']))
        if 'levels' in p:
            textfields(p,'level_constraint','局部委托')
            textfields(p['levels'],'shoulder waist lower','另选的三个同名标记')
            c.require(p['level_constraint'] in load(w,'brief.json')['brief'] and 'body' not in scope(w),
                      '只有用户限定范围且明确不做全身时，才能改用局部三带')
        tol=p['tolerance_percent']
        c.require(type(tol) in (int,float) and math.isfinite(tol) and 0<=tol<100,
                  '按本题的像素误差和设计要求给出事前偏差容限，并在 alignment 中解释')
    if k=='hands':
        for side in ('L','R'):
            textfields(p['orientation'][side],'visible radial_side palm_direction gesture','解剖侧 '+side)
    return signature([user,k,p,plan_item,c.digest(evidence(w,detail)),guide_sha,
                      {n:available[n] for n in sorted(files)}])


def display_image(w,name):
    path=evidence(w,name)
    pic(w,name)
    with Image.open(path) as im:
        c.require(getattr(im,'n_frames',1)==1 and im.getexif().get(274,1)==1,
                  '描线取样请使用已应用旋转的单帧图。')
        if 'A' in im.getbands() or 'transparency' in im.info:
            c.require(im.convert('RGBA').getchannel('A').getextrema()[0]==255,
                      '描线须先合成到实际展示底色。')
        return im.convert('RGB')


def stroke_report(w,p,r=None):
    spec=p.get('linework')
    trace=p.get('focus',{}).get('look.stroke')
    if trace is not None and isinstance(spec,dict):
        c.require(('absent' in trace)==(spec.get('style')=='none'),
                  'look.stroke 与 linework 必须一致。有线请逐区实测，无线请在两处分别说明依据。')
    available=sources(w)[0]
    def read(name):
        return display_image(w,name)
    if isinstance(spec,dict) and spec.get('style')=='ink':
        c.require(spec['source'] in available,'linework.source 必须为本题已登记的参考或设计稿')
        if r is not None:
            second=r['linework']
            c.require(second.get('after')==r['after'],'描线原生图须是本次交件 whole.after')
            export=evidence(w,second['export'])
            others={c.valid_image(evidence(w,path)) for path in (*available,r['before'],r['after'],r['other_view'])}
            c.require(c.valid_image(export) not in others,'需要独立的重开交换件实拍，不能复用原生或参考图')
            c.require(second.get('glb_sha256')==c.digest(evidence(w,'staging/character.glb')),
                      '在 linework.glb_sha256 填重开交换件的摘要，须与当前 GLB 相同。')
    if r is None:
        return linework.survey(spec,read)
    return linework.compare(spec,r['linework'],read)


def display_report(w,r):
    """Reopen and measure the actual submitted image pairs, even on non-ink work."""
    entry=r.get('display')
    textfields(entry,'setup assessment export glb_sha256','整角 display，见 DISPLAY.md')
    c.require(entry['glb_sha256']==c.digest(evidence(w,'staging/character.glb')),
              'display.glb_sha256 与当前 GLB 不同，重开实测')
    if packet(w,'whole')['linework']['style']=='ink':
        c.require(entry['export']==r['linework']['export'],'描线与材质对照须来自同一重开图')
    required=set(display_match.template(scope(w))['sites'])
    original={c.valid_image(evidence(w,f)) for f in (*sources(w)[0],r['before'])}
    views=[]
    messages=[]
    seen=set()
    for a,b,sites in display_match.pairs(r):
        c.require(isinstance(sites,dict) and not set(sites)&seen,'同名材质站不能在多组里重复申报，追加特写另取名')
        seen.update(sites)
        for path in (a,b):
            with Image.open(evidence(w,path)) as im:
                c.require(im.format=='PNG','显示配对请取实际输出的 PNG')
        fingerprint=c.valid_image(evidence(w,a))
        c.require(fingerprint not in original and c.valid_image(evidence(w,b)) not in original|{fingerprint},
                  '显示配对必须来自不同的原生、重开实拍，不能复用输入、改前或同一图')
        with display_image(w,a) as native,display_image(w,b) as reopened:
            row=display_match.compare(native,reopened,sites)
        views.append(dict(row,native=a,export=b))
        messages.extend(b+' '+s for s in row['blockers'])
    c.require(required<=seen,'display.sites 缺位置 '+', '.join(sorted(required-seen))+'，遮挡时用 other_views')
    return dict(views=views,blockers=messages)


def consistent_edges(w,topics):
    if 'face' not in topics:
        return
    cheeks=packet(w,'face')['focus']
    has_ink=any(v['edge']['kind']=='ink_inner' for k,v in cheeks.items() if k.startswith('head.cheek.'))
    strokes=packet(w,'whole')['linework']
    if has_ink:
        c.require(strokes['style']=='ink' and strokes['regions']['face']['kind'] in ('dark','light'),
                  '已测肤墨内缘，整角不能省略脸的描线。')


def submit(w,a):
    k=key(a.query)
    c.require(not (w/'review.json').exists(),'已首造冻结，变更需另存工作目录')
    c.require(a.by==owner(w,k),'由认领人提交')
    stamp=survey(w,k,scope(w)[k])
    stages.not_returned(w,k,stamp)
    p=packet(w,k)
    board=plates.save_map(w,k,p)
    s=dict(owner=a.by,digest=stamp,board=board,omissions=omissions.prepare(w,k,p,stamp))
    save(w,'surveys/'+k+'.json',s,replace=True)
    return dict(survey=board['file'],review='复核人打开本题图，查取样疏密和遮挡，再决定构造。',
                omissions=omissions.describe(w,k,s))


def accepted_survey(w,k,item):
    s=load(w,'surveys/'+k+'.json')
    c.require(s['owner']==owner(w,k) and s['digest']==survey(w,k,item),k+' 资料变化，需重新提交测绘')
    stages.not_returned(w,k,s['digest'])
    omissions.verify(w,k,s)
    plates.verify(w,s['board'])
    return signature(s)


def baseline(w):
    t=crew(w)
    topics=scope(w)
    receipts={k:stages.surveyed(w,k,item) for k,item in topics.items()}
    consistent_edges(w,topics)
    if not t.get('solo_reason') and len(topics)>1:
        c.require(any(owner(w,k)!=t['lead'] for k in topics),'没有专业席实际认领，请分派或如实声明单席原因')
    inputs,extra=sources(w)
    return dict(team=t,surveys=receipts,source_history=signature([inputs,extra]))


def extended_review(w,k):
    p=packet(w,k)
    out={'revisit':coverage.revisit(),'answers':{code:dict(control=v['control'],result='',proof='') for code,v in p['focus'].items()
                    if 'absent' not in v},'challenge_result':'','rollback_result':'','remeasure':comparison.remeasure(p)}
    if k=='whole':
        out.update(after_widths=width_example(),width_render='',width_explanation='')
        out['display']=display_match.template(scope(w))
        out['linework']=linework.remeasure(p['linework'])
        if p['linework']['style']=='ink':
            out['linework']['glb_sha256']=''
    if k=='hair':
        out['locks']=locks.remeasure(p['locks'])
    if k=='hands':
        out.update(anchors={side:hand_example() for side in ('L','R')},
                   palm_view='',back_view='',curl_view='',orientation_result='')
    return out


def model(w):
    native=evidence(w,'staging/character.blend')
    glb=evidence(w,'staging/character.glb')
    with native.open('rb') as f:
        c.require(f.read(7)==b'BLENDER' and native.stat().st_size>4096,'需要未压缩的原生工程')
    ids=dict(blend=c.digest(native),glb=c.digest(glb))
    sc=Scene(glb)
    topics=scope(w)
    if 'motion' in topics:
        c.require(any(x['skin'] for x in sc.summary),'当前场景未找到蒙皮和关节权重属性')
    if 'expression' in topics:
        c.require(any(x['shape_targets'] for x in sc.summary),'当前场景未找到坐标形态键')
    return ids,sc


def inspect(w):
    c.freeze(w,existing=True)
    forms=stages.approved_forms(w)
    ids,sc=model(w)
    save(w,'evidence/model.json',dict(digests=ids,primitives=sc.summary,forms=forms),replace=True)
    return dict(digests=ids,primitives=len(sc.summary),details='evidence/model.json',
                first_look=first_look.start(w,ids),
                check_vertex_emission=display_match.risks(sc.j),
                instruction='核对已列材质是否有意使用固定自发光。按 DISPLAY.md 同机位重开 GLB，逐区比较。')


def insured_model(w,*,require_look=True):
    forms=stages.approved_forms(w)
    ids,sc=model(w)
    c.require(load(w,'evidence/model.json')==dict(digests=ids,primitives=sc.summary,forms=forms),
              '模型或读数已改变，请重新 inspect-model 并复核受影响部件')
    context=dict(**ids,forms=forms)
    if require_look:
        context['first_look']=first_look.accepted(w,ids)
    return context,sc


def tracks(w,p,r,image):
    """Re-read each registered view, including the proof images used only by a side arc."""
    inputs={c.valid_image(evidence(w,v)) for v in sources(w)[0]}
    result={}
    seen=set()
    for code,one,rec in comparison.profiles(p,r):
        sizes={n:image(rec[n]) for n in comparison.PHASES}
        if code in p['focus']:
            pair={c.valid_image(evidence(w,rec[n])) for n in comparison.PHASES}
            c.require(len(pair)==2 and not pair&inputs,code+' 须用两版实物同视图，不可复用参考或设计稿')
            for n in comparison.PHASES:
                mark=signature([n,c.valid_image(evidence(w,rec[n])),rec['remeasure'][n]['path']])
                c.require(mark not in seen,code+' '+n+' 与其他子项重复，左右和各段须独立复测')
                seen.add(mark)
        result[code]=comparison.compare(one,rec,sizes)
        result[code]['images']={n:rec[n] for n in comparison.PHASES}
        if code==comparison.hair_flow.CODE:
            from . import crown_scan, transects
            with transects.samples(w) as read:
                crown_scan.record(result[code],p['focus'][code],rec['remeasure'],read)
    if 'locks' in p:
        locks.compare(p,r,result,image)
    return result


def decision(w,k,r,context):
    ids,sc=context
    p=packet(w,k)
    c.require(r['decision']=='adopt',k+' 还没有采用并复测')
    textfields(r,'challenge_result rollback_result response protection limit',k)
    proof={}
    def image(name):
        if name not in proof:
            proof[name]=c.digest(evidence(w,name))
            return pic(w,name)
        with Image.open(evidence(w,name)) as im:
            return im.size
    for name in ('before','after','other_view'):
        image(r[name])
    c.require(len({c.valid_image(evidence(w,r[n])) for n in ('before','after','other_view')})==3,
              '缺改前、改后和独立角度')
    images={c.valid_image(evidence(w,v)) for v in sources(w)[0]}
    c.require(not images.intersection(c.valid_image(evidence(w,r[n])) for n in ('before','after','other_view')),
              k+' 各版实物与反证图均不能直接使用参考或设计图')
    answers=[]
    for code,x in p['focus'].items():
        if 'absent' in x:
            continue
        item=r['answers'][code]
        c.require(item.get('control')==x['control'],code+' 没有回答原来的构造项')
        textfields(item,'result proof',code)
        image(item['proof'])
        c.require(c.valid_image(evidence(w,item['proof'])) not in images,code+' 不可拿参考图当改后证据')
        answers.append(item['result'].strip())
    c.require(len(answers)==len(set(answers)),k+' 多个子项复用结论，请逐项复查')
    profiles=tracks(w,p,r,image)
    if k=='eyes':
        paired_eyes.checked(profiles['eye.axis']['levels']['after'],'独立中轴正面复测')
    if k=='hair':
        textfields(r['locks'],'counter_view separation_result','分束要在反证角复看分离和层序')
        c.require(r['locks']['counter_view']==r['other_view'],'查已登记的斜向实物图')
        concerns=[msg for t in profiles.values() for msg in t.get('locks',{}).get('blockers',[])]
        c.require(not concerns,'发束丢失。'+' / '.join(concerns))
    missed=exceptions.deviations(profiles)
    audit=exceptions.verified(w,k,compare_digest(w,k,r),missed) if missed else None
    findings={'profiles':profiles,'exceptions':audit,'coverage':coverage.checked(k,p,r,profiles)}
    questions=[]
    for code,tracking in profiles.items():
        if tracking['regressions']:
            questions.append(code+' 这些站位比改前偏得更远，请查视角与相邻面 '+str(tracking['regressions']))
        if tracking['outside']:
            questions.append(code+' 改后仍偏离参考两倍读图误差以上，逐处核对 '+str(tracking['outside']))
        if is_arc(code):
            tracking['result']=r['answers'][code]['result']
            tracking['proof']=r['answers'][code]['proof']
    if k=='whole':
        report=stroke_report(w,p,r)
        findings['linework']=report
        c.require(not report['blockers'],'描线复测未通过。'+' / '.join(report['blockers']))
        if report['style']=='ink':
            image(r['linework']['export'])
        appearance=display_report(w,r)
        findings['display']=appearance
        for view in appearance['views']:
            image(view['native'])
            image(view['export'])
        c.require(not appearance['blockers'],'重开后的显示发生明显变化。'+' / '.join(appearance['blockers']))
        for name in ('after','other_view'):
            with Image.open(evidence(w,r[name])) as output:
                c.require(output.format=='PNG','整角成片和反证图请用实际 PNG')
        size=image(r['width_render'])
        profile(r['after_widths'],size)
        results=compare_widths(p['widths'],r['after_widths'])
        findings['widths']=results
        outside={zone:d for zone,d in results['change_percent'].items() if abs(d)>p['tolerance_percent']}
        c.require(not outside,'横宽或比值超出事前容限，复核对齐或返工 '+str(outside))
        if results['opposite_drift']:
            questions.append('上、下段外缘偏差反向，请分开检查肩袖与下段，不能统一缩放')
        if questions:
            textfields(r,'width_explanation',str(questions))
    if k=='hands':
        names=('palm_view','back_view','curl_view')
        for name in names:
            image(r[name])
        c.require(len({c.valid_image(evidence(w,r[n])) for n in names})==3,'要分别复看掌侧、背侧和实际轻屈')
        for side in ('L','R'):
            result=sc.hand(side,r['anchors'][side])
            findings[side]=result
            c.require(not result['conflicts'],side+' 掌向锚点矛盾。回到自然张手的绑定姿态复核。'+str(result['conflicts']))
            questions.extend(side+' '+q for q in result['questions'])
        c.require(r['anchors']['L']!=r['anchors']['R'],'左右手不能直接复制同一组锚点')
        textfields(r,'orientation_result','按解剖左右说明掌向和轻屈，包括疑点 '+str(questions))
    return dict(part=k,signature=signature([ids,r,proof,issue_list(w,k),stages.surveyed(w,k,scope(w)[k]),stages.chain(w,k)]),
                measurements=findings,questions=questions)


def review(w,a):
    t=crew(w)
    c.require(a.by==t['reviewer'],'由登记的复核人签署，不能用制作席代签')
    k=key(a.query)
    c.require(k in scope(w),'未纳入范围')
    c.freeze(w,existing=True)
    r=load(w,'review.json')['items'][k]
    ctx=insured_model(w)
    stages.prior(w,k,ctx)
    stamp='comparison/'+k+'.json'
    if not (w/stamp).exists() or load(w,stamp)['digest']!=compare_digest(w,k,r):
        return dict(action='read-map',pending=True,**map_part(w,k,True))
    rec=decision(w,k,r,ctx)
    board=load(w,stamp)['board']
    plates.verify(w,board)
    if not c.filled(a.finding):
        return dict(action='review',pending=True,**rec)
    textfields(dict(finding=a.finding),'finding','复核人需说明实际看到的原尺寸局部与反证视角')
    save(w,'reviews/'+k+'.json',dict(**rec,board=board,reviewer=a.by,finding=a.finding),replace=True)
    return rec


def reviewed(w,k,r,context,reviewer):
    info=load(w,'reviews/'+k+'.json')
    textfields(info,'finding','复核意见')
    comparison_record=load(w,'comparison/'+k+'.json')
    c.require(comparison_record['board']==info['board'] and
              comparison_record['digest']==compare_digest(w,k,r),k+' 当前比较图与复核不一致')
    plates.verify(w,info['board'])
    expected=decision(w,k,r,context)
    c.require(info['reviewer']==reviewer and all(info.get(f)==v for f,v in expected.items()),
              k+' 数据已改变，需重新复核')
    return signature(info)


def issue(w,a):
    """Keep a user-reported defect open until the owner and reviewer address that same defect."""
    k=key(a.query)
    c.require(k in scope(w),'请选择有效的制作项')
    t=crew(w)
    if a.command=='flag':
        textfields(vars(a),'finding by','记录原问题与报告者')
        focused=packet(w,k)['focus']
        c.require(a.focus in focused and 'absent' not in focused[a.focus],'用 --focus 指定要解决的原子项 '+str(list(focused)))
        prior=issue_list(w,k)
        tag=signature([a.by,k,a.focus,a.finding,len(prior)])[:14]
        save(w,'flags/'+tag+'.json',dict(topic=k,focus=a.focus,by=a.by,question=a.finding))
        return tag
    c.require(a.by==t['reviewer'] and c.filled(a.finding),'由复核人用 --finding 回答原问题')
    tag=a.issue
    c.require(tag and re.fullmatch('[0-9a-f]{14}',tag),'用 --issue 提供原问题编号')
    name='flags/'+tag+'.json'
    original=load(w,name)
    c.require(original['topic']==k,'问题归属与复核部位不同')
    record=load(w,'review.json')['items'][k]
    c.freeze(w,existing=True)
    ctx=insured_model(w)
    stages.prior(w,k,ctx)
    rec=reviewed(w,k,record,ctx,a.by)
    c.require(correct_answer(original,record,a.proof),'请引用该子项复测时的同一份改后近图，手部须为掌、背或轻屈证据')
    pic(w,a.proof)
    save(w,'resolutions/'+tag+'.json',dict(issue=signature(original),review=rec,by=a.by,
         result=a.finding,proof=a.proof,sha=c.digest(evidence(w,a.proof))),replace=True)


def flags(w,decisions):
    closed={}
    todo=[]
    for p in sorted(local(w,'flags').glob('*.json')):
        value=load(w,'flags/'+p.name)
        r='resolutions/'+p.name
        if (w/r).exists():
            res=load(w,r)
            if (correct_answer(value,load(w,'review.json')['items'][value['topic']],res['proof'])
               and res['issue']==signature(value) and res['review']==decisions.get(value['topic'])
               and res['by']==crew(w)['reviewer'] and c.filled(res['result'])
               and c.digest(evidence(w,res['proof']))==res['sha']):
                closed[p.stem]=signature(res)
                continue
        todo.append(dict(id=p.stem,**value))
    return todo,closed


def validate_all(w,items):
    t=crew(w)
    context=insured_model(w)
    decisions={k:reviewed(w,k,items[k],context,t['reviewer']) for k in scope(w)}
    pending,closed=flags(w,decisions)
    c.require(not pending,'用户或复核人仍有未答问题 '+str(pending))
    return dict(reviews=decisions,resolved=closed,forms=context[0]['forms'])


ERRORS=(struct.error,ValueError,TypeError,KeyError,IndexError,OSError,AttributeError,OverflowError)


def status(w,select=''):
    def step(action,why,**extra):
        if (w/'flags').is_dir() and 'questions' not in extra:
            extra['reported']=issue_list(w)
        if 'part' in extra:
            extra['comparison_lesson']='COMPARE.md'
            extra['coverage_lesson']='按 COVERAGE.md 运行 coverage '+extra['part']+'。区域、接合、微形各选主站和同图邻点 near。再缩回使用尺寸。'
            lesson={'face':'CHEEKS.md + FACIAL.md','eyes':'EYES.md + LIDS.md + FACIAL.md',
                    'hair':'HAIR.md + PROFILES.md','body':'PROFILES.md','motion':'MOTION.md',
                    'whole':'LINEWORK.md + DISPLAY.md + FIRST_LOOK.md'}
            if extra['part'] in lesson:
                extra['construction_lesson']=lesson[extra['part']]
            if extra['part'] in atlas.PRACTICE:
                names=atlas.PRACTICE[extra['part']]
                extra['practice']=[str(local(w,'practice/'+n)) for n in names if local(w,'practice/'+n).is_file()]
                if not extra['practice']:
                    extra['practice_note']='安装项目依赖后运行 python -m examples.measurements work/lessons，按题打开 '+', '.join(names)
                else:
                    extra['practice_note']='先找中列与左列的区别，再看标线和右列。截面例比较总距相同的不同内部排布。'
            extra['open_images']=atlas.for_part(extra['part'])
            extra['instruction_for_images']='按仓库根目录打开首图与相关辅图。说明本题哪个子项采用了哪种测法，不能把示例当本题证据。'
        return dict(state='open',can_finish=False,can_deliver=False,action=action,instruction=why,**extra)
    if not (w/'brief.json').exists():
        return step('start','新建每题独立的工作目录，保留原文、授权和输入。')
    if not (w/'team.json').exists():
        return step('team','按用户授权和实际能力先调集团队，指定负责人和独立复核人。不能调度时写明限制，仍须分两遍读图。')
    t=crew(w)
    if not (w/'observations/first.md').exists():
        return step('first','负责人先独立查看所有原图或设计意图，保存 observations/first.md。')
    if not (w/'observations/second.md').exists():
        return step('second','换观察者独立查漏，单人则换方向读第二遍。记录遗漏、接合与特殊件到 observations/second.md。')
    if not (w/'plan.json').exists():
        readings(w)
        return step('plan','合并两路观察。将目录以外的身份细节与特有结构逐一作为 --extra id=问题 传入。')
    topics=scope(w)
    available,_=sources(w)
    c.require(not select or select in topics,'指定的专项不在当前委托范围 '+str(select))
    prereq=[]
    for k,v in topics.items():
        if not (w/('claims/'+k+'.json')).exists():
            prereq.append((k,'claim','由具体制作者认领。'))
            continue
        if not available:
            prereq.append((k,'add-source','把实际使用的获准参考或绘制的设计稿登记为可量的图像。'))
            continue
        try:
            if not (w/('surveys/'+k+'.json')).exists():
                survey(w,k,v)
                prereq.append((k,'submit-survey','把本专项实际测绘提交给负责人。'))
            else:
                accepted_survey(w,k,v)
                try:
                    stages.surveyed(w,k,v)
                except ERRORS as exc:
                    if (w/'review.json').exists():
                        raise
                    prereq.append((k,'review-survey','复核人打开测绘图，按 --verdict 和 --finding 留下取舍。'+str(exc)))
        except ERRORS as exc:
            if (w/'review.json').exists():
                return step('revision','已冻结的测绘或来源出现变化。恢复原文件，或保留本版另起修订。'+str(exc),part=k)
            prereq.append((k,'submit-survey',str(exc)))
    if prereq:
        k,action,why=next((row for row in prereq if row[0]==select),prereq[0])
        focus=packet(w,k)['focus']
        known=cards()
        guide=[]
        for code,z in focus.items():
            card=known.get(coverage.card_key(code),{})
            guide.append(dict(id=code,question=z.get('question'),method=card.get('制作','具体说明外部专业依据和造型操作。'),
                              check=card.get('验收'),protect=card.get('接合')))
        submitted=load(w,'surveys/'+k+'.json') if action=='review-survey' else None
        return step(action,why,part=k,workfile='observations/'+k+'.json',
            owner=owner(w,k) if (w/('claims/'+k+'.json')).exists() else None,
            pending=[q[0] for q in prereq],steps=guide,
            board=submitted['board']['file'] if submitted else None,
            omissions=omissions.describe(w,k,submitted) if submitted else None)
    if not (w/'review.json').exists():
        needed=session.pending(w,'survey',signature(baseline(w)))
        if needed:
            return step(**needed)
        return step('prepare','负责人检查原图、辅助线、细部与实际构造量，随后冻结本次首造。',boards={k:load(w,'surveys/'+k+'.json')['board']['file'] for k in topics})
    c.freeze(w,existing=True)
    if not (w/'staging/character.blend').is_file():
        return step('build','按测绘构造原生主体，保存未压缩的 staging/character.blend。先审脱离毛发、耳、衣饰的形体。',owner=t['lead'])
    required=stages.next_form(w)
    if required:
        return step(**required)
    if not (w/'staging/character.glb').is_file():
        return step('export','导出本版同角色内嵌资源的 staging/character.glb。',owner=t['lead'])
    try:
        ctx=insured_model(w,require_look=False)
    except ERRORS as e:
        return step('inspect-model','检查本版交付件的实际网格、蒙皮和形态数据。'+str(e))
    ids={k:ctx[0][k] for k in ('blend','glb')}
    try:
        ctx[0]['first_look']=first_look.accepted(w,ids)
    except ERRORS as e:
        todo=first_look.start(w,ids)
        why=todo.pop('instruction')
        return step('review-look',why+' '+str(e),**todo)
    rec=load(w,'review.json')
    pending=[]
    accepted={}
    for group in stages.batches(topics):
        for k in group:
            try:
                r=rec['items'][k]
                if not (w/('reviews/'+k+'.json')).exists():
                    d=decision(w,k,r,ctx)
                    pending.append((k,'对照实物作独立复核。'+str(d['questions'])))
                else:
                    accepted[k]=reviewed(w,k,r,ctx,t['reviewer'])
            except ERRORS as e:
                pending.append((k,str(e)))
        unresolved,closed=flags(w,accepted)
        if pending:
            k,why=next((row for row in pending if row[0]==select),pending[0])
            return step('review-part',why,part=k,prepare_plate='map '+k+' --compare',
                        geometry_read=('measure '+k if k in ('hands','whole') else None),owner=owner(w,k),reviewer=t['reviewer'],
                        pending=[x[0] for x in pending],questions=unresolved,workfile='review.json',
                        must_recheck=topics[k]['rollback'],counter_view=topics[k]['challenge'])
        outstanding=[q for q in unresolved if q['topic'] in group]
        if outstanding:
            return step('resolve','本关仍有原问题没有用本版证据回答。',questions=outstanding)
    if unresolved:
        return step('resolve','有反馈不属于当前范围，请核对工件与反馈。',questions=unresolved)
    needed=session.pending(w,'compare',signature(dict(reviews=accepted,resolved=closed,forms=ctx[0]['forms'])))
    if needed:
        return step(**needed)
    try:
        expected=c.check(w,write=False)
        if not (w/'evidence-index.json').exists() or load(w,'evidence-index.json')!=expected:
            return step('check','请重新索引本版复核图、引擎重读、未决范围与原始资料。')
    except ERRORS as e:
        return step('check',str(e))
    if (w/'candidate.json').is_file():
        data=load(w,'candidate.json')
        if release.current(w,expected,data):
            doc=release.manifest(w,expected,data)
            if not release.location(w,doc).exists():
                return step('deliver','负责人已复核。执行 deliver --json 签发完成章并取出同号包。')
            try:
                release.verify(w,doc)
            except ERRORS as exc:
                return step('repair','已签发文件损坏或缺失，禁止出件。先隔离该编号目录，复查后重新取件。'+str(exc))
            return dict(state='sealed',action='deliver',can_finish=True,can_deliver=False,
                        art_accepted=False,seal_id=doc['seal_id'],instruction=RULE)
    return step('finish','负责人复看本次完整角色及所有限制，再执行 finish。仍未盖章。',owner=t['lead'])


def finish(w,a):
    t=crew(w)
    c.require(a.by==t['lead'] and c.filled(a.finding),'负责人用 --finding 说明适用范围、当前限制和未验证项')
    result=status(w)
    c.require(result.get('action')=='finish','当前不能重新签出 '+str(result))
    stamp=signature(c.check(w,write=False))
    save(w,'candidate.json',dict(lead=a.by,limits=a.finding,digest=stamp,
                review='single' if t.get('solo_reason') else 'team',art_accepted=False),replace=True)
    return status(w)


def arguments(p):
    for name in ('lead','reviewer','focus','solo-reason','by','finding','issue','proof','origin',
                 'text-only-reason','difference','blender','bundle',*stages.VIEWS,*stages.OPPOSITE):
        p.add_argument('--'+name)
    p.add_argument('--phase',choices=session.PHASES)
    p.add_argument('--packet')
    p.add_argument('--at',nargs=2,type=float,action='append')
    p.add_argument('--box',nargs=4,type=int)
    p.add_argument('--span',type=float,default=12)
    p.add_argument('--reopened')
    p.add_argument('--fringe')
    p.add_argument('--angle',type=float)
    p.add_argument('--tone',choices=('dark','light','none'),default='dark')
    p.add_argument('--shown',type=int)
    p.add_argument('--message')
    p.add_argument('--verdict',choices=['adopt','reject'])
    p.add_argument('--extra',action='append',default=[])
    p.add_argument('--conditioned-on',action='append',default=[])
    p.add_argument('--role',choices=['research','design','generated','supplement'])
    p.add_argument('--compare',action='store_true')
    p.add_argument('--json',action='store_true')


def run(w,a):
    op=a.command
    if op=='verify-package':
        result=release.offline(a.bundle)
    elif op in ('deliver','verify-seal'):
        result=release.take(w,issue=op=='deliver')
    elif op in ('next','status'):
        result=status(w,a.query)
    elif op=='show-maps':
        result=session.show(w,a)
    elif op=='record-show':
        result=session.acknowledge(w,a)
    elif op=='measure':
        result=measure(w,key(a.query))
    elif op=='coverage' and not a.query:
        topics=scope(w)
        sources(w)
        roles=origins.registry(w)
        reports={}
        for subject in topics:
            try:
                reports[subject]=coverage.progress(subject,packet(w,subject),roles)
            except ERRORS as exc:
                reports[subject]=dict(error=str(exc))
        result=dict(parts=reports,instruction='这是建前填图进度。tracks 只计有坐标和已登记来源的记录。关联、遮挡和空模板单列。用 coverage 专项 补漏，next 查实际审核与交付状态。')
    elif op=='coverage':
        k=key(a.query)
        c.require(k in scope(w),'选择本题的专项')
        p=packet(w,k)
        result=coverage.classify(k,p)
        result['progress']=coverage.progress(k,p,origins.registry(w))
        result['views']=p['coverage']
        result['instruction']='先查 progress.empty 和未分配条目。独立构件加 focus，同一构造才用 related。缺席、遮挡与自定方案在 limits 分开写。区域、接合、微形各选主站和同图邻点 near，见 COVERAGE.md。'
    elif op=='sample-display':
        c.require(a.query and a.reopened and a.at,'给出试渲原生图、--reopened 重开图和至少一个 --at x y')
        c.require(all(math.isfinite(t) and t.is_integer() for xy in a.at for t in xy),'显示取点使用 PNG 整数坐标')
        sites={str(i):dict(at=list(map(int,pt)),feature='试取样') for i,pt in enumerate(a.at,1)}
        with display_image(w,a.query) as native,display_image(w,a.reopened) as reopened:
            result=display_match.compare(native,reopened,sites)
        result['instruction']='试样不参与签章。检查显著偏移是否由镜头、色彩管理或材质丢失造成。正式交件按 DISPLAY.md 另核实际文件。'
    elif op=='sample-space':
        from . import turn_scan, transects
        with transects.samples(w) as read:
            result=turn_scan.inspect(read(a.query),a.box)
        result['instruction']='原图像素坐标，最多列出 12 个明暗线候选。对照无描边和换角实物，先区分线、阴影、结构或刻意笔触。'
    elif op=='sample-curve':
        from . import transects
        k=key(a.query)
        c.require(k in scope(w),'选择本题的专项')
        item=packet(w,k)['focus'].get(a.focus)
        c.require(item and 'absent' not in item,'用 --focus 指定本题可见测线')
        name=item.get('source')
        c.require(name in sources(w)[0],'请先登记测线来源')
        with transects.samples(w) as read:
            rows=transects.scan(read(name),a.focus,item,a.span)
        result=dict(source=name,role=origins.registry(w)[name],focus=a.focus,rows=rows,
                    instruction='每项为原图 x、y、RGBA。normal 沿线法向，horizontal 水平向右，越界为 null。中心与邻色突变时回看原件，不自动移动点。')
    elif op=='sample-line':
        c.require(a.at,'--at x y 给一个待测线心，可重复。另可指定 --span、--angle、--tone。')
        im=display_image(w,a.query)
        result=dict(candidates=[dict(seed=pt,cuts=linework.locate(im,pt,width=a.span,
                       direction=a.angle,kind=a.tone)) for pt in a.at],
                    instruction='仅建议局部法向。看图核对所测部位和内外方向，不追随最黑处。参见 LINEWORK.md。')
    elif op=='map':
        result=map_part(w,key(a.query),a.compare)
    elif op=='finish':
        result=finish(w,a)
    elif op=='inspect-form':
        result=stages.inspect_form(w,a)
    elif op=='review-look':
        c.freeze(w,existing=True)
        state=insured_model(w,require_look=False)[0]
        result=first_look.run(w,a,{k:state[k] for k in ('blend','glb')})
    elif op=='inspect-model':
        result=inspect(w)
    elif op=='prepare':
        c.freeze(w)
        stages.configure(w)
        result=status(w)
    elif op=='check':
        c.check(w)
        result=status(w)
    else:
        method={'plan':open_plan,'team':team,'claim':claim,'add-source':add_source,
                'review-survey':stages.sign_survey,'review-form':stages.review_form,
                'submit-survey':submit,'review-part':review,'flag':issue,'resolve':issue}[op]
        outcome=method(w,a)
        result={'record':outcome,'next':status(w,a.query)}
    result.setdefault('can_deliver',False)
    result.setdefault('can_finish',False)
    print(json.dumps(dict(rule=RULE,**result),ensure_ascii=False,indent=None if a.json else 2,allow_nan=False))
    if op=='status' and not result.get('can_finish'):
        raise SystemExit(3)
    if op=='review-part' and isinstance(outcome,dict) and outcome.get('pending'):
        raise SystemExit(3)


def measure(w,k):
    """Report data before a maker has to decide to adopt, revert or rework."""
    c.require(k in ('hands','whole') and k in scope(w),'measure 适用于 whole 或 hands，其他项目请用 map 专项 --compare')
    c.freeze(w,existing=True)
    stages.prior(w,k,insured_model(w))
    r=load(w,'review.json')['items'][k]
    if k=='whole':
        p=packet(w,k)
        profile(r['after_widths'],pic(w,r['width_render']))
        return dict(part=k,tolerance_percent=p['tolerance_percent'],
                    **compare_widths(p['widths'],r['after_widths']))
    _,sc=insured_model(w)
    return dict(part=k,pose='节点局部静置坐标，不含蒙皮求值。请另看实际弯曲。',
                hands={s:sc.hand(s,r['anchors'][s]) for s in ('L','R')})



def compare_digest(w,k,r):
    extra=[r.get('after_widths'),r.get('width_render'),r.get('revisit')]
    if r.get('width_render'):
        extra.append(c.digest(evidence(w,r['width_render'])))
    p=packet(w,k)
    files={rec[n] for _,_,rec in comparison.profiles(p,r) for n in comparison.PHASES}
    if k=='whole':
        extra.append(r['linework'])
        extra.append(r['display'])
        for native,reopened,_ in display_match.pairs(r):
            files.update((native,reopened))
        if p['linework']['style']=='ink':
            files.update((r['linework']['export'],r['after']))
    if k=='hair':
        extra.append(r['locks'])
    return signature([k,p,r['remeasure'],extra,{f:c.digest(evidence(w,f)) for f in files},
                      load(w,'evidence/model.json'),stages.chain(w,k),issue_list(w,k)])


def map_part(w,k,compare=False):
    topics=scope(w)
    c.require(k in topics,'请选择计划中的专项')
    p=packet(w,k)
    if not compare:
        survey(w,k,topics[k],preview=True)
        board=plates.save_map(w,k,p)
        code=p['method']['focus']
        report={key:comparison.calibrate(one,pic(w,p['focus'][key]['source']))
                for key,one,_ in comparison.profiles(p)}
        if k=='whole':
            report['linework']=stroke_report(w,p)
        if k=='hair':
            report['locks']=locks.survey(p,lambda name:pic(w,name),session.three_view(load(w,'brief.json')['brief']))
            if comparison.hair_flow.CODE in report:
                from . import crown_scan, transects
                crown=comparison.hair_flow.CODE
                rows=report[crown]['flow']
                with transects.samples(w) as read:
                    report[crown]['dark_bands']=crown_scan.sweep(
                        read(p['focus'][crown]['source']),rows,rows,
                        p['focus'][crown].get('registration',{}).get('uncertainty_px',p['method'].get('uncertainty_px')))
                    report[crown]['unassigned']=crown_scan.questions(report[crown]['dark_bands'])
        return dict(file=board['file'],focus=code,detail=p['detail'],sampling=report,
                    instruction='打开图板对照原图。逐层查漏，删去一个点使弧形明显改变的地方要保留并细看。')
    c.freeze(w,existing=True)
    stages.prior(w,k,insured_model(w))
    rec=load(w,'review.json')['items'][k]
    profiles=tracks(w,p,rec,lambda name:pic(w,name))
    board=plates.save_map(w,k,p,rec,profiles)
    key_digest=compare_digest(w,k,rec)
    sheet=exceptions.open_sheet(w,k,key_digest,exceptions.deviations(profiles))
    save(w,'comparison/'+k+'.json',dict(digest=key_digest,board=board),replace=True)
    details={'linework':stroke_report(w,p,rec),'display':display_report(w,rec)} if k=='whole' else {}
    return dict(file=board['file'],profiles=profiles,findings=sheet,**details,
                instruction='先看改前、改后与参考，再核另一视角。逐项查 findings 中 D 退步、G 残留、T 颊颌短折、L 睑缘、M 眼口笔画、F 分束、P 侧视前缘、B 额发与 C 发冠分缝，另查描线缺失。先改真实缺陷，另记反证视角与保护项取舍。')


def issue_list(w,k=None):
    out=[]
    for path in sorted(local(w,'flags').glob('*.json')):
        entry=load(w,'flags/'+path.name)
        if k is None or entry['topic']==k:
            out.append(dict(id=path.stem,**entry))
    return out


def correct_answer(issue,review,proof):
    if not proof or proof!=review['answers'][issue['focus']]['proof'] or proof==review['before']:
        return False
    if issue['topic']=='hands':
        return proof in {review[x] for x in ('palm_view','back_view','curl_view')}
    return True
