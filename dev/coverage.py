"""Give every professional card an owner and every inspection distance a real station."""
from functools import lru_cache
from collections import Counter
import math
from .assignments import cards, card_key

# A study belongs to one primary owner. Cross-part joins are still visible to both.
HAND = {'forearm','palm','thumb','fingers','web','nail'}
MIMIC = {'gaze','lids','lashes','expression','conflict','jaw','lips','visemes'}
MOUTH_MOVEMENT = {'seal','roll','smile','viseme','blend'}
SCALES = ('region','joint','detail')
NAMES = dict(region='相邻部位的比例和走向',joint='接缝、附着或遮挡的交接',detail='最小可辨识别点',use='实际展示尺寸')
OWNERS = dict(design='whole',head='face',face='face',eye='eyes',hair='hair',
              garment='outfit',body='body',look='skin',rig='motion',
              eyewear='eyewear',tether='tether')


def owner(code):
    group,key=code.split('.',1)
    if (group=='body' and key=='ratio') or code=='look.stroke':
        return 'whole'
    if group=='body' and key in HAND:
        return 'hands'
    if ((group=='rig' and key in MIMIC) or (group=='face' and key in MOUTH_MOVEMENT)
            or (group=='eye' and key in ('gaze','follow','blink','squint'))):
        return 'expression'
    return OWNERS[group]


@lru_cache(maxsize=1)
def catalogue():
    return cards()


def inventory(k):
    return {i:row for i,row in catalogue().items() if owner(i)==k}


def template():
    return dict(related={},limits=[],use='',**{
        kind:dict(focus='',station=None,near=dict(focus='',station=None),look='') for kind in SCALES})


def revisit():
    return dict.fromkeys((*SCALES,'use'),'')


def check(condition,message):
    if not condition:
        raise ValueError('coverage '+message+' 见 COVERAGE.md。')


def filled(s):
    return isinstance(s,str) and len(s.strip())>=2 and s.strip().lower() not in (
        'todo','none','n/a','通过','无误','待定','待补','未知','没有','不适用','合格','...')


def classify(k,p):
    """Direct tracks cover their own topic. Other cards need routing or an explicit limit."""
    library=inventory(k)
    state={}
    for code,v in p['focus'].items():
        basic=card_key(code)
        if basic in library:
            item=state.setdefault(basic,dict(state='direct',focus=[],absent=[]))
            item['absent' if 'absent' in v else 'focus'].append(code)
    def register(ids,row):
        check(isinstance(ids,list) and ids,'每组至少给一个专业条目')
        for i in ids:
            check(isinstance(i,str) and i in library,f'{i} 不在 {k} 的专业条目内，请运行 coverage {k}')
            check(i not in state,f'{i} 已单独测过或已归类，不能重复填写')
            state[i]=row
    c=p.get('coverage')
    check(isinstance(c,dict) and isinstance(c.get('related'),dict) and isinstance(c.get('limits'),list),
          '按 plan 的模板补上 related 与 limits')
    for anchor,ids in c['related'].items():
        check(anchor in p['focus'] and 'absent' not in p['focus'][anchor],anchor+' 要指向实际可量的子项')
        register(ids,dict(state='related',focus=[anchor]))
    for group in c['limits']:
        check(isinstance(group,dict) and group.get('state') in ('absent','hidden','designed') and
              filled(group.get('why')),'区分缺席、未见和另行设计，说明依据或处理方式')
        register(group.get('ids'),dict(state=group['state'],why=group['why']))
    return dict(part=k,total=len(library),mapped=state,missing={
        code:[row['对象'],row['组成'],row['接合']] for code,row in library.items() if code not in state})


def progress(k,p,roles):
    """Count actual coordinate entries independently of routes, never as an approval."""
    mapped=classify(k,p)
    tracks={}
    empty=[]
    absent=[]
    for code,item in p['focus'].items():
        if 'absent' in item and filled(item['absent']):
            absent.append(code)
            continue
        path=item.get('path')
        if (isinstance(path,list) and path and 'absent' not in item and item.get('source') in roles
                and all(isinstance(q,list) and len(q)==2 and all(type(v) in (int,float) and
                    math.isfinite(v) and v>=0 for v in q) for q in path)):
            tracks[code]=path
        else:
            empty.append(code)
    states=Counter()
    for route in mapped['mapped'].values():
        state=route['state']
        if state in ('direct','related'):
            if any(i not in tracks for i in route['focus']):
                state='pending'
            elif not route['focus']:
                state='absent' if all(i in absent for i in route['absent']) else 'pending'
        states[state]+=1
    record=p['coverage']
    incomplete={}
    for kind in SCALES:
        plan=record.get(kind)
        if not isinstance(plan,dict) or not filled(plan.get('look')):
            incomplete[kind]='缺 '+NAMES[kind]
            continue
        key,j=plan.get('focus'),plan.get('station')
        if key not in tracks or type(j)!=int or not 1<=j<=len(tracks[key]):
            incomplete[kind]='缺可定位主站'
            continue
        try:
            neighbour(p,kind)
        except ValueError as exc:
            incomplete[kind]=str(exc)
    if not filled(record.get('use')):
        incomplete['use']='缺使用尺寸和预期'
    return dict(part=k,tracks=len(tracks),points=sum(map(len,tracks.values())),
                source_roles=dict(Counter(roles[p['focus'][code]['source']] for code in tracks)),
                entries=mapped['total'],routes=dict(states),unassigned=list(mapped['missing']),
                empty=empty,absent=absent,unfinished_scales=incomplete)


def neighbour(p,kind,sizes=None):
    """A frame spanning a relation needs another visible landmark in this exact image."""
    plan=p['coverage'][kind]
    code,i=plan['focus'],plan['station']-1
    src=p['focus'][code]
    match=plan.get('near')
    prompt=kind+' 的 near 要选同图内需要同时看到的另一个位置，填 focus、station 或 name、xy'
    check(isinstance(match,dict),prompt)
    if set(match)=={'focus','station'}:
        name,j=match['focus'],match['station']
        check(isinstance(name,str) and name in p['focus'],prompt)
        other=p['focus'][name]
        check('absent' not in other and src['source']==other.get('source'),
              kind+' 的两端应在同一张图上可见')
        check(type(j)==int and 1<=j<=len(other.get('path',[])),prompt)
        xy=other['path'][j-1]
        labels=(other.get('arc') or {}).get('landmarks') or other.get('landmarks') or []
        label=labels[j-1] if j<=len(labels) else name+' #'+str(j)
        partner=dict(name=label,xy=xy,focus=name,station=j)
    else:
        check(set(match)=={'name','xy'} and filled(match.get('name')),prompt)
        xy=match['xy']
        check(isinstance(xy,list) and len(xy)==2 and all(type(n) in (int,float) and
              math.isfinite(n) and n>=0 for n in xy),prompt)
        partner=dict(name=match['name'],xy=xy)
    if sizes is not None:
        width,height=sizes[src['source']]
        check(xy[0]<width and xy[1]<height,kind+' 的 near 落在源图之外')
    check(math.dist(src['path'][i],xy)>=1,kind+' 的 near 不得与主站重合，请选可分辨的邻点')
    return partner


def survey(k,p,sizes=None):
    report=classify(k,p)
    left=report['missing']
    check(not left,k+' 尚未判断 '+', '.join(left)+f'。用 coverage {k} 查组成和接合')
    c=p['coverage']
    check(filled(c.get('use')),k+' 写明使用尺寸和在此尺寸仍应保留的视觉信号')
    stations=set()
    for kind in SCALES:
        row=c.get(kind)
        check(isinstance(row,dict) and filled(row.get('look')),k+' 说明 '+kind+' 要观察的 '+NAMES[kind])
        key=row.get('focus')
        entry=p['focus'].get(key,{})
        index=row.get('station')
        check('absent' not in entry and 'path' in entry and type(index)==int and 1<=index<=len(entry['path']),
              kind+' 的 focus 和 station 指向一个可复测的编号站位，点号从 1 起')
        xy=(entry['source'],*entry['path'][index-1])
        check(xy not in stations or sum(len(e['path']) for e in p['focus'].values()
              if 'absent' not in e)<3,'区域、接合与细节请选不同的实体位置')
        stations.add(xy)
    descriptions=[c[kind]['look'].strip() for kind in SCALES]+[c['use'].strip()]
    check(len(set(descriptions))==len(descriptions),'各尺度要解决不同的具体问题')
    report['neighbours']={kind:neighbour(p,kind,sizes) for kind in SCALES}
    return report


def frame(p,size):
    """The chosen crop must include the measured shape, not a loose detail."""
    box=p['coverage'].get('frame')
    check(isinstance(box,list) and len(box)==4 and all(type(i) in (float,int) and math.isfinite(i)
           for i in box),'whole 的 frame 用 body.ratio 原图的 [左,上,右,下]，框全身及所有附属物')
    x,y,u,v=box
    check(0<=x<u<=size[0] and 0<=y<v<=size[1],'整角裁框应在原图内')
    entry=p['focus']['body.ratio']
    check(all(x<=a<=u and y<=b<=v for a,b in entry['path']),'整角预览须包含 body.ratio 的所有测点')
    if p['width_source']==entry['source']:
        check(v-y+1>=p['widths']['height'],'裁框未包含原定参考高度')
        for zone in ('shoulder','waist','lower'):
            check(all(y<=j<=v and x<=l<r<=u for j,l,r in p['widths'][zone]),'整角裁框漏了宽度站 '+zone)


def checked(k,p,r,profiles):
    rec=r.get('revisit')
    check(isinstance(rec,dict),k+' 缺 revisit')
    answers=[]
    trace={}
    for kind in (*SCALES,'use'):
        value=rec.get(kind)
        check(filled(value),k+' 缺 '+kind+' 的实物结论，需回答 '+NAMES[kind])
        aim=p['coverage'][kind]
        check(value.strip()!=(aim if kind=='use' else aim['look']).strip(),'复测不可照抄原计划')
        answers.append(value.strip())
        if kind=='use':
            continue
        code,j=aim['focus'],aim['station']-1
        track=profiles[code]
        trace[kind]=dict(focus=code,station=j+1,measurement=track['stations'][j],
                         images=track['images'],proof=r['answers'][code]['proof'])
    check(len(set(answers))==len(answers),k+' 需要分开回答区域关系、接合、微形和展示尺寸')
    return dict(traces=trace,results=rec,cards=survey(k,p))
