"""Measure forelocks separately from the face opening or overall hair silhouette."""
import math

FRONT='hair.fringe'
SIDE=FRONT+'.side'
CODES={FRONT:'front',SIDE:'side'}


def template():
    return dict(strands={},windows={},light='',occlusion='')


def need(check,why):
    if not check:
        raise ValueError('hair.fringe '+why+' 见 PROFILES.md。')


def named(value):
    return isinstance(value,str) and bool(value.strip())


def inventory(p,three):
    """Bind each visible fringe tip to the same-view physical inventory."""
    for code,angle in CODES.items():
        if angle=='side' and not three and code not in p['focus']:
            continue
        need(code in p['focus'],code+' 按该视图单列额发，确实没有时标来源与 absent')
        e=p['focus'][code]
        view=p['locks']['views'].get(angle)
        if not view:
            need('absent' in e,angle+' 缺该视角发束清点')
            continue
        items=view['items']
        marked={k for k,v in items.items() if v.get('fringe') is True}
        need(all(type(v.get('fringe',False)) is bool for v in items.values()),'清点中的 fringe 用布尔值')
        if 'absent' in e:
            need(not marked,angle+' 额发已标在清点里，不可再填缺席')
            continue
        spec=e.get('fringe') or {}
        need(bool(marked) and isinstance(spec,dict) and isinstance(spec.get('strands'),dict)
             and set(spec['strands'])==marked,angle+' 每个额前梢在 locks 对应项标 fringe=true，逐一沿用同名编号')
        same=e['source']==p['focus'][view['track']]['source']
        err=e.get('registration',{}).get('uncertainty_px',p['method'].get('uncertainty_px'))
        for k in marked:
            need(items[k]['kind'] in ('tip','hook','guide'),k+' 必须是有梢的束，留白另量')
            data=spec['strands'][k]
            need(isinstance(data,dict) and type(data.get('tip')) is int and 1<=data['tip']<=len(e['path']),
                 k+' 标明额前梢末次可见点的编号 tip')
            if same:
                need(math.dist(items[k]['path'][-1],e['path'][data['tip']-1])<=2*err,
                     k+' 同一原图的微测梢点与清点末站不一致')


def read(entry,path,error,*,source=True):
    spec=entry.get('fringe')
    need(isinstance(spec,dict) and isinstance(spec.get('strands'),dict) and spec['strands'],
         '按锁定的视角量额前主束、分梢，不用发窗总宽代替')
    need(named(spec.get('light')),'说明亮带、暗谷与实缝怎样辨认')
    windows=spec.get('windows')
    need(isinstance(windows,dict) and (windows or named(spec.get('occlusion'))),
         '在眉上、眼高复查束间负形。没有可见缝时注明遮挡或连续实边')
    used=set()
    def station(i):
        need(type(i) is int and 1<=i<=len(path),'微测 station 从 1 起，指向本视图 path 中的点')
        used.add(i)
        return path[i-1]
    def pair(indices):
        need(isinstance(indices,list) and len(indices)==2 and indices[0]!=indices[1],
             '截线需左右两个独立测点，同位置的闭缝也用不同编号')
        return [station(i) for i in indices]
    out=dict(strands={},windows={})
    tips=set()
    seen=set()
    for key,item in spec['strands'].items():
        need(named(key) and isinstance(item,dict), '逐束填编号及其截线')
        ids=item.get('cuts')
        limited=named(item.get('limit'))
        need(isinstance(ids,list) and (len(ids)==2 or (len(ids)<2 and limited)),
             key+' 给出上段、近梢两次横切，遮挡或分辨率有限时注明 limit')
        tip=station(item.get('tip'))
        if source:
            need(tuple(tip) not in tips,key+' 与另一束同一端点，先查并束或遮挡')
            tips.add(tuple(tip))
        split=station(item['split']) if item.get('split') is not None else None
        need(split is not None or limited,key+' 记录分叉起点 split，无可见分叉时说明是否独立或受遮')
        cuts=[pair(cut) for cut in ids]
        centers=[[(a+b)/2 for a,b in zip(*cut)] for cut in cuts]
        widths=[round(math.dist(*cut),4) for cut in cuts]
        if source:
            for cut in cuts:
                signature=frozenset(map(tuple,cut))
                need(len(signature)==2 and signature not in seen,key+' 每束在两个层位独立量宽')
                seen.add(signature)
            if len(cuts)==2:
                need(math.dist(*centers)>error,key+' 两道截线重合或间隔在误差内')
                need(math.dist(centers[0],tip)>math.dist(centers[1],tip) or limited,
                     key+' 先量上段，再量近梢。若为回钩，写明 limit 与转向依据')
            if split is not None:
                need(math.dist(split,tip)>error or limited,key+' 分叉与收尾难以分辨时请写明 limit')
        vec=[a-b for a,b in zip(tip,centers[-1])] if cuts else None
        heading=round(math.degrees(math.atan2(*vec)),2) if vec and math.hypot(*vec)>error else None
        out['strands'][key]=dict(tip=tip,split=split,cuts=cuts,centers=centers,widths_px=widths,
                                  split_length_px=round(math.dist(split,tip),4) if split else None,
                                  heading_deg=heading,limit=item.get('limit'))
    for key,indices in windows.items():
        need(named(key) and isinstance(indices,list) and len(indices)>=2,key+' 在眉上和近眼至少各给一条截线')
        cuts=[pair(row) for row in indices]
        ys=[sum(p[1] for p in row)*.5 for row in cuts]
        need(all(abs(b[1]-a[1])<=error and b[0]>=a[0] for a,b in cuts),
             key+' 留白横线同高度按画左、画右记录。没有空隙时落在同一交界点')
        if source:
            need(all(b-a>error for a,b in zip(ys,ys[1:])),key+' 留白从上到下，分开眉上和近眼高度')
        out['windows'][key]=dict(cuts=cuts,widths_px=[round(b[0]-a[0],4) for a,b in cuts],ys=ys)
    need(used==set(range(1,len(path)+1)),'存在没有绑定到额梢或留白的点，另起独立子项')
    return out


def compare(entry,aligned,error):
    tracks=dict(reference=entry['path'],**aligned)
    report={k:read(entry,line,error,source=k=='reference') for k,line in tracks.items()}
    events=report['events']=[]
    for region in ('strands','windows'):
        for key in report['reference'][region]:
            rows=[report[k][region][key] for k in tracks]
            changes={}
            for j,(a,b,c) in enumerate(zip(*(row['widths_px'] for row in rows)),1):
                if abs(a-c)>2*error or (min(a,c)<=error and max(a,c)>2*error):
                    changes['width_%i_px'%j]=[a,b,c]
            if region=='windows':
                if any(abs(a-b)>error for a,b in zip(rows[0]['ys'],rows[2]['ys'])):
                    changes['height_px']=[row['ys'] for row in rows]
            else:
                angles=[row['heading_deg'] for row in rows]
                if angles[0] is not None and (angles[-1] is None or abs(math.remainder(angles[0]-angles[-1],360))>25):
                    changes['heading_deg']=angles
                lengths=[row['split_length_px'] for row in rows]
                if lengths[0] is not None and abs(lengths[-1]-lengths[0])>2*error:
                    changes['split_length_px']=lengths
            if changes:
                events.append(dict(region=region,item=key,changes=changes))
    return report
