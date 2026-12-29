"""Produce five labelled teaching plates from synthetic measurements.

Run from the repository root with python -m examples.measurements NEW_DIRECTORY.
No model, reference, project folder or network access is used.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, PngImagePlugin

from dev import comparison as cmp, crown_scan, detail_plates, facial_marks, hair_flow
from dev import mark_plates, native_forms, profile_plates, session_plates as sp
from dev import side_profile, strand_plates, transects

TOKEN='EXAMPLE'
AXIS=[[6,5],[174,5]]
STAGES=('reference','before','after')
LABELS=[('构造示意','Diagram'),('易漏差异','Error'),('局部修正','Repair')]
INK='#3D3149'
PAPER='#FFF8F1'


def _sample(d,stage):
    """A narrow return can lose its taper when the extreme point barely moves."""
    bad=stage=='before'
    p=[[48,53],[72,56],[87,94]]
    widths=[12,12,12] if bad else [18,12,6]
    for x,y,w in zip((61,69,78),(60,71,83),widths):
        p.extend([[x-w/2,y],[x+w/2,y]])
    d.polygon([(72,56),(89,35),(119,40),(117,77),(89,88)],fill='white')
    d.polygon([(48,53),(73,35),(96,29),(118,31),(120,39),(94,39),(77,48),
               (72,56),(62,59)],fill=INK)
    d.polygon([tuple(p[j]) for j in (0,3,5,7,2,8,6,4)],fill=INK)
    return {facial_marks.EYES[0]:p}


def _mouth(d,stage):
    bad=stage=='before'
    # The two shoulders are higher than the middle in the source.
    ys=[76,68,65,66,67,66,65,68,76] if not bad else [76,70,66,63,62,63,66,70,76]
    path=[[30+15*i,y] for i,y in enumerate(ys)]
    def top(x):
        j=min(7,(x-30)//15)
        return ys[j]+(ys[j+1]-ys[j])*(x-30-15*j)/15
    d.polygon([tuple(p) for p in path]+[(138,99),(112,112),(68,112),(42,99)],fill='#673A4D')
    d.ellipse((65,91,116,111),fill='#DD8E90')
    left,right=(68,112) if bad else (45,135)
    heights=(5,13,5) if bad else (9,9,9)
    xs=[(left+90)//2,90,(right+90)//2]
    teeth=path[::8]+[[left,top(left)],[right,top(right)]]
    for x,h in zip(xs,heights):
        teeth.extend([[x,top(x)],[x,top(x)+h]])
    surface=[(x,top(x)) for x in range(left,right+1)]
    d.polygon(surface+[(right,top(right)+3)]+[tuple(teeth[j]) for j in (9,7,5)]
              +[(left,top(left)+3)],fill='#FFFAEE')
    d.line([tuple(v) for v in path],fill=INK,width=2)
    return {facial_marks.RIM:path,facial_marks.TEETH:teeth}


def _crown(d,stage):
    bad=stage=='before'
    pts=[]
    halves=[30,49,58,62,64,65,65] if bad else [27,39,48,54,59,63,65]
    for j,(dx,x) in enumerate(zip(halves,(76,68,59,53,49,46,45))):
        y=29+13*j
        pts.extend([[90-dx,y],[90+dx,y],[x,y]])
    outline=[(90,20)]+[tuple(p) for p in pts[::3]]+[(28,134),(152,134)]+[
        tuple(p) for p in reversed(pts[1::3])]
    d.polygon(outline,fill='#7292C7')
    d.line(outline+[outline[0]],fill='#36476B',width=2)
    d.line([tuple(p) for p in pts[2::3]],fill='#354D87',width=3)
    if bad:
        d.line([(65,36),(52,55),(43,79),(41,95)],fill='#293555',width=3)
    return {hair_flow.CODE:pts}


def _profile(d,stage):
    bad=stage=='before'
    offsets=[0,7,13,19,28,20,13,6,0] if bad else [0,7,17,27,28,27,18,7,0]
    pts=[[100-x,18+14*j] for j,x in enumerate(offsets)]
    d.polygon([tuple(p) for p in pts]+[(178,130),(178,18)],fill='#92C7C6')
    d.line([tuple(p) for p in pts],fill='#244E54',width=2)
    return {side_profile.CODE:pts}


def _traces(w,draw):
    lines={}
    for stage in STAGES:
        with Image.new('RGB',(180,148),PAPER) as image:
            lines[stage]=draw(ImageDraw.Draw(image),stage)
            image.save(w/(stage+'.png'))
    source=lines['reference']
    code=next(iter(source))
    focus={key:dict(path=path,source='reference.png') for key,path in source.items()}
    if draw==_sample:
        focus[code]['detail']=dict(mode='band',evidence='visible return')
    elif draw==_mouth:
        focus[facial_marks.TEETH]['detail']=dict(mode='strip',evidence='visible white band')
    elif draw==_crown:
        focus[code]['bands']=dict(rows=[dict(left=i,right=i+1,A=i+2) for i in range(1,22,3)],
                                  lines={'A':'single division'},visibility='outer edge shown')
    elif draw==_profile:
        focus[code].update(profile=dict(facing='left',extent='full',upper='top',lower='join',
                                        support='cloth'),arc=dict(layer='cloth'))
    packet=dict(focus=focus,method=dict(focus=code,axis=AXIS,uncertainty_px=1))
    samples=cmp.remeasure(packet)
    for key in source:
        focus[key]['landmarks']=['p'+str(i+1) for i in range(len(source[key]))]
        target=samples if key==code else samples['features'][key]
        for phase in cmp.PHASES:
            target[phase].update(axis=AXIS,path=lines[phase][key])
            if draw==_crown:
                target[phase]['extra_lines']={}  # Check whether the detector notices a missed stroke.
    return packet,dict(before='before.png',after='after.png',remeasure=samples),lines

def _depth_demo():
    """Constant outside span, three physically distinct arrangements."""
    def band(front,back):
        a,b,c,d=[-11,front],[11,front],[11,back],[-11,back]
        return [[a,b],[b,c],[c,d],[d,a]]
    rows=[]
    for i,parts in enumerate((dict(A=band(-12,0)),dict(A=band(-12,-10),B=band(-6,-4)),
                              dict(A=band(-12,-9),B=band(-10,-8)))):
        skin=[[[-15,0],[15,0]]]
        rays=[native_forms.depth_layers(skin,parts,dict.fromkeys(parts,True),x) for x in (-6,0,6)]
        rows.append(dict(level=i,skin=skin,strands=parts,rays=rays))
    labels=(['01    实心','02    两层，中间留空','03    两层局部重叠'] if sp._has_cjk() else
            ['01    Solid','02    Two layers','03    Overlap'])
    return strand_plates.plate(rows,TOKEN,5,5,labels=labels,unit='units',names=['A','B']),rows


def build(out):
    """Output only charts and readouts. No project data or evidence receipts."""
    out=Path(out)
    out.mkdir(exist_ok=False,parents=True)
    tag=PngImagePlugin.PngInfo()
    tag.add_text('formdraft_purpose','practice')
    readings={}
    with TemporaryDirectory() as tmp:
        w=Path(tmp).resolve()
        for i,(name,draw) in enumerate([('lash',_sample),('mouth',_mouth),('crown',_crown),
                                        ('profile',_profile)],1):
            p,r,paths=_traces(w,draw)
            focus=p['focus']
            key=next(iter(focus))
            e=focus[key]
            def series(code):
                return {phase:paths[phase][code] for phase in cmp.PHASES}
            if i<=2:
                board,d=sp.sheet(*detail_plates.TITLES['marks'],TOKEN,i,5,mark_plates.height(focus))
                mark_plates.draw(board,d,w,p,r,list(focus),LABELS)
                readings[name]={code:facial_marks.compare(code,v,series(code),1) for code,v in focus.items()}
            elif draw==_crown:
                n=len(e['bands']['rows'])
                board,d=sp.sheet(*detail_plates.TITLES['crown'],TOKEN,i,5,1355+41*n)
                profile_plates.crown(board,d,w,p,r,(0,n),LABELS)
                flow=hair_flow.compare(e,series(key),1,r['remeasure'],dict.fromkeys(cmp.PHASES,(180,148)),
                                       dict.fromkeys(cmp.PHASES,[1,0,0,1,0,0]))
                tracks=dict(flow=flow,images={k:r[k] for k in cmp.PHASES},uncertainty_px=1)
                with transects.samples(w) as read:
                    crown_scan.record(tracks,e,r['remeasure'],read)
                readings[name]=flow
            else:
                board,d=sp.sheet(*detail_plates.TITLES['profile'],TOKEN,i,5,1590)
                profile_plates.chest(board,d,w,p,r,LABELS)
                readings[name]=side_profile.compare(e,series(key),1)
            board.save(out/f'{i:02d}-{name}.png',pnginfo=tag)
            board.close()
        board,readings['layers']=_depth_demo()
        board.save(out/'05-layers.png',pnginfo=tag)
        board.close()
    (out/'readings.json').write_text(json.dumps(readings,ensure_ascii=False,indent=2,allow_nan=False)+'\n',
                                     encoding='utf8')
    return readings


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    output=parser.parse_args().folder
    build(output)
    for path in sorted(output.glob('*.png')):
        print(path.resolve())
    print('合成测量示意，仅供学习。读数见 readings.json。')
