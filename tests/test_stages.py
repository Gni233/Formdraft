"""Exercise real CLI and files. Only Blender is substituted, within a test tempdir."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image, ImageDraw

import cw
from dev import guided, stages, release
import flow_seed as seed


def probe(w,a,out):
    """Synthetic observation output. No CLI flag, alternate engine or saved receipt."""
    cfg=cw.read(w/'forms.json')
    regions={}
    for i,(k,spec) in enumerate(cfg.items()):
        images={}
        directions=stages.requested(spec)
        for j,view in enumerate(directions):
            img=Image.new('RGB',(768,768),'#e2e2e2')
            ImageDraw.Draw(img).polygon([(18,100),(140+150*i,500),(690,80+120*j)],fill='#555555')
            path=out/f'{k}-{view}.png'
            img.save(path)
            images[path.name]=cw.digest(path)
        regions[k]=dict(selection=spec,size_px=768,triangles=300,views=list(images),
                        view_sha256=images,yaw_deg=dict(zip(directions,(0,-22,-45,-90,22,45,90))),alerts=[],sections=[{'segments':2}]*95)
    cw.dump(out/'report.json',dict(regions=regions,config_sha256=cw.digest(w/'forms.json'),
                                   model_sha256=cw.digest(w/'staging/character.blend')))


def accept_surveys(w):
    for k in seed.PARTS:
        check=cw.read(w/'surveys'/(k+'.json')).get('omissions')
        if check:
            data=cw.read(w/check['workfile'])
            for code,item in data.items():
                item.update(state='not_drawn',observed=code+' 此处是合成标尺，仅有测试刻度')
            cw.dump(w/check['workfile'],data)
        seed.run(w,'review-survey',k,'--by',seed.REVIEWER,'--verdict','adopt',
                 '--finding',k+' 标线按三站偏移观察，实测波峰与透视无关。')


def form(w,k,verdict='adopt'):
    return seed.run(w,'review-form',k,'--by',seed.REVIEWER,'--verdict',verdict,
                    '--front','正面比较第三站','--near','近斜面第二站承接',
                    '--turn','半侧反证第四站','--side','侧向复看收束',
                    '--finding',k+' 合成三角观察，仅供内部测试')


def make_forms(w):
    cw.dump(w/'forms.json',dict(face=dict(object='Head',frame='Axes',eye_z=1),
                                body=dict(object='Torso',frame='Axes')))
    with patch.object(stages,'run_probe',probe):
        seed.run(w,'inspect-form')


def send_fixture(w,phase):
    packet=seed.run(w,'show-maps','--phase',phase)
    return seed.run(w,'record-show','--phase',phase,'--by',seed.LEAD,
                    '--packet',packet['packet'],'--shown',len(packet['required_images']),
                    '--message','Isolated simulated session, test only')


class Process(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w=Path(tmp.name).resolve()/'work'
        seed.start(self.w)
        seed.survey(self.w)

    def cli(self,*args):
        return seed.run(self.w,*args)

    def locked(self,*args):
        # Check the real process contract, including errors and delivery suppression.
        p=subprocess.run([sys.executable,'-X','utf8','-B',str(cw.ROOT/'cw.py'),
                          *args,'--json','--work',str(self.w)],capture_output=True)
        result=json.loads(p.stdout.decode('utf8'))
        self.assertIn(p.returncode,(2,3))
        self.assertFalse(result['can_deliver'])
        self.assertFalse(result['can_finish'])
        self.assertNotIn('attachments',result)
        return result

    def prepared(self):
        accept_surveys(self.w)
        send_fixture(self.w,'survey')
        self.cli('prepare')
        seed.make_model(self.w)

    def reviewed(self):
        self.prepared()
        make_forms(self.w)
        for k in ('face','body'):
            form(self.w,k)
        self.cli('inspect-model')
        seed.review_data(self.w)
        for k in ('face','body','whole'):
            seed.approve(self.w,k)
        send_fixture(self.w,'compare')
        self.cli('check')
        return self.cli('finish','--by',seed.LEAD,'--finding','只验证测试数据流，无人物。')

    def looking(self):
        self.prepared()
        make_forms(self.w)
        for k in ('face','body'):
            form(self.w,k)
        offer=self.cli('inspect-model')['first_look']
        self.assertEqual(set(offer['prompts']),set(seed.PARTS))
        seed.review_data(self.w,first=False)
        self.assertEqual(self.cli('next')['action'],'review-look')
        return seed.look(self.w,submit=False)

    def test_look_before_scores(self):
        p=self.looking()
        reviewer=('review-look','--by',seed.REVIEWER)
        adopt=(*reviewer,'--verdict','adopt','--finding','看过合成标尺')
        self.locked('map','face','--compare')
        self.locked('measure','whole')
        self.locked('review-look','--by',seed.MAKER)
        self.locked(*adopt)
        pages=self.cli(*reviewer)['open_images']
        self.assertTrue(pages and all(Path(f).is_file() for f in pages))
        doc=cw.read(p)
        old=doc['items']['body']['added']
        doc['items']['body']['added']=doc['items']['face']['added']
        cw.dump(p,doc)
        self.locked(*adopt)
        doc['items']['body']['added']=old
        cw.dump(p,doc)
        self.cli(*adopt)
        self.assertEqual(self.cli('next')['action'],'review-part')
        doc['items']['face']['shape']='改变复核记录'
        cw.dump(p,doc)
        self.assertEqual(self.cli('next')['action'],'review-look')
        self.cli(*adopt)
        Path(pages[0]).write_bytes(b'changed after review')
        self.locked('map','face','--compare')
        self.locked('check')

    def test_reader_needs_content_in_the_actual_crop(self):
        p=self.looking()
        doc=cw.read(p)
        reader=('review-look','--by',seed.REVIEWER)
        face=doc['items']['face']
        old=face['counter']
        for box in ([0,0,1,1],[30,192,60,204]):
            face['counter']=dict(file=old['file'],box=box)
            cw.dump(p,doc)
            self.locked(*reader)
        # The two files differ outside the submitted crop.
        alt='evidence/alternate.png'
        with Image.open(self.w/face['current']['file']) as im:
            im=im.convert('RGBA')
        ImageDraw.Draw(im).rectangle((2,190,180,202),fill='#aa3366')
        im.save(self.w/alt)
        face['counter']=dict(file=alt,box=face['current']['box'])
        cw.dump(p,doc)
        self.locked(*reader)
        # Hidden colour behind zero alpha is not visible evidence.
        im.paste((42,35,20,0),(5,10,80,96))
        im.putpixel((35,25),(250,240,250,0))
        im.save(self.w/alt)
        face['counter']['box']=[5,10,80,96]
        cw.dump(p,doc)
        self.locked(*reader)
        face['counter']=old
        cw.dump(p,doc)
        page=Path(self.cli(*reader)['open_images'][0])
        manifest=page.with_name('images.json')
        manifest.unlink()
        self.assertEqual(self.cli(*reader)['open_images'][0],str(page))
        manifest.unlink()
        Image.new('RGB',(12,12)).save(page)
        self.locked(*reader)

    def test_look_reject_cannot_be_cleared_by_recropping(self):
        p=self.looking()
        reader=('review-look','--by',seed.REVIEWER)
        doc=cw.read(p)
        face=doc['items']['face']
        face.update(state='extra',decision='revise')
        cw.dump(p,doc)
        self.cli(*reader)
        result=self.cli(*reader,'--verdict','reject','--finding','端点重影需检查')
        issue=result['issues'][0]
        self.assertEqual(cw.read(self.w/'flags'/(issue+'.json'))['focus'],face['focus'])
        self.assertEqual(self.cli('next')['action'],'review-form')
        form(self.w,'face')
        self.assertEqual(self.cli('next')['action'],'inspect-model')
        self.cli('inspect-model')
        face.update(state='match',decision='retain')
        face['current']['box'][2]-=1
        cw.dump(p,doc)
        self.cli(*reader)
        self.locked(*reader,'--verdict','adopt','--finding','只改裁框')
        self.assertEqual(self.cli('next')['action'],'review-look')
        seed._board(5).save(self.w/'evidence'/'another.png')
        face['current']['file']='evidence/another.png'
        cw.dump(p,doc)
        self.cli(*reader)
        self.cli(*reader,'--verdict','adopt','--finding','补拍后端点清楚')
        pending,_=guided.flags(self.w,{})
        self.assertEqual([p['id'] for p in pending],[issue])

    def test_turn_strip_order_and_non_reusable_frames(self):
        p=self.looking()
        doc=cw.read(p)
        reader=('review-look','--by',seed.REVIEWER)
        doc['turns']={}
        for n,(name,angle) in enumerate(zip(('front','oblique','turn','profile'),(2,-30,-60,-89))):
            f='evidence/turn'+str(n)+'.png'
            seed._board(6+n).save(self.w/f)
            doc['turns'][name]=dict(file=f,box=[0,0,100,110],yaw=angle,read=name+' 标线可见',
                                    space=[10,25,44,87])
        cw.dump(p,doc)
        review=self.cli(*reader)
        self.assertEqual(len(review['open_images']),2)
        self.assertTrue(review['nose_mouth']['oblique']['count'])
        self.locked(*reader,'--verdict','adopt','--finding','跳过多线')
        for key,row in doc['turns'].items():
            row.update(origin='intent',reason=key+' 合成笔迹归属标尺')
        cw.dump(p,doc)
        self.cli(*reader,'--verdict','adopt','--finding','见已知标尺')
        doc['turns']['turn']['origin']='stray'
        cw.dump(p,doc)
        self.locked(*reader,'--verdict','adopt','--finding','强行保留多线')
        doc['turns']['turn']['yaw']=60
        cw.dump(p,doc)
        self.locked(*reader)
        doc['turns']['turn'].update(yaw=-60,file='evidence/turn1.png')
        cw.dump(p,doc)
        self.locked(*reader)
        doc['turns']['turn']['file']='evidence/turn2.png'
        doc['items']['face'].update(state='extra',decision='revise')
        cw.dump(p,doc)
        reply=self.cli(*reader,'--verdict','reject','--finding','斜面留白出现游离短线')
        issue=cw.read(self.w/'flags'/(reply['issues'][0]+'.json'))
        self.assertEqual(issue['focus'],'face.corner')
        self.assertIn('turn 标线可见',issue['question'])
        self.assertEqual(guided.first_look.turn_target({'face.ink':{},'face.corner':{}},'head.cheek.left'),'face.ink')

    def test_previews_read_sources_without_opening_delivery(self):
        report=self.cli('coverage')
        self.assertEqual(set(report['parts']),set(seed.PARTS))
        self.assertTrue(report['parts']['face']['tracks'])
        self.assertFalse(report['parts']['face']['unfinished_scales'])
        self.assertFalse(self.cli('coverage','face')['progress']['empty'])
        cuts=self.cli('sample-curve','face','--focus','head.cheek.left')
        self.assertEqual(cuts['role'],'input')
        self.assertTrue(cuts['rows'][0]['center'][2].startswith('#'))
        self.assertFalse(cuts['can_deliver'])
        display=self.cli('sample-display',seed.REF,'--reopened',seed.REF,'--at','17','19')
        self.assertEqual(display['sites']['1']['shift'],[0,0,0])
        self.assertFalse(display['can_finish'])
        self.assertFalse(display['can_deliver'])
        self.assertFalse((self.w/'review.json').exists())

    def test_opposite_views_are_listed_reviewed_and_shown(self):
        self.prepared()
        w=self.w
        cw.dump(w/'forms.json',dict(face=dict(object='Head',frame='Axes',eye_z=1,opposite=True),
                                    body=dict(object='Torso',frame='Axes')))
        with patch.object(stages,'run_probe',probe):
            response=self.cli('inspect-form')['next']
        self.assertEqual(response['action'],'review-form')
        self.assertEqual(len(response['inspection']['views']),7)
        self.assertNotIn('Error',response['why'])
        flags=['--by',seed.REVIEWER,'--verdict','adopt','--finding','七面仅作测试']
        for direction in stages.VIEWS:
            flags.extend(('--'+direction,'test '+direction))
        self.locked('review-form','face',*flags)
        for direction in stages.OPPOSITE:
            flags.extend(('--'+direction,'reverse '+direction))
        self.cli('review-form','face',*flags)
        self.assertEqual(len(self.cli('next')['inspection']['views']),4)
        form(w,'body')
        self.cli('inspect-model')
        seed.review_data(w)
        for k in ('face','body','whole'):
            seed.approve(w,k)
        data=self.cli('show-maps','--phase','compare')
        self.assertEqual([s.split('-')[-1] for s in data['required_images'][-3:]],
                         ['forms.png','opposite.png','forms.png'])

    def test_specific_findings(self):
        from dev import findings
        w=self.w
        event=dict(view='near',edge='left',section=48,kind='slope_change',turn_deg=23.6)
        events={'H01':event}
        path=w/findings.open_sheet(w,'face','a',events)
        answer=cw.read(path)
        with self.assertRaises(ValueError):
            findings.verified(w,'face','a',events)
        answer['H01'].update(focus='head.cheek.left',cause='正常',decision='reference',counter_view='front')
        cw.dump(path,answer)
        with self.assertRaises(ValueError):
            findings.verified(w,'face','a',events)
        answer['H01']['cause']='对照正面第三站标线，第二段确实向内转。'
        cw.dump(path,answer)
        self.assertTrue(findings.verified(w,'face','a',events))
        answer['H01']['measured']['turn_deg']=1.5
        cw.dump(path,answer)
        with self.assertRaises(ValueError):
            findings.verified(w,'face','a',events)

    def test_large_unchanged_error_requires_assessment(self):
        self.prepared()
        make_forms(self.w)
        for k in ('face','body'):
            form(self.w,k)
        self.cli('inspect-model')
        seed.review_data(self.w)
        p=self.w/'review.json'
        data=cw.read(p)
        for stage in ('before','after'):
            data['items']['face']['remeasure'][stage]['path'][3][0]+=11
        cw.dump(p,data)
        result=self.cli('map','face','--compare')
        entries=cw.read(self.w/result['findings'])
        self.assertEqual(list(entries),['G01','T01','T02','T03'])
        self.assertEqual(entries['G01']['measured']['after'],11)
        self.locked('review-part','face','--by',seed.REVIEWER,'--finding','未产生退步，忽略原有偏差')

    def test_regressed_station_requires_another_view(self):
        self.prepared()
        make_forms(self.w)
        for k in ('face','body'):
            form(self.w,k)
        self.cli('inspect-model')
        seed.review_data(self.w)
        p=self.w/'review.json'
        data=cw.read(p)
        line=data['items']['face']['remeasure']['after']['path']
        line[4][0]+=12
        cw.dump(p,data)
        result=self.cli('map','face','--compare')
        self.assertTrue(result['findings'])
        self.locked('review-part','face','--by',seed.REVIEWER,'--finding','只看均值，强行采用')
        filepath=self.w/result['findings']
        entries=cw.read(filepath)
        for key,receipt in entries.items():
            receipt.update(counter_view='evidence/before.png',cause=key+' 首尾不变，另角确认',decision='projection')
        cw.dump(filepath,entries)
        self.locked('review-part','face','--by',seed.REVIEWER,'--finding','错误的反证图')
        for receipt in entries.values():
            receipt.update(counter_view='evidence/other.png')
        cw.dump(filepath,entries)
        seed.approve(self.w,'face')

    def test_untracked_detail_and_bad_alignment(self):
        w=self.w
        packet=guided.packet(w,'face')
        entries=list(guided.comparison.profiles(packet))
        absent={key for key,item in packet['focus'].items() if 'absent' in item}
        self.assertEqual(absent,{'face.teeth','face.lowerlip','face.ink'})
        self.assertEqual({row[0] for row in entries},set(packet['focus'])-absent)
        proof=guided.comparison.remeasure(packet)
        self.assertIn('head.ear',proof['features'])
        self.assertTrue(absent.isdisjoint(proof['features']))
        source=entries[0][1]
        spec=source['method']
        detail=source['focus'][spec['focus']]
        pair={stage:dict(axis=spec['axis'],witness=[6,190],path=detail['path'],layer='ink',edge=detail['edge'])
              for stage in ('before','after')}
        sizes={'before':(900,300),'after':(900,300)}
        same=guided.comparison.compare(source,dict(remeasure=pair),sizes)
        self.assertIsNone(same['reading']['first_outside'])
        pair['after']['witness']=[15,185]
        with self.assertRaisesRegex(ValueError,'第三点'):
            guided.comparison.compare(source,dict(remeasure=pair),sizes)
        page=guided.plates.document(w,'face',packet).decode('utf8')
        self.assertEqual(page.count('data:image/png;base64,'),1)
        self.assertIn('<use href="#source-0"',page)

    def test_multiview_and_precision(self):
        maps=guided.session
        self.assertTrue(maps.three_view('请按三视图制作'))
        packet=dict(turnaround=maps.template())
        for i,name in enumerate(maps.ANGLES):
            center=82+i*158
            packet['turnaround'][name]=dict(source=seed.REF,axis=[[center,20],[center,193]],
                levels={str(j):[y,center-25,center+25] for j,y in enumerate((22,60,82,110,142,188))})
        maps.check_turnaround(self.w,packet,{seed.REF})
        page=maps.draw_page(self.w,('turnaround',packet),'INTERNAL',1,1)
        self.assertTrue(page.startswith(b'\x89PNG'))
        del packet['turnaround']['back']['levels']['3']
        with self.assertRaises(ValueError):
            maps.check_turnaround(self.w,packet,{seed.REF})
        face=guided.packet(self.w,'face')
        line=face['focus']['head.cheek.left']
        line['path']=line['path'][::2]
        with self.assertRaises(ValueError):
            maps.precision('face',face)

    def test_fake_exclusion(self):
        p=self.w/'plan.json'
        data=cw.read(p)
        data['scope']['body']=dict(exclude='省去制作',brief_constraint='合成流程单元测试')
        cw.dump(p,data)
        self.locked('prepare')

    def test_session_evidence_is_mandatory(self):
        accept_surveys(self.w)
        self.assertEqual(self.cli('next')['action'],'show-maps')
        self.locked('prepare')
        data=self.cli('show-maps','--phase','survey')
        self.assertEqual(self.cli('next')['action'],'record-show')
        self.locked('prepare')
        self.locked('record-show','--phase','survey','--packet',data['packet'],'--by',seed.LEAD,
                    '--shown','0','--message','no pictures')
        send_fixture(self.w,'survey')
        self.assertEqual(self.cli('next')['action'],'prepare')
        Path(data['required_images'][0]).write_bytes(b'replaced')
        self.locked('prepare')

    def test_revisit_claimed_absences(self):
        step=self.cli('next','face')
        self.assertEqual(step['action'],'review-survey')
        self.assertTrue(all(Path(f).is_file() for f in step['omissions']['open_images']))
        p=self.w/step['omissions']['workfile']
        doc=cw.read(p)
        self.assertIn('face.corner',doc['face.teeth']['near'])
        self.assertEqual(set(doc),{'face.teeth','face.ink','face.lowerlip'})
        args=('review-survey','face','--by',seed.REVIEWER,'--verdict','adopt','--finding','全项通过')
        self.locked(*args)
        for code,row in doc.items():
            row.update(state='not_drawn',observed=code+' 仅有刻度')
        doc['face.teeth']['observed']=doc['face.teeth']['claim']
        cw.dump(p,doc)
        self.locked(*args)
        doc['face.teeth'].update(observed='两角间是无填充的标尺线',state='visible')
        cw.dump(p,doc)
        self.locked(*args)
        doc['face.teeth']['state']='not_drawn'
        cw.dump(p,doc)
        self.cli(*args)
        doc['face.teeth']['observed']='改变了原有判定'
        cw.dump(p,doc)
        self.assertEqual(self.cli('next','face')['action'],'review-survey')
        doc['face.teeth']['near']=[]
        cw.dump(p,doc)
        self.locked(*args)
        Path(step['omissions']['open_images'][0]).write_bytes(b'changed')
        self.assertEqual(self.cli('next','face')['action'],'submit-survey')

    def test_prerequisites(self):
        w=self.w
        self.assertFalse((w/'staging').exists())
        self.assertEqual(self.cli('next')['action'],'review-survey')
        self.locked('prepare')
        self.locked('deliver')
        self.assertFalse((w/'release').exists())
        self.locked('review-survey','face','--by',seed.MAKER,'--verdict','adopt','--finding','测试')
        self.cli('review-survey','face','--by',seed.REVIEWER,'--verdict','reject','--finding','遮挡未标明')
        self.locked('prepare')
        task=self.cli('next','face')
        self.assertEqual(task['action'],'submit-survey')
        self.assertIn('遮挡未标明',task['instruction'])
        self.locked('submit-survey','face','--by',seed.MAKER)
        self.locked('review-survey','face','--by',seed.REVIEWER,'--verdict','adopt','--finding','原样改判')
        path=w/'observations/face.json'
        data=cw.read(path)
        data['focus']['face.teeth']['absent']='此处仅画标尺，未绘口腔与齿面'
        cw.dump(path,data)
        self.cli('submit-survey','face','--by',seed.MAKER)
        self.prepared()
        self.locked('inspect-model')
        self.locked('review-part','whole','--by',seed.REVIEWER)
        self.locked('check')
        self.locked('demo','--notified')
        self.assertFalse((w/'evidence/model.json').exists())
        make_forms(w)
        form(w,'face','reject')
        form(w,'body')
        self.locked('inspect-model')
        form(w,'face')
        self.cli('inspect-model')
        seed.review_data(w)
        self.locked('map','whole','--compare')
        self.locked('finish','--by',seed.LEAD,'--finding','测试')
        seed.approve(w,'face')
        self.locked('review-part','whole','--by',seed.REVIEWER)
        seed.approve(w,'body')
        rec=cw.read(w/'review.json')
        for row in rec['items']['whole']['after_widths']['shoulder']:
            row[2]+=14
        cw.dump(w/'review.json',rec)
        self.locked('review-part','whole','--by',seed.REVIEWER)
        self.assertFalse((w/'release').exists())

    def test_sealed_pair_and_feedback(self):
        state=self.reviewed()
        self.assertEqual(state['action'],'deliver')
        self.assertFalse(state['can_finish'])
        self.locked('verify-seal')
        self.locked('status')
        self.assertFalse((self.w/'release').exists())
        result=self.cli('deliver')
        self.assertTrue(result['can_deliver'])
        self.assertFalse(result['art_accepted'])
        card,bundle=map(Path,result['attachments'])
        self.assertEqual(bundle.stem,result['seal_id'])
        with ZipFile(bundle) as z:
            self.assertEqual(set(z.namelist()),set(release.MEMBERS+release.META))
            self.assertEqual(card.read_bytes(),z.read('completion.png'))
            self.assertNotIn(str(self.w),z.read('receipt.json').decode())
        self.assertTrue(self.cli('verify-package','--bundle',bundle)['package_intact'])
        for cmd in ('status','next','verify-seal'):
            state=self.cli(cmd)
            self.assertTrue(state['can_finish'])
            self.assertFalse(state['can_deliver'])
            self.assertNotIn('attachments',state)
        self.assertEqual(result,self.cli('deliver'))
        original=card.read_bytes()
        card.write_bytes(original[:-10])
        self.locked('deliver')
        card.write_bytes(original)
        self.assertTrue(self.cli('verify-seal')['verified'])
        raw=bundle.read_bytes()
        bundle.write_bytes(raw[:32])
        self.locked('deliver')
        self.locked('verify-package','--bundle',str(bundle))
        bundle.write_bytes(raw)
        self.cli('flag','face','--by','visitor','--focus','head.cheek.left','--finding','左外眶下方凸起')
        self.locked('verify-seal')
        self.locked('deliver')
        self.assertEqual(self.cli('next')['action'],'review-form')

    def test_model_change_and_stale_receipt(self):
        self.reviewed()
        w=self.w
        (w/'staging/character.blend').write_bytes(b'BLENDER'+b'0'*6000)
        self.locked('deliver')
        self.locked('verify-seal')
        self.assertEqual(self.cli('next')['action'],'inspect-form')
        cw.dump(w/'candidate.json',dict(can_finish=True,can_deliver=True))
        self.locked('deliver')
        self.assertFalse((w/'release').exists())

    def test_mutations(self):
        self.reviewed()
        w=self.w
        folder=cw.read(w/'evidence/forms.json')['folder']
        for name in (folder+'/face-near.png',folder+'/report.json','staging/character.glb',
                     'observations/first.md','survey-review/body.json','reviews/face.json',
                     'comparison/body.json','evidence/inspection.md','evidence/after.png'):
            with self.subTest(name=name):
                p=w/name
                original=p.read_bytes()
                p.write_bytes(b'changed')
                self.locked('deliver')
                p.write_bytes(original)
        self.assertFalse((w/'release').exists())
        with patch.object(release,'snapshot',side_effect=[release.snapshot(w),{}]):
            with self.assertRaises(ValueError):
                self.cli('deliver')
        self.assertFalse(list((w/'release').iterdir()))


if __name__=='__main__':
    unittest.main()
