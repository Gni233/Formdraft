/* Character Workbench image comparison. Browser-local; no fetch/CDN/storage. */
(function(global){
"use strict";
const SCHEMA="workbench.compare.v1",SIDE=["left","right"],MODES=["side","overlay","wipe"];
const allowed=/^data:image\/(?:png|jpeg|jpg|webp|gif|bmp|avif|x-ms-bmp|tiff|x-icon|vnd\.microsoft\.icon);base64,[A-Za-z0-9+/=\s]+$/i;
const MIME={"png":"image/png","jpg":"image/jpeg","jpeg":"image/jpeg","gif":"image/gif","webp":"image/webp","bmp":"image/bmp","avif":"image/avif","tif":"image/tiff","tiff":"image/tiff","ico":"image/x-icon"};
const clone=x=>JSON.parse(JSON.stringify(x)),num=(x,d=0)=>Number.isFinite(Number(x))?Number(x):d,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),str=(x,d="")=>typeof x==="string"?x:d;
const id=()=>global.crypto&&crypto.randomUUID?crypto.randomUUID():Date.now().toString(36)+"-"+Math.random().toString(36).slice(2);
const finitePoint=p=>p&&typeof p.x==="number"&&Number.isFinite(p.x)&&typeof p.y==="number"&&Number.isFinite(p.y);
const length=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
const fresh=()=>({schema:SCHEMA,images:[],selection:{left:null,right:null},settings:{mode:"side",active:"left",opacity:.5,wipe:.5,transforms:{left:{zoom:1,panX:0,panY:0},right:{zoom:1,panX:0,panY:0}}},annotations:[],calibrations:{}});
function normalize(d){
 if(!d||typeof d!=="object"||Array.isArray(d))throw new TypeError("对照数据需要JSON对象");
 if(d.schema&&d.schema!==SCHEMA)throw new Error("不支持的对照数据版本");
 const s=fresh(),seen=new Set();
 for(const raw of Array.isArray(d.images)?d.images:[]){
  if(!raw||typeof raw!=="object")continue;
  const hasSrc=typeof raw.src==="string"&&allowed.test(raw.src),missing=(raw.src===null||raw.src===undefined&&raw.missing===true);if(!hasSrc&&!missing)continue;
  let key=str(raw.id)||id();if(["__proto__","constructor","prototype"].includes(key)||seen.has(key))continue;seen.add(key);
  s.images.push({id:key,name:str(raw.name,"未命名"),role:str(raw.role),version:str(raw.version),view:str(raw.view,"任意板"),filename:str(raw.filename),src:hasSrc?raw.src:null,missing:!hasSrc,width:Math.max(0,num(raw.width)),height:Math.max(0,num(raw.height))});
 }
 const sel=d.selection||{},q=d.settings||{};
 s.selection.left=seen.has(sel.left)?sel.left:(s.images[0]||{}).id||null;
 s.selection.right=seen.has(sel.right)?sel.right:(s.images.find(i=>i.id!==s.selection.left)||{}).id||null;
 if(sel.left===null)s.selection.left=null;if(sel.right===null)s.selection.right=null;
 s.settings.mode=MODES.includes(q.mode)?q.mode:"side";s.settings.active=SIDE.includes(q.active)?q.active:"left";
 s.settings.opacity=clamp(num(q.opacity,.5),0,1);s.settings.wipe=clamp(num(q.wipe,.5),0,1);
 for(const side of SIDE){const a=q.transforms&&q.transforms[side]||{};s.settings.transforms[side]={zoom:clamp(num(a.zoom,1),.15,16),panX:num(a.panX),panY:num(a.panY)};}
 for(const a of Array.isArray(d.annotations)?d.annotations:[]){
  if(!a||!seen.has(a.imageId)||!["measure","guide","unknown"].includes(a.kind)||!Array.isArray(a.points))continue;
  const k=a.kind==="unknown"?1:2;if(a.points.length!==k||!a.points.every(finitePoint))continue;
  s.annotations.push({id:str(a.id)||id(),imageId:a.imageId,kind:a.kind,points:a.points.map(p=>({x:p.x,y:p.y})),note:str(a.note),status:a.kind==="unknown"?"unknown":"observed"});
 }
 const c=d.calibrations||{};
 for(const image of s.images){const a=Object.prototype.hasOwnProperty.call(c,image.id)?c[image.id]:null;
  if(!a||!Array.isArray(a.points)||a.points.length!==2||!a.points.every(finitePoint)||!(num(a.units)>0)||!str(a.unit).trim())continue;
  const p=a.points.map(p=>({x:p.x,y:p.y})),pixels=length(...p);if(!(pixels>0))continue;
  s.calibrations[image.id]={points:p,pixels,units:num(a.units),unit:str(a.unit)};
 }
 return s;
}
function create(container,options={}){
 if(!(container instanceof Element))throw new TypeError("WorkbenchCompare.create requires a container element");
 const root=document.createElement("section");root.className="wbc-root";root.setAttribute("aria-label","多视图与对照工作台");
 root.innerHTML=`
 <header class="wbc-heading"><div><h2>多视图 · 对照测绘</h2><p>本地图片，不上传。像素距离来自原图，实物单位仅由手工标尺定义。</p></div><div class="wbc-top-actions"><label class="wbc-button">＋ 导入图片<input data-wbc="files" type="file" accept="image/png,image/jpeg,image/webp,image/gif,image/bmp,image/avif,image/tiff" multiple hidden></label><button data-wbc="export" type="button">导出对照 JSON</button><label class="wbc-button">恢复 JSON<input data-wbc="import" type="file" accept=".json,application/json" hidden></label></div></header>
 <div class="wbc-library"><div class="wbc-library-title"><strong>图片库</strong><span data-wbc="count">0 张</span></div><div class="wbc-thumbs" data-wbc="thumbs"></div><div class="wbc-edit" data-wbc="editor" hidden>
 <label>编辑图片<select data-wbc="editing"></select></label><label>图片名<input data-wbc="name" type="text"></label><label>角色<input data-wbc="role" type="text" placeholder="角色或来源"></label><label>版本<input data-wbc="version" type="text" placeholder="V1 / 参考"></label><label>视角<input data-wbc="view" type="text" placeholder="正面 / 侧面 / 背面 / ±45° / 任意板"></label><label data-wbc="relink-control" class="wbc-button" hidden>重新关联原图<input data-wbc="relink" type="file" accept="image/png,image/jpeg,image/webp,image/gif,image/bmp,image/avif,image/tiff" hidden></label><button data-wbc="remove" type="button" class="wbc-danger">移除图片</button></div></div>
 <div class="wbc-bar"><label>A 图<select data-wbc="left"></select></label><label>B 图<select data-wbc="right"></select></label><button data-wbc="swap" type="button">交换 A/B</button><label>对照方式<select data-wbc="mode"><option value="side">双图并排</option><option value="overlay">透明叠加</option><option value="wipe">擦拭</option></select></label><label data-wbc="opacity-control" hidden>透明度（B）<input data-wbc="opacity" type="range" min="0" max="100" value="50"><output data-wbc="opacity-text"></output></label><label data-wbc="wipe-control" hidden>擦拭位置<input data-wbc="wipe" type="range" min="0" max="100" value="50"><output data-wbc="wipe-text"></output></label></div>
 <div class="wbc-bar wbc-toolbar"><label>活动图片<select data-wbc="active"><option value="left">A</option><option value="right">B</option></select></label><label>工具<select data-wbc="tool"><option value="pan">平移 / 缩放</option><option value="measure">两点距离</option><option value="guide">两点辅助线</option><option value="calibrate">两点手工标尺</option><option value="unknown">未知位置（单击）</option></select></label><label>标注名<input data-wbc="note" type="text" placeholder="颧颊 / 遮挡"></label><label data-wbc="known-control" hidden>已知距离<input data-wbc="known" type="number" min="0" step="any" placeholder="输入实物长度"></label><label data-wbc="unit-control" hidden>单位<input data-wbc="unit" type="text" placeholder="mm / cm / D"></label><button data-wbc="reset" type="button">复位活动图</button><button data-wbc="cancel" type="button">取消待定点</button></div>
 <div class="wbc-hint" data-wbc="hint" aria-live="polite">拖入图片，或选择本地文件；滚轮缩放，平移工具拖动。</div>
 <div class="wbc-panels" data-wbc="panels">
 <div class="wbc-panel" data-wbc-side="left"><div class="wbc-panel-head"><strong data-wbc="caption-left">A</strong><span data-wbc="scale-left"></span></div><canvas data-wbc="canvas-left" tabindex="0" aria-label="A 图交互对照画布"></canvas></div>
 <div class="wbc-panel" data-wbc-side="right"><div class="wbc-panel-head"><strong data-wbc="caption-right">B</strong><span data-wbc="scale-right"></span></div><canvas data-wbc="canvas-right" tabindex="0" aria-label="B 图交互对照画布"></canvas></div></div>
 <div class="wbc-foot"><div class="wbc-calib"><strong>活动图标尺</strong><span data-wbc="calib"></span><button data-wbc="clear-calib" type="button">清除标尺</button></div><strong>标注与测量</strong><div class="wbc-annotations" data-wbc="annotations"></div></div>`;
 container.append(root);
 const $=k=>root.querySelector('[data-wbc="'+k+'"]');
 const canv={left:$("canvas-left"),right:$("canvas-right")};
 const ctx={left:canv.left.getContext("2d"),right:canv.right.getContext("2d")};
 let state=fresh(),disposed=false,editing=null,pending=null,drag=null,tool="pan",timer=null,raf=null,dropDepth=0;
 const cached=new Map(),listeners=[];
 const on=(el,ev,fn,opt)=>{el.addEventListener(ev,fn,opt);listeners.push(()=>el.removeEventListener(ev,fn,opt));};
 const imageBy=id=>state.images.find(i=>i.id===id);
 const current=side=>imageBy(state.selection[side]);
 const transform=side=>state.settings.transforms[side]||(state.settings.transforms[side]={zoom:1,panX:0,panY:0});
 const status=s=>{$("hint").textContent=s;};
 const label=i=>[i.name,i.role,i.version,i.view,i.missing?"缺原图":""].filter(Boolean).join(" · ");
 const setField=(el,v)=>{if(document.activeElement!==el)el.value=v||"";};
 function notify(){
  if(disposed)return;clearTimeout(timer);timer=setTimeout(()=>{timer=null;if(typeof options.onChange==="function")try{options.onChange(clone(state));}catch(e){console.error("WorkbenchCompare.onChange",e);}},45);
 }
 function loadImage(record){
  if(typeof record.src!=="string"||!allowed.test(record.src))return;
  const old=cached.get(record.id);if(old&&old.src===record.src)return old;
  const img=new Image();const r={img,src:record.src,ok:false,error:false};cached.set(record.id,r);
  img.onload=()=>{if(disposed||cached.get(record.id)!==r)return;const same=imageBy(record.id);if(!same||same.src!==record.src)return;r.ok=true;same.width=img.naturalWidth;same.height=img.naturalHeight;same.missing=false;drawSoon();renderUI();};
  img.onerror=()=>{if(disposed||cached.get(record.id)!==r)return;r.error=true;status("某张图片解码失败。请导入有效的本地栅格图片。");drawSoon();};
  img.src=record.src;return r;
 }
 function fit(canvas,side,record){
  if(!record)return null;const q=cached.get(record.id);
  if(!q||!q.ok)return null;
  const w=canvas.clientWidth,h=canvas.clientHeight,W=q.img.naturalWidth,H=q.img.naturalHeight;
  if(!w||!h||!W||!H)return null;const t=transform(side),base=Math.min(w/W,h/H),s=base*t.zoom;
  return {s,base,x:w/2-W*s/2+t.panX*s,y:h/2-H*s/2+t.panY*s,w:W,h:H,img:q.img};
 }
 function coords(canvas,ev){const r=canvas.getBoundingClientRect();return {x:ev.clientX-r.left,y:ev.clientY-r.top};}
 function screenToImage(canvas,side,pt){
  const f=fit(canvas,side,current(side));if(!f)return null;
  const x=(pt.x-f.x)/f.s,y=(pt.y-f.y)/f.s;if(!Number.isFinite(x)||!Number.isFinite(y)||x<0||y<0||x>f.w||y>f.h)return null;
  return {x,y};
 }
 function canvasSize(canvas){
  const ratio=Math.min(global.devicePixelRatio||1,2.5),w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return null;let cw=Math.round(w*ratio),ch=Math.round(h*ratio);
  if(canvas.width!==cw)canvas.width=cw;if(canvas.height!==ch)canvas.height=ch;
  return {w,h,ratio};
 }
 const tint={left:"#6fb1ff",right:"#d1d7e0"};
 const format=(x,n=2)=>Number.isFinite(x)?x.toFixed(n).replace(/(?:\.0+|(\.\d+?)0+)$/,"$1"):"—";
 function imagePointsValid(imageId,points){
  const r=cached.get(imageId);return !!(r&&r.ok&&points.every(p=>finitePoint(p)&&p.x>=0&&p.y>=0&&p.x<=r.img.naturalWidth&&p.y<=r.img.naturalHeight));
 }
 function validCalibration(imageId){
  const c=state.calibrations[imageId];return c&&c.pixels>0&&c.units>0&&imagePointsValid(imageId,c.points)?c:null;
 }
 function valueText(a){
  if(a.kind==="unknown")return "未知 / 遮挡";
  const r=cached.get(a.imageId);if(!r||!r.ok)return "原图待核实";
  if(!imagePointsValid(a.imageId,a.points))return "标注超出原图范围";
  if(a.kind==="guide")return "辅助线";
  const px=length(...a.points),c=validCalibration(a.imageId);
  return format(px)+" px"+(c?" · "+format(px*c.units/c.pixels,3)+" "+c.unit:" · 未标尺");
 }
 function drawText(c,x,y,text,color){
  c.font="12px system-ui, sans-serif";let w=c.measureText(text).width+10;
  const left=x+6,base=y-7;c.fillStyle="rgba(10,18,26,.86)";c.fillRect(left,base-13,w,19);c.fillStyle=color;c.fillText(text,left+5,base);
 }
 function drawAnno(c,a,f,side){
  const v=a.points.map(p=>({x:f.x+p.x*f.s,y:f.y+p.y*f.s}));c.save();c.strokeStyle=a.kind==="unknown"?"#e1e8f3":tint[side];c.fillStyle=c.strokeStyle;c.lineWidth=1.6;
  c.setLineDash(a.kind==="guide"?[5,5]:a.kind==="unknown"?[2,3]:[]);
  if(v.length===2){c.beginPath();c.moveTo(v[0].x,v[0].y);c.lineTo(v[1].x,v[1].y);c.stroke();}
  for(const p of v){c.beginPath();c.arc(p.x,p.y,a.kind==="unknown"?6:3.5,0,Math.PI*2);c.stroke();if(a.kind!=="unknown")c.fill();}
  const p=v.length===2?{x:(v[0].x+v[1].x)/2,y:(v[0].y+v[1].y)/2}:v[0];
  drawText(c,p.x,p.y,(a.note?a.note+" · ":"")+valueText(a),c.strokeStyle);c.restore();
 }
 function drawLayer(canvas,c,side,alpha=1,clip=null,withImage=true,withMarks=true){
  const record=current(side),f=fit(canvas,side,record);if(!f)return false;
  c.save();if(clip){c.beginPath();c.rect(clip.x,0,clip.w,canvas.clientHeight);c.clip();}
  if(withImage){c.globalAlpha=alpha;c.drawImage(f.img,f.x,f.y,f.w*f.s,f.h*f.s);c.globalAlpha=1;}
  if(!withMarks){c.restore();return true;}
  // overlays use each image's OWN pixel coords and view transform; source pixels never resampled for measurement
  for(const a of state.annotations)if(a.imageId===record.id&&imagePointsValid(a.imageId,a.points))drawAnno(c,a,f,side);
  const cal=validCalibration(record.id);
  if(cal){c.strokeStyle="#e5c07a";c.setLineDash([6,3]);c.lineWidth=2;const [a,b]=cal.points.map(p=>({x:f.x+p.x*f.s,y:f.y+p.y*f.s}));c.beginPath();c.moveTo(a.x,a.y);c.lineTo(b.x,b.y);c.stroke();c.setLineDash([]);drawText(c,(a.x+b.x)/2,(a.y+b.y)/2,format(cal.units,3)+" "+cal.unit+" 标尺","#e5c07a");}
  if(pending&&pending.side===side&&pending.imageId===record.id){const p=pending.points[0],x=f.x+p.x*f.s,y=f.y+p.y*f.s;c.strokeStyle="#fff";c.lineWidth=2;c.beginPath();c.arc(x,y,6,0,Math.PI*2);c.stroke();}
  c.restore();return true;
 }
 function drawCanvas(side){
  const canvas=canv[side],c=ctx[side],size=canvasSize(canvas);if(!size)return;
  const {w,h,ratio}=size;c.setTransform(ratio,0,0,ratio,0,0);c.clearRect(0,0,w,h);
  c.fillStyle="#1b1b1b";c.fillRect(0,0,w,h);c.strokeStyle="rgba(174,174,174,.09)";c.lineWidth=1;
  for(let x=0;x<w;x+=25){c.beginPath();c.moveTo(x,0);c.lineTo(x,h);c.stroke();}for(let y=0;y<h;y+=25){c.beginPath();c.moveTo(0,y);c.lineTo(w,y);c.stroke();}
  let has=false;
  if(state.settings.mode==="side"){has=drawLayer(canvas,c,side);}
  else if(side==="left"){
   if(state.settings.mode==="overlay"){has=drawLayer(canvas,c,"left",1,null,true,false)||has;has=drawLayer(canvas,c,"right",state.settings.opacity,null,true,false)||has;drawLayer(canvas,c,"left",1,null,false,true);drawLayer(canvas,c,"right",1,null,false,true);}
   else{const x=w*state.settings.wipe;has=drawLayer(canvas,c,"left",1,{x:0,w:x})||has;has=drawLayer(canvas,c,"right",1,{x,w:w-x})||has;c.strokeStyle="#e1e9f5";c.setLineDash([5,4]);c.beginPath();c.moveTo(x,0);c.lineTo(x,h);c.stroke();c.setLineDash([]);c.fillStyle="#fff";c.fillRect(x-3,h*.5-15,6,30);}
  }
  if(!has){c.fillStyle="#b5b5b5";c.font="14px system-ui, sans-serif";c.textAlign="center";const missing=state.settings.mode==="side"?current(side)?.missing:SIDE.some(k=>current(k)?.missing);c.fillText(missing?"原图待重新关联（标注已保留）":"拖入或选择本地图片",w/2,h/2);c.textAlign="start";}
 }
 function drawSoon(){if(disposed||raf!==null)return;raf=requestAnimationFrame(()=>{raf=null;drawCanvas("left");if(state.settings.mode==="side")drawCanvas("right");});}
 function selectOptions(el,selected,includeBlank=true){
  el.replaceChildren();if(includeBlank){const o=new Option("— 未选择 —","");el.add(o);}
  for(const img of state.images)el.add(new Option(label(img),img.id));el.value=selected||"";
 }
 function renderUI(){
  if(disposed)return;$("count").textContent=state.images.length+" 张";
  for(const side of SIDE){
   selectOptions($(side),state.selection[side]);const rec=current(side),q=transform(side);
   $("caption-"+side).textContent=(side==="left"?"A":"B")+(rec?" · "+label(rec):" · 未选择");
   $("scale-"+side).textContent=rec?format(q.zoom*100,0)+"% · "+rec.width+"×"+rec.height+" px":"";
   canv[side].parentElement.classList.toggle("wbc-current",state.settings.active===side);
  }
  if(state.settings.mode!=="side"){const a=current("left"),b=current("right");$("caption-left").textContent="A · "+(a?label(a):"未选择")+"  |  B · "+(b?label(b):"未选择");$("scale-left").textContent="A "+format(transform("left").zoom*100,0)+"% · B "+format(transform("right").zoom*100,0)+"%";}
  $("mode").value=state.settings.mode;$("active").value=state.settings.active;
  $("opacity-control").hidden=state.settings.mode!=="overlay";$("wipe-control").hidden=state.settings.mode!=="wipe";
  $("opacity").value=Math.round(state.settings.opacity*100);$("opacity-text").textContent=$("opacity").value+"%";
  $("wipe").value=Math.round(state.settings.wipe*100);$("wipe-text").textContent=$("wipe").value+"%";
  $("panels").classList.toggle("wbc-single",state.settings.mode!=="side");canv.right.parentElement.hidden=state.settings.mode!=="side";
  if(!imageBy(editing))editing=state.selection[state.settings.active]||(state.images[0]||{}).id||null;
  $("editor").hidden=!editing;selectOptions($("editing"),editing,false);const r=imageBy(editing);
  for(const k of ["name","role","version","view"])setField($(k),r&&r[k]);$("relink-control").hidden=!(r&&r.missing);
  const thumbs=$("thumbs");thumbs.replaceChildren();
  if(!state.images.length){const empty=document.createElement("span");empty.className="wbc-empty";empty.textContent="在此拖入任意视角或测绘图，支持多张本地图片。";thumbs.append(empty);}
  for(const img of state.images){const b=document.createElement("button");b.type="button";b.className="wbc-thumb";b.classList.toggle("wbc-selected",img.id===editing);b.title=label(img)+" / 设置为当前活动图";const p=document.createElement(img.missing?"span":"img");if(img.missing){p.className="wbc-missing-image";p.textContent="缺原图";}else{p.src=img.src;p.alt=img.name;p.loading="lazy";}const t=document.createElement("span");t.textContent=label(img);b.append(p,t);b.addEventListener("click",()=>{editing=img.id;setSelection(state.settings.active,img.id);});thumbs.append(b);}
  const cur=current(state.settings.active),cal=cur&&validCalibration(cur.id);$("calib").textContent=cal?format(cal.pixels)+" px = "+format(cal.units,3)+" "+cal.unit:cur&&state.calibrations[cur.id]?"标尺待核实或超出原图，暂不换算":"未定义，距离仅显示像素";
  const annotations=$("annotations");annotations.replaceChildren();
  for(const a of state.annotations){const im=imageBy(a.imageId);if(!im)continue;const line=document.createElement("div");line.className="wbc-annotation";const text=document.createElement("span");text.textContent=im.name+" · "+valueText(a);const inp=document.createElement("input");inp.type="text";inp.placeholder="标注文字";inp.value=a.note;inp.setAttribute("aria-label","标注文字");inp.addEventListener("change",()=>{a.note=inp.value;drawSoon();notify();});const b=document.createElement("button");b.type="button";b.textContent="删除";b.addEventListener("click",()=>{state.annotations=state.annotations.filter(x=>x.id!==a.id);renderUI();drawSoon();notify();});line.append(text,inp,b);annotations.append(line);}
  if(!state.annotations.length){const e=document.createElement("span");e.className="wbc-empty";e.textContent="暂无标注。选择距离、辅助线或未知位置工具。";annotations.append(e);}
 }
 function setSelection(side,imageId){
  const next=imageBy(imageId)?imageId:null;if(state.selection[side]!==next){state.selection[side]=next;state.settings.transforms[side]={zoom:1,panX:0,panY:0};pending=null;}
  if(next){editing=next;loadImage(imageBy(next));}renderUI();drawSoon();notify();
 }
 function setActive(side){if(!SIDE.includes(side))return;state.settings.active=side;pending=null;renderUI();drawSoon();notify();}
 function viewSide(physical){return state.settings.mode==="side"?physical:state.settings.active;}
 function setTool(v){tool=v;pending=null;$("known-control").hidden=v!=="calibrate";$("unit-control").hidden=v!=="calibrate";status(v==="pan"?"滚轮缩放当前图，拖动平移；A/B 独立。":v==="unknown"?"点击活动图中未知或遮挡处，记录未知，不生成测量数值。":v==="calibrate"?"输入已知距离和单位，再在同一幅图点击标尺两端。":"在活动图中依次点击两点，坐标以原图像素为准。");drawSoon();}
 function startAnnotation(canvas,side,pt){
  const record=current(side);if(!record){status("请先选择活动图片。");return;}
  if(state.settings.mode==="wipe"){const cut=canvas.clientWidth*state.settings.wipe;if((side==="left"&&pt.x>cut)||(side==="right"&&pt.x<cut)){status("请移动擦拭滑块，先显示活动图片的标注位置。");return;}}
  const q=screenToImage(canvas,side,pt);if(!q){status("请在活动图片有效区域内点击。");return;}
  if(tool==="unknown"){state.annotations.push({id:id(),imageId:record.id,kind:"unknown",points:[q],note:$("note").value.trim(),status:"unknown"});renderUI();drawSoon();notify();status("未知位置已记录，不生成距离。");return;}
  if(tool==="calibrate"&&(!(Number($("known").value)>0)||!$("unit").value.trim())){status("标尺需要您手工输入正数的已知距离和单位。");return;}
  if(!pending||pending.side!==side||pending.imageId!==record.id||pending.tool!==tool){pending={side,imageId:record.id,tool,points:[q]};drawSoon();status("第一点已记录，请点击第二点。");return;}
  const a=pending.points[0];pending=null;const px=length(a,q);if(!(px>0)){status("两点重合，请重新选择不同端点。");drawSoon();return;}
  if(tool==="calibrate"){state.calibrations[record.id]={points:[a,q],pixels:px,units:Number($("known").value),unit:$("unit").value.trim()};status("已记录手工标尺。");}
  else{state.annotations.push({id:id(),imageId:record.id,kind:tool,points:[a,q],note:$("note").value.trim(),status:"observed"});status(tool==="measure"?"距离已记录："+format(px)+" px":"辅助线已记录。");}
  renderUI();drawSoon();notify();
 }
 for(const physical of SIDE){
  const canvas=canv[physical];
  on(canvas,"pointerdown",ev=>{
   if(ev.button!==0&&ev.pointerType!=="touch")return;ev.preventDefault();
   const side=viewSide(physical),pt=coords(canvas,ev);
   if(state.settings.mode==="side"&&state.settings.active!==side){state.settings.active=side;pending=null;$("active").value=side;renderUI();notify();}
   if(tool!=="pan"){startAnnotation(canvas,side,pt);return;}
   const f=fit(canvas,side,current(side));if(!f)return;
   drag={canvas,side,id:ev.pointerId,x:pt.x,y:pt.y,wipe:state.settings.mode==="wipe"&&Math.abs(pt.x-canvas.clientWidth*state.settings.wipe)<10};
   canvas.setPointerCapture(ev.pointerId);canvas.style.cursor="grabbing";
  });
  on(canvas,"pointermove",ev=>{
   if(!drag||drag.canvas!==canvas||drag.id!==ev.pointerId)return;const pt=coords(canvas,ev);
   if(drag.wipe){state.settings.wipe=clamp(pt.x/canvas.clientWidth,0,1);$("wipe").value=Math.round(state.settings.wipe*100);$("wipe-text").textContent=$("wipe").value+"%";}
   else{const f=fit(canvas,drag.side,current(drag.side));if(f){const q=transform(drag.side);q.panX+=(pt.x-drag.x)/f.s;q.panY+=(pt.y-drag.y)/f.s;}}
   drag.x=pt.x;drag.y=pt.y;drawSoon();
  });
  const end=ev=>{if(drag&&drag.canvas===canvas&&drag.id===ev.pointerId){drag=null;canvas.style.cursor="";notify();}};
  on(canvas,"pointerup",end);on(canvas,"pointercancel",end);on(canvas,"lostpointercapture",end);
  on(canvas,"wheel",ev=>{
   const side=viewSide(physical),record=current(side),f=fit(canvas,side,record);if(!f)return;ev.preventDefault();
   const pt=coords(canvas,ev),q=transform(side),ix=(pt.x-f.x)/f.s,iy=(pt.y-f.y)/f.s;
   q.zoom=clamp(q.zoom*Math.exp(-ev.deltaY*.0015),.15,16);const ns=f.base*q.zoom;
   q.panX=(pt.x-canvas.clientWidth/2)/ns+f.w/2-ix;q.panY=(pt.y-canvas.clientHeight/2)/ns+f.h/2-iy;
   if(state.settings.mode==="side"&&state.settings.active!==side){state.settings.active=side;pending=null;renderUI();}
   if(state.settings.mode!=="side")$("scale-left").textContent="A "+format(transform("left").zoom*100,0)+"% · B "+format(transform("right").zoom*100,0)+"%";else $("scale-"+side).textContent=format(q.zoom*100,0)+"% · "+record.width+"×"+record.height+" px";$("active").value=state.settings.active;drawSoon();notify();
  },{passive:false});
 }
 function setData(data){
  if(disposed)return;const next=normalize(data);state=next;editing=state.selection[state.settings.active];pending=null;drag=null;for(const k of cached.keys())if(!imageBy(k)||imageBy(k).src!==cached.get(k).src)cached.delete(k);for(const im of state.images)loadImage(im);
  renderUI();drawSoon();const skipped=Math.max(0,(Array.isArray(data.images)?data.images.length:0)-state.images.length),missing=state.images.filter(i=>i.missing).length;status("对照数据已恢复，"+state.images.length+" 张图片记录及原像素标注。"+(missing?" "+missing+" 张缺原图，请在编辑图片栏重新关联。":"")+(skipped?" 已跳过 "+skipped+" 个无效/外部图片记录。":""));
 }
 function fileData(file,mime){return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>{const s=String(r.result);resolve(s.replace(/^data:[^;]*;base64,/, "data:"+mime+";base64,"));};r.onerror=()=>reject(r.error||new Error("无法读取图片"));r.readAsDataURL(file);});}
 async function readRaster(f){
  if(!(f instanceof Blob))throw new Error("需要本地图片文件");
  const nm=str(f.name),ext=nm.split(".").pop().toLowerCase(),mime=MIME[ext]||f.type;
  if(!Object.values(MIME).includes(mime)||f.size>40*1024*1024)throw new Error("仅支持不超过40MB的本地栅格图片");
  const src=await fileData(f,mime);if(!allowed.test(src))throw new Error("不是有效本地图片");
  const probe=new Image();const dims=await new Promise((resolve,reject)=>{probe.onload=()=>resolve([probe.naturalWidth,probe.naturalHeight]);probe.onerror=()=>reject(new Error("图片解码失败"));probe.src=src;});
  return {src,width:dims[0],height:dims[1],filename:nm};
 }
 async function setImages(files){
  if(disposed)return [];const input=Array.from(files||[]),added=[];let skipped=0;
  for(const f of input){
   try{const raster=await readRaster(f);if(disposed)return added;
    const im={id:id(),name:raster.filename||"本地图片",role:"",version:"",view:"任意板",missing:false,...raster};state.images.push(im);loadImage(im);added.push(im.id);
    if(!state.selection.left)state.selection.left=im.id;else if(!state.selection.right)state.selection.right=im.id;
   }catch(e){skipped++;}
  }
  if(added.length){editing=added[0];renderUI();drawSoon();notify();}
  status("本地导入 "+added.length+" 张"+(skipped?"；跳过 "+skipped+" 个不支持、过大或损坏文件":"")+"。");return added;
 }
 on($("files"),"change",ev=>{setImages(ev.target.files);ev.target.value="";});
 on($("relink"),"change",async ev=>{
  const f=ev.target.files[0],im=imageBy(editing);ev.target.value="";if(!f||!im||!im.missing)return;
  try{const raster=await readRaster(f);if(disposed||imageBy(im.id)!==im)return;
   const annotated=state.annotations.some(a=>a.imageId===im.id)||Boolean(state.calibrations[im.id]);
   if((im.width>0&&im.width!==raster.width)||(im.height>0&&im.height!==raster.height)||(annotated&&(!im.width||!im.height))){status("不能确认与原图像素一致，请重新选择原图，或导入为新图；旧标注未改变。");return;}
   Object.assign(im,raster,{missing:false});loadImage(im);renderUI();drawSoon();notify();status("已关联所选原图，保留原图片ID与像素标注。请核对内容确为同一原图。");
  }catch(e){status("重新关联失败："+e.message);}
 });
 on($("import"),"change",async ev=>{const f=ev.target.files[0];if(f)try{if(f.size>250*1024*1024)throw new Error("JSON文件过大");const data=JSON.parse(await f.text());if(!disposed){setData(data);notify();}}catch(e){status("JSON 恢复失败："+e.message);}ev.target.value="";});
 on($("export"),"click",()=>{const blob=new Blob([JSON.stringify(state,null,2)],{type:"application/json"}),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="workbench-compare.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),500);status("对照数据导出（包含导入的本地图片）。");});
 on($("swap"),"click",()=>{[state.selection.left,state.selection.right]=[state.selection.right,state.selection.left];[state.settings.transforms.left,state.settings.transforms.right]=[state.settings.transforms.right,state.settings.transforms.left];pending=null;renderUI();drawSoon();notify();});
 on($("left"),"change",ev=>setSelection("left",ev.target.value));on($("right"),"change",ev=>setSelection("right",ev.target.value));
 on($("mode"),"change",ev=>{state.settings.mode=ev.target.value;pending=null;renderUI();drawSoon();notify();});
 on($("active"),"change",ev=>setActive(ev.target.value));on($("tool"),"change",ev=>setTool(ev.target.value));
 for(const k of ["opacity","wipe"])on($(k),"input",ev=>{state.settings[k]=num(ev.target.value)/100;$(k+"-text").textContent=ev.target.value+"%";drawSoon();notify();});
 on($("reset"),"click",()=>{state.settings.transforms[state.settings.active]={zoom:1,panX:0,panY:0};renderUI();drawSoon();notify();});
 on($("cancel"),"click",()=>{pending=null;drawSoon();status("已取消待定点。");});
 on(root,"keydown",ev=>{if(ev.key==="Escape"){pending=null;drawSoon();}});
 on($("editing"),"change",ev=>{editing=ev.target.value;renderUI();});
 for(const k of ["name","role","version","view"]){
  on($(k),"input",ev=>{const im=imageBy(editing);if(!im)return;im[k]=ev.target.value;notify();});
  on($(k),"change",ev=>{const im=imageBy(editing);if(!im)return;im[k]=ev.target.value;renderUI();notify();});
 }
 on($("remove"),"click",()=>{const im=imageBy(editing);if(!im)return;if(state.annotations.some(a=>a.imageId===im.id)&&!global.confirm("移除该图片及它的本地标注？"))return;
  state.images=state.images.filter(i=>i.id!==im.id);state.annotations=state.annotations.filter(a=>a.imageId!==im.id);delete state.calibrations[im.id];cached.delete(im.id);for(const side of SIDE)if(state.selection[side]===im.id){state.selection[side]=null;state.settings.transforms[side]={zoom:1,panX:0,panY:0};}pending=null;editing=null;renderUI();drawSoon();notify();});
 on($("clear-calib"),"click",()=>{const im=current(state.settings.active);if(im){delete state.calibrations[im.id];pending=null;renderUI();drawSoon();notify();}});
 on(root,"dragenter",ev=>{if(Array.from(ev.dataTransfer?.types||[]).includes("Files")){ev.preventDefault();dropDepth++;root.classList.add("wbc-drop");}});
 on(root,"dragover",ev=>{if(Array.from(ev.dataTransfer?.types||[]).includes("Files"))ev.preventDefault();});
 on(root,"dragleave",()=>{dropDepth=Math.max(0,dropDepth-1);if(!dropDepth)root.classList.remove("wbc-drop");});
 on(root,"drop",ev=>{if(ev.dataTransfer?.files?.length){ev.preventDefault();dropDepth=0;root.classList.remove("wbc-drop");setImages(ev.dataTransfer.files);}});
 let observer=null;if(global.ResizeObserver){observer=new ResizeObserver(drawSoon);observer.observe(root);observer.observe(canv.left);observer.observe(canv.right);}else on(global,"resize",drawSoon);
 renderUI();drawSoon();
 if(typeof options.getState==="function")try{const d=options.getState();if(d&&d.schema===SCHEMA)setData(d);else if(d&&d.compare&&d.compare.schema===SCHEMA)setData(d.compare);}catch(e){status("初始对照数据不可用："+e.message);}
 return {setImages,setData,getData:()=>clone(state),dispose(){if(disposed)return;disposed=true;clearTimeout(timer);if(raf!==null)cancelAnimationFrame(raf);observer?.disconnect();listeners.forEach(f=>f());cached.clear();root.remove();}};
}
global.WorkbenchCompare={create};
})(window);
