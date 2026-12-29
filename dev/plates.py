"""Local vector evidence. Every source image is kept unmodified."""
import base64
from contextvars import ContextVar
import hashlib
import html
import math
from statistics import median


import cw as c
from .comparison import shape_type, register, profiles, turn_reading, segments
from . import atlas, origins, transects


def esc(value):
    return html.escape(str(value),quote=True)


_images=ContextVar('images',default=None)


def picture(w,name):
    table=_images.get()
    if table is not None and name in table:
        return table[name][0]
    info=_picture(w,name)
    if table is None:
        return info
    key='source-'+str(len(table))
    handle=(info[0],info[1],'#'+key)
    table[name]=(handle,'<image id="'+key+'" width="'+str(info[0])+'" height="'+str(info[1])+'" href="'+info[2]+'"/>')
    return handle


def _picture(w,name):
    from PIL import Image
    path=c.safe(w,name)
    with Image.open(path) as im:
        fmt={'PNG':'png','JPEG':'jpeg','WEBP':'webp'}.get(im.format)
        width,height=im.size
    c.require(fmt,'请登记 PNG、WebP 或 JPEG 图像')
    data=base64.b64encode(path.read_bytes()).decode('ascii')
    return width,height,f'data:image/{fmt};base64,{data}'


def coords(points):
    return ' '.join(f'{x:.5f},{y:.5f}' for x,y in points)


def series(path,curve,col,unit,tip,numbers=True,entry=None):
    parts=[]
    if curve:
        visible=segments(entry) if entry else [range(len(path))]
        for indices in visible:
            pts=coords([path[i] for i in indices])
            parts.append(f'<polyline points="{pts}" stroke="{col}" stroke-width="{unit*1.6}" '
                         'stroke-linejoin="round" fill="none"/>')
    for i,(x,y) in enumerate(path,1):
        label=esc(tip[i-1]) if isinstance(tip,list) else esc(tip)
        parts.append(f'<circle cx="{x}" cy="{y}" r="{unit*2.8}" fill="{col}" stroke="white" '
                     f'stroke-width="{unit*.85}"><title>{i} · {label} ({x:.2f}, {y:.2f})</title></circle>')
        if numbers:
            parts.append(f'<text x="{x+unit*4}" y="{y-unit*5}" font-size="{unit*10.8}" fill="{col}" '
                         f'font-weight="700" paint-order="stroke" stroke="white" stroke-width="{unit*2}">{i}</text>')
    return ''.join(parts)


def viewbox(points):
    xs,ys=zip(*points)
    w,h=max(xs)-min(xs),max(ys)-min(ys)
    size=max(w,h*1.35,12)*1.38
    cy=(min(ys)+max(ys))/2
    return f'{(min(xs)+max(xs)-size)/2} {cy-size/2.7} {size} {size/1.35}',size/490


def image_svg(im,transform=None):
    w,h,url=im
    xform='' if not transform else ' transform="matrix('+' '.join(str(v) for v in transform)+')"'
    if url.startswith('#'):
        return f'<use href="{url}"{xform}/>'
    return f'<image width="{w}" height="{h}" href="{url}"{xform}/>'


def panel(title,box,content,layout=''):
    return (f'<figure><figcaption>{esc(title)}</figcaption>'
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" {layout}>{content}</svg></figure>')


def overview(w,p,code,entry,axes=None):
    image=picture(w,entry)
    width,height,_=image
    unit=max(width,height)/550
    spans=''
    if p.get('width_source')==entry:
        for zone,col in WIDTH_COLORS.items():
            rows=p['widths'][zone]
            for y,left,right in rows:
                spans+=f'<path d="M{left},{y}H{right}" stroke="{col}" stroke-width="{unit*.78}" opacity=".55"/>'
            y,left,right=rows[len(rows)//2]
            spans+=f'<path d="M0,{y}H{width}" stroke="{col}" stroke-width="{unit}" stroke-dasharray="{unit*3} {unit*4}"/>'
            spans+=series([[left,y],[right,y]],True,col,unit,zone,False)
            spans+=f'<text x="{width-6*unit}" y="{y-6*unit}" fill="{col}" font-weight="bold" text-anchor="end" stroke="#fff" stroke-width="{unit*2}" paint-order="stroke" font-size="{unit*11}">{median([r-l for _,l,r in rows]):.1f} px</text>'
    if axes:
        (x,y),(a,b)=axes
        dx,dy=a-x,b-y
        cx,cy=(a+x)/2,(b+y)/2
        length=math.hypot(width,height)/math.hypot(dx,dy)
        for u,v in [(dx,dy),(-dy,dx)]:
            spans+=(f'<line x1="{cx-u*length}" y1="{cy-v*length}" x2="{cx+u*length}" y2="{cy+v*length}" '
                    f'stroke="#314e70" stroke-width="{unit}" stroke-dasharray="{unit*5},{unit*4}"/>')
        spans+=series(axes,True,'#314e70',unit,'对齐锚点',False)
    for i,(key,item) in enumerate(p['focus'].items()):
        if 'absent' in item or item['source']!=entry:
            continue
        col=COLORS[i%len(COLORS)]
        ink=series(item['path'],shape_type(key,item)=='curve',col,unit,key,False,item)
        if key==code and axes:
            # Repeat parallels in the dominant direction of the calibration axis.
            u,v=(dx,dy) if abs(dx)>=abs(dy) else (-dy,dx)
            for x,y in item['path']:
                ink+=(f'<line x1="{x-u*length}" y1="{y-v*length}" x2="{x+u*length}" y2="{y+v*length}" '
                      f'stroke="{col}" stroke-width="{unit*.7}" opacity=".7" stroke-dasharray="{unit*3},{unit*5}"/>')
        spans+=f'<g class="layer{i}">{ink}</g>'
    return panel('原坐标  /  '+entry+f'    {width} × {height}',f'0 0 {width} {height}',
                 image_svg(image)+'<g class="ink">'+spans+'</g>')


WIDTH_COLORS={'shoulder':'#007770','waist':'#bb461f','lower':'#6a41af'}
COLORS=['#006b62','#aa3414','#5b3fa7','#125499','#a22c66','#97600b','#2c5340']


def detail_block(w,p,r=None,measurement=None,*,read,roles):
    method=p['method']
    code=method['focus']
    item=p['focus'][code]
    names=method['landmarks']
    before=item['path']
    continuous=shape_type(code,item)=='curve'
    first=item['source']
    compare=measurement is not None
    source_label=origins.LABELS[roles.get(first,'unknown')][0]
    phases=[('reference',source_label,first,before,None,'#145686')]
    chips=transects.bands(transects.scan(read(first),code,item))
    if compare:
        for field,title,col in [('before','改前','#ac4118'),('after','改后','#00695c')]:
            matrix=measurement['matrices'][field]
            pts=register(matrix,r['remeasure'][field]['path'])
            phases.append((field,title,r[field],pts,matrix,col))
    box,unit=viewbox([pt for phase in phases for pt in phase[3]])
    arc=item.get('arc')
    note=''
    if arc:
        basis='自设目标' if arc['basis']=='designed' else '图上可见'
        note=(f'<p>{basis} · {esc(arc["layer"])}　{esc(item["feature"])} → {esc(item["control"])}'
              f'<br>体积假设与反证　{esc(arc["volume"])}　{esc(item.get("occlusion",""))}</p>')
        note+=('金色标记转向区。邻段方向以竖直向下为零，向画右偏为正。'
               if arc['turn'] else '转向未知。只比较这段可见边，不跨断口。')
    detail=''
    for stage,title,src,pts,mat,col in phases:
        bg=image_svg(picture(w,src),mat)
        overlay=series(before,continuous,'#145686',unit,names,False,item) if mat else ''
        ink=series(pts,continuous,col,unit,names,entry=item)
        if arc and arc['turn']:
            reading=turn_reading(code,pts,arc['turn'])
            title+=f'　入 {reading["in_deg"]:+.1f}°　出 {reading["out_deg"]:+.1f}°　末 {reading["end_deg"]:+.1f}°'
            i,j=arc['turn']
            ink=(f'<polyline points="{coords(pts[i-1:j]+[pts[j-1]])}" fill="none" stroke="#ffc641" '
                 f'stroke-linecap="round" stroke-width="{unit*10}" opacity=".75"/>'+ink)
        detail+=panel(title+'  /  '+src,box,bg+'<g class="ink"><g class="target">'+overlay+'</g>'+ink+'</g>')
    rows=''
    for i,(name,(x,y)) in enumerate(zip(names,before)):
        rows+=f'<tr><td>{i+1}  {esc(name)}</td><td>{x:.2f}, {y:.2f}</td>'
        if compare:
            result=measurement['stations'][i]
            for key in ('before','after'):
                a=result[key]
                rows+=f'<td>{a["dx"]:+.2f}, {a["dy"]:+.2f}</td>'
            change=result['change']
            color='#b33a16' if change>method['uncertainty_px'] else ('#006952' if change < -method['uncertainty_px'] else '#526372')
            rows+=f'<td style="color:{color}">{change:+.2f}</td>'
        rows+='</tr>'
    if compare:
        heads='<th>改前偏移 x, y</th><th>改后偏移 x, y</th><th>距离变化</th>'
        msg=('在参考图像素中比较。蓝色为参考，橙色为改前，绿色为改后。距离变化为正表示偏离更远。最大残差在 '
             +esc(measurement['largest'])+'。只有对齐锚点同义、视角与姿态相容时才解释偏差。')
    else:
        heads=''
        msg='预定复测点须能在同一角色的改前与改后图中重新找到。原图遮挡处断开，先换角度或缩小可比范围。'
    if compare:
        reading=measurement['reading']
        msg+=' '+esc(reading['observed'])+' '+esc(reading['next_check'])
        if measurement['witness_px']:
            msg+=' 第三点复核偏移 '+esc(measurement['witness_px'])+' px。'
    anchors=esc(method['axis'])
    return f'''<h2>{esc(code)}　同尺度复测</h2>{note}<section class="detail">{detail}</section>
<p>{msg}　锚点 {anchors}，读图误差约 {method["uncertainty_px"]} px，x 向右，y 向下。</p>
<table><thead><tr><th>站位</th><th>原坐标 x, y</th>{heads}</tr></thead><tbody>{rows}</tbody></table>
{chips}
'''


def document(w,k,p,r=None,measurement=None):
    # Each source is embedded once, even when dozens of detail panels reuse it.
    token=_images.set({})
    try:
        return _document(w,k,p,r,measurement)
    finally:
        _images.reset(token)


def _document(w,k,p,r=None,measurement=None):
    parts=list(profiles(p,r))
    code,main,_=parts[0]
    method=main['method']
    first=p['focus'][code]['source']
    compare=measurement is not None
    anchors=esc(method['axis'])
    roles=origins.registry(w)
    with transects.samples(w) as read:
        details=''.join(detail_block(w,one,rec,measurement[key] if compare else None,read=read,roles=roles)
                        for key,one,rec in parts)
    source_list=list(dict.fromkeys([first]+[v['source'] for v in p['focus'].values() if 'absent' not in v]
                                     +([p['width_source']] if 'width_source' in p else [])))
    imgs=''.join(overview(w,p,code,entry,method['axis'] if first==entry else None) for entry in source_list)
    controls=''
    width_table=''
    if 'widths' in p:
        from .anatomy import widths
        data=widths(p['widths'])
        labels=p.get('levels',{'shoulder':'肩袖','waist':'腰身','lower':'下段'})
        wrows=''
        out=None
        if compare and r.get('width_render') and r.get('after_widths',{}).get('height'):
            from .observations import profile
            out=profile(r['after_widths'],picture(w,r['width_render'])[:2])
            imgs+=overview(w,dict(width_source=r['width_render'],widths=r['after_widths'],focus={}),code,r['width_render'])
        for zone in [*WIDTH_COLORS,'ratio']:
            label=labels[zone] if zone!='ratio' else labels['shoulder']+' / '+labels['waist']
            end=f'<td>{out[zone]:.4f}</td><td>{100*(out[zone]/data[zone]-1):+.1f}%</td>' if out else ''
            wrows+=f'<tr><td>{esc(label)}</td><td>{data[zone]:.4f}</td>{end}</tr>'
        more='<th>复测</th><th>相对变化</th>' if out else ''
        width_table=f'<p>{esc(p["alignment"])}</p><table><tr><th>中位宽 / 标尺，末行为比值</th><th>原图</th>{more}</tr>{wrows}</table>'
    info=''
    for i,(name,focus) in enumerate(p['focus'].items()):
        if 'absent' in focus:
            info+=f'<li>{esc(name)}　{esc(focus["absent"])}</li>'
            continue
        color=COLORS[i%len(COLORS)]
        controls+=f'<label style="color:{color}"><input type="checkbox" checked data-layer="layer{i}">{esc(name)}</label>'
        info+=(f'<li><b style="color:{color}">{esc(name)}</b>　{esc(focus["feature"])} → {esc(focus["control"])}</li>')
    primary=esc(atlas.NOTES[method['plate']][0])
    local='首造前' if not compare else '改后复测'
    study=''
    if 'coverage' in p:
        from . import coverage
        rec=p['coverage']
        study='<h2>跨尺度复核</h2><table><tr><th>视距</th><th>站位</th><th>首造问题</th><th>实物复看</th></tr>'
        for kind in (*coverage.SCALES,'use'):
            chosen=rec[kind]
            station='整角' if kind=='use' else f"{chosen['focus']}  #{chosen['station']}"
            if kind!='use':
                neighbour=coverage.neighbour(p,kind)
                station+=' ↔ '+neighbour['name']+' '+str(tuple(neighbour['xy']))
            question=chosen if kind=='use' else chosen['look']
            reply=(r or {}).get('revisit',{}).get(kind,'')
            study+=f'<tr><td>{esc(coverage.NAMES[kind])}</td><td>{esc(station)}</td><td>{esc(question)}</td><td>{esc(reply)}</td></tr>'
        study+='</table><details><summary>连到测线的专业知识与尚不可见的构造</summary><ul>'
        for anchor,ids in rec['related'].items():
            study+=f'<li>{esc(anchor)}　{esc(" · ".join(ids))}</li>'
        for group in rec['limits']:
            study+=f'<li>{esc(group["state"])}　{esc(" · ".join(group["ids"]))}　{esc(group["why"])}</li>'
        study+='</ul></details>'
    defs=''.join(v[1] for v in _images.get().values())
    html_text=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>{esc(k)} · {local}</title><style>{STYLE}</style><main>
<svg width="0" height="0" aria-hidden="true"><defs>{defs}</defs></svg>
<header>FORMDRAFT　/　{local}　/　仅在本题本地使用</header>
<h1>{esc(k)}　/　{esc(code)}</h1>
<p>{esc(p["view"])}　·　{esc(p["scale"])}　·　锚点 {anchors}</p>
<p><b>{primary}</b>　{esc(method["application"])}</p>
{study}
<div class="settings"><label><input type="checkbox" checked data-layer="ink">辅助线</label>
<label><input type="checkbox" checked data-layer="target">叠加参考</label>
<label><input type="checkbox" checked data-layer="numbers">点号</label>
<label>同步放大 <input id="zoom" type="range" min="1" max="5" value="1" step="0.25"></label>
<button type="button" id="reset">复位</button></div>
{details}
<h2>回到原图检查覆盖</h2><div>{controls}</div><section>{imgs}</section>{width_table}
<ul>{info}</ul><p>虚线为对齐轴及垂直平分线。逐层开关后看原图和局部。分离点不连线。标注只说明作者选的位置，不能证明边界、接触、身份或制作正确。</p>
</main><script>{SCRIPT}</script></html>'''
    return html_text.encode('utf8')


def save_map(w,k,p,r=None,measurement=None):
    from .guided import local
    data=document(w,k,p,r,measurement)
    digest=hashlib.sha256(data).hexdigest()
    stage='compare' if measurement else 'survey'
    filename=f'evidence/maps/{k}-{stage}-{digest[:16]}.html'
    path=local(w,filename)
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(data)
    c.require(c.digest(path)==digest,'复测页与读数不符，请恢复原件或在副本重建')
    return dict(file=filename,hash=digest)


def verify(w,entry):
    c.require(c.digest(c.safe(w,entry['file']))==entry['hash'],'本题图板有变，请重新出图并核对')


STYLE="""body{margin:0;background:#f6f5ef;color:#17384a;font:17px/1.55 system-ui,sans-serif}
main{max-width:1600px;margin:auto;padding:2.8vw}header,h2{color:#00695c}h1{font-size:2rem}
label{margin-right:1.2em;display:inline-block;cursor:pointer}input{vertical-align:middle;accent-color:#00695c}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:18px}
figure{padding:1em;margin:0;background:white;min-width:0;align-self:start}figcaption{overflow-wrap:anywhere;font-weight:650}
svg{width:100%;max-height:76vh;display:block;margin:.65em auto 0}.detail svg{cursor:crosshair;max-height:65vh}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;background:white}
th,td{border-bottom:1px solid #dce2dd;text-align:left;padding:.5em}li{margin:.6em 0}
.settings{position:sticky;top:0;padding:11px;background:#e5efea;z-index:1}
.cuts{margin:1em 0;background:#fff;padding:.8em;overflow:auto}.cuts summary{cursor:pointer;color:#00695c}
.cuts div{display:grid;grid-template-columns:175px 260px 164px;gap:14px;align-items:center;margin:6px 0}
.cuts span{display:flex;position:relative;background:repeating-linear-gradient(45deg,#dfe3e4 0 3px,#fff 3px 6px)}
.cuts i{flex:1;height:24px}.cuts span:before,.cuts span:after{content:"";position:absolute;left:50%;margin-left:-5px;border:5px solid transparent}
.cuts span:before{top:-5px;border-top-color:#0d2f41}.cuts span:after{bottom:-5px;border-bottom-color:#0d2f41}
button{border:1px solid #819a93;color:#16584c;background:white;padding:6px 17px;cursor:pointer}
@media print{.settings,button{display:none}section{break-inside:avoid}}"""
SCRIPT="""
const zoom=document.getElementById('zoom')
const groups=Array.from(document.querySelectorAll('.detail'),row=>{
const figs=row.querySelectorAll('svg')
const base=figs[0].getAttribute('viewBox').split(' ').map(Number)
let cx=base[0]+base[2]/2,cy=base[1]+base[3]/2
function update(){
 const w=base[2]/zoom.value, h=base[3]/zoom.value
 for(const svg of figs)svg.setAttribute('viewBox',[cx-w/2,cy-h/2,w,h].join(' '))
}
for(const svg of figs)svg.onclick=e=>{
 const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())
 cx=p.x;cy=p.y;update()
}
return {update,reset(){cx=base[0]+base[2]/2;cy=base[1]+base[3]/2;update()}}
})
zoom.oninput=()=>groups.forEach(group=>group.update())
function toggle(c){
 const selector=c.dataset.layer==='numbers'?'svg text':'.'+c.dataset.layer
 document.querySelectorAll(selector).forEach(el=>el.style.display=c.checked?'':'none')
}
for(const c of document.querySelectorAll('[data-layer]'))c.onchange=()=>toggle(c)
document.getElementById('reset').onclick=()=>{
 zoom.value=1
 for(const c of document.querySelectorAll('[data-layer]')){c.checked=true;toggle(c)}
 groups.forEach(group=>group.reset())
}
"""
