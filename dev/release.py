"""Final output boundary. The seal attests to this workflow snapshot, not authorship."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile, BadZipFile, ZIP_STORED

import cw as c
from . import guided as g

MEMBERS=('character.blend','character.glb','whole.png','counter-view.png','inspection.md')
META=('receipt.json','completion.png')


def current(w,index,approval):
    team=g.crew(w)
    return (approval.get('digest')==g.signature(index) and approval.get('lead')==team['lead']
            and approval.get('review')==('single' if team.get('solo_reason') else 'team')
            and approval.get('art_accepted') is False and c.filled(approval.get('limits')))


def artifacts(w):
    whole=g.load(w,'review.json')['items']['whole']
    return dict(zip(MEMBERS,('staging/character.blend','staging/character.glb',
                             whole['after'],whole['other_view'],'evidence/inspection.md')))


def seal_id(doc):
    token=g.signature({k:v for k,v in doc.items() if k!='seal_id'})[:24].upper()
    return 'FD-'+'-'.join(token[i:i+6] for i in range(0,24,6))


def image_payload(path):
    """Keep original color/pixel chunks intact while omitting local render stamps."""
    from .native_forms import png_without_stamps
    return png_without_stamps(path.read_bytes())


def manifest(w,index,approval):
    c.require(current(w,index,approval),'负责人复核与当前版本不符')
    # Do not package the private brief, references, team identities or local paths.
    parts=sorted(index['reviews'])
    data=dict(protocol=g.PROTOCOL,workflow='Formdraft',snapshot=approval['digest'],
              review=approval['review'],approval=g.signature(approval),limits=approval['limits'],
              parts=parts,forms=sorted(index['forms']),resolutions=len(index['resolved']),
              omitted=sorted(i[0] for i in index['limits']),art_accepted=False,
              files={name:(hashlib.sha256(image_payload(g.evidence(w,rel))).hexdigest()
                           if name.endswith('.png') else
                           index['files'][g.evidence(w,rel).relative_to(w).as_posix()])
                     for name,rel in artifacts(w).items()})
    return dict(data,seal_id=seal_id(data))


def location(w,doc):
    return g.local(w,'release/'+doc['seal_id'])


def _font(size,bold=False,family='text'):
    from PIL import ImageFont
    if family=='mono':
        names=['consolab.ttf','DejaVuSansMono-Bold.ttf','Menlo.ttc','LiberationMono-Bold.ttf']
    else:
        names=['msyhbd.ttc' if bold else 'msyh.ttc','NotoSansCJK-Bold.ttc' if bold else 'NotoSansCJK-Regular.ttc',
               'PingFang.ttc','wqy-zenhei.ttc']
    for name in names:
        try:
            return ImageFont.truetype(name,size)
        except OSError:
            pass
    return None


def graphic(doc):
    """Deterministic receipt card. No user images or personal information."""
    from PIL import Image, ImageDraw, ImageFont
    canvas=Image.new('RGB',(1280,484),'#F6F6F0')
    draw=ImageDraw.Draw(canvas)
    ink,muted,green,light='#132E33','#445E60','#006958','#CDDFD8'
    chinese=_font(32) is not None
    def label(x,y,size,zh,en,color=ink,bold=False,mono=False):
        font=_font(size,bold,'mono' if mono else 'text')
        if font is None:
            try:
                font=ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf',size)
            except OSError:
                font=ImageFont.load_default(size=size)
        draw.text((x,y),zh if chinese else en,font=font,fill=color,anchor='lm')
    def code(x,y,size,value,color=ink):
        label(x,y,size,value,value,color,True,True)
    draw.rectangle((0,0,14,483),fill=green)
    code(60,49,25,'FORMDRAFT   /   V'+str(doc['protocol']),green)
    label(60,132,57,'角色制作流程完成章','Workflow complete',ink,True)
    code(62,215,42,doc['seal_id'])
    draw.ellipse((994,41,1225,272),outline=green,width=5)
    draw.ellipse((1006,53,1213,260),outline=green,width=2)
    draw.line([(1053,140),(1096,176),(1162,99)],fill=green,width=13,joint='curve')
    code(1057,215,21,'VERIFIED',green)
    count=len(doc['parts'])
    mode='独立复核' if doc['review']=='team' else '单席复读'
    en='Team review' if doc['review']=='team' else 'Solo review'
    regions='、'.join({'face':'头脸','body':'躯干'}[k] for k in doc['forms']) or '委托外'
    label(62,282,26,f'{mode}     /     {count} 项复核     /     灰模 {regions}     /     {doc["resolutions"]} 条反馈已复查',
          f'{en}     /     {count} parts     /     {len(doc["forms"])} form studies     /     {doc["resolutions"]} issues closed',green,True)
    draw.line((60,323,1224,323),fill=light,width=2)
    code(62,361,21,'BLEND  '+doc['files']['character.blend'][:24],muted)
    code(658,361,21,'GLB  '+doc['files']['character.glb'][:24],muted)
    label(62,429,25,'请与同编号交付包核对。仅确认本版流程记录，作品效果由用户评判。',
          'Match this ID to the package. Visual approval remains with the user.',muted)
    buf=io.BytesIO()
    canvas.save(buf,format='PNG')
    return buf.getvalue()


def _check_zip(path,expected=None,visual=None):
    try:
        with ZipFile(path) as z:
            names=z.namelist()
            c.require(sorted(names)==sorted(MEMBERS+META),'包内文件不齐、重复或多出未授权文件')
            c.require(z.getinfo('receipt.json').file_size<1024*1024 and
                      z.getinfo('completion.png').file_size<4*1024*1024,'完成章或凭据尺寸异常')
            receipt=json.loads(z.read('receipt.json'))
            doc=receipt['manifest']
            c.require(doc['workflow']=='Formdraft' and doc['protocol']==g.PROTOCOL
                      and doc['art_accepted'] is False and set(doc['files'])==set(MEMBERS)
                      and doc['seal_id']==seal_id(doc),'包内版本或编号不一致')
            if expected is not None:
                c.require(doc==expected,'包与本次工程或复核记录不一致')
            card=z.read('completion.png')
            c.require(hashlib.sha256(card).hexdigest()==receipt['card_sha256'],'完成章已改变')
            if visual is not None:
                c.require(visual==card,'展示章与交付包内的章不同')
            for name in MEMBERS:
                with z.open(name) as f:
                    c.require(hashlib.file_digest(f,'sha256').hexdigest()==doc['files'][name],
                              name+' 的文件内容与完成章不一致')
            return doc
    except (BadZipFile,RuntimeError,NotImplementedError,EOFError) as e:
        raise ValueError('损坏或不支持的交付包') from e


def offline(bundle):
    c.require(bundle,'用 --bundle 指向交付包')
    doc=_check_zip(Path(bundle))
    return dict(package_intact=True,seal_id=doc['seal_id'],parts=doc['parts'],limits=doc['limits'],
                art_accepted=False,instruction='仅核对包内文件一致性。当前授权须在原工作目录用 verify-seal 重新核对。')


def verify(w,doc):
    folder=location(w,doc)
    zip_path=folder/(doc['seal_id']+'.zip')
    png=folder/'completion.png'
    c.require(folder.is_dir() and {p.name for p in folder.iterdir()}=={zip_path.name,png.name}
              and not zip_path.is_symlink() and not png.is_symlink(),'完成章及其同号包不完整')
    visual=graphic(doc)
    c.require(png.read_bytes()==visual,'完成章与当前记录不符')
    _check_zip(zip_path,doc,visual)
    return [str(png),str(zip_path)]


def snapshot(w):
    c._digest.cache_clear()
    c._image_signature.cache_clear()
    expected=c.check(w,write=False)
    c.require(expected==g.load(w,'evidence-index.json'),'检查记录已失效，回到 check')
    return manifest(w,expected,g.load(w,'candidate.json'))


def _publish(w,doc):
    """Use a private draft directory and expose only an already validated pair."""
    target=location(w,doc)
    target.parent.mkdir(exist_ok=True)
    draft=Path(tempfile.mkdtemp(prefix='.packing-',dir=g.local(w,'staging')))
    try:
        visual=graphic(doc)
        receipt=dict(manifest=doc,card_sha256=hashlib.sha256(visual).hexdigest())
        (draft/'completion.png').write_bytes(visual)
        path=draft/(doc['seal_id']+'.zip')
        with ZipFile(path,'x',compression=ZIP_STORED) as z:
            for name,rel in artifacts(w).items():
                source=g.evidence(w,rel)
                if name.endswith('.png'):
                    z.writestr(name,image_payload(source))
                else:
                    z.write(source,name)
            z.writestr('completion.png',visual)
            z.writestr('receipt.json',json.dumps(receipt,ensure_ascii=False,indent=2))
        _check_zip(path,doc,visual)
        c.require(snapshot(w)==doc,'打包期间材料已改变，请重新复核')
        c.require(not target.exists(),'同编号已存在，不覆盖。请重新验章。')
        os.rename(draft,target)
    finally:
        if draft.exists():
            shutil.rmtree(draft)


def take(w,issue):
    state=g.status(w)
    c.require(state.get('action')=='deliver',
              '拒绝出件。下一步 '+str(state.get('action'))+' '+state.get('instruction',''))
    doc=snapshot(w)
    if not location(w,doc).exists():
        c.require(issue,'当前工程尚未签发完成章')
        _publish(w,doc)
    paths=verify(w,doc)
    c.require(snapshot(w)==doc,'验章期间材料已改变')
    result=dict(state='sealed',can_finish=True,can_deliver=issue,art_accepted=False,
                seal_id=doc['seal_id'],limits=doc['limits'],parts=doc['parts'],
                omitted=doc['omitted'],review=doc['review'],verified=True)
    if issue:
        result.update(attachments=paths,sha256={p:c.digest(Path(p)) for p in paths},
                      instruction='先展示完成章原图，并附同编号交付包，列明范围与限制。')
    return result
