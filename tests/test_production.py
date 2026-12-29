"""Construction reports and public-size data plates, using synthetic observations."""
from copy import deepcopy
from io import BytesIO
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin
from dev import guided, locks, paired_eyes as eyes, linework, detail_plates
from dev import session_plates as sp, native_forms
from test_linework import plan, board, review


LEVEL = [[70,60],[166,60],[100,64],[136,64],[48,55],[188,55]]
AXIS = [[118,14],[118,126]]
TARGETS = dict.fromkeys(eyes.PAIRS,0)
GRID=dict(brow=[[59,37],[174,39]],nose=[[119,72]],mouth=[[100,90],[136,90]],
          chin=[[118,126]],cheek=[[34,75],[205,75]])
IDENTITY = [1,0,0,1,0,0]


class EyePairs(unittest.TestCase):
    def test_facial_rows_keep_missing_landmarks_unknown(self):
        t=dict(path=LEVEL,grid=deepcopy(GRID))
        t['grid']['brow'][1]={'hidden':'fringe covers this brow'}
        result=eyes.grid(t,AXIS,(236,140))
        self.assertIsNone(result['brow']['rise'])
        self.assertEqual(result['nose']['points'],[[1,58]])
        t['grid']['mouth'].reverse()
        with self.assertRaisesRegex(ValueError,'左右|画左'):
            eyes.grid(t,AXIS,(236,140))

    def test_canted_art_has_a_separate_construction(self):
        a = .12
        def roll(pt):
            x,y=pt
            return [math.cos(a)*x-math.sin(a)*y,math.sin(a)*x+math.cos(a)*y]
        pts=list(map(roll,LEVEL))
        axis=list(map(roll,AXIS))
        result=eyes.measure(pts,axis,TARGETS,neutral=True)
        self.assertGreater(abs(result['pupil']['screen_rise']),10)
        eyes.checked(result,'upright')
        pts[3][1]+=3
        with self.assertRaisesRegex(ValueError,'内眦'):
            eyes.checked(eyes.measure(pts,axis,TARGETS),'bad inner')
        proposal=eyes.construction(pts,axis,TARGETS)
        corrected=sum([proposal[k] for k in eyes.PAIRS],[])
        eyes.checked(eyes.measure(corrected,axis,TARGETS),'fixed')
        for pair,src in zip(eyes.pairs(corrected).values(),eyes.pairs(pts).values()):
            for i in (0,1):
                self.assertAlmostEqual(sum(x[i] for x in pair),sum(x[i] for x in src))
        with self.assertRaisesRegex(ValueError,'次序'):
            eyes.measure(LEVEL[::-1],AXIS,TARGETS)

    def test_reject_single_moved_canthus_and_unjustified_exception(self):
        spec=eyes.policy()
        spec.update(roll_evidence='independent axis',neutral_construction='one shared plane')
        eyes.validate(spec,'portrait')
        face=dict(bounds=[[0,0,0],[236,50,140]],eye_z=80)
        data={k:[[x,20,140-y] for x,y in pair] for k,pair in eyes.pairs(LEVEL).items()}
        eyes.checked(eyes.native(data,face,spec),'cold open')
        data['outer'][0][-1]+=2
        with self.assertRaisesRegex(ValueError,'外眦'):
            eyes.checked(eyes.native(data,face,spec),'cold open')
        spec.update(mode='intentional',brief_quote='portrait')
        with self.assertRaisesRegex(ValueError,'委托'):
            eyes.validate(spec,'portrait')
        spec.update(brief_quote='明确的不等高眼位')
        spec['target_deg']['outer']=math.degrees(math.atan2(-2,140))
        eyes.validate(spec,'保留明确的不等高眼位')
        eyes.checked(eyes.native(data,face,spec),'custom')


def inventory(three=False):
    spec=locks.template(three)
    spec.update(style='layered',construction='lift on the guide',separation='split end and hook')
    packet=dict(locks=spec,focus={})
    for i,(angle,sel) in enumerate(spec['views'].items()):
        sel.update(coverage='one guide, a child and a gap',items={
            'main':dict(kind='guide',path=[[50,15],[44,42],[65,42],[58,80],[70,102]]),
            'child':dict(kind='tip',parent='main',path=[[56,30],[73,60],[82,93]]),
            'hook':dict(kind='hook',parent='main',path=[[57,40],[77,52],[87,61],[81,66]]),
            'window':dict(kind='gap',parent='main',path=[[61,81],[73,81]])})
        for obj in sel['items'].values():
            for v in obj['path']:
                v[0]+=60*i
        packet['focus'][sel['track']]=dict(source='inputs/lines.png',path=sel['items']['main']['path'])
    return packet


def recheck(p):
    check=locks.remeasure(p['locks'])
    for v,group in p['locks']['views'].items():
        for raw in check['views'][v].values():
            for key,row in group['items'].items():
                raw[key]=deepcopy(row['path'])
    return dict(locks=check)


class LockInventory(unittest.TestCase):
    def test_three_views_cannot_alias(self):
        p=inventory(True)
        table=locks.survey(p,lambda _: (236,140),True)
        self.assertEqual(set(table),set(locks.VIEWS))
        self.assertTrue(0<table['front']['items']['child']['root']['on_guide']<1)
        v=p['locks']['views']
        v['side']['items']=v['front']['items']
        with self.assertRaisesRegex(ValueError,'另一视角'):
            locks.survey(p,lambda _: (236,140),True)
        del v['side']
        with self.assertRaisesRegex(ValueError,'视角'):
            locks.survey(p,lambda _: (236,140),True)

    def test_silent_tip_merge_and_reversed_hook(self):
        p=inventory()
        r=recheck(p)
        profile=dict(uncertainty_px=1,matrices=dict(before=IDENTITY,after=IDENTITY),
                     images=dict(before='old',after='new'))
        def score():
            locks.compare(p,r,{'hair.lock':profile},lambda _: (236,140))
            return profile['locks']
        self.assertEqual(score()['events'],[])
        self.assertEqual(score()['blockers'],[])
        after=r['locks']['views']['front']['after']
        after['child'][-1]=[70,102]
        after['window'][-1]=[62,81]
        after['hook'][-1]=[89,52]
        changed=score()
        self.assertEqual(len(changed['blockers']),2)
        self.assertTrue(any('hook_deg' in d for d in changed['events']))
        del after['hook']
        with self.assertRaisesRegex(ValueError,'原编号'):
            score()


def topics():
    hair=inventory(True)
    hair['focus']['hair.crown']=dict(path=[[20,15],[65,15],[16,20],[69,20],[12,25],[73,25]],
        bands=dict(rows=[dict(left=1,right=2),dict(left=3,right=4),dict(left=5,right=6)],
                   lines={},visibility='visible'),extra_lines={})
    hair['focus']['hair.fringe']=dict(path=[[50,40],[72,40],[61,78],[72,78],[82,93],[73,60],
                                            [45,65],[48,65],[48,90],[54,90]],
        fringe=dict(strands={'child':dict(cuts=[[1,2],[3,4]],tip=5,split=6)},
                    windows={'brow':[[7,8],[9,10]]},light='flat ink'))
    bust=dict(path=[[100,20],[96,30],[92,40],[88,50],[86,60],[87,70],[89,80],[93,90],[97,100]],
              arc=dict(layer='cloth'),profile=dict(facing='left',extent='full',upper='top',
                                                    lower='seam',support='cloth only'))
    eye={'eye.axis':dict(path=LEVEL,alignment=eyes.policy(),grid=GRID)}
    cheeks={'face.corner':dict(path=[[73,100],[83,95],[95,94],[106,95],[112,100]]),
            'face.teeth':dict(path=[[73,100],[112,100],[83,97],[106,97],[95,96]],
                              detail=dict(mode='sliver',evidence='one row'))}
    for side,sign in [('left',-1),('right',1)]:
        eye['eye.lateral.'+side]=dict(detail=dict(mode='band',evidence='three sections'),
            path=[[118+sign*x,y] for x,y in [(60,50),(54,52),(52,57),(54,51),(60,51),
                                              (54,53),(58,53),(53,55),(55,55)]])
        for kind in ('eye.fissure.','eye.lower.'):
            eye[kind+side]=dict(arc={},path=[[118+sign*x,50+y] for x,y in ((12,10),(18,8),(46,5),(50,6),(58,8))],
                                lid=dict(spans=[dict(kind='line',stations=[1,3]),dict(kind='gap',stations=[3,4]),
                                                dict(kind='uncertain',stations=[4,5])]))
        cheeks['head.cheek.'+side]=dict(arc={},edge=dict(kind='ink_inner',probes=[
            [1,[118+40*sign,64],[118+44*sign,64],[118+47*sign,64]]]),
            path=[[118+sign*x,y] for x,y in ((44,64),(43,69),(35,76),(24,86),(11,93),(0,95))])
    packets={'eyes':dict(focus=eye),'face':dict(focus=cheeks),'hair':hair,
             'body':dict(focus={'body.bust.front':bust}),'whole':dict(linework=plan())}
    reviews={'whole':dict(linework=review(packets['whole']['linework']))}
    for topic,record in list(packets.items())[:-1]:
        main=next(iter(record['focus']))
        record['method']=dict(focus=main,axis=AXIS,uncertainty_px=1)
        r=reviews[topic]=recheck(record) if topic=='hair' else {}
        r.update(before='old.png',after='new.png',remeasure=dict(features={},arcs={}))
        for key,entry in record['focus'].items():
            entry['source']='inputs/lines.png'
            phases=dict.fromkeys(('before','after'),dict(entry,axis=AXIS))
            if key==main:
                r['remeasure'].update(phases)
            else:
                r['remeasure']['arcs' if 'arc' in entry else 'features'][key]=phases
    return packets,reviews


class Plates(unittest.TestCase):
    def test_show_source_and_three_way(self):
        packets,reviews=topics()
        with TemporaryDirectory() as tmp, patch.object(guided,'sources',return_value=({'inputs/lines.png':'test'},[])):
            w=Path(tmp)
            (w/'inputs').mkdir()
            for file in ['inputs/lines.png','old.png','new.png','native.png','glb.png']:
                board().save(w/file)
            # Isolate plotting from the separate GLB identity checks.
            with patch.object(guided,'stroke_report',side_effect=lambda w,p,r:
                    linework.compare(p['linework'],r['linework'],lambda _:board()) if r
                    else linework.survey(p['linework'],lambda _:board())):
                for bundle in ({},reviews):
                    pages=list(detail_plates.pages(packets,bundle))
                    self.assertEqual({x[0] for x in pages},set(detail_plates.TITLES))
                    for i,row in enumerate(pages,1):
                        out=sp.draw_page(w,row,'synthetic',i,len(pages))
                        with Image.open(BytesIO(out)) as im:
                            self.assertGreater(im.width,1600)
                            im.verify()

    def test_line_hint_and_local_png_metadata(self):
        hints=linework.locate(board(),[28.5,42],width=30,direction=0)
        self.assertAlmostEqual(hints[0]['width_px'],6)
        self.assertEqual(linework.locate(board(),[28.5,42],width=30,kind='light'),[])
        meta=PngImagePlugin.PngInfo()
        meta.add_text('source','private source')
        meta.add_itxt('notes','private note')
        buf=BytesIO()
        board().save(buf,format='PNG',pnginfo=meta)
        raw=native_forms.png_without_stamps(buf.getvalue())
        self.assertNotIn(b'private',raw)
        with Image.open(BytesIO(raw)) as im:
            self.assertEqual(im.tobytes(),board().tobytes())
