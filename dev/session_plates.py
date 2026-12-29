"""Session plates. Publish measurements at working resolution, before building and at recheck."""
from functools import lru_cache
import hashlib
import io
import math
import re

import cw as c
from . import comparison as cmp, guided as g, release, origins
from .assignments import is_arc


PHASES=('survey','compare')
ANGLES=('front','side','back')
INK='#183649'
TEAL='#006D67'
RUST='#AE4219'
VIOLET='#5641AA'
PALETTE=(TEAL,RUST,VIOLET,'#16539B','#993456')
WHITE='#FFFFFF'
PAPER='#F4F5F1'
WIDTH=1740
# The physical drawing may legitimately have several disconnected visible sections.
def three_view(brief):
    return bool(re.search(r'三视图|三面图|三视角|正[、／ /]?(?:面)?侧[、／ /]?(?:面)?背|three[ -]?view|3[ -]?view',brief,re.I))


def template():
    return {k:dict(source='',axis=[],levels={}) for k in ANGLES}


def check_turnaround(w,p,available):
    views=p.get('turnaround')
    if not views and not three_view(g.load(w,'brief.json')['brief']):
        return
    c.require(isinstance(views,dict) and set(views)==set(ANGLES),'三视图必须有正、侧、背的实际中轴和同名横向站位')
    names=None
    locations=set()
    for k in ANGLES:
        r=views[k]
        c.require(r['source'] in available,k+' 登记图像后填写 turnaround')
        size=g.pic(w,r['source'])
        cmp.check_axis(r['axis'],size)
        (x0,y0),(x1,y1)=r['axis']
        c.require(y1-y0>abs(x1-x0),k+' 中轴按从头至足的两个真实定位点填写')
        levels=r['levels']
        c.require(isinstance(levels,dict) and len(levels)>=6 and all(s.strip() for s in levels),
                  k+' 至少六条具名高度线，覆盖头、肩、腰、下段和支承')
        key=g.signature([r['source'],r['axis']])
        c.require(key not in locations,'不得把同一视图复制为另一面')
        locations.add(key)
        seq=[]
        for name,station in levels.items():
            y,left,right=station
            c.require(all(type(t) in (int,float) and math.isfinite(t) for t in station)
                      and 0<=y<size[1] and 0<=left<right<size[0],k+' 的站位须在原图范围内')
            seq.append((y,name))
        seq.sort()
        ordered=[t[1] for t in seq]
        c.require(len({t[0] for t in seq})==len(seq) and (names is None or names==ordered),
                  k+' 不同高度需独立取样，三面同名且同序')
        c.require(seq[0][0]<=y0+.25*(y1-y0) and seq[-1][0]>=y1-.25*(y1-y0),
                  k+' 取样未覆盖上、下两端')
        names=ordered


def precision(k,p):
    """Scale density to the uncertainty, retaining annotated gaps, not hidden anatomy."""
    for code,one,_ in cmp.profiles(p):
        spec=one['method']
        item=p['focus'][code]
        path=item['path']
        err=spec['uncertainty_px']
        c.require(math.dist(*spec['axis'])>=4*err,code+' 标尺过短，换可辨的远距稳定锚点')
        if cmp.is_lid(code):
            if not any(s['kind'] in ('line','curve') for s in item['lid']['spans']):
                c.require(item['arc']['basis']=='designed' or str(item.get('occlusion','')).strip(),
                          code+' 整条模糊的睑缘需要说明遮挡或单列设计稿')
            continue
        if cmp.shape_type(code,item)!='curve' or (is_arc(code) and not item['arc']['turn']):
            continue
        distances=[math.dist(a,b) for a,b in zip(path,path[1:])]
        length=sum(distances)
        c.require(length>=4*err,code+' 轮廓与误差同量级，补清晰参考或声明设计假设')
        minimum=9 if length>=32*err else 7 if length>=16*err else 5
        c.require(len(set(map(tuple,path)))>=minimum and max(distances)<=length*.36,
                  f'{code} 沿真实走向加测，需至少 {minimum} 个相异点，单段不能跨过全弧的 36%。断口请另记。')


@lru_cache(maxsize=32)
def font(size,bold=False):
    from PIL import ImageFont
    return (release._font(size,bold) or release._font(size,bold,'mono')
            or ImageFont.load_default(size=size))


@lru_cache(maxsize=1)
def _has_cjk():
    return release._font(24) is not None


def text(d,x,y,zh,en=None,size=27,color=INK,bold=False,limit=1600):
    label=zh if en is None or _has_cjk() else en
    f=font(size,bold)
    if d.textlength(label,font=f)>limit:
        while label and d.textlength(label+'…',font=f)>limit:
            label=label[:-1]
        label+='…'
    d.text((x,y),label,fill=color,anchor='lm',font=f)


def sheet(name,en,token,num,total,height):
    from PIL import Image, ImageDraw
    board=Image.new('RGB',(WIDTH,height),PAPER)
    d=ImageDraw.Draw(board)
    d.rectangle((0,0,WIDTH,10),fill=TEAL)
    text(d,44,65,name,en,44,INK,True,1120)
    text(d,WIDTH-490,67,'FORMDRAFT   /   '+token+'   /   '+f'{num:02d} · {total:02d}',size=24,color=TEAL,bold=True)
    d.line((42,110,WIDTH-42,110),fill='#ACC6C1',width=2)
    return board,d


def box(points,pad=.2):
    xs,ys=zip(*points)
    span=max(max(xs)-min(xs),max(ys)-min(ys),18)
    margin=pad*span
    return min(xs)-margin,min(ys)-margin,max(xs)+margin,max(ys)+margin


def panel(board,w,source,area,bounds,mat=None):
    """Plot in the reference coordinate system, preserving aspect and orientation."""
    from PIL import Image
    x,y,width,height=area
    x0,y0,x1,y1=bounds
    z=min(width/(x1-x0),height/(y1-y0))
    ox=(x0+x1-width/z)/2
    oy=(y0+y1-height/z)/2
    a,b,_,_,u,v=mat or [1,0,0,1,0,0]
    det=a*a+b*b
    inv=(a/z/det,b/z/det,(a*(ox-u)+b*(oy-v))/det,
         -b/z/det,a/z/det,(-b*(ox-u)+a*(oy-v))/det)
    with Image.open(g.evidence(w,source)) as original:
        img=original.convert('RGBA').transform((width,height),Image.Transform.AFFINE,inv,
             resample=Image.Resampling.BICUBIC if z<2 else Image.Resampling.NEAREST)
    board.paste(WHITE,(x,y,x+width,y+height))
    board.paste(img,(x,y),img)
    return lambda p:(round(x+z*(p[0]-ox)),round(y+z*(p[1]-oy)))


def trace(d,xy,points,color=TEAL,curve=True):
    q=[xy(p) for p in points]
    if curve:
        d.line(q,fill=WHITE,width=5,joint='curve')
        d.line(q,fill=color,width=3,joint='curve')
    for i,(x,y) in enumerate(q):
        radius=6 if i in (0,len(q)-1) else 4
        d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=color,outline=WHITE,width=1)


def common_boxes(views,width=540,height=1140):
    """Fit together. A single source keeps its original vertical registration."""
    raw=len({v['source'] for v in views.values()})==1
    axes=[v['axis'] for v in views.values()]
    top=min(a[0][1] for a in axes)
    base=max(a[1][1] for a in axes)
    frames={}
    lateral=0.
    vertical=.5
    for name,v in views.items():
        y0,y1=(top,base) if raw else (v['axis'][0][1],v['axis'][1][1])
        span=y1-y0
        c.require(span>0,'需要上、下两个对应的对齐平面')
        pts=v['axis']+[[x,y] for y,l,r in v['levels'].values() for x in (l,r)]
        x0=min(q[0] for q in pts)
        x1=max(q[0] for q in pts)
        mid=(y0+y1)/2
        lateral=max(lateral,(x1-x0)/span)
        vertical=max(vertical,max(abs(q[1]-mid) for q in pts)/span)
        frames[name]=((x0+x1)/2,mid,span)
    # One pixels-per-reference-height factor for every view. Never fit per column.
    shared=.94*min(width/max(lateral,1.e-8),height/(2*vertical))
    boxes={}
    for name,(cx,cy,span) in frames.items():
        dx,dy=width*span/(2*shared),height*span/(2*shared)
        boxes[name]=(cx-dx,cy-dy,cx+dx,cy+dy)
    return boxes


def two_sides(code,v,other=()):
    """Separate two small, well-separated hand regions, without connecting them."""
    if code not in ('body.palm','body.thumb','body.forearm','body.nail','body.fingers','body.web'):
        return None
    if cmp.shape_type(code,v)!='points' or len(v['path'])<4:
        return None
    order=sorted(range(len(v['path'])),key=lambda i:v['path'][i][0])
    s=[v['path'][i] for i in order]
    gap,i=max((s[j][0]-s[j-1][0],j) for j in range(1,len(s)))
    if min(i,len(s)-i)<2:
        return None
    groups=[s[:i],s[i:]]
    if gap<=2*max(8,max(pts[-1][0]-pts[0][0] for pts in groups)):
        return None
    indices=[sorted(order[:i]),sorted(order[i:])]
    bounds=[box([row[idx] for row in (v['path'],*other) for idx in group],.21) for group in indices]
    rx=max(x1-x0 for x0,y0,x1,y1 in bounds)/2
    ry=max(y1-y0 for x0,y0,x1,y1 in bounds)/2
    return [(pts,((a+b)/2-rx,(d+e)/2-ry,(a+b)/2+rx,(d+e)/2+ry))
            for pts,(a,d,b,e) in zip(indices,bounds)]


def overview(board,d,w,p):
    views=p['turnaround']
    boxes=common_boxes(views)
    for i,name in enumerate(ANGLES):
        v=views[name]
        levels=sorted((row[0],label,*row[1:]) for label,row in v['levels'].items())
        left=40+i*560
        zh,en=origins.tag(w,v['source'])
        text(d,left,152,('正面','侧面','背面')[i]+'   /   '+zh,name.upper()+'   /   '+en,28,TEAL,True)
        xy=panel(board,w,v['source'],(left,194,540,1140),boxes[name])
        trace(d,xy,v['axis'],VIOLET)
        for j,(y,label,l,r) in enumerate(levels):
            col=PALETTE[j%len(PALETTE)]
            trace(d,xy,[(l,y),(r,y)],col)
            _,py=xy((l,y))
            d.line((left,py,left+540,py),fill=col,width=1)
            text(d,left,1364+42*j,f'{j+1:02d}   {label}    {r-l:g} px   /   y {y:g}',size=24,color=col,limit=535)
    raw=len({v['source'] for v in views.values()})==1
    note='同源三面按同一原图比例与高度坐标展示。' if raw else '三面按所标上下端统一高度，保留长宽比。'
    en='Same source coordinates.' if raw else 'Height aligned per marked limits, no stretch.'
    text(d,42,board.height-40,note+'紫线为中轴，横宽以各自原图像素为单位。',en+' Widths in original pixels.',24)


def plots(w,phase):
    from . import detail_plates, scale_plates
    items=[]
    packets={k:g.packet(w,k) for k in g.scope(w)}
    review={}
    if phase=='survey':
        whole=packets['whole']
        if whole.get('turnaround'):
            items.append(('turnaround',whole))
        order=('whole','body','hands','face','eyes','hair','outfit','skin','expression','motion')
        cells=[]
        for k in sorted(packets,key=lambda x:order.index(x) if x in order else len(order)):
            for code,v in packets[k]['focus'].items():
                if 'absent' not in v:
                    cells.append((k,code,v,packets[k]))
        for i in range(0,len(cells),9):
            items.append(('features',cells[i:i+9]))
    else:
        review=g.load(w,'review.json')['items']
        cells=[]
        for k,p in packets.items():
            for code,one,rec in cmp.profiles(p,review[k]):
                cells.append((k,code,one,rec))
        for i in range(0,len(cells),4):
            items.append(('comparison',cells[i:i+4]))
    items.extend(detail_plates.pages(packets,review))
    items.extend(scale_plates.pages(packets,review))
    if phase=='compare':
        from . import display_match, first_look
        ids=g.load(w,'evidence/model.json')['digests']
        doc=g.load(w,first_look.paths(ids)[0])
        for group in first_look.groups(doc):
            items.append(('looking',(doc,group)))
        for view in display_match.pairs(review['whole']):
            items.append(('display',view))
        for k in g.stages.regions(w):
            items.append(('forms',k))
            if k=='face' and 'fringe' in g.load(w,'forms.json')[k]:
                n=len(g.load(w,'forms.json')[k]['fringe']['levels'])
                items.extend(('sections',start) for start in range(0,n,3))
            if g.load(w,'forms.json')[k].get('opposite'):
                items.append(('opposite',k))
    return items


def features(board,d,w,cells):
    sources=origins.registry(w)
    for i,(k,code,v,p) in enumerate(cells):
        left=40+i%3*560
        y=146+i//3*580
        col=PALETTE[i%len(PALETTE)]
        path=v['path']
        zh,en=origins.LABELS[sources.get(v['source'],'unknown')]
        text(d,left,y,code+'   /   '+str(len(path))+' pts',size=25,color=col,bold=True,limit=386)
        text(d,left+398,y,zh,en,21,TEAL if en=='input' else RUST,True,140)
        extra=[]
        if code=='body.ratio' and p.get('width_source')==v['source']:
            for band in ('shoulder','waist','lower'):
                for h,x1,x2 in p['widths'][band]:
                    extra.append([(x1,h),(x2,h)])
        bounds=box(path+[pt for line in extra for pt in line],.22)
        groups=two_sides(code,v)
        if groups:
            for j,(cluster,area) in enumerate(groups):
                x=left+j*274
                xy=panel(board,w,v['source'],(x,y+34,266,406),area)
                trace(d,xy,[path[t] for t in cluster],col,False)
                d.rectangle((x+4,y+38,x+99,y+76),fill=PAPER)
                text(d,x+12,y+57,['画左','画右'][j],['left','right'][j],21,INK,True)
        else:
            xy=panel(board,w,v['source'],(left,y+34,540,406),bounds)
            for line in extra:
                d.line([xy(pt) for pt in line],width=2,fill=VIOLET)
            for segment in cmp.segments(v):
                trace(d,xy,[path[t] for t in segment],col,cmp.shape_type(code,v)=='curve' and len(segment)>1)
        note=v['feature']
        if 'arc' in v:
            note=v['arc']['basis']+' · '+v['arc']['layer']+'   '+note
        text(d,left,y+472,note,size=23,limit=536)
        lo,hi=path[0],path[-1]
        text(d,left,y+513,f'({lo[0]:g}, {lo[1]:g})  →  ({hi[0]:g}, {hi[1]:g}) px',size=21,color='#475D65',limit=536)


def comparisons(board,d,w,cells):
    sources=origins.registry(w)
    for i,(k,code,p,r) in enumerate(cells):
        y=147+i*515
        src=p['focus'][code]
        scale=p['method']
        path=src['path']
        record=cmp.compare(p,r,{name:g.pic(w,r[name]) for name in cmp.PHASES})
        points=[path]+[cmp.register(record['matrices'][name],r['remeasure'][name]['path']) for name in cmp.PHASES]
        groups=two_sides(code,src,points[1:])
        panels=groups or [(list(indices),box([q for col in points for q in col])) for indices in cmp.segments(src)]
        peak_i=max(range(len(path)),key=lambda n:record['stations'][n]['after']['distance'])
        peak=record['stations'][peak_i]
        text(d,42,y,code+'    /    '+str(len(path))+' pts     ± '+str(scale['uncertainty_px'])+' px',size=27,bold=True,limit=800)
        errors=[peak[n]['distance'] for n in cmp.PHASES]
        threshold=record['uncertainty_px']
        summary=f'改后偏差最大的同一站  #{peak_i+1}    {errors[0]:.2f}   →   {errors[1]:.2f} px'
        text(d,890,y,summary,f'At final peak  #{peak_i+1}    {errors[0]:.2f}   →   {errors[1]:.2f} px',25,
             RUST if errors[1]>threshold else TEAL,True,803)
        for j,name in enumerate(('reference','before','after')):
            left=40+560*j
            img=src['source'] if j==0 else r[name]
            color=(VIOLET,RUST,TEAL)[j]
            for part,(ids,bounds) in enumerate(panels):
                width=266 if groups else 540
                l=left+part*274
                if groups or part==0:
                    xy=panel(board,w,img,(l,y+31,width,395),bounds,record['matrices'].get(name))
                is_curve=cmp.shape_type(code,src)=='curve' and len(ids)>1
                if j:
                    target=[xy(path[t]) for t in ids]
                    if is_curve:
                        d.line(target,fill=VIOLET,width=2,joint='curve')
                    for q,t in zip(target,ids):
                        d.line((q,xy(points[j][t])),fill=VIOLET,width=2)
                        d.ellipse((q[0]-4,q[1]-4,q[0]+4,q[1]+4),outline=VIOLET,width=2)
                trace(d,xy,[points[j][t] for t in ids],color,is_curve)
                if peak_i in ids:
                    x0,y0=xy(points[j][peak_i])
                    for radius,col,stroke in [(13,WHITE,4),(12,INK,2)]:
                        d.ellipse((x0-radius,y0-radius,x0+radius,y0+radius),outline=col,width=stroke)
            zh,eng=origins.LABELS[sources.get(src['source'],'unknown')]
            en=(name if j else eng)+('  L  /  R' if groups else '')
            label=(f"{zh}  #{peak_i+1}   {peak['id']}" if j==0 else
                   f"{('改前' if j==1 else '改后')}    Δx {peak[name]['dx']:+.2f}    Δy {peak[name]['dy']:+.2f}")
            text(d,left,y+454,label,en+'  #'+str(peak_i+1),23,color,True,535)
            if groups:
                text(d,left,y+487,'画面左手区   /   画面右手区','Screen left  /  Screen right',19,INK,False,535)


def gray(board,d,w,k,opposite=False):
    folder=g.load(w,'evidence/forms.json')['folder']
    report=g.load(w,folder+'/report.json')['regions'][k]
    size=report['size_px']
    directions=('front',*g.stages.OPPOSITE) if opposite else g.stages.VIEWS
    for i,view in enumerate(directions):
        x,y=40+840*(i%2),145+840*(i//2)
        xy=panel(board,w,folder+'/'+k+'-'+view+'.png',(x,y,795,795),(0,0,size,size))
        peaks=[a for a in report['alerts'] if a.get('view')==view and 'image_y_px' in a]
        for alert in peaks:
            side=alert['edge']
            h=alert['image_y_px']
            a,b=(8,46) if side=='left' else (size-46,size-8)
            color=RUST if alert['kind']=='slope_change' else VIOLET
            d.line((xy((a,h)),xy((b,h))),fill=color,width=3)
        d.rounded_rectangle((x+8,y+8,x+335,y+51),radius=7,fill=PAPER)
        text(d,x+12,y+29,f'  {view}   /   {report["yaw_deg"][view]}°',size=24,color=TEAL,bold=True)
    text(d,42,board.height-48,'两侧短线标高。赭色为轮廓转向，紫色为支撑深度变化。须结合切面和相邻角度判断。',
         'Ticks mark contour turns and depth shifts. Check the sections and adjacent angles.',24)


def draw_page(w,row,token,i,total):
    from . import detail_plates, scale_plates
    kind,data=row
    if kind in detail_plates.TITLES:
        b=detail_plates.draw(w,row,token,i,total)
    elif kind in ('ranges','distance'):
        b=(scale_plates.inspect if kind=='ranges' else scale_plates.distance)(w,data,token,i,total)
    elif kind=='looking':
        from . import first_look
        b=first_look.plate(w,*data,i,total,token)
    elif kind=='display':
        from . import display_match
        b=display_match.plate(w,data,token,i,total)
    elif kind=='sections':
        from . import strand_plates
        folder=g.load(w,'evidence/forms.json')['folder']
        rows=g.load(w,folder+'/report.json')['regions']['face']['fringe']['rows']
        b=strand_plates.plate(rows[data:data+3],token,i,total)
    elif kind=='turnaround':
        b,d=sheet('三视图   /   中轴与同名横宽','Aligned views and widths',token,i,total,
                  1444+42*len(data['turnaround']['front']['levels']))
        overview(b,d,w,data)
    elif kind=='features':
        b,d=sheet('建前测绘   /   取点与来源','Measured features and sources',token,i,total,142+580*math.ceil(len(data)/3))
        features(b,d,w,data)
    elif kind=='comparison':
        b,d=sheet('同标尺复测   /   三列对照','Registered comparison',token,i,total,138+515*len(data))
        comparisons(b,d,w,data)
    else:
        title='反向灰模' if kind=='opposite' else '原生灰模'
        en='Opposite views' if kind=='opposite' else 'Native forms'
        b,d=sheet(title+'   /   '+data+'    95 层横切',en+'   /   '+data+'    95 cuts',token,i,total,1875)
        gray(b,d,w,data,kind=='opposite')
    buf=io.BytesIO()
    b.save(buf,format='PNG')
    return buf.getvalue()


def fingerprint(w,phase):
    if phase=='survey':
        c.gate(w)
        return g.signature(g.baseline(w))
    c.freeze(w,existing=True)
    return g.signature(g.validate_all(w,g.load(w,'review.json')['items']))


def packet_key(phase,data):
    """A new renderer has its own paths, keeping prior read-only plates intact."""
    return phase+'-r4-'+data[:16]


def show(w,a):
    phase=a.phase
    c.require(phase in PHASES,'选择 --phase survey 或 compare')
    data=fingerprint(w,phase)
    entries=plots(w,phase)
    packet_id=packet_key(phase,data)
    folder='evidence/session/'+packet_id
    g.local(w,folder).mkdir(exist_ok=True,parents=True)
    files={}
    for i,entry in enumerate(entries,1):
        raw=draw_page(w,entry,data[:8].upper(),i,len(entries))
        path=folder+'/'+f'{i:02d}-{entry[0]}.png'
        target=g.local(w,path)
        if not target.exists():
            with target.open('xb') as stream:
                stream.write(raw)
        c.require(c.digest(target)==hashlib.sha256(raw).hexdigest(),'图版与本次测绘不一致，请隔离损坏的图版')
        files[path]=c.digest(target)
    record=dict(phase=phase,packet=packet_id,input=data,images=files)
    g.save(w,'session/'+phase+'.json',record,replace=True)
    return dict(packet=packet_id,phase=phase,required_images=[str(g.evidence(w,p)) for p in files],
                instruction='先逐张看图，再把全部原尺寸 PNG 直接展示在用户会话。只发路径、HTML 或摘要不算。已发后才可 record-show。无需等用户回复。')


def checked(w,phase,data):
    rec=g.load(w,'session/'+phase+'.json')
    packet=packet_key(phase,data)
    c.require(rec['input']==data and rec['phase']==phase and rec['packet']==packet,phase+' 测绘图已过期')
    expected=[f'evidence/session/{packet}/{i:02d}-{row[0]}.png' for i,row in enumerate(plots(w,phase),1)]
    c.require(expected and list(rec['images'])==expected,phase+' 缺图或图序错误')
    for name,value in rec['images'].items():
        path=g.evidence(w,name)
        c.require(c.digest(path)==value and g.pic(w,name)[0]==WIDTH,phase+' 会话图被替换或压缩')
    return rec


def acknowledge(w,a):
    phase=a.phase
    c.require(phase in PHASES and a.by==g.crew(w)['lead'],'由实际发给用户的负责人登记 --phase 和 --by')
    rec=checked(w,phase,fingerprint(w,phase))
    c.require(a.packet==rec['packet'] and a.shown==len(rec['images']) and c.filled(a.message),
              '先在用户会话中发出全部图，再登记 --packet 批次 --shown 实发张数 --message 消息标识或原文首句')
    log=dict(by=a.by,packet=a.packet,shown=a.shown,message=a.message,record=g.signature(rec))
    path='session/'+phase+'-shown.json'
    if (w/path).exists() and g.load(w,path)['record']==log['record']:
        c.require(g.load(w,path)==log,'此批次已登记，不要改写原始回执')
    else:
        g.save(w,path,log,replace=True)
    return dict(phase=phase,reported=a.shown,transport_verified=False)


def shown(w,phase,data):
    rec=checked(w,phase,data)
    log=g.load(w,'session/'+phase+'-shown.json')
    c.require(log['by']==g.crew(w)['lead'] and log['packet']==rec['packet'] and c.filled(log['message'])
              and log['shown']==len(rec['images']) and log['record']==g.signature(rec),
              '会话展示记录与当前图版不符')
    return g.signature(log)


def pending(w,phase,data):
    try:
        rec=checked(w,phase,data)
    except g.ERRORS:
        return dict(action='show-maps',why='生成合格的原尺寸会话图版并逐页亲看。',phase=phase)
    try:
        shown(w,phase,data)
    except g.ERRORS:
        return dict(action='record-show',why='把全部测绘图直接发给用户，再如实登记本批次。无需等待确认。',
                    packet=rec['packet'],phase=phase,required_images=[str(g.evidence(w,p)) for p in rec['images']])
    return None
