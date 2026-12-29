"""Local plates use the same camera frame as the full comparisons."""
from . import session_plates as sp, detail_plates as dp, side_profile as side


def crown(b,d,w,p,r,chunk,labels=None):
    from . import hair_flow as flow, comparison as cmp, crown_scan, transects
    frames=list(dp.frames(p,r,flow.CODE))
    entry=frames[0][4]
    spec=entry['bands']
    err=frames[0][5]['uncertainty_px']
    rows=[flow.read(entry,f[3],err,source=j==0) for j,f in enumerate(frames)]
    lower,upper=chunk
    bandset=[track[lower:upper] for track in rows]
    lefts=(40,600,1160) if r else (40,)
    span=540 if r else 1660
    paths=[pt for band in bandset for row in band for pt in row['points'].values()]
    context=sp.box(paths,.31)
    area=sp.box(paths,.06)
    sp.text(d,42,153,'青色为外缘，紫色为分界，赭色为多线。空圈标出待辨的暗带，可能来自描线、交叠或明暗变化。遮挡处断线。',
            'Teal edges, violet divisions, rust extra strokes. Rings indicate dark troughs for review, including shadows.',24)
    for j,(f,left,table) in enumerate(zip(frames,lefts,bandset)):
        names=labels[j] if labels else dp.label(w,j,f)
        sp.text(d,left,212,*names,29,dp.COLORS[j],True,320)
        sp.panel(b,w,f[1],(left,248,span,440),context,f[2])
        xy=sp.panel(b,w,f[1],(left,702,span,426),area,f[2])
        raw=flow.read(entry,f[4]['path'],err,source=j==0)[lower:upper]
        with transects.samples(w) as read:
            dark=crown_scan.sweep(read(f[1]),table,raw,err)
        for scan in dark:
            for pt in scan['unassigned'] if scan else []:
                x,y=xy(pt)
                d.ellipse((x-5,y-5,x+5,y+5),outline=sp.WHITE,width=3)
                d.ellipse((x-5,y-5,x+5,y+5),outline=sp.RUST,width=2)
        for row in table:
            pt=row['points']
            if 'left' in pt and 'right' in pt:
                d.line((xy(pt['left']),xy(pt['right'])),fill='#FAF6EA',width=1)
        for i,key in enumerate(['left','right',*spec['lines']]):
            col=sp.TEAL if i<2 else sp.VIOLET
            prev=None
            for row in table:
                pt=row['points'].get(key)
                if pt is not None:
                    if prev is not None:
                        guide(d,xy,prev,pt,col)
                    dp.dot(d,xy,pt,col,5)
                prev=pt
        if j:
            for stroke in f[4].get('extra_lines',{}).values():
                pts=cmp.register(f[2],stroke['path'])
                last=None
                for pt in pts:
                    inside=area[0]<=pt[0]<=area[2] and area[1]<=pt[1]<=area[3]
                    if inside:
                        if last is not None:
                            guide(d,xy,last,pt,sp.RUST)
                        dp.dot(d,xy,pt,sp.RUST,5)
                    last=pt if inside else None
        key=next(iter(spec['lines']),None)
        cols=[('原图 y','Ref y'),('左 x','Left'),('右 x','Right'),('宽度','Width'),('内线 x','Line')]
        for m,(cn,en) in enumerate(cols):
            sp.text(d,left+4+m*106,1174,cn,en,21,sp.INK,True,103)
        for idx,row in enumerate(table):
            y=1224+idx*41
            if idx%2==0:
                d.rectangle((left,y-19,left+span,y+18),fill=sp.WHITE)
            def get(name):
                return row['points'].get(name,[None])[0]
            seq=(bandset[0][idx]['y'],get('left'),get('right'),row['width'],get(key))
            for m,q in enumerate(seq):
                sp.text(d,left+4+m*106,y,value(q),size=21,color=sp.VIOLET if m==4 else sp.INK,bold=m==3,limit=100)
    line=next(iter(spec['lines']),'—')
    sp.text(d,42,b.height-90,'横坐标向画右增大。表中第一条内线为 '+line+'，其余分界见逐站记录。单位为原图像素，读数误差约 ±'+str(err)+' px。',
            'X increases to screen right. First internal trace in table: '+line+'. All positions in reference px. ±'+str(err)+' px.',23)
    sp.text(d,42,b.height-44,'只核对这段可见发缘，沿发色与外描线的交界取点。逐条比对分缝、搭接与线尾，外宽相近仍可能有多线。',
            'Measure at the hair side of the outline. A width match alone cannot verify seams, overlaps or line endings.',22)


def bangs(b,d,w,p,r,group):
    from . import fringe
    code,segment=group
    frames=list(dp.frames(p,r,code))
    entry=frames[0][4]
    u=frames[0][5]['uncertainty_px']
    records=[fringe.read(entry,f[3],u,source=j==0) for j,f in enumerate(frames)]
    overall=sp.box([pt for f in frames for pt in f[3]],.43)
    is_side=code==fringe.SIDE
    view='纯侧' if is_side else '正面'
    sp.text(d,42,154,view+'  /  先看眉眼遮挡。横切为局部束宽或露肤宽，紫点为分叉，短线指向梢端。距离折回参考像素。',
            ('Profile' if is_side else 'Front')+'  /  Cuts mark strand width or exposed space. Violet dot at split. Lengths in reference px.',25)
    single=len(frames)==1
    cells=[(40,1660)] if single else [(40+i*560,540) for i in range(3)]
    for j,((left,width),f) in enumerate(zip(cells,frames)):
        sp.text(d,left,212,*dp.label(w,j,f),26,dp.COLORS[j],True,480)
        sp.panel(b,w,f[1],(left,245,width,396),overall,f[2])
    for i,(kind,key,a,z) in enumerate(segment):
        rows=[data[kind][key] for data in records]
        strand=kind=='strands'
        label='束宽与梢向' if strand else '额窗与遮挡'
        y=686+i*372
        sp.text(d,40,y,key+'    /    '+label,key+'    /    '+('Widths and tip' if strand else 'Window'),25,sp.INK,True,630)
        if strand:
            sp.text(d,702,y,'上段、近梢两处宽度  /  近梢截面中点指向发尖，朝画右为正',
                    'Two widths  /  Angle from downward vertical to image right',21,sp.INK)
        else:
            sp.text(d,702,y,'同高露肤宽度  /  两缘相接记 0，无法辨认的层位省略',
                    'Visible width at matching heights. Closed = 0. Hidden levels excluded.',21,sp.INK)
        allpts=[point for row in rows for cut in row['cuts'][a:z] for point in cut]
        if strand:
            allpts.extend(pt for row in rows for pt in (row['tip'],row['split']) if pt is not None)
        bounds=sp.box(allpts,.31)
        for j,(row,f,(left,width)) in enumerate(zip(rows,frames,cells)):
            col=dp.COLORS[j]
            xy=sp.panel(b,w,f[1],(left,y+32,width,258),bounds,f[2])
            for cut in row['cuts'][a:z]:
                sp.trace(d,xy,cut,col)
            if strand:
                if row['split'] is not None:
                    dp.dot(d,xy,row['split'],sp.VIOLET,7)
                if row['centers']:
                    guide(d,xy,row['centers'][-1],row['tip'],sp.INK)
                dp.dot(d,xy,row['tip'],sp.INK,6)
                metrics='  ·  '.join(value(v) for v in row['widths_px']) or '—'
                note=metrics+' px    /    '+value(row['heading_deg'],'°')
            else:
                note='    '.join(f'y{y0:.1f}   {v:.1f}px' for y0,v in
                                 zip(row['ys'][a:z],row['widths_px'][a:z]))
            sp.text(d,left+4,y+325,note,size=23,color=col,bold=True,limit=width-5)
    sp.text(d,42,685+len(segment)*372,'点位取最后可见处。遮挡和读数限制详见同编号记录。不要用发窗宽度反推单束厚度。',
            'Only visible tips. See keyed notes for occlusion. Window width cannot determine 3D thickness.',22)


def value(number,suffix=''):
    return '—' if number is None else f'{number:.1f}'+suffix


def guide(d,xy,a,b,color,width=3):
    pts=[xy(a),xy(b)]
    d.line(pts,fill=sp.WHITE,width=width+2)
    d.line(pts,fill=color,width=width)


def chest(b,d,w,p,r,labels=None):
    frames=list(dp.frames(p,r,side.CODE))
    entry=frames[0][4]
    u=frames[0][5]['uncertainty_px']
    out=[side.read(entry,f[3],u,source=j==0) for j,f in enumerate(frames)]
    full=out[0]['extent']=='full'
    cloud=[pt for f in frames for pt in f[3]]
    bounds=sp.box(cloud,.19)
    context=sp.box(cloud,.74)
    layer=dict(cloth='衣缘',skin='皮肤',ink='笔触')[out[0]['layer']]
    sp.text(d,42,155,f'同相机标尺   /   {layer}   /   每条弧只取连续可见段。标记位置来自原始取点，短横线按折线插值。误差 ±{u:g} px',
            f'Same scale   /   {out[0]["layer"]}   /   Measured dots, interpolated cuts, no hidden anatomy.  ±{u:g} px',25)
    single=len(frames)==1
    for j,(f,a) in enumerate(zip(frames,out)):
        name,en=labels[j] if labels else dp.label(w,j,f)
        left=40+560*j
        col=dp.COLORS[j]
        sp.text(d,left,213,name,en,29,col,True,350)
        if single:
            sp.panel(b,w,f[1],(40,252,818,906),context,f[2])
            sp.text(d,883,213,'可见轮廓与局部转向','Outline and local turn',28,col,True)
            xy=sp.panel(b,w,f[1],(882,252,818,906),bounds,f[2])
        else:
            sp.panel(b,w,f[1],(left,252,540,380),context,f[2])
            xy=sp.panel(b,w,f[1],(left,646,540,516),bounds,f[2])
        path=f[3]
        if full:
            guide(d,xy,path[0],path[-1],sp.INK,2)
            for row in a['rows']:
                if row['x'] is not None:
                    guide(d,xy,(row['x'],row['y']),(row['chord'],row['y']),col,2)
            if a['near_px'] is not None:
                shift=(-1 if a['facing']=='left' else 1)*(bounds[2]-bounds[0])*.085
                x=a['point'][0]+shift
                guide(d,xy,(x,a['start_y']),(x,a['end_y']),sp.INK,4)
                for y in (a['start_y'],a['end_y']):
                    guide(d,xy,(x-.28*shift,y),(x+.28*shift,y),sp.INK,3)
        sp.trace(d,xy,path,col)
    if not full:
        sp.text(d,42,1215,'仅有局部可见。断口未跨接，前缘高度、整段转向与前出量均保留为未知。',
                'Fragment only. No chord, full turn or forward span across occlusion.',28,sp.RUST,True)
        sp.text(d,42,1272,entry['occlusion'],'See occlusion in the source record.',25)
        return
    sp.text(d,42,1210,'相对上下两端连线的前出量   /   px','Forward of chord   /   px',28,sp.INK,True)
    sp.text(d,42,1257,'高度','Level',23,sp.INK,True)
    for i,t in enumerate(side.LEVELS):
        sp.text(d,214+i*126,1257,f'{100*t:g}%',size=22,color=sp.INK,bold=True)
    for j,a in enumerate(out):
        zh,en=labels[j] if labels else dp.label(w,j,frames[j])
        col=dp.COLORS[j]
        y=1308+j*55
        d.rectangle((40,y-24,1075,y+23),fill=sp.WHITE)
        sp.text(d,53,y,zh,en,22,col,True,145)
        for i,q in enumerate(a['rows']):
            sp.text(d,214+i*126,y,value(q['projection_px']),size=24,color=col,bold=True)
    sp.text(d,1110,1210,'最前段和两端走向','Span and end slopes',28,sp.INK,True)
    for x,(a,z) in zip((1110,1315,1515),(('高度 px','Span px'),('上段','Upper'),('下段','Lower'))):
        sp.text(d,x,1257,a,z,23,sp.INK,True)
    for j,a in enumerate(out):
        y=1308+j*55
        d.rectangle((1100,y-24,1700,y+23),fill=sp.WHITE)
        for x,s in zip((1110,1315,1515),(value(a['near_px']),value(a['rise_deg'],'°'),value(a['return_deg'],'°'))):
            sp.text(d,x,y,s,size=24,color=dp.COLORS[j],bold=True)
    sp.text(d,42,1490,f'括号量距最前点不超过 {u:g} px 的连续高度。上、下各取四分之一段，角度从向下的竖线开始量，朝前为正。',
            f'Bracket within {u:g} px of the front. Angles of first and last quarter from downward vertical. Forward is positive.',24)
    sp.text(d,42,1536,'同高多交点或前缘被截断时，相应读数留空。上图按稳定锚点配准，下表按各自弧高分段。衣缘无法证明衣下的体积。',
            'Ambiguous readings stay blank. Images use common anchors. Rows use relative height. A garment does not determine hidden volume.',23)
