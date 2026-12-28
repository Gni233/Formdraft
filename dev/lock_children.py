"""Secondary ribbon locks from ordered, nearly elliptical cross sections.

All dimensions in the caller's units. No Blender dependency. A branch is a
separate closed ribbon, not a topology change to its guide. It may meet or
partly enter its parent. Check the live intersections in the actual outfit.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Child:
    rings: np.ndarray        # (stations, columns, 3)
    faces: list
    s: np.ndarray            # normalized arc position on the parent
    weights: object          # one normalized dictionary per station or None
    anchors: np.ndarray      # sampled points on the parent, before offset


def _unit(a):
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    if np.any(n <= 1.e-10):
        raise ValueError("ambiguous frame or zero tangent")
    return a / n


def _inside(stations, s):
    hi = np.searchsorted(stations, s, side="right").clip(1, len(stations) - 1)
    return hi - 1, hi, (s - stations[hi - 1]) / (stations[hi] - stations[hi - 1])


def weights_at(stations, profiles, s):
    """Interpolate parent weights, preserving discontinuous changes in bone sets."""
    stations = np.asarray(stations, dtype=float)
    query = np.atleast_1d(np.asarray(s, dtype=float))
    if (stations.ndim != 1 or len(stations) != len(profiles) or len(profiles) < 2
            or not np.isfinite(stations).all() or np.any(np.diff(stations) <= 0.)
            or query.ndim != 1 or not np.isfinite(query).all()
            or np.any((query < stations[0]) | (query > stations[-1]))):
        raise ValueError("invalid weight interval")
    rows = []
    for profile in profiles:
        if not profile or not all(isinstance(k, str) and k for k in profile):
            raise ValueError("expected named bone weights")
        v = np.asarray(list(profile.values()), float)
        if not np.isfinite(v).all() or (v < 0.).any() or v.sum() <= 0.:
            raise ValueError("negative, nonfinite or empty weights")
        rows.append({k: float(x / v.sum()) for k, x in profile.items()})
    result = []
    for a, b, f in zip(*_inside(stations, query)):
        mix = {k: rows[a].get(k, 0.) * (1.-f) + rows[b].get(k, 0.) * f
               for k in sorted(rows[a].keys() | rows[b].keys())}
        result.append({k: float(w) for k,w in mix.items() if w > 0.})
    return result


def _smooth_knots(knots, steps):
    # Shape-preserving cubic interpolation: no negative radii from overshoot.
    k = np.asarray(knots, dtype=float)
    if k.ndim != 2 or k.shape[1] != 6 or len(k) < 2 or not np.isfinite(k).all():
        raise ValueError("each key needs arc, across, lift, flare, width, thickness")
    if (k[0,0] < 0. or k[-1,0] > 1. or np.any(np.diff(k[:,0]) <= 1.e-9)
            or np.any(abs(k[:,1]) >= 1.) or np.any(k[:,4:] <= 0.)):
        raise ValueError("require increasing arc within [0,1], abs(across)<1 and positive radii")
    t, y = k[:,0], k[:,1:]
    slopes = np.diff(y, axis=0) / np.diff(t)[:,None]
    m = np.vstack([slopes[0], .5*(slopes[:-1]+slopes[1:]), slopes[-1]])
    for i in range(1,len(y)-1):
        a,b = slopes[i-1], slopes[i]
        bound = 2.*np.minimum(np.abs(a),np.abs(b))
        m[i] = np.where(a*b <= 0.,0.,np.clip(m[i],-bound,bound))
    # Preserve control stations exactly when an even sample falls close by.
    uniform = np.linspace(t[0], t[-1], steps)
    idx = np.searchsorted(t, uniform).clip(1, len(t)-1)
    distance = np.minimum(np.abs(uniform-t[idx-1]), np.abs(uniform-t[idx]))
    s = np.sort(np.r_[t, uniform[distance > 1.e-9]])
    if np.any(np.diff(s) <= 1.e-9):
        raise ValueError("arc stations too close to resolve")
    s[-1] = t[-1]
    i,j,u = _inside(t,s)
    u = u[:,None]
    d = u*u*(3.-2.*u)
    z = (1.-d)*y[i] + d*y[j] + ((t[j]-t[i])[:,None]*u*(1.-u))*((1.-u)*m[i]-u*m[j])
    return s,z


def branch(rings, knots, *, outward, steps=32, columns=10, weights=None):
    """Follow a lock. Width starts at column 0, depth at one quarter turn.

    Each knot is (normalized_parent_arc, across, lift, flare, half_width,
    half_thickness). Across is a fraction of parent half-width, the three
    offsets and radii use the guide's coordinate units. The outward vector
    selects the visible half once, so it cannot jump on a returning tip.
    Supply one weight dictionary per parent ring, not per output vertex.
    """
    p = np.asarray(rings, dtype=float)
    if (p.ndim!=3 or p.shape[0]<3 or p.shape[1]<6 or p.shape[1]%2
            or p.shape[2]!=3 or not np.isfinite(p).all()):
        raise ValueError("expected at least 3 finite rings with an even number of columns >=6")
    hint = np.asarray(outward,dtype=float)
    if hint.shape!=(3,) or not np.isfinite(hint).all():
        raise ValueError("expected an outward direction")
    if not (isinstance(steps,int) and isinstance(columns,int) and steps>=4 and columns>=6 and columns%2==0):
        raise ValueError("require four or more stations and six or more even columns")
    center = p.mean(axis=1)
    chord = np.linalg.norm(np.diff(center,axis=0),axis=1)
    if np.any(chord<=1.e-9):
        raise ValueError("degenerate guide segment")
    parent = np.r_[0.,chord.cumsum()]/chord.sum()
    parent[-1]=1.
    s,k = _smooth_knots(knots,steps)
    u,lift,flare,w,h = k.T
    i,j,v = _inside(parent,s)
    q = p[i]*(1.-v[:,None,None])+p[j]*v[:,None,None]
    n = p.shape[1]
    width = _unit(q[:,0]-q[:,n//2])
    # In e.g. a 10-column ring, the depth axis lies between two
    # columns. Picking either one leaks width into each generation.
    left = n // 4
    right = (n + 3) // 4
    depth = _unit((q[:,left] - q[:,left+n//2]) +
                  (q[:,right] - q[:,right+n//2]))
    vote = depth @ _unit(hint)
    if np.max(np.abs(vote))<.015:
        raise ValueError("outward direction parallel to the width, choose a visible side")
    side = np.sign(vote[np.argmax(np.abs(vote))])
    angle = (side*np.arccos(u))%(2.*np.pi)
    pos = angle*n/(2.*np.pi)
    col = np.floor(pos).astype(int)
    part = (pos-col)[:,None]
    rows = np.arange(len(s))
    anchors=q[rows,col%n]*(1.-part)+q[rows,(col+1)%n]*part
    trace=anchors+side*lift[:,None]*depth+flare[:,None]*width
    tangent=_unit(np.gradient(trace,s,axis=0))
    if np.any((tangent[1:]*tangent[:-1]).sum(1)<-.25):
        raise ValueError("guide folded back, revise the flare or turns")
    frame=_unit(width-tangent*np.sum(width*tangent,axis=1)[:,None])
    if np.any((frame[1:]*frame[:-1]).sum(1)<0.):
        raise ValueError("width flips on this interval, reorient parent sections")
    normal=np.cross(tangent,frame)
    phase=np.arange(columns)*2.*np.pi/columns
    r=(trace[:,None,:]+frame[:,None,:]*(w[:,None]*np.cos(phase))[...,None]
       +normal[:,None,:]*(h[:,None]*np.sin(phase))[...,None])
    base=np.arange(columns*(len(s)-1))
    edge=base+1-(base%columns==columns-1)*columns
    faces=np.stack([base,edge,edge+columns,base+columns],axis=1).tolist()
    faces += [list(range(columns-1,-1,-1)), list(range(len(base),len(base)+columns))]
    bind=weights_at(parent,weights,s) if weights is not None else None
    return Child(r,faces,s,bind,anchors)


def example():
    """Independent procedural guide: shallow S, nonuniform station spacing."""
    s=np.array([0.,.08,.18,.35,.61,.78,.93,1.])
    q=np.arange(16)*np.pi/8.
    center=np.column_stack([18.*np.sin(s*4.3),3.*s,-95.*s])
    p=np.repeat(center[:,None,:],16,axis=1)
    p[:,:,0]+=np.cos(q)[None,:]*(9.-7.*s[:,None])
    p[:,:,1]+=np.sin(q)[None,:]*(5.-4.6*s[:,None])
    pins=[{'temple':1.-t,'tip':t} for t in s]
    return p,pins,[[.05,.31,-.4,0.,.12,.04],[.36,.50,.0,.1,1.7,.5],
                   [.66,.63,.30,.7,1.25,.44],[.96,.83,1.84,4.6,.036,.03]]


if __name__=='__main__':
    p,w,k=example()
    a=branch(p,k,outward=(0,-1,0),weights=w)
    print(f"Child {a.rings.shape}, {len(a.faces)} faces, tip weights {a.weights[-1]}")
