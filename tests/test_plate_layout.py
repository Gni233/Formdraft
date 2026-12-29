"""Lock scale, source row correspondence, and station identity on every plate."""
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from dev import session_plates as plates


def views(raw):
    sheet={}
    for i,name in enumerate(plates.ANGLES):
        ratio=1 if raw else i+1
        x=(i+1)*111
        y0=12+3*i
        h=110*ratio
        width=(98,21,87)[i]*ratio
        sheet[name]=dict(source='sheet' if raw else name,axis=[[x,y0],[x,y0+h]],
                         levels={'neck':[y0+30*ratio,x-width,x+width],
                                 'floor':[y0+h+1,x-1,x+3]})
    return sheet


def ratio(b):
    l,t,r,d=b
    return min(540/(r-l),1140/(d-t))


class Layout(unittest.TestCase):
    def test_one_sheet_equal_row_and_equal_scale(self):
        sheet=views(True)
        boxes=plates.common_boxes(sheet)
        front=boxes['front']
        for k,rect in boxes.items():
            self.assertAlmostEqual(ratio(rect),ratio(front))
            self.assertAlmostEqual(rect[1],front[1])
            for y,l,r in sheet[k]['levels'].values():
                self.assertTrue(rect[0]<l<r<rect[2] and rect[1]<y<rect[3])

    def test_three_sources_fit_same_reference_height_without_stretch(self):
        sheet=views(False)
        boxes=plates.common_boxes(sheet)
        front=boxes['front']
        for i,k in enumerate(plates.ANGLES):
            rect=boxes[k]
            z=ratio(rect)
            self.assertAlmostEqual(z*(i+1),ratio(front))
            self.assertAlmostEqual(z*(sheet[k]['axis'][0][1]-rect[1]),
                                   ratio(front)*(sheet['front']['axis'][0][1]-front[1]))
            self.assertAlmostEqual((rect[2]-rect[0])/(rect[3]-rect[1]),540/1140)

    def test_stations_stay_with_same_hand_across_all_three_columns(self):
        pts=[[150,20],[15,90],[170,82],[18,20],[30,40],[161,40]]
        shifted=[[150,18],[10,130],[193,98],[14,17],[20,42],[171,37]]
        groups=plates.two_sides('body.palm',{'path':pts},[shifted])
        self.assertEqual([ids for ids,_ in groups],[[1,3,4],[0,2,5]])
        self.assertAlmostEqual(ratio(groups[0][1]),ratio(groups[1][1]))
        for ids,(l,t,r,b) in groups:
            for path in (pts,shifted):
                for i in ids:
                    x,y=path[i]
                    self.assertTrue(l<x<r and t<y<b)
        self.assertIsNone(plates.two_sides('body.palm',dict(path=pts,kind='curve')))
        self.assertIsNone(plates.two_sides('body.thumb',dict(path=pts[:3])))
        self.assertIsNone(plates.two_sides('body.palm',dict(path=[[5,8],[14,9],[23,9],[35,12]])))

    def test_label_shows_same_station_when_peak_switches_sides(self):
        pts=[[35,33],[40,55],[148,65],[160,53]]
        meta=dict(focus='body.thumb',axis=[[10,7],[150,7]],
                  uncertainty_px=1,landmarks=['a','b','c','d'])
        packet=dict(method=meta,focus={'body.thumb':dict(path=pts,source='ref')})
        re=dict(before=dict(path=[[27,33],*pts[1:]],axis=meta['axis']),
                after=dict(path=[*pts[:-1],[163,57]],axis=meta['axis']))
        row=('hands','body.thumb',packet,dict(before='before',after='after',remeasure=re))
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            for i,filename in enumerate(('ref','before','after')):
                Image.new('RGB',(200,100),(100,100+i,100)).save(base/filename,'PNG')
            with patch.object(plates.g,'evidence',side_effect=lambda _,name:base/name), \
                 patch.object(plates.g,'pic',return_value=(200,100)), \
                 patch.object(plates,'text',wraps=plates.text) as labels:
                png=plates.draw_page(base,('comparison',[row]),'EXAMPLE',1,1)
            self.assertTrue(png.startswith(b'\x89PNG'))
            titles=[call.args[3] for call in labels.call_args_list]
            self.assertTrue(any('#4' in t and '0.00   →   5.00 px' in t for t in titles))
            self.assertFalse(any('8.00   →   5.00 px' in t for t in titles))
