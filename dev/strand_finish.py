"""Finish a flowing lock without inserting another branch or changing indices.

This is for the last continuous, tapering segment only. Hairs with a designed
return need an explicit guide through that return before using this operation.
"""
import numpy as np


def _direction(value):
    v=np.asarray(value,dtype=float)
    if v.shape!=(3,) or not np.isfinite(v).all() or np.linalg.norm(v)<=1.e-10:
        raise ValueError("supply a finite, nonzero direction in the guide frame")
    return v/np.linalg.norm(v)


def _transport(points,a,b):
    """Minimum rotation between unit tangents, including parallel tangents."""
    c=float(a@b)
    if c<=0:
        raise ValueError("section turns past a right angle, use a longer guide")
    cross=np.cross(a,b)
    skew=np.cross(cross,points)
    return points+skew+np.cross(cross,skew)/(1.+c)


def finish(rings,tip,*,start,direction=None,tip_scale=.035):
    """Return a new array with the same shape, winding and station order.

    start is the last protected section (zero based), not a normalized arc
    coordinate. tip is the new last ring centre, direction is the optional
    exit tangent. tip_scale is relative to the start ring, not to the old cap.
    Faces and existing vertex data stay on their original indices. Review
    weights, normals, clearance and the outline again after moving the vertices.
    """
    p=np.asarray(rings,dtype=float)
    if (p.ndim!=3 or p.shape[2]!=3 or p.shape[1]<3 or not np.isfinite(p).all()
            or type(start) is not int or not 1<=start<=len(p)-4):
        raise ValueError("need finite xyz rings, a preceding section and at least three downstream rings")
    if type(tip_scale) not in (int,float) or not 0.<tip_scale<1.:
        raise ValueError("end at a smaller, nonzero ring")
    anchor=p[start].mean(axis=0)
    offsets=p[start]-anchor
    upstream=p[start-1].mean(axis=0)
    incoming=_direction(anchor-upstream)
    goal=np.asarray(tip,dtype=float)
    if goal.shape!=(3,) or not np.isfinite(goal).all():
        raise ValueError("tip is a 3D point")
    chord=goal-anchor
    forward=_direction(chord)
    end=forward if direction is None else _direction(direction)
    if min(incoming@forward,end@forward)<=0.:
        raise ValueError("reversing tip, preserve the return with a separate guide station")
    area=np.cross(offsets,np.roll(offsets,-1,axis=0)).sum(axis=0)
    if abs(area@incoming)<=1.e-8*np.max(np.sum(offsets*offsets,axis=1)):
        raise ValueError("degenerate section or columns are not in perimeter order")

    length=np.linalg.norm(chord)
    a=anchor
    b=anchor+incoming*(length/3)
    c=goal-end*(length/3)
    d=goal

    def bezier(t):
        t=t[:,None]
        v=1.-t
        return (v**3*a+3.*v*v*t*b+3.*v*t*t*c+t**3*d,
                v*v*(b-a)+2.*v*t*(c-b)+t*t*(d-c))

    count=len(p)-start
    grid=np.linspace(0.,1.,max(129,8*count))
    trace,_=bezier(grid)
    arc=np.r_[0.,np.linalg.norm(np.diff(trace,axis=0),axis=1).cumsum()]
    # Subdivide by length so a fast turn does not starve the tip of sections.
    u=np.linspace(0.,1.,count)
    centers,velocity=bezier(np.interp(u,arc/arc[-1],grid))
    # Continue a measured taper when possible. A widening upstream section
    # starts with a level shoulder. Limit both slopes to stay monotone.
    ratio=np.linalg.norm(p[start-1]-upstream)/np.linalg.norm(offsets)
    initial=(ratio-1.)*arc[-1]/(np.linalg.norm(anchor-upstream)*(1.-tip_scale))
    slope=min(2.,max(0.,initial))
    taper=slope*u*(1.-u)**2+u*u*(2.-u)
    scale=1.-(1.-tip_scale)*taper
    out=p.copy()
    previous=incoming
    for i in range(1,count):
        current=_direction(velocity[i])
        offsets=_transport(offsets,previous,current)
        ring=centers[i]+offsets*scale[i]
        along=centers[i]-centers[i-1]
        if np.any((ring-out[start+i-1])@along<=0):
            raise ValueError("inner edge folds over. Lengthen the segment or reduce the requested turn")
        out[start+i]=ring
        previous=current
    return out
