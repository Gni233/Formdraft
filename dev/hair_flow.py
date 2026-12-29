"""Read the visible crown in bands. Keep outer width and internal flow separate."""
from .observations import evidence_points

CODE='hair.crown'


def template():
    return dict(rows=[],lines={},visibility='',readings={})


def need(ok,why):
    if not ok:
        raise ValueError(CODE+' '+why+' 见 PROFILES.md。')


def filled(s):
    return isinstance(s,str) and bool(s.strip())


def read(entry,path,u,source=True):
    spec=entry.get('bands')
    need(isinstance(spec,dict) and filled(spec.get('visibility')),'标清发箍、耳饰、遮挡、暗谷和隐段')
    lines=spec.get('lines')
    need(isinstance(lines,dict) and not {'left','right'} & lines.keys() and
         all(filled(k) and filled(v) for k,v in lines.items()),
         '给每条主分界编号并指明起收、层序及成因。没有可辨分界时留空')
    bands=spec.get('rows')
    need(isinstance(bands,list) and len(bands)>=3,'在发顶、向外展开段与近颞侧取不同高度')
    taken=set()
    rows=[]
    for band in bands:
        need(isinstance(band,dict) and set(band)<={'left','right',*lines},'站位须为 left、right 或已命名的主线')
        seen={}
        for name,j in band.items():
            need(type(j) is int and 1<=j<=len(path) and j not in taken,'每个站位用一次，从 1 起。被遮处省略该键')
            taken.add(j)
            seen[name]=path[j-1]
        need({'left','right'} & seen.keys(),'每一行至少有一侧可见外缘')
        yy=[pt[1] for pt in seen.values()]
        width=None
        if 'left' in seen and 'right' in seen:
            width=seen['right'][0]-seen['left'][0]
            need(width>0,'画左与画右不可互换')
        if source:
            need(max(yy)-min(yy)<=u,'原图同一行的各点需在同高误差内')
            need(all(('left' not in seen or seen['left'][0]<seen[k][0]) and
                     ('right' not in seen or seen[k][0]<seen['right'][0])
                     for k in lines if k in seen),'分界须在左右发缘内。分界进入外轮廓时停止内部计线')
            need(len({tuple(pt) for pt in seen.values()})==len(seen),'同一站只能对应一条可辨分界，重合处留空')
        rows.append(dict(y=sum(yy)/len(yy),width=width,points=seen))
    need(taken==set(range(1,len(path)+1)),'有点未列入 bands.rows')
    if source:
        span=rows[-1]['y']-rows[0]['y']
        gaps=[b['y']-a['y'] for a,b in zip(rows,rows[1:])]
        need(min(gaps)>0 and span>=4*u,'从上向下取不同高度，短于读图误差的段落单独说明')
        if span>=12*u:
            need(len(rows)>=7 and max(gaps)<=span*.25,'上半头连续跨层读宽，至少七行，单步至多跨四分之一')
        need(all(sum(key in row['points'] for row in rows)>=2 for key in lines),'每条主线至少实见两次，短划另立子项')
    return rows


def extras(sample,size):
    value=sample.get('extra_lines')
    need(isinstance(value,dict),'请从实物反查额顶多出的线，在 extra_lines 按编号写出，确认无多线才用空对象')
    out={}
    for key,row in value.items():
        need(filled(key) and isinstance(row,dict) and filled(row.get('owner')),'每条多线要找到对应束、描边、色块或未知成因')
        evidence_points(row.get('path'),size,key,True)
        out[key]=row
    return out


def compare(entry,aligned,error,samples,sizes,matrices):
    from .comparison import register
    frames=dict(reference=entry['path'],**aligned)
    curves={key:read(entry,points,error,key=='reference') for key,points in frames.items()}
    extra={}
    events=[]
    for key in aligned:
        extra[key]={name:dict(owner=item['owner'],path=register(matrices[key],item['path']))
                    for name,item in extras(samples[key],sizes[key]).items()}
    if extra['after']:
        events.append(dict(check='额顶实物增加的线，分别查造型和描边',owners={k:v['owner'] for k,v in extra['after'].items()}))
    skew=[]
    widths=[]
    for i,(ref,current) in enumerate(zip(curves['reference'],curves['after']),1):
        ys=[q[1] for q in current['points'].values()]
        if max(ys)-min(ys)>error or abs(ref['y']-current['y'])>error:
            skew.append(i)
        widths.append(None if ref['width'] is None else round(current['width']-ref['width'],3))
    if skew:
        events.append(dict(check='复核同高横切。斜切和上下错站会改变两侧宽差',rows=skew))
    if any(all(dx is not None and dx*sign>error for dx in widths[i:i+3])
           for sign in (-1,1) for i in range(len(widths)-2)):
        events.append(dict(check='三层以上总宽同向偏移，核对展开位置与侧缘回收',width_delta_px=widths))
    for name in ('left','right',*entry['bands']['lines']):
        values=[]
        for a,b,c in zip(curves['reference'],curves['before'],curves['after']):
            if name not in a['points']:
                values.append(None)
                continue
            x=a['points'][name][0]
            values.append([round(q['points'][name][0]-x,3) for q in (b,c)])
        if any(all(r is not None and r[1]*sign>error for r in values[i:i+3])
               for sign in (-1,1) for i in range(len(values)-2)):
            events.append(dict(check='同向连偏，分开外缘和内分界',line=name,dx_px=values))
    return dict(curves=curves,extra=extra,events=events)
