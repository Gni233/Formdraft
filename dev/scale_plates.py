"""Inspect a shared crop before annotation and zoom into actual named landmarks."""
import math
from . import coverage, detail_plates as dp
from . import session_plates as sp

SCALES={'region':'区域关系','joint':'接合','detail':'微形'}


def pages(packets,reviews):
    topics=[(k,p,reviews.get(k)) for k,p in packets.items()]
    if 'whole' in packets:
        yield 'distance',(packets['whole'],reviews.get('whole'))
    n=2 if reviews else 4
    for i in range(0,len(topics),n):
        yield 'ranges',topics[i:i+n]


def distance(w,values,token,num,total):
    p,r=values
    title='整角与使用尺寸   /   同标尺，不叠线'
    b,d=sp.sheet(title,'Character at three sizes',token,num,total,1770)
    rows=list(dp.frames(p,r,'body.ratio'))
    rect=p['coverage']['frame']
    sp.text(d,40,155,'同一裁幅等比缩放。看整体重心、负形和主要识别点。原图里没有的细节不会因放大而变得可靠。',
            'Single crop. Check silhouette, emphasis and identity at the same size.',23)
    for j,frame in enumerate(rows):
        left=600 if len(rows)==1 else 40+560*j
        sp.text(d,left,202,*dp.label(w,j,frame),27,dp.COLORS[j],True,530)
        for y,width,height in ((232,540,978),(1235,252,315),(1570,112,140)):
            sp.panel(b,w,frame[1],(left+(540-width)//2,y,width,height),rect,frame[2])
    sp.text(d,40,1740,p['coverage']['use'],size=22,limit=1640)
    return b


def viewports(p,kind,frames):
    """One shared field per comparison, based on the chosen local pair, never on both hands at once."""
    plan=p['coverage'][kind]
    n=plan['station']-1
    points=[f[3][n] for f in frames]
    u=frames[0][5]['uncertainty_px']
    neighbour=coverage.neighbour(p,kind)
    # Only stations on this very same registered track have a common image per frame.
    # Others mark the source crop and can never masquerade as remeasured positions.
    if neighbour.get('focus')==plan['focus']:
        peers=[f[3][neighbour['station']-1] for f in frames]
    else:
        peers=[neighbour['xy']]
    def bounds(cloud,floor,margin):
        xs,ys=zip(*cloud)
        w,h=max(xs)-min(xs),max(ys)-min(ys)
        gap=max(floor*.5,max(w,h)*margin)
        return min(xs)-gap,min(ys)-gap,max(xs)+gap,max(ys)+gap
    minimum=max(8,u*6)
    detail=bounds(points,minimum,.2)
    context=bounds(points+peers,minimum*{'region':4,'joint':2,'detail':1.5}[kind],.32)
    return dict(context=context,detail=detail,points=points,peers=peers,name=neighbour['name'])


def mark(d,xy,point,colour,secondary=False):
    sx,sy=xy(point)
    if secondary:
        for pad,tint,stroke in ((9,sp.WHITE,5),(9,colour,2)):
            d.rectangle((sx-pad,sy-pad,sx+pad,sy+pad),outline=tint,width=stroke)
        return
    for unit in (-1,1):
        for axis in (0,1):
            start=(sx+7*axis*unit,sy+7*(1-axis)*unit)
            end=(sx+16*axis*unit,sy+16*(1-axis)*unit)
            d.line([start,end],fill=sp.WHITE,width=5)
            d.line([start,end],fill=colour,width=3)


def caption(d,x,y,value):
    # Keep the full observation in the interactive map, with two lines on the plate.
    f=sp.font(19,False)
    value=' '.join(str(value).split())
    i=min(len(value),60)
    while i and d.textlength(value[:i],font=f)>532:
        i-=1
    sp.text(d,x,y,value[:i],size=19,limit=534)
    if i<len(value):
        sp.text(d,x,y+25,value[i:],size=19,limit=534)


def inspect(w,values,token,num,total):
    review=values[0][2] is not None
    row_h=336 if review else 464
    b,d=sp.sheet('各专项   /   区域、接合与微形','Region, attachment, detail',token,num,total,
                 202+row_h*len(values)*(3 if review else 1))
    sp.text(d,40,149,'每组左看关系，右看同一主站。十字指主站，空方框指邻点。只在首栏有方框的邻点仅用于取景。'
            if review else '每组左看两点的关系，右看同一主站的局部。十字指主站，空方框指指定邻点。',
            'Each pair shows context and detail. Cross = station, square = neighbour. A source-only square is a framing cue.',22)
    for i,(topic,p,r) in enumerate(values):
        for idx,kind in enumerate(coverage.SCALES):
            plan=p['coverage'][kind]
            code,n=plan['focus'],plan['station']-1
            frames=list(dp.frames(p,r,code))
            data=viewports(p,kind,frames)
            u=frames[0][5]['uncertainty_px']
            for j,f in enumerate(frames):
                x=40+560*(j if review else idx)
                y=188+row_h*(i*3+idx if review else i)
                h=198 if review else 317
                title=f'{topic} / {SCALES[kind]} / {code} #{n+1}' if j==0 else f'{code} #{n+1}'
                zh,en=dp.label(w,j,f)
                sp.text(d,x,y+14,zh+'  '+title,f'{en} / {topic} / {kind} / {code} #{n+1}',19,
                        dp.COLORS[j] if review else sp.INK,True,536)
                pt=data['points'][j]
                for part,left,width in [('context',x,315),('detail',x+323,217)]:
                    xy=sp.panel(b,w,f[1],(left,y+35,width,h),data[part],f[2])
                    if part=='context' and j<len(data['peers']):
                        mark(d,xy,data['peers'][j],sp.RUST,True)
                    mark(d,xy,pt,dp.COLORS[j])
                base=y+55+h
                if j==0:
                    note='邻点  '+data['name']
                    value=plan['look']
                else:
                    x0,y0=data['points'][0]
                    note=f'Δx {pt[0]-x0:+.2f}   Δy {pt[1]-y0:+.2f}    ± {u:g} px'
                    if len(data['peers'])>1:
                        delta=math.dist(pt,data['peers'][j])-math.dist(data['points'][0],data['peers'][0])
                        note+=f'   Δ距 {delta:+.2f} px'
                    value=r['revisit'][kind] if j==2 else '复核原站与邻点是否还属于同一部件和同一层。'
                sp.text(d,x,base,note,size=19,bold=True,color=dp.COLORS[j],limit=536)
                caption(d,x,base+29,value)
    return b
