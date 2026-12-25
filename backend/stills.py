"""Slate Studio — stills: how large the pictures of a film are drawn. At the size of the video (832×480) a face or a hand gets too few
pixels to come out right, so they are drawn at 1 to 2 megapixels in the film's shape and kept like that; only the video model gets them smaller."""
import math, os, time

MP = float(os.getenv("SLATE_STILL_MP") or 1.6)  # megapixels; 0: as large as the film, as it was before
NEAR = (.8, 1.25)  # how far from that a picture may be for a better shape
TOOK = 0  # seconds the last picture took, for the estimate

class Full(RuntimeError): """The memory of the graphics card is too small for what was asked."""

def size(w, h, mp=None):
    """The size to draw a picture of w×h at: nearly the same shape, in steps of 16, never smaller than asked. mp: the megapixels the model was taught on, when it draws well only there."""
    mp=min(mp or MP,MP)
    if w*h>=NEAR[0]*mp*1e6: return w,h
    wide=(mp*1e6*w/h)**.5; sizes=[(W,round(W*h/w/16)*16) for W in range(round(wide*.85)//16*16,round(wide*1.15),16)]
    return min((s for s in sizes if NEAR[0]<=s[0]*s[1]/mp/1e6<=NEAR[1]),key=lambda s:(round(abs(math.log(s[0]*h/s[1]/w)),3),abs(s[0]*s[1]/1e6-mp)))

def large(draw, w, h, mp=None):
    """What draw(width, height) gives at the large size, or at w×h when the card has too little memory for that."""
    global TOOK
    big=size(w,h,mp); t0=time.monotonic()
    try: pic=draw(*big)
    except Full as e:
        if big==(w,h): raise
        print("drawn smaller:",e); t0=time.monotonic(); pic=draw(w,h)
    TOOK=time.monotonic()-t0; return pic

def seconds(small):
    """About how long a picture takes: like the last one, else a guess from what one of 832×480 takes. shortcut: twice that was not measured; the first picture puts it right."""
    return TOOK or small*(2 if MP else 1)
