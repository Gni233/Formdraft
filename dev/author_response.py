"""Independent first-builder response test: synthetic geometry only.
Runs frozen source-free cheek constructor CLI twice, in a fresh output dir.
Not an art evaluation, not a full head, not a universal acceptance rule.
"""
import argparse, json, math, pathlib, subprocess, sys, hashlib
from statistics import median
from collections import Counter

def guide():
    angles=[90,60,30,0]
    # Fictional convex cross sections; no prior character's measurements.
    rows=[]
    for x,p,base in [(1.05,.77,.13),(1.18,.89,.14),(.92,.83,.15),(.57,.65,.18)]:
        rows.append([base*math.sin(math.radians(t))+math.hypot(x*math.cos(math.radians(t)),p*math.sin(math.radians(t))) for t in angles]+[base])
    return {"angles":angles,"handles":rows,"z_top":1.9,"z_bottom":.35}
def read_obj(p):
    v=[]; f=[]
    for line in p.read_text().splitlines():
        if line.startswith("v "):v.append(tuple(map(float,line.split()[1:])))
        elif line.startswith("f "):f.append(tuple(map(int,line.split()[1:])))
    return v,f
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument("out",type=pathlib.Path); a=ap.parse_args(); out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    builder=pathlib.Path(__file__).resolve().with_name("cheek_surface.py")
    g=guide(); h=json.loads(json.dumps(g)); h["handles"][1][1] += .018  # a single oblique tangent-support measurement
    commands=[]; outputs={}
    for key,d in [('baseline',g),('oblique_changed',h)]:
        inp=out/(key+'.json'); obj=out/(key+'.obj'); inp.write_text(json.dumps(d,indent=2))
        c=[sys.executable,str(builder),str(inp),str(obj)]
        proc=subprocess.run(c,capture_output=True,text=True,check=True)
        commands.append({"argv":c,"exit":proc.returncode,"stdout":proc.stdout.strip(),"input_sha256":sha(inp),"obj_sha256":sha(obj)})
        outputs[key]=read_obj(obj)
    v,f=outputs['baseline']; w,ff=outputs['oblique_changed']; assert f==ff and len(v)==len(w)==2257
    rowwidth=61; center=30; delta=[math.dist(a,b) for a,b in zip(v,w)]
    # Anchors: medial center, lateral boundary and top/bottom of the authored sheet.
    ids=[i for i in range(len(v)) if i//rowwidth in (0,36) or i%rowwidth in (0,center,rowwidth-1)]
    prot=max(delta[i] for i in ids)
    # Oblique measurement should move actual points over a continuous interior swath,
    # not solely a marked point: both halves and multiple vertical stations.
    interior=[i for i in range(len(v)) if delta[i] > 1e-6 and 0<i//rowwidth<36]
    active_rows=sorted(set(i//rowwidth for i in interior))
    left=sum(i%rowwidth<center for i in interior);right=sum(i%rowwidth>center for i in interior)
    assert prot < 1e-10 and len(active_rows)>=15 and left>=150 and right>=150, (prot,len(active_rows),left,right)
    # Topology/anchor invariance, physical authored movement; no claim of full-face match.
    report={"scope":"Synthetic convex cheek surfaces only. Measurement perturbation reaches the actual first builder. Not full head or art, no source reference dimensions.",
      "builder_sha256":sha(builder),"operation":"Change one oblique tangent measurement (row 1, 60 degrees) by +0.018 synthetic units",
      "commands":commands,"same_faces":True,"vertex_count":len(v),"quad_count":len(f),"protected_anchor_max_delta":prot,
      "changed_interior_vertices":len(interior),"left_changed":left,"right_changed":right,"changed_vertical_rows":active_rows,
      "max_delta":max(delta),"median_moved_delta":median(delta[i] for i in interior)}
    (out/"receipt.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
