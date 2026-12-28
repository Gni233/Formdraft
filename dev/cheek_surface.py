"""Construct the front cheek sheet from smooth silhouette guides. Standard library.
Y negative in front, Z up. Local X and forward depths use a common origin and unit.
Each of four Bezier handles (upper to lower) carries a fan of tangent distances
from medial/front (90 deg) to lateral (0 deg), then the side's forward depth.
Use only on one convex cross-section region. No mesh or character is embedded.
"""
from math import cos,sin,radians,isfinite
import argparse,json
from pathlib import Path

def mix(a,b,t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))

def bezier(row,t):
    q=row
    while len(q)>1:
        q=[mix(a,b,t) for a,b in zip(q,q[1:])]
    return q[0]

class Cheek:
    def __init__(self,angles,handles,z_top,z_bottom):
        a=list(map(float,angles))
        if len(a)<3 or a[0]!=90 or a[-1]!=0 or not all(u>v for u,v in zip(a,a[1:])):
            raise ValueError("Use distinct tangent angles from 90 down to 0, including an oblique.")
        if len(handles)!=4 or not isfinite(z_top-z_bottom) or z_top<=z_bottom:
            raise ValueError("Use four control rows and decreasing height.")
        self.a=a
        self.z0,self.z1=z_top,z_bottom
        self.axes=[(0.,1.)]+[(cos(radians(t)),sin(radians(t))) for t in a[1:-1]]+[(1.,0.)]
        self.rows=[self._controls(r) for r in handles]
        self.columns=list(zip(*self.rows))
        self.count=len(a)-1

    def _controls(self,row):
        r=list(map(float,row))
        if len(r)!=len(self.a)+1 or not all(map(isfinite,r)):
            raise ValueError("Give one signed support per angle and a final side depth.")
        # Adjacent tangents intersect at a control point, not on the skin.
        corners=[]
        for i,((u,v),(p,q)) in enumerate(zip(self.axes,self.axes[1:])):
            det=u*q-v*p
            corners.append(((r[i]*q-r[i+1]*v)/det,(u*r[i+1]-p*r[i])/det))
        polygon=[(0.,r[0]),*corners,(r[-2],r[-1])]
        for i,((x,y),(X,Y)) in enumerate(zip(polygon,polygon[1:])):
            u,v=self.axes[i]
            if (X-x)*v-(Y-y)*u<=1.e-12:
                raise ValueError(f"Reconsider the tangent order around {self.a[i]} deg. Check the view owner, scale or tilt. Do not auto-clamp.")
        return polygon

    def section(self,h):
        if not 0<=h<=1:raise ValueError("h outside cheek span")
        p=[bezier(r,h) for r in self.columns]
        knots=[p[0]]+[mix(a,b,.5) for a,b in zip(p[1:-2],p[2:-1])]+[p[-1]]
        return [(a,c,b) for a,c,b in zip(knots,p[1:-1],knots[1:])]

    def point(self,u,h):
        """u in [-1,1] from left edge to right edge. h in [0,1] at each row."""
        if not -1<=u<=1:raise ValueError("u outside half-sheet")
        t=abs(u)*self.count
        j=min(int(t),self.count-1)
        x,p=bezier(self.section(h)[j],t-j)
        return (-x if u<0 else x,-p,self.z0+h*(self.z1-self.z0))

    def front_y(self,x,z):
        """Sample the under-surface for a port or feature, without changing X or Z."""
        h=(self.z0-z)/(self.z0-self.z1)
        segs=self.section(h)
        if abs(x)>segs[-1][-1][0]+1e-11:raise ValueError("x outside sheet")
        seg=next((s for s in segs if abs(x)<=s[-1][0]),segs[-1])
        lo,hi=0.,1.
        for _ in range(36):
            m=(lo+hi)/2
            if bezier(seg,m)[0]<abs(x):lo=m
            else:hi=m
        return -bezier(seg,(lo+hi)/2)[1]

    def grid(self,steps=10,layers=36):
        if min(steps,layers)<1:raise ValueError("positive samples required")
        n=self.count*steps
        w=2*n+1
        vertices=[self.point(i/n,j/layers) for j in range(layers+1) for i in range(-n,n+1)]
        quads=[]
        for j in range(layers):
            for i in range(w-1):
                k=j*w+i
                quads.append((k,k+w,k+w+1,k+1))
        return vertices,quads

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('guides',type=Path)
    p.add_argument('output',type=Path,help="New OBJ half-open surface, axes unchanged")
    a=p.parse_args()
    surface=Cheek(**json.loads(a.guides.read_text(encoding='utf-8-sig')))
    vertices,faces=surface.grid()
    with a.output.open('x',encoding='ascii') as f:
        f.write('# Cheek study, +Z up, -Y forward, unit as provided\n')
        for v in vertices:f.write('v %.11g %.11g %.11g\n'%v)
        for face in faces:f.write('f %d %d %d %d\n'%tuple(i+1 for i in face))
    print(a.output,len(vertices),'vertices',len(faces),'quads')
if __name__=='__main__':main()
