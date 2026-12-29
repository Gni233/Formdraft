"""Detail pages bound to the exact surveys and result images, with honest gaps."""
import math
from . import comparison as cmp, guided as g, paired_eyes as eyes, locks
from . import session_plates as sp, origins


TITLES={'grid':('正脸中轴与平行辅助线','Frontal alignment'),'levels':('眼位与睑缘','Eyes and lid margins'),'edges':('颊颌起收与肤色边界','Cheek turns and boundaries'),
        'locks':('发束分层与留白','Locks and negative spaces'),'strokes':('描线与交付显示','Outline in both outputs')}
TITLES['profile']=('正侧视图   /   上胸、前缘与下弧','Side view   /   Chest profile')
TITLES['fringe']=('额前发束   /   分叉、梢向和额窗','Forelocks and exposed areas')
TITLES['crown']=('发冠外弧与内部分界','Crown width and internal lines')
TITLES['marks']=('外眦、口缘与短笔复查','Facial strokes and openings')
NAMES=('参考','改前','改后')
COLORS=(sp.VIOLET,sp.RUST,sp.TEAL)


def label(w,j,f):
    if j:
        return NAMES[j],f[0]
    return origins.tag(w,f[1])


def pages(packets,reviews):
    for name,group in [('eyes',cmp.facial_marks.EYES),('face',(cmp.facial_marks.RIM,cmp.facial_marks.TEETH))]:
        if name in packets:
            focus=packets[name]['focus']
            codes=[c for c in group if c in focus and 'absent' not in focus[c]]
            if codes:
                yield 'marks',(packets[name],reviews.get(name),codes)
    if 'hair' in packets:
        e=packets['hair']['focus'].get(cmp.hair_flow.CODE,{})
        if 'bands' in e and 'absent' not in e:
            count=len(e['bands']['rows'])
            for start in range(0,count,10):
                yield 'crown',(packets['hair'],reviews.get('hair'),(start,min(count,start+10)))
        for code in cmp.fringe.CODES:
            e=packets['hair']['focus'].get(code,{})
            if 'fringe' not in e or 'absent' in e:
                continue
            spec=e['fringe']
            cells=[('strands',k,0,2) for k in spec['strands']]
            cells.extend(('windows',k,i,i+2) for k,rows in spec['windows'].items()
                         for i in range(0,len(rows),2))
            for i in range(0,len(cells),4):
                yield 'fringe',(packets['hair'],reviews.get('hair'),(code,cells[i:i+4]))
    if ('body' in packets and 'body.bust.front' in packets['body']['focus']
        and 'absent' not in packets['body']['focus']['body.bust.front']):
        yield 'profile',(packets['body'],reviews.get('body'),None)
    for key,part in (('grid','eyes'),('levels','eyes'),('edges','face'),('locks','hair'),('strokes','whole')):
        if part not in packets:
            continue
        packet=packets[part]
        review=reviews.get(part)
        if key=='strokes':
            if packet['linework']['style']!='ink':
                continue
            cuts=[(region,i) for region,v in packet['linework']['regions'].items()
                  for i,_ in enumerate(v.get('cuts',[])) if v['kind']!='absent']
            for i in range(0,len(cuts),8):
                yield key,(packet,review,cuts[i:i+8])
        elif key=='locks':
            groups=[(v,list(entry['items'])[i:i+8]) for v,entry in packet['locks']['views'].items()
                    for i in range(0,len(entry['items']),8)]
            for i in range(0,len(groups),3):
                yield key,(packet,review,groups[i:i+3])
        else:
            yield key,(packet,review,None)


def frames(packet,review,code):
    _,p,r=next(row for row in cmp.profiles(packet,review) if row[0]==code)
    entry=p['focus'][code]
    ref=p['method']
    yield 'source',entry['source'],None,entry['path'],entry,ref
    if r:
        for phase in cmp.PHASES:
            sample=r['remeasure'][phase]
            mat=cmp.transform(sample['axis'],ref['axis'])
            yield phase,r[phase],mat,cmp.register(mat,sample['path']),sample,ref


def canvas(b,w,f,bounds,y,h,j,total):
    left=40+j*560
    if total==1:
        left=40
    width=1660 if total==1 else 540
    xy=sp.panel(b,w,f[1],(left,y,width,h),bounds,f[2])
    return xy,left,width


def dot(d,xy,pt,col,r=5):
    x,y=xy(pt)
    d.ellipse((x-r,y-r,x+r,y+r),fill=col,outline=sp.WHITE,width=2)


def face_grid(b,d,w,p,r,_):
    frameset=list(frames(p,r,'eye.axis'))
    method=frameset[0][5]
    size=math.dist(*method['axis'])
    straight=[[0,0],[0,size]]
    labels={**dict(zip(eyes.PAIRS,eyes.TITLES)),**eyes.GRID_TITLES}
    keys=('brow','pupil','inner','outer','cheek','nose','mouth','chin')
    plots=[]
    cloud=list(straight)
    for phase,name,_,_,entry,ref in frameset:
        axis=ref['axis'] if phase=='source' else entry['axis']
        matrix=cmp.transform(axis,straight)
        grid=eyes.grid(entry,axis,(float('inf'),)*2,size/math.dist(*axis))
        plots.append((phase,name,matrix,grid))
        cloud.extend(t for row in grid.values() for t in row['points'] if isinstance(t,list))
    box=sp.box(cloud,.18)
    lo=min(box[0],-box[2])
    box=(lo,box[1],-lo,box[3])
    sp.text(d,40,145,'只用头中线对正。横线固定在参考高度，圆点为各自实测。上半看相对位置，下半逐行核对左右。',
            'Registered by the head axis. Horizontal guides stay at reference heights. Dots are measured.',24)
    reference=plots[0][3]
    for j,f in enumerate(plots):
        grid=f[3]
        xy,left,width=canvas(b,w,f,box,210,775,j,len(plots))
        zh,en=label(w,j,f)
        sp.text(d,left,186,zh+'    /    正面',en+'   /   frontal',24,COLORS[j],True,width)
        d.line([xy((0,y)) for y in (box[1],box[3])],fill=sp.INK,width=3)
        for pt in straight:
            dot(d,xy,pt,sp.INK)
        for pupil in reference['pupil']['points']:
            for k in range(0,56,2):
                d.line([xy([pupil[0],box[1]+(box[3]-box[1])*t/56]) for t in (k,k+1)],fill=sp.VIOLET,width=2)
        for idx,key in enumerate(keys):
            colour=sp.PALETTE[idx%len(sp.PALETTE)]
            h=reference[key]['mid_y']
            if h is not None and key not in ('inner','outer'):
                d.line([xy((x,h)) for x in (lo,-lo)],fill=colour,width=2)
            pts=[pt for pt in grid[key]['points'] if isinstance(pt,list)]
            if len(pts)==2:
                d.line([xy(pt) for pt in pts],fill=colour,width=2)
            for pt in pts:
                dot(d,xy,pt,colour,6)
            y=1080+idx*78
            num=lambda n:'—' if n is None else f'{n:+.2f}'
            row=grid[key]
            names='    '.join(f'({x[0]:+.1f}, {x[1]:+.1f})' if isinstance(x,list) else '×' for x in row['points'])
            sp.text(d,left,y,labels[key]+'    '+names,key+'    '+names,23,colour,True,width)
            baseline=h if h is not None else 0
            both=all(isinstance(t,list) for t in reference[key]['points']+row['points'])
            delta=row['mid_y']-baseline if both and j else None
            sp.text(d,left,y+32,'右高    '+num(row['rise'])+'      均高 Y 偏差    '+num(delta),
                    'rise   '+num(row['rise'])+'       mean Y shift   '+num(delta),19,sp.INK,False,width)
    sp.text(d,40,1020,'坐标取自参考标尺，原点为 A，右为正 X，下为正 Y。右高为画左 Y 减画右 Y。缺段不补点。',
            'Reference pixels. Origin A, X right, Y down. Rise is left Y minus right Y. Hidden marks stay blank.',22)
    sp.text(d,40,1724,'眉与口角允许表情差异。颊点用来比露肤宽度。单侧遮挡时，另看可见点，不能用单侧推算另一侧。',
            'Check expression and cheek exposure. Partial rows do not determine the opposite side.',22)



def levels(b,d,w,p,r,_):
    rows=list(frames(p,r,'eye.axis'))
    entry=p['focus']['eye.axis']
    spec=entry['alignment']['target_deg']
    sample=rows[0][5]
    aim=eyes.construction(entry['path'],sample['axis'],spec)
    bounds=sp.box([pt for f in rows for pt in f[3]]+sample['axis'],.12)
    sp.text(d,40,143,'以独立头中线定方向。紫、橙、绿分别标出瞳心、内眦和外眦。虚线为中性目标。',
            'Independent head axis. Pupil, medial and lateral pairs. Dashed lines are design targets.',24)
    for j,f in enumerate(rows):
        xy,left,width=canvas(b,w,f,bounds,179,560,j,len(rows))
        axis=sample['axis']
        d.line([xy(t) for t in axis],fill=sp.INK,width=2)
        measured=eyes.measure(f[3],axis,spec)
        for i,(key,pair) in enumerate(eyes.pairs(f[3]).items()):
            a,z=map(xy,aim[key])
            for t in range(0,30,2):
                d.line([tuple(a[n]+(z[n]-a[n])*t2/30 for n in (0,1)) for t2 in (t,t+1)],fill=COLORS[i],width=3)
            d.line(list(map(xy,pair)),fill=COLORS[i],width=2)
            for pt in pair:
                dot(d,xy,pt,COLORS[i],7)
        zh,en=label(w,j,f)
        sp.text(d,left,772,zh+'   /   '+eyes.labels(measured),
                en+'   '+'    '.join(str(v['angle_deg'])+'°' for v in measured.values()),23,COLORS[j],True,width)
    for idx,code in enumerate(('eye.fissure.left','eye.lower.left','eye.fissure.right','eye.lower.right')):
        y=813+259*idx
        line=p['focus'][code]
        data=list(frames(p,r,code))
        box=sp.box([q for f in data for q in f[3]],.13)
        for j,f in enumerate(data):
            xy,left,width=canvas(b,w,f,box,y+34,205,j,len(data))
            for part in line['lid']['spans']:
                a,z=part['stations']
                pts=f[3][a-1:z]
                color={'line':sp.TEAL,'curve':sp.VIOLET}.get(part['kind'],sp.RUST)
                if part['kind'] not in ('gap','uncertain'):
                    d.line([xy(t) for t in pts],fill=color,width=3)
                for t in pts:
                    dot(d,xy,t,color)
            parts='  '.join(str(a['stations'][0])+'-'+str(a['stations'][1])+' '+a['kind'] for a in line['lid']['spans'])
            zh,en=label(w,j,f)
            sp.text(d,left,y+11,zh+'  '+code+'   '+parts,en+'  '+code+'   '+parts,18,bold=True,limit=width)
    sp.text(d,40,1874,'绿为短直段，紫为弯段。遮挡与未判区只标端点或可见点。左右均按画面方向。角度以向右升为正。',
            'Teal: straight. Violet: curved. Gaps stay open. Positive angles rise to the right.',22)


def edges(b,d,w,p,r,_):
    sp.text(d,40,148,'同一条可见肤缘，分别放大露肤入口与颏侧出口。短彩线从内部穿过可见边，橙点为外侧样点。',
            'Entry and exit. Short transects start inside. Orange marks the outside sample.',24)
    for i,code in enumerate(('head.cheek.left','head.cheek.right')):
        data=list(frames(p,r,code))
        for idx in (0,1):
            y=184+(i*2+idx)*424
            def clip(path):
                return path[-5:] if idx else path[:5]
            bounds=sp.box([q for f in data for q in clip(f[3])],.27)
            for j,f in enumerate(data):
                xy,left,width=canvas(b,w,f,bounds,y+36,323,j,len(data))
                pts=clip(f[3])
                side=code.split('.')[-1]
                zh,en=label(w,j,f)
                sp.text(d,left,y+13,zh+'   /   '+side+('   颏侧收尾' if idx else '   初见肤缘'),
                        en+'   /   '+side+('   exit' if idx else '   entry'),23,COLORS[j],True,width)
                edge=f[4]['edge']
                note=edge['kind']+'   '
                if edge['kind']!='unknown':
                    sp.trace(d,xy,pts,COLORS[j])
                    for num,inside,actual,outside in edge['probes']:
                        if f[3][num-1] not in pts:
                            continue
                        a,t,c=cmp.register(f[2],[inside,actual,outside]) if f[2] else [inside,actual,outside]
                        d.line([xy(a),xy(c)],fill=sp.INK,width=2)
                        dot(d,xy,a,sp.TEAL)
                        dot(d,xy,c,sp.RUST)
                        dot(d,xy,t,sp.INK)
                    if len(pts)>=3:
                        a,m,z=pts[-3:] if idx else pts[:3]
                        theta=lambda t,u:math.degrees(math.atan2(u[0]-t[0],u[1]-t[1]))
                        delta=math.remainder(theta(m,z)-theta(a,m),360)
                        sag=cmp.segment_distance(a,z,m)
                        note+=f'Δ {delta:+.1f}°    d {sag:.2f} px    ± {f[5]["uncertainty_px"]:g} px'
                sp.text(d,left,y+388,note,size=21,limit=width)
    sp.text(d,40,1900,'Δ 为邻段方向变化。d 为中点至短弦的距离。两段很短时方向不稳，保留原观测并另看灰模与斜面。',
            'Delta is local turning. d is midpoint deviation. Check short turns against clay views.',22)


def locks_page(b,d,w,p,r,groups):
    sp.text(d,40,150,'每条母束有一条短横线标宽。先看编号末梢，再看回钩、发间留白和亮暗线是否独立。',
            'Short crossbars show guide width. Compare tips, returning hooks, gaps, ridges and valleys.',24)
    for i,(view,keys) in enumerate(groups):
        spec=p['locks']['views'][view]
        data=list(frames(p,r,spec['track']))
        packs=[]
        for phase,_,mat,*rest in data:
            paths=({k:v['path'] for k,v in spec['items'].items()} if phase=='source' else
                   r['locks']['views'][view][phase])
            packs.append({key:(cmp.register(mat,paths[key]) if mat else paths[key]) for key in keys})
        y=182+i*620
        bounds=sp.box([pt for values in packs for path in values.values() for pt in path],.12)
        for j,f in enumerate(data):
            xy,left,width=canvas(b,w,f,bounds,y+32,471,j,len(data))
            zh,en=label(w,j,f)
            sp.text(d,left,y+10,zh+'    /    '+view,en+' / '+view,23,COLORS[j],True,width)
            for index,key in enumerate(keys):
                color=sp.PALETTE[index%len(sp.PALETTE)]
                kind=spec['items'][key]['kind']
                ps=packs[j][key]
                if kind=='guide':
                    d.line([xy(ps[1]),xy(ps[2])],fill=sp.INK,width=3)
                sp.trace(d,xy,locks.spine(kind,ps),color)
                x,z=xy(ps[-1])
                d.text((x+4,z-4),str(index+1),anchor='ls',fill=color,stroke_width=2,stroke_fill=sp.WHITE,font=sp.font(21,True))
        for index,key in enumerate(keys):
            x=40+420*(index%4)
            sp.text(d,x,y+535+36*(index//4),str(index+1)+'   '+key+'   '+spec['items'][key]['kind'],
                    size=21,color=sp.PALETTE[index%len(sp.PALETTE)],bold=True,limit=408)


def strokes(b,d,w,p,r,cuts):
    source=p['linework']
    report=g.stroke_report(w,p,r)
    sp.text(d,40,146,'两点间为实际采样线段，中间白圈标双侧半高。宽度折回参考图像素，C 为较弱侧的亮度差。',
            'White rings mark half-height crossings. Width in reference pixels, C = weaker contrast.',23)
    phases=['source','after','export'] if r else ['source']
    for i,(zone,n) in enumerate(cuts):
        row=report['regions'][zone]
        bounds=sp.box(source['regions'][zone]['cuts'][n],.32)
        y=175+i*240
        for j,phase in enumerate(phases):
            if j:
                check=r['linework']
                mat=cmp.transform(check[phase+'_axis'],source['axis'])
                cut=check['regions'][zone][phase][n]
            else:
                mat=None
                cut=source['regions'][zone]['cuts'][n]
            f=(phase,report['frames'][phase]['image'],mat)
            xy,left,width=canvas(b,w,f,bounds,y+32,153,j,len(phases))
            reading=row[phase][n]
            a,z=cmp.register(mat,cut) if mat else cut
            d.line([xy(a),xy(z)],fill=COLORS[j],width=1)
            for q in (a,z):
                dot(d,xy,q,COLORS[j])
            pts=reading.get('half_xy',[])
            for q in (cmp.register(mat,pts) if mat else pts):
                x,h=xy(q)
                d.ellipse((x-5,h-5,x+5,h+5),outline=sp.WHITE,width=2)
            zh,en=origins.tag(w,f[1]) if not j else ({'after':'改后','export':'交换件'}[phase],phase)
            prefix=f'{zone}   #{n+1}    /    '
            sp.text(d,left,y+9,prefix+zh,prefix+en,21,COLORS[j],True,width)
            label=reading['status']
            if reading['width_ref_px'] is not None:
                label+=f'     {reading["width_ref_px"]:.2f} px     C {reading["contrast"]:.1f}'
            sp.text(d,left,y+210,label,size=22,limit=width)


def draw(w,row,token,i,total):
    from . import profile_plates, mark_plates
    kind,data=row
    height={'grid':1770,'levels':1924,'edges':1950,'locks':195+620*len(data[2] or []),'profile':1590,
            'strokes':182+240*len(data[2] or []),'fringe':2220,'crown':1355,'marks':0}[kind]
    if kind=='marks':
        height=mark_plates.height(data[2])
    if kind=='crown':
        height+=41*(data[2][1]-data[2][0])
    if kind=='fringe':
        height=740+372*len(data[2][1])
    board,d=sp.sheet(*TITLES[kind],token,i,total,height)
    {'grid':face_grid,'levels':levels,'edges':edges,'locks':locks_page,'strokes':strokes,
     'profile':profile_plates.chest,'fringe':profile_plates.bangs,'crown':profile_plates.crown,
     'marks':mark_plates.draw}[kind](board,d,w,*data)
    return board
