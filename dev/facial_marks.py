"""Paired lash returns, mouth aperture and visible tooth band in the same image plane.

A measured ink junction, a visible canthus and the end of the sclera can be
three different points. No conversion to a hidden mesh dimension is implied.
"""
import math

EYES=('eye.lateral.left','eye.lateral.right')
TEETH='face.teeth'
RIM='face.corner'
TITLES={EYES[0]:('画左外眦   /   睫毛转折与回收','Left outer lash and return'),
        EYES[1]:('画右外眦   /   睫毛转折与回收','Right outer lash and return'),
        TEETH:('牙弓   /   可见齿白占口宽','Visible tooth band and aperture'),
        RIM:('上口缘   /   横向弧度和两端过渡','Upper mouth contour and corners')}


def template():
    return dict(mode='',evidence='')


def need(ok,code,msg):
    if not ok:
        raise ValueError(code+' '+msg+' 见 FACIAL.md。')


def frame(a,b,code):
    length=math.dist(a,b)
    need(length>1.e-8,code,'两个端点重合，请复查遮挡与可见范围')
    ux,uy=(b[0]-a[0])/length,(b[1]-a[1])/length
    def local(pt):
        x,y=pt[0]-a[0],pt[1]-a[1]
        return ((x*ux+y*uy)/length,y*ux-x*uy)
    return length,local


def mouth_pair(views):
    """An ink edge, an aperture and a tooth strip must use the same visible corners."""
    if not {RIM,TEETH}<=views.keys():
        return
    rim,teeth=(views[k][0] for k in (RIM,TEETH))
    if (rim.get('occlusion') or rim.get('kind')=='points' or
        teeth['detail']['mode']=='fragment' or rim['source']!=teeth['source']):
        return
    err=max(views[k][1] for k in (RIM,TEETH))
    need(all(math.dist(rim['path'][i],teeth['path'][j])<=err
             for i,j in ((0,0),(-1,1))),TEETH,'同一张图的口角须与上口缘起止处一致，不能以齿白两端代替口角')


def read(code,entry,pts,err,source=True):
    if code==RIM:
        # The directed lip chord is independent of the camera's roll.
        if entry.get('kind')=='points' or entry.get('occlusion'):
            return dict(mode='fragment')
        span,project=frame(pts[0],pts[-1],code)
        samples=[project(pt) for pt in pts]
        heights=[round(-d,4) for _,d in samples]
        us=[round(u,5) for u,_ in samples]
        if source:
            need(pts[0][0]<pts[-1][0] and span>2*err,code,'从画左口角到画右口角，单侧遮挡请标 occlusion')
            need(all(any(lo<=u<=hi for u in us) for lo,hi in
                     ((.10,.36),(.38,.62),(.64,.90))),code,'在两角之间分别记录上口缘左肩、中段和右肩')
            need(all((s-t)*span<=err for s,t in zip(us,us[1:])),code,'沿上口缘次序采点，不要混入齿白或下唇边')
        middle=min(range(len(us)),key=lambda j:abs(us[j]-.5))
        shoulders=[min(range(len(us)),key=lambda i:abs(us[i]-u)) for u in (.25,.75)]
        a,b=shoulders
        dip=None
        if a<middle<b and us[b]-us[a]>1.e-7:
            t=(us[middle]-us[a])/(us[b]-us[a])
            dip=round(heights[middle]-((1-t)*heights[a]+t*heights[b]),4)
        return dict(mode='rim',span_px=span,heights_px=heights,u=us,
                    middle_px=heights[middle],relative_middle_px=dip)
    spec=entry.get('detail')
    need(isinstance(spec,dict) and isinstance(spec.get('evidence'),str) and
         len(spec['evidence'].strip())>=2,code,'给出证据、画法和不可辨处')
    mode=spec.get('mode')
    if code in EYES:
        need(mode in ('band','stroke','gap','natural'),code,'标明成带、短笔、断口或自然外眦')
        if mode!='band':
            need(len(pts)>=3,code,'区分上方终点、眦点和下方终点')
            sign=1 if code==EYES[0] else -1
            return dict(mode=mode,span_px=math.dist(pts[0],pts[2]),
                        inward_px=round(sign*(pts[2][0]-pts[0][0]),4),drop_px=round(pts[2][1]-pts[0][1],4))
        need(len(pts)==9,code,'依次取上睫外挑端、眼白外端、下笔收尖处，再量近根、中段和近尾三对笔画边缘')
        cuts=[pts[i:i+2] for i in range(3,9,2)]
        widths=[round(math.dist(*pair),4) for pair in cuts]
        centers=[[(a+b)/2 for a,b in zip(*pair)] for pair in cuts]
        if source:
            need(min(widths)>0 and len({tuple(c) for c in centers})==3 and
                 math.dist(centers[0],centers[-1])>err,code,'三道截线须沿收笔方向分开，无法分辨可用 stroke 说明')
            ds=[math.dist(q,pts[2]) for q in centers]
            need(ds[0]>ds[1]>ds[2],code,'按从外挑到回收的顺序取样')
        # Positive excursion means the lower stroke ends inward on either eye.
        sign=1 if code==EYES[0] else -1
        u,v=sign*(pts[2][0]-pts[0][0]),pts[2][1]-pts[0][1]
        return dict(mode=mode,widths_px=widths,centers=centers,
                    inward_px=round(u,4),drop_px=round(v,4),span_px=math.hypot(u,v),
                    return_deg=round(math.degrees(math.atan2(u,v)),2))
    need(code==TEETH and mode in ('strip','sliver','fragment'),code,'可见带用 strip，薄到一两行用 sliver，受遮用 fragment')
    if mode=='fragment':
        need(str(entry.get('occlusion') or '').strip(),code,'注明齿白哪一端看不到，保留可见段')
        return dict(mode=mode)
    need(len(pts)==(10 if mode=='strip' else 5),code,'口角两端、齿白两端，再取左中右三对上下缘，极薄处只取中点')
    width,project=frame(pts[0],pts[1],code)
    left,right=(project(q)[0] for q in pts[2:4])
    if source:
        need(pts[0][0]<pts[1][0] and width>2*err and -err/width<=left<right<=1+err/width,
             code,'沿口角连线按画左、画右取齿白可见端点')
    ratio=right-left
    data=dict(mode=mode,span_px=width,ratio=round(ratio,5),width_px=round(ratio*width,4),
              gaps_px=[round(width*left,4),round(width*(1-right),4)])
    if mode=='strip':
        sections=[(project(pts[i]),project(pts[i+1])) for i in (4,6,8)]
        if source:
            x=[.5*(a[0]+b[0]) for a,b in sections]
            need(left<=x[0]<x[1]<x[2]<=right and all(0<b[1]-a[1] and abs(a[0]-b[0])*width<=err
                  for a,b in sections),code,'左中右三处垂直口角连线，自上缘量至下缘')
            need(x[0]<=left+ratio*.4 and left+ratio*.3<=x[1]<=right-ratio*.3 and x[2]>=right-ratio*.4,
                 code,'三道截线要覆盖齿白两侧和中段')
        data['heights_px']=[round(b[1]-a[1],4) for a,b in sections]
    elif source:
        need(left<project(pts[4])[0]<right,code,'薄带中点需落在可见两端之间')
    return data


def compare(code,entry,aligned,err):
    stages=dict(reference=entry['path'],**aligned)
    out={k:read(code,entry,v,err,k=='reference') for k,v in stages.items()}
    events=out['events']=[]
    ref,after=out['reference'],out['after']
    def alert(label,key):
        events.append(dict(check=label,**{name:out[name][key] for name in stages}))
    if ref['mode']=='band':
        if any(abs(a-b)>err for a,b in zip(ref['widths_px'],after['widths_px'])):
            alert('外眦回收笔根、中、尾宽度','widths_px')
        if abs((ref['widths_px'][0]-ref['widths_px'][-1])-
               (after['widths_px'][0]-after['widths_px'][-1]))>err:
            alert('外眦根尾宽差，检查收尖是否丢失','widths_px')
    if code in EYES:
        for key,label in [('inward_px','收笔内移'),('drop_px','收笔下降')]:
            if abs(ref[key]-after[key])>err:
                alert(label,key)
    elif ref['mode']=='rim':
        if any(abs(a-b)>err for a,b in zip(ref['heights_px'],after['heights_px'])):
            alert('上口缘相对口角弦的拱高','heights_px')
        a,b=ref['relative_middle_px'],after['relative_middle_px']
        if a is not None and (b is None or abs(a-b)>err):
            alert('中央与左右肩的相对拱高','relative_middle_px')
    elif ref['mode'] in ('sliver','strip'):
        if abs(ref['ratio']-after['ratio'])*ref['span_px']>err:
            alert('可见齿白占口宽，核对左右遮挡与口角','ratio')
        if any(abs(a-b)>err for a,b in zip(ref['gaps_px'],after['gaps_px'])):
            alert('齿白两端相对口角留白','gaps_px')
        if any(abs(a-b)>err for a,b in zip(ref.get('heights_px',[]),after.get('heights_px',[]))):
            alert('齿白高度分布','heights_px')
    return out
