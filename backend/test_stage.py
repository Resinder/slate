"""Self-check of the stage: what the camera sees and what the words say must agree. `python test_stage.py`"""
import math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import config, posed, stage

W,H=832,480
def seen(end=False, **k): s={**k,"stage":stage.checked(k.get("stage")),"stage_end":stage.checked(k.get("stage_end"))}; return (*stage.setting(s,W,H,end),s)
def height(cam): return math.degrees(math.asin(-cam["f"][1]))  # degrees the camera looks down

# every word of the scene's choices has a camera
assert set(stage.SHOT)|set(stage.CLOSE)>=set(config.SHOTS) and set(stage.ANGLE)>=set(config.ANGLES) and set(stage.LENS)>=set(config.LENSES)
assert set(stage.MOVE)|set(stage.TURN)|set(stage.SLIDE)|set(stage.WITH)|{"static","handheld"}==set(config.MOTION_EN)
assert all(a["from"] in stage.POSES and a["to"] in stage.POSES for a in stage.ACTIONS.values())

# boxing. Every pose is held to what its own file says was measured (holds: from, to, and where that is known from): the elbow of the arm that strikes, both knees, and how much of the weight is on the front foot
BODY={"lsho lelb":(.0271,.577),"rsho relb":(.0271,.577),"lelb lwri":(.0162,.457),"relb rwri":(.0162,.457),"lwri lhan":(.0061,.79),"rwri rhan":(.0061,.79),"lhip lkne":(.1416,.41),"rhip rkne":(.1416,.41),"lkne lank":(.0433,.446),"rkne rank":(.0433,.446),
      "lank ltoe":(.0137,.44),"rank rtoe":(.0137,.44),"chest pelvis":(.4346,.45),"neck head":(.0694,1)}  # de Leva 1996: each part of the mass, and where its middle lies between the two joints
def bent(J,a,b,c): u,v=stage.unit(J[a]-J[b]),stage.unit(J[c]-J[b]); return math.degrees(math.acos(max(-1,min(1,u@v))))
def carried(J, front, back):
    """How much of the weight is on the front foot, in percent. A foot with its heel up stands on its toes."""
    middle=sum(m*(J[a]+(J[b]-J[a])*at) for k,(m,at) in BODY.items() for a,b in [k.split()])/sum(m for m,_ in BODY.values()); on=lambda s: J[s+"toe"] if J[s+"ank"][1]>J[s+"toe"][1]+.08 else (J[s+"ank"]+J[s+"toe"])/2
    a,b=on(back),on(front); a[1]=b[1]=0; return 100*((middle-a)@(b-a))/((b-a)@(b-a))
box={n:p for n,p in stage.POSES.items() if p["group"]=="fighting"}
for n,p in box.items():
    J,_=stage.joints(p); assert "boks" in p["tags"] and max(J["ltoe"][1],J["rtoe"][1])<.06 or n in ("falling back","knocked out","down on one knee"),n
    if not p.get("stance"): continue
    front,back=("l","r") if p["stance"]=="orthodox" else ("r","l"); assert n.endswith(", "+p["stance"]) and J[front+"ank"][2]>J[back+"ank"][2]+.3 and {"l":"left","r":"right"}[front]+" foot in front" in p["words"],n
    assert min(bent(J,k+"sho",k+"elb",k+"wri") for k in "lr")>=35,(n,"no elbow folds further")
    if "punch" not in p["tags"]: continue
    s,o=(back,front) if re.match("cross|rear",n) else (front,back); fist,head=J[s+"han"],J["head"]; h=p["holds"]; hand={"l":"left","r":"right"}[s]
    assert f" {hand} " in p["words"].split(",")[0] and {"l":"sol","r":"sağ"}[s] in p["tags"],n
    for what,is_ in (("elbow",bent(J,s+"sho",s+"elb",s+"wri")),("knees",bent(J,"lhip","lkne","lank")),("knees",bent(J,"rhip","rkne","rank")),("front",carried(J,front,back))): assert h[what][0]<=is_<=h[what][1],(n,what,is_,h[what])
    # face to face with a twin in his guard: the fist arrives where it is meant to land, and the two do not stand in each other
    twin=stage.joints(stage.POSES["high guard, "+p["stance"]])[0]; mark=twin["head"]*[-1,1,-1]+{"face":(0,-.03,-.09),"chin":(0,-.09,-.08)}[p["lands"]]; miss=fist-mark
    assert abs(miss[1])<.06 and miss[2]-twin[front+"toe"][2]>J[front+"ank"][2]-.05,(n,"lands",miss.round(2))
    assert h["source"] and fist[2]>head[2]+.3 and abs(fist[0]-head[0])<.2 and np.linalg.norm(J[o+"han"]-head)<.25,n
# a southpaw is an orthodox boxer in a mirror: no file of his own, the other hand, and back again when mirrored twice
assert {n for n in box if "southpaw" in n}=={n.replace("orthodox","southpaw") for n in box if "orthodox" in n}
assert not any("southpaw" in f.stem for f in stage.FILES) and all({"orthodox","southpaw"}=={stage.POSES[a+", "+w]["stance"] for w in ("orthodox","southpaw")} for a in ("jab","cross","lead hook","rear hook","lead uppercut","rear uppercut"))
a,b=(stage.joints(stage.POSES["cross, "+w])[0] for w in ("orthodox","southpaw")); assert all(np.allclose(a["l"+k]*[-1,1,1],b["r"+k]) for k in ("han","elb","kne","toe")) and "straight left cross" in stage.POSES["cross, southpaw"]["words"] and "sol" in stage.POSES["cross, southpaw"]["tags"]

# whatever comes from the page, a stage is possible
assert stage.checked(None)==stage.checked("x")==stage.checked([3])==[]
p=stage.checked([{"pose":"fly","x":99,"z":float(1),"turn":540,"gaze":"z","tall":"big","who":None}]*9)
assert len(p)==4 and len({x["id"] for x in p})==4 and p[0]=={"id":"a","who":"","pose":"stand","x":8,"z":1.0,"turn":-180,"gaze":"ahead","tall":1.75}, p
assert stage.checked([{"x":float("nan"),"turn":float("inf")}])[0]["x"]==0
assert stage.checked([{"turn":float("inf"),"tall":10**400}])[0]["turn"]==0

two=[{"id":"a","who":"r","pose":"sit","x":-.6,"turn":50,"gaze":"b"},{"id":"b","who":"e","pose":"point","x":.7,"turn":-50,"gaze":"a"}]; names={"r":"Riza","e":"Elif"}
# the whole of everybody is in a full shot, from every angle and with every lens
for angle in config.ANGLES:
    for lens in config.LENSES:
        bodies,cam,_=seen(stage=two,shot="full",angle=angle,lens=lens)
        assert cam["pos"][1]>=.06 and all(0<=x<=W and 0<=y<=H for b in bodies for x,y,_ in (stage.project(cam,v) for v in b.J.values())),(angle,lens)
# low angle and orbit: the camera goes around the people and stays low; the sentence about the pose follows it
one=[{"pose":"stand"}]; (b0,c0,_),(b1,c1,_)=(seen(end,stage=one,shot="full",angle="low",motion="orbit") for end in (False,True))
assert height(c0)<-3 and abs(height(c0)-height(c1))<2, (height(c0),height(c1))
assert "faces the camera" in stage.words(b0,c0) and "faces the camera" not in stage.words(b1,c1)
# a close-up shows who speaks, and nobody else is told or drawn
far=[two[0],{**two[1],"x":3}]
for speaker,name,other in (("","Riza","Elif sits"),("e","Elif","Riza")):
    bodies,cam,_=seen(stage=far,shot="close-up",speaker=speaker); t=stage.words(bodies,cam,names); assert t.startswith(name) and t.count(". ")==0,t
# words and picture agree: left is left, gaze and turned backs, an arm toward the lens, no mannequin colours
bodies,cam,s=seen(stage=two,shot="full"); t=stage.words(bodies,cam,names)
assert "Riza sits upright with the hands on the thighs, on the left" in t and "looks at Elif, not into the camera" in t and "toward the camera" not in t,t
bodies,cam,_=seen(stage=two,shot="over the shoulder"); assert stage.away(bodies[0],cam,bodies) and not stage.away(bodies[1],cam,bodies)
assert "stretched out toward the camera" in stage.words(*seen(stage=[{"pose":"point"}],shot="medium")[:2]) and "stretched" not in stage.words(*seen(stage=[{"pose":"arms crossed"}],shot="medium")[:2])
assert "blue" not in stage.words(*seen(stage=[{"pose":"stand"},{"pose":"walk","x":1}])[:2])
b=seen(stage=[{"pose":"stand","turn":180,"gaze":"camera"}])[0]; cam=seen(stage=one)[1]; assert abs(math.degrees(math.acos(b[0].look(cam,b)@b[0].ahead))-75)<1  # a neck has a limit
# from the beginning to the end; a scene that goes on begins as the one before it ended
s=seen(stage=[{"id":"a","pose":"stand","turn":70}],stage_end=[{"id":"a","pose":"run","turn":70,"x":2}],shot="full")[2]
assert stage.moves(s)=="A person moves to the right, then runs",stage.moves(s)
assert stage.start({**s,"continues":True})==[] and stage.setting({**s,"continues":True},W,H,True)[0]
# several people: who stays as they are and who is put in; None when they cannot be drawn one by one
pair=[{"id":"a","pose":"stand","x":-1},{"id":"b","pose":"stand","x":1}]; down=[{**pair[0],"pose":"kneel"},pair[1]]
def steps(**k): got=stage.alone(seen(**k)[2],W,H); return got and tuple([b.who["id"] for b in part] for part in got[:2])
assert steps(stage=pair,stage_end=down,shot="full")==(["b"],["a"]) and steps(stage=pair,stage_end=down+[{"id":"c","pose":"stand","z":-1}],shot="full")==(["b"],["c","a"])
assert steps(stage=pair,stage_end=down,shot="full",motion="dolly in") is None and steps(stage=pair[:1],stage_end=down[:1],shot="full") is None and steps(stage=pair,stage_end=down,continues=True) is None
bodies,cam,_=seen(stage=pair,shot="full"); m=stage.outline(bodies[:1],cam,W*2,H*2,.02); x,y,_=stage.project(cam,bodies[0].J["chest"]); assert m.shape==(H*2,W*2) and m[int(y*2),int(x*2)]>.99 and m[:,-20:].max()==0
for motion in ("tracking","static"): assert stage.alone({**seen(stage_end=down,shot="full")[2],"continues":True,"motion":motion},W,H) is None  # it begins where the scene before it ended
bodies,cam,_=seen(stage=two,shot="full"); t=stage.each(bodies,cam,{"r":"Dr. Riza","e":"Elif"}); assert t["a"].startswith("Dr. Riza sits") and t["b"].startswith("Elif"),t  # a dot in a name ends no sentence
# the picture: the first mannequin is blue, the second orange
bodies,cam,_=seen(stage=two,shot="full"); im=stage.picture(bodies,cam); assert im.shape==(H,W,3)
for n,(_,colour) in enumerate(stage.COLOURS[:2]):
    x,y,_=stage.project(cam,(bodies[n].J["pelvis"]+bodies[n].J["chest"])/2); got=im[int(y),int(x)].astype(float); assert np.argmax(got)==np.argmax(colour),(n,got)
jpg,cam,out=stage.preview(s,480,832); assert jpg[:2]==b"\xff\xd8" and set(cam)=={"at","to","high","half","grips"} and set(out)<={p["id"] for p in s["stage"]}
far={"shot":"close-up","stage":stage.checked([{"id":"a","pose":"stand"},{"id":"b","pose":"stand","x":7}])}; assert stage.preview(far,832,480)[2]==["b"]  # the page says who a close-up leaves out
# limbs moved by hand: only real directions get in, the rest stays as the pose has it
bent=stage.checked([{"id":"a","pose":"sit","limbs":{"larm":[0,3,0],"rarm":[0,0,0],"lfore":["x",1,2],"twist":float("nan"),"tail":[0,1,0]}},{"id":"b","pose":"stand","limbs":{}},{"id":"c","pose":next(n for n,p in stage.POSES.items() if "thing" in p),"limbs":{"larm":[0,1,0]}}])
assert bent[0]["limbs"]=={"larm":[0,1,0]} and all("limbs" not in p for p in bent[1:]) and stage.checked(bent)==bent and stage.posture(bent[0])["seat"]==stage.POSES["sit"]["seat"]
up={"larm":[0,1,0],"lfore":[0,1,0]}; one=stage.checked([{"id":"a","pose":"stand"}]); raised=stage.checked([{"id":"a","pose":"stand","limbs":up}])
assert stage.held(one[0])==stage.POSES["stand"]["words"] and "the left arm is raised high above the head" in stage.held(raised[0]) and "the right" not in stage.held(raised[0]) and "hanging" not in stage.held(raised[0])
assert "the hand raised beside the head" in stage.held(stage.checked([{"id":"a","pose":"stand","limbs":{"larm":[1,0,0],"lfore":[.3,1,0]}}])[0])
assert "raised high" in stage.moves({"stage":one,"stage_end":raised}) and not stage.moves({"stage":raised,"stage_end":raised})
LIMB=("spine","larm","rarm","lfore","rfore","lthigh","rthigh","lshin","rshin"); people=[p for p in stage.POSES.values() if "thing" not in p]
assert all(max(stage.apart(p,stage.POSES[stage.nearest(p)],k) for k in LIMB)<1 for p in people)
# a joint goes where the pointer is, from every side, and its bones keep their lengths
for turn in (0,70,180,-120):
    for angle in ("","high","low"):
        w=stage.checked([{"id":"a","pose":"stand","turn":turn}])[0]; cam=stage.setting({"stage":[w],"shot":"full","angle":angle},W,H)[1]; was=stage.Body(w).J
        for grip,dx,dy in (("lwri",.03,-.25),("rwri",-.03,-.1),("lelb",.01,-.03),("rank",.02,-.05),("neck",.01,0)):
            a,b,_=stage.GRIPS[grip]; x,y,_=stage.project(cam,was[grip]); to=(x/W+dx,y/H+dy); J=stage.Body({**w,"limbs":stage.pull(w,cam,grip,*to)}).J; long=lambda J: np.linalg.norm(J[grip]-J[b or a]); x,y,_=stage.project(cam,J[grip])
            assert abs(long(J)-long(was))<.01 and (grip in ("lelb","neck") or math.hypot(x/W-to[0],y/H-to[1])<.01),(turn,angle,grip,(x/W,y/H),to)
far=lambda J: np.linalg.norm(J["rwri"]-cam["pos"]); assert far(stage.Body({**w,"limbs":stage.pull(w,cam,"rwri",near=.2)}).J)<far(was)-.1
# a photo of a pose gives the pose back: what the reader would say about a body, instead of the models
SEES={11:"lsho",12:"rsho",13:"lelb",14:"relb",15:"lwri",16:"rwri",23:"lhip",24:"rhip",25:"lkne",26:"rkne",27:"lank",28:"rank",31:"ltoe",32:"rtoe"}
def photo(pose, turn, hidden=()):
    w=stage.checked([{"pose":pose,"turn":turn}]); cam=stage.setting({"stage":w,"shot":"full"},W,H)[1]; J=stage.Body(w[0]).J; P=np.zeros((33,3)); here=np.zeros(33,bool)
    for n,j in SEES.items(): v=J[j]-J["pelvis"]; P[n]=v@cam["right"],v@cam["up"],-(v@cam["f"]); here[n]=j not in hidden
    posed.people=lambda im: [(0,0)]; posed.look=lambda im,mid,far: (1,P,here,(0,0)); return posed.read(None)
for p in people:
    for turn in (0,50,-120):
        got=photo(p["name"],turn); off={k:stage.apart(p,got["limbs"],k) for k in LIMB if k!="spine"}
        assert max(off.values())<25 and abs((got["turn"]-turn+180)%360-180)<=40,(p["name"],turn,got["turn"],off)
got=photo("stand",0,("lhip","rhip","lkne","rkne","lank","rank","ltoe","rtoe","lwri")); assert set(got["limbs"])=={"larm","rarm","rfore"},got
posed.people=lambda im: []; assert posed.read(None) is None
# the head by hand: apart from the eyes, and no further than a neck goes
W=lambda head,gaze="ahead",**k: stage.checked([{"pose":"stand","gaze":gaze,"limbs":{"head":head},**k}])[0]
assert W([200,-90,90])["limbs"]["head"]==[73,-40,60] and all("limbs" not in W(h) for h in ([0,0,0],[1,2],"no",None,[1,2,float("nan")],[True,"3",{}]))
one=lambda *a,**k: (lambda b: (b.J["head"]-b.J["neck"],b.face(None,[b]),b.look(None,[b])))(stage.Body(W(*a,**k)))
h,f,e=one([50,0,0]); assert abs(math.degrees(math.atan2(f[0],f[2]))-50)<1 and np.allclose(f,e) and abs(h[0])<1e-6  # to their left, and the head stays over the neck
h,f,e=one([0,30,0]); assert h[0]>.04 and np.allclose(f,(0,0,1)); h,f,e=one([0,0,40]); assert h[2]>.06 and f[1]<-.6
h,f,e=one([50,0,0],"right"); assert abs(math.degrees(math.acos(f@e))-35)<1 and e[0]<f[0]  # the eyes go the other way, a little
h,f,e=one([0,0,0],"right"); assert np.allclose(f,e) and f[0]<-.5  # not set by hand: the head goes where the eyes go, as before
a,b=(stage.Body(W(h)).J["head"] for h in ([20,25,10],stage.mirrored({"head":[20,25,10]})["head"])); assert np.allclose(a*[-1,1,1],b)
assert "bowed, the chin down" in stage.held(W([0,0,30])) and "turned to their own right" in stage.held(W([-40,0,0])) and "head is" not in stage.held(W([5,5,5]))
s={"stage":[W([5,0,0])],"stage_end":[W([0,0,30])]}; assert "moves the head until it is bowed" in stage.moves(s),stage.moves(s); s["stage_end"]=[W([0,0,0])]; assert "upright and straight ahead" in stage.moves(s)
w=W([30,0,0]); cam=stage.camera([stage.Body(w)]); x,y,_=stage.project(cam,stage.Body(w).J["head"]); got=stage.pull(w,cam,"head",(x+12)/cam["w"],y/cam["h"]); X,Y,_=stage.project(cam,stage.Body({**w,"limbs":got}).J["head"]); assert abs(X-x-12)<3 and got["head"][0]==30 and abs(got["head"][1])>5,(X-x,got)
assert all(a<=v<=b for v,(a,b) in zip(stage.pull(w,cam,"head",0,1)["head"],stage.NECK))

print("stage self-check OK")
