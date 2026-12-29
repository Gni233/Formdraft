"""Register three observations in the reference pixel frame, without mirroring."""
import math
from .assignments import is_arc
from .observations import evidence_points
from . import paired_eyes, cheek_trace, lid_profile, side_profile, fringe, hair_flow, facial_marks

# Use these only for uninterrupted contours. Secondary points can be disjoint.
CURVES = {
    'head.cheek','head.mandible','head.vault','face.corner','eye.fissure','eye.upperlash',
    'eye.brow','hair.lock','hair.part','hair.temple','hair.tip','garment.hem','garment.collar'
}


def first_method(plate):
    return dict(plate=plate,focus='',application='',axis=[],axis_names=[],witness=[],witness_name='',landmarks=[],uncertainty_px=None)


PHASES = ('before','after')


def is_lid(code):
    return code.startswith(('eye.fissure.','eye.lower.'))


def gaps(item):
    return {s['stations'][0] for s in item.get('lid',{}).get('spans',[])
            if s.get('kind')=='gap'}


def segments(item):
    """Return visible ranges of station indices, never a stroke across hidden lid."""
    start=0
    for end in sorted(gaps(item)):
        yield range(start,end)
        start=end
    yield range(start,len(item['path']))


def arc_template():
    return dict(basis='',layer='',turn=[],volume='',axis=[],landmarks=[],uncertainty_px=None)


def profiles(p,r=None):
    """Feed the same registration, overlay and residual code one trace at a time."""
    main=p['method']['focus']
    codes=[main]+[c for c,x in p['focus'].items() if c!=main and 'absent' not in x]
    for code in codes:
        item=p['focus'][code]
        method=dict(p['method'],focus=code)
        reg=item['arc'] if is_arc(code) else item.get('registration',{})
        if item.get('source')!=p['focus'][main].get('source'):
            for key in ('axis','witness','witness_name','axis_names','uncertainty_px'):
                method.pop(key,None)
        if code!=main:
            method['landmarks']=item.get('landmarks',[])
        for key in ('axis','landmarks','uncertainty_px','witness','witness_name','axis_names'):
            if key in reg:
                method[key]=reg[key]
        excerpt=None
        if r is not None:
            samples=r['remeasure']
            if code!=main:
                group='arcs' if is_arc(code) else 'features'
                if code not in samples.get(group,{}):
                    raise ValueError(code+' 缺同一段的复测。请按新版 prepare 生成的 remeasure.'+group+' 填写。')
                samples=samples[group][code]
            excerpt={key:(samples[key].get('image') if code!=main else None) or r[key] for key in PHASES}
            excerpt['remeasure']=samples
        yield code,dict(p,method=method),excerpt


def remeasure(p):
    result={}
    for code,one,_ in profiles(p):
        row={name:dict(axis=[],path=[]) for name in PHASES}
        if code==hair_flow.CODE:
            for sample in row.values():
                sample['extra_lines']=None
        if code=='eye.axis':
            for sample in row.values():
                sample['grid']=paired_eyes.grid_template()
        if 'witness' in one['method']:
            for sample in row.values():
                sample['witness']=[]
        if is_arc(code):
            for sample in row.values():
                sample['layer']=''
                if 'edge' in p['focus'][code]:
                    sample['edge']=cheek_trace.remeasure(p['focus'][code]['edge'])
        if code==p['method']['focus']:
            result.update(row)
        else:
            for sample in row.values():
                sample['image']=''
            result.setdefault('arcs' if is_arc(code) else 'features',{})[code]=row
    return result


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
    default='curve' if code in CURVES or is_arc(code) else 'points'
    kind=item.get('kind',default)
    if kind not in ('curve','points'):
        raise ValueError(code+' 的 kind 只接受 curve 或 points')
    if default=='curve' and kind=='points' and not str(item.get('occlusion','')).strip():
        raise ValueError(code+' 连续线改为分离点时注明遮挡或断口 occlusion')
    return kind


def trace(code,item,size):
    path=item['path']
    if is_arc(code):
        if shape_type(code,item)!='curve':
            raise ValueError(code+' 只描连续可见的一段，断口另起同前缀子项')
        if is_lid(code) and not item['arc']['turn']:
            evidence_points(path,size,code,True)
            return dict(segments='按 lid.spans 分段复核，不指定单一转向。')
        if item['arc']['turn']==[] and str(item.get('occlusion','')).strip():
            evidence_points(path,size,code,False)
            if any(a==b for a,b in zip(path,path[1:])):
                raise ValueError(code+' 断口旁有重复采样点')
            return dict(unknown_turn=item['occlusion'])
    evidence_points(path,size,code,True)
    if shape_type(code,item)!='curve':
        return {}
    if len(path)<5:
        raise ValueError(code+' 需两段以上的形态变化。每段保留两端和中间实测点，遮挡处断开另记。')
    if any(a==b for a,b in zip(path,path[1:])):
        raise ValueError(code+' 连续路径中出现重复采样点')
    hidden=gaps(item)
    errors=[segment_distance(path[i-1],path[i+1],path[i]) if i not in hidden and i+1 not in hidden else 0.
            for i in range(1,len(path)-1)]
    worst=max(range(len(errors)),key=errors.__getitem__)
    result=dict(omit_index=worst+2,omit_error_px=round(errors[worst],4))
    if is_arc(code):
        result.update(turn=turn_reading(code,path,item['arc']['turn']))
        a,b=item['arc']['turn']
        if hidden.intersection(range(a-1,b+1)):
            raise ValueError(code+' 不可跨越眼睑遮挡算入出角。将 turn 留空，改用 lid.spans 分段。')
    return result


def turn_reading(code,path,turn):
    """Author marks the transition. Report adjacent secants, never infer an ideal corner."""
    if (not isinstance(turn,list) or len(turn)!=2 or any(type(i)!=int for i in turn)
            or not 1<turn[0]<=turn[1]<len(path)):
        raise ValueError(code+' 用 turn=[起号,止号] 标过渡段，点号从 1 起，两端各留邻点。遮住转折时填 [] 和 occlusion。')
    i,j=turn[0]-1,turn[1]-1
    def direction(n):
        a,b=path[n:n+2]
        return round(math.degrees(math.atan2(b[0]-a[0],b[1]-a[1])),2)
    return dict(zone_px=[path[i],path[j]],in_deg=direction(i-1),out_deg=direction(j),
                end_deg=direction(len(path)-2))


def check_frame(code,method,entry,where='参考'):
    """Check spatial independence in reference pixels, after validating coordinates."""
    axis=method['axis']
    u=method['uncertainty_px']
    marks=[*axis,method['witness']]
    (x0,y0),(x1,y1),pt=marks
    gap=abs((x1-x0)*(pt[1]-y0)-(y1-y0)*(pt[0]-x0))/math.dist(*axis)
    if gap<=u:
        raise ValueError(f'{code} {where} C 离 AB 直线仅 {gap:.2f} px，落在读图误差内。另选清晰、稳定、远离标尺直线的第三点。')
    path=entry['path']
    curve=shape_type(code,entry)=='curve'
    for name,t in zip('ABC',marks):
        nearest=min(math.dist(t,p) for p in path)
        if curve and len(path)>1:
            nearest=min([nearest]+[segment_distance(path[i-1],path[i],t)
                                   for i in range(1,len(path)) if i not in gaps(entry)])
        if nearest<=u:
            raise ValueError(f'{code} {where} 标记 {name} 距待测站或连续弧仅 {nearest:.2f} px。'
                             '用待测点对齐会消去它的偏差，用它校验会混淆改形与相机。'
                             '改用保护区的非共线三点。局部形状另用端点比较，不能取代独立定位。见 COMPARE.md。')


def calibrate(packet,size):
    method=packet['method']
    code=method['focus']
    entry=packet['focus'][code]
    check_axis(method['axis'],size)
    names=method['landmarks']
    if (not isinstance(names,list) or len(names)!=len(entry['path']) or
        not all(isinstance(s,str) and s.strip() for s in names) or len(set(names))!=len(names)):
        raise ValueError(code+' 在 '+('arc' if is_arc(code) else 'method')+'.landmarks 按顺序给每站不同的名称。')
    tol=method['uncertainty_px']
    if type(tol) not in (int,float) or not math.isfinite(tol) or tol<=0:
        raise ValueError('用 uncertainty_px 写明实际读图误差，在 scale 解释分辨率和锚点依据')
    result=trace(code,entry,size)
    if 'witness' in method:
        check_witness(method['witness'],method['axis'],size,code)
        check_frame(code,method,entry)
    if code==side_profile.CODE:
        result['profile']=side_profile.read(entry,entry['path'],tol)
    if code in fringe.CODES:
        result['fringe']=fringe.read(entry,entry['path'],tol)
    if code==hair_flow.CODE:
        result['flow']=hair_flow.read(entry,entry['path'],tol)
    if code in facial_marks.TITLES:
        result['facial']=facial_marks.read(code,entry,entry['path'],tol)
    if code=='eye.axis':
        result['levels']=paired_eyes.source(entry,method)
        result['grid']=paired_eyes.grid(entry,method['axis'],size)
        result['neutral']=paired_eyes.construction(entry['path'],method['axis'],entry['alignment']['target_deg'])
    if is_lid(code):
        if entry['lid']['layer']!=entry['arc']['layer']:
            raise ValueError(code+' lid.layer 与 arc.layer 须量同一条边。')
        result['lid']=lid_profile.read(code,entry['path'],entry['lid'],tol)
    if code.startswith('head.cheek.') and 'edge' in entry:
        result['edge']=cheek_trace.read(code,entry['path'],entry['edge'],size,tol)
    return result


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



def reading(code,result):
    """Describe the deviation in the reference plane; keep explanations falsifiable."""
    q=result['uncertainty_px']
    points=result['stations']
    peak=max(points,key=lambda x:x['after']['distance'])
    start=next((x for x in points if x['after']['distance']>q),None)
    cx,cy=peak['after']['dx'],peak['after']['dy']
    if start:
        difficulty=f'从 {start["id"]} 开始超出读图误差。'
    else:
        difficulty='各实测站在本次读图误差内。'
    direction='、'.join(name+f'{abs(d):.2f} px' for d,name in
                    ((cx,'右' if cx>0 else '左'),(cy,'下' if cy>0 else '上')) if abs(d)>.001)
    if not direction:
        direction='偏移小于报告精度'
    i=points.index(peak)
    local=points[max(0,i-1):i+2]
    changes=[p['id'] for p in local if p['change']>q]
    if changes:
        difficulty+=' 邻域退步站 '+', '.join(changes)+'。'
    if code.startswith('head.cheek'):
        advice='从颏底回追到外眶下方。核对转向区的入出角，再查同高横切的支撑点。正面局部外偏而小斜面出现平台时，先分开侧墙宽度和前后支撑，保护颏底。'
    elif code==side_profile.CODE:
        advice='先看正侧图上胸、最前段、下弧和腰封接点在同高度的偏差，再比相对端点的前出量。整体偏移查体态，连续几层同向偏浅查上坡与下弧支撑。扣件、衣缘、衣下支撑另看。'
    elif code.startswith(('body.bust','body.waist','body.ratio','body.shoulder')):
        advice='对照肩袖、躯干和下段同层横宽，分开左右偏差。查看侧面与横切的前后极值。若衣缘外移而人体稳定，调整纸样和松量。'
    elif code.startswith(('body.palm','body.thumb','body.fingers','body.forearm')):
        advice='先对照解剖左右、掌背、拇根与食指根，换角核对甲面和轻屈，排除相机镜像和腕部旋转。'
    elif code in facial_marks.EYES:
        advice='核对墨尖、眼白终点、下笔的收尾是否分开。逐段看外睫宽度和进入下睑的方向。睁眼、半闭、全闭和侧看都要辨明层次。'
    elif code in (facial_marks.RIM,facial_marks.TEETH):
        advice='以口角弦为局部横向，分别量上口缘的拱高、齿白两端留白和齿白高度。再缩回整脸，核对相同表情下的嘴角、舌面和牙弓层序。'
    elif code.startswith(('eye.','rig.lids','rig.gaze')):
        advice='先固定眼位、头姿和视线。分别对照内外端、弧顶高与横位置，再看斜面眼白、眼睑接触和睫毛投影。'
    elif code==hair_flow.CODE:
        advice='把同高外宽拆成两侧发缘和内部主线的位置。沿每条线从起点跟到转向、收尾，逐层关闭描边、附加笔触和材质定位多线。保留支撑外弧，另核对发束搭接。'
    elif code in ('hair.tip','hair.temple'):
        advice='从末段前的稳定截面沿原走向收束。对照临近两束的留白、错落和末端转向。查侧视与斜面有没有折返、并团或遮住口角。'
    elif code in fringe.CODES:
        advice='分别读眉上、近眼的开窗宽度，检查分叉开始高度和末端转向。正面合格仍要转侧面看眼尾。侧面挡眼时先找最靠前的束缘，保护正面发梢。'
    elif code.startswith(('hair.','garment.','rig.attachment')):
        advice='先比根部和接缝位置，再比中段、末端和负形。用侧背面区分前后遮挡与真实宽度，保护挂点。'
    elif code.startswith('look.'):
        advice='锁定光照与曝光，看相同表面上明暗界线是否移动。换光检查高光响应，区分别处遮挡、法线与材质。'
    else:
        advice='回看相邻两站，区分整段平移、局部走向和遮挡。换一个角度复核，再决定改构造、改镜头或保留。'
    return dict(first_outside=start['id'] if start else None,peak=peak['id'],
                observed=difficulty+' 最大残差在 '+peak['id']+'，相对参考向画面'+direction+'。',
                next_check=advice)


def check_witness(point,axis,size,code):
    if not isinstance(point,list) or len(point)!=2 or not all(type(x) in (int,float) and math.isfinite(x) for x in point):
        raise ValueError(code+' 需要独立校验点 witness=[x,y]')
    if not all(0<=v<limit for v,limit in zip(point,size)):
        raise ValueError(code+' 第三点超出图像')
    dx,dy=(a-b for a,b in zip(*axis))
    if abs(dx*(point[1]-axis[0][1])-dy*(point[0]-axis[0][0]))<=1.e-6:
        raise ValueError(code+' 第三点不能与标尺共线')


def compare(p,r,dimensions):
    method=p['method']
    code=method['focus']
    original=p['focus'][code]
    path=original['path']
    aligned={}
    matrices={}
    witnesses={}
    for name in PHASES:
        entry=r['remeasure'][name]
        if is_arc(code) and entry.get('layer')!=original['arc']['layer']:
            raise ValueError(code+' '+name+' 复测须指明同一层，不能把衣缘、笔触和皮肤互换')
        size=dimensions[name]
        check_axis(entry['axis'],size)
        trace(code,dict(original,path=entry['path']),size)
        if len(entry['path'])!=len(path):
            raise ValueError(code+' 在 '+name+' 需逐点对应原图的命名站位。不能跨过遮挡补点。')
        mat=matrices[name]=transform(entry['axis'],method['axis'])
        if 'witness' in method:
            check_witness(entry.get('witness'),entry['axis'],size,code+' '+name)
            residual=math.dist(register(mat,[entry['witness']])[0],method['witness'])
            if residual>2*method['uncertainty_px']:
                raise ValueError(f"{code} {name} 第三点偏离 {residual:.2f} px。先核对同名点、镜头和姿态，暂不归因于造型。")
            witnesses[name]=round(residual,4)
        aligned[name]=register(mat,entry['path'])
        if 'witness' in method:
            sample=dict(method,witness=register(mat,[entry['witness']])[0])
            check_frame(code,sample,dict(original,path=aligned[name]),name)
    stations=[]
    for i,(x,y) in enumerate(path):
        record={'id':method['landmarks'][i]}
        for name in aligned:
            u,v=aligned[name][i]
            record[name]=dict(dx=round(u-x,3),dy=round(v-y,3),distance=round(math.hypot(u-x,v-y),3))
        record['change']=round(record['after']['distance']-record['before']['distance'],3)
        stations.append(record)
    threshold=method['uncertainty_px']
    result=dict(focus=code,matrices=matrices,stations=stations,uncertainty_px=threshold,
                outside=[v['id'] for v in stations if v['after']['distance']>2*threshold],
                largest=max(stations,key=lambda z:z['after']['distance'])['id'],
                regressions=[v['id'] for v in stations if v['change']>threshold])
    if is_arc(code):
        arc=original['arc']
        result.update(layer=arc['layer'],basis=arc['basis'],volume=arc['volume'])
        result['turns']={key:turn_reading(code,line,arc['turn'])
                         for key,line in dict(reference=path,**aligned).items()} if arc['turn'] else None
        result['occlusion']=original.get('occlusion')
    if code=='eye.axis':
        levels={'reference':paired_eyes.source(original,method)}
        grid={'reference':paired_eyes.grid(original,method['axis'],(float('inf'),)*2)}
        for key in PHASES:
            t=r['remeasure'][key]
            grid[key]=paired_eyes.grid(t,t['axis'],dimensions[key],math.hypot(*matrices[key][:2]))
            levels[key]=paired_eyes.measure(t['path'],t['axis'],original['alignment']['target_deg'],
                                            source_error=.5,neutral=True)
        result['levels']=levels
        result['grid']=grid
    if is_lid(code):
        lid=original['lid']
        reads=[lid_profile.read(code,path,lid,threshold)]
        reads.extend(lid_profile.read(code,aligned[n],lid,threshold,observed=True) for n in PHASES)
        result['lid']=lid_profile.compare(code,*reads,threshold)
    if code.startswith('head.cheek.') and 'edge' in original:
        # These are local, unregistered edge probes. Scale their uncertainty as well.
        reads=[cheek_trace.read(code,path,original['edge'],(float('inf'),)*2,threshold)]
        for key in PHASES:
            sample=r['remeasure'][key]
            scale=math.hypot(*matrices[key][:2])
            reads.append(cheek_trace.read(code,sample['path'],sample.get('edge'),
                                          dimensions[key],threshold/scale))
        result['edge']=cheek_trace.compare(code,*reads,threshold,matrices=matrices)
    if code==side_profile.CODE:
        result['profile']=side_profile.compare(original,aligned,threshold)
    if code in fringe.CODES:
        result['fringe']=fringe.compare(original,aligned,threshold)
    if code==hair_flow.CODE:
        result['flow']=hair_flow.compare(original,aligned,threshold,r['remeasure'],dimensions,matrices)
    if code in facial_marks.TITLES:
        result['facial']=facial_marks.compare(code,original,aligned,threshold)
    result['witness_px']=witnesses
    result['reading']=reading(code,result)
    return result
