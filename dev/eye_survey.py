"""Measure authored eye carriers on evaluated geometry. Writes no model or textures.

Coordinate convention: posed head in world +Z up, -Y forward. The caller identifies
semantic subsets by object and optionally by assigned material(s).
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys


def example():
    return dict(side="L", axis_xz_mm=[32., 100.], half_chord_mm=4.,
                window_half_size_mm=[17., 11.], stations={"spot": [34., 103.]},
                parts={k: dict(object="Study", materials=[k]) for k in
                       ("skin", "iris", "sclera", "glint", "filter")})


def _label(s):
    return isinstance(s, str) and 0 < len(s) <= 128 and s.strip() and s.isprintable()


def _number(n):
    return type(n) in (int, float) and -1.e6 < n < 1.e6


def _pair(v):
    return isinstance(v, list) and len(v) == 2 and all(_number(n) for n in v)


def validate(doc):
    if (not isinstance(doc, dict) or set(doc) != set(example())
            or doc["side"] not in ("L","R") or not _pair(doc["axis_xz_mm"])):
        raise ValueError("Specify side and eye axis, see --example")
    extent, h = doc["window_half_size_mm"], doc["half_chord_mm"]
    if (not _pair(extent) or not _number(h) or not 0 < h < min(extent)):
        raise ValueError("Use a positive chord inside the eye window")
    stations = doc["stations"]
    if (not isinstance(stations,dict) or len(stations)>32 or
            any(not _label(k) or not _pair(p) for k,p in stations.items())):
        raise ValueError("Specify at most 32 named [X,Z] probes")
    if any(abs(a-b)>lim for p in stations.values()
           for a,b,lim in zip(p,doc["axis_xz_mm"],extent)):
        raise ValueError("Probe is outside the selected eye window")
    parts = doc["parts"]
    if not isinstance(parts,dict) or not {"skin","sclera","iris"} <= parts.keys():
        raise ValueError("Identify skin, sclera and iris explicitly")
    for name,spec in parts.items():
        if (not _label(name) or not isinstance(spec,dict) or
                set(spec) not in ({"object"}, {"object","materials"}) or not _label(spec["object"])):
            raise ValueError("Select each evaluated mesh and optional material list")
        if "materials" in spec:
            slots = spec["materials"]
            if not isinstance(slots,list) or not slots or not all(map(_label,slots)) or len(set(slots))!=len(slots):
                raise ValueError("Invalid material selection")


def _boundary(loop, axis):
    """At local station zero, find the two edges of a projected closed boundary."""
    other = 2-axis
    hits=[]
    for a,b in zip(loop,loop[1:]+loop[:1]):
        if (a[other] < 0) == (b[other] < 0):
            continue
        t = -a[other]/(b[other]-a[other])
        p = a+t*(b-a)
        hits.append([float(p[axis]),float(p[1])])
    hits.sort()
    if len(hits)==2 and hits[0][0] < 0 < hits[1][0]:
        return hits
    return None


def boundary_evidence(verts, skin, all_faces, limit, neighbors=None):
    """Count material-side joins separately from actual one-face edges."""

    def edges(faces):
        return Counter((min(a,b),max(a,b)) for face in faces
                       for a,b in zip(face, (*face[1:],face[0])))
    sc, wc = edges(skin), edges(all_faces)
    graph=defaultdict(set)
    for (a,b),n in sc.items():
        if n==1:
            graph[a].add(b)
            graph[b].add(a)
    left=set(graph)
    rings=[]
    uncertain=False
    outside_window=0
    while left:
        start=left.pop()
        component={start}
        pending=[start]
        while pending:
            for v in graph[pending.pop()]:
                if v not in component:
                    component.add(v)
                    pending.append(v)
                    left.discard(v)
        def inside(v):
            return abs(verts[v,0]) <= limit[0] and abs(verts[v,2]) <= limit[1]
        if not any(map(inside,component)):
            continue
        if not all(min(verts[v,j] for v in component)<0<max(verts[v,j] for v in component)
                   for j in (0,2)):
            continue
        if not all(len(graph[v])==2 for v in component):
            uncertain=True
            continue
        if not all(map(inside,component)):
            # A cropped seam, or a larger loop (e.g. all around the skull).
            # It cannot define a *local* socket, but note it for manual review.
            outside_window+=1
            continue
        seq=[start]
        prev=None
        while True:
            nxt=min(graph[seq[-1]]-{prev})
            if nxt==start:
                break
            prev=seq[-1]
            seq.append(nxt)
        ring=[verts[i] for i in seq]
        h,v=_boundary(ring,0),_boundary(ring,2)
        if not h or not v:
            uncertain=True
            continue
        links=[tuple(sorted((a,b))) for a,b in zip(seq,seq[1:]+seq[:1])]
        valences=Counter(wc[e] for e in links)
        other=Counter()
        if neighbors is not None:
            for e in links:
                if wc[e]==2:
                    other.update(neighbors.get(e,()))
        rings.append(dict(edges=len(seq), naked=valences[1], joined=valences[2],
                          ambiguous=len(seq)-valences[1]-valences[2],
                          neighbors=dict(sorted(other.items())), H=h,V=v))
    patch=rings[0] if len(rings)==1 and not uncertain else None
    if patch and patch["naked"]==patch["edges"]:
        return dict(ring_edges=patch["edges"],H=patch["H"],V=patch["V"],
                    patch=patch, outside_window=outside_window)
    return dict(ring_edges=None if uncertain or rings or outside_window else 0,
                H=None,V=None,patch=patch,outside_window=outside_window)


def _surface_parts(scene, graph, doc, mm_per_unit):
    import numpy as np
    by_name=defaultdict(dict)
    for k,spec in doc["parts"].items():
        by_name[spec["object"]][k]=spec.get("materials")
    parts={}
    origin=np.array([doc["axis_xz_mm"][0],0.,doc["axis_xz_mm"][1]])
    sign=np.array([1 if doc["side"]=="L" else -1,1.,1.])
    for name, selections in by_name.items():
        ob=scene.objects.get(name)
        if ob is None or ob.type!="MESH":
            raise ValueError(f"Missing evaluated mesh {name}")
        ev=ob.evaluated_get(graph)
        mesh=ev.to_mesh()
        try:
            matrix=np.asarray(ev.matrix_world)
            xyz=np.empty(len(mesh.vertices)*3,dtype='f')
            mesh.vertices.foreach_get('co',xyz)
            world=xyz.reshape(-1,3)@matrix[:3,:3].T+matrix[:3,3]
            if not np.isfinite(world).all():
                raise ValueError("Invalid coordinates")
            local=(world*mm_per_unit-origin)*sign
            mesh.calc_loop_triangles()
            triangles=list(mesh.loop_triangles)
            names=[slot.material.name if slot.material else "" for slot in ev.material_slots]
            if len(names)!=len(mesh.materials):
                raise ValueError(f"Check evaluated material slots on {name}")
            taken=set()
            for k,chosen in selections.items():
                if chosen is not None and set(chosen)-set(names):
                    raise ValueError(f"Missing material in {k}")
                ids=[i for i,t in enumerate(triangles) if chosen is None or
                     (names and names[t.material_index] in chosen)]
                if not ids or taken.intersection(ids):
                    raise ValueError(f"Empty or overlapping layer {k}")
                taken.update(ids)
                faces=[tuple(triangles[i].vertices) for i in ids]
                parts[k]=local[np.asarray(faces)]
                if k=="skin":
                    neighbors=defaultdict(list)
                    selected=set(ids)
                    for j,t in enumerate(triangles):
                        if j not in selected:
                            a,b,c=t.vertices
                            key=names[t.material_index] if names else "(unassigned)"
                            for edge in ((a,b),(b,c),(c,a)):
                                neighbors[tuple(sorted(edge))].append(key)
                    rim=boundary_evidence(local,faces,
                                           (tuple(t.vertices) for t in triangles),
                                           doc["window_half_size_mm"], neighbors)
        finally:
            ev.to_mesh_clear()
    return parts,rim


def single_arc(lines, h, tol=1e-5):
    """Require one connected depth graph over the chord, not just three hits."""
    spans=[]
    for a,b in lines:
        if a[0]>b[0]:
            a,b=b,a
        if b[0]<=-h or a[0]>=h:
            continue
        if b[0]-a[0]<1e-9:
            if abs(b[1]-a[1])>tol:
                return False
            continue
        lo,hi=max(a[0],-h),min(b[0],h)
        slope=(b[1]-a[1])/(b[0]-a[0])
        spans.append((lo, hi, a[1]+slope*(lo-a[0]), a[1]+slope*(hi-a[0])))
    x,y=-h,None
    for lo,hi,near,far in sorted(spans):
        if abs(lo-x)>tol or (y is not None and abs(near-y)>tol):
            return False
        x,y=hi,far
    return y is not None and abs(x-h)<=tol


def summary(parts, rim, doc):
    if __package__:
        from . import eye_structure as eye, section_profile as probe
    else:
        from dev import eye_structure as eye, section_profile as probe

    def slice_at(order, slicing):
        return {k:probe.section(t[:,:,order],slicing) for k,t in parts.items()}

    def readings(sections, offset):
        return {k:probe.depths(lines,offset)["hits_mm"] for k,lines in sections.items()}

    hx=[0,1,2]
    vz=[2,1,0]
    h=doc["half_chord_mm"]
    cuts={}
    for name,order in (("H",hx),("V",vz)):
        sections=slice_at(order,0)
        samples=[readings(sections,u) for u in (-h,0,h)]
        arcs={}
        for k in parts:
            values=[s[k] for s in samples]
            arcs[k]=None
            if all(len(row)==1 for row in values) and single_arc(sections[k], h):
                a,b,c=[row[0] for row in values]
                arcs[k]=round(b-.5*(a+c),5)
        cuts[name]=dict(samples=samples, three_point_sag_mm=arcs)
    def center(k):
        a,b=[cuts[ori]["samples"][1][k] for ori in ("H","V")]
        return a[0] if len(a)==len(b)==1 and abs(a[0]-b[0])<.00015 else None

    deco={k:center(k) for k in parts if k not in ("skin","iris","sclera") and center(k) is not None}
    edges=rim["ring_edges"]
    if edges==0 and center("skin") is None:
        edges=None
    entry=dict(side=doc["side"],frame=dict(verified=True,axes=eye.AXES,unit="mm"),
               ring_edges=edges,axis=dict(sclera=center("sclera"),iris=center("iris"),
                                                     decor=deco or None))
    for name in ("H","V"):
        entry[name]=dict(rim=rim[name],face_hits=cuts[name]["samples"][1]["skin"])
    x0,z0=doc["axis_xz_mm"]
    q=1 if doc["side"]=="L" else -1
    stations={}
    for k,(x,z) in doc["stations"].items():
        hits=readings(slice_at(hx,z-z0),q*(x-x0))
        layers=defaultdict(list)
        for key,row in hits.items():
            for v in row:
                layers[v].append(key)
        stations[k]=dict(hits=hits,
            front_to_back=sorted(([v,key] for key,row in hits.items() for v in row)),
            coincident=[dict(y_mm=v, roles=sorted(names)) for v,names in sorted(layers.items())
                        if len(names)>1])
    patch=rim["patch"]
    structure=eye.measure(entry)
    support=structure["topology"]
    if (patch and not patch["ambiguous"] and patch["joined"] and
            all(not entry[k]["face_hits"] for k in ("H","V"))):
        support="JOINED_RIM" if not patch["naked"] else "PARTLY_JOINED_RIM"
    return dict(side=doc["side"],axis_xz_mm=doc["axis_xz_mm"],half_chord_mm=h,
                structure_input=entry,structure=structure,cuts=cuts,stations=stations,
                selected_skin_boundary=patch, support=support, outside_window=rim["outside_window"],
                limits=["A material boundary is not a physical hole.",
                        "Geometry hits ignore transparency, visibility, lighting and displacement.",
                        "Equal Y at 0.0001 mm precision does not imply shared vertices.",
                        "Local sag is not a curvature radius or anatomical thickness."])


def demo_geometry():
    """Small synthetic perforated face panel and four independent carriers, in mm."""
    import numpy as np
    from math import cos,sin,pi
    def ring(w,h,back,n=32):
        return [(w*cos(t),back,h*sin(t)) for t in ((i+.37)*2*pi/n for i in range(n))]
    def join(outer,inner,start=0):
        assert len(outer)==len(inner)
        n=len(outer)
        faces=[]
        for i in range(n):
            a,b=i+start,(i+1)%n+start
            faces+= [(a,b,b+n),(a,b+n,a+n)]
        return faces

    outer,inner=ring(23,16,1),ring(13,8,0)
    verts=np.array(outer+inner)
    f=join(outer,inner)
    rim=boundary_evidence(verts,f,f,[17,11])
    parts={"skin":verts[f]}
    for name,r,edge,middle in (("sclera",15,4.,7.),("iris",7,1.,3.),
                               ("filter",6,1.,0.),("glint",1,-1.,-1.)):
        x,z=(2.,3.) if name=="glint" else (0.,0.)
        points=np.array(ring(r,r*.90,edge)+[(0.,middle,0.)])+[x,0,z]
        parts[name]=points[[(i,(i+1)%32,32) for i in range(32)]]
    return parts,rim


def inspect_loaded(doc):
    import bpy
    if not bpy.app.background or bpy.context.preferences.filepaths.use_scripts_auto_execute:
        raise ValueError("Open in background with --disable-autoexec")
    source=Path(bpy.data.filepath)
    if not source.is_file():
        raise ValueError("Use an authorized saved input file")
    def digest():
        sha=hashlib.sha256()
        with source.open("rb") as stream:
            for block in iter(lambda:stream.read(1<<20),b""):
                sha.update(block)
        return sha.hexdigest()
    before=digest()
    scene=bpy.context.scene
    scale=1000.*scene.unit_settings.scale_length
    graph=bpy.context.evaluated_depsgraph_get()
    report=summary(*_surface_parts(scene,graph,doc,scale),doc)
    if before!=digest():
        raise RuntimeError("Source file changed during inspection")
    report.update(source_sha256=before, scene=scene.name, frame=scene.frame_current,
                  blender=bpy.app.version_string, graph=graph.mode, mm_per_unit=scale)
    return report

def main(args):
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--example",action="store_true")
    mode.add_argument("--demo",action="store_true")
    mode.add_argument("--plan",type=Path)
    p.add_argument("--out",type=Path)
    opts=p.parse_args(args)
    if opts.out and opts.out.exists():
        p.error("Use a new output file")
    doc=json.loads(opts.plan.read_bytes()) if opts.plan else example()
    validate(doc)
    if opts.example:
        report=doc
    elif opts.demo:
        report=summary(*demo_geometry(),doc)
    else:
        report=inspect_loaded(doc)
    content=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)
    if not opts.out:
        print(content)
        return
    opts.out.parent.mkdir(exist_ok=True,parents=True)
    with opts.out.open('x',encoding="utf-8") as outfile:
        outfile.write(content+"\n")


if __name__=="__main__":
    if not __package__:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    main(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
