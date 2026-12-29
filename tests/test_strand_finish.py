"""The last segment can change without moving the already approved section."""
import unittest
import numpy as np
from dev.lock_children import branch,example
from dev.strand_finish import finish


class Finish(unittest.TestCase):
    def setUp(self):
        guide,weights,knots=example()
        self.child=branch(guide,knots,outward=(0,-1,0),weights=weights)
        self.rings=self.child.rings
        self.target=self.rings[-1].mean(axis=0)+[2,0,-1]

    def test_protected_sections_face_indices_and_nonzero_end(self):
        old=self.rings.copy()
        fixed=finish(old,self.target,start=21,tip_scale=.04)
        np.testing.assert_array_equal(old,self.child.rings)
        np.testing.assert_array_equal(old[:22],fixed[:22])
        self.assertEqual(old.shape,fixed.shape)
        self.assertEqual(len(self.child.weights),len(fixed))
        self.assertEqual(max(max(face) for face in self.child.faces),len(fixed.reshape(-1,3))-1)
        centers=fixed.mean(1)
        np.testing.assert_allclose(centers[-1],self.target)
        radius=np.linalg.norm(fixed[21:]-centers[21:,None,:],axis=2)
        self.assertTrue(np.all(np.diff(radius,axis=0)<0))
        np.testing.assert_allclose(radius[-1],radius[0]*.04)
        self.assertGreater(radius.min(),0)
        distances=np.linalg.norm(np.diff(centers[21:],axis=0),axis=1)
        self.assertLess(distances.max()/distances.min(),1.01)

    def test_pointing_straight_does_not_spin_ring(self):
        rings=np.array([[[x,y,z] for x,y in ((1,0),(0,1),(-1,0),(0,-1))] for z in range(10)])
        p=finish(rings,[0,0,10],start=3,direction=[0,0,1])
        self.assertTrue(np.all(p[:,0,0]>0))
        np.testing.assert_allclose(p[:,0,1],0)
        p=finish(rings,[.5,-1,10],start=3,direction=[.5,0,1])
        normals=np.cross(p[:,0]-p[:,2],p[:,1]-p[:,3])
        np.testing.assert_allclose(normals[-1]/normals[-1,-1],[.5,0,1],atol=1.e-7)

    def test_backtracking_is_not_a_normal_finish(self):
        for settings in [dict(start=0),dict(start=len(self.rings)-2),dict(start=21,tip_scale=0),
                         dict(start=21,direction=[0,0,1]),dict(start=21,direction=[0,0,0])]:
            with self.assertRaises(ValueError):
                finish(self.rings,self.target,**settings)
        with self.assertRaises(ValueError):
            finish(self.rings,self.rings[16].mean(0),start=21)
        with self.assertRaises(ValueError):
            finish(self.rings,[1,2,float('nan')],start=21)

    def test_reject_inner_fold_and_bad_section(self):
        rings=np.array([[[x,y,z] for x,y in ((2,0),(0,2),(-2,0),(0,-2))] for z in range(10)],float)
        with self.assertRaisesRegex(ValueError,'folds'):
            finish(rings,[.1,0,3.1],start=3)
        rings[3,:,0]=0
        with self.assertRaisesRegex(ValueError,'degenerate'):
            finish(rings,[0,0,10],start=3)
