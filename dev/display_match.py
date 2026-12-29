"""Compare matched final renders. These code-value checks do not grade the artwork."""
from collections import Counter

# A substantial same-channel shift across an area calls for investigation.
# These working limits are not a perceptual scale, a reference score or a color profile.
CHANNEL_LIMIT=32
AREA_LIMIT=.01


def template(topics):
    names=[k for k in topics if k not in ('whole','motion','expression','face','body','hands','skin')]
    if any(k in topics for k in ('face','body','hands','skin')):
        names.insert(0,'skin')
    return dict(glb_sha256='',export='',setup='',assessment='',other_views=[],
                sites={k:dict(feature='',at=[]) for k in names or ['whole']})


def pairs(review):
    item=review.get('display')
    need(isinstance(item,dict),'需要原生与重开 GLB 的实拍对照')
    yield review.get('after'),item.get('export'),item.get('sites')
    more=item.get('other_views',[])
    need(isinstance(more,list),'other_views 应为同机位对照组列表')
    for view in more:
        need(isinstance(view,dict),'另一视角应给出 native、export 和 sites')
        yield view.get('native'),view.get('export'),view.get('sites')


def risks(scene):
    """Flag a legal material combination for closer reading. Intent is not in the GLB."""
    counts=Counter()
    materials=scene.get('materials',[])
    for mesh in scene.get('meshes',[]):
        for part in mesh.get('primitives',[]):
            i=part.get('material')
            if i is None or 'COLOR_0' not in part.get('attributes',{}):
                continue
            m=materials[i]
            if ('KHR_materials_unlit' not in m.get('extensions',{}) and 'emissiveTexture' not in m
                    and any(float(q)>0 for q in m.get('emissiveFactor',[]))):
                counts[i]+=1
    return [dict(material=i,name=materials[i].get('name',''),primitives=n,
                 emissive=materials[i]['emissiveFactor']) for i,n in sorted(counts.items())]


def need(ok,why):
    if not ok:
        raise ValueError('display '+why+' 见 DISPLAY.md。')


def sample_points(a,b,xy,radius=2):
    """RGB medians and median paired change. These are not necessarily equal."""
    import numpy as np
    x,y=xy
    w,h=a.shape[1],a.shape[0]
    need(radius<=x<w-radius and radius<=y<h-radius,'取样方块必须完全在画面中')
    a0,b0=(im[y-radius:y+radius+1,x-radius:x+radius+1].reshape(-1,3).astype(np.int16)
           for im in (a,b))
    def value(t):
        return np.median(t,axis=0).astype(int).tolist()
    return dict(at=[x,y],native=value(a0),export=value(b0),shift=value(b0-a0))


def field(a,b):
    """A regular grid, including border tiles. Each tile gets 25 signed readings."""
    import numpy as np
    h,w=a.shape[:2]
    tile=max(5,round(max(h,w)/120))
    def axis(length):
        count=max(1,length//tile)
        return np.floor((np.arange(5*count)+.5)*length/(5*count)).astype(int).reshape(count,5)
    y,x=axis(h),axis(w)
    def pick(image):
        return image[y[:,None,:,None],x[None,:,None,:]].astype(np.int16)
    delta=pick(b)-pick(a)
    signed=np.median(delta,axis=(2,3)).astype(int)
    peak=np.max(np.abs(signed),axis=-1)
    # Prefer a detailed region over an empty corner if all shifts tie. This
    # does not change the score. An isolated raster difference is not a drift.
    energy=np.abs(delta).sum(axis=(2,3,4))
    if not energy.any():
        energy=np.ptp(pick(a),axis=(2,3)).sum(axis=2)
    where=np.where(peak==peak.max(),energy,-1)
    row,col=np.unravel_index(where.argmax(),where.shape)
    count=int((peak>CHANNEL_LIMIT).sum())
    return dict(tiles=int(peak.size),outside=count,center=[int(x[col,2]),int(y[row,2])],
                shift=signed[row,col].tolist(),tile_span=tile,grid=[len(x),len(y)])


def compare(native,reopened,sites,required=()):
    import numpy as np
    need(native.mode==reopened.mode=='RGB','两张图须使用同样的实际展示底色')
    need(native.size==reopened.size and min(native.size)>=5,'两张图要同分辨率、同裁幅')
    need(isinstance(sites,dict) and sites,'在 sites 为每个材质区选代表位置')
    need(set(required)<=set(sites),'还缺材质区 '+', '.join(sorted(set(required)-set(sites))))
    a,b=map(np.asarray,(native,reopened))
    grid=field(a,b)
    warnings=[]
    if grid['outside']>=4 and grid['outside']>AREA_LIMIT*grid['tiles']:
        warnings.append(f"整幅有 {grid['outside']}/{grid['tiles']} 个分区漂移，先检查相机、光照、色彩变换和材质")
    measured={}
    seen=set()
    for zone,record in sites.items():
        need(isinstance(record,dict) and isinstance(record.get('feature'),str)
             and record['feature'].strip(),zone+' 写明实测部位及颜色层')
        pos=record.get('at')
        need(isinstance(pos,list) and len(pos)==2 and all(type(i)==int for i in pos),
             zone+' 用最终 PNG 整数坐标 [x,y]')
        need(tuple(pos) not in seen,zone+' 要给独立位置')
        seen.add(tuple(pos))
        radius=record.get('radius',2)
        need(type(radius)==int and 1<=radius<=8,zone+' 半径用 1 至 8 像素')
        row=sample_points(a,b,pos,radius)
        measured[zone]=dict(row,feature=record['feature'],radius=radius)
        if max(map(abs,row['shift']))>CHANNEL_LIMIT:
            warnings.append(f"{zone} {pos} 重开后 RGB 偏移 {row['shift']}，核对纹理、顶点色和自发光")
    return dict(size=list(native.size),field=grid,sites=measured,blockers=warnings,
                channel_limit=CHANNEL_LIMIT,area_limit=AREA_LIMIT)


def plate(w,pair,token,num,total):
    from . import guided as g, session_plates as sp
    native,reopened,sites=pair
    with g.display_image(w,native) as a,g.display_image(w,reopened) as b:
        data=compare(a,b,sites)
    rows=data['sites']
    field_info=data['field']
    x,y=field_info['center']
    size=field_info['tile_span']
    width,height=data['size']
    board,pen=sp.sheet('重开交换件   /   同位置颜色对照','Reopened model at the same camera',token,num,total,
                       1410+len(rows)*65)
    sp.text(pen,40,151,'左、中为同尺寸整幅。右侧放大分区中位偏移最大的一处。编号对应下表各材质区。',
            'Matched frames. Right: tile with greatest channel shift. Numbers identify the sites below.',23)
    for j,(filename,title,en) in enumerate([(native,'原生工程','Native'),(reopened,'重开 GLB','Reopened GLB')]):
        left=40+560*j
        tint=(sp.VIOLET,sp.TEAL)[j]
        sp.text(pen,left,201,title,en,26,tint,True,530)
        project=sp.panel(board,w,filename,(left,230,540,902),(0,0,width,height))
        a,b=project([x,y])
        pen.rectangle((a-11,b-11,a+11,b+11),outline=sp.WHITE,width=5)
        pen.rectangle((a-11,b-11,a+11,b+11),outline=sp.RUST,width=2)
        for i,v in enumerate(rows.values(),1):
            a,b=project(v['at'])
            pen.ellipse((a-4,b-4,a+4,b+4),fill=tint,outline=sp.WHITE,width=1)
            pen.text((a+(6 if a<left+490 else -36),b-6),str(i),anchor='ls',fill=tint,
                     stroke_width=2,stroke_fill=sp.WHITE,font=sp.font(19,True))
        top=201+468*j
        sp.text(pen,1160,top,f'{title}   /   ({x}, {y})',f'{en}   /   ({x}, {y})',24,tint,True,530)
        radius=max(16,size*3)
        xy=sp.panel(board,w,filename,(1160,top+29,540,424),(x-radius,y-radius,x+radius,y+radius))
        a,b=xy((x,y))
        for dx in (-1,1):
            pen.line((a+dx*11,b,a+dx*26,b),fill=sp.WHITE,width=5)
            pen.line((a+dx*11,b,a+dx*26,b),fill=sp.RUST,width=2)
    count=field_info['outside']
    count_text=f"{count} / {field_info['tiles']}"
    peak='  '.join(f'{v:+d}' for v in field_info['shift'])
    sp.text(pen,40,1174,f'分区偏移超 {CHANNEL_LIMIT} 的数量    {count_text}          最大处 ΔRGB    {peak}',
            f'Tiles above {CHANNEL_LIMIT}    {count_text}       Peak tile ΔRGB    {peak}',
            26,sp.RUST if data['blockers'] else sp.TEAL,True)
    for x,zh,en in [(40,'材质区及实测位置','Site'),(620,'像素坐标','Pixel'),(850,'原生 RGB','Native RGB'),
                    (1130,'重开 RGB','Reopened RGB'),(1410,'配对差中位数','Median shift')]:
        sp.text(pen,x,1240,zh,en,23,sp.INK,True,275)
    for i,(key,v) in enumerate(rows.items(),1):
        y=1240+65*i
        pen.line((40,y-32,1690,y-32),fill='#ced8d5',width=1)
        sp.text(pen,40,y,f"{i:02}   {key}  /  {v['feature']}",f'{i:02}   {key}',22,bold=True,limit=570)
        sp.text(pen,620,y,str(tuple(v['at'])),size=22,limit=220)
        for x,k in [(850,'native'),(1130,'export')]:
            pen.rectangle((x,y-16,x+40,y+16),fill=tuple(v[k]),outline='#909891')
            sp.text(pen,x+54,y,'  '.join(map(str,v[k])),size=21,limit=211)
        delta=v['shift']
        sp.text(pen,1410,y,'   '.join(f'{s:+d}' for s in delta),size=22,bold=True,
                color=sp.RUST if max(map(abs,delta))>CHANNEL_LIMIT else sp.TEAL,limit=284)
    sp.text(pen,40,board.height-57,'RGB 为各区域中位数，偏移为逐像素重开值减原生值后取中位数。此表只比较显示一致性。',
            'RGB medians and median paired differences. Measures display consistency only.',22)
    return board
