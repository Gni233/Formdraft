"""Inventory strands by what is visible in each view, not by object count."""
import math
from . import comparison as cmp
from .observations import evidence_points

LENGTHS = {'guide':5,'tip':3,'hook':4,'gap':2,'ridge':3,'valley':3}
VIEWS = {'front':'hair.lock','side':'hair.nape','back':'hair.back'}


def template(three):
    return dict(style='',construction='',separation='',views={
        k:dict(track=v,coverage='',items={}) for k,v in VIEWS.items() if three or k=='front'})


def remeasure(spec):
    return dict(counter_view='',separation_result='',views={
        view:{phase:{key:[] for key in obj['items']} for phase in cmp.PHASES}
        for view,obj in spec['views'].items()})


def need(ok,why):
    if not ok:
        raise ValueError('locks '+why+' 见 HAIR.md。')


def filled(text):
    return isinstance(text,str) and len(text.strip())>=2


def spine(kind,p):
    if kind=='guide':
        return [p[0],[(x+y)*.5 for x,y in zip(p[1],p[2])],p[3],p[4]]
    return p


def station(p,q):
    """Project q to a visible mother polyline. Never infer its 3D arc length."""
    candidates=[]
    length=0.
    for a,b in zip(p,p[1:]):
        length_i=math.dist(a,b)
        if not length_i:
            continue
        t=max(0.,min(1.,sum((z-x)*(y-x) for x,y,z in zip(a,b,q))/length_i**2))
        at=[x+(y-x)*t for x,y in zip(a,b)]
        candidates.append((math.dist(at,q),length+t*length_i))
        length+=length_i
    need(length>0,'母束根、腹、转向和端点须分开')
    distance,arc=min(candidates)
    return dict(on_guide=round(arc/length,4),offset_px=round(distance,3))


def describe(items,paths,size=None):
    need(isinstance(items,dict) and items and isinstance(paths,dict) and set(paths)==set(items),
         '在本视角逐个保留主束、可见末梢、回钩、负形和内部分界的原编号')
    rows={}
    for key,row in items.items():
        kind=row.get('kind')
        value=paths[key]
        need(isinstance(key,str) and key.strip() and kind in LENGTHS,'每条线要有独立编号和 kind')
        need(isinstance(value,list) and len(value)==LENGTHS[kind],f'{key} 的 {kind} 需要 {LENGTHS[kind]} 个点')
        if size:
            evidence_points(value,size,key,False)
        need(len({tuple(x) for x in value})==len(value),key+' 不能重叠取点')
        p=spine(kind,value)
        need(all(math.dist(a,b)>1e-6 for a,b in zip(p,p[1:])),key+' 中心线存在零长段')
        rows[key]=dict(kind=kind,path=value)
        if kind=='guide':
            rows[key]['width_px']=round(math.dist(*value[1:3]),4)
        else:
            parent=row.get('parent')
            need(parent in items and items[parent]['kind']=='guide',key+' 指明本图母束编号 parent')
            rows[key]['root']=station(spine('guide',paths[parent]),p[0])
        if kind=='gap':
            rows[key]['gap_px']=round(math.dist(*p),4)
        if kind in ('guide','tip','hook'):
            # Direction at the turn is signed. A terminal drawn through
            # the turn and a returning hook must never become equivalent.
            a,b,c=p[-3:]
            u,v=b[0]-a[0],b[1]-a[1]
            x,y=c[0]-b[0],c[1]-b[1]
            rows[key]['turn_deg']=round(math.degrees(math.atan2(u*y-v*x,u*x+v*y)),3)
            rows[key]['end_span_px']=round(min(math.hypot(u,v),math.hypot(x,y)),4)
    need(any(r['kind']=='guide' for r in rows.values()),'先画母束的根、宽度截线、转向和收尾')
    return rows


def survey(p,picture,three):
    spec=p.get('locks')
    need(isinstance(spec,dict) and spec.get('style') in ('layered','simple'),
         '选 layered 或给出可见单层结构的 simple 依据')
    need(filled(spec.get('construction')) and filled(spec.get('separation')),
         '写明分区、根部支承、二次分束、留白和明暗分开控制的方法')
    views=spec.get('views')
    required=set(VIEWS) if three else {'front'}
    need(isinstance(views,dict) and required<=views.keys(),'每个有图视角单独做清点，不复制正面')
    used=set()
    records=set()
    kinds=set()
    result={}
    for angle,view in views.items():
        need(isinstance(view,dict) and isinstance(view.get('track'),str),str(angle)+' 缺 track')
        code=view['track']
        entry=p['focus'].get(code,{})
        need(code.startswith('hair.') and 'path' in entry and code not in used,
             angle+' 的 track 要指向本视角独立测绘的 hair 子项')
        used.add(code)
        need(filled(view.get('coverage')),angle+' 说明左右区、发梢总数、交叠和看不见的段落')
        items=view['items']
        need(isinstance(items,dict) and items,angle+' 缺母束和分束')
        rows=describe(items,{k:v['path'] for k,v in items.items()},picture(entry['source']))
        identity=[(row['kind'],tuple(map(tuple,row['path']))) for row in rows.values()]
        need(len(set(identity))==len(identity),angle+' 有重复路径')
        seen={(entry['source'],kind,pts) for kind,pts in identity}
        need(not records.intersection(seen),angle+' 在同一张图上复用了另一视角的取样')
        records.update(seen)
        kinds.update(r['kind'] for r in rows.values())
        result[angle]=dict(track=code,items=rows)
    if spec['style']=='layered':
        need(kinds.intersection({'tip','hook'}),'分层造型需追到独立子梢或回钩')
        need(kinds.intersection({'gap','ridge','valley'}),'保留至少一条发间留白、亮脊或暗谷的实测')
    else:
        need(filled(spec.get('simple_reason')) and not kinds.intersection({'tip','hook'}),
             'simple 只用于确实没有可辨子梢的设计，补 simple_reason')
    return result


def _scaled(items,raw,mat,size):
    describe(items,raw,size)
    return describe(items,{k:cmp.register(mat,p) for k,p in raw.items()})


def compare(p,r,profiles,picture):
    """Persist correspondence and signal lost features even if the main outline improved."""
    spec=p['locks']['views']
    check=r.get('locks')
    need(isinstance(check,dict) and isinstance(check.get('views'),dict) and
         set(check['views'])==set(spec),'复测须保留全部视角')
    for view,group in spec.items():
        code=group['track']
        profile=profiles[code]
        items=group['items']
        u=profile['uncertainty_px']
        reference=describe(items,{k:v['path'] for k,v in items.items()})
        rows=check['views'][view]
        need(isinstance(rows,dict) and all(k in rows for k in cmp.PHASES),view+' 缺改前或改后路径')
        sample={k:_scaled(items,rows[k],profile['matrices'][k],picture(profile['images'][k]))
                for k in cmp.PHASES}
        old,new=sample['before'],sample['after']
        report=profile['locks']=dict(view=view,reference=reference,**sample,events=[],blockers=[])
        terminals=[key for key,f in reference.items() if f['kind'] in ('tip','hook','guide')]
        for i,key in enumerate(terminals):
            for other in terminals[:i]:
                def gap(frame):
                    return math.dist(frame[key]['path'][-1],frame[other]['path'][-1])
                if gap(reference)>2*u and gap(new)<=u:
                    report['blockers'].append(f'{view} 缺独立梢 {key} / {other}，复查合并和遮挡')
        for key,src in reference.items():
            after=new[key]
            facts={}
            for name in ('gap_px','width_px'):
                if name in src and src[name]>2*u and after[name]<=u:
                    report['blockers'].append(f'{view} {key} 的横宽或留白消失')
            if 'turn_deg' in src:
                angles=[m[key]['turn_deg'] for m in (reference,old,new)]
                if min(src['end_span_px'],after['end_span_px'])<=2*u:
                    facts['uncertain_tip_span_px']=[m[key]['end_span_px'] for m in (reference,old,new)]
                elif abs(math.remainder(angles[-1]-angles[0],360))>30:
                    facts['hook_deg' if src['kind']=='hook' else 'tip_turn_deg']=angles
            def residual(target):
                return [round(math.dist(a,b),3) for a,b in zip(src['path'],target[key]['path'])]
            prev,current=residual(old),residual(new)
            if max(current)>2*u or any(y>x+u for x,y in zip(prev,current)):
                facts.update(before_px=prev,after_px=current)
            if facts:
                report['events'].append(dict(focus=code,view_id=view,strand=key,**facts))
