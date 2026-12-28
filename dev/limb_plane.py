"""Report the signed bend and fit a two-link hinge in a shared rig frame.

All lengths use input units. Returns a suggestion. No joint is moved here.
"""
from __future__ import annotations
import argparse
import json
from math import acos, degrees, hypot, isfinite
from typing import Sequence

def _v(p: Sequence[float]):
    if len(p) != 3 or not all(isfinite(x) for x in p):
        raise ValueError("expected a finite 3D point")
    return tuple(float(x) for x in p)

def _diff(a, b):
    return tuple(x-y for x, y in zip(a,b))

def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def _perp(a,b):
    k=_dot(a,b)/_dot(b,b)
    return tuple(x-k*y for x,y in zip(a,b))

def inspect(a,b,c,axis=0):
    """The pin is the positive basis vector projected normal to the distal link."""
    if axis not in (0,1,2):
        raise ValueError("axis must be x, y or z")
    a,b,c=map(_v,(a,b,c))
    u,v,chord=_diff(b,a),_diff(c,b),_diff(c,a)
    scale=hypot(*chord)
    if min(scale,hypot(*u),hypot(*v)) <= 1e-10*max(scale,hypot(*u),hypot(*v)):
        raise ValueError("two different endpoints and an interior joint are required")
    residual=_perp(u,chord)
    if hypot(*residual)<scale*1e-7:
        raise ValueError("collinear joint needs a chosen bend direction")
    e=tuple(float(i==axis) for i in range(3))
    pin=_perp(e,v)
    if hypot(*pin)<1e-7:
        raise ValueError("axis parallel to lower link")
    error=_dot(pin,u)/(hypot(*pin)*hypot(*u))
    return dict(joint=b, offset=residual, lengths=(hypot(*u),hypot(*v)),
                hinge_error_deg=abs(90-degrees(acos(min(1.,max(-1.,error))))))

def propose(a,b,c,axis=0):
    """Keep other coordinates intact. Confirm the intended bend side separately."""
    a,b,c=map(_v,(a,b,c))
    before=inspect(a,b,c,axis)
    v,h=_diff(c,b),_diff(c,a)
    others=[j for j in range(3) if j!=axis]
    den=sum(v[j]*h[j] for j in others)
    if abs(den)<1e-8*hypot(*v)*hypot(*h):
        raise ValueError("ill-conditioned hinge, choose the hinge frame explicitly")
    new=list(b)
    new[axis]=c[axis]-h[axis]*sum(v[j]**2 for j in others)/den
    after=inspect(a,new,c,axis)
    return dict(before=before, after=after, shift=new[axis]-b[axis],
                same_bend_side=_dot(before['offset'],after['offset'])>0)

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('proximal','middle','distal'):
        ap.add_argument(k,type=float,nargs=3)
    ap.add_argument('--axis',choices=list('xyz'),default='x')
    ns=ap.parse_args()
    print(json.dumps(propose(ns.proximal,ns.middle,ns.distal,'xyz'.index(ns.axis)),
                     indent=2,allow_nan=False))
