"""Synthetic reference measurements, without a particular character or source image."""
import copy
import unittest
from PIL import Image, ImageDraw
from dev import side_profile as side,fringe,hair_flow as flow,crown_scan as scan
from dev import native_forms as native


class Profile(unittest.TestCase):
    def sample(self,facing='left'):
        sign=-1 if facing=='left' else 1
        path=[[80+sign*x,10+10*i] for i,x in enumerate([0,4,10,15,16,15,10,6,0])]
        return dict(path=path,arc=dict(layer='cloth'),
                    profile=dict(facing=facing,extent='full',upper='chest',lower='seam',support='fabric only'))

    def test_pose_drift_is_not_local_volume(self):
        for facing in ('left','right'):
            src=self.sample(facing)
            move=[[x+6,y] for x,y in src['path']]
            r=side.compare(src,dict(before=src['path'],after=move),1.)
            self.assertEqual(r['events'],[])
            s=r['after']
            self.assertEqual(len(s['rows']),7)
            self.assertEqual(s['near_px'],20)
            self.assertTrue(all(row['shape_dx']==0 for row in s['rows']))
            self.assertEqual(s['rows'][3]['fixed_y_dx'],-6 if facing=='left' else 6)
            self.assertEqual(s['rows'][3]['projection_px'],16)

    def test_side_profile_loss_and_unknown_segments(self):
        src=self.sample()
        line=copy.deepcopy(src['path'])
        for i in (3,4,5):
            line[i][0]+=2
        r=side.compare(src,dict(before=src['path'],after=line),1.)
        self.assertTrue(r['events'][0]['sustained'])
        with self.assertRaises(ValueError):
            side.read(src,line[::2],1.)
        src['profile']['extent']='fragment'
        with self.assertRaises(ValueError):
            side.read(src,line,1.)
        src['occlusion']='trim covers the end'
        self.assertNotIn('near_px',side.read(src,line,1.))
        self.assertIsNone(side.cut([[1,0],[2,2],[0,2],[3,5]],2))
        self.assertIsNone(side.cut([[1,0],[4,3],[0,1],[0,6]],2))
        self.assertIsNone(side.run_at_front([[1,0],[5,1],[2,2],[5,3],[1,4]],1,1)['near_px'])


def fringe_sample():
    return dict(source='front.png',
                path=[[20,10],[40,10],[28,26],[36,26],[32,36],[23,20],
                      [10,18],[20,18],[13,32],[18,32]],
                fringe=dict(strands={'A':dict(cuts=[[1,2],[3,4]],tip=5,split=6)},
                            windows={'brow':[[7,8],[9,10]]},light='ribbon',occlusion=''))


class Forelocks(unittest.TestCase):
    def test_inventory_includes_each_visible_tip(self):
        e=fringe_sample()
        a=dict(kind='tip',fringe=True,path=[[25,18],[30,24],[32,36]])
        p=dict(method=dict(uncertainty_px=1),focus={fringe.FRONT:e,'hair.lock':dict(source='front.png')},
               locks=dict(views=dict(front=dict(track='hair.lock',items={'A':a}))))
        fringe.inventory(p,False)
        with self.assertRaises(ValueError):
            fringe.inventory(p,True)
        a['path'][-1][0]+=5
        with self.assertRaises(ValueError):
            fringe.inventory(p,False)
        a['fringe']=False
        with self.assertRaises(ValueError):
            fringe.inventory(p,False)

    def test_heading_changes_without_width_change(self):
        e=fringe_sample()
        after=copy.deepcopy(e['path'])
        after[4]=[39,36]
        reading=fringe.compare(e,dict(before=e['path'],after=after),1.)
        self.assertIn('heading_deg',reading['events'][0]['changes'])
        self.assertEqual(reading['after']['strands']['A']['widths_px'],[20,8])
        after[9]=[13,32]
        changed=fringe.compare(e,dict(before=e['path'],after=after),1.)
        self.assertEqual(changed['events'][-1]['region'],'windows')
        e['fringe']['strands']['A']['cuts'].reverse()
        with self.assertRaisesRegex(ValueError,'近梢'):
            fringe.read(e,e['path'],1.)

    def test_missing_split_and_hidden_window(self):
        e=fringe_sample()
        s=e['fringe']['strands']['A']
        del s['split']
        with self.assertRaises(ValueError):
            fringe.read(e,e['path'],1)
        s['limit']='root hidden under the top tuft'
        e['fringe']['windows']={}
        with self.assertRaises(ValueError):
            fringe.read(e,e['path'][:5],1)
        e['fringe']['occlusion']='one single continuous edge'
        info=fringe.read(e,e['path'][:5],1)
        self.assertIsNone(info['strands']['A']['split_length_px'])

    def test_fringe_depth_is_not_the_silhouette(self):
        def wall(y):
            return [[-1,y],[1,y]]
        def shell(a,b):
            return [wall(a),wall(b)]
        surface=[wall(0)]
        spec={'A':shell(-12,-10),'B':shell(-6,-4)}
        bits={'A':True,'B':True}
        r=native.depth_layers(surface,spec,bits,0)
        self.assertEqual([r[key] for key in ('span','occupied','between','clearance','overlap','beyond')],
                         [12,4,4,4,0,0])
        spec['B']=shell(-11,1)
        r=native.depth_layers(surface,spec,bits,0)
        self.assertEqual([r[k] for k in ('occupied','between','overlap','beyond')],[12,0,1,1])
        bits['B']=False
        r=native.depth_layers(surface,spec,bits,0)
        self.assertNotIn('occupied',r)
        self.assertTrue(r['surfaces'])
        self.assertNotIn('span',native.depth_layers(surface,spec,bits,2))

    def test_duplicate_selection(self):
        sel=dict(levels=[1,2,3],rays=[-1,0,1],parts={'A':dict(object='fringe')})
        native.fringe_config(sel)
        sel['parts']['B']=dict(object='fringe')
        with self.assertRaises(ValueError):
            native.fringe_config(sel)


def crown():
    rows=[]
    path=[]
    for i in range(7):
        j=len(path)+1
        y=10+i*6
        path.extend([[14-i,y],[82+i,y],[32,y]])
        rows.append(dict(left=j,right=j+1,A=j+2))
    return dict(path=path,source='source.png',bands=dict(rows=rows,lines={'A':'top to temple'},visibility='both sides'))


def crown_image(second=False):
    im=Image.new('RGBA',(96,72),(130,165,221,255))
    draw=ImageDraw.Draw(im)
    draw.line([(32,4),(32,60)],fill=(18,35,60,255),width=2)
    if second:
        draw.line([(51,4),(51,60)],fill=(22,27,73,255),width=2)
    return im


def check_crown(src,line,extra=None):
    samples={phase:dict(path=pts,extra_lines={}) for phase,pts in (('before',src['path']),('after',line))}
    if extra is not None:
        samples['after']['extra_lines']=extra
    aligned={k:s['path'] for k,s in samples.items()}
    return flow.compare(src,aligned,1,samples,dict.fromkeys(samples,(96,72)),
                        dict.fromkeys(samples,[1,0,0,1,0,0]))

class Crown(unittest.TestCase):
    def test_wider_crown_can_hide_inside_individual_point_tolerances(self):
        e=crown()
        line=copy.deepcopy(e['path'])
        for i in (0,3,6):
            line[i][0]-=.9
            line[i+1][0]+=.9
        rows=check_crown(e,line)
        self.assertEqual(len(rows['events']),1)
        self.assertEqual(rows['events'][0]['width_delta_px'][:3],[1.8]*3)
        line[2][1]+=4
        self.assertTrue(any('同高' in r['check'] for r in check_crown(e,line)['events']))
        extra={'B':dict(owner='ink shell',path=[[38,5],[39,11],[40,14]])}
        self.assertTrue(check_crown(e,e['path'],extra)['events'])
        with self.assertRaises(ValueError):
            flow.extras({},(96,72))

    def test_sparse_and_unlabelled_lines(self):
        e=crown()
        e['bands']['rows']=e['bands']['rows'][:3]
        with self.assertRaises(ValueError):
            flow.read(e,e['path'][:9],1)
        e=crown()
        e['bands']['lines']={}
        with self.assertRaises(ValueError):
            flow.read(e,e['path'],1)

    def test_scan_finds_extra_even_if_author_declares_none(self):
        e=crown()
        result=check_crown(e,e['path'])
        self.assertFalse(result['events'])
        row=dict(flow=result,images={'before':'old.png','after':'new.png'},uncertainty_px=1)
        samples=dict.fromkeys(('before','after'),dict(path=e['path']))
        scan.record(row,e,samples,lambda path:crown_image(path=='new.png'))
        sensed=result['sampled']
        self.assertEqual(scan.runs(sensed['reference']),[])
        self.assertEqual(len(scan.runs(sensed['after'])[0]),7)
        self.assertEqual(result['events'][0]['phase'],'after')
        with self.assertRaises(ValueError):
            scan.reviewed(e,sensed['after'])
        e['bands']['readings']={'R01-07':dict(kind='ink',evidence='ends without a split',action='check shell')}
        self.assertIn('R01-07',scan.reviewed(e,sensed['after']))
        with self.assertRaises(ValueError):
            scan.reviewed(e,sensed['reference'])

    def test_open_side_and_transparency_do_not_invent_strokes(self):
        e=crown()
        rows=flow.read(e,e['path'],1)
        blank=Image.new('RGBA',(96,72),(116,141,199,255))
        draw=ImageDraw.Draw(blank)
        draw.line([(45,3),(45,68)],fill=(0,0,0,0),width=3)
        self.assertFalse(any(r['hits'] for r in scan.sweep(blank,rows,rows,1)))
        del rows[0]['points']['left']
        self.assertIsNone(scan.sweep(crown_image(True),rows,rows,1)[0])
