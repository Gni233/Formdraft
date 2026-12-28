"""Local vector evidence. Every source image is kept unmodified."""
import base64
import hashlib
import html
import math
from statistics import median


import cw as c
from .comparison import shape_type, register
from . import atlas


def esc(value):
    return html.escape(str(value),quote=True)


def picture(w,name):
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


def series(path,curve,col,unit,tip,numbers=True):
    parts=[]
    if curve:
        parts.append(f'<polyline points="{coords(path)}" stroke="{col}" stroke-width="{unit*1.6}" '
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
        ink=series(item['path'],shape_type(key,item)=='curve',col,unit,key,False)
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


def document(w,k,p,r=None,measurement=None):
    method=p['method']
    code=method['focus']
    item=p['focus'][code]
    names=method['landmarks']
    before=item['path']
    continuous=shape_type(code,item)=='curve'
    first=item['source']
    compare=measurement is not None
    phases=[('reference','参考',first,before,None,'#145686')]
    if compare:
        for field,title,col in [('before','改前','#ac4118'),('after','改后','#00695c')]:
            matrix=measurement['matrices'][field]
            pts=register(matrix,r['remeasure'][field]['path'])
            phases.append((field,title,r[field],pts,matrix,col))
    box,unit=viewbox([pt for phase in phases for pt in phase[3]])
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
    detail=''
    for stage,title,src,pts,mat,col in phases:
        bg=image_svg(picture(w,src),mat)
        overlay=series(before,continuous,'#145686',unit,names,False) if mat else ''
        ink=series(pts,continuous,col,unit,names)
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
    anchors=esc(method['axis'])
    primary=esc(atlas.NOTES[method['plate']][0])
    local='首造前' if not compare else '改后复测'
    html_text=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>{esc(k)} · {local}</title><style>{STYLE}</style><main>
<header>FORMDRAFT　/　{local}　/　仅在本题本地使用</header>
<h1>{esc(k)}　/　{esc(code)}</h1>
<p>{esc(p["view"])}　·　{esc(p["scale"])}　·　锚点 {anchors}</p>
<p><b>{primary}</b>　{esc(method["application"])}</p>
<div class="settings"><label><input type="checkbox" checked data-layer="ink">辅助线</label>
<label><input type="checkbox" checked data-layer="target">叠加参考</label>
<label><input type="checkbox" checked data-layer="numbers">点号</label>
<label>同步放大 <input id="zoom" type="range" min="1" max="5" value="1" step="0.25"></label>
<button type="button" id="reset">复位</button></div>
<h2>01　同尺度复测</h2><section id="detail">{detail}</section>
<p>{msg}　读图误差约 {method["uncertainty_px"]} px，x 向右，y 向下。</p>
<table><thead><tr><th>站位</th><th>原坐标 x, y</th>{heads}</tr></thead><tbody>{rows}</tbody></table>
<h2>02　回到原图检查覆盖</h2><div>{controls}</div><section>{imgs}</section>{width_table}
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
svg{width:100%;max-height:76vh;display:block;margin:.65em auto 0}#detail svg{cursor:crosshair;max-height:65vh}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;background:white}
th,td{border-bottom:1px solid #dce2dd;text-align:left;padding:.5em}li{margin:.6em 0}
.settings{position:sticky;top:0;padding:11px;background:#e5efea;z-index:1}
button{border:1px solid #819a93;color:#16584c;background:white;padding:6px 17px;cursor:pointer}
@media print{.settings,button{display:none}section{break-inside:avoid}}"""
SCRIPT="""
const figs=Array.from(document.querySelectorAll('#detail svg'))
const base=figs[0].getAttribute('viewBox').split(' ').map(Number)
const zoom=document.getElementById('zoom')
let cx=base[0]+base[2]/2,cy=base[1]+base[3]/2
function update(){
 const w=base[2]/zoom.value, h=base[3]/zoom.value
 for(const svg of figs)svg.setAttribute('viewBox',[cx-w/2,cy-h/2,w,h].join(' '))
}
for(const svg of figs)svg.onclick=e=>{
 const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())
 cx=p.x;cy=p.y;update()
}
zoom.oninput=update
function toggle(c){
 const selector=c.dataset.layer==='numbers'?'svg text':'.'+c.dataset.layer
 document.querySelectorAll(selector).forEach(el=>el.style.display=c.checked?'':'none')
}
for(const c of document.querySelectorAll('[data-layer]'))c.onchange=()=>toggle(c)
document.getElementById('reset').onclick=()=>{
 cx=base[0]+base[2]/2;cy=base[1]+base[3]/2;zoom.value=1
 for(const c of document.querySelectorAll('[data-layer]')){c.checked=true;toggle(c)}
 update()
}
"""
