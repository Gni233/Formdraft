"""Read original pixels near a named station. Never bridge gaps or auto-snap landmarks."""
from contextlib import contextmanager
import math

import cw as c
from .comparison import segments, shape_type


@contextmanager
def samples(w):
    """Keep just the last decoded image for the lifetime of this map."""
    latest=None
    image=None

    def read(name):
        nonlocal latest,image
        if name!=latest:
            from PIL import Image
            with Image.open(c.safe(w,name)) as src:
                c.require(getattr(src,'n_frames',1)==1 and src.getexif().get(274,1)==1,
                          '站位核对需要方向已应用的单帧图')
                if image is not None:
                    image.close()
                image=src.convert('RGBA')
                latest=name
        return image
    try:
        yield read
    finally:
        if image is not None:
            image.close()


def normals(item,curve):
    """Directed normal in y-down image coordinates, or None at an isolated point."""
    path=item['path']
    result=[None]*len(path)
    if curve:
        for segment in segments(item):
            for i in segment:
                vectors=[]
                for a,b in ((i-1,i),(i,i+1)):
                    if a in segment and b in segment:
                        u,v=path[a],path[b]
                        length=math.dist(u,v)
                        if length>1e-8:
                            vectors.append(((u[1]-v[1])/length,(v[0]-u[0])/length))
                dx=sum(x for x,_ in vectors)
                dy=sum(y for _,y in vectors)
                size=math.hypot(dx,dy)
                if size>1e-8:
                    result[i]=(dx/size,dy/size)
    return result


def scan(im,code,item,width=12):
    """Integer pixel centers. Keep the nearest sample, alpha and out-of-image gaps."""
    c.require(type(width) in (int,float) and math.isfinite(width) and 2<=width<=128,
              '横切总长 --span 为 2 至 128 个原图像素')
    c.require(im.mode=='RGBA','取样需 RGBA')
    path=item.get('path')
    c.require(isinstance(path,list) and path and all(
        isinstance(pt,(list,tuple)) and len(pt)==2 and all(type(v) in (int,float)
        and math.isfinite(v) for v in pt) for pt in path),'请先填入有效站位 path')
    half=int(width/2)
    rows=[]
    for i,((x,y),normal) in enumerate(zip(path,normals(item,shape_type(code,item)=='curve')),1):
        dx,dy=normal or (1.,0.)
        line=[]
        for delta in range(-half,half+1):
            a,b=math.floor(x+dx*delta+.5),math.floor(y+dy*delta+.5)
            rgba=None
            if 0<=a<im.width and 0<=b<im.height:
                rgba='#%02x%02x%02x%02x'%im.getpixel((a,b))
            line.append([a,b,rgba])
        rows.append(dict(station=i,axis='normal' if normal else 'horizontal',
                         center=line[half],cut=line))
    return rows


def bands(rows):
    """A ribbon per row. Pointer strokes stay outside the center swatch."""
    out=[]
    for row in rows:
        x,y,rgba=row['center']
        point=f'#{row["station"]}　({x}, {y})'
        mode='横' if row['axis']=='horizontal' else '法'
        chips=''.join(f'<i style="background:{colour or "transparent"}" '
                      f'title="{j-len(row["cut"])//2:+}　({a}, {b})　{colour or "越界"}"></i>'
                      for j,(a,b,colour) in enumerate(row['cut']))
        out.append(f'<div><code>{point}</code><span>{chips}</span><code>{mode}　{rgba or "越界"}</code></div>')
    return ('<details class="cuts"><summary>原尺寸像素横切　/　核对站位落在何处</summary>'
            '<p>三角所指为测点，右列为中心 RGBA。法线按路径方向在画面内顺时针转 90°。'
            '分离点或无切向时沿屏幕向右。悬停查看像素坐标。色带变化只供定位，断口不相连。</p>'
            +''.join(out)+'</details>')
