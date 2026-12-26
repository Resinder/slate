"""Slate Studio — faces: how much a person in a picture looks like their own picture, and what can be done when it is not enough.
Finding and comparing is done on the processor by two small models that may be used for ads (YuNet and SFace, through OpenCV).
Without OpenCV or the models everything here is off, and scenes are drawn as they come."""
import functools, tempfile, threading
from pathlib import Path
import numpy as np
import models
import pipeline as P
from config import MODELS, MODEL_SETS
try: import cv2
except ImportError: cv2 = None

SAME = 0.363        # from this on SFace takes two faces for one person (cosine; from its makers)
STRANGER = 0.2      # the same person in dark, coloured light can score as low as this; below it people see somebody else
LIKELY = 0.3        # good enough for somebody seen from the side in the dark
FAINT = 0.1         # below this it is probably somebody else in the picture
SMALL = (28, 64)    # pixels: narrower faces come out wrong when they are redrawn, wider ones lose their expression
SEEN = 832          # pixels: YuNet gets the picture this large at most. It was made for faces up to about 300 wide, and above 500 it hardly knows them
REDRAW = ("Replace the face of the person in image 1 with the face of the person in image 2. Same head pose, same expression, "
          "same lighting, same background, same film look.")
TMP = Path(tempfile.gettempdir())
lock = threading.Lock()  # the detector keeps the size of the picture between two calls

def ready(): return cv2 is not None and models.has("faces")

@functools.cache
def nets():
    find,compare=(np.fromfile(MODELS/folder/Path(p).name,np.uint8) for s in MODEL_SETS if s["id"]=="faces" for _,p,folder,_ in s["files"])
    return cv2.FaceDetectorYN.create("onnx",find,np.empty(0,np.uint8),(320,320),0.6), cv2.FaceRecognizerSF.create("onnx",compare,np.empty(0,np.uint8))

def read(p): return cv2.imdecode(np.fromfile(p,np.uint8),cv2.IMREAD_COLOR)  # OpenCV itself cannot open paths with ü or ş in them
def write(im, name): f=TMP/f"slate_face_{name}.png"; cv2.imencode(".png",im)[1].tofile(f); return f

def find(im):
    """The faces in a picture, the largest first: [(what makes it recognisable, (x, y, width, height))]"""
    with lock:
        look,compare=nets(); k=min(1,SEEN/max(im.shape[:2])); small=cv2.resize(im,None,fx=k,fy=k,interpolation=cv2.INTER_AREA) if k<1 else im
        look.setInputSize((small.shape[1],small.shape[0])); _,rows=look.detect(small)
        if rows is not None: rows[:,:14]/=k  # the box and the points; the last number is how sure it is
        return [(compare.feature(compare.alignCrop(im,r)).copy(),tuple(map(float,r[:4]))) for r in sorted([] if rows is None else rows,key=lambda r:-r[2]*r[3])]

def alike(a, b): return float(np.dot(a.ravel(),b.ravel())/(np.linalg.norm(a)*np.linalg.norm(b)))

@functools.lru_cache(256)
def known(pic):
    """The face in a cast member's picture, or None. A changed picture always gets a new name."""
    return next(iter(find(read(pic))),None)

def square(im, box, size):
    """The square around a face, size times as large, inside the picture: x, y, side"""
    H,W=im.shape[:2]; x,y,w,h=box; side=int(min(max(w,h)*size,H,W))
    return int(np.clip(x+w/2-side/2,0,W-side)), int(np.clip(y+h/2-side/2,0,H-side)), side
def cut(im, box, size): x,y,n=square(im,box,size); return im[y:y+n,x:x+n]

def close_up(pic):
    """A file with only the face of a cast member's picture, or None. With it as another reference the face comes out much closer."""
    k=known(pic); return k and write(cut(read(pic),k[1],2.2),Path(pic).stem)

def who(people, seen):
    """Whose face is which: {person: (likeness, box)}. The surest pairs first; a face belongs to one person only."""
    pairs=sorted(((alike(k[0],f),p,n) for p,pic in people.items() if (k:=known(pic)) for n,(f,_) in enumerate(seen)),reverse=True); got={}; taken=set()
    for score,p,n in pairs:
        if p not in got and n not in taken: got[p]=(score,seen[n][1]); taken.add(n)
    return got

def at(im, point, reach, pic):
    """How much the largest face within reach of this point looks like the person's own picture; 0 when there is none."""
    k=known(pic); part=cut(im,(point[0]-reach,point[1]-reach,2*reach,2*reach),1); part=cv2.resize(part,(640,640),interpolation=cv2.INTER_CUBIC)  # enlarged: small faces from the side are missed otherwise
    return 1. if not k else max((alike(k[0],f) for f,_ in find(part)[:1]),default=0.)

def redrawn(im, box, pic):
    """The picture with this one face drawn anew, large, after the person's own, and set back with a soft edge."""
    x,y,n=square(im,box,2.6); part=im[y:y+n,x:x+n]
    new=read(P.klein(REDRAW,[write(cv2.resize(part,(512,512),interpolation=cv2.INTER_LANCZOS4),"part"),close_up(pic)],512,512))
    new=cv2.resize(new,(n,n),interpolation=cv2.INTER_AREA); edge=max(2,round(n*.11)); m=np.zeros((n,n),np.float32); m[edge:-edge,edge:-edge]=1
    m=cv2.GaussianBlur(m,(0,0),edge/2)[...,None]; out=im.copy(); out[y:y+n,x:x+n]=np.rint(new*m+part*(1-m)).astype(np.uint8); return out

def likest(draw, people):
    """Draw a picture and make sure of the faces -> its file, {person: likeness}. people: {person: their picture}.
    Small faces are drawn anew one by one; when a larger one is a stranger's, the whole picture is drawn once more."""
    pic=draw()
    if not people: return pic,{}
    im=read(pic); got=who(people,find(im)); changed=False
    for p in [p for p,(score,box) in got.items() if FAINT<=score<SAME and SMALL[0]<=box[2]<SMALL[1]]:
        score,box=got[p]; new=redrawn(im,box,people[p]); then=who(people,find(new)); light=cut(im,box,1).mean()
        if then.keys()>=got.keys() and then[p][0]>score and abs(cut(new,box,1).mean()-light)<=light*.15: im,got,changed=new,then,True
    if changed: pic=write(im,"done")
    if any(score<STRANGER and box[2]>=SMALL[1] for score,box in got.values()):
        other=draw(); then=who(people,find(read(other)))
        if sum(s for s,_ in then.values())>sum(s for s,_ in got.values()): pic,got=other,then
    return pic,{p:round(s,2) for p,(s,_) in got.items()}
