"""Self-check for faces.py with made-up faces: no models, no GPU. Run: python test_faces.py"""
import sys, os, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import faces, pipeline as P
try: import cv2
except ImportError: print("skipped: OpenCV is not installed"); sys.exit()
TMP=Path(tempfile.mkdtemp()); faces.TMP=TMP

# a "face" is a square of one colour on grey: its colour is what makes it recognisable
ADA,TOM=(200,40,40),(40,40,200)
def mix(a, b, k): return tuple(round(x*k+y*(1-k)) for x,y in zip(a,b))
def picture(name, *marks, size=(480,832)):
    im=np.full((*size,3),128,np.uint8)
    for x,y,w,c in marks: im[y:y+w,x:x+w]=c
    f=TMP/f"{name}.png"; cv2.imencode(".png",im)[1].tofile(f); return f
def find(im):
    m=(np.abs(im.astype(int)-128).max(2)>25).astype(np.uint8); n,_,st,_=cv2.connectedComponentsWithStats(m); r=[]
    for x,y,w,h,_ in st[1:]:
        if w>8: r.append((im[y+h//2,x+w//2].astype(float)-128,(float(x),float(y),float(w),float(h))))
    return sorted(r,key=lambda t:-t[1][2])
faces.find=find
ada,tom=picture("ada_ü",(300,100,150,ADA)),picture("tom",(300,100,150,TOM)); people={"a":ada,"t":tom}

# whose face is which: each face once, the surest pair first; a place without a face is nobody
got=faces.who(people,find(faces.read(picture("two",(100,100,80,TOM),(500,100,90,ADA))))); assert got["a"][1][0]==500 and got["t"][1][0]==100 and got["a"][0]>.99
assert list(faces.who(people,find(faces.read(picture("one",(100,100,80,TOM))))))==["t"] and faces.who({"x":picture("empty")},find(faces.read(tom)))=={}

# the close-up is the face and a little around it, also at the edge of the picture
assert faces.read(faces.close_up(ada)).shape==(330,330,3) and faces.close_up(picture("nobody")) is None
assert faces.square(np.zeros((100,200,3)),(190,0,10,10),4)==(160,0,40) and faces.square(np.zeros((100,200,3)),(50,50,90,90),4)[2]==100

drawn=[]; asked=[]
def draw(): asked.append("whole"); return drawn.pop(0)
def klein(prompt, refs, w, h):
    asked.append("face"); im=faces.read(refs[0]); im[np.abs(im.astype(int)-128).max(2)>25]=klein.colour; f=TMP/f"k{len(asked)}.png"; cv2.imencode(".png",im)[1].tofile(f); return f
P.klein=klein
like=lambda c: faces.alike(np.array(c,float)-128,np.array(ADA,float)-128)
faint=next(c for k in range(100) if .22<like(c:=mix(ADA,TOM,k/100))<.35)

# nobody to look for: drawn once, not measured
drawn[:]=[tom]; assert faces.likest(draw,{})==(tom,{}) and asked==["whole"]
# a small face that is not close enough is drawn anew, and only that face changes
asked.clear(); drawn[:]=[picture("small",(400,200,40,faint))]; klein.colour=ADA; pic,l=faces.likest(draw,{"a":ada}); im=faces.read(pic)
assert asked==["whole","face"] and l["a"]>.9 and (im[220,420]==ADA).all() and (im[50,50]==128).all(),(asked,l)
# it is thrown away when it is no better, or much brighter
for colour in (faint,(255,60,60)):
    asked.clear(); src=picture("small2",(400,200,40,faint)); drawn[:]=[src]; klein.colour=colour; pic,l=faces.likest(draw,{"a":ada}); assert asked==["whole","face"] and pic==src and l["a"]<.363,(colour,l)
# a large stranger: the whole picture once more, and the better one stays
asked.clear(); bad,good=picture("bad",(300,100,150,TOM)),picture("good",(300,100,150,ADA)); drawn[:]=[bad,good]; assert faces.likest(draw,{"a":ada})[0]==good and asked==["whole"]*2
drawn[:]=[picture("bad1",(300,100,150,mix(ADA,TOM,.3))),bad]; first=drawn[0]; assert faces.likest(draw,{"a":ada})[0]==first
print("ok: who is who, close-ups, small faces, strangers")
