"""Pair structure in a head frame independent of both eyes. +Z up."""
import math
import re

PAIRS = ('pupil','inner','outer')
TITLES = ('瞳心','内眦','外眦')
# An assembly tolerance for the neutral rig, not a population norm.
NATIVE_LIMIT_DEG = 0.5


ROWS={'brow':2,'nose':1,'mouth':2,'chin':1,'cheek':2}
GRID_TITLES={'brow':'眉峰','nose':'鼻尖','mouth':'口角','chin':'颏底','cheek':'颊缘'}


def grid_template():
    return {key:[[] for i in range(n)] for key,n in ROWS.items()}


def grid(sample,axis,size,scale=1.):
    """Record adjacent rows in the eye image. Do not level expressive features."""
    g=sample.get('grid')
    need(isinstance(g,dict) and set(g)==set(ROWS),'在同一正脸图填 grid 的眉、鼻、口、颏和颊宽。见 EYES.md。')
    (x,y),(x1,y1)=axis
    length=math.dist(*axis)
    need(length>0,'中轴不能退化')
    tx,ty=(x1-x)/length,(y1-y)/length
    def local(t):
        a,b=t[0]-x,t[1]-y
        return [round((a*ty-b*tx)*scale,4),round((a*tx+b*ty)*scale,4)]
    def read(t,label):
        if isinstance(t,dict):
            note=t.get('hidden')
            need(isinstance(note,str) and len(note.strip())>=2,label+' 说明被挡位置或设计省略原因')
            return dict(hidden=note)
        need(point(t,2) and all(0<=v<n for v,n in zip(t,size)),label+' 缺图内点。遮挡时在该点写 {"hidden":"原因"}')
        return local(t)
    def row(pts):
        valid=[pt for pt in pts if isinstance(pt,list)]
        if len(valid)==2:
            need(valid[0][0]<valid[1][0],'成对横排点按画左和画右排序')
        return dict(points=pts,mid_y=round(sum(pt[1] for pt in valid)/len(valid),4) if valid else None,
                    rise=round(valid[0][1]-valid[1][1],4) if len(valid)==2 else None)
    result={k:row([local(p) for p in pts]) for k,pts in pairs(sample['path']).items()}
    for k,n in ROWS.items():
        need(isinstance(g[k],list) and len(g[k])==n,f'grid.{k} 逐点填写 {n} 项')
        result[k]=row([read(pt,'grid.'+k) for pt in g[k]])
    ey=result['pupil']['mid_y']
    my=result['mouth']['mid_y']
    cy=result['chin']['mid_y']
    need(my is None or my>ey,'口角应低于眼，核对中轴和朝向')
    need(cy is None or cy>(my if my is not None else ey),'颏底应低于口眼')
    need(any(result[k]['mid_y'] is not None for k in ('chin','mouth','nose','cheek','brow')),
         '正脸图还需能看见其他五官或头形。另选同一张可辨方向的正面图')
    return result


def policy():
    return dict(mode='level',roll_evidence='',neutral_construction='',brief_quote='',
                target_deg=dict.fromkeys(PAIRS,0))


def selection():
    return {k:[dict(object='',vertices=[]) for _ in range(2)] for k in PAIRS}


def need(ok, msg):
    if not ok:
        raise ValueError('eye.axis '+msg)


def finite(x):
    return type(x) in (int,float) and math.isfinite(x)


def point(p,n):
    return isinstance(p,(list,tuple)) and len(p)==n and all(finite(x) for x in p)


def validate(spec, brief):
    need(isinstance(spec,dict) and spec.get('mode') in ('level','intentional'),
         '默认 level。先区分画面旋转和建模高度，明确的不对称设计才用 intentional。见 EYES.md。')
    for key in ('roll_evidence','neutral_construction'):
        need(isinstance(spec.get(key),str) and spec[key].strip(),
             '在 '+key+' 记录独立头中轴、别处横线与眼区冲突的判断，写清中性位如何共用高度。')
    angles=spec.get('target_deg')
    need(isinstance(angles,dict) and set(angles)==set(PAIRS) and
         all(finite(v) and abs(v)<90 for v in angles.values()), '给出三对中性侧倾目标，单位度。')
    if spec['mode']=='level':
        need(all(v==0 for v in angles.values()), 'level 按每对同高构造。不要把画面眼线写入静置网格。')
    else:
        quote=spec.get('brief_quote')
        need(isinstance(quote,str) and quote.strip() and quote in brief and
             re.search(r'高低眼|不等高|一高一低|不对称|非对称|眼位高低|asymmetr|uneven eyes',quote,re.I),
             '保留结构性眼位高差须引用明确的委托短句。头倾、神态和未证差异用姿态或可关闭的形态层表达。')


def pairs(path):
    need(isinstance(path,list) and len(path)==6 and all(point(p,2) for p in path),
         '近正面六点依次为画左瞳、画右瞳、左内眦、右内眦、左外眦、右外眦。')
    return {k:path[2*i:2*i+2] for i,k in enumerate(PAIRS)}


def measure(path,axis,targets,*,source_error=0.,neutral=False):
    """Positive angles rise to screen right. Axis goes forehead to chin."""
    anchors=pairs(path)
    (x,y),(u,v)=axis
    h=math.hypot(u-x,v-y)
    need(h>0 and v-y>abs(u-x),'用独立于眼部的上、下中线点为 AB，选近正面，C 在中线外。')
    tx,ty=(u-x)/h,(v-y)/h
    projected={k:[((i-x)*ty-(j-y)*tx,(i-x)*tx+(j-y)*ty) for i,j in group]
               for k,group in anchors.items()}
    p,i,o=(projected[k] for k in PAIRS)
    need(o[0][0]<p[0][0]<i[0][0]<i[1][0]<p[1][0]<o[1][0],
         '核查画面左右和同名点次序。用正面平视，不用斜视和眨眼帧定形。')
    need(i[0][0]<0<i[1][0],'头中轴应从两内眦间通过，重选独立标记。')
    result={}
    for key,((a,b),(c,d)) in projected.items():
        run,rise=c-a,b-d
        span=math.hypot(run,rise)
        angle=math.degrees(math.atan2(rise,run))
        if neutral:
            need(min(h,span)>=32,'复测分辨率不足。中线长度和三对横距各至少 32 像素，直接输出大图。')
        noise=math.degrees(math.asin(min(1.,2*source_error/span))+math.asin(min(1.,2*source_error/h)))
        limit=NATIVE_LIMIT_DEG+noise
        result[key]=dict(screen_rise=round(anchors[key][0][1]-anchors[key][1][1],4),
                         local_rise=round(rise,4),run=round(run,4),angle_deg=round(angle,4),
                         aim_deg=targets[key],limit_deg=round(limit,4),
                         conflict=abs(angle-targets[key])>limit)
    return result


def source(entry,method):
    return measure(entry['path'],method['axis'],entry['alignment']['target_deg'],
                   source_error=method['uncertainty_px'])


def labels(report):
    return '，'.join(f'{title} {report[k]["angle_deg"]:+.2f}°' for k,title in zip(PAIRS,TITLES))


def checked(report,where):
    failures=[t for k,t in zip(PAIRS,TITLES) if report[k]['conflict']]
    if failures:
        raise ValueError(f'{where} 中性眼位偏离目标（{"、".join(failures)}）。{labels(report)}。'
                         '先核实头坐标、眦点和相机，再把支承、双瞳、眼睑和眉睫一起校正。见 EYES.md。')


def native(data,face,spec):
    """Use evaluated head coordinates, without eye-derived roll compensation."""
    need(isinstance(data,dict) and set(data)==set(PAIRS),'缺原生双眼三对锚点。重新 inspect-form。')
    path=[]
    lo,hi=face['bounds']
    for k in PAIRS:
        v=data[k]
        need(isinstance(v,list) and len(v)==2 and all(point(p,3) for p in v),'原生眼位记录不完整。')
        for x,y,z in v:
            need(lo[0]<x<hi[0] and lo[2]<z<hi[2],'眼点落在头部边界外。')
            path.append([x,-z])
    centre=(lo[0]+hi[0])*.5
    h=hi[2]-lo[2]
    need(abs((path[0][1]+path[1][1])*.5+face['eye_z'])<h*.09,
         '眼高与灰模基准相差超过头高 9%，核对局部坐标及取点。')
    return measure(path,[[centre,0.],[centre,h]],spec['target_deg'])


def construction(path,axis,targets):
    """Keep each pair's midpoint and transverse span. Angles refer to the head."""
    (x,y),(u,v)=axis
    h=math.hypot(u-x,v-y)
    tx,ty=(u-x)/h,(v-y)/h
    proposal={}
    for k,((a,b),(c,d)) in pairs(path).items():
        run=(c-a)*ty-(d-b)*tx
        shift=((d-b)*ty+(c-a)*tx + run*math.tan(math.radians(targets[k])))*.5
        proposal[k]=[[a+tx*shift,b+ty*shift],[c-tx*shift,d-ty*shift]]
    return proposal
