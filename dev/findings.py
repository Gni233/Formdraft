"""Tie each exception to a measured fact, an alternate observation and a reviewer."""
import cw as c
from . import guided as g


def hotspots(w,k,record):
    report=g.load(w,record['folder']+'/report.json')['regions'][k]
    events={}
    for i,v in enumerate(report['alerts'],1):
        events['H%02d'%i]={f:v[f] for f in ('view','edge','section','kind','image_x_px','image_y_px',
                                              'turn_deg','delta_y') if f in v}
    return events


def deviations(profiles):
    events={}
    count=0
    pending=[]
    for code,profile in profiles.items():
        residual=[]
        for point in profile['stations']:
            if point['id'] in profile['regressions']:
                count+=1
                key='D%02d'%count
                events[key]=dict(focus=code,station=point['id'],before=point['before']['distance'],
                                 after=point['after']['distance'],change=point['change'],
                                 uncertainty=profile['uncertainty_px'])
            elif point['after']['distance']>2*profile['uncertainty_px']:
                residual.append(dict(station=point['id'],before=point['before']['distance'],
                                     **point['after']))
        if residual:
            # Preserve every affected station, review each feature's remaining gap together.
            peak=max(residual,key=lambda v:v['distance'])
            pending.append(dict(focus=code,station=peak['station'],after=peak['distance'],
                                uncertainty=profile['uncertainty_px'],remaining=residual))
    for i,event in enumerate(pending,1):
        events['G%02d'%i]=event
    # A short turn can disappear even when all positions pass. Keep this
    # independent of peak/rms and include the source uncertainty in the record.
    for key,prefix in (('edge','T'),('lid','L'),('locks','F'),('profile','P'),('fringe','B'),
                       ('flow','C'),('facial','M')):
        number=0
        for code,profile in profiles.items():
            for event in profile.get(key,{}).get('events',[]):
                number+=1
                events[prefix+'%02d'%number]=dict(focus=code,detail=event,
                                                 uncertainty=profile['uncertainty_px'])
    return events


def name(k,binding,events):
    return 'observations/findings/'+k+'-'+g.signature([binding,events])[:16]+'.json'


def open_sheet(w,k,binding,events):
    if not events:
        return None
    path=name(k,binding,events)
    if not (w/path).exists():
        todo={i:dict(measured=x,focus=x.get('focus',''),counter_view='',cause='',decision='')
              for i,x in events.items()}
        g.save(w,path,todo)
    return path


def verified(w,k,binding,events):
    if not events:
        return None
    path=name(k,binding,events)
    data=g.load(w,path)
    c.require(data.keys()==events.keys(),path+' 要处理本版全部转向、退步和残留偏差')
    focus=g.packet(w,k)['focus']
    findings=set()
    for i,x in events.items():
        answer=data[i]
        tag=path+' '+i
        c.require(answer['measured']==x,tag+' 不允许更改实测记录')
        g.textfields(answer,'focus cause decision counter_view',tag)
        code=answer['focus']
        c.require(code in focus and 'absent' not in focus[code] and code==x.get('focus',code),
                  tag+' 应对应本项的实际测绘子项')
        alternate=answer['counter_view']
        if 'view' in x:
            allowed=g.stages.VIEWS
            if alternate in g.stages.OPPOSITE:
                allowed=g.stages.requested(g.load(w,'forms.json')[k])
            c.require(alternate in allowed and alternate!=x['view'],tag+' 需另一方向的实际灰模核对')
            c.require(answer['decision'] in ('reference','design','boundary','occlusion'),
                      tag+' 需核实参考走向、设计依据、开边或遮挡。需返工时不可采用。')
        else:
            c.require(alternate==g.load(w,'review.json')['items'][k]['other_view'],tag+' 必须引用本次反证视图')
            c.require(answer['decision'] in ('projection','occlusion','tradeoff'),
                      tag+' 需查明视角、遮挡或具体保护项取舍。缺陷未修不可采用。')
        cause=answer['cause'].strip()
        c.require(cause not in findings and cause.casefold() not in ('正常','没问题','可接受','通过','无异常','fine','normal'),
                  tag+' 逐点说明原图、转面或保护项证据，不能只报结论')
        findings.add(cause)
    return g.signature(data)
