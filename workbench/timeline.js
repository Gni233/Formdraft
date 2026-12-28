/* WorkbenchTimeline: offline, editable manifest-driven project version / evidence panel.
 * No automatic artistic acceptance; all mutations are explicit user actions.
 * Public: window.WorkbenchTimeline.create(container,{onChange,onSelectVersion}).
 */
(function(root){
  'use strict';
  const STATES=[
    {id:'in_progress',label:'进行中'},
    {id:'pending_review',label:'待验'},
    {id:'accepted',label:'通过'},
    {id:'rejected',label:'拒绝'},
    {id:'unknown',label:'未知'}
  ];
  const aliases={
    'in_progress':'in_progress','in-progress':'in_progress','working':'in_progress','running':'in_progress','进行':'in_progress','进行中':'in_progress',
    'pending_review':'pending_review','pending-review':'pending_review','pending':'pending_review','review':'pending_review','hold':'pending_review','待验':'pending_review','待验收':'pending_review',
    'accepted':'accepted','pass':'accepted','passed':'accepted','approved':'accepted','通过':'accepted',
    'rejected':'rejected','reject':'rejected','failed':'rejected','fail':'rejected','拒绝':'rejected','失败':'rejected',
    'unknown':'unknown','未知':'unknown','':'unknown'
  };
  const clone=o=>JSON.parse(JSON.stringify(o));
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o||{},k);
  const object=o=>o!==null&&typeof o==='object'&&!Array.isArray(o);
  const list=o=>Array.isArray(o)?o:[];
  const txt=(v,f='未记录')=>v===undefined||v===null||v===''?f:typeof v==='object'?JSON.stringify(v):String(v);
  const statusKey=o=>own(o,'status')?'status':own(o,'state')?'state':'status';
  const rawStatus=o=>object(o)?o[statusKey(o)]:undefined;
  const known=s=>aliases[String(s??'').toLowerCase()]||null;
  const label=s=>String(s??'').toLowerCase()==='draft'?'草稿（未验）':STATES.find(x=>x.id===known(s))?.label||('未识别：'+String(s));
  const projectOf=d=>object(d.project)&&!own(d,'versions')?d.project:d;
  const el=(tag,cls,content)=>{
    const n=document.createElement(tag);if(cls)n.className=cls;if(content!==undefined)n.textContent=content;return n;
  };
  function btn(text,fn,cls='wbt-btn'){
    const b=el('button',cls,text);b.type='button';b.addEventListener('click',fn);return b;
  }
  function append(p,...c){for(const n of c)if(n)p.append(n);return p}
  function inputLabel(parent,title,input){const lab=el('label','wbt-field');append(lab,el('span','wbt-label',title),input);parent.append(lab);return input}
  function idValue(v){return object(v)?v.id??v.assetId??v.versionId:typeof v==='string'?v:undefined}
  function title(v){return txt(v?.label??v?.title??v?.name??v?.id)}
  function displayRef(v){
    if(v===undefined||v===null||v==='')return '未提供';
    if(typeof v==='string'&&v.startsWith('data:'))return '内嵌数据（'+v.slice(5,v.indexOf(';')>5?v.indexOf(';'):Math.min(v.length,60))+'）';
    return txt(v);
  }
  function referenceOf(x){return x?.sourceLocation??x?.sourceRef??x?.source??x?.location??x?.path??x?.src??x?.url??x?.uri??x?.ref}
  function numeric(v){return typeof v==='number'&&Number.isFinite(v)}
  function fvalue(v){return numeric(v)?String(v):txt(v,'未记录')}
  function elapsed(start,end){
    if(!start||!end)return null;const a=Date.parse(start),b=Date.parse(end);
    if(!Number.isFinite(a)||!Number.isFinite(b)||b<a)return null;
    const sec=(b-a)/1000;if(sec<60)return sec.toFixed(sec%1===0?0:1)+' 秒';const min=Math.floor(sec/60),s=Math.round(sec%60);
    return min<60?min+' 分 '+s+' 秒':Math.floor(min/60)+' 小时 '+(min%60)+' 分';
  }
  function validate(data){
    if(!object(data))throw new Error('清单必须是 JSON 对象。');
    const p=projectOf(data);if(!object(p))throw new Error('缺少项目对象。');
    if(own(p,'versions')&&!Array.isArray(p.versions))throw new Error('versions 必须为数组。');
    if(own(p,'assets')&&!Array.isArray(p.assets))throw new Error('assets 必须为数组。');
    const ids=new Set();
    for(const v of list(p.versions)){
      if(!object(v)||typeof v.id!=='string'||!v.id.trim())throw new Error('每个版本须有非空字符串 id。');
      if(ids.has(v.id))throw new Error('版本 id 重复：'+v.id);ids.add(v.id);
      for(const k of ['stages','metrics','feedback','assets'])if(own(v,k)&&!Array.isArray(v[k]))throw new Error('版本 '+v.id+' 的 '+k+' 必须为数组。');
    }
    if(own(p,'currentVersionId')&&p.currentVersionId!==null&&(typeof p.currentVersionId!=='string'||!ids.has(p.currentVersionId)))throw new Error('currentVersionId 未指向真实版本。');
    const aids=new Set();
    for(const a of list(p.assets)){
      if(!object(a)||typeof a.id!=='string'||!a.id.trim())throw new Error('每项资产须有非空字符串 id。');
      if(aids.has(a.id))throw new Error('资产 id 重复：'+a.id);aids.add(a.id);
    }
    return clone(data);
  }
  function create(container,options={}){
    const host=typeof container==='string'?document.querySelector(container):container;
    if(!host||typeof host.append!=='function')throw new TypeError('WorkbenchTimeline: container required');
    const section=el('section','wbt-root');section.setAttribute('aria-label','版本与任务成果');host.append(section);
    const header=el('div','wbt-header'),headerInfo=el('div','wbt-header-info');
    append(headerInfo,el('div','wbt-kicker','迭代记录 / 证据 / 反馈'),el('h2','wbt-title','版本与任务成果'));
    const subtitle=el('p','wbt-subtitle');headerInfo.append(subtitle);header.append(headerInfo);
    const file=el('input','wbt-file');file.type='file';file.accept='.json,application/json';file.hidden=true;file.setAttribute('aria-label','导入项目 JSON');
    const bar=el('div','wbt-actions');
    const importButton=btn('导入 JSON',()=>file.click());
    const exportButton=btn('导出 JSON',exportData);
    append(bar,importButton,exportButton,file);header.append(bar);
    const notice=el('div','wbt-notice');notice.setAttribute('role','status');notice.setAttribute('aria-live','polite');
    const filters=el('div','wbt-filters'),search=el('input','wbt-input');search.type='search';search.placeholder='搜索版本、任务、指标、证据、反馈';search.setAttribute('aria-label','搜索记录');
    const sf=el('select','wbt-select');sf.setAttribute('aria-label','状态过滤');const all=el('option','', '全部状态');all.value='all';sf.append(all);
    for(const s of STATES){const o=el('option','',s.label);o.value=s.id;sf.append(o)}
    append(filters,search,sf);const count=el('span','wbt-count');filters.append(count);
    const layout=el('div','wbt-layout'),left=el('aside','wbt-side'),right=el('div','wbt-detail');
    left.setAttribute('aria-label','版本列表');right.setAttribute('aria-label','版本与对照详情');append(layout,left,right);
    append(section,header,notice,filters,layout);
    let data={format:'workbench/v1',versions:[],assets:[]},selected=null,disposed=false,query='',filter='all',noticeText='';
    const project=()=>projectOf(data);
    const versions=()=>list(project().versions);
    const assets=()=>list(project().assets);
    const currId=()=>typeof project().currentVersionId==='string'?project().currentVersionId:null;
    const byId=id=>versions().find(v=>v.id===id);
    const setNotice=(msg,kind='info')=>{noticeText=msg;notice.textContent=msg;notice.hidden=!msg;notice.dataset.kind=kind};
    setNotice('');
    search.addEventListener('input',()=>{query=search.value.trim().toLocaleLowerCase();renderList()});
    sf.addEventListener('change',()=>{filter=sf.value;renderList()});
    file.addEventListener('change',async()=>{
      const chosen=file.files?.[0];file.value='';
      if(!chosen||disposed)return;
      try{
        const d=validate(root.WorkbenchProject?.loadProject?await root.WorkbenchProject.loadProject(chosen):JSON.parse((await chosen.text()).replace(/^\uFEFF/,'')));
        if(disposed)return;
        data=d;selected=typeof project().selectedVersionId==='string'&&byId(project().selectedVersionId)?project().selectedVersionId:pickSelection(selected);render();
        setNotice('已导入 '+chosen.name+'；保留其已有状态，不作自动验收。');
        changed('import');
      }catch(e){setNotice('导入失败：'+e.message,'error')}
    });
    function pickSelection(old){
      if(old&&byId(old))return old;
      const id=currId();if(id&&byId(id))return id;
      // List order is not a claim that the first item is current.
      return versions()[0]?.id??null;
    }
    function changed(reason){
      if(disposed)return;
      if(typeof options.onChange==='function'){if(reason)options.onChange(clone(data),{reason});else options.onChange(clone(data));}
    }
    function select(id){
      if(disposed||!byId(id))return;
      selected=id;renderList();renderDetail();
      if(typeof options.onSelectVersion==='function')options.onSelectVersion(id);
    }
    function updateVersion(id,fn,detail=true){
      const v=byId(id);if(!v)return false;
      fn(v);
      renderList();if(detail)renderDetail();
      changed();return true;
    }
    function exportData(){
      if(disposed)return;
      if(root.WorkbenchProject?.saveProject){
        const r=root.WorkbenchProject.saveProject(clone(data),undefined,{download:true});
        if(!r?.ok){setNotice('导出失败：'+txt(r?.error),'error');return}
        const n=list(r.warnings).length;
        setNotice('已按项目层导出可移植 JSON。'+(n?' '+n+' 项文件关联／内容提示，请查看导出清单。':''));
        return;
      }
      const blob=new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'});
      const url=URL.createObjectURL(blob),link=el('a');
      const safe=String(project().title??project().character??'workbench').replace(/[^\p{L}\p{N}._-]+/gu,'-').slice(0,64)||'workbench';
      link.href=url;link.download=safe+'-manifest.json';section.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
      setNotice('已导出当前完整项目清单（含未知扩展字段）。');
    }
    function statusSelect(value,onChange,aria){
      const n=el('select','wbt-select wbt-status');n.setAttribute('aria-label',aria);n.dataset.state=known(value)||'unknown';
      const state=known(value)||'unknown';
      for(const s of STATES){const o=el('option','',s.label);o.value=s.id;n.append(o)}
      if(value!==undefined&&value!==null&&!known(value)){
        const o=el('option','',label(value));o.value='__raw';o.disabled=true;n.append(o);n.value='__raw';
      }else n.value=state;
      n.addEventListener('change',()=>{
        if(!STATES.some(s=>s.id===n.value))return;
        // Only a deliberate user action reaches this code.
        onChange(n.value);
      });
      return n;
    }
    function badge(state){
      const x=el('span','wbt-badge',label(state));x.dataset.state=known(state)||'unknown';return x;
    }
    function match(v){
      if(filter!=='all'&&(known(rawStatus(v))||'unknown')!==filter)return false;
      if(!query)return true;
      const fields=[v.id,v.label,v.title,v.name,v.summary,v.beforeNote,v.afterNote,v.notes,v.createdAt,v.previousVersionId,v.stages,v.metrics,v.feedback];
      for(const a of versionAssets(v))fields.push(a.ref,a.asset?.id,a.asset?.name,a.asset?.type,displayRef(referenceOf(a.asset)));
      return fields.some(f=>txt(f,'').toLocaleLowerCase().includes(query));
    }
    function renderList(){
      left.replaceChildren();
      const h=el('div','wbt-list-header');append(h,el('h3','wbt-h3','迭代版本'),el('span','wbt-meta','当前：'+(currId()&&byId(currId())?title(byId(currId())):'未指定')));
      left.append(h);const show=versions().filter(match);
      count.textContent=show.length+' / '+versions().length+' 项';
      if(!versions().length){left.append(el('p','wbt-empty','暂无真实版本记录。导入清单，或在项目清单中添加迭代。'));return}
      if(!show.length){left.append(el('p','wbt-empty','没有匹配的版本；其他记录仍保留。'));return}
      const ul=el('div','wbt-version-list');
      for(const v of show){
        const b=el('button','wbt-version');b.type='button';b.dataset.versionId=v.id;b.setAttribute('aria-pressed',String(v.id===selected));
        const t=el('div','wbt-version-top');append(t,el('strong','wbt-version-title',title(v)),badge(rawStatus(v)));
        const foot=el('div','wbt-version-foot');append(foot,el('span','',v.id),el('span','',txt(v.createdAt??v.time)));
        append(b,t,foot);
        if(v.id===currId())b.append(el('span','wbt-current-tag','当前版本'));
        if(v.summary)b.append(el('p','wbt-version-summary',txt(v.summary)));
        b.addEventListener('click',()=>select(v.id));ul.append(b);
      }
      left.append(ul);
    }
    function sectionBlock(t,meta){
      const x=el('section','wbt-card'),hdr=el('div','wbt-card-head');append(hdr,el('h3','wbt-h3',t),meta?el('span','wbt-meta',meta):null);x.append(hdr);return x;
    }
    function field(p,t,v,cls='wbt-info-value'){
      const row=el('div','wbt-info-row');append(row,el('dt','wbt-info-key',t),el('dd',cls,txt(v)));p.append(row);
    }
    function noteValue(v,kind){
      if(object(v.notes)&&own(v.notes,kind))return v.notes[kind];
      return v[kind+'Note']??v[kind+'Notes']??v[kind];
    }
    function writeNote(v,kind,text){
      if(object(v.notes)){v.notes[kind]=text;return}
      const target=[kind+'Note',kind+'Notes',kind].find(k=>own(v,k))||kind+'Note';
      v[target]=text;
    }
    function renderNotes(v){
      const box=sectionBlock('版本前后记录','手工编辑，保存后更新清单');
      const grid=el('div','wbt-note-grid'),before=el('textarea','wbt-textarea'),after=el('textarea','wbt-textarea');
      before.rows=3;after.rows=3;before.value=txt(noteValue(v,'before'),'');after.value=txt(noteValue(v,'after'),'');
      inputLabel(grid,'版本前：改动前状态 / 原因',before);inputLabel(grid,'版本后：实际结果 / 剩余问题',after);
      box.append(grid);const footer=el('div','wbt-inline');footer.append(btn('保存备注',()=>{
        updateVersion(v.id,w=>{writeNote(w,'before',before.value);writeNote(w,'after',after.value)});
        setNotice('已保存版本 '+v.id+' 的人工备注。');
      }));box.append(footer);return box;
    }
    function versionAssets(v){
      const allA=assets(),by=new Map(allA.map(a=>[a.id,a]));
      const refs=list(v.assets??v.artifacts).map((ref,index)=>{
        const id=typeof ref==='string'?ref:ref?.assetId??ref?.id;
        const linked=id?by.get(id):undefined;
        return {ref,index,id,asset:linked?(object(ref)?{...linked,...ref}:linked):object(ref)?ref:null,global:linked||null,ownedField:Array.isArray(v.assets)?'assets':'artifacts'};
      });
      // If the manifest only declares versionId on assets, show those real references without inventing a version.association.
      const seen=new Set(refs.map(a=>a.id).filter(Boolean));
      for(const a of allA)if(a.versionId===v.id&&!seen.has(a.id)){refs.push({ref:a.id,index:-1,id:a.id,asset:a,global:a,ownedField:'assets'});seen.add(a.id)}
      return refs;
    }
    function copyText(text){
      if(navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text);
      const t=el('textarea');t.value=text;t.style.position='absolute';t.style.left='-9999px';section.append(t);t.select();
      const ok=document.execCommand('copy');t.remove();return ok?Promise.resolve():Promise.reject(new Error('浏览器不允许复制'));
    }
    function artifactList(v){
      const rs=versionAssets(v),c=sectionBlock('产物与真实引用',rs.length+' 条记录；不自动判断文件存在');
      if(!rs.length){c.append(el('p','wbt-empty','暂无该版本的产物引用。'));return c}
      const ls=el('div','wbt-asset-list');
      for(const item of rs){
        const a=item.asset,row=el('div','wbt-asset');const info=el('div','wbt-asset-info');
        append(info,el('strong','wbt-asset-name',a?txt(a.name??a.label??a.id??item.id):txt(item.id,'未识别资产引用')),el('div','wbt-meta','ID：'+txt(item.id)+'  · '+txt(a?.type??a?.mime,'类型未记录')));
        const ref=referenceOf(a),p=el('div','wbt-ref',a?displayRef(ref):'未在项目 assets 中找到；不视为产物已存在');
        p.title=typeof ref==='string'&&!ref.startsWith('data:')?ref:'';
        info.append(p);
        if(item.index===-1)info.append(el('div','wbt-meta','资产声明 versionId，但未列入该版本的 assets 引用；不自动绑定。'));
        if(a?.missing===true)info.append(el('span','wbt-missing','清单标记：缺失'+(a.missingReason?' · '+txt(a.missingReason):'')));
        else if(!a)info.append(el('span','wbt-missing','未解析引用'));
        if(a?.sha256||a?.sha)info.append(el('div','wbt-meta wbt-ref','SHA：'+txt(a.sha256??a.sha)));
        row.append(info);const actions=el('div','wbt-asset-actions');
        const rState=object(item.ref)&&rawStatus(item.ref)!==undefined?rawStatus(item.ref):rawStatus(a);
        actions.append(statusSelect(rState,state=>{
          if(item.index>=0){
            updateVersion(v.id,w=>{
              const l=w[item.ownedField];
              if(!Array.isArray(l)||item.index>=l.length)return;
              const old=l[item.index];
              if(object(old))old[statusKey(old)]=state;
              else l[item.index]={assetId:old,status:state};
            });
          }else if(item.global){
            const target=assets().find(x=>x.id===item.id);if(target){target[statusKey(target)]=state;render();changed()}
          }
          setNotice('已手工修改产物状态；未自动验证文件或美术。');
        },'产物状态 '+txt(item.id)));
        if(typeof ref==='string'&&ref&&!ref.startsWith('data:')){
          actions.append(btn('复制引用',()=>copyText(ref).then(()=>setNotice('已复制产物引用。')).catch(e=>setNotice(e.message,'error'))));
        }
        row.append(actions);ls.append(row);
      }
      c.append(ls);return c;
    }
    function metricSource(m){return m?.sourceLocation??m?.sourceRef??m?.source??m?.location??m?.evidence??m?.reference}
    function metricName(m){return txt(m?.label??m?.name??m?.key??m?.id)}
    function metricIdentity(m){return String(m?.id??m?.key??m?.name??m?.label??'')}
    function metricsTable(ms){
      const ls=list(ms);if(!ls.length)return el('p','wbt-empty','暂无实际指标。');
      const wrap=el('div','wbt-table-wrap'),t=el('table','wbt-table'),head=el('thead'),tr=el('tr');
      for(const x of ['指标','数值','单位','测量源 / 位置'])tr.append(el('th','',x));head.append(tr);t.append(head);const body=el('tbody');
      for(const m of ls){
        const r=el('tr');for(const x of [metricName(m),fvalue(m?.value),txt(m?.unit??m?.units),displayRef(metricSource(m))])r.append(el('td','',x));body.append(r)
      }
      t.append(body);wrap.append(t);return wrap;
    }
    function stagesView(v){
      const c=sectionBlock('阶段与任务记录','实际起止时间，不推测工时');
      const ls=list(v.stages??v.tasks);if(!ls.length){c.append(el('p','wbt-empty','暂无阶段记录。'));return c}
      const grid=el('div','wbt-stage-list');
      for(let i=0;i<ls.length;i++){
        const s=ls[i],row=el('article','wbt-stage'),rh=el('div','wbt-row-head');
        append(rh,el('strong','',object(s)?title(s):txt(s)),object(s)?statusSelect(rawStatus(s),state=>{
          updateVersion(v.id,w=>{const a=w[Array.isArray(w.stages)?'stages':'tasks'];if(object(a?.[i]))a[i][statusKey(a[i])]=state});
          setNotice('已更新阶段状态（人工）。');
        },'阶段状态 '+title(s)):null);
        row.append(rh);
        if(object(s)){
          const ss=s.startedAt??s.startAt??s.start,sf=s.endedAt??s.finishedAt??s.endAt??s.end;
          const dl=el('dl','wbt-info');field(dl,'开始',ss);field(dl,'结束',sf);field(dl,'已记录耗时',elapsed(ss,sf)??'未记录');row.append(dl);
          if(s.summary||s.notes)row.append(el('p','wbt-note-text',txt(s.summary??s.notes)));
          if(list(s.metrics).length)row.append(metricsTable(s.metrics));
          if(list(s.assets??s.artifacts).length){
            const ids=list(s.assets??s.artifacts).map(x=>txt(idValue(x)??x)).join('、');
            row.append(el('div','wbt-meta wbt-ref','阶段产物引用：'+ids));
          }
        }
        grid.append(row);
      }
      c.append(grid);return c;
    }
    function feedbackView(v){
      const c=sectionBlock('人工反馈',list(v.feedback).length+' 条');
      const ls=list(v.feedback);
      if(!ls.length)c.append(el('p','wbt-empty','暂无人工反馈。'));
      for(const f of ls){
        const row=el('article','wbt-feedback');
        if(object(f)){
          const m=el('div','wbt-feedback-meta');append(m,el('span','',txt(f.author??f.by,'未署名')),el('span','',txt(f.createdAt??f.time)));
          append(row,m,el('p','wbt-note-text',txt(f.text??f.message??f.note??f.comment)));
          if(f.source||f.sourceLocation)row.append(el('div','wbt-meta wbt-ref','来源：'+displayRef(f.sourceLocation??f.source)));
        }else row.append(el('p','wbt-note-text',txt(f)));
        c.append(row);
      }
      const form=el('form','wbt-feedback-form'),author=el('input','wbt-input'),body=el('textarea','wbt-textarea');
      author.placeholder='署名（可选）';author.setAttribute('aria-label','反馈署名');body.placeholder='记录可复查的人工反馈、疑点或修改建议…';body.rows=3;body.required=true;body.setAttribute('aria-label','人工反馈内容');
      append(form,author,body);
      const submit=el('button','wbt-btn wbt-primary','添加反馈');submit.type='submit';form.append(submit);
      form.addEventListener('submit',e=>{
        e.preventDefault();const message=body.value.trim();if(!message){setNotice('请输入反馈内容。','error');return}
        const id=globalThis.crypto?.randomUUID?.()??('feedback-'+Date.now()+'-'+Math.random().toString(36).slice(2,8));
        updateVersion(v.id,w=>{if(!Array.isArray(w.feedback))w.feedback=[];w.feedback.push({id,text:message,author:author.value.trim()||'人工',createdAt:new Date().toISOString()})});
        setNotice('人工反馈已记录；未自动更改版本状态。');
      });c.append(form);return c;
    }
    function comparison(old){
      const current=currId()?byId(currId()):null;
      const c=sectionBlock('旧版 / 当前版对照','同名同单位指标才计算差值');
      if(!current){c.append(el('p','wbt-empty','项目清单未指定可解析的 currentVersionId；不会把末项自动当当前版本。'));return c}
      if(current.id===old.id){c.append(el('p','wbt-empty','当前正在查看当前版本；从左侧选旧版即可比较。'));return c}
      const names=el('div','wbt-compare-head'),a=el('div','wbt-compare-name'),b=el('div','wbt-compare-name');
      append(a,el('span','wbt-meta','所选旧版'),el('strong','',title(old)),badge(rawStatus(old)));
      append(b,el('span','wbt-meta','当前版本'),el('strong','',title(current)),badge(rawStatus(current)));
      append(names,a,b);c.append(names);
      const groups=v=>{const m=new Map();for(const x of list(v.metrics)){const k=metricIdentity(x);if(!k)continue;if(!m.has(k))m.set(k,[]);m.get(k).push(x)}return m};
      const O=groups(old),N=groups(current);
      const keys=[...new Set([...O.keys(),...N.keys()])];
      if(!keys.length)c.append(el('p','wbt-empty','两版均未记录可对照指标。'));
      else{
        const wrap=el('div','wbt-table-wrap'),t=el('table','wbt-table'),head=el('thead'),tr=el('tr');
        for(const k of ['指标','旧值 / 单位 / 源','当前值 / 单位 / 源','差值'])tr.append(el('th','',k));head.append(tr);t.append(head);const tbody=el('tbody');
        for(const key of keys){
          const xx=O.get(key)||[],yy=N.get(key)||[],x=xx[0],y=yy[0],ux=x?.unit??x?.units,uy=y?.unit??y?.units,delta=xx.length===1&&yy.length===1&&ux&&ux===uy&&numeric(x.value)&&numeric(y.value)?(y.value-x.value):null;
          const row=el('tr');row.append(el('td','',metricName(x||y)));
          for(const side of [xx,yy]){
            const d=el('td');if(!side.length)d.append(el('div','','未记录'));
            for(const m of side){append(d,el('div','',fvalue(m.value)+' '+txt(m.unit??m.units,'单位未记录')),el('div','wbt-meta wbt-ref',displayRef(metricSource(m))))}
            if(side.length>1)d.append(el('div','wbt-meta','同键多条，未自动配对'));row.append(d)
          }
          row.append(el('td','wbt-delta',delta===null?'不可直接比':(delta>=0?'+':'')+Number(delta.toPrecision(12))+' '+ux));tbody.append(row);
        }t.append(tbody);wrap.append(t);c.append(wrap)
      }
      const notes=el('div','wbt-note-grid');
      for(const v of [old,current]){
        const x=el('div','wbt-compare-notes'),refs=versionAssets(v);
        append(x,el('strong','',title(v)),el('p','wbt-note-text','前：'+txt(noteValue(v,'before'))),el('p','wbt-note-text','后：'+txt(noteValue(v,'after'))),el('p','wbt-meta','产物引用：'+refs.length+'；反馈：'+list(v.feedback).length));
        const l=el('ul','wbt-compare-assets');
        for(const q of refs){
          const a=q.asset,it=el('li'),r=object(q.ref)&&rawStatus(q.ref)!==undefined?rawStatus(q.ref):rawStatus(a);
          append(it,el('strong','',txt(a?.name??q.id)),badge(r),el('div','wbt-ref',a?displayRef(referenceOf(a)):'未解析引用'));
          if(a?.missing===true)it.append(el('div','wbt-missing','清单标记缺失'));
          if(q.index===-1)it.append(el('div','wbt-meta','未列入版本 assets 引用'));
          l.append(it)
        }
        if(refs.length)x.append(l);else x.append(el('p','wbt-empty','暂无该版产物。'));
        notes.append(x)
      }
      c.append(notes);return c;
    }
    function renderDetail(){
      right.replaceChildren();const v=byId(selected);
      if(!v){right.append(el('p','wbt-empty','选择真实版本后，这里显示阶段、产物、实际指标和反馈。'));return}
      const intro=sectionBlock(title(v),'版本 ID：'+v.id),top=el('div','wbt-row-head'),meta=el('div','wbt-meta',v.id===currId()?'当前版本':'所选版本（未变更当前版本）');
      append(top,meta,statusSelect(rawStatus(v),state=>{
        updateVersion(v.id,w=>w[statusKey(w)]=state);
        setNotice('已手工修改版本 '+v.id+' 的状态。不会自动标记 ART 通过。');
      },'版本状态 '+v.id));intro.append(top);
      const dl=el('dl','wbt-info');field(dl,'创建时间',v.createdAt??v.time);field(dl,'上一个版本',v.previousVersionId);field(dl,'摘要',v.summary);intro.append(dl);
      append(right,intro,renderNotes(v),stagesView(v),artifactList(v));
      const m=sectionBlock('实际指标与来源');m.append(metricsTable(v.metrics));right.append(m);
      append(right,comparison(v),feedbackView(v));
    }
    function render(){
      const p=project();
      subtitle.textContent=txt(p.title??p.character,'未命名项目')+' · '+versions().length+' 个实际记录版本 · 状态由人工修改';
      selected=pickSelection(selected);renderList();renderDetail();
    }
    render();
    return {
      setData(next){if(disposed)throw new Error('Timeline 已释放');data=validate(next);selected=typeof project().selectedVersionId==='string'&&byId(project().selectedVersionId)?project().selectedVersionId:pickSelection(selected);setNotice('');render();return this;},
      getData(){return clone(data)},
      dispose(){if(disposed)return;disposed=true;section.remove();data={format:'workbench/v1',versions:[],assets:[]};selected=null}
    };
  }
  root.WorkbenchTimeline=Object.freeze({create});
})(window);
