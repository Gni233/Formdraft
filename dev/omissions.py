"""Bring claimed absences back to the independent reader, with actual source pixels."""
import io
import math
import re

import cw as c
from . import guided as g, session_plates as sp, origins

NEIGHBOURS={
    'face.ink':('face.corner','face.lowerlip','face.ala'),
    'face.lowerlip':('face.corner','face.teeth'),
    'face.teeth':('face.corner','face.lowerlip'),
    'face.corner':('face.lowerlip','face.teeth'),
    'hair.crown':('hair.flow','hair.window','hair.lock'),
    'hair.fringe':('hair.window','hair.crown','hair.temple'),
    'hair.fringe.side':('hair.temple','hair.fringe','hair.lock'),
    'hair.tip':('hair.lock','hair.fork'),
    'body.thumb':('body.palm','body.fingers'),
    'body.nail':('body.fingers','body.palm'),
    **{'eye.lateral.'+s:('eye.fissure.'+s,'eye.lower.'+s) for s in ('left','right')}}
STATES=('not_drawn','occluded','unclear','outside')


def area(p,code,size):
    """Use actual stations on this image. Never invent an absent landmark."""
    focus=p['focus']
    source=focus[code]['source']
    rows={k:v['path'] for k,v in focus.items() if 'absent' not in v and v['source']==source}
    tags=[k for k in NEIGHBOURS.get(code,()) if k in rows]
    if not tags:
        tags=list(rows)
    if not tags:
        return [0,0,*size],[]
    pts=[pt for k in tags for pt in rows[k]]
    l,t,r,b=sp.box(pts,.55)
    return [max(0,math.floor(l)),max(0,math.floor(t)),
            min(size[0],math.ceil(r)+1),min(size[1],math.ceil(b)+1)],tags


def rows(w,p):
    out={}
    for code,item in p['focus'].items():
        if 'absent' not in item:
            continue
        name=item['source']
        box,tags=area(p,code,g.pic(w,name))
        out[code]=dict(file=name,context=box,near=tags,claim=item['absent'],
                       question=item.get('question',''),state='',observed='')
    return out


def plate(w,group,stamp,index,total):
    page,d=sp.sheet('回查未测项   /   对照原图','Review excluded features',stamp[:8],index,total,208+470*len(group))
    sp.text(d,40,160,'左栏框出局部在全图中的位置，中栏看原貌。框外也要查。看得见就退回补测。',
            'Left locates the crop. Check the unmarked detail and the source. Return visible features for measurement.',24)
    for i,(code,row) in enumerate(group):
        y=212+i*470
        name=row['file']
        size=g.pic(w,name)
        zh,en=origins.tag(w,name)
        sp.text(d,40,y,zh+'   /   '+name,en+'   /   '+name,22,sp.INK,True,510)
        sp.text(d,589,y,'相邻区域' if row['near'] else '同图无锚点，查全幅',
                'Nearby detail' if row['near'] else 'No anchor. Check full source.',22,sp.TEAL,True,530)
        xy=sp.panel(page,w,name,(40,y+32,510,390),(0,0,*size))
        if row['near']:
            d.rectangle((xy(row['context'][:2]),xy(row['context'][2:])),outline=sp.TEAL,width=2)
        sp.panel(page,w,name,(589,y+32,530,390),row['context'])
        sp.text(d,1160,y+12,code,None,29,sp.RUST,True,540)
        sp.text(d,1160,y+68,'核对原图与相邻结构','Check on the source',23,sp.INK,True)
        question=re.sub(r'\s*见\s*[A-Z_]+\.md[。.]?','',row['question'])
        for j in range(4):
            sp.text(d,1160,y+112+34*j,question[22*j:22*j+22],
                    ('See the question in the review file.' if j==0 else ''),23,sp.INK,False,535)
        sp.text(d,1160,y+264,'画面有无这部分？','Visible in the original?',23,sp.TEAL,True)
        sp.text(d,1160,y+313,'查遮挡、画幅和分辨率。','Check occlusion, framing and resolution.',22,sp.INK,False,530)
        sp.text(d,1160,y+367,'图内坐标   '+str(row['context']),'Crop   '+str(row['context']),21,sp.INK)
    return page


def file_name(k,stamp):
    return 'observations/omissions-'+k+'-'+stamp[:16]+'.json'


def prepare(w,k,packet,stamp):
    data=rows(w,packet)
    if not data:
        return None
    name=file_name(k,stamp)
    if not g.local(w,name).exists():
        g.save(w,name,data)
    shots={}
    items=list(data.items())
    total=(len(items)+2)//3
    for i in range(total):
        page=plate(w,items[3*i:3*i+3],stamp,i+1,total)
        b=io.BytesIO()
        page.save(b,'PNG')
        page.close()
        filename=f'evidence/omissions/{k}-{stamp[:16]}-{i+1:02d}.png'
        path=g.local(w,filename)
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            with path.open('xb') as f:
                f.write(b.getvalue())
        c.require(path.read_bytes()==b.getvalue(),'未测项图版有变化，请保留旧图并复核来源')
        shots[filename]=c.digest(path)
    return dict(workfile=name,images=shots)


def describe(w,k,s):
    record=s.get('omissions')
    if not record:
        return None
    return dict(workfile=record['workfile'],open_images=[str(g.evidence(w,n)) for n in record['images']],
                instruction='复核人先看原图。填 state 和 observed。看得见请退回补测。'
                            '未绘 not_drawn、被挡 occluded、难辨 unclear、范围外 outside。见 COVERAGE.md。')


def verify(w,k,s):
    p=g.packet(w,k)
    count=sum('absent' in item for item in p['focus'].values())
    record=s.get('omissions')
    if not count:
        c.require(record is None,k+' 未测项清单不符')
        return
    prefix='evidence/omissions/'+k+'-'+s['digest'][:16]+'-'
    names={prefix+f'{i+1:02d}.png' for i in range((count+2)//3)}
    c.require(record and record['workfile']==file_name(k,s['digest']) and
              set(record['images'])==names and all(c.digest(g.evidence(w,n))==record['images'][n] for n in names),
              k+' 未测项图版缺失或修改，请重新提交测绘')


def reviewed(w,k):
    s=g.load(w,'surveys/'+k+'.json')
    if not s.get('omissions'):
        return None
    name=s['omissions']['workfile']
    required=rows(w,g.packet(w,k))
    data=g.load(w,name)
    c.require(isinstance(data,dict) and required.keys()==data.keys(),k+' 未测项清单不完整 '+name)
    seen=set()
    for code,row in required.items():
        item=data[code]
        state=item.get('state')
        observation=item.get('observed')
        c.require({**item,'state':'','observed':''}==row,code+' 请保留程序给出的来源、位置和原判断')
        c.require(state in STATES,code+' 若能看见请 reject，其他情况在 '+name+' 填入 '+', '.join(STATES))
        c.require(g.coverage.filled(observation) and observation.strip() not in seen and
                  observation.strip()!=row['claim'].strip(),code+' 独立描述附近可见物与判据，不能照抄制作者 '+name)
        seen.add(observation.strip())
    return g.signature(data)
