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
        self.assertEqual({row[0] for row in entries},set(packet['focus']))
        proof=guided.comparison.remeasure(packet)
        self.assertIn('head.ear',proof['features'])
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
