"""Register three observations in the reference pixel frame, without mirroring."""
import math
from .observations import evidence_points

# Use these only for uninterrupted contours. Secondary points can be disjoint.
CURVES = {
    'head.cheek','head.mandible','head.vault','face.corner','eye.fissure','eye.upperlash',
    'eye.brow','hair.lock','hair.part','garment.hem','garment.collar'
}


def first_method(plate):
    return dict(plate=plate,focus='',application='',axis=[],landmarks=[],uncertainty_px=None)


def remeasure():
    return {name:dict(axis=[],path=[]) for name in ('before','after')}


def check_axis(axis,size):
    evidence_points(axis,size,'axis',False)
    if len(axis)!=2 or math.dist(*axis)<1:
        raise ValueError('axis 需两个相异的稳定锚点。方向和次序要在三图中一致。')


def segment_distance(a,b,p):
    x,y=b[0]-a[0],b[1]-a[1]
    d=x*x+y*y
    if d==0:
        return math.dist(p,a)
    t=max(0,min(1,((p[0]-a[0])*x+(p[1]-a[1])*y)/d))
    return math.hypot(p[0]-a[0]-x*t,p[1]-a[1]-y*t)


def shape_type(code,item):
    default='curve' if code in CURVES else 'points'
    kind=item.get('kind',default)
    if kind not in ('curve','points'):
        raise ValueError(code+' 的 kind 只接受 curve 或 points')
    if default=='curve' and kind=='points' and not str(item.get('occlusion','')).strip():
        raise ValueError(code+' 连续线改为分离点时注明遮挡或断口 occlusion')
    return kind


def trace(code,item,size):
    path=item['path']
    evidence_points(path,size,code,True)
    if shape_type(code,item)!='curve':
        return {}
    if len(path)<5:
        raise ValueError(code+' 需两段以上的形态变化。每段保留两端和中间实测点，遮挡处断开另记。')
    if any(a==b for a,b in zip(path,path[1:])):
        raise ValueError(code+' 连续路径中出现重复采样点')
    errors=[segment_distance(path[i-1],path[i+1],path[i]) for i in range(1,len(path)-1)]
    worst=max(range(len(errors)),key=errors.__getitem__)
    return dict(omit_index=worst+2,omit_error_px=round(errors[worst],4))


def calibrate(packet,size):
    method=packet['method']
    code=method['focus']
    entry=packet['focus'][code]
    check_axis(method['axis'],size)
    names=method['landmarks']
    if (not isinstance(names,list) or len(names)!=len(entry['path']) or
        not all(isinstance(s,str) and s.strip() for s in names) or len(set(names))!=len(names)):
        raise ValueError(code+' 在 method.landmarks 给每个复测点一个不同的名称或站位，按路径顺序。')
    tol=method['uncertainty_px']
    if type(tol) not in (int,float) or not math.isfinite(tol) or tol<=0:
        raise ValueError('用 uncertainty_px 写明实际读图误差，在 scale 解释分辨率和锚点依据')
    return trace(code,entry,size)


def transform(src,target):
    """SVG affine coefficients for translation, in-plane rotation and one scale."""
    (x,y),(u,v)=src
    (p,q),(r,s)=target
    a,b=u-x,v-y
    c,d=r-p,s-q
    det=a*a+b*b
    m=(a*c+b*d)/det
    n=(a*d-b*c)/det
    return [m,n,-n,m,p-m*x+n*y,q-n*x-m*y]


def register(matrix,pts):
    a,b,c,d,e,f=matrix
    return [[a*x+c*y+e,b*x+d*y+f] for x,y in pts]


def compare(p,r,dimensions):
    method=p['method']
    code=method['focus']
    original=p['focus'][code]
    path=original['path']
    aligned={}
    matrices={}
    for name in ('before','after'):
        entry=r['remeasure'][name]
        size=dimensions[name]
        check_axis(entry['axis'],size)
        trace(code,dict(original,path=entry['path']),size)
        if len(entry['path'])!=len(path):
            raise ValueError(code+' 在 '+name+' 需逐点对应原图的命名站位。不能跨过遮挡补点。')
        mat=matrices[name]=transform(entry['axis'],method['axis'])
        aligned[name]=register(mat,entry['path'])
    stations=[]
    for i,(x,y) in enumerate(path):
        record={'id':method['landmarks'][i]}
        for name in aligned:
            u,v=aligned[name][i]
            record[name]=dict(dx=round(u-x,3),dy=round(v-y,3),distance=round(math.hypot(u-x,v-y),3))
        record['change']=round(record['after']['distance']-record['before']['distance'],3)
        stations.append(record)
    threshold=method['uncertainty_px']
    return dict(focus=code,matrices=matrices,stations=stations,uncertainty_px=threshold,
                largest=max(stations,key=lambda z:z['after']['distance'])['id'],
                regressions=[v['id'] for v in stations if v['change']>threshold])
