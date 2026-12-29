"""Portable working directory, authoring brief and delivery review."""
import argparse, csv, hashlib, json, os, shutil, struct, subprocess, sys
from functools import lru_cache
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
    from dev import atlas
    if not q:
        print("原创建模测绘图册    cw.py examples    或 cw.py examples hands")
    ids = set()
    if q in atlas.ROUTES:
        from dev.assignments import TASKS
        ids.update(key for key,_ in TASKS.get(q,[]))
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
        sections=atlas.lookup(q,ids)
        shown=set()
        for name in sections:
            plate=atlas.for_part(name)[0]
            if plate['id'] in shown:
                continue
            shown.add(plate['id'])
            print("看图",plate['image'],"·",plate['ask'])
        if not ids and (q in atlas.ROUTES or any(term in q for vals in atlas.ALIASES.values() for term in vals.split())):
            print("上面是同类方法，仍需查阅本题具体对象的专业条目。")
            return
        require(ids,'请用 study 列出的组或对象 ID 查阅，并单独研究表外对象。')

def digest(p):
    info=p.stat()
    return _digest(p,info.st_mtime_ns,info.st_size,info.st_ino)


@lru_cache(maxsize=512)
def _digest(p,mtime,size,inode):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def dump(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def read(p):
    return json.loads(p.read_text(encoding='utf8'))

def image_signature(path):
    return _image_signature(path,digest(path))


@lru_cache(maxsize=512)
def _image_signature(path,file_hash):
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError('制作需 Pillow，请在项目环境按 requirements.txt 安装。') from exc
    with Image.open(path) as im:
        require(im.info.get('formdraft_purpose')!='practice','练习图不能用作原图、设计或本题实物证据')
        im.verify()
    with Image.open(path) as im:
        im.thumbnail((320,320))
        rgb = im.convert('RGB')
        require(min(rgb.size)>=32 and any(b-a>4 for a,b in rgb.getextrema()),'无有效图像 '+str(path))
        return hashlib.sha256(rgb.tobytes()).hexdigest()

def valid_image(path):
    from dev.atlas import gallery_signatures
    result=image_signature(path)
    require(result not in gallery_signatures(),'示例只教测法，不能登记为本题参考、标线或交付证明。')
    return result


def start(w,a):
    require(filled(a.brief),'请逐字保留原始委托 --brief')
    refs = [Path(p).resolve(strict=True) for p in a.ref]
    require(not refs or filled(a.rights),'写明获准用途 --rights')
    for ref in refs:
        valid_image(ref)
    w.mkdir(parents=True,exist_ok=False)
    for sub in ['observations','evidence','inputs']:
        (w/sub).mkdir()
    sources = {}
    for i,p in enumerate(refs):

        name = 'inputs/ref-'+str(i)+p.suffix.lower()
        shutil.copyfile(p,w/name)
        sources[name] = digest(w/name)
    dump(w/'brief.json',dict(brief=a.brief,rights=a.rights,references=sources))
    if a.json:
        print(json.dumps(dict(rule=guided.RULE,**guided.status(w)),ensure_ascii=False))
    else:
        print(guided.RULE,'先用 team 明确负责人和复核分工，再用 next 接收当前工作。')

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

def plan(w,parts):
    b = initial(w)
    require(not (w/'plan.json').exists(),'已有计划，保留现有文件')
    fields = ['feature','basis','source','guide','construction','protect','challenge','rollback']
    scope = {k:{**dict.fromkeys(fields,''),'guide':'auto'} for k in parts}
    guided.save(w,'plan.json',dict(protocol=guided.PROTOCOL,required=list(parts),
        input=digest(w/'brief.json'),first=digest(w/'observations/first.md'),
        second=digest(w/'observations/second.md'),mode='reference' if b['references'] else 'design',scope=scope))


def validate_item(w,k,item,inputs):
    for f in ('feature','source','guide','construction','protect','challenge','rollback'):
        require(filled(item.get(f)),k+' 缺 '+f)
    require(item['basis'] in TAGS,k+' 标明观察依据')
    if item['guide']!='auto':
        valid_image(safe(w,item['guide']))
    if item['basis']=='observed':
        require(item.get('ref') in inputs,k+' 需指明登记的原图 ref')


def gate(w):
    b = initial(w)
    data = read(w/'plan.json')
    require(data['input']==digest(w/'brief.json') and data['first']==digest(w/'observations/first.md'),'委托或初读已改变，重新立项')
    require(data['mode']==('reference' if b['references'] else 'design'),'参考模式不符')
    seen=set()
    inputs,_=guided.sources(w)
    for k,item in guided.scope(w).items():
        validate_item(w,k,item,inputs)
        require(item['construction'] not in seen,k+' 需独立构造办法')
        seen.add(item['construction'])
    return data['scope']


def freeze(w,existing=False):
    scope=gate(w)
    basis=guided.baseline(w)
    shown=guided.session.shown(w,'survey',guided.signature(basis))
    fp = {'plan':digest(w/'plan.json'),'survey_display':shown,**basis}
    if (w/'review.json').exists():
        require(guided.load(w,'review.json')['baseline']==fp,'方案已改，保留已有版本并建立独立修订。')
    else:
        require(not existing,'尚未提交首造依据，不能直接复核或补签。')
        proof={k:{**dict.fromkeys(['before','after','other_view','response','protection','decision','limit'],''),
                  **guided.extended_review(w,k)}
               for k,v in scope.items() if 'exclude' not in v}
        guided.save(w,'review.json',dict(baseline=fp,items=proof))


def check(w,write=True):
    freeze(w,existing=True)
    scope=gate(w)
    guided.insured_model(w)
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
    native=safe(w,'staging/character.blend')
    with native.open('rb') as f:
        require(f.read(7)==b'BLENDER','需保存未压缩的 Blender 工程以供检查')
    require(native.stat().st_size>4096,'工程过小')
    glb=read_glb(w)
    if 'exclude' not in scope['motion']:
        require(any(s.get('joints') for s in glb.get('skins',[])),'GLB 缺蒙皮关节')
    if 'exclude' not in scope['expression']:
        evidence['evidence/expressions.md']=digest(safe(w,'evidence/expressions.md'))
        require(any(p.get('targets') for m in glb['meshes'] for p in m['primitives']),'GLB 缺形态键')
        require(filled(safe(w,'evidence/expressions.md').read_text(encoding='utf8')),'缺表情映射和复位说明')
    for name in ['review.json','staging/character.blend','staging/character.glb','evidence/inspection.md']:
        evidence[name]=digest(safe(w,name))
    require(filled((w/'evidence/inspection.md').read_text(encoding='utf8')),'需记录冷开、整角复看和未决项')
    proof=guided.validate_all(w,record['items'])
    shown=guided.session.shown(w,'compare',guided.signature(proof))
    result=dict(files=evidence,limits=limits,baseline=record['baseline'],comparison_display=shown,**proof)
    if write:
        guided.save(w,'evidence-index.json',result,replace=True)
    return result

def read_glb(w):
    p=safe(w,'staging/character.glb')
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
    if a.command=='notice':
        print(NOTICE,flush=True)
        return
    require(guided.status(w).get('state')=='sealed','当前工件尚未通过盖章复核，演示入口已关闭')
    require(a.notified,'先在对话发出提示，再用 --notified。无需等待确认。')
    if not a.json:
        print(NOTICE,flush=True)
    read_glb(w)
    exe=a.godot or os.getenv('GODOT') or shutil.which('godot4') or shutil.which('godot')
    if not exe:
        print('未找到 Godot。请将交付 GLB 拖入',ROOT/'workbench/Character-Workbench.html','。离线回放不含实时弹簧。')
        return
    proc=subprocess.Popen([exe,'--path',str(ROOT/'live'),'--',str(w/'staging/character.glb'),str(stop)])
    print('仅本次预览 PID',proc.pid,'。停止请执行 cw.py stop 并指定相同 --work。')

def main():
    _digest.cache_clear()
    _image_signature.cache_clear()
    p=argparse.ArgumentParser(description=guided.RULE,allow_abbrev=False)
    p.add_argument('command',choices=['study','examples','start','plan','prepare','check','notice','demo','stop']+guided.GUIDED)
    p.add_argument('query',nargs='?',default='')
    p.add_argument('--work',type=Path)
    p.add_argument('--brief')
    p.add_argument('--rights')
    p.add_argument('--ref',action='append',default=[])
    p.add_argument('--notified',action='store_true')
    p.add_argument('--godot')
    guided.arguments(p)
    a=p.parse_args()
    if a.command=='examples':
        from dev import atlas
        return atlas.show(a.query)
    if a.command=='study':
        return study(a.query)
    if a.command=='verify-package':
        return guided.run(None,a)
    require(a.work,'指定 --work 工作目录')
    w=a.work.resolve()
    if a.command in ('next','status') and not (w/'brief.json').is_file():
        return guided.run(w,a)
    if a.command=='start':
        return start(w,a)
    require((w/'brief.json').is_file(),'未找到本题 brief.json')
    if a.command in ('notice','demo','stop'):
        return preview(w,a)
    return guided.run(w,a)

if __name__=='__main__':
    sys.modules['cw']=sys.modules[__name__]
from dev import guided

if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,OSError,TypeError,IndexError,struct.error,AttributeError,OverflowError) as e:
        if '--json' in sys.argv:
            print(json.dumps(dict(rule=guided.RULE,state='blocked',can_deliver=False,can_finish=False,reason=str(e)),ensure_ascii=False))
            sys.exit(2)
        sys.exit('未完成 / '+str(e))
