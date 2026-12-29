"""Measure a projected side outline. Never infer the hidden support surface."""
import math

CODE = 'body.bust.front'  # forward edge in a side view, not a frontal view
LEVELS = tuple(i/8 for i in range(1,8))


def template():
    return dict(facing='', extent='', upper='', lower='', support='')


def need(ok,why):
    if not ok:
        raise ValueError(CODE+' '+why+' 见 PROFILES.md。')


def cut(line,y):
    """One x on one continuous path. No extrapolation or arbitrary overhang choice."""
    xs=[]
    for (x0,y0),(x1,y1) in zip(line,line[1:]):
        if min(y0,y1)<=y<=max(y0,y1):
            if y1==y0:
                return None
            xs.append(x0+(x1-x0)*(y-y0)/(y1-y0))
    if not xs or max(xs)-min(xs)>1.e-6:
        return None
    return sum(xs)/len(xs)


def run_at_front(line,sign,error):
    """Connected component within error of the most forward sampled station."""
    xs=[x*sign for x,_ in line]
    peak=xs.index(max(xs))
    threshold=xs[peak]-error

    def cross(step):
        i=peak
        while 0<=i+step<len(xs):
            j=i+step
            if xs[j]<threshold:
                t=(xs[i]-threshold)/(xs[i]-xs[j])
                return line[i][1]+t*(line[j][1]-line[i][1])
            i=j
        return None
    a,b=cross(-1),cross(1)
    width=b-a if a is not None and b is not None and b>a else None
    count=sum(x>=threshold and (i==0 or xs[i-1]<threshold) for i,x in enumerate(xs))
    return dict(peak=peak+1,point=line[peak],start_y=a,end_y=b,
                near_px=width if count==1 else None,components=count)


def read(entry,line,error,*,source=True):
    spec=entry.get('profile')
    need(isinstance(spec,dict) and spec.get('facing') in ('left','right'),
         '在 profile.facing 标出正侧图朝画左 left 或朝画右 right')
    need(spec.get('extent') in ('full','fragment'),'用 full 标完整段，遮挡用 fragment 只读连续露出的一段')
    need(all(isinstance(spec.get(k),str) and spec[k].strip() for k in ('upper','lower','support')),
         '交代上接点 upper、下接点 lower、外缘与支撑面关系 support')
    out=dict(facing=spec['facing'],extent=spec['extent'],layer=entry['arc']['layer'])
    if spec['extent']=='fragment':
        need(str(entry.get('occlusion') or '').strip(),'遮挡处断线，在 occlusion 说明未见的范围')
        return out
    (x0,y0),(x1,y1)=line[0],line[-1]
    height=y1-y0
    need(height>0,'从上胸起向下记录到胸下或腰封，沿图像自上而下')
    if source:
        need(height>=4*error,'全段高度接近误差，换清晰来源或记录片段与未知')
        if height>=16*error:
            need(len(set(map(tuple,line)))>=9 and
                 max(abs(b[1]-a[1]) for a,b in zip(line,line[1:]))<=.24*height,
                 '上段、前缘、下弧与收口分别实测，至少九站，竖向不能跳过近四分之一')
    sign=-1 if spec['facing']=='left' else 1
    support=run_at_front(line,sign,error)
    rows=[]
    for t in LEVELS:
        y=y0+t*height
        x=cut(line,y)
        chord=x0+t*(x1-x0)
        rows.append(dict(at=t,y=y,x=x,chord=chord,
                         projection_px=None if x is None else round(sign*(x-chord),4)))
    # Tangents are finite chords over one quarter. They are stable on pixel art.
    def direction(a,b):
        if a[0] is None or b[0] is None:
            return None
        return round(math.degrees(math.atan2(sign*(b[0]-a[0]),b[1]-a[1])),2)
    return dict(out,**support,height_px=height,rows=rows,
                forward_px=round(sign*(support['point'][0]-x1),4),
                rise_deg=direction(line[0],(rows[1]['x'],rows[1]['y'])),
                return_deg=direction((rows[-2]['x'],rows[-2]['y']),line[-1]))


def compare(entry,aligned,error):
    tracks=dict(reference=entry['path'],**aligned)
    report={k:read(entry,line,error,source=k=='reference') for k,line in tracks.items()}
    events=report['events']=[]
    src=report['reference']
    if src['extent']!='full':
        return report
    # Two different diagnostics. Registered positions retain drift, relative
    # chord depths isolate a change in shape when endpoints or height moved.
    sign=-1 if src['facing']=='left' else 1
    for k,line in aligned.items():
        field=report[k]
        for row,ref in zip(field['rows'],src['rows']):
            x=cut(line,ref['y'])
            row['fixed_y_dx']=None if x is None or ref['x'] is None else round(sign*(x-ref['x']),4)
            a,b=ref['projection_px'],row['projection_px']
            row['shape_dx']=None if None in (a,b) else round(b-a,4)
    last=report['after']
    change=[r['shape_dx'] for r in last['rows']]
    # Directional bias is easy to miss when averaging absolute point distances.
    sustained=any(all(v is not None and sign*v>error for v in change[i:i+3])
                  for i in range(len(change)-2) for sign in (1,-1))
    if sustained or any(v is not None and abs(v)>2*error for v in change):
        events.append(dict(check='上坡与下弧相对端点连线的前出量',at=list(LEVELS),after_delta_px=change,
                           sustained=sustained,before_delta_px=[r['shape_dx'] for r in report['before']['rows']]))
    widths=[report[k]['near_px'] for k in tracks]
    if widths[0] is not None and (widths[-1] is None or
                                 abs(widths[-1]-widths[0])>max(2*error,.35*widths[0])):
        events.append(dict(check='最前段的连续高度，核实平段是否变尖或被附属物打断',
                           band_px=error,heights_px=widths))
    lost=[r['at'] for a,r in zip(src['rows'],last['rows']) if a['x'] is not None and r['x'] is None]
    if lost:
        events.append(dict(check='同一高度出现多个交点，检查折回与遮挡',at=lost))
    return report
