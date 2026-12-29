"""Study routing and exact scale-specific evidence."""
import unittest
from copy import deepcopy

from dev import coverage as c, assignments


def packet():
    p=dict(focus={'body.palm':dict(source='a',path=[[2,1],[4,7],[2,10]])},
           coverage=c.template())
    p['coverage'].update(use='100 px 仍在掌缘看见指间负形',related={'body.palm':['body.thumb']},
        limits=[dict(ids=['body.forearm','body.web','body.fingers','body.nail'],state='hidden',why='画面只给手套一角')])
    for i,k in enumerate(c.SCALES):
        p['coverage'][k]=dict(focus='body.palm',station=i+1,look=k+' 在掌缘的位置',
                             near=dict(focus='body.palm',station=(i+1)%3+1))
    return p


class Coverage(unittest.TestCase):
    def test_all_cards_have_real_owners(self):
        self.assertGreater(len(c.catalogue()),200)
        topics=set(assignments.TASKS)|set(assignments.EXTRAS)
        self.assertEqual(set(c.catalogue()),set().union(*(set(c.inventory(k)) for k in topics)))
        self.assertIn('body.calf',c.inventory('body'))
        self.assertIn('eye.gaze',c.inventory('expression'))
        self.assertIn('tether',assignments.propose('挎包'))
        self.assertIn('eyewear',assignments.propose('护目镜'))

    def test_missed_context_duplicate_and_invisible_anchor(self):
        p=packet()
        self.assertEqual(c.survey('hands',p)['missing'],{})
        p['coverage']['limits'][0]['ids'].remove('body.nail')
        self.assertIn('body.nail',c.classify('hands',p)['missing'])
        with self.assertRaisesRegex(ValueError,'body.nail'):
            c.survey('hands',p)
        p=packet()
        p['coverage']['limits'][0]['ids'].append('body.thumb')
        with self.assertRaisesRegex(ValueError,'重复'):
            c.survey('hands',p)
        p=packet()
        p['focus']['body.palm']['absent']='hidden'
        with self.assertRaisesRegex(ValueError,'实际可量'):
            c.survey('hands',p)
        p=packet()
        p['coverage']['detail']['station']=1
        with self.assertRaisesRegex(ValueError,'不同'):
            c.survey('hands',p)

    def test_evidence_tied_to_original_landmark(self):
        p=packet()
        r=dict(revisit={k:k+' 位置可辨' for k in c.revisit()},answers={'body.palm':dict(proof='proof.png')})
        data={'body.palm':dict(stations=['edge','wrist','end'],images={'after':'latest.png'})}
        info=c.checked('hands',p,r,data)
        self.assertEqual(info['traces']['joint']['measurement'],'wrist')
        self.assertEqual(info['traces']['detail']['images']['after'],'latest.png')
        r['revisit']['use']=p['coverage']['use']
        with self.assertRaisesRegex(ValueError,'照抄'):
            c.checked('hands',p,r,data)

    def test_tight_crop_can_hide_a_missing_shoe(self):
        p=packet()
        p['focus']['body.ratio']=deepcopy(p['focus']['body.palm'])
        p.update(width_source='a',widths=dict(height=98,shoulder=[[20,2,35]],waist=[[50,4,33]],lower=[[86,2,38]]))
        p['coverage']['frame']=[0,0,40,100]
        c.frame(p,(100,100))
        p['coverage']['frame']=[0,0,40,80]
        with self.assertRaisesRegex(ValueError,'高度'):
            c.frame(p,(100,100))
        p['coverage']['frame']=[0,0,37,100]
        with self.assertRaisesRegex(ValueError,'站'):
            c.frame(p,(100,100))
