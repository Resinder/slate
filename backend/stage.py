"""The stage of a scene: who stands where, in which pose, looking at what. People are mannequins in a small 3D set, and the
camera in that set comes from the scene's own shot, angle, lens and movement. Everything the picture model gets, the picture
of the mannequins and the words about them, is read off that one projection, so pose and camera cannot contradict each other.
Poses are files: frontend/examples/poses/<group>/<name>.json, see docs/architecture.md. `python stage.py` draws their previews."""
import json, math, re
from pathlib import Path
import cv2, numpy as np

FOLDER = Path(__file__).parent.parent/"frontend"/"examples"/"poses"
FILES = {f:json.loads(f.read_text(encoding="utf-8")) for f in sorted(FOLDER.glob("*/*.json"))}
POSES = {p["name"]:{**p,"group":f.parent.name} for f,p in FILES.items() if "to" not in p}    # how somebody is at one moment
ACTIONS = {p["name"]:{**p,"group":f.parent.name} for f,p in FILES.items() if "to" in p}       # from one pose to another
GAZES = ("ahead","camera","left","right","up","down")  # or the id of somebody else on the stage
MOST = 4      # more people than that come out blurred together
COLOURS = (("blue",(200,120,60)),("orange",(70,110,215)),("green",(95,165,70)),("purple",(160,80,170)))  # how the words name the mannequins; BGR

# ---------------- the camera: what the scene's words mean in metres and degrees ----------------
SHOT = {"extreme wide":.10,"wide":.42,"full":.78,"":.70}  # the part of the picture that whole people fill
CLOSE = {"medium":(.22,.66),"two shot":(.22,.66),"over the shoulder":(.22,.40),"point of view":(.22,.66),"close-up":(.20,.24),"insert":(.20,.24),"extreme close-up":(.07,.07)}  # metres above and below the head
ANGLE = {"":(0,4),"eye level":(0,2),"low":(0,-22),"high":(0,32),"overhead":(0,85),"ground":(0,-30),"dutch":(0,2),"profile":(90,2),"from behind":(180,4),"three-quarter":(40,3)}  # around the people, up
LENS = {"":38,"ultra wide":84,"wide 24mm":62,"natural 35mm":42,"portrait 85mm":20,"telephoto 200mm":9,"macro":14,"fisheye":100,"anamorphic":40,"tilt-shift":34}  # degrees from top to bottom
MOVE = {"dolly in":(0,0,.6),"slow zoom":(0,0,.85),"crash zoom":(0,0,.4),"dolly out":(0,0,1.6),"zoom out":(0,0,1.9),"orbit":(60,0,1),"crane up":(0,32,1.25),"crane down":(0,-24,1),"aerial":(0,45,3)}  # at its end: around, up, how much nearer
TURN = {"pan left":(-.3,0),"pan right":(.3,0),"whip pan":(.3,0),"tilt up":(0,.3),"tilt down":(0,-.3)}  # parts of what the lens sees
SLIDE = {"truck left":-.3,"truck right":.3}
WITH = ("tracking","leading")   # the camera goes where the people go
ALONE = ("close-up","extreme close-up","insert")  # shots of one person: of who speaks, or else of the first one on the stage
ROUND = ("profile","from behind","three-quarter")  # angles that say how somebody is turned: on a stage that is told for each person

V = lambda *a: np.array(a,float)
unit = lambda v: v/(np.linalg.norm(v)+1e-9)
def ry(degrees): a=math.radians(degrees); c,s=math.cos(a),math.sin(a); return np.array([[c,0,s],[0,1,0],[-s,0,c]])

real = lambda v: isinstance(v,(int,float)) and abs(v)<1e6  # a number, neither NaN nor endless
def way(v):
    """A direction as the page sent it, one metre long; None when it is none."""
    return np.round(unit(V(*v)),3).tolist() if isinstance(v,(list,tuple)) and len(v)==3 and all(map(real,v)) and np.linalg.norm(v)>1e-3 else None

def checked(raw):
    """The people of a stage as the page sent them, with nothing impossible left in it."""
    out=[]
    for p in [p for p in raw or [] if isinstance(p,dict)][:MOST] if isinstance(raw,list) else []:
        num=lambda k,lo,hi,d: round(float(max(lo,min(hi,p[k] if isinstance(p.get(k),(int,float)) and p[k]==p[k] else d))),2)  # ==: not NaN
        pose=p.get("pose") if p.get("pose") in POSES else "stand"; free=next(i for i in "abcdefgh" if all(o["id"]!=i for o in out))
        limbs=p["limbs"] if isinstance(p.get("limbs"),dict) and "thing" not in POSES[pose] else {}
        out.append({"id":p["id"] if p.get("id") in list("abcdefgh") and all(o["id"]!=p["id"] for o in out) else free,"who":str(p.get("who") or "")[:6],"pose":pose,
            "x":num("x",-8,8,0),"z":num("z",-8,8,0),"turn":round((num("turn",-3600,3600,0)+180)%360-180,2),"gaze":str(p.get("gaze") or "ahead"),"tall":num("tall",.1,6,POSES[pose].get("tall",1.75))})
        head=bowed(limbs.get("head")); limbs={k:way(limbs[k]) for k in LIMBS if way(limbs.get(k))}|({"twist":limbs["twist"]} if real(limbs.get("twist")) and abs(limbs["twist"])<=90 else {})
        if head: limbs["head"]=head
        if limbs: out[-1]["limbs"]=limbs  # what was moved by hand or read from a photo; the rest is as in the pose
    for p in out:
        if p["gaze"] not in GAZES and p["gaze"] not in [o["id"] for o in out if o is not p]: p["gaze"]="ahead"
    return out

# ---------------- the mannequin ----------------
BONES = dict(spine=.50,neck=.06,head=.13,shoulder=.18,hip=.095,arm=.29,fore=.26,hand=.10,thigh=.43,shin=.43,foot=.17)
LIMBS = ("spine",*(s+k for s in "lr" for k in ("arm","fore","hand","thigh","shin","foot")))
SWAP = {"left":"right","right":"left","sol":"sağ","sağ":"sol","orthodox":"southpaw","southpaw":"orthodox","düz":"ters","ters":"düz"}
def mirrored(p):
    """The same pose in a mirror: whoever boxes southpaw stands and strikes as an orthodox boxer does, the other way round. One of the two is drawn, so that they cannot differ."""
    say=lambda t: re.sub(r"\w+",lambda m: SWAP.get(m[0],m[0]),t); other=lambda k: {"l":"r","r":"l"}[k[0]]+k[1:] if k in LIMBS and k!="spine" else k
    return {other(k):-v if k in ("twist","hips","view") else [-v[0]+0.,*v[1:]] if k in LIMBS or k=="nod" else [-v[0]+0.,-v[1]+0.,v[2]] if k=="head" else say(v) if k in ("name","words","stance") else [say(x) for x in v] if k=="tags" else v for k,v in p.items()}
POSES |= {q["name"]:q for p in list(POSES.values()) if p.get("stance") for q in [mirrored(p)]}  # stance: "orthodox" in a file
NECK = ((-73,73),(-40,40),(-65,60))  # how far a head goes, in degrees: turned (to the left), tilted (to the left shoulder), nodded (down). Up and down together 122 (Feipel 1999, 250 people); how it is shared, turning and tilting are estimates
def bowed(v):
    """The head as the page sent it: [turned, tilted, nodded], no further than a neck goes. None when it is none."""
    return [round(float(max(a,min(b,x))),1) for x,(a,b) in zip(v,NECK)] if isinstance(v,(list,tuple)) and len(v)==3 and all(map(real,v)) and any(v) else None
def posture(who):
    """The pose of somebody with the limbs that were moved. A hand goes along with its forearm."""
    if "body" in who: return who["body"]  # out of a move, see choreo.py
    p,limbs=POSES[who["pose"]],who.get("limbs") or {}; return {k:v for k,v in p.items() if k[1:]!="hand" or k[0]+"fore" not in limbs}|limbs
def rest(k): s=1 if k[0]=="l" else -1; return {"spine":(0,1,0),"arm":(s*.18,-1,0),"fore":(s*.05,-1,.15),"thigh":(s*.08,-1,.02),"shin":(s*.02,-1,-.02)}[k if k=="spine" else k[1:]]
def apart(a, b, k): x,y=(unit(V(*p.get(k,rest(k)))) for p in (a,b)); return math.degrees(math.acos(max(-1,min(1,x@y))))  # degrees between two poses
def turned(p, a): return {k:(ry(a)@V(*v)).tolist() if k in LIMBS else v+a if k=="twist" else v for k,v in p.items()}  # the same body, told from hips that are turned by a the other way
def nearest(limbs):
    """The pose of the list that is closest to these limbs, both seen from their hips."""
    limbs=turned(limbs,-limbs.get("hips",0))
    return min((p for p in POSES.values() if "thing" not in p),key=lambda p:sum(apart(turned(p,-p["hips"]) if p.get("hips") else p,limbs,k)*n for k,n in (("spine",3),*((s+k,1) for s in "lr" for k in ("arm","fore","thigh","shin")))))["name"]
def headed(head):
    """In words: how the head is held, told from the person's own sides."""
    return " and ".join(w for v,least,a,b in zip(head,(15,10,12),("turned to their own left","tilted toward their own left shoulder","bowed, the chin down"),("turned to their own right","tilted toward their own right shoulder","raised, the chin up")) for w in [a if v>=least else b if v<=-least else ""] if w)
def held(who):
    """In words: the pose, and each limb that was moved well away from it."""
    p,q=POSES[who["pose"]],posture(who); moved=lambda *ks: any(apart(p,q,k)>35 for k in ks)
    if not who.get("limbs") or "thing" in p: return p["words"]
    said=p["words"]; arms=[n for k,n in (("l","left"),("r","right")) if moved(k+"arm",k+"fore")]  # what the pose says about a moved arm or leg is no longer true
    if arms and re.search("arm|hand|fist|elbow|palm|phone|cup",said) and not (" right " in said and arms==["left"]) or moved("lthigh","rthigh","lshin","rshin") and re.search("knee|leg",said):
        said=re.split(" with |, ",said)[0]; said=said if re.match("stand|sit|lie|kneel|crouch|lean|climb|dance",said) else "stands"
    out=[said]; J,_=joints(q); spine=unit(V(*q.get("spine",(0,1,0))))
    if moved("spine"): out.append("the upper body "+("leans far " if spine[1]<.7 else "leans ")+(("forward" if spine[2]>0 else "back") if abs(spine[2])>abs(spine[0]) else f"to the {'left' if spine[0]>0 else 'right'} side") if spine[1]<.95 else "the upper body is upright")
    side_=lambda v,s: "to the front" if v[2]>max(abs(v[0]),.4) else "to the back" if v[2]<-max(abs(v[0]),.4) else "to the side" if v[0]*s>0 else "across the body"
    for s,k,name in ((1,"l","left"),(-1,"r","right")):
        if moved(k+"arm",k+"fore"):
            hand=J[k+"wri"]; reach=unit(hand-J[k+"sho"]); straight=unit(J[k+"elb"]-J[k+"sho"])@unit(hand-J[k+"elb"])>.6
            out.append(f"the {name} "+("hand is near the face" if np.linalg.norm(hand-J["head"])<.27 else ("arm is raised high above the head" if straight else "hand is above the head") if hand[1]>J["head"][1]+.1 else
                ("arm hangs down" if reach[1]<-.85 else f"arm is stretched out {side_(reach,s)}{' and up' if reach[1]>.4 else ' and down' if reach[1]<-.5 else ''}") if straight else "elbow is bent, the hand "+("raised beside the head" if hand[1]>J["neck"][1] else "low in front of the body" if hand[2]-J["chest"][2]>.25 and hand[1]<J["chest"][1]-.2 else "at the hip" if hand[1]<J["chest"][1]-.3 else "in front of the chest" if hand[2]-J["chest"][2]>.12 else "beside the body" if (hand[0]-J["chest"][0])*s>.2 else "at the chest")))
        if moved(k+"thigh",k+"shin"):
            thigh=unit(J[k+"kne"]-J[k+"hip"]); reach=unit(J[k+"ank"]-J[k+"hip"]); straight=thigh@unit(J[k+"ank"]-J[k+"kne"])>.75
            out.append(f"the {name} "+(("leg is straight under the body" if reach[1]<-.9 else f"leg is stretched out {side_(reach,s)}") if straight else f"knee is raised {side_(thigh,s)}" if thigh[1]>-.5 else "knee is bent"))
    if how:=headed(who["limbs"].get("head",(0,0,0))): out.append("the head is "+how)
    return ", ".join(out)

def joints(p):
    """Limb directions (x to the person's left, y up, z ahead) -> joint positions, the lowest point on the ground."""
    B=BONES; g=lambda k,d: unit(V(*p.get(k,d))); side=ry(p.get("twist",0))@V(1,0,0); sp=g("spine",(0,1,0)); J={"pelvis":V(0,0,0),"chest":sp*B["spine"]}; side=unit(side-sp*(side@sp))
    _,tilt,nod=(math.radians(x) for x in p.get("head") or (0,0,0)); lean=side*math.tan(tilt)+np.cross(side,sp)*math.tan(nod)  # the neck goes half of the way
    J["neck"]=J["chest"]+unit(sp+lean*.5)*B["neck"]; J["head"]=J["neck"]+unit(unit(sp+V(*p.get("nod",(0,.3,0))))+lean)*B["head"]
    for s,k in ((1,"l"),(-1,"r")):
        fore=p.get(k+"fore",(s*.05,-1,.15))
        J[k+"sho"]=J["chest"]+s*side*B["shoulder"]-sp*.02; J[k+"elb"]=J[k+"sho"]+g(k+"arm",(s*.18,-1,0))*B["arm"]; J[k+"wri"]=J[k+"elb"]+unit(V(*fore))*B["fore"]; J[k+"han"]=J[k+"wri"]+g(k+"hand",fore)*B["hand"]
        J[k+"hip"]=ry(p.get("hips",0))@V(s*B["hip"],0,0); J[k+"kne"]=J[k+"hip"]+g(k+"thigh",(s*.08,-1,.02))*B["thigh"]; J[k+"ank"]=J[k+"kne"]+g(k+"shin",(s*.02,-1,-.02))*B["shin"]; J[k+"toe"]=J[k+"ank"]+g(k+"foot",(s*.25,-.25,1))*B["foot"]
    low=min(v[1] for v in J.values())-p.get("under",.035)-p.get("lift",0)
    ahead=unit(np.cross(side,sp)) if sp[1]<.6 else ry(p.get("twist",0))@V(0,0,1)  # who lies on the back looks up
    return {k:v-V(0,low,0) for k,v in J.items()},ahead

class Body:
    """Somebody (or something) on the stage, in the set's metres."""
    def __init__(self, who):
        p=posture(who); self.who=who; self.R=ry(who["turn"]); self.at=V(who["x"],0,who["z"]); self.box=None; put=lambda v: self.R@v+self.at
        if "thing" in p:
            a,b=(who["tall"]*v/2 for v in p["thing"]); t=who["tall"]; self.k=1; self.box=(V(-a,0,-b),V(a,t,b)); self.ahead=self.R@V(0,0,1)
            self.J={str(n):put(V(x,y,z)) for n,(x,y,z) in enumerate((x,y,z) for x in (-a,a) for y in (0,t) for z in (-b,b))}; self.J["head"]=put(V(0,t*.75,0)); return
        J,ahead=joints(p); self.k=who["tall"]/1.75; self.J={n:put(v*self.k) for n,v in J.items()}; self.ahead=self.R@ahead
        if p.get("seat"): y=(J["pelvis"][1]-.09)*self.k; self.seat=(V(-.26*self.k,0,-.26*self.k),V(.26*self.k,y,.2*self.k))
    seat=None
    def face(self, cam, all_):
        """The direction of the head: as it was set by hand, else toward what they look at. No neck turns further than 75 degrees."""
        head=posture(self.who).get("head") if not self.box else None
        if not head: return self.toward(self.ahead,75,cam,all_)
        turn,_,nod=(math.radians(x) for x in head); side=unit(np.cross(self.J["chest"]-self.J["pelvis"],self.ahead)); up=np.cross(self.ahead,side); f=self.ahead*math.cos(nod)-up*math.sin(nod); up=np.cross(f,side); return unit(f*math.cos(turn)+np.cross(up,f)*math.sin(turn))
    def look(self, cam, all_):
        """The direction of the eyes. In a head that was set by hand they go 35 degrees further, not more."""
        return self.toward(self.face(cam,all_),35,cam,all_) if posture(self.who).get("head") else self.face(cam,all_)
    def toward(self, ahead, most, cam, all_):
        g=self.who["gaze"]; J=self.J; other=next((b for b in all_ if b.who["id"]==g),None); side=unit(np.cross(unit(J["head"]-J["neck"]),ahead)); up=np.cross(ahead,side)
        d=unit((other.J["head"] if other else cam["pos"])-J["head"]) if other or g=="camera" else unit(ahead+{"left":side*1.4,"right":side*-1.4,"up":up*.7,"down":up*-.7}.get(g,0))
        a=math.acos(max(-1,min(1,d@ahead))); most=math.radians(most)
        return d if a<=most else unit(ahead*math.cos(most)+unit(d-ahead*(d@ahead)+side*1e-6)*math.sin(most))

def camera(bodies, shot="", angle="", lens="", w=832, h=480, motion="static", speaker=""):
    """Where the camera is. motion: at the end of this movement; else before it begins."""
    around,up=ANGLE[angle]; spin,rise,near=MOVE.get(motion,(0,0,1)); half=math.tan(math.radians(LENS[lens])/2); men=[b for b in bodies if not b.box]; things=[b for b in bodies if b.box]
    if shot=="insert" and things: men=[]
    elif shot in ALONE and men: one=next((b for b in men if speaker and b.who["who"]==speaker),men[0]).who["id"]; men=[b for b in men if b.who["id"]==one]
    if shot in CLOSE and men:
        C=np.array([b.J["head"] for b in men]); above,below=CLOSE[shot]; lo,hi=C[:,1].min()-below,C[:,1].max()+above; fill,room=1,.25*(above+below)/.88+.25
    else:
        C=np.array([v for b in (bodies if men else things) for v in b.J.values()]); lo,hi=0,C[:,1].max()+(.12 if men else 0); fill=SHOT.get(shot,.8); room=.3 if men else 0
    lo=max(lo,0); mid=V((C[:,0].min()+C[:,0].max())/2,(lo+hi)/2,(C[:,2].min()+C[:,2].max())/2); r=ry(around+spin); wide=np.ptp(C@(r@V(1,0,0)))+room
    if men and near<1: mid=mid+(np.mean([b.J["head"] for b in men],axis=0)-mid)*(1-near)  # nearer means nearer to the faces
    e=math.radians(max(-35,min(85,up+rise))); back=r@V(0,math.sin(e),math.cos(e)); dist=max((hi-lo)/fill,wide/fill/(w/h))/2/half+np.ptp(C@back)/2  # the nearest one has to fit in too
    if shot=="over the shoulder" and len(men)>1:  # behind the first one, looking at the second
        a,b=men[0].J["head"],men[1].J["head"]; to=unit((b-a)*V(1,0,1)); pos=a-to*(.55+.35/half*.38)+np.cross(to,V(0,1,0))*.34+V(0,.06-math.sin(math.radians(up))*-.6,0); mid=b+to*0
    else: pos=mid+back*max(dist,.45)*near
    if pos[1]<.06: pos[1]=.06  # the ground is solid: the camera lies on it and looks up
    f=unit(mid-pos); right=unit(np.cross(f,V(0,1,0))) if abs(f[1])<.999 else r@V(1,0,0); top=np.cross(right,f)
    if angle=="dutch": t=math.radians(14); right,top=right*math.cos(t)+top*math.sin(t),top*math.cos(t)-right*math.sin(t)
    if motion in SLIDE: pos=pos+right*SLIDE[motion]*2*half*np.linalg.norm(mid-pos)*w/h
    if motion in TURN: x,y=TURN[motion]; f=unit(f+right*x*2*half*w/h+top*y*2*half); right=unit(right-f*(right@f)); top=np.cross(right,f)
    return {"pos":pos,"f":f,"right":right,"up":top,"k":h/2/half,"w":w,"h":h}

def project(c, p):
    d=p-c["pos"]; z=max(d@c["f"],1e-3); return c["w"]/2+d@c["right"]*c["k"]/z,c["h"]/2-d@c["up"]*c["k"]/z,z

def visible(b, cam):
    """Is anything of this body in the picture?"""
    return any(z>.1 and 0<x<cam["w"] and 0<y<cam["h"] for x,y,z in (project(cam,v) for v in b.J.values()))

def start(scene):
    """The people at the beginning. A scene that goes on from the one before it begins as that one ended, whatever its stage says."""
    return [] if scene.get("continues") else scene.get("stage") or []

def setting(scene, w, h, end=False):
    """(bodies, camera) of a scene at its beginning or its end. A camera that goes along frames the people where they are; any other leaves room for all they do."""
    first,last=([Body(p) for p in who] for who in (start(scene),scene.get("stage_end") or [])); motion=scene.get("motion","static"); here=last if end and last else first
    return here,camera(here if motion in WITH else first+last,scene.get("shot",""),scene.get("angle",""),scene.get("lens",""),w,h,motion if end else "static",scene.get("speaker",""))

# ---------------- the picture of the set ----------------
def balls(b, g, e):
    """The mannequin as many small balls: (centre, radius, is it an eye). g: where the face points, e: where the eyes look."""
    W,k,out=b.J,b.k,[]
    def limb(a,b,ra,rb,n=40):
        for t in np.linspace(0,1,n): out.append((W[a]*(1-t)+W[b]*t,(ra*(1-t)+rb*t)*k,0))
    for s in "lr":
        limb(s+"sho",s+"elb",.052,.040); limb(s+"elb",s+"wri",.040,.028); limb(s+"wri",s+"han",.030,.034,6); limb(s+"hip",s+"kne",.080,.052,44); limb(s+"kne",s+"ank",.052,.034,44); limb(s+"ank",s+"toe",.040,.030,8)
    limb("lsho","rsho",.058,.058,12); limb("lhip","rhip",.090,.090,12)
    for q in np.linspace(-1,1,13):
        side=(W["lsho"]-W["rsho"])/2*q*.62; hs=(W["lhip"]-W["rhip"])/2*q*.75
        for t in np.linspace(0,1,40): out.append((W["pelvis"]*(1-t)+W["chest"]*t+hs*(1-t)+side*t,(.082+.022*math.sin(math.pi*t*.9))*k,0))
    limb("chest","neck",.05,.047,6); limb("neck","head",.047,.05,6)
    up=unit(W["head"]-W["neck"]); up=unit(up-g*(up@g)); sd=np.cross(up,g); H=W["head"]+up*.03*k
    for t in np.linspace(-.05,.055,9): out.append((H+up*t*k-g*.006*k,(.083-abs(t)*.25)*k,0))
    for t in np.linspace(0,1,5): out.append((H+g*(.05+.022*t)*k-up*.055*k,.038*k,0))
    out.append((H+g*.083*k-up*.012*k,.015*k,0)); out.append((H+g*.092*k-up*.022*k,.014*k,0))
    for s in (1,-1): out.append((H+g*.070*k+sd*s*.031*k+up*.012*k+(e-g*(e@g))*.014*k,.0135*k,1)); out.append((H+sd*s*.083*k-up*.005*k,.018*k,0))
    return out

def picture(bodies, cam):
    """The set as the camera sees it (BGR): a floor with a grid of metres, grey blocks to sit on, a mannequin in its own colour for each person."""
    w,h=cam["w"],cam["h"]; ys,xs=np.mgrid[0:h,0:w]; rays=((xs-w/2)/cam["k"])[...,None]*cam["right"]-((ys-h/2)/cam["k"])[...,None]*cam["up"]+cam["f"]; rays/=np.linalg.norm(rays,axis=2,keepdims=True)
    Z=np.full((h,w),1e9); img=np.full((h,w,3),232.); o=cam["pos"]; down=rays[...,1]<-1e-4; t=np.where(down,-o[1]/np.where(down,rays[...,1],-1),1e9); hit=t<60; gx=o[0]+rays[...,0]*t; gz=o[2]+rays[...,2]*t
    line=np.minimum(abs(gx-np.round(gx)),abs(gz-np.round(gz)))<.012*np.maximum(1,t/6); fade=np.clip(t/25,0,1); img[hit]=(np.where(line,150,190)*(1-fade)+225*fade)[hit][:,None]; Z[hit]=t[hit]; sun=unit(cam["right"]*.4+cam["up"]*.8-cam["f"]*.6)
    def block(b, lo, hi, colour):
        r=rays@b.R; at=(o-b.at)@b.R; r=np.where(abs(r)<1e-9,1e-9,r); a,c=(lo-at)/r,(hi-at)/r; n,x=np.minimum(a,c),np.maximum(a,c); near,far=n.max(2),x.min(2); ok=(near<far)&(near>0)&(near<Z)
        img[ok]=np.clip(V(*colour)*np.choose(n.argmax(2)[ok],[.8,1.1,.95])[:,None],0,255); Z[ok]=near[ok]
    for i,b in enumerate(bodies):
        colour=V(*COLOURS[i%MOST][1])
        if b.seat: block(b,*b.seat,(185,185,185))
        if b.box: block(b,*b.box,colour); continue
        for c,r,eye in balls(b,b.face(cam,bodies),b.look(cam,bodies)):
            px,py,z=project(cam,c)
            if z<r*1.2: continue
            q=r*cam["k"]/z*1.35+2; x0,x1,y0,y1=int(max(0,px-q)),int(min(w,px+q+1)),int(max(0,py-q)),int(min(h,py+q+1))
            if x0>=x1 or y0>=y1: continue
            d=rays[y0:y1,x0:x1]; oc=o-c; m=d@oc; disc=m*m-(oc@oc-r*r); t=-m-np.sqrt(np.maximum(disc,0)); zz=Z[y0:y1,x0:x1]; ok=(disc>0)&(t>0)&(t<zz)
            if ok.any(): n=(oc+d*t[...,None])/r; light=np.clip(n@sun,0,1)*.69+.47; im=img[y0:y1,x0:x1]; im[ok]=np.clip((V(30,30,30) if eye else colour)*light[ok][:,None],0,255); zz[ok]=t[ok]
    return img.astype(np.uint8)

# ---------------- the words, read off the same projection ----------------
def sides(b, cam, bodies):
    """How somebody is turned, seen from the camera."""
    to=unit((cam["pos"]-b.J["head"])*V(1,.2,1)); a=math.degrees(math.acos(max(-1,min(1,unit(b.ahead*V(1,.2,1))@to)))); right=b.ahead@cam["right"]>0
    return "faces the camera" if a<25 else f"is turned a little to the {'right' if right else 'left'}" if a<65 else f"is seen from the side, facing {'right' if right else 'left'}" if a<115 else "is seen from behind"

def away(b, cam, bodies): return b.face(cam,bodies)@unit(cam["pos"]-b.J["head"])<-.3  # nothing of the face is to be seen

def called(bodies, names=()):
    """{id: what the words call this one}. Never by the mannequin's colour: the video model would paint the people blue."""
    nobody=iter(("a person","another person","a third person","a fourth person")); return {b.who["id"]:dict(names).get(b.who["who"]) or ("the object" if b.box else next(nobody)) for b in bodies}

def words(bodies, cam, names=()): return ". ".join(each(bodies,cam,names).values())
def each(bodies, cam, names=()):
    """{id: a sentence} for each who is in the picture: place, pose, side, gaze."""
    out={}; name=called(bodies,names); here=[b for b in bodies if visible(b,cam)]
    depth=[project(cam,b.J["head"])[2] for b in here]; across=[project(cam,b.J["head"])[0]/cam["w"] for b in here]; apart=len(here)>1 and max(across)-min(across)>.12
    for b,z,x in zip(here,depth,across):
        said=[f"{name[b.who['id']]} {held(b.who)}","on the left" if x==min(across) and apart or not apart and x<.36 else "on the right" if x==max(across) and apart or not apart and x>.64 else "in the middle"]
        if len(here)>1 and max(depth)>1.35*min(depth): said.append("in the foreground" if z==min(depth) else "in the background" if z==max(depth) else "")
        if not b.box:
            said.append(sides(b,cam,bodies)); g=b.who["gaze"]; other=next((o for o in bodies if o.who["id"]==g),None); aside=b.look(cam,bodies)@cam["right"]; ys=[project(cam,v)[1] for v in b.J.values()]
            if max(ys)-min(ys)<.3*cam["h"]: said.append("small in the picture, far from the camera")
            said.append("the face is turned away from the camera"+(f", toward {name[g]}" if other else "") if away(b,cam,bodies) else f"looks at {name[g]}, not into the camera" if other else "looks into the camera" if g=="camera" else ("looks "+("up" if g=="up" else "down" if g=="down" else "to the right of the picture" if aside>.35 else "to the left of the picture" if aside<-.35 else "past the camera")))
            for s,side in (("l","left"),("r","right")):  # an arm that points at the lens looks short, and the model then lets it hang
                arm=(b.J[s+"han"]-b.J[s+"sho"])/b.k
                if np.linalg.norm(arm)>.55 and arm[1]>-.3 and unit(arm)@unit(cam["pos"]-b.J[s+"sho"])>.72: said.append(f"the {side} arm is stretched out toward the camera, the hand large in front")
        t=", ".join(x for x in said if x); out[b.who["id"]]=t[:1].upper()+t[1:]
    return out

def moves(scene, names=()):
    """What the people do between the beginning and the end, for the video."""
    a={p["id"]:p for p in start(scene)}; out=[]; w,h=832,480
    if not scene.get("stage_end"): return ""
    bodies,cam=setting(scene,w,h,end=True); name=called(bodies,names); first=setting(scene,w,h)[0] if a else []
    for b in bodies:
        p=b.who; was=a.get(p["id"]); old=next((o for o in first if o.who["id"]==p["id"]),None); far=np.linalg.norm(b.at-old.at) if old else 0; said=[]
        if far>.4: across=(b.at-old.at)@cam["right"]/far; nearer=(old.at-b.at)@cam["f"]/far; said.append("moves "+("toward the camera" if nearer>.7 else "away from the camera" if nearer<-.7 else "to the right" if across>0 else "to the left"))
        if was and abs((p["turn"]-was["turn"]+180)%360-180)>50: said.append("turns around" if abs((p["turn"]-was["turn"]+180)%360-180)>130 else "turns")
        body,head=lambda q: (q["pose"],{k:v for k,v in q.get("limbs",{}).items() if k!="head"}),lambda q: q.get("limbs",{}).get("head",(0,0,0))
        if was and body(was)==body(p) and head(was)!=head(p): said.append("moves the head until it is "+(headed(head(p)) or "upright and straight ahead"))
        elif not was or body(was)!=body(p): said.append(("then " if said else "")+held(p))
        if was and was["gaze"]!=p["gaze"]: said.append({"camera":"looks into the camera","up":"looks up","down":"looks down"}.get(p["gaze"],"turns the head"))
        if said: out.append(name[p["id"]]+" "+", ".join(said))
    return ". ".join(s[:1].upper()+s[1:] for s in out)

def outline(bodies, cam, w, h, room):
    """Where these people are in a picture of w×h: 1 on them, 0 elsewhere, with a soft edge. room: how much around them belongs to it, as a share of the width."""
    r=max(1,round(room*cam["w"])); m=(picture(bodies,cam)!=picture([],cam)).any(2).astype(np.uint8); m=cv2.dilate(m,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1)))
    return cv2.GaussianBlur(cv2.resize(m,(w,h)).astype(np.float32),(0,0),w*.006)

def alone(scene, w, h):
    """How the people get from the first picture to the last when they can be put in one by one: (who stay as they are, who are put in, the farthest first, the bodies at the beginning, the camera).
    None when that does not work: the camera or a thing moves too, there is nothing to start from, or nobody else is there."""
    if not start(scene) or not scene.get("stage_end"): return None
    (a,cam),(b,then)=setting(scene,w,h),setting(scene,w,h,end=True); same=lambda x,y: x.who==y.who; old={x.who["id"]:x for x in a}
    if any(not np.allclose(cam[k],then[k]) for k in ("pos","f","up","k")) or [x.who for x in a if x.box]!=[x.who for x in b if x.box]: return None
    b=[x for x in b if not x.box and visible(x,cam)]; stay=[x for x in b if x.who["id"] in old and same(x,old[x.who["id"]])]  # shortcut: they keep looking where the other one was
    if len(b)<2: return None
    gone=[x for x in a if not x.box and x.who["id"] not in {y.who["id"] for y in stay}]; place=outline(gone,cam,w,h,.01)
    stay=[x for x in stay if (np.minimum(place,outline([x],cam,w,h,0)).sum()<.03*outline([x],cam,w,h,0).sum())]  # whoever was half hidden has to be drawn anew
    return stay,sorted((x for x in b if x not in stay),key=lambda x:-project(cam,x.J["head"])[2]),a,cam

def encoded(bodies, cam, kind): return cv2.imencode(kind,picture(bodies,cam))[1].tobytes()

GRIPS = {"neck":("pelvis","","spine"),"head":("neck","","head"),**{s+j:(s+a,s+b if b else "",s+limb) for s in "lr" for j,a,b,limb in (("elb","sho","","arm"),("wri","sho","elb","fore"),("kne","hip","","thigh"),("ank","hip","kne","shin"))}}
def pull(who, cam, grip, x=None, y=None, near=0):
    """Take a joint to a point of the picture (shares of its width and height), or nearer to the camera by some metres: the limbs that do it.
    An elbow, a knee and the neck turn around the joint before them; a hand or a foot takes the whole arm or leg along."""
    b=Body(who); J=b.J; at=J[grip]; a,mid,limb=GRIPS[grip]; a=J[a]; eye=cam["pos"]; to=at+unit(eye-at)*near; put=lambda **new: {**who.get("limbs",{}),**{k:way((b.R.T@v).tolist()) for k,v in new.items()}}
    if x is not None: ray=unit(cam["f"]+cam["right"]*(x-.5)*cam["w"]/cam["k"]-cam["up"]*(y-.5)*cam["h"]/cam["k"]); to=eye+ray*((at-eye)@cam["f"])/(ray@cam["f"])
    if grip=="head":  # tilt and nod, as far as a neck goes, until the head is as near as it gets; how far it is turned stays
        v=V(*(posture(who).get("head") or (0,0,0))); where=lambda v: Body({**who,"limbs":{**who.get("limbs",{}),"head":v.tolist()}}).J["head"]
        for _ in range(8):
            now=where(v); D=np.stack([(where(v+V(*d))-now) for d in ((0,1,0),(0,0,1))],1); step=np.linalg.solve(D.T@D+np.eye(2)*1e-7,D.T@(to-now)); v=np.clip(v+V(0,*step),*zip(*NECK))
        return {**{k:l for k,l in who.get("limbs",{}).items() if k!="head"},**({"head":h} if (h:=bowed(v.tolist())) else {})}
    if not mid:
        if x is not None:  # where the line of sight meets the ball that this joint can reach, on the side where it is now
            m=(a-eye)@ray; n=eye+ray*m-a; free=np.linalg.norm(at-a)**2-n@n; to=a+n+ray*math.sqrt(max(free,0))*(1 if (at-a)@ray>0 else -1)
        return put(**{limb:to-a})
    e=J[mid]; one,two=np.linalg.norm(e-a),np.linalg.norm(at-e); far=max(abs(one-two)+.02,min(one+two-.002,np.linalg.norm(to-a))); d=unit(to-a); to=a+d*far
    out=(e-a)-d*((e-a)@d)
    if np.linalg.norm(out)<.02: out=b.ahead*(1 if grip[1:]=="ank" else -1); out=out-d*(out@d)  # a straight limb bends as limbs do
    along=(one*one-two*two+far*far)/2/far; bend=a+d*along+unit(out)*math.sqrt(max(one*one-along*along,0)); return put(**{GRIPS[mid][2]:bend-a,limb:to-bend})

def preview(scene, w, h, end=False, still=None, size=640):
    """What the page shows: the picture (JPEG bytes), where the camera is, for the view from above, and who is outside the picture. still: the camera stays as it was for this scene."""
    k=size/max(w,h); w,h=round(w*k),round(h*k); bodies,cam=setting(scene,w,h,end); cam=setting(still,w,h,end)[1] if still else cam
    c=cam; flat=lambda v: [round(float(v[0]),3),round(float(v[2]),3)]
    return encoded(bodies,cam,".jpg"),{"at":flat(c["pos"]),"to":flat(c["f"]),"high":round(float(c["pos"][1]),2),"half":round(math.degrees(math.atan(c["w"]/2/c["k"])),1),
        "grips":{b.who["id"]:{g:[round(x/w,4),round(y/h,4)] for g in GRIPS for x,y,z in (project(c,b.J[g]),) if z>.1 and 0<x<w and 0<y<h} for b in bodies if not b.box}},[b.who["id"] for b in bodies if not visible(b,cam)]

if __name__=="__main__":
    twins=[(f.with_name("-".join(re.findall("[a-z0-9]+",q["name"]))+".json"),q) for f,p in FILES.items() if p.get("stance") for q in [mirrored(p)]]
    for f,p in [*FILES.items(),*twins]:
        who=lambda pose,**k: checked([{"pose":pose,"turn":p.get("view",28),**k}])[0]; s={"stage":[who(p.get("from",p["name"]))],"shot":"full"}
        if "to" in p: aside,ahead,turn=p.get("path",[0,0,0]); x,_,z=ry(p.get("view",28))@V(aside,0,ahead); s["stage_end"]=[who(p["to"],x=float(x),z=float(z),turn=p.get("view",28)+turn)]  # the way as the person sees it
        pics=[cv2.resize(picture(*setting(s,x*2,400,end)),(x,200),interpolation=cv2.INTER_AREA) for x,end in (((160,False),(160,True)) if "to" in p else ((320,False),))]
        cv2.imwrite(str(f.with_suffix(".webp")),np.hstack(pics),[cv2.IMWRITE_WEBP_QUALITY,80]); print(f.stem)
