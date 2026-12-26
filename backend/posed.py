"""Slate Studio — a pose from a photo: how the person in a picture holds their body, as limb directions for the stage.
Two small models on the processor (MediaPipe's, through OpenCV, free for ads): one finds people, one gives 33 points of a body in space."""
import functools, math, threading
from pathlib import Path
import cv2, numpy as np
import models, stage
from config import MODELS, MODEL_SETS

MAYBE, SURE = .3, .5  # the finder may guess; what the reader is not sure of is no person, or a joint outside the picture
lock = threading.Lock()  # a net works for one at a time

@functools.cache
def nets(): return [cv2.dnn.readNetFromONNX(np.fromfile(MODELS/folder/Path(p).name,np.uint8)) for s in MODEL_SETS if s["id"]=="pose" for _,p,folder,_ in s["files"]]
def run(net, blob): net.setInput(blob); return net.forward(net.getUnconnectedOutLayersNames())
# where the finder looks: the middles of the fields of three grids, in shares of the picture
SPOTS = np.concatenate([np.repeat(np.stack(np.meshgrid(*[(np.arange(n)+.5)/n]*2),-1).reshape(-1,2),k,0) for n,k in ((28,2),(14,2),(7,6))])

def people(im):
    """[(middle of the hips, a point as far from it as the body reaches)] in pixels, the largest first."""
    h,w=im.shape[:2]; n=max(h,w); x,y=(n-w)//2,(n-h)//2
    square=cv2.copyMakeBorder(im,y,n-h-y,x,n-w-x,cv2.BORDER_CONSTANT); where,sure=run(nets()[0],cv2.dnn.blobFromImage(square,1/127.5,(224,224),(127.5,)*3,swapRB=True))
    sure=1/(1+np.exp(-np.clip(sure[0,:,0],-50,50))); p=where[0]/224; box=np.c_[p[:,:2]+SPOTS-p[:,2:4]/2,p[:,2:4]]*n; at=(p[:,4:8].reshape(-1,2,2)+SPOTS[:,None])*n-(x,y)
    return sorted((at[i] for i in np.ravel(cv2.dnn.NMSBoxes(box.tolist(),sure.astype(float).tolist(),MAYBE,.3)).astype(int)),key=lambda a:-np.linalg.norm(a[1]-a[0]))

def look(im, mid, far):
    """One look at a person: how sure, the 33 points in metres around the hips (x to the right of the picture, y up, z toward the camera), which of them are in the picture, and where to look better."""
    r=np.linalg.norm(far-mid)*1.25; a=math.atan2(far[0]-mid[0],mid[1]-far[1]); c,s=math.cos(a),math.sin(a); k=r/128
    M=np.array([[c*k,-s*k,mid[0]-128*k*(c-s)],[s*k,c*k,mid[1]-128*k*(s+c)]]); part=cv2.warpAffine(im,M,(256,256),flags=cv2.INTER_AREA|cv2.WARP_INVERSE_MAP)
    out={o.size:o.ravel() for o in run(nets()[1],cv2.cvtColor(part,cv2.COLOR_BGR2RGB)[None].astype(np.float32)/255)}
    marks=out[195].reshape(39,5); P=out[117].reshape(39,3)[:33]*(1,-1,-1); P[:,:2]=P[:,:2]@np.array([[c,-s],[s,c]])
    return out[1][0],P,marks[:33,4]>math.log(SURE/(1-SURE)),marks[33:35,:2]@M[:,:2].T+M[:,2]

def read(im):
    """{pose, limbs, turn} of the largest person: every limb that is in the picture, the pose of the list that is closest, and the turn to the camera. None without anybody.
    shortcut: one person; several at once when somebody asks for a whole group from one photo."""
    with lock:
        for mid,far in people(im)[:3]:
            sure,P,here,better=look(im,mid,far)
            if sure>=SURE: sure,P,here,_=look(im,*better)  # the second look is centred on what the first one saw
            if sure>=SURE and here[[11,12]].all(): break
        else: return None
    hips=here[[23,24]].all(); side=P[23]-P[24] if hips else P[11]-P[12]; turn=math.degrees(math.atan2(-side[2],side[0])); back=stage.ry(-turn); d=lambda a,b: back@(P[b]-P[a]); chest=d(12,11); limbs={}
    if hips: limbs={"spine":(d(23,11)+d(24,12)).tolist(),"twist":math.degrees(math.atan2(-chest[2],chest[0]))}
    for s,n in (("l",0),("r",1)):
        for k,a,b in (("arm",11,13),("fore",13,15),("hand",15,19),("thigh",23,25),("shin",25,27),("foot",27,31)):
            if here[a+n] and here[b+n]: limbs[s+k]=d(a+n,b+n).tolist()
    pose=stage.nearest(limbs); a=stage.POSES[pose].get("hips",0)  # a photo is read from the hips; a pose may turn its own
    return {"pose":pose,"limbs":stage.turned(limbs,a) if hips else limbs,"turn":round(turn-a if hips else turn)}
