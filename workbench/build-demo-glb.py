"""Original anonymous rig/morph/animation smoke asset for the workbench.
No source meshes, textures or add-ons; Blender 4.3 glTF official exporter.
Run into a fresh directory: blender -b --disable-autoexec -P build-demo-glb.py
"""
import bpy, math, json, struct, hashlib
from pathlib import Path
from mathutils import Vector,Quaternion
import numpy as np
P=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
S=bpy.context.scene;S.render.fps=24;S.frame_start=1;S.frame_end=49
# Original neutral palette, no texture sources.
def mat(name,col,metal=0,rough=.50):
 m=bpy.data.materials.new(name);m.diffuse_color=(*col,1);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*col,1);p.inputs['Metallic'].default_value=metal;p.inputs['Roughness'].default_value=rough;return m
mats=[mat('Porcelain / warm gray',(.74,.76,.77)),mat('Slate / mid gray',(.24,.27,.29)),mat('Ink / graphite',(.035,.042,.048),.08,.38),mat('Cool highlight',(.91,.93,.95)),mat('Soft silver',(.42,.46,.49),.15,.36)]
# Skeletal coordinates world x left-right, front -Y, Z up.
armd=bpy.data.armatures.new('Orbi Skeleton');arm=bpy.data.objects.new('Orbi Rig',armd);bpy.context.collection.objects.link(arm);bpy.context.view_layer.objects.active=arm;arm.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
B={}
def bone(name,h,t,parent=None):
 b=armd.edit_bones.new(name);b.head=h;b.tail=t
 if parent:b.parent=B[parent]
 B[name]=b;return b
bone('Root',(0,0,.58),(0,0,.72))
bone('Spine',(0,0,.72),(0,0,1.10),'Root')
bone('Head',(0,0,1.10),(0,0,1.53),'Spine')
for side,sign in [('L',1),('R',-1)]:
 s=lambda a,b,c:(sign*a,b,c)
 bone('UpperArm.'+side,s(.205,0,1.03),s(.36,0,.82),'Spine')
 bone('Forearm.'+side,s(.36,0,.82),s(.43,0,.59),'UpperArm.'+side)
 bone('Thigh.'+side,s(.105,0,.65),s(.12,0,.36),'Root')
 bone('Shin.'+side,s(.12,0,.36),s(.13,0,.12),'Thigh.'+side)
bpy.ops.object.mode_set(mode='OBJECT')
# Build a single actual skinned mesh with genuine joint weights and original parametric geometry.
V=[];F=[];MI=[];W=[];blink=[];smile=[]
def vert(p,w):
 i=len(V);V.append(tuple(map(float,p)));W.append(w);return i
def face(f,mi):F.append(tuple(f));MI.append(mi)
def sphere(c,r,weight,mi,nu=16,nv=10,tag=None):
 c=np.array(c,float);r=np.array(r,float);start=len(V);poleT=vert(c+[0,0,r[2]],weight);rows=[]
 for j in range(1,nv):
  ph=math.pi*j/nv;row=[]
  for i in range(nu):
   t=2*math.pi*i/nu;p=c+r*np.array([math.sin(ph)*math.cos(t),math.sin(ph)*math.sin(t),math.cos(ph)]);row.append(vert(p,weight))
  rows.append(row)
 poleB=vert(c-[0,0,r[2]],weight)
 for i in range(nu):face((poleT,rows[0][i],rows[0][(i+1)%nu]),mi)
 for j in range(len(rows)-1):
  for i in range(nu):face((rows[j][i],rows[j+1][i],rows[j+1][(i+1)%nu],rows[j][(i+1)%nu]),mi)
 for i in range(nu):face((rows[-1][i],poleB,rows[-1][(i+1)%nu]),mi)
 if tag=='eye':blink.extend([(i,c.copy())for i in range(start,len(V))])
 return list(range(start,len(V)))
def limb(points,rads,weights,mi):
 pts=np.array(points,float);R=[];K=12
 for j,p in enumerate(pts):
  t=pts[min(j+1,len(pts)-1)]-pts[max(j-1,0)];t/=np.linalg.norm(t);u=np.array([0.,1.,0.]);u-=t*np.dot(t,u);u/=np.linalg.norm(u);v=np.cross(t,u)
  row=[]
  for i in range(K):
   a=2*math.pi*i/K;row.append(vert(p+rads[j]*(u*math.cos(a)+v*math.sin(a)),weights[j]))
  R.append(row)
 face(tuple(reversed(R[0])),mi);face(tuple(R[-1]),mi)
 for j in range(len(R)-1):
  for i in range(K):face((R[j][i],R[j][(i+1)%K],R[j+1][(i+1)%K],R[j+1][i]),mi)
# Body: robot-like adult-neutral small stylized testing mascot.
sphere((0,.005,.77),(.195,.14,.15),{'Root':1},1,18,10)
sphere((0,0,.94),(.24,.165,.23),{'Spine':1},0,20,14)
sphere((0,-.15,.98),(.084,.018,.086),{'Spine':1},4,12,8)
sphere((0,-.169,.98),(.038,.009,.041),{'Spine':1},3,12,7)
sphere((0,0,1.15),(.09,.084,.08),{'Spine':.35,'Head':.65},1,14,8)
sphere((0,0,1.43),(.315,.242,.277),{'Head':1},0,24,16)
# asymmetric seam pins and low-contrast earpieces emphasize rigid head movement.
for sign in (-1,1):
 sphere((sign*.295,.015,1.44),(.058,.084,.092),{'Head':1},1,14,10)
 sphere((sign*.332,.005,1.44),(.025,.057,.050),{'Head':1},4,12,8)
 # two dark actual 3D eyes with meaningful blink deformation
 sphere((sign*.105,-.223,1.493),(.051,.032,.060),{'Head':1},2,16,10,'eye')
# mouth is finite little rounded ribbon, not texture. Smile moves corners distinctly from center.
def mouth():
 rows=[];N=17;K=8
 for j in range(N):
  t=2*j/(N-1)-1;x=.096*t;z0=1.337;yc=-.242*math.sqrt(max(0.,1-(x/.315)**2-((z0-1.43)/.277)**2))-.014;rad=.0105*(.55+.45*math.cos(math.pi*t/2));row=[]
  for k in range(K):
   a=2*math.pi*k/K;i=vert((x,yc+.006*math.sin(a),z0+rad*math.cos(a)),{'Head':1});row.append(i);smile.append((i,t))
  rows.append(row)
 face(tuple(reversed(rows[0])),2);face(tuple(rows[-1]),2)
 for j in range(N-1):
  for k in range(K):face((rows[j][k],rows[j][(k+1)%K],rows[j+1][(k+1)%K],rows[j+1][k]),2)
mouth()
# short asymmetrical antenna with clean rounded fin; still pure own geometry.
sphere((.10,.025,1.715),(.042,.043,.044),{'Head':1},4,12,8)
sphere((.135,.036,1.745),(.036,.036,.035),{'Head':1},1,12,8)
for side,sign in [('L',1),('R',-1)]:
 s=lambda a,b,c:(sign*a,b,c)
 U='UpperArm.'+side;L='Forearm.'+side;A='Thigh.'+side;D='Shin.'+side
 sphere(s(.218,0,1.025),(.088,.087,.091),{'Spine':.3,U:.7},1,14,9)
 limb([s(.221,0,1.025),s(.252,0,.983),s(.314,0,.893),s(.36,0,.82),s(.385,0,.743),s(.42,0,.622),s(.431,0,.592)],[.064,.074,.068,.055,.061,.056,.052],[{U:1},{U:1},{U:.92,L:.08},{U:.5,L:.5},{U:.05,L:.95},{L:1},{L:1}],0)
 sphere(s(.437,0,.565),(.070,.060,.080),{L:1},1,16,10)
 sphere(s(.435,-.006,.555),(.055,.053,.060),{L:1},0,12,8)
 limb([s(.105,0,.65),s(.112,0,.605),s(.116,0,.45),s(.12,0,.36),s(.123,0,.285),s(.13,0,.145),s(.13,0,.12)],[.082,.088,.081,.067,.066,.063,.060],[{A:1},{A:1},{A:.94,D:.06},{A:.5,D:.5},{A:.07,D:.93},{D:1},{D:1}],1)
 sphere(s(.13,-.055,.095),(.091,.147,.078),{D:1},0,18,10)
 sphere(s(.13,-.067,.047),(.09,.145,.030),{D:1},2,16,8)
M=bpy.data.meshes.new('ORBI original humanoid skin');M.from_pydata(V,[],F);M.update();O=bpy.data.objects.new('Orbi | mesh + two editable morph targets',M);bpy.context.collection.objects.link(O);O.parent=arm
for ma in mats:M.materials.append(ma)
for p,i in zip(M.polygons,MI):p.material_index=i;p.use_smooth=True
for b in armd.bones:O.vertex_groups.new(name=b.name)
for i,ww in enumerate(W):
 assert abs(sum(ww.values())-1)<1e-8
 for k,w in ww.items():O.vertex_groups[k].add([i],w,'REPLACE')
mo=O.modifiers.new('Actual skin deformation','ARMATURE');mo.object=arm
basis=O.shape_key_add(name='Basis');k=O.shape_key_add(name='Blink');q=O.shape_key_add(name='Smile')
for i,c in blink:
 v=np.array(V[i]);v[2]=c[2]+.10*(v[2]-c[2]);k.data[i].co=v
for i,t in smile:
 v=np.array(V[i]);v[0]*=1.17;v[2]+=.045*(t*t)-.006*(1-t*t);v[1]=-.242*math.sqrt(max(0.,1-(v[0]/.315)**2-((v[2]-1.43)/.277)**2))-.014+(v[1]-(-.242*math.sqrt(max(0.,1-(V[i][0]/.315)**2-((1.337-1.43)/.277)**2))-.014));q.data[i].co=v
k.slider_min=q.slider_min=0.;k.slider_max=q.slider_max=1.
# Actual independent FK clips with explicit keyframes. Each action is attached to its own NLA track.
for p in arm.pose.bones:p.rotation_mode='QUATERNION'
def neutral():
 for p in arm.pose.bones:p.rotation_quaternion=(1,0,0,0);p.location=(0,0,0)
def rot(name,axis,angle):
 p=arm.pose.bones[name];axis=p.bone.matrix_local.to_quaternion().inverted()@Vector(axis);p.rotation_quaternion=Quaternion(axis,math.radians(angle))
def set_action(name,keys):
 ad=arm.animation_data_create();action=bpy.data.actions.new(name);ad.action=action
 for fr,vals in keys:
  neutral()
  for nm,(axis,ang)in vals.items():
   if nm=='RootLocation':arm.pose.bones['Root'].location=axis
   else:rot(nm,axis,ang)
  for p in arm.pose.bones:p.keyframe_insert('rotation_quaternion',frame=fr,group=p.name)
  arm.pose.bones['Root'].keyframe_insert('location',frame=fr,group='Root')
 ad.action=None;track=ad.nla_tracks.new();track.name=name;strip=track.strips.new(name,1,action);strip.name=name
 return action
walk=[]
for f in [1,7,13,19,25,31,37,43,49]:
 p=(f-1)/48*4*math.pi;aa=math.sin(p);lift=.015*(1-math.cos(2*p))
 d={'RootLocation':((0,lift,0),0),'Head':((0,1,0),3*aa),'Spine':((0,0,1),5*aa)}
 for side,sgn in [('L',1),('R',-1)]:
  v=sgn*aa;d['Thigh.'+side]=((1,0,0),22*v);d['Shin.'+side]=((1,0,0),-12*max(0.,v));d['UpperArm.'+side]=((1,0,0),-23*v);d['Forearm.'+side]=((1,0,0),-8-8*max(0.,-v))
 walk.append((f,d))
set_action('Walk Loop',walk)
wave=[]
for f,elev,fore,tilt in [(1,0,0,0),(9,-102,-37,-5),(15,-108,-70,-7),(22,-100,-23,-4),(29,-109,-70,-7),(37,-102,-37,-5),(49,0,0,0)]:
 wave.append((f,{'UpperArm.L':((0,1,0),elev),'Forearm.L':((0,1,0),fore),'Head':((0,1,0),tilt),'Spine':((0,1,0),tilt*.25)}))
set_action('Wave Hello',wave)
# Genuine morph-weight animation clip, separate from FK clips.
keys=O.data.shape_keys;ad=keys.animation_data_create();act=bpy.data.actions.new('Expression Test');ad.action=act
for fr,bl,sm in [(1,0,0),(8,1,.14),(12,0,.35),(24,0,1),(36,0,.6),(42,1,.18),(49,0,0)]:
 k.value=bl;q.value=sm;k.keyframe_insert('value',frame=fr);q.keyframe_insert('value',frame=fr)
ad.action=None;tr=ad.nla_tracks.new();tr.name='Expression Test';st=tr.strips.new('Expression Test',1,act);st.name='Expression Test'
# Export only actual mesh and rig. NLA tracks export independent clips.
neutral();k.value=0;q.value=0
for ob in bpy.context.selected_objects:ob.select_set(False)
arm.select_set(True);O.select_set(True);bpy.context.view_layer.objects.active=O
S.frame_set(1)
out=P/'demo.glb'
assert not out.exists(),'Do not replace existing delivered demo'
bpy.ops.export_scene.gltf(filepath=str(out),export_format='GLB',use_selection=True,export_animations=True,export_animation_mode='NLA_TRACKS',export_skins=True,export_morph=True,export_morph_normal=True,export_morph_animation=True,export_force_sampling=True,export_yup=True,export_optimize_animation_size=True)
# Inspect *actual exported bytes*, not intended names.
b=out.read_bytes();n=struct.unpack_from('<I',b,12)[0];g=json.loads(b[20:20+n]);access=g['accessors']
rep={'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b),'source_mesh_vertices':len(V),'source_mesh_faces':len(F),'nodes':[x.get('name')for x in g['nodes']],'skins':[{'joints':len(x['joints'])}for x in g.get('skins',[])],'meshes':[{'name':x.get('name'),'targets':x.get('extras',{}).get('targetNames'),'primitives':[{'attributes':p['attributes'],'morph_targets':len(p.get('targets',[]))}for p in x['primitives']]}for x in g['meshes']],'animations':[{'name':x.get('name'),'channels':[{'node':y['target'].get('node'),'path':y['target']['path']}for y in x['channels']],'time_range_s':[min(access[s['input']].get('min',[0])[0]for s in x['samplers']),max(access[s['input']].get('max',[0])[0]for s in x['samplers'])]}for x in g.get('animations',[])]}
(P/'demo-export-receipt.json').write_text(json.dumps(rep,indent=2));print('REAL GLB',json.dumps({k:rep[k]for k in ('sha256','bytes','skins','animations')}),flush=True)
