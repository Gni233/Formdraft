/* Character Workbench v1: offline JSON and local file references.
   No network requests, DOM interpolation, asset generation or original-file writes. */
(function (root) {
  'use strict';
  const FORMAT = 'workbench/v1';
  const STORAGE_KEY = 'workbench/v1:project';
  const MAX_EMBED_FILE = 256 * 1024;
  const MAX_EMBED_TOTAL = 2 * 1024 * 1024;
  const MAX_PROJECT_BYTES = 16 * 1024 * 1024;
  const MAX_LOCAL_BYTES = 1024 * 1024;
  const MAX_ASSET_COUNT = 1000;
  const IMAGE_MIMES = new Set(['image/png','image/jpeg','image/webp','image/gif','image/avif']);
  const TEXT_MIMES = new Set(['text/plain','text/csv','text/tab-separated-values','application/json','text/markdown']);
  const BAD_KEYS = new Set(['__proto__','prototype','constructor']);
  const localFiles = new Map(); // runtime only; deliberately not serialized
  const activeBlobURLs = new Set();
  let nextId = 0;

  class ProjectError extends Error {
    constructor(message, code = 'INVALID_PROJECT') { super(message); this.name='ProjectError'; this.code=code; }
  }
  const fail = (message, code) => { throw new ProjectError(message, code); };
  const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v) &&
    (Object.getPrototypeOf(v) === Object.prototype || Object.getPrototypeOf(v) === null);
  const now = () => new Date().toISOString();
  const bytes = s => new TextEncoder().encode(s).byteLength;
  function makeId(prefix) {
    const u = root.crypto && typeof root.crypto.randomUUID === 'function'
      ? root.crypto.randomUUID() : Date.now().toString(36) + '-' + (++nextId).toString(36) + '-' + Math.random().toString(36).slice(2,10);
    return prefix + '-' + u;
  }
  function cloneJSON(value) {
    const stack = new Set(); let count=0;
    function visit(v, depth) {
      if (depth>64 || ++count>250000) fail('项目 JSON 太深或节点过多。','PROJECT_LIMIT');
      if (v===null || typeof v==='string' || typeof v==='boolean') return v;
      if (typeof v==='number') { if (!Number.isFinite(v)) fail('项目含非有限数值。'); return v; }
      if (typeof v!=='object') fail('项目只接受 JSON 数据（不要放 File、函数或运行时引用）。');
      if (stack.has(v)) fail('项目含循环引用。');
      if (!Array.isArray(v) && !isObject(v)) fail('项目只接受普通 JSON 对象。');
      stack.add(v);
      let out;
      if (Array.isArray(v)) {
        out = v.map(x => x===undefined ? null : visit(x,depth+1));
      } else {
        out={};
        for (const key of Object.keys(v)) {
          if (BAD_KEYS.has(key)) fail('拒绝潜在原型污染字段：'+key,'UNSAFE_KEY');
          const desc=Object.getOwnPropertyDescriptor(v,key);
          if (!desc || !('value' in desc)) fail('JSON 对象不能含访问器。','UNSAFE_KEY');
          if (desc.value!==undefined) out[key]=visit(desc.value,depth+1);
        }
      }
      stack.delete(v); return out;
    }
    return visit(value,0);
  }
  function textField(value, name, max=512, empty=true) {
    if (typeof value!=='string' || value.length>max || (!empty && !value.trim()) || /\u0000/.test(value))
      fail(name+' 必须是有效字符串。');
    return value;
  }
  function identifier(value, name) {
    textField(value,name,128,false);
    if (!/^[\p{L}\p{N}][\p{L}\p{N}._-]*$/u.test(value)) fail(name+' 只能用字母、数字、点、下划线、连字符，且不含空格。');
    return value;
  }
  const arrayField = (v,name) => {
    if (v===undefined) return [];
    if (!Array.isArray(v)) fail(name+' 必须是数组。');
    return v;
  };
  const objectField = (v,name,def={}) => {
    if (v===undefined) return def;
    if (!isObject(v)) fail(name+' 必须是对象。');
    return v;
  };
  function decodeSafeDataURL(src) {
    if (typeof src!=='string' || src.length>Math.ceil(MAX_EMBED_FILE/3)*4+100) return null;
    const m=/^data:([a-z0-9.+-]+\/[a-z0-9.+-]+);base64,([A-Za-z0-9+/]*={0,2})$/i.exec(src);
    if (!m) return null;
    const mime=m[1].toLowerCase(), raw=m[2];
    if (!IMAGE_MIMES.has(mime) && !TEXT_MIMES.has(mime)) return null;
    if (raw.length%4!==0 || (raw.includes('=') && !/^[A-Za-z0-9+/]+={1,2}$/.test(raw))) return null;
    const n=raw.length/4*3-(raw.endsWith('==')?2:(raw.endsWith('=')?1:0));
    if (n<0 || n>MAX_EMBED_FILE) return null;
    return {mime, size:n, base64:raw};
  }
  function safeRelative(src) {
    if (typeof src!=='string' || !src || src.length>1024 || /[\\:#?\u0000-\u001f\u007f]/.test(src) || src.startsWith('/') || src.trim()!==src) return false;
    let decoded=src;
    // Decode repeatedly to reject traversal or a URL hidden in percent encoding.
    for (let i=0;i<3;i++) {
      try { const d=decodeURIComponent(decoded); if (d===decoded) break; decoded=d; } catch (_) { return false; }
    }
    if (/[\\:#?\u0000-\u001f\u007f%]/.test(decoded) || decoded.startsWith('/') || decoded.trim()!==decoded) return false;
    return decoded.split('/').every((part,i) => part!=='' && part!=='..' && (part!=='.' || i===0));
  }
  function safeAssetSrc(src) {
    if (typeof src!=='string') return null;
    if (decodeSafeDataURL(src)) return src;
    if (activeBlobURLs.has(src)) return src;
    if (safeRelative(src)) return src;
    return null;
  }
  function createDefault() {
    const id=makeId('v'), date=now();
    return {format:FORMAT,title:'未命名角色项目',character:{name:'',intent:'',style:'',notes:''},
      assets:[],versions:[{id,label:'初始作者草稿',createdAt:date,status:'draft',summary:'',assets:[],metrics:[],feedback:[]}],
      currentVersionId:id,views:{compare:{},viewer:{}},measurements:[]};
  }
  function unavailable(asset, reason, removeSrc=true) {
    const x={...asset,missing:true,missingReason:reason};
    if (removeSrc) delete x.src;
    const old=isObject(x.externalFile) ? x.externalFile : {};
    x.externalFile={...old,name:old.name || asset.name,mime:old.mime || asset.mime};
    if (asset.size!==undefined) x.externalFile.size=asset.size;
    if (asset.relativePath!==undefined) x.externalFile.relativePath=asset.relativePath;
    return x;
  }
  function normalize(value) {
    let project=cloneJSON(value);
    if (!isObject(project) || project.format!==FORMAT) fail('不支持此项目格式；需要 format:"workbench/v1"。','FORMAT');
    project.title=textField(project.title===undefined?'未命名角色项目':project.title,'title',512,false);
    project.character=objectField(project.character,'character',{});
    project.views=objectField(project.views,'views',{});
    if (project.views.compare===undefined) project.views.compare={};
    if (project.views.viewer===undefined) project.views.viewer={};
    project.measurements=arrayField(project.measurements,'measurements');
    project.assets=arrayField(project.assets,'assets'); project.versions=arrayField(project.versions,'versions');
    if (project.assets.length>MAX_ASSET_COUNT || project.versions.length>1000) fail('项目的资产或版本过多。','PROJECT_LIMIT');
    const assetIds=new Set(), versionIds=new Set();
    project.assets=project.assets.map((a,i)=>{
      if(!isObject(a)) fail('assets['+i+'] 必须是对象。');
      identifier(a.id,'assets['+i+'].id');
      if(assetIds.has(a.id)) fail('重复资产 ID：'+a.id,'DUPLICATE_ID'); assetIds.add(a.id);
      textField(a.name,'asset '+a.id+'.name',512,false);
      if (a.type===undefined) a.type='other';
      textField(a.type,'asset '+a.id+'.type',80,false);
      if (a.mime===undefined) a.mime='application/octet-stream';
      textField(a.mime,'asset '+a.id+'.mime',128,false);
      if(!/^[A-Za-z0-9.+-]+\/[A-Za-z0-9.+-]+$/.test(a.mime)) fail('无效 MIME：'+a.id);
      if(a.size!==undefined && (!Number.isSafeInteger(a.size)||a.size<0)) fail('asset size 必须为非负整数。');
      if(a.versionId!==undefined && a.versionId!==null) identifier(a.versionId,'asset '+a.id+'.versionId');
      if(a.missing!==undefined && typeof a.missing!=='boolean') fail('asset missing 必须是 boolean。');
      if(a.src!==undefined && a.src!==null) {
        if(typeof a.src!=='string') fail('asset src 必须是字符串。');
        if(a.src.startsWith('blob:') && !activeBlobURLs.has(a.src)) {
          a=unavailable(a,'上次会话的 blob URL 已不可用；请重新关联本地文件。');
        } else if(!safeAssetSrc(a.src)) fail('不安全或超过内嵌上限的 asset src：'+a.id+'。只接受本地相对路径、本会话文件或小图/文本 data URL。','UNSAFE_SRC');
        const data=a.src && decodeSafeDataURL(a.src);
        if(data && data.mime!==a.mime.toLowerCase()) fail('data URL 的 MIME 与 asset MIME 不同：'+a.id,'MIME_MISMATCH');
        if(data && a.size!==undefined && data.size!==a.size) fail('data URL 字节数与 asset size 不同：'+a.id,'SIZE_MISMATCH');
        if(data && a.size===undefined) a.size=data.size;
      }
      return a;
    });
    project.versions=project.versions.map((v,i)=>{
      if(!isObject(v)) fail('versions['+i+'] 必须是对象。');
      identifier(v.id,'versions['+i+'].id');
      if(versionIds.has(v.id)) fail('重复版本 ID：'+v.id,'DUPLICATE_ID'); versionIds.add(v.id);
      v.label=textField(v.label===undefined?v.id:v.label,'version label',512,false);
      if(v.createdAt!==undefined) textField(v.createdAt,'version createdAt',128,false); // no invented dates
      v.status=textField(v.status===undefined?'unknown':v.status,'version status',128,false);
      v.summary=textField(v.summary===undefined?'':v.summary,'version summary',32768,true);
      v.assets=arrayField(v.assets,'version assets'); v.metrics=arrayField(v.metrics,'version metrics'); v.feedback=arrayField(v.feedback,'version feedback');
      if(v.previousVersionId!==undefined && v.previousVersionId!==null) identifier(v.previousVersionId,'previousVersionId');
      return v;
    });
    for (const a of project.assets) if(a.versionId!==undefined && a.versionId!==null && !versionIds.has(a.versionId)) fail('asset '+a.id+' 指向不存在的 versionId。','MISSING_REFERENCE');
    for (const v of project.versions) {
      if(v.previousVersionId!==undefined && v.previousVersionId!==null && (!versionIds.has(v.previousVersionId)||v.previousVersionId===v.id)) fail('无效 previousVersionId：'+v.id,'MISSING_REFERENCE');
      for(const ref of v.assets) {
        const id=typeof ref==='string' ? ref : (isObject(ref) ? (ref.assetId===undefined?ref.id:ref.assetId) : undefined);
        identifier(id,'version '+v.id+' 的 assetId');
        if(!assetIds.has(id)) fail('version '+v.id+' 指向不存在的资产 '+id+'。如文件缺失，请先声明 missing 资产。','MISSING_REFERENCE');
      }
    }
    for(const k of ['currentVersionId','selectedVersionId']) {
      if(project[k]!==undefined && project[k]!==null && project[k]!=='') {
        identifier(project[k],k);
        if(!versionIds.has(project[k])) fail(k+' 指向不存在的版本。','MISSING_REFERENCE');
      }
    }
    // Timeline links must be an acyclic graph, without changing author-defined ordering.
    const parent=new Map(project.versions.map(v=>[v.id,v.previousVersionId]));
    for (const v of project.versions) {
      const seen=new Set(); let id=v.id;
      while(id) { if(seen.has(id)) fail('版本 previousVersionId 形成循环。','VERSION_CYCLE'); seen.add(id); id=parent.get(id); }
    }
    if(bytes(JSON.stringify(project))>MAX_PROJECT_BYTES) fail('项目 JSON 过大；大模型/素材请独立保存并保留文件引用。','PROJECT_LIMIT');
    return project;
  }
  async function loadProject(file) {
    let json;
    if(typeof file==='string') {
      if(bytes(file)>MAX_PROJECT_BYTES) fail('项目文件超过 16 MiB。','PROJECT_LIMIT');
      json=file;
    } else {
      if(!file || typeof file.text!=='function') fail('请选择本地 JSON 项目文件。','INVALID_FILE');
      if(Number.isFinite(file.size)&&file.size>MAX_PROJECT_BYTES) fail('项目文件超过 16 MiB。','PROJECT_LIMIT');
      json=await file.text();
    }
    let obj;
    try { obj=JSON.parse(json.replace(/^\uFEFF/,'')); } catch(e) { fail('无法解析项目 JSON：'+e.message,'BAD_JSON'); }
    // Imported manifests never authorize an object URL from any existing session.
    if(isObject(obj)&&Array.isArray(obj.assets)) obj.assets=obj.assets.map(a=>isObject(a)&&typeof a.src==='string'&&a.src.startsWith('blob:')?unavailable(a,'导入的对象 URL 不是可持久资源；请重新关联本地文件。'):a);
    const p=normalize(obj);
    // A chosen JSON File does not grant permission to all sibling paths. Preserve relative path
    // as a reference but mark it unverified until the user relinks or the host verifies it.
    p.assets=p.assets.map(a=>a.src&&safeRelative(a.src)
      ? unavailable(a,'项目中的相对文件路径未在本会话验证；请重新关联或由本地工作站验证。',false)
      : a);
    return p;
  }
  function identifyFile(file) {
    const name=file.name||'unnamed', n=name.toLowerCase(), ext=n.includes('.')?n.split('.').pop():'';
    const imageMap={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',gif:'image/gif',avif:'image/avif'};
    if(ext==='glb')return ['glb','model/gltf-binary'];
    if(ext==='gltf')return ['gltf','model/gltf+json'];
    if(ext==='obj')return ['obj','text/plain'];
    if(ext in imageMap)return ['image',imageMap[ext]];
    if(ext==='svg')return ['other','application/octet-stream']; // never an active SVG data URL
    if(['json','csv','tsv','txt','log','md','yaml','yml'].includes(ext)) {
      const m=ext==='json'?'application/json':ext==='csv'?'text/csv':ext==='tsv'?'text/tab-separated-values':ext==='md'?'text/markdown':'text/plain';
      const t=/测绘|测量|measure|guide|landmark|section|contour/i.test(name)?'measurement':ext==='log'||/log|日志|receipt|回执/i.test(name)?'log':ext==='json'?'json':'text';
      return [t,m];
    }
    return ['other','application/octet-stream'];
  }
  const canEmbed = a => !['glb','gltf','obj','model'].includes(a.type) &&
      (IMAGE_MIMES.has(a.mime)||TEXT_MIMES.has(a.mime));
  function releaseAsset(id) {
    const rec=localFiles.get(id);
    if(rec&&rec.url) { activeBlobURLs.delete(rec.url); try{root.URL.revokeObjectURL(rec.url);}catch(_){} }
    return localFiles.delete(id);
  }
  function clearRuntimeFiles() {
    const ids=[...localFiles.keys()]; for(const id of ids) releaseAsset(id); return ids.length;
  }
  function base64(buffer) {
    const u=new Uint8Array(buffer); let s='';
    for(let i=0;i<u.length;i+=16384) s+=String.fromCharCode(...u.subarray(i,i+16384));
    return root.btoa(s);
  }
  async function ingestOne(file, id, embedBudget) {
    if(!file||typeof file.arrayBuffer!=='function'||typeof file.slice!=='function') fail('请选择本地 File/Blob。','INVALID_FILE');
    const [type,mime]=identifyFile(file);
    let a={id,name:textField(file.name||'unnamed','file name',512,false),type,mime,size:file.size};
    if(typeof file.webkitRelativePath==='string'&&safeRelative(file.webkitRelativePath)) a.relativePath=file.webkitRelativePath;
    if(file.size===0) { a=unavailable(a,'空文件；没有实际可用资产。'); return [a,0]; }
    if(type==='glb') {
      const hdr=new Uint8Array(await file.slice(0,12).arrayBuffer());
      const view=hdr.length===12?new DataView(hdr.buffer,hdr.byteOffset,12):null;
      if(!view||view.getUint32(0,true)!==0x46546C67||view.getUint32(4,true)!==2||view.getUint32(8,true)!==file.size) {
        a=unavailable(a,'GLB 头无效（需要 glTF 2.0 二进制及实际文件长度相符）。');
        return [a,0];
      }
    }
    if(canEmbed(a)&&file.size<=MAX_EMBED_FILE&&file.size<=embedBudget) {
      a.src='data:'+mime+';base64,'+base64(await file.arrayBuffer()); a.encoding='dataURL';
      localFiles.set(id,{file,url:null}); return [a,file.size];
    }
    if(typeof root.URL.createObjectURL!=='function') fail('当前环境不支持本地对象 URL。','BLOB_UNAVAILABLE');
    const url=root.URL.createObjectURL(file);
    activeBlobURLs.add(url);localFiles.set(id,{file,url});
    a.src=url;a.encoding='sessionBlob';
    if(type==='gltf'||type==='obj') a.note='伴随材质/纹理请在本地明确选择；不会由数据层自动请求外部地址。';
    return [a,0];
  }
  async function ingestFiles(files, options={}) {
    const list=Array.from(files||[]);
    if(list.length>MAX_ASSET_COUNT) fail('一次导入的资产过多。','PROJECT_LIMIT');
    let budget=options.embedSmall===false?0:MAX_EMBED_TOTAL;const out=[];
    try {
      for (const file of list) { const id=makeId('a');const [a,used]=await ingestOne(file,id,budget);budget-=used;out.push(a); }
      return out;
    } catch(e) {
      for (const a of out) releaseAsset(a.id);
      throw e;
    }
  }
  function getFile(assetOrId) {const r=localFiles.get(typeof assetOrId==='string'?assetOrId:assetOrId.id);return r?r.file:null;}
  async function relinkAsset(asset,file,options={}) {
    if(!isObject(asset))fail('relinkAsset 需要已有资产记录。');
    identifier(asset.id,'asset.id');
    // Do not revoke the prior valid selection until the replacement has been checked.
    const candidateId=makeId('a'),[fresh]=await ingestOne(file,candidateId,options.embedSmall===false?0:MAX_EMBED_TOTAL);
    if(fresh.missing){releaseAsset(candidateId);fail(fresh.missingReason,'RELINK_INVALID');}
    releaseAsset(asset.id);
    localFiles.set(asset.id,localFiles.get(candidateId));localFiles.delete(candidateId);
    const out={...asset,...fresh,id:asset.id,missing:false};
    delete out.missingReason; delete out.externalFile; return out;
  }
  async function readLocalText(asset, limit=MAX_EMBED_TOTAL) {
    if(!asset||!TEXT_MIMES.has(asset.mime)||!Number.isSafeInteger(limit)||limit<0)fail('只允许显式读取本地文本/JSON。','TEXT_ONLY');
    const file=getFile(asset);
    if(file) { if(file.size>limit) fail('该文本过大，未整段读取。','TEXT_LIMIT'); return file.text(); }
    const data=decodeSafeDataURL(asset.src);
    if(!data||data.size>limit) fail('该文本需要重新关联本地文件，或超出读取上限。','TEXT_UNAVAILABLE');
    const raw=root.atob(data.base64), u=Uint8Array.from(raw,x=>x.charCodeAt(0));
    return new TextDecoder().decode(u);
  }
  function portableProject(value, embedSmall) {
    const p=normalize(value),warnings=[]; let budget=MAX_EMBED_TOTAL;
    p.assets=p.assets.map(a=>{
      const data=decodeSafeDataURL(a.src);
      if(data) {
        if(embedSmall&&canEmbed(a)&&data.size<=budget) {budget-=data.size;return a;}
        warnings.push(a.name+'：未嵌入，须独立保存/重新关联文件。');
        return unavailable(a,'此导出只含文件引用；请重新关联。');
      }
      if(typeof a.src==='string'&&a.src.startsWith('blob:')) {
        warnings.push(a.name+'：会话对象 URL 不可跨会话，须独立保存/重新关联文件。');
        return unavailable(a,'原始本地文件未打包；请重新关联。');
      }
      if(!a.src) {if(!a.missing) a=unavailable(a,'没有可用的内嵌/会话资产；请关联本地文件。');return a;}
      if(safeRelative(a.src)) {warnings.push(a.name+'：仅保相对引用，文件须独立保存。');return a;}
      return a;
    });
    // Unknown extension fields remain unchanged in portable JSON; only real recognized asset
    // sources are handled. Reject excessive JSON rather than silently discard extension fields.
    if(bytes(JSON.stringify(p))>MAX_PROJECT_BYTES) fail('导出 JSON 太大；请单独保存大型扩展内容。','PROJECT_LIMIT');
    return {project:p,warnings};
  }
  function portableFilename(title,filename) {
    const s=(typeof filename==='string'&&filename.trim()?filename:title||'workbench-project')
      .replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_').slice(0,160);
    return /\.json$/i.test(s)?s:s+'.json';
  }
  function saveProject(value, filename, options={}) {
    try {
      const {project,warnings}=portableProject(value,options.embedSmall!==false);
      const json=JSON.stringify(project,null,2)+'\n';
      if(bytes(json)>MAX_PROJECT_BYTES) fail('导出 JSON 太大（包含格式排版）。','PROJECT_LIMIT');
      filename=portableFilename(project.title,filename);
      if(options.download!==false) {
        if(!root.document||!root.URL.createObjectURL)fail('当前环境无法下载；可用 download:false 取得 JSON 内容。','DOWNLOAD_UNAVAILABLE');
        const url=root.URL.createObjectURL(new Blob([json],{type:'application/json'}));
        const a=root.document.createElement('a');a.href=url;a.download=filename;a.hidden=true;
        (root.document.body||root.document.documentElement).appendChild(a);a.click();a.remove();
        root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
      }
      return {ok:true,project,filename,warnings,bytes:bytes(json),json};
    } catch(e) { return {ok:false,error:e.message,code:e.code||'EXPORT_FAILED'}; }
  }
  function removeRuntimeContent(v, warnings, path='project') {
    if(typeof v==='string'&&/^(?:data:|blob:)/i.test(v)) {warnings.push(path+'：运行时/内嵌内容未存本地 metadata。');return null;}
    if(Array.isArray(v))return v.map((x,i)=>removeRuntimeContent(x,warnings,path+'['+i+']'));
    if(isObject(v)) {
      const out={};
      for(const [k,x]of Object.entries(v)) out[k]=removeRuntimeContent(x,warnings,path+'.'+k);
      return out;
    }
    return v;
  }
  function saveLocal(value, key=STORAGE_KEY) {
    try {
      const {project,warnings}=portableProject(value,false);
      project.assets=project.assets.map(a=>{
        const c={...a};
        for(const k of ['text','content','payload','data','base64','blob','bytes']) {
          if(c[k]!==undefined && (typeof c[k]==='string' || typeof c[k]==='object')) {
            delete c[k]; warnings.push(a.name+'：实际内容未存 metadata。');
          }
        }
        return c;
      });
      const meta=removeRuntimeContent(project,warnings);
      const json=JSON.stringify({storageFormat:'workbench-meta/v1',savedAt:now(),project:meta,warnings});
      if(bytes(json)>MAX_LOCAL_BYTES) fail('metadata 超过 1 MiB；请使用项目 JSON 导出。','LOCAL_LIMIT');
      if(!root.localStorage)fail('浏览器未提供 localStorage。','LOCAL_UNAVAILABLE');
      root.localStorage.setItem(key,json);
      return {ok:true,warnings,bytes:bytes(json)};
    } catch(e) {return {ok:false,error:e.message,code:e.code||'LOCAL_SAVE_FAILED'};}
  }
  function loadLocal(key=STORAGE_KEY) {
    try {
      if(!root.localStorage)fail('浏览器未提供 localStorage。','LOCAL_UNAVAILABLE');
      const json=root.localStorage.getItem(key);
      if(json===null)return {ok:true,project:null,empty:true,warnings:[]};
      if(bytes(json)>MAX_LOCAL_BYTES)fail('已保存 metadata 超过限制。','LOCAL_LIMIT');
      const stored=JSON.parse(json), wrapper=stored&&stored.storageFormat==='workbench-meta/v1';
      const project=normalize(wrapper?stored.project:stored);
      return {ok:true,project,warnings:wrapper&&Array.isArray(stored.warnings)?stored.warnings:[],savedAt:wrapper?stored.savedAt:undefined};
    } catch(e) {return {ok:false,project:null,error:e.message,code:e.code||'LOCAL_LOAD_FAILED'};}
  }
  const api=Object.freeze({createDefault,normalize,loadProject,saveProject,ingestFiles,loadLocal,saveLocal,
    safeAssetSrc,getFile,relinkAsset,releaseAsset,clearRuntimeFiles,readLocalText,ProjectError,
    limits:Object.freeze({MAX_EMBED_FILE,MAX_EMBED_TOTAL,MAX_PROJECT_BYTES,MAX_LOCAL_BYTES}),FORMAT,STORAGE_KEY});
  root.WorkbenchProject=api;
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof window!=='undefined'?window:globalThis);
