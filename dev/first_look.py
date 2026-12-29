"""A rendering pass by the independent reader before numerical acceptances.

Original, candidate and counter-view stay unmarked. Evidence refers to the
inspected files. File identity cannot establish a human/agent actually looked.
"""
from functools import lru_cache
import hashlib
import math
from . import guided as g, session_plates as sp, origins
import cw as c

PROMPTS={
    'whole':'缩到使用尺寸，沿剪影和留白双向找一次。哪些组件、比例或朝向让人一眼觉得不同？',
    'body':'从肩颈到骨盆再看侧面。分开人体支撑、衣缘、配件和投影。',
    'hands':'翻手核对掌背、拇指一侧、指根弧和指甲，查轮廓是否让左右手读反。',
    'face':'沿两侧脸缘回到口角。看鼻唇间多线、上口缘弧度、齿白占比和内颊露底。',
    'eyes':'分别从上下眼缘追到两侧外眦。找外端厚薄、短笔回收、空隙和眨眼时丢失的形。',
    'hair':'从发顶内分缝和两侧外缘分别追到鬓发、梢尖。查复线、错认成束的亮带、额窗和并梢。',
    'skin':'看交界和转面。同一区域在换光、重开后有无局部改色、油亮或暗斑漂移？',
    'outfit':'按受力和叠穿顺序追衣缘、接缝、细褶与附属物，侧面查误读与穿入。',
    'expression':'从整脸表演读情绪，再查眨眼、口角、牙舌和嘴唇的遮挡，回到静置。',
    'motion':'比起始、受力最强与复位姿势，查支撑足、手、衣发和饰件的穿插与错跟。'}
STATES=('match','missing','extra','changed','uncertain')
STEPS=('reference','current','counter')
ANGLES=('front','oblique','turn','profile')


def paths(ids):
    code=g.signature(ids)[:16]
    return ('observations/first-look-'+code+'.json','evidence/first-look/'+code)


def blank():
    return dict(file='',box=[])


def source_box(w,k,p,code):
    """Propose an unmarked region from this sheet's visible marks, with breathing room."""
    item=p['focus'][code]
    if k=='whole':
        x,y,u,v=p['coverage']['frame']
        return [math.floor(x),math.floor(y),math.ceil(u),math.ceil(v)]
    width,height=g.pic(w,item['source'])
    points=[xy for r in p['focus'].values() if 'absent' not in r and r['source']==item['source']
            for xy in r['path']]
    xx,yy=zip(*points)
    pad=max(4,math.ceil(max(max(xx)-min(xx),max(yy)-min(yy))*.12))
    return [max(0,math.floor(min(xx))-pad),max(0,math.floor(min(yy))-pad),
            min(width,math.ceil(max(xx))+1+pad),min(height,math.ceil(max(yy))+1+pad)]


def template(w,ids):
    content={}
    for k in g.scope(w):
        p=g.packet(w,k)
        code='body.ratio' if k=='whole' else p['method']['focus']
        row=dict(focus=code,reference=dict(file=p['focus'][code]['source'],box=source_box(w,k,p,code)),
                 current=blank(),counter=blank(),lost='',added='',shape='',other='',state='',decision='')
        content[k]=row
    data=dict(model=ids,items=content)
    if 'face' in content and g.packet(w,'whole')['linework']['style']=='ink':
        data['turns']={key:dict(**blank(),yaw=None,space=[],hidden='',read='',origin='',reason='')
                       for key in ANGLES}
    return data


def start(w,ids):
    name,_=paths(ids)
    if not g.local(w,name).exists():
        g.save(w,name,template(w,ids))
    return dict(workfile=name,reviewer=g.crew(w)['reviewer'],
                prompts={k:PROMPTS.get(k,'从连接处、负形和收尾查漏件、多件与误接。') for k in g.scope(w)},
                instruction='按 FIRST_LOOK.md 核实预填原图框，填本版主图和反证角。review-look --by 复核人 出无标线图。'
                '从原图找漏项，再从实物找多出的东西，最后看错形。打开图后再签署。')


def validate_box(box,size):
    c.require(isinstance(box,list) and len(box)==4 and all(type(i) is int for i in box)
              and 0<=box[0]<box[2]<=size[0] and 0<=box[1]<box[3]<=size[1],
              '首看框用图像内的整数 [左,上,右,下]，右、下为开区间')


@lru_cache(maxsize=256)
def visible_crop(file,sha,box):
    """Compare visible pixels, not differences outside a submitted crop or behind alpha."""
    from PIL import Image
    x,y,u,v=box
    c.require(min(u-x,v-y)>=5,'首看框过小。请带上相邻结构，每边至少 5 个原图像素。')
    with Image.open(file) as im:
        tile=im.crop(box).convert('RGBA')
    shown=Image.new('RGB',tile.size,sp.PAPER)
    shown.paste(tile,(0,0),tile)
    c.require(any(hi-lo>4 for lo,hi in shown.getextrema()),'首看框内无可辨变化。请包含轮廓、接合或其他可辨结构。')
    return shown.size,hashlib.sha256(shown.tobytes()).digest()


def read_views(w,ids,doc):
    c.require(isinstance(doc,dict) and doc.get('model')==ids and set(doc['items'])==set(g.scope(w)),
              '首看必须绑定本版原生与交换件，逐个覆盖本题实际专项')
    registry=g.sources(w)[0]
    sources={c.valid_image(g.evidence(w,name)) for name in registry}
    files={}
    def frame(record,original=False):
        name=record['file']
        f=g.evidence(w,name)
        if name not in files:
            sig=c.valid_image(f)
            files[name]=dict(pixels=sig,sha=c.digest(f),size=list(g.pic(w,name)))
        meta=files[name]
        c.require(name in registry if original else meta['pixels'] not in sources,
                  '左列用登记的原图，另两列用本版实物，不能复用输入图')
        validate_box(record.get('box'),meta['size'])
        return meta['pixels'],visible_crop(f,meta['sha'],tuple(record['box']))
    for k,row in doc['items'].items():
        code=row.get('focus')
        packet=g.packet(w,k)
        record=packet['focus'].get(code)
        c.require(record and 'absent' not in record and row['reference']['file']==record['source'],
                  k+' 首看需指向可见子项及其登记的原图或设计稿')
        frame(row['reference'],True)
        x,y,u,v=row['reference']['box']
        c.require(all(x<=a<u and y<=b<v for a,b in record['path']),k+' 原图框须包含选定子项的整条路径')
        if k=='whole':
            l,t,r,b=packet['coverage']['frame']
            c.require(code=='body.ratio' and x<=l<r<=u and y<=t<b<=v,'整角首看不能截去测绘时保留的部分')
        current,counter=frame(row['current']),frame(row['counter'])
        c.require(current[0]!=counter[0] and current[1]!=counter[1],
                  k+' 主图和反证角或反证状态必须看得出不同，整图或框内图不能重复')
    ink='face' in doc['items'] and g.packet(w,'whole')['linework']['style']=='ink'
    scans={}
    if ink or 'turns' in doc:
        sweep=doc.get('turns')
        c.require(isinstance(sweep,dict) and set(sweep)==set(ANGLES),'描线角色需另存正面、两道中间角、纯侧的鼻口实物')
        angles=[sweep[key].get('yaw') for key in ANGLES]
        c.require(all(type(q) in (int,float) and math.isfinite(q) for q in angles),'填写实际相对头部偏航角')
        a,b,e,f=map(abs,angles)
        c.require(a<=10 and 15<=b<45 and 45<=e<=75 and 80<=f<=100
                  and e-b>=10 and angles[1]*angles[2]>0 and angles[2]*angles[3]>0,
                  '同向转头，正面后取 15–45° 与 45–75° 两道相隔至少 10° 的斜面，再取纯侧')
        images,crops=zip(*(frame(sweep[k]) for k in ANGLES))
        c.require(len(set(images))==len(set(crops))==4,'转面不能复用同一张图或同一局部')
        from . import turn_scan
        from PIL import Image
        for k in ANGLES:
            shot=sweep[k]
            space=shot.get('space')
            if not space:
                c.require(space==[] and g.coverage.filled(shot.get('hidden')),
                          k+' 在鼻尖短笔和上口缘之间框出预期留白 space。遮挡或确无留白时写 hidden')
                continue
            validate_box(space,files[shot['file']]['size'])
            x,y,u,v=shot['box']
            l,t,r,b=space
            c.require(x<=l<r<=u and y<=t<b<=v,k+' 留白框需位于鼻口图内')
            with Image.open(g.evidence(w,shot['file'])) as im:
                scans[k]=turn_scan.inspect(im,space)
            c.require(scans[k]['opaque']>0,k+' 透明背景不能当成面部留白')
    # Sorting keeps the first-pass order stable on reload, independent of the JSON writer.
    frames={k:{s:r[s] for s in (*STEPS,'focus')} for k,r in doc['items'].items()}
    turns=[{n:doc['turns'][k][n] for n in ('file','box','yaw','space')} for k in ANGLES] if 'turns' in doc else []
    return g.signature([ids,files,frames,turns,scans]),files,scans


def groups(doc):
    keys=sorted(doc['items'],key=lambda k:(k!='whole',k))
    for i in range(0,len(keys),3):
        yield keys[i:i+3]
    if 'turns' in doc:
        yield []


def plate(w,doc,items,num,total,token):
    from PIL import Image
    h=213+510*len(items) if items else 1410
    b,d=sp.sheet('独立首看   /   先看原貌再量','First look before measurements',token[:8],num,total,h)
    sp.text(d,40,158,'各框按内容等比放大，只判有无、层序与形态。距离和角度另看同标尺复测。',
            'Crops fit independently. Use registered plots to measure, not this page.',25)
    def photo(row,left,top,width,height):
        with Image.open(g.evidence(w,row['file'])) as im:
            tile=im.crop(row['box']).convert('RGBA')
            factor=min(width/tile.width,height/tile.height)
            size=tuple(max(1,round(n*factor)) for n in tile.size)
            mode=Image.Resampling.NEAREST if factor>=2 else Image.Resampling.LANCZOS
            tile=tile.resize(size,mode)
        b.paste(tile,(left+(width-size[0])//2,top+(height-size[1])//2),tile)
    for i,k in enumerate(items):
        row=doc['items'][k]
        y=222+i*510
        for x,col,name,key in zip((40,600,1160),sp.PALETTE,
                     (origins.tag(w,row['reference']['file']),('实物','Current'),('反证角或状态','Other view or state')),STEPS):
            sp.text(d,x,y,k+'  /  '+name[0],k+'  /  '+name[1],25,col,True,533)
            photo(row[key],x,y+32,540,428)
    if not items:
        for i,key in enumerate(ANGLES):
            row=doc['turns'][key]
            x,y=40+840*(i%2),227+580*(i//2)
            sp.text(d,x,y,'鼻唇与口腔    '+str(row['yaw'])+'°','Nose and mouth   '+str(row['yaw'])+'°',26,sp.INK,True)
            photo(row,x,y+34,815,500)
    return b


def receipt(w,ids,doc):
    _,base=paths(ids)
    token,files,scans=read_views(w,ids,doc)
    folder=base+'/'+token[:16]
    pages=list(groups(doc))
    photos={f'{folder}/{i:02d}.png':None for i in range(1,len(pages)+1)}
    return folder,dict(token=token,files=files,images=photos,nose_mouth=scans)


def subject(topic,doc,evidence):
    """A different crop, filename or annotation is not a different render."""
    row=doc['items'][topic]
    images=[row['current'],row['counter']]
    if topic=='face':
        images+=list(doc.get('turns',{}).values())
    return sorted(evidence['files'][r['file']]['pixels'] for r in images)


def check_returns(w,ids,doc,evidence):
    base=paths(ids)[1]
    for path in g.local(w,base).glob('*/reject-*.json'):
        saved=g.load(w,path.relative_to(w).as_posix())
        for k,digests in saved['subjects'].items():
            c.require(subject(k,doc,evidence)!=digests,k+' 本版实物已退回。换框、改文字无法解决，返工或重拍缺失的证据。')


def preview(w,doc,folder,record):
    manifest=folder+'/images.json'
    names=list(record['images'])
    if not g.local(w,manifest).exists():
        g.local(w,folder).mkdir(exist_ok=True,parents=True)
        for i,items in enumerate(groups(doc),1):
            page=plate(w,doc,items,i,len(names),record['token'])
            name=names[i-1]
            path=g.local(w,name)
            if path.exists():
                # Resume only an identical unfinished preview, without replacing local work.
                from PIL import Image, ImageChops
                with Image.open(g.evidence(w,name)) as prior:
                    c.require(prior.size==page.size and prior.mode==page.mode and
                              ImageChops.difference(page,prior).getbbox() is None,
                              '未登记的首看图与本次生成不一致，请保留旧件并检查 '+name)
            else:
                with path.open('xb') as f:
                    page.save(f,format='PNG')
            record['images'][name]=c.digest(g.evidence(w,name))
        g.save(w,manifest,record)
    return manifest


def verified(w,folder,expected):
    name=folder+'/images.json'
    c.require(g.local(w,name).is_file(),'先由复核人执行 review-look --by 姓名 并查看本版无标线图')
    saved=g.load(w,name)
    for f in expected['images']:
        expected['images'][f]=c.digest(g.evidence(w,f))
    c.require(expected==saved,'首看图、原图或模型变化，请重新看图')
    return g.signature(expected)


def findings(doc,scans):
    todo={}
    notes=set()
    def note(s,tag):
        c.require(g.coverage.filled(s) and s.strip() not in notes,tag+' 需根据实际图像单独说明，不能复制同一句')
        notes.add(s.strip())
    for k,row in doc['items'].items():
        for label in ('lost','added','shape','other'):
            note(row.get(label),k+' '+label)
        c.require(row.get('state') in STATES and row.get('decision') in ('retain','revise'),k+' 需区分发现和取舍')
        if row['decision']=='revise':
            c.require(row['state']!='match',k+' 决定返工时指出哪处未对应')
            todo[k]=row
        elif row['state']!='match':
            note(row.get('reason'),k+' 保留差异时说明依据、风险和适用角度')
    for angle,row in doc.get('turns',{}).items():
        note(row.get('read'),angle+' 辨认鼻口内线、留白与轮廓')
        if scans.get(angle,{}).get('count') or row.get('origin'):
            origin=row.get('origin')
            c.require(origin in ('intent','shadow','edge','stray','unresolved'),
                      angle+' 留白里有明暗线，请追查笔触归属。见 FIRST_LOOK.md')
            note(row.get('reason'),angle+' 需写明定位依据与换角结果')
            if origin in ('stray','unresolved'):
                c.require('face' in todo,angle+' 鼻口多线或来源未明，请标 face 为 revise')
    return todo


def turn_target(focus,default):
    for code in ('face.ink','face.corner'):
        if code in focus and 'absent' not in focus[code]:
            return code
    return default


def run(w,a,ids):
    c.require(a.by==g.crew(w)['reviewer'],'首看由登记的复核者进行')
    name,_=paths(ids)
    doc=g.load(w,name)
    folder,expected=receipt(w,ids,doc)
    if not a.verdict:
        preview(w,doc,folder,expected)
        verified(w,folder,expected)
        return dict(workfile=name,open_images=[str(g.evidence(w,f)) for f in expected['images']],
                    instruction='按三列反向核对。分别记漏掉、多出、走向和异角。最后查 nose_mouth 提示的原图位置，决定保留或返工。',
                    nose_mouth=expected['nose_mouth'])
    preview_id=verified(w,folder,expected)
    bad=findings(doc,expected['nose_mouth'])
    c.require(g.coverage.filled(a.finding),'用 --finding 写缩回整角后最影响身份或表现的差异和决定')
    c.require(a.verdict==('reject' if bad else 'adopt'),'有 revise 的专项须 reject，其余为 adopt')
    record=dict(by=a.by,verdict=a.verdict,finding=a.finding,view=preview_id,document=g.signature(doc))
    if bad:
        problems={}
        for k,r in bad.items():
            focus=r['focus']
            question=' / '.join([r['state'],r['lost'],r['added'],r['shape'],r['other']])
            if k=='face':
                for angle,view in doc.get('turns',{}).items():
                    if view.get('origin') in ('stray','unresolved'):
                        focus=turn_target(g.packet(w,'face')['focus'],r['focus'])
                        question+=' / '+angle+' '+view['read']+' '+view['reason']
            issue=dict(topic=k,focus=focus,by=a.by,question=question)
            key=g.signature([ids,issue])[:14]
            problems[key]=issue
            f='flags/'+key+'.json'
            if g.local(w,f).is_file():
                c.require(g.load(w,f)==issue,'当前问题记录已改变')
            else:
                g.save(w,f,issue)
        path=folder+'/reject-'+record['document'][:16]+'.json'
        if not g.local(w,path).exists():
            g.save(w,path,dict(review=record,defects=problems,notes=doc,
                               subjects={k:subject(k,doc,expected) for k in bad}))
        return dict(verdict='reject',issues=list(problems),report=path,
                    instruction='按 next 回到对应工序。修订后重看，逐条用复测证据 resolve，保留原退回记录。')
    check_returns(w,ids,doc,expected)
    g.save(w,folder+'/accepted.json',record,replace=True)
    return record


def accepted(w,ids):
    name,_=paths(ids)
    doc=g.load(w,name)
    folder,expected=receipt(w,ids,doc)
    preview_id=verified(w,folder,expected)
    check_returns(w,ids,doc,expected)
    c.require(not findings(doc,expected['nose_mouth']),'首看仍有返工项')
    rec=g.load(w,folder+'/accepted.json')
    c.require(rec['by']==g.crew(w)['reviewer'] and rec['verdict']=='adopt' and
              g.coverage.filled(rec['finding']) and rec['view']==preview_id and rec['document']==g.signature(doc),
              '首看版本、图或结论已变化，请重新复核')
    return g.signature(rec)
