"""Self-check for faces.py with made-up faces: no models, no GPU. Run: python test_faces.py"""
import sys, os
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, scratch
import faces, pipeline as P
try: import cv2
except ImportError: print("skipped: OpenCV is not installed"); sys.exit()
TMP=scratch.folder(); faces.TMP=TMP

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
# the finder misses faces that fill a large picture, so it looks at a smaller one; what it finds is measured in the large one
class Net:
    def setInputSize(self,size): self.size=size
    def detect(self,im): assert (im.shape[1],im.shape[0])==self.size; return 1,np.array([[self.size[0]*.25,10,self.size[0]*.5,60,*range(100,110),.9]],np.float32)
    def alignCrop(self,im,row): self.got=(im.shape[1],float(row[4]),float(row[14])); return im
    def feature(self,im): return np.ones(3)
net=Net(); faces.nets=lambda: (net,net)
for w,h,small in ((1664,960,832),(960,1664,480),(832,480,832),(640,640,640)):
    [(_,box)]=faces.find(np.zeros((h,w,3),np.uint8)); k=w/small; assert net.size[0]==small and np.allclose(box,(w*.25,10*k,w*.5,60*k)) and np.allclose(net.got,(w,100*k,.9)),(w,net.size,box,net.got)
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
# the new face passes for somebody else, or somebody else in the picture is no longer known: the first picture stays
asked.clear(); src=picture("lost",(400,200,40,(218,208,68))); drawn[:]=[src]; klein.colour=TOM; pic,l=faces.likest(draw,people); assert asked==["whole","face"] and pic==src and list(l)==["a"],(asked,l)
real=faces.who; box=(400,200,40,40); two={"a":(.3,box),"t":(.2,box)}; seen=[two,{"a":(.9,box),"x":(.9,box)},two]; faces.who=lambda *_: seen.pop(0)
drawn[:]=[src]; klein.colour=(218,208,68); assert faces.likest(draw,{**people,"x":tom})==(src,{"a":.3,"t":.2}) and not seen; faces.who=real
# a large stranger: the whole picture once more, and the better one stays
asked.clear(); bad,good=picture("bad",(300,100,150,TOM)),picture("good",(300,100,150,ADA)); drawn[:]=[bad,good]; assert faces.likest(draw,{"a":ada})[0]==good and asked==["whole"]*2
drawn[:]=[picture("bad1",(300,100,150,mix(ADA,TOM,.3))),bad]; first=drawn[0]; assert faces.likest(draw,{"a":ada})[0]==first
print("ok: who is who, close-ups, small faces, strangers")
