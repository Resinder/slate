"""Slate Studio — paint: a part of a picture that the user painted over is drawn anew. Everything else stays as it was, to the last pixel: the model draws the part and what is around it, and only the part is put back."""
import cv2, numpy as np
import pipeline as P

LEAST = 512    # pixels around a small part that the model sees and draws, so that it fits in
CELL = 16      # the model draws in squares of this size
SOFT = .012    # how wide the soft edge is, as a part of the longer side

# shortcut: the words were not tried on many real pictures. When too much is left of what stood there, or the patch stays blurred, change them here
OUT = "Image 1 has a smeared, blurred patch. Draw that patch sharp, as the plain surroundings going on through it, with the same light, texture and perspective. Nothing new stands there"
SAME = ". Keep everything else exactly as it is in image 1."

def read(f):
    im=cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_UNCHANGED)
    if im is None: raise ValueError("This file is not a picture Slate Studio can read.")
    return (im>>8).astype(np.uint8) if im.dtype==np.uint16 else im
def opened(src, mask):
    """The picture (BGR) and the painted part (0 or 255), as large as each other. mask: a picture that is white where it was painted and black elsewhere."""
    im,m=read(src),read(mask)
    if im.ndim==3 and im.shape[2]==4:
        if im[...,3].min()<255: raise ValueError("This picture has no background. Paint over it first, then take the background away.")
        im=im[...,:3].copy()
    if im.ndim==2: im=cv2.cvtColor(im,cv2.COLOR_GRAY2BGR)
    if m.ndim==3: m=cv2.cvtColor(m[...,:3].copy(),cv2.COLOR_BGR2GRAY)
    m=np.where(cv2.resize(m,(im.shape[1],im.shape[0]))>127,255,0).astype(np.uint8)
    if not m.any(): raise ValueError("Paint over the part that should change first.")
    return im,m

def around(m):
    """The part and as much again around it: x, y, width, height."""
    H,W=m.shape; x,y,w,h=cv2.boundingRect(m); bw,bh=2*w,2*h; bw,bh=min(W,max(bw,bh//2,LEAST)),min(H,max(bh,bw//2,LEAST))
    return max(0,min(W-bw,x+w//2-bw//2)),max(0,min(H-bh,y+h//2-bh//2)),bw,bh

def over(im, m, words, at):
    """Draw the part m of the picture im anew as the words say, or without words take out what stands there -> the picture. at: how the names of the files begin that this needs."""
    x,y,w,h=around(m); k=(1024*1024/(w*h))**.5; size=tuple(max(256,round(s*k/CELL)*CELL) for s in (w,h)); fit=lambda p,how: cv2.resize(p[y:y+h,x:x+w],size,interpolation=how)
    seen=fit(im,cv2.INTER_AREA if k<1 else cv2.INTER_CUBIC); part=cv2.dilate(fit(m,cv2.INTER_NEAREST),np.ones((2*CELL+1,2*CELL+1),np.uint8))  # a square more on each side: what is put back is new all through
    if not words: seen=cv2.inpaint(seen,part,5,cv2.INPAINT_TELEA)  # the model would draw what it sees there again
    files=[f"{at}_{n}.png" for n in ("seen","part")]
    for f,p in zip(files,(seen,part)): cv2.imencode(".png",p)[1].tofile(f)
    new=read(P.klein((words.rstrip(" .") or OUT)+SAME,files[:1],*size,part=files[1]))[...,:3]
    new=cv2.resize(new,(w,h),interpolation=cv2.INTER_AREA if k>1 else cv2.INTER_CUBIC)
    deep=cv2.distanceTransform(m,cv2.DIST_L2,5); a=np.clip(deep/max(1,min(deep.max()/2,SOFT*max(m.shape))),0,1)[y:y+h,x:x+w,None]  # the edge gets soft inwards: 0 wherever nobody painted
    out=im.copy(); was=im[y:y+h,x:x+w]; out[y:y+h,x:x+w]=(was+(new.astype(np.float32)-was)*a).round().astype(np.uint8); return out
