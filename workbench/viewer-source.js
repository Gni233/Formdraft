/* Offline character workbench viewer. Original integration code; Three.js r180 and
 * official loaders/controls bundled separately by esbuild into viewer.js.
 * Upstream MIT copyright/license see VIEWER-THREE-LICENSE.txt. */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { MTLLoader } from 'three/addons/loaders/MTLLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const THREE_VERSION=THREE.REVISION;
const safeError = e => e instanceof Error ? e.message : String(e);
const finite = n => Number.isFinite(Number(n));
const clamp = (n,a,b) => Math.min(b,Math.max(a,n));
const ext = n => String(n||'').split(/[?#]/)[0].split('.').pop().toLowerCase();
const decode = n => {try{return decodeURIComponent(n);}catch{return n;}};
const normalizedPath = n => {
  const s=decode(String(n||'')).replace(/\\/g,'/').split(/[?#]/)[0];
  let a=[];
  for(const x of s.split('/')){if(!x||x==='.')continue;if(x==='..'){if(!a.length)return null;a.pop();}else a.push(x);}
  return a.join('/');
};
const list = x => x==null?[]:(Array.isArray(x)?x:(typeof x.length==='number'&&typeof x!=='string'&&!x.arrayBuffer?Array.from(x):[x]));
const fileName = f => f?.name || '';
function bufferView(data){
  if(data instanceof ArrayBuffer)return data;
  if(ArrayBuffer.isView(data))return data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);
  if(typeof data==='string')return new TextEncoder().encode(data).buffer;
  throw new Error('需要 ArrayBuffer / TypedArray / 文本。');
}
function gltfJSON(buffer,format){
  const d=new DataView(buffer);
  if(format==='glb'){
    if(d.byteLength<20||d.getUint32(0,true)!==0x46546c67||d.getUint32(4,true)!==2)throw new Error('不支持该 GLB。仅支持 glTF 2.0 GLB。');
    if(d.getUint32(8,true)!==d.byteLength)throw new Error('GLB 长度不完整。');
    const l=d.getUint32(12,true),t=d.getUint32(16,true);
    if(t!==0x4e4f534a||20+l>d.byteLength)throw new Error('GLB JSON chunk 无效。');
    return JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,l)).trim().replace(/^\uFEFF/,''));
  }
  return JSON.parse(new TextDecoder().decode(buffer).replace(/^\uFEFF/,''));
}
const COMPRESSED = {'KHR_draco_mesh_compression':'Draco 网格', 'EXT_meshopt_compression':'Meshopt 网格', 'KHR_texture_basisu':'KTX2/BasisU 纹理'};
function isData(uri){ return /^data:/i.test(uri); }
function isNetworkOrAbsolute(uri){ return /^(?:[a-z][a-z0-9+.-]*:|[/\\])/i.test(uri); }
function disposeMaterial(mat,seen){
  if(!mat||seen.has(mat))return;seen.add(mat);
  for(const v of Object.values(mat))if(v&&v.isTexture&&!seen.has(v)){
    seen.add(v);v.dispose();
    // ImageBitmap is loader-owned. Dispose texture first, then CPU bitmap.
    if(v.source?.data&&typeof v.source.data.close==='function'&&!seen.has(v.source.data)){
      seen.add(v.source.data);try{v.source.data.close();}catch{}
    }
  }
  mat.dispose();
}
function disposeTree(root){
  const seen=new Set();
  root?.traverse(o=>{
    if(o.geometry&&!seen.has(o.geometry)){seen.add(o.geometry);o.geometry.dispose();}
    const mats=Array.isArray(o.material)?o.material:[o.material];mats.forEach(m=>disposeMaterial(m,seen));
    if(o.isSkinnedMesh&&o.skeleton&&!seen.has(o.skeleton)){seen.add(o.skeleton);o.skeleton.dispose();}
  });
}

function localManager(rootName,resources,notifyError){
  const manager=new THREE.LoadingManager();
  const ownedURLs=new Set(), files=new Map(), bases=new Map();
  const base=normalizedPath(rootName)?.split('/').slice(0,-1).join('/')||'';
  for(const f of list(resources)){
    if(!f||!(f instanceof Blob))continue;
    const name=normalizedPath(f.webkitRelativePath||f.name||'');
    if(!name)continue;
    if(files.has(name)&&files.get(name)!==f)throw new Error('重复本地资源路径：'+name);
    files.set(name,f);
    const b=name.split('/').pop();
    if(!bases.has(b))bases.set(b,f);else if(bases.get(b)!==f)bases.set(b,null);
  }
  const cache=new Map();
  function resolve(uri,createURL=false){
    const s=String(uri||'');
    if(isData(s))return s;
    if(/^blob:/i.test(s))return s; // generated internally by official GLTFLoader; user URIs are preflight-rejected.
    if(isNetworkOrAbsolute(s))throw new Error('拒绝外网或绝对文件 URI：'+s.slice(0,150));
    const path=normalizedPath(s);
    if(!path)throw new Error('无效或越界资源路径：'+s);
    const combined=normalizedPath(base?base+'/'+s:s);
    const f=files.get(combined)||files.get(path)||bases.get(path.split('/').pop());
    if(!f)throw new Error('缺少本地资源 '+s+'；请同时选择 .gltf/.obj 与配套文件（.bin、纹理、.mtl）。');
    if(!createURL)return f;
    if(!cache.has(f)){const url=URL.createObjectURL(f);cache.set(f,url);ownedURLs.add(url);}
    return cache.get(f);
  }
  manager.setURLModifier(uri=>resolve(uri,true));
  manager.onError=uri=>notifyError('本地资源加载失败：'+String(uri||'').slice(0,140));
  return {manager,resolve,vetoUserURI(uri){
    if(isData(uri))return;
    if(/^blob:/i.test(uri)||isNetworkOrAbsolute(uri))throw new Error('文件引用了非本地选择的 URI：'+String(uri).slice(0,150));
    resolve(uri,false);
  },revoke(){for(const u of ownedURLs)URL.revokeObjectURL(u);ownedURLs.clear();cache.clear();}};
}

function noWebGL(container,opts,error){
  const el=document.createElement('div');
  el.style.cssText='height:100%;min-height:160px;display:grid;place-items:center;color:#999;background:#292929;text-align:center;padding:1em;font:13px system-ui';
  el.textContent='3D 视口 not available：'+safeError(error);container.appendChild(el);
  const info={available:false,loaded:false,error:el.textContent,clips:[],morphs:[],nodes:[],sceneTree:null,playing:false,meshCount:0,vertexCount:0,triangleCount:0,boneCount:0,materialCount:0,time:0,duration:0,activeClip:null,mode:'material',view:'front',skeletonVisible:false,gridVisible:false,warnings:[]};
  const out=()=>({...info});const fail=async()=>{throw new Error(info.error);};
  const nothing=()=>false;
  queueMicrotask(()=>opts.onChange?.(out()));
  return {loadFile:fail,loadBuffer:fail,fit:nothing,setView:nothing,setMode:nothing,getInfo:out,getClips:()=>[],getMorphs:()=>[],getNodes:()=>[],getNodeTransform:()=>null,play:nothing,pause:nothing,seek:nothing,selectClip:nothing,setMorph:nothing,clearMorph:nothing,setSkeletonVisible:nothing,setGridVisible:nothing,setAxesVisible:nothing,setSpeed:nothing,getCurrentTime:()=>0,dispose(){el.remove();}};
}

function create(container, opts={}){
  if(typeof container==='string')container=document.querySelector(container);
  if(!container||typeof container.appendChild!=='function')throw new TypeError('WorkbenchViewer.create 需要有效容器。');

  let renderer;
  try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,powerPreference:opts.powerPreference||'high-performance'});}
  catch(e){return noWebGL(container,opts,e);}
  renderer.setPixelRatio(Math.min(devicePixelRatio||1,opts.maxPixelRatio||2));
  renderer.outputColorSpace=THREE.SRGBColorSpace;
  renderer.toneMapping=THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure=1;
  renderer.domElement.style.cssText='width:100%;height:100%;display:block;touch-action:none;outline:none;background:#353535;';
  renderer.domElement.setAttribute('aria-label','交互式真实3D角色视口');
  renderer.domElement.tabIndex=0;
  container.appendChild(renderer.domElement);
  const scene=new THREE.Scene();
  scene.background=new THREE.Color(opts.background??0x343434);
  const camera=new THREE.PerspectiveCamera(39,1,0.001,10000);
  camera.position.set(2,1.3,2.4);
  const controls=new OrbitControls(camera,renderer.domElement);
  controls.enableDamping=true;controls.dampingFactor=.10;controls.rotateSpeed=.70;
  controls.zoomSpeed=.95;controls.screenSpacePanning=true;
  controls.target.set(0,0,0);controls.update();
  scene.add(new THREE.HemisphereLight(0xffffff,0x555555,2.25));
  const key=new THREE.DirectionalLight(0xffffff,2.75);key.position.set(4,5,6);scene.add(key);
  const fill=new THREE.DirectionalLight(0xffffff,1.10);fill.position.set(-4,3,1);scene.add(fill);
  const rim=new THREE.DirectionalLight(0xffffff,.60);rim.position.set(2,3,-5);scene.add(rim);
  const gridGroup=new THREE.Group();scene.add(gridGroup);
  const axesGroup=new THREE.Group();scene.add(axesGroup);
  let gridVisible=opts.gridVisible!==false,axesVisible=!!opts.axesVisible;
  let grid=null,axes=null,root=null,assetResources=null,assetName='',format='',clips=[],clipItems=[],morphItems=[],nodes=[],nodeObjects=new Map(),sceneTree=null,sourceAssociations=null,sourceDocument=null;
  let mixer=null,action=null,activeClip=null,playing=false,speed=1,morphOverrides=new Map(),mode='material',view='front',error=null,warnings=[],loading=false,loadGeneration=0,disposed=false,available=true,frame=0,lastTick=null,lastEmit=0;
  let bounds=new THREE.Box3(),center=new THREE.Vector3(),radius=1,fitDistance=2;
  let materials=new Map(),modeMaterials=new Map(),boneList=[],boneSegments=[],skeletonGroup=null,skeletonVisible=false;
  let stats={meshCount:0,vertexCount:0,triangleCount:0,boneCount:0,materialCount:0,skinnedMeshCount:0,morphTargetCount:0,rawMorphTargetCount:0,nodeCount:0,lineCount:0,pointCount:0};
  let boxObserver=null;
  const getClips=()=>clipItems.map(q=>({...q}));
  const getMorphs=()=>morphItems.map(q=>{
    const vals=q.members.map(m=>Number(m.mesh.morphTargetInfluences?.[m.index]??0));
    const val=vals[Math.max(0,q.members.findIndex(m=>m.delta.position>0))]??0;
    return {name:q.name,label:q.label,targetName:q.targetName,meshName:q.meshName,index:q.index,
      value:val,min:Math.min(0,...vals),max:Math.max(1,...vals),overridden:morphOverrides.has(q.name),
      sourceNodeIndex:q.sourceNodeIndex,sourceMeshIndex:q.sourceMeshIndex,
      memberCount:q.members.length,effectiveMemberCount:q.members.filter(m=>m.delta.position>0).length,
      hasPositionDelta:q.members.some(m=>m.delta.position>0),hasGeometryDelta:q.members.some(m=>Object.values(m.delta).some(v=>v>0)),
      positionDeltaMax:Math.max(0,...q.members.map(m=>m.delta.position||0)),normalDeltaMax:Math.max(0,...q.members.map(m=>m.delta.normal||0)),tangentDeltaMax:Math.max(0,...q.members.map(m=>m.delta.tangent||0)),
      mixed:vals.some(x=>Math.abs(x-val)>1e-6),memberValues:vals};
  });
  const getCurrentTime=()=>action?Number(action.time)||0:0;
  const getInfo=()=>({available,loaded:!!root,loading,fileName:assetName,format,...stats,clips:getClips(),morphs:getMorphs(),nodes:nodes.map(n=>({...n})),sceneTree,activeClip:activeClip?.name??null,activeClipLabel:activeClip?.label??null,duration:activeClip?.duration??0,time:getCurrentTime(),playing,speed,skeletonVisible,gridVisible,axesVisible,mode,view,error,warnings:[...warnings],threeVersion:THREE_VERSION,coordinateConvention:'glTF: +Y up, front camera +Z. OBJ source axes are not silently converted.',bounds:root?{min:bounds.min.toArray(),max:bounds.max.toArray()}:null});
  function emit(force=true){
    if(disposed)return;
    const now=performance.now();
    if(!force&&now-lastEmit<160)return;
    lastEmit=now;
    try{opts.onChange?.(getInfo());}catch(e){console.error('WorkbenchViewer onChange',e);}
  }
  function warn(msg){
    msg=String(msg);if(!warnings.includes(msg))warnings.push(msg);
    emit();
  }
  function updateSize(){
    if(disposed)return;const w=Math.max(1,container.clientWidth||container.getBoundingClientRect().width||300);
    const h=Math.max(1,container.clientHeight||container.getBoundingClientRect().height||220);
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();
  }
  if(typeof ResizeObserver!=='undefined'){boxObserver=new ResizeObserver(updateSize);boxObserver.observe(container);}
  else window.addEventListener('resize',updateSize);
  updateSize();

  function rebuildHelpers(){
    if(grid){gridGroup.remove(grid);grid.geometry.dispose();grid.material.dispose();}
    if(axes){axesGroup.remove(axes);axes.geometry.dispose();axes.material.dispose();}
    const scale=root?Math.max(radius,0.001):1;
    // Log-based visually sensible grid with no fake physical units.
    const m=Math.pow(10,Math.floor(Math.log10(scale*2)));
    const size=Math.max(m,Math.ceil(scale*3/m)*m);
    grid=new THREE.GridHelper(size,20,0x777777,0x515151);
    grid.position.set(center.x,root?bounds.min.y:0,center.z);gridGroup.add(grid);
    axes=new THREE.AxesHelper(Math.max(scale*.45,.01));
    axes.position.set(center.x,root?bounds.min.y:0,center.z);
    axesGroup.add(axes);
    gridGroup.visible=gridVisible;axesGroup.visible=axesVisible;
  }
  function computeBounds(){
    if(!root)return;
    root.updateMatrixWorld(true);
    // Precise mesh bounds; visible and skin/morph actual vertex positions if supported by Three.
    bounds.setFromObject(root,true);
    if(bounds.isEmpty()||!bounds.min.toArray().every(Number.isFinite)||!bounds.max.toArray().every(Number.isFinite)){
      bounds.setFromCenterAndSize(new THREE.Vector3(),new THREE.Vector3(1,1,1));warn('没有可测真实包围范围，视口使用单位范围。');
    }
    bounds.getCenter(center);
    const size=bounds.getSize(new THREE.Vector3());
    radius=Math.max(size.length()*.5,1e-5);
    rebuildHelpers();
  }
  function fit(){
    if(disposed||!root)return false;
    computeBounds();
    const vertical=THREE.MathUtils.degToRad(camera.fov)*.5;
    const horizontal=Math.atan(Math.tan(vertical)*Math.max(camera.aspect,.01));
    fitDistance=radius/Math.sin(Math.min(vertical,horizontal))*1.08;
    const dir=camera.position.clone().sub(controls.target);
    if(dir.lengthSq()<1e-12)dir.set(0,0,1);
    dir.normalize();controls.target.copy(center);
    camera.position.copy(center).addScaledVector(dir,fitDistance);
    camera.near=Math.max(radius/1000,1e-7);
    camera.far=Math.max(radius*150,fitDistance*10,camera.near*100);
    camera.updateProjectionMatrix();controls.minDistance=Math.max(radius*.025,1e-7);controls.maxDistance=Math.max(fitDistance*20,1);
    controls.update();emit();return true;
  }
  const directions={
    front:[0,0,1],back:[0,0,-1],left:[-1,0,0],right:[1,0,0],top:[0,1,0],bottom:[0,-1,0],
    front45:[1,0,1],back45:[1,0,-1],left45:[-1,0,1],right45:[1,0,1],
    'front-left':[-1,0,1],'front-right':[1,0,1],iso:[1,.65,1],side:[1,0,0],'45':[1,0,1]
  };
  function setView(name){
    name=String(name||'front').toLowerCase();const a=directions[name];
    if(!a){warn('未知视角：'+name);return false;}
    view=name;
    const dir=new THREE.Vector3(...a).normalize();
    if(Math.abs(dir.y)===1)dir.z=.00001;
    const len=Math.max(camera.position.distanceTo(controls.target),fitDistance*.25,1e-6);
    camera.position.copy(controls.target).addScaledVector(dir.normalize(),len);controls.update();emit();return true;
  }
  function setGridVisible(v){gridVisible=!!v;gridGroup.visible=gridVisible;emit();return gridVisible;}
  function setAxesVisible(v){axesVisible=!!v;axesGroup.visible=axesVisible;emit();return axesVisible;}
  function resetModeMaterials(){
    for(const mat of modeMaterials.values())mat.dispose();modeMaterials.clear();
  }
  function cachedPreviewMat(m){
    if(modeMaterials.has(m))return modeMaterials.get(m);
    const args={side:m?.side??THREE.FrontSide};
    let q;
    if(mode==='normals')q=new THREE.MeshNormalMaterial(args);
    else if(mode==='wireframe')q=new THREE.MeshBasicMaterial({...args,color:0xbfc0c0,wireframe:true});
    else q=new THREE.MeshStandardMaterial({...args,color:0xb6b6b6,roughness:.83,metalness:.02});
    modeMaterials.set(m,q);return q;
  }
  function applyMode(){
    if(!root)return;
    for(const [o,mat] of materials){
      if(mode==='material')o.material=mat;
      else o.material=Array.isArray(mat)?mat.map(cachedPreviewMat):cachedPreviewMat(mat);
    }
  }
  function setMode(name){
    name=String(name||'material').toLowerCase();
    if(name==='wire')name='wireframe';if(name==='gray'||name==='clay')name='solid';
    if(name==='normal')name='normals';
    if(!['material','solid','wireframe','normals'].includes(name)){warn('未知预览模式：'+name);return false;}
    for(const [o,m]of materials)o.material=m;resetModeMaterials();mode=name;applyMode();emit();return true;
  }
  function clearSkeleton(){
    if(skeletonGroup){scene.remove(skeletonGroup);disposeTree(skeletonGroup);skeletonGroup=null;}
    boneList=[];boneSegments=[];
  }
  function makeSkeleton(){
    clearSkeleton();
    if(!root)return;
    const boneSet=new Set();
    root.traverse(o=>{if(o.isSkinnedMesh&&o.skeleton)for(const b of o.skeleton.bones)if(b?.isBone)boneSet.add(b);});
    // Real scene bones can also exist without a skinned mesh. Never invent geometry-based bones.
    root.traverse(o=>{if(o.isBone)boneSet.add(o);});
    boneList=[...boneSet];boneSegments=boneList.filter(b=>b.parent?.isBone&&boneSet.has(b.parent)).map(b=>[b.parent,b]);
    if(!boneList.length){skeletonVisible=false;return;}
    const g=new THREE.Group();g.name='Actual skeleton display';
    const lineG=new THREE.BufferGeometry();lineG.setAttribute('position',new THREE.BufferAttribute(new Float32Array(boneSegments.length*6),3));
    const line=new THREE.LineSegments(lineG,new THREE.LineBasicMaterial({color:0x78a2c7,depthTest:false,transparent:true,opacity:.95}));
    const pointG=new THREE.BufferGeometry();pointG.setAttribute('position',new THREE.BufferAttribute(new Float32Array(boneList.length*3),3));
    const point=new THREE.Points(pointG,new THREE.PointsMaterial({color:0xd0deea,size:4,sizeAttenuation:false,depthTest:false}));
    line.frustumCulled=false;point.frustumCulled=false;line.renderOrder=1000;point.renderOrder=1001;g.add(line,point);
    scene.add(g);skeletonGroup=g;skeletonGroup.visible=skeletonVisible;
    updateSkeleton();
  }
  const tempPos=new THREE.Vector3();
  function updateSkeleton(){
    if(!skeletonGroup||!skeletonVisible)return;
    root?.updateMatrixWorld(true);
    const L=skeletonGroup.children[0].geometry.attributes.position,P=skeletonGroup.children[1].geometry.attributes.position;
    boneSegments.forEach((pair,i)=>{
      pair[0].getWorldPosition(tempPos);L.setXYZ(i*2,tempPos.x,tempPos.y,tempPos.z);
      pair[1].getWorldPosition(tempPos);L.setXYZ(i*2+1,tempPos.x,tempPos.y,tempPos.z);
    });
    boneList.forEach((b,i)=>{b.getWorldPosition(tempPos);P.setXYZ(i,tempPos.x,tempPos.y,tempPos.z);});L.needsUpdate=true;P.needsUpdate=true;
  }
  function setSkeletonVisible(v){
    if(v&&!boneList.length){skeletonVisible=false;warn('真实骨骼 not available：该资源没有骨骼。');return false;}
    skeletonVisible=!!v;if(skeletonGroup)skeletonGroup.visible=skeletonVisible;updateSkeleton();emit();return skeletonVisible;
  }
  function uniqueName(base,used){
    let s=String(base||'unnamed'),n=s,i=2;while(used.has(n))n=s+' #'+i++;used.add(n);return n;
  }
  function geometryDeltaStats(mesh,index){
    const g=mesh.geometry;const relative=!!g.morphTargetsRelative;const out={position:0,normal:0,tangent:0};
    for(const [role,attrs] of Object.entries(g.morphAttributes||{})){
      const a=attrs?.[index];if(!a)continue;
      const base=g.attributes?.[role];
      const methods=['getX','getY','getZ','getW'].slice(0,Math.min(a.itemSize,4));
      let max=0;
      for(let i=0;i<a.count;i++){
        let sum=0;
        for(const method of methods){
          const value=a[method](i)-(relative?0:(base?.[method]?.(i)??0));
          if(Number.isFinite(value))sum+=value*value;
        }
        max=Math.max(max,Math.sqrt(sum));
      }
      out[role]=max;
    }
    return out;
  }
  function trueSourceMorphNode(o){
    if(!sourceAssociations||!sourceDocument)return null;
    const meshRef=sourceAssociations.get(o)?.meshes;
    if(meshRef==null)return null;
    let p=o;
    while(p){
      const nodeIndex=sourceAssociations.get(p)?.nodes;
      if(nodeIndex!=null){
        // glTF node weights are defined per actual node/mesh, not per draw primitive.
        if(sourceDocument.nodes?.[nodeIndex]?.mesh===meshRef)return {nodeIndex,meshIndex:meshRef,nodeName:p.name||sourceDocument.nodes[nodeIndex]?.name||'Node '+nodeIndex};
        return null;
      }
      p=p.parent;
    }
    return null;
  }
  function analyze(){
    stats={meshCount:0,vertexCount:0,triangleCount:0,boneCount:0,materialCount:0,skinnedMeshCount:0,morphTargetCount:0,rawMorphTargetCount:0,nodeCount:0,lineCount:0,pointCount:0};
    materials=new Map();let materialSet=new Set();nodes=[];nodeObjects=new Map();let meshIndex=0;const candidates=[];const usedNode=new Set();
    function walk(obj,parentId=null){
      const id=uniqueName(obj.uuid,usedNode);const name=obj.name||obj.type;
      const row={id,name,type:obj.type,parentId,mesh:!!obj.isMesh,bone:!!obj.isBone};nodes.push(row);nodeObjects.set(id,obj);
      if(obj.isMesh){
        stats.meshCount++;if(obj.isSkinnedMesh)stats.skinnedMeshCount++;
        stats.vertexCount+=obj.geometry?.attributes?.position?.count??0;
        stats.triangleCount+=Math.floor((obj.geometry?.index?.count??obj.geometry?.attributes?.position?.count??0)/3);
        materials.set(obj,obj.material);for(const m of Array.isArray(obj.material)?obj.material:[obj.material])if(m)materialSet.add(m);
        const dict=obj.morphTargetDictionary||{};
        if(Array.isArray(obj.morphTargetInfluences)){
          const n=obj.morphTargetInfluences.length;
          for(let i=0;i<n;i++){
            const targetName=Object.entries(dict).find(([k,v])=>v===i)?.[0]||('Morph '+i);
            candidates.push({mesh:obj,meshName:name,targetName,index:i,meshIndex,source:trueSourceMorphNode(obj),delta:geometryDeltaStats(obj,i)});
          }
        }
        meshIndex++;
      }else if(obj.isLine){stats.lineCount++;stats.vertexCount+=obj.geometry?.attributes?.position?.count??0;}
      else if(obj.isPoints){stats.pointCount++;stats.vertexCount+=obj.geometry?.attributes?.position?.count??0;}
      const children=obj.children.map(ch=>walk(ch,id));return {...row,children};
    }
    sceneTree=walk(root);stats.nodeCount=nodes.length;
    stats.materialCount=materialSet.size;
    const groups=new Map();
    for(const q of candidates){
      const key=q.source?'gltf-node:'+q.source.nodeIndex+':mesh:'+q.source.meshIndex+':target:'+q.index:'local-primitive:'+q.meshIndex+':target:'+q.index;
      if(!groups.has(key))groups.set(key,{members:[],targetName:q.targetName,index:q.index,meshName:q.source?.nodeName??q.meshName,sourceNodeIndex:q.source?.nodeIndex??null,sourceMeshIndex:q.source?.meshIndex??null});
      groups.get(key).members.push(q);
    }
    const grouped=[...groups.values()];const count=new Map();for(const q of grouped)count.set(q.targetName,(count.get(q.targetName)||0)+1);
    let used=new Set();
    morphItems=grouped.map(q=>({...q,
      name:uniqueName(count.get(q.targetName)===1?q.targetName:q.meshName+'::'+q.targetName,used),
      label:count.get(q.targetName)===1?q.targetName:q.meshName+' / '+q.targetName,min:0,max:1}));
    stats.morphTargetCount=morphItems.length;stats.rawMorphTargetCount=candidates.length;
    makeSkeleton();stats.boneCount=boneList.length;
    const cu=new Set();
    clipItems=clips.map((clip,index)=>({name:uniqueName(clip.name||('Animation '+(index+1)),cu),label:clip.name||('Animation '+(index+1)),duration:Number(clip.duration)||0,trackCount:clip.tracks.length,index}));
    if(clips.length){
      mixer=new THREE.AnimationMixer(root);
      mixer.addEventListener('finished',event=>{
        if(event.action===action){playing=false;updateSkeleton();emit();}
      });
    }
  }
  function findClip(which){
    if(typeof which==='number')return clipItems[which]||null;
    if(which&&typeof which==='object')which=which.name??which.index;
    if(which==null)return activeClip??clipItems[0]??null;
    return clipItems.find(k=>k.name===which)||null;
  }
  function setOverrides(){
    for(const item of morphItems)if(morphOverrides.has(item.name)){
      for(const m of item.members)m.mesh.morphTargetInfluences[m.index]=morphOverrides.get(item.name);
    }
  }
  function selectClip(which){
    if(!mixer||!clipItems.length){warn('动画 clip not available：该资产未携带动画。');return false;}
    const c=findClip(which);
    if(!c){warn('未知动画 clip。');return false;}
    if(activeClip===c&&action){playing=false;action.paused=true;emit();return true;}
    mixer.stopAllAction();
    action=mixer.clipAction(clips[c.index]);activeClip=c;
    action.reset();action.enabled=true;action.clampWhenFinished=true;action.setLoop(THREE.LoopOnce,1);action.setEffectiveWeight(1);action.setEffectiveTimeScale(speed);
    action.play();action.paused=false;mixer.update(0);action.paused=true;playing=false;
    setOverrides();root.updateMatrixWorld(true);updateSkeleton();emit();return true;
  }
  function play(which){
    const c=findClip(which);
    if(!c||!mixer){warn('动画 clip not available：没有可播放真实 clip。');return false;}
    if(activeClip!==c||!action)if(!selectClip(c.name))return false;
    if(action.time>=c.duration-1e-7||!action.isScheduled()){
      action.reset();action.enabled=true;action.clampWhenFinished=true;action.setLoop(THREE.LoopOnce,1);action.setEffectiveWeight(1);action.setEffectiveTimeScale(speed);action.play();
    }
    action.paused=false;playing=true;emit();return true;
  }
  function pause(){if(!action)return false;action.paused=true;playing=false;setOverrides();emit();return true;}
  function seek(time){
    if(!action){if(!selectClip(activeClip?.name??clipItems[0]?.name))return false;}
    if(!finite(time))return false;
    const requested=clamp(Number(time),0,activeClip.duration);
    // Use real AnimationMixer evaluation on current action. LoopOnce retains end.
    const wasPlaying=playing;
    if(!action.isScheduled()){action.reset();action.enabled=true;action.play();}
    action.enabled=true;action.paused=false;
    action.time=requested;mixer.update(0);
    action.paused=!wasPlaying;playing=wasPlaying&&requested<activeClip.duration;
    if(!playing)action.paused=true;
    setOverrides();root.updateMatrixWorld(true);updateSkeleton();emit();return true;
  }
  function setSpeed(v){if(!finite(v)||Number(v)<=0)return false;speed=clamp(Number(v),.05,5);if(action)action.setEffectiveTimeScale(speed);emit();return speed;}
  function getNodeTransform(nameOrId){
    let o=nodeObjects.get(nameOrId);
    if(!o){
      const matches=nodes.filter(n=>n.name===nameOrId);
      if(matches.length===1)o=nodeObjects.get(matches[0].id);
    }
    if(!o)return null;
    root?.updateMatrixWorld(true);
    return {id:o.uuid,name:o.name||o.type,type:o.type,position:o.position.toArray(),quaternion:o.quaternion.toArray(),scale:o.scale.toArray(),worldPosition:o.getWorldPosition(new THREE.Vector3()).toArray(),worldQuaternion:o.getWorldQuaternion(new THREE.Quaternion()).toArray(),worldMatrix:o.matrixWorld.toArray()};
  }
  function findMorph(name){return morphItems.find(q=>q.name===name)||null;}
  function setMorph(name,value){
    const q=findMorph(name);
    if(!q||!finite(value)){warn('真实 Morph not available：'+String(name));return false;}
    const val=Number(value);
    if(!q.members.length||q.members.some(m=>!m.mesh.morphTargetInfluences)){warn('真实 Morph influence 不存在。');return false;}
    morphOverrides.set(q.name,val);for(const m of q.members)m.mesh.morphTargetInfluences[m.index]=val;emit();return true;
  }
  function clearMorph(name){
    if(name==null)morphOverrides.clear();else if(!morphOverrides.delete(name)&&!findMorph(name)){warn('真实 Morph not available：'+String(name));return false;}
    // Restore unanimated base influences, then re-activate the actual clip at its
    // existing time. PropertyMixer may otherwise skip writing an unchanged track
    // value because a manual override wrote the property directly after sampling.
    const t=getCurrentTime(),wasPlaying=playing,c=activeClip;
    for(const q of morphItems)if(!morphOverrides.has(q.name))for(const m of q.members)m.mesh.morphTargetInfluences[m.index]=m.baseValue??0;
    if(mixer&&c){
      mixer.stopAllAction();
      action=mixer.clipAction(clips[c.index]);action.reset();action.enabled=true;
      action.clampWhenFinished=true;action.setLoop(THREE.LoopOnce,1);
      action.setEffectiveWeight(1);action.setEffectiveTimeScale(speed);action.play();
      action.time=clamp(t,0,c.duration);action.paused=false;mixer.update(0);
      playing=wasPlaying&&action.time<c.duration;action.paused=!playing;
    }
    setOverrides();root?.updateMatrixWorld(true);updateSkeleton();emit();return true;
  }
  function disposeAsset(){
    playing=false;
    if(mixer){mixer.stopAllAction();if(root)mixer.uncacheRoot(root);}
    mixer=null;action=null;activeClip=null;clips=[];clipItems=[];morphItems=[];morphOverrides.clear();
    clearSkeleton();
    // Restore actual source materials before asset disposal, then destroy previews.
    for(const [o,m]of materials)o.material=m;resetModeMaterials();materials.clear();
    if(root){scene.remove(root);disposeTree(root);}
    root=null;assetResources?.revoke();assetResources=null;
    sceneTree=null;nodes=[];nodeObjects.clear();sourceAssociations=null;sourceDocument=null;skeletonVisible=false;
  }
  async function loadFile(fileOrFiles,resources=[]){
    const files=list(fileOrFiles);
    const primary=files.find(f=>f instanceof Blob&&['glb','gltf','obj'].includes(ext(fileName(f))));
    if(!primary){error='请选择 GLB / glTF / OBJ 文件。';emit();throw new Error(error);}
    return loadBuffer(await primary.arrayBuffer(),primary.webkitRelativePath||primary.name,[...files,...list(resources)]);
  }
  async function loadBuffer(input,name='asset.glb',resources=[]){
    if(disposed||!available)throw new Error('3D 视口 not available。');
    const fmt=ext(name);if(!['glb','gltf','obj'].includes(fmt))throw new Error('不支持：'+fmt+'。仅 GLB/glTF 2.0 与基础 OBJ。');
    const token=++loadGeneration;loading=true;error=null;warnings=[];emit();
    let lm=null,newRoot=null,newClips=[],newAssociations=null,newDocument=null,pendingWarnings=[];
    try{
      lm=localManager(String(name),resources,w=>{if(token===loadGeneration&&!disposed){pendingWarnings.push(w);if(root&&assetName===String(name))warn(w);}});
      const buf=bufferView(input);
      if(fmt==='glb'||fmt==='gltf'){
        const info=gltfJSON(buf,fmt);
        if(!String(info.asset?.version||'').startsWith('2.'))throw new Error('仅支持 glTF 2.0。');
        for(const e of info.extensionsRequired||[])if(COMPRESSED[e])throw new Error(COMPRESSED[e]+' 需要单独解码器，本离线版 not available。请用 Blender 导出未压缩 glTF/GLB。');
        for(const q of [...(info.buffers||[]),...(info.images||[])])if(q.uri)lm.vetoUserURI(q.uri);
        const loader=new GLTFLoader(lm.manager);
        const g=await loader.parseAsync(fmt==='glb'?buf:new TextDecoder().decode(buf).replace(/^\uFEFF/,''),'');
        newRoot=g.scene||g.scenes?.[0];newClips=g.animations||[];newAssociations=g.parser?.associations??null;newDocument=info;
        if(!newRoot)throw new Error('glTF 无场景。');
      }else{
        const txt=new TextDecoder().decode(buf);
        const loader=new OBJLoader(lm.manager);
        const ml=txt.match(/^\s*mtllib\s+(.+?)\s*$/m);
        if(ml){
          const mtlName=ml[1].trim();
          if(!isNetworkOrAbsolute(mtlName)){
            try{
              const f=lm.resolve(mtlName,false);
              if(f instanceof Blob){
                const base=normalizedPath(mtlName)?.split('/').slice(0,-1).join('/')||'';
                const creator=new MTLLoader(lm.manager).parse(await f.text(),base?base+'/':'');
                // MTL texture URLs are resolved by the same strict local manager.
                creator.preload();loader.setMaterials(creator);
              }
            }catch(e){pendingWarnings.push('OBJ MTL/纹理未完整加载，使用基础材质：'+safeError(e));}
          }else pendingWarnings.push('OBJ 外部 MTL URI 已拒绝，使用基础材质。');
        }
        newRoot=loader.parse(txt);newClips=[];
      }
      if(token!==loadGeneration||disposed){disposeTree(newRoot);lm.revoke();return false;}
      const hasRenderable=[];newRoot.traverse(o=>{if(o.isMesh||o.isLine||o.isPoints)hasRenderable.push(o);});
      if(!hasRenderable.length)throw new Error('文件中没有可渲染的真实几何。');
      disposeAsset();root=newRoot;assetResources=lm;assetName=String(name);format=fmt;clips=newClips;sourceAssociations=newAssociations;sourceDocument=newDocument;warnings=pendingWarnings.slice();
      if(fmt==='obj')warnings.push('OBJ 基础视图；OBJ 不包含可用骨骼动画或 morph。外部 MTL/纹理只在提供本地文件时加载。');
      scene.add(root);root.updateMatrixWorld(true);analyze();
      for(const q of morphItems)for(const m of q.members)m.baseValue=Number(m.mesh.morphTargetInfluences?.[m.index]??0);
      applyMode();computeBounds();
      const requestedView=opts.initialView||'front';const a=directions[requestedView]||directions.front;
      camera.position.copy(center).add(new THREE.Vector3(...a).normalize().multiplyScalar(Math.max(radius*2,1e-5)));controls.target.copy(center);view=requestedView;
      fit();makeSkeleton();stats.boneCount=boneList.length;loading=false;emit();
      return getInfo();
    }catch(e){
      if(newRoot&&root!==newRoot)disposeTree(newRoot);
      if(lm&&assetResources!==lm)lm.revoke();
      if(token===loadGeneration&&!disposed){error=safeError(e);loading=false;emit();}
      throw e;
    }
  }
  function tick(now){
    if(disposed)return;
    frame=requestAnimationFrame(tick);
    const delta=lastTick===null?0:Math.min((now-lastTick)/1000,.10);lastTick=now;
    controls.update();
    if(mixer&&playing){mixer.update(delta);setOverrides();emit(false);}
    if(skeletonVisible)updateSkeleton();
    if(available){try{renderer.render(scene,camera);}catch(e){available=false;error='3D 渲染 not available：'+safeError(e);emit();}}
  }
  function onLost(e){e.preventDefault();available=false;playing=false;error='WebGL context lost（3D 资源不足或设备切换）。';emit();}
  function onRestored(){if(disposed)return;available=true;error=null;emit();}
  renderer.domElement.addEventListener('webglcontextlost',onLost,false);renderer.domElement.addEventListener('webglcontextrestored',onRestored,false);
  rebuildHelpers();frame=requestAnimationFrame(tick);queueMicrotask(()=>emit());
  return {loadFile,loadBuffer,fit,setView,setMode,getInfo,getClips,getMorphs,getNodes:()=>nodes.map(x=>({...x})),getNodeTransform,play,pause,seek,selectClip,setMorph,clearMorph,setSkeletonVisible,setGridVisible,setAxesVisible,setSpeed,getCurrentTime,
    dispose(){
      if(disposed)return;disposed=true;loadGeneration++;cancelAnimationFrame(frame);boxObserver?.disconnect();if(!boxObserver)window.removeEventListener('resize',updateSize);
      renderer.domElement.removeEventListener('webglcontextlost',onLost);renderer.domElement.removeEventListener('webglcontextrestored',onRestored);
      controls.dispose();disposeAsset();if(grid){grid.geometry.dispose();grid.material.dispose();}if(axes){axes.geometry.dispose();axes.material.dispose();}
      renderer.dispose();renderer.forceContextLoss();renderer.domElement.remove();
    }};
}

window.WorkbenchViewer=Object.freeze({create,version:'1.0.0',threeVersion:THREE_VERSION,offline:true,formats:['glb','gltf','obj']});
