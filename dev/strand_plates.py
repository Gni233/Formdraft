"""Draw unfilled native intersections. Do not close, smooth or invent mesh edges."""
from . import session_plates as sp

COLORS=(sp.TEAL,'#6554C0',sp.RUST,'#19599A','#9E3E76','#7D560E')


def checked(report,spec):
    import cw as c
    c.require(isinstance(report,dict) and set(report['closed'])==set(spec['parts']) and
              [r['level'] for r in report['rows']]==sorted(spec['levels'],reverse=True),
              '额发横切缺指定层位或原生选区')
    for row in report['rows']:
        c.require(row['skin'] and row['strands'] and len(row['rays'])==len(spec['rays'])
                  and any(ray.get('span',0)>0 for ray in row['rays']),
                  '额发和额头需在同一层实测至少一条可读的前后间距')


def export(w,out):
    from . import guided as g
    report=g.load(w,out.relative_to(w).as_posix()+'/report.json')
    data=report['regions']['face']['fringe']
    checked(data,g.load(w,'forms.json')['face']['fringe'])
    rows=data['rows']
    for i in range(0,len(rows),3):
        image=plate(rows[i:i+3],report['model_sha256'][:8],1+i//3,(len(rows)+2)//3)
        image.save(out/f'fringe-{1+i//3}.png')


def diagram(d,area,row,palette,box):
    from PIL import Image,ImageDraw
    x,y,width,height=area
    x0,y0,x1,y1=box
    zoom=min(width/(x1-x0),height/(y1-y0))
    board=Image.new('RGB',(width,height),sp.WHITE)
    plot=ImageDraw.Draw(board)
    def xy(pt):
        return (round(.5*width+zoom*(pt[0]-.5*(x0+x1))),
                round(.5*height+zoom*(pt[1]-.5*(y0+y1))))
    for ray in row['rays']:
        a,b=xy((ray['x'],y0)),xy((ray['x'],y1))
        plot.line([a,b],fill='#B4C7D0',width=2)
    for lines,col,pen in [(row['skin'],sp.INK,5)]+[(lines,palette[key],3) for key,lines in row['strands'].items()]:
        for a,b in lines:
            plot.line([xy(a),xy(b)],fill=col,width=pen)
    for ray in row['rays']:
        if 'span' not in ray:
            continue
        lo=ray['skin']-ray['span']
        for layer in ray['layers']:
            plot.line([xy((ray['x'],layer[q])) for q in ('front','back')],fill=palette[layer['id']],width=7)
        for depth in (lo,ray['skin']):
            u,v=xy((ray['x'],depth))
            plot.ellipse((u-5,v-5,u+5,v+5),fill=sp.INK,outline=sp.WHITE)
    d.paste(board,(x,y))


def clip_box(rows):
    xs=[r['x'] for row in rows for r in row['rays']]
    ys=[r['skin'] for row in rows for r in row['rays'] if r['skin'] is not None]
    ys.extend(r['skin']-r['span'] for row in rows for r in row['rays'] if 'span' in r)
    width=max(1e-7,max(xs)-min(xs))
    height=max(1e-7,max(ys)-min(ys))
    return min(xs)-width*.3,min(ys)-height*.24,max(xs)+width*.3,max(ys)+height*.24


def fmt(v):
    return '—' if v is None else f'{v:.4g}'


def plate(rows,token,i,total,labels=None,*,unit='BU',names=None):
    b,d=sp.sheet('额发横截面   /   发束与留空','Forelock sections and clearance',token,i,total,530+len(rows)*505)
    colors={key:COLORS[j%len(COLORS)] for j,key in enumerate(sorted({k for r in rows for k in r['strands']}))}
    box=clip_box(rows)
    sp.text(d,42,155,'从头顶往下看，图上方朝脸前。深蓝线为皮肤，彩线为各束实测交线，浅灰线为取样位置。',
            'Top view, front up. Navy = face. Colors = measured hair intersections. Grey = sampled rays.',24)
    sp.text(d,42,202,'同一画幅取局部，按指定的横向位置取样。每条取样线从外到内读到额头为止。   /   '+unit,
            'Matched local frames. Each ray stops at the forehead.    /    '+unit,23,sp.TEAL,True)
    for j,row in enumerate(rows):
        top=262+505*j
        message=(labels[j] if labels else 'Z   '+fmt(row['level']))
        sp.text(d,44,top,message,None,29,sp.INK,True,825)
        diagram(b,(42,top+35,852,404),row,colors,box)
        items=row['rays']
        cols=[('位置','X'),('总距','Span'),('占厚','Hair'),('束间','Gaps'),('离额','Skin gap'),('重叠','Overlap')]
        for m,(cn,en) in enumerate(cols):
            sp.text(d,923+m*130,top,cn,en,22,sp.INK,True,126)
        gap=min(62,396/len(items))
        for idx,ray in enumerate(items):
            y=top+42+idx*gap
            d.rectangle((913,y-15,1696,y+16),fill=sp.WHITE if idx%2==0 else sp.PAPER)
            for m,key in enumerate(('x','span','occupied','between','clearance','overlap')):
                col=sp.RUST if key=='overlap' and ray.get(key,0)>1.e-7 else sp.INK
                sp.text(d,923+m*130,y,fmt(ray.get(key)),None,20,col,False,123)
        d.line((42,top+463,1698,top+463),fill='#BCCFCD',width=2)
    y=265+505*len(rows)
    sp.text(d,42,y,'总距是最外发面到额头的距离。占厚只计封闭束的并集，重叠另列。束间是各束之间的空气，离额是最后一层到皮肤的空间。',
            'Span = outer surface to skin. Hair sums closed intervals once. Gaps separate layers. Skin gap is clearance to the last layer.',23)
    sp.text(d,42,y+48,'空值表示无对应交点，或开口发片只有表面。取样沿脸的前后轴，斜穿一束的长度不等于它沿法线的厚度。',
            'Blank = missing intersections or open sheets. Front-to-back chords are not surface-normal thickness.',23)
    sp.text(d,42,y+96,'同一轮廓可以由不同的内部排布形成。另看发根、近梢、眉眼遮挡和斜面，原图本身无法给出唯一厚度。',
            'Check roots, tips and oblique occlusion separately. A projection cannot uniquely constrain depth.',23)
    if names:
        for n,key in enumerate(names[:6]):
            if key in colors:
                sp.text(d,42+276*n,y+160,key,None,23,colors[key],True,258)
    return b
