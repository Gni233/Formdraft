"""Unmarked image plus measured edge pairs at the same scale."""
from . import session_plates as sp, detail_plates as dp, facial_marks as marks
from .profile_plates import guide


def height(codes):
    return 240+873*len(codes)


def caption(code,row):
    mode=row['mode']
    if mode=='band':
        val=' / '.join(f'{q:.1f}' for q in row['widths_px'])
        direction=f"{row['inward_px']:+.1f}   /   {row['drop_px']:+.1f}"
        return [('根、中、尾宽度    '+val,'Start / middle / end    '+val),
                ('向内、向下    '+direction,'Inward / down    '+direction)]
    if mode in ('strip','sliver'):
        ratio=f"{row['ratio']*100:.1f}%"
        ext=f"{row['width_px']:.1f} / {row['span_px']:.1f}"
        if mode=='strip':
            hs=' / '.join(f'{q:.1f}' for q in row['heights_px'])
            second=('左、中、右高度    '+hs,'L / C / R height    '+hs)
        else:
            second=('极薄，仅报告横宽','Thin band. No resolved height.')
        return [('齿白 / 口宽    '+ext+'    '+ratio,'Teeth / mouth    '+ext+'    '+ratio),second]
    if mode=='rim':
        rise=f"{row['middle_px']:+.2f}"
        delta=row['relative_middle_px']
        value='—' if delta is None else f'{delta:+.2f}'
        return [('中央相对两角    '+rise,'Middle above corners    '+rise),
                ('中央相对两肩    '+value,'Middle above shoulders    '+value)]
    return [('可见画法    '+mode,'Mark    '+mode),
            ('只读可见位置，不连接隐段','Positions only. Hidden spans stay open.')]


def draw(b,d,w,p,r,codes,labels=None):
    sp.text(d,42,156,'上排看原貌，下排看取点。每组独立配准，读数用参考图像素。遮挡处只看可见段。',
            'Plain and marked crops. Each group has its own registration. Values in reference pixels.',24)
    for i,code in enumerate(codes):
        head=207+873*i
        frames=list(dp.frames(p,r,code))
        spec=frames[0][4]
        err=frames[0][5]['uncertainty_px']
        points=[q for f in frames for q in f[3]]
        area=sp.box(points,.40 if code in marks.EYES else .17)
        label,en=marks.TITLES[code]
        sp.text(d,42,head,label,en,32,sp.INK,True)
        sp.text(d,1320,head,f'{code}    ±{err:g} px',size=24,color=sp.INK,limit=373)
        for j,f in enumerate(frames):
            width=540 if r else 1660
            left=40+560*j
            names=labels[j] if labels else dp.label(w,j,f)
            col=dp.COLORS[j]
            sp.text(d,left,head+48,*names,26,col,True,width)
            sp.panel(b,w,f[1],(left,head+75,width,308),area,f[2])
            xy=sp.panel(b,w,f[1],(left,head+393,width,308),area,f[2])
            path=f[3]
            m=marks.read(code,spec,path,err,j==0)
            mode=m['mode']
            if mode=='band':
                for n in range(3,9,2):
                    guide(d,xy,*path[n:n+2],col,3)
            elif mode=='rim':
                guide(d,xy,*[path[0],path[-1]],sp.INK,2)
                sp.trace(d,xy,path,col,True)
            elif mode in ('strip','sliver'):
                guide(d,xy,*path[:2],sp.INK,2)
                guide(d,xy,*path[2:4],col,3)
                if mode=='strip':
                    for n in range(4,10,2):
                        guide(d,xy,*path[n:n+2],col,3)
            if mode!='rim':
                for k,q in enumerate(path):
                    dp.dot(d,xy,q,(sp.INK if code==marks.TEETH and k<2 else col),5)
            for n,words in enumerate(caption(code,m)):
                sp.text(d,left,head+741+n*40,*words,24,col if n==0 else sp.INK,n==0,width)
        d.line((42,head+824,1692,head+824),fill='#ACC6C1',width=2)
