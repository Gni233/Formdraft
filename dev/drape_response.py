"""Measure local secondary motion separately from carriage and static deformation."""
from html import escape
from math import isfinite


def example():
    # x is the travel of a root, z is the simulated tip. Both start settled.
    frames=[]
    for i, (x, z) in enumerate([(0,-2),(0,-2),(4,-3),(9,-6),(9,-4),(9,-1),(9,-2)]):
        frames.append(dict(frame=i+1, anchors=[[x,0,0],[x+10,0,0],[x,8,0]],
                           bound=[[x,0,0],[x,0,-20]],
                           simulated=[[x,0,0],[x,0,-20+z]],
                           idle_delta=[[0,0,0],[0,0,-2]]))
    return dict(units="mm", fps=24., reference=2, stop=4, rigid_tolerance=.0001,
                marks=["root","free edge"], frames=frames)


def _number(v):
    return type(v) in (int,float) and abs(v)<1.e9 and isfinite(v)


def _xyz(row, key, count):
    data=row.get(key)
    if (not isinstance(data,list) or len(data)!=count or
            any(not isinstance(v,list) or len(v)!=3 or not all(map(_number,v)) for v in data)):
        raise ValueError(f"Expected {count} finite XYZ points for {key}")
    return data


def local_motion(anchors,bound,simulated,reference,tolerance,idle_delta=None):
    """Arrays in common world units. Optional idle deltas are already in reference axes."""
    import numpy as np
    pts,base,take=[np.asarray(a,dtype=float) for a in (anchors,bound,simulated)]
    if (pts.ndim!=3 or pts.shape[1]<3 or pts.shape[2]!=3 or base.ndim!=3 or
            base.shape[1]<1 or base.shape[2]!=3 or base.shape[0]!=pts.shape[0] or
            base.shape!=take.shape or type(reference) is not int or not 0<=reference<len(base) or
            not _number(tolerance) or tolerance<0 or
            not all(np.isfinite(a).all() for a in (pts,base,take))):
        raise ValueError("Expected matching frames and three or more rigid support points")
    A=pts-pts.mean(axis=1,keepdims=True)
    u,s,vt=np.linalg.svd(A.transpose(0,2,1)@A[reference])
    if np.any(s[:,1] <= 1.e-9*s[:,0]):
        raise ValueError("Need non-collinear support points")
    u[:,:,2]*=np.sign(np.linalg.det(u@vt))[:,None]
    rotation=u@vt
    err=np.linalg.norm(A@rotation-A[reference],axis=-1).max(axis=1)
    if err.max()>tolerance+1.e-12:
        raise ValueError("Support moves internally. Use reference bone markers in a rigid group")
    d=(take-base)@rotation
    idle=d[reference:reference+1]
    if idle_delta is not None:
        idle=np.asarray(idle_delta,dtype=float)
        if idle.shape!=d.shape or not np.isfinite(idle).all():
            raise ValueError("Expected a matched static reference take with the same marks and frames")
    return d,d-idle,err


def measure_document(doc):
    import numpy as np
    if not isinstance(doc,dict) or set(doc)!=set(example()):
        raise ValueError("Specify units, fps, reference, stop, rigid_tolerance, marks, frames")
    names,rows=doc["marks"],doc["frames"]
    if (not isinstance(names,list) or not 1<=len(names)<=512 or
            any(not isinstance(n,str) or not n.strip() or len(n)>96 or not n.isprintable()
                for n in names) or len(set(names))!=len(names)):
        raise ValueError("Give each tracked material point a distinct name")
    if (doc["units"] not in ("m","cm","mm","du") or not _number(doc["fps"]) or
            doc["fps"]<=0 or not isinstance(rows,list) or not 3<=len(rows)<=100000 or
            not isinstance(rows[0],dict) or not isinstance(rows[0].get("anchors"),list)):
        raise ValueError("Use at least three frames and consistent units")
    anchors=len(rows[0]["anchors"])
    use_idle="idle_delta" in rows[0]
    ids=[]
    expected={"frame","anchors","bound","simulated"}
    if use_idle:
        expected.add("idle_delta")
    for row in rows:
        if (not isinstance(row,dict) or set(row)!=expected or type(row.get("frame")) is not int or
                (ids and row["frame"]!=ids[-1]+1)):
            raise ValueError("Use consecutive frames with a consistent set of fields")
        ids.append(row["frame"])
        for k in expected-{"frame"}:
            _xyz(row,k,anchors if k=="anchors" else len(names))
    first,stop=doc["reference"],doc["stop"]
    if (type(first) is not int or type(stop) is not int or not ids[0]<=first<stop<ids[-1]):
        raise ValueError("Give a pre-motion reference frame and the last driven frame")
    ref,release=ids.index(first),ids.index(stop)
    collect=lambda key:[row[key] for row in rows]
    d,extra,fit=local_motion(collect("anchors"),collect("bound"),collect("simulated"),
                             ref,doc["rigid_tolerance"],collect("idle_delta") if use_idle else None)
    a=np.linalg.norm(extra,axis=-1)
    b=np.linalg.norm(d,axis=-1)
    k,j=np.unravel_index(a[ref+1:].argmax(),a[ref+1:].shape)
    k=int(k)+ref+1
    speed=np.linalg.norm(np.diff(extra,axis=0),axis=-1)*doc["fps"]
    def detail(i):
        peak=int(a[ref+1:,i].argmax())+ref+1
        return dict(id=names[i],reference_delta=d[ref,i].tolist(),peak_frame=ids[peak],
                    peak=float(a[peak,i]),peak_vector=extra[peak,i].tolist(),
                    final_vector=extra[-1,i].tolist())
    return dict(units=doc["units"],fps=doc["fps"],reference=first,stop=stop,
                baseline="paired idle" if use_idle else "reference frame",
                support_fit_max=float(fit.max()),rest_offset_max=float(b[ref].max()),
                before_drive_speed_max=float(speed[:ref].max()) if ref else None,
                total_max=float(b.max()),response_max=float(a[k,j]),peak_mark=names[j],
                peak_frame=ids[k],after_stop_max=float(a[release+1:].max()),
                end_response=float(a[-1].max()),last_step_speed_max=float(speed[-1].max()),
                marks=[detail(i) for i in range(len(names))],
                samples=[dict(frame=f,total=float(b[i].max()),response=float(a[i].max()),
                              step_speed_max=float(speed[i-1].max()) if i else None,
                              peak_mark_vector=extra[i,j].tolist()) for i,f in enumerate(ids)],
                scope="Tracked points only. A peak is neither contact proof nor evidence of adequate settling.")


def recovery(report, position, speed, minimum_frames):
    """First post-stop frame within both limits for the rest of the observed take."""
    if (not _number(position) or position<0 or not _number(speed) or speed<0 or
            type(minimum_frames) is not int or minimum_frames<1):
        raise ValueError("Use finite, nonnegative limits and a positive window length")
    tail=[]
    for row in reversed(report["samples"]):
        if (row["frame"]<=report["stop"] or row["response"]>position or
                row["step_speed_max"]>speed):
            break
        tail.append(row["frame"])
    start=tail[-1] if len(tail)>=minimum_frames else None
    return dict(position=position, speed=speed, minimum_frames=minimum_frames,
                within_at_end=len(tail), first=start,
                seconds_after_stop=(start-report["stop"])/report["fps"] if start is not None else None)


def overlay(report):
    rows=report["samples"]
    left,top,w,h=80,132,816,230
    X=lambda n:left+w*(n-rows[0]["frame"])/(len(rows)-1)
    cap=max(report["total_max"],max(r["response"] for r in rows),1.e-9)*1.06
    Y=lambda y:top+h*(1-y/cap)
    ink="#163747"
    text=[]
    def label(x,y,caption,size=16,color=ink):
        text.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}">{escape(str(caption))}</text>')
    def line(x,y,u,v,c="#cad5d5"):
        text.append(f'<path d="M{x:.2f} {y:.2f} L{u:.2f} {v:.2f}" stroke="{c}"/>')
    label(32,41,"固定身体坐标后，裙摆或发梢还动了多少",25)
    unit=report["units"]
    label(32,78,f'灰蓝   偏离纯绑定最大值   {report["total_max"]:.3f} {unit}',17,"#637889")
    label(464,78,f'绿色   扣除静置偏移后   {report["response_max"]:.3f} {unit}',17,"#006f64")
    for n in range(5):
        y=cap*n/4
        line(left,Y(y),left+w,Y(y))
        label(12,Y(y)+5,f'{y:.3g}',14)
    for field,c in (("reference","#8ca9a3"),("stop","#ae6334")):
        x=X(report[field])
        line(x,top,x,top+h,c)
        label(min(x+5,813),top-12 if field=="reference" else top+20,
              ("起算 " if field=="reference" else "停驱 ")+str(report[field]),14,c)
    for key,c in (("total","#637889"),("response","#00786a")):
        points=" ".join(f'{X(r["frame"]):.2f},{Y(r[key]):.2f}' for r in rows)
        text.append(f'<polyline points="{points}" stroke-width="2.5" stroke="{c}" fill="none"/>')
    for i in sorted({round(j*(len(rows)-1)/6) for j in range(7)}):
        n=rows[i]["frame"]
        label(X(n)-7,top+h+24,n,14)
    label(32,430,f'运动峰值    第 {report["peak_frame"]} 帧    {report["peak_mark"][:36]}',18)
    label(32,461,f'末帧剩余    {report["end_response"]:.3f} {unit}    ·    各帧取所选点的最大值，峰值点可能更换。',16)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="950" height="492" viewBox="0 0 950 492">'
            '<rect width="950" height="492" fill="#faf9f4"/><g font-family="Microsoft YaHei UI,sans-serif">'
            +''.join(text)+'</g></svg>')
