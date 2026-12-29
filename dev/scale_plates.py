"""Inspect a shared crop before annotation and zoom into actual named landmarks."""
from . import coverage, comparison as cmp, detail_plates as dp
from . import session_plates as sp

NAMES=('参考','改前','改后')
EN=('source','before','after')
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
        sp.text(d,left,202,NAMES[j],EN[j],27,dp.COLORS[j],True,530)
        for y,width,height in ((232,540,978),(1235,252,315),(1570,112,140)):
            sp.panel(b,w,frame[1],(left+(540-width)//2,y,width,height),rect,frame[2])
    sp.text(d,40,1740,p['coverage']['use'],size=22,limit=1640)
    return b


def inspect(w,values,token,num,total):
    review=values[0][2] is not None
    count=len(values)
    h=937 if review else 455
    b,d=sp.sheet('各专项   /   区域、接合与微形','Region, attachment, detail',token,num,total,205+h*count)
    sp.text(d,40,150,'取建前指定站位，十字外的短线标出位置。三列逐站同标尺。'
            if review else '取建前指定站位。左列看相邻关系，中列看接合，右列看最小识别点。',
            'Registered crops at the original stations.' if review else 'Region at left, joint in center, detail at right.',24)
    for i,(topic,p,r) in enumerate(values):
        top=190+i*h
        for idx,kind in enumerate(coverage.SCALES):
            plan=p['coverage'][kind]
            code,n=plan['focus'],plan['station']-1
            frames=list(dp.frames(p,r,code))
            path=frames[0][3]
            u=frames[0][5]['uncertainty_px']
            cloud=[f[3][n] for f in frames]
            x0,y0,x1,y1=sp.box(path,.05)
            radius={'region':max(x1-x0,y1-y0)*.9,'joint':max(9,12*u),'detail':max(4,5*u)}[kind]
            x,y=cloud[0]
            rx=max(radius,max(abs(t[0]-x) for t in cloud)+3*u)
            ry=max(.70*radius,max(abs(t[1]-y) for t in cloud)+3*u)
            # All three frames keep the same center, field of view and magnification.
            bounds=(x-rx,y-ry,x+rx,y+ry)
            for j,row in enumerate(frames):
                a,bx=40+560*(j if review else idx),top+(idx*309 if review else 0)
                label=f'{topic}  /  {SCALES[kind]}  /  {code}  #{n+1}'
                title=label if j==0 else NAMES[j]+f'   /   {code}  #{n+1}'
                sp.text(d,a,bx+12,title,f'{topic}  /  {kind}  /  {EN[j]}   {code} #{n+1}',21,
                        dp.COLORS[j] if review else sp.INK,True,535)
                xy=sp.panel(b,w,row[1],(a,bx+35,540,226 if review else 344),bounds,row[2])
                sx,sy=xy(cloud[j])
                for unit in (-1,1):
                    for axis in (0,1):
                        start=(sx+8*axis*unit,sy+8*(1-axis)*unit)
                        end=(sx+20*axis*unit,sy+20*(1-axis)*unit)
                        d.line([start,end],fill=sp.WHITE,width=5)
                        d.line([start,end],fill=dp.COLORS[j],width=3)
                if not j:
                    caption=plan['look']
                elif j==1:
                    dx,dy=cloud[j][0]-x,cloud[j][1]-y
                    caption=f'Δx {dx:+.2f}    Δy {dy:+.2f}    /   ± {u:g} px'
                else:
                    caption=r['revisit'][kind]
                sp.text(d,a,bx+(283 if review else 408),caption,size=20,limit=534)
    return b
