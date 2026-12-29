"""Locate narrow strokes inside a reviewer-declared clear image patch.

A line candidate needs coherent contrast on both flanks over several pixels.
The output only points to pixels. It does not classify anatomy or materials.
"""
def inspect(image,box):
    import numpy as np
    from scipy import ndimage
    if not isinstance(box,list) or len(box)!=4 or not all(type(n) is int for n in box):
        raise ValueError('留白框用原图整数 [左,上,右,下]')
    left,top,right,bottom=box
    if not (0<=left<right<=image.width and 0<=top<bottom<=image.height):
        raise ValueError('留白框越出画面')
    if min(right-left,bottom-top)<5:
        raise ValueError('留白框至少 5×5 原生像素才能读两侧，分辨率不足时说明限制')
    patch=np.asarray(image.crop(box).convert('RGBA'))
    light=patch[:,:,:3]@np.array([.2126,.7152,.0722],dtype=np.float32)
    opaque=patch[:,:,3]==255
    lows=np.zeros_like(light)
    highs=np.zeros_like(light)
    for axis in (0,1):
        values=light if axis else light.T
        solid=opaque if axis else opaque.T
        lo=lows if axis else lows.T
        hi=highs if axis else highs.T
        valid=solid.copy()
        for radius in range(1,min(6,(values.shape[0]+1)//2)):
            core=slice(radius,-radius)
            valid[core]&=solid[:-2*radius]&solid[2*radius:]
            a,b=values[:-2*radius],values[2*radius:]
            base=values[core]
            diff=np.abs(a-b)
            for result,response in ((lo,np.minimum(a,b)-base),(hi,base-np.maximum(a,b))):
                keep=valid[core] & (response>=16) & (diff<=np.maximum(20,response))
                np.maximum(result[core],response,out=result[core],where=keep)
    hits=[]
    for polarity,strength in (('dark',lows),('light',highs)):
        labels,_=ndimage.label(strength>0,structure=np.ones((3,3),dtype=bool))
        for idx,(sy,sx) in enumerate(ndimage.find_objects(labels),1):
            width,height=sx.stop-sx.start,sy.stop-sy.start
            if max(width,height)<3:
                continue
            mask=labels[sy,sx]==idx
            scores=np.where(mask,strength[sy,sx],0)
            y,x=map(int,np.unravel_index(scores.argmax(),scores.shape))
            hits.append(dict(tone=polarity,box=[left+sx.start,top+sy.start,left+sx.stop,top+sy.stop],
                             peak=[left+sx.start+x,top+sy.start+y],pixels=int(mask.sum()),
                             contrast=round(float(scores[y,x]),1)))
    hits.sort(key=lambda h:(-h['pixels'],-h['contrast'],h['peak']))
    return dict(box=box,opaque=int(opaque.sum()),count=len(hits),candidates=hits[:12])
