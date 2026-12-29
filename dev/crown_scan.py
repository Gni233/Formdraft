"""Find unlabelled dark valleys across a crown, without deciding what made them."""
import math
from statistics import median


def scan(image, left, right, span, error):
    """Use native opaque pixel centres. Only compare each trough to its own two flanks."""
    if span<=4*error or image.mode!='RGBA':
        return []
    distance=math.dist(left,right)
    n=math.ceil(distance)
    if n<6:
        return []
    radius=max(2,math.ceil(min(3*error,span*.12)*n/span))
    raw=image.load()
    levels=[]
    for i in range(n+1):
        x,y=(round(a+i*(b-a)/n) for a,b in zip(left,right))
        if 0<=x<image.width and 0<=y<image.height:
            r,g,b,a=raw[x,y]
            if a==255:
                levels.append(.2126*r+.7152*g+.0722*b)
                continue
        levels.append(None)

    # Collapse a flat bottom to one centre, avoid counting the sides of the same stroke.
    core=[v for v in levels if v is not None]
    if not core:
        return []
    threshold=median(core)-12
    candidates=[]
    i=1
    while i<n:
        v=levels[i]
        if v is None or v>threshold or levels[i-1] is None or v>=levels[i-1]:
            i+=1
            continue
        j=i
        while j<n and levels[j+1]==v:
            j+=1
        if j<n and levels[j+1] is not None and levels[j+1]>v and j-i<=2*radius:
            a,b=levels[max(0,i-radius):i],levels[j+1:j+1+radius]
            if None not in a and None not in b:
                prominence=min(max(a),max(b))-v
                near=max(1,radius//3)
                if prominence>=16 and v<=min(a[-near:]+b[:near])+1:
                    candidates.append((round(prominence,1),.5*(i+j)/n))
        i=j+1
    best=[]
    for contrast,t in sorted(candidates,reverse=True):
        if not any(abs(t-u)*span<=1.5*error for _,u in best):
            best.append((contrast,t))
    return sorted(best,key=lambda hit:hit[1])


def sweep(image,bands,native,error):
    """Each row has its own aperture. A missing side is never bridged."""
    out=[]
    for i,(frame,raw) in enumerate(zip(bands,native),1):
        pts=frame['points']
        if 'left' not in pts or 'right' not in pts:
            out.append(None)
            continue
        a,b=pts['left'],pts['right']
        raw=raw['points']
        hits=scan(image,raw['left'],raw['right'],frame['width'],error)
        found=[]
        for contrast,t in hits:
            pt=[round(x+t*(y-x),3) for x,y in zip(a,b)]
            names=[name for name,q in pts.items() if math.dist(q,pt)<=1.5*error]
            found.append(dict(point=pt,contrast=contrast,near=names))
        out.append(dict(row=i,hits=found,unassigned=[m['point'] for m in found if not m['near']]))
    return out


def runs(rows):
    """Two consecutive detections are a review prompt. They need not be one physical line."""
    result=[]
    last=None
    for i,row in enumerate(rows):
        if row and row['unassigned']:
            if last is None:
                last=[]
            last.append(dict(row=i+1,xy=row['unassigned']))
        else:
            if last and len(last)>=2:
                result.append(last)
            last=None
    if last and len(last)>=2:
        result.append(last)
    return result


def questions(sweep_rows):
    """Name the uncovered intervals so a source reading cannot float to another row."""
    return {f"R{r[0]['row']:02d}-{r[-1]['row']:02d}":r for r in runs(sweep_rows)}


def reviewed(entry,rows):
    prompts=questions(rows)
    answers=entry['bands'].get('readings',{})
    if not isinstance(answers,dict) or answers.keys()!=prompts.keys():
        raise ValueError('hair.crown 请先 map hair。追踪暗带并补实见分界，剩余区间在 bands.readings 说明。'
                         '本次区间 '+str(list(prompts))+'，见 PROFILES.md。')
    seen=set()
    for tag,answer in answers.items():
        kind=answer.get('kind') if isinstance(answer,dict) else None
        if kind not in ('light','ink','ornament','occlusion','uncertain'):
            raise ValueError(tag+' 写明 kind 为 light、ink、ornament、occlusion 或 uncertain')
        for field in ('evidence','action'):
            note=answer.get(field)
            if not isinstance(note,str) or len(note.strip())<2 or note.strip() in seen:
                raise ValueError(tag+' 对应原图的暗带，分别写判断依据 evidence 和制作或复核办法 action')
            seen.add(note.strip())
    return prompts


def record(report,entry,samples,read):
    from .hair_flow import read as bands
    flow=report['flow']
    err=report['uncertainty_px']
    measurements=flow['sampled']={}
    for phase,curves in flow['curves'].items():
        source=phase=='reference'
        file=entry['source'] if source else report['images'][phase]
        raw=curves if source else bands(entry,samples[phase]['path'],err,source=False)
        measurements[phase]=sweep(read(file),curves,raw,err)
    # Keep the old readout as evidence, but a corrected defect need not stay open.
    for key in ('reference','after'):
        leftovers=runs(measurements[key])
        if leftovers:
            flow['events'].append(dict(check='连续行有未归属的暗带，查搭接、分缝、描线或光影',
                                       phase=key,rows=leftovers))
