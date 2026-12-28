"""Portable working directory, authoring brief and delivery review."""
import argparse, csv, hashlib, json, os, shutil, struct, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT/'dev'
NOTICE = "接下来我会用交付模型演示动作和发衣随动。你可以随时说“停止演示”或“不用演示”，其他交付照常进行。"
STAGES = ['whole','face','body','outfit','hair','eyes','skin','expression','motion']
TAGS = ['observed','inferred','designed','unknown']

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def filled(v):
    return isinstance(v,str) and len(v.strip()) >= 2 and v.strip().lower() not in {
        'todo','tbd','n/a','none','null','未知','待补','待定','略','...','pass','ok','无'}

def rows(p):
    with p.open(encoding='utf-8-sig') as f:
        yield from csv.DictReader(f,delimiter='\t')

def study(q):
    ids = set()
    for r in rows(DATA/'study_terms.tsv'):
        if q and any(k.lower() in q.lower() for k in (r['触发词']+' '+r['索引词']).split()):
            ids.update(r['对象'].split())
    for p in sorted((DATA/'parts').glob('*.tsv')):
        cards = list(rows(p))
        if not q:
            print(p.stem,len(cards),' '.join(x['id'] for x in cards))
        else:
            for card in cards:
                if card['id'] in ids or q.lower() in ' '.join(card.values()).lower():
                    print('\n'+' · '.join(card.values()))
                    ids.add(card['id'])
    if q:
        for item in rows(DATA/'study_decisions.tsv'):
            if ids.intersection(item['对象'].split()):
                print('→',' '.join(list(item.values())[2:5]))
        require(ids,'请用 study 列出的组或对象 ID 查阅，并单独研究表外对象。')

def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def dump(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def read(p):
    return json.loads(p.read_text(encoding='utf8'))

def valid_image(path):
    from PIL import Image
    with Image.open(path) as im:
        im.verify()
    with Image.open(path) as im:
        im.thumbnail((320,320))
        rgb = im.convert('RGB')
        require(min(rgb.size)>=32 and any(b-a>4 for a,b in rgb.getextrema()),'无有效图像 '+str(path))
        return hashlib.sha256(rgb.tobytes()).hexdigest()

def start(w,a):
    require(filled(a.brief),'请逐字保留原始委托 --brief')
    refs = [Path(p).resolve(strict=True) for p in a.ref]
    require(not refs or filled(a.rights),'写明获准用途 --rights')
    w.mkdir(parents=True,exist_ok=False)
    for sub in ['observations','evidence','output','inputs']:
        (w/sub).mkdir()
    sources = {}
    for i,p in enumerate(refs):
        valid_image(p)
        name = 'inputs/ref-'+str(i)+p.suffix.lower()
        shutil.copyfile(p,w/name)
        sources[name] = digest(w/name)
    dump(w/'brief.json',dict(brief=a.brief,rights=a.rights,references=sources))
    print('先留 observations/first.md，独立记下整体、遮挡、未知和疑问。再运行 plan。')

def safe(w,name):
    p = (w/name).resolve(strict=True)
    require(p.is_relative_to(w) and p.is_file(),'证据须在当前工件目录内')
    return p

def initial(w):
    b = read(w/'brief.json')
    require(filled(b['brief']),'委托为空')
    for name,h in b['references'].items():
        require(digest(safe(w,name))==h,'来源文件已改变 '+name)
    require(filled((w/'observations/first.md').read_text(encoding='utf8')),'缺初读')
    return b

def plan(w):
    b = initial(w)
    require(not (w/'plan.json').exists(),'已有计划，保留现有文件')
    fields = ['feature','basis','source','guide','construction','protect','challenge','rollback']
    scope = {k:dict.fromkeys(fields,'') for k in STAGES}
    dump(w/'plan.json',dict(input=digest(w/'brief.json'),first=digest(w/'observations/first.md'),
         mode='reference' if b['references'] else 'design',scope=scope))
    print('填写 plan.json，依据类型用',*TAGS,'。详见 PROCESS.md。')

def gate(w):
    b = initial(w)
    data = read(w/'plan.json')
    require(data['input']==digest(w/'brief.json') and data['first']==digest(w/'observations/first.md'),'委托或初读已改变，重新立项')
    require(data['mode']==('reference' if b['references'] else 'design'),'参考模式不符')
    seen=set()
    for k in dict.fromkeys(STAGES+list(data['scope'])):
        item=data['scope'][k]
        if 'exclude' in item:
            require(k!='whole' and filled(item['exclude']) and filled(item.get('brief_constraint')),'只能依委托裁剪范围 '+k)
            continue
        for f in ('feature','source','guide','construction','protect','challenge','rollback'):
            require(filled(item.get(f)),k+' 缺 '+f)
        require(item['basis'] in TAGS,k+' 标明观察依据')
        require(item['construction'] not in seen,k+' 需独立构造办法')
        seen.add(item['construction'])
        valid_image(safe(w,item['guide']))
        if item['basis']=='observed':
            require(item.get('ref') in b['references'],k+' 需指明委托参考图 ref')
    return data['scope']

def freeze(w):
    scope=gate(w)
    proof = {k:dict.fromkeys(['before','after','other_view','response','protection','decision','limit'],'')
             for k,v in scope.items() if 'exclude' not in v}
    fp = {'plan':digest(w/'plan.json'),'guides':{v['guide']:digest(safe(w,v['guide'])) for v in scope.values() if 'exclude' not in v}}
    if (w/'review.json').exists():
        require(read(w/'review.json')['baseline']==fp,'方案已改，先另存旧 review.json 再建对照。')
    else:
        dump(w/'review.json',dict(baseline=fp,items=proof))
    print('已记录首造依据。按各项 construction 在原生工程中创作，保留同机位前后与反证视角。')

def check(w):
    freeze(w)
    scope=gate(w)
    record=read(w/'review.json')
    evidence={}
    limits=[]
    for k,v in scope.items():
        if 'exclude' in v:
            limits.append([k,v['exclude']])
            continue
        r=record['items'][k]
        paths=[safe(w,r[f]) for f in ('before','after','other_view')]
        require(len({valid_image(p) for p in paths})==3,k+' 缺独立的改前、改后或另一视角')
        for p in paths:
            evidence[p.relative_to(w).as_posix()]=digest(p)
        require(all(filled(r.get(f)) for f in ('response','protection','limit')),k+' 缺响应、保护复测或边界说明')
        require(r['decision'] in ('adopt','revert','unresolved'),k+' 需如实给出决定')
        if r['decision']!='adopt':
            limits.append([k,r['decision']])
    native=safe(w,'output/character.blend')
    with native.open('rb') as f:
        require(f.read(7)==b'BLENDER','需保存未压缩的 Blender 工程以供检查')
    require(native.stat().st_size>4096,'工程过小')
    glb=read_glb(w)
    if 'exclude' not in scope['motion']:
        require(any(s.get('joints') for s in glb.get('skins',[])),'GLB 缺蒙皮关节')
    if 'exclude' not in scope['expression']:
        require(any(p.get('targets') for m in glb['meshes'] for p in m['primitives']),'GLB 缺形态键')
        require(filled(safe(w,'evidence/expressions.md').read_text(encoding='utf8')),'缺表情映射和复位说明')
    for name in ['review.json','output/character.blend','output/character.glb','evidence/inspection.md']:
        evidence[name]=digest(safe(w,name))
    require(filled((w/'evidence/inspection.md').read_text(encoding='utf8')),'需记录冷开、整角复看和未决项')
    dump(w/'evidence-index.json',dict(files=evidence,limits=limits,baseline=record['baseline']))
    print('对照资料已索引，仍需人工看图。范围限制或未采用项',limits)

def read_glb(w):
    p=safe(w,'output/character.glb')
    with p.open('rb') as f:
        magic,version,size,n,kind=struct.unpack('<4sIIII',f.read(20))
        require(magic==b'glTF' and version==2 and size==p.stat().st_size and kind==0x4e4f534a and 0<n<size,'GLB 文件头无效')
        data=json.loads(f.read(n))
    require(any(m.get('primitives') for m in data['meshes']),'缺几何')
    require(not any('uri' in a for k in ('buffers','images') for a in data.get(k,[])),'请先内嵌所有资源')
    return data

def preview(w,a):
    stop=w/'demo.stop'
    if a.command=='stop':
        stop.touch()
        print('已取消本题演示，建模和交付继续。')
        return
    require(not stop.exists(),'用户已取消，不能自动重启')
    print(NOTICE,flush=True)
    if a.command=='notice':
        return
    require(a.notified,'先在对话发出提示，再用 --notified。无需等待确认。')
    read_glb(w)
    exe=a.godot or os.getenv('GODOT') or shutil.which('godot4') or shutil.which('godot')
    if not exe:
        print('未找到 Godot。请将交付 GLB 拖入',ROOT/'workbench/Character-Workbench.html','。离线回放不含实时弹簧。')
        return
    proc=subprocess.Popen([exe,'--path',str(ROOT/'live'),'--',str(w/'output/character.glb'),str(stop)])
    print('仅本次预览 PID',proc.pid,'。停止请执行 cw.py stop 并指定相同 --work。')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['study','start','plan','prepare','check','notice','demo','stop'])
    p.add_argument('query',nargs='?',default='')
    p.add_argument('--work',type=Path)
    p.add_argument('--brief')
    p.add_argument('--rights')
    p.add_argument('--ref',action='append',default=[])
    p.add_argument('--notified',action='store_true')
    p.add_argument('--godot')
    a=p.parse_args()
    if a.command=='study':
        return study(a.query)
    require(a.work,'指定 --work 工作目录')
    w=a.work.resolve()
    if a.command=='start':
        return start(w,a)
    require((w/'brief.json').is_file(),'未找到本题 brief.json')
    if a.command in ('notice','demo','stop'):
        return preview(w,a)
    {'plan':plan,'prepare':freeze,'check':check}[a.command](w)

if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,OSError,TypeError,IndexError,struct.error) as e:
        sys.exit('未完成 / '+str(e))
