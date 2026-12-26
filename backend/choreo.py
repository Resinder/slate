"""A move: how a body goes from one pose to the next, and when. A punch, a step, a bow. For one person, or for two of whom one feels what the other does.
Moves are files: frontend/examples/moves/<group>/<name>.json, see docs/architecture.md. A new file is a new move. `python choreo.py <name> <out.mp4>` shows one with the mannequins."""
import json, math, sys
from pathlib import Path
import numpy as np
import stage
from stage import V, unit, ry

FOLDER = Path(__file__).parent.parent/"frontend"/"examples"/"moves"
EASE = {"":lambda u: u*u*(3-2*u),"in":lambda u: u*u,"out":lambda u: 1-(1-u)**2,"even":lambda u: u,"on":lambda u: u*(2+u)/3}  # how the way to a moment is gone: softly, faster and faster, slower and slower, evenly, and faster still after an "in"
WAYS = (*stage.LIMBS,"nod"); HEAD = {"nod":(0,.3,0),"head":(0,0,0)}; TURNS = ("twist","hips"); NEAR = .06  # metres between a fist and what it lands on
def spot(ahead, up, side=0): return lambda b,by: b.J["head"]+(b.ahead*ahead+V(0,up,0)+np.cross(V(0,1,0),b.ahead)*side*(-1 if by=="lhan" else 1))*b.k
def trunk(low, side=0): return lambda b,by: b.J["chest"]*(1-low)+b.J["pelvis"]*low+(b.ahead*.11+np.cross(V(0,1,0),b.ahead)*side)*b.k
AIMS = {"face":spot(.09,-.03),"chin":spot(.08,-.09),"temple":spot(.05,.01,.085),"body":trunk(.45),"stomach":trunk(.6),"liver":trunk(.42,-.07),  # where a blow lands on somebody; the liver is on the right
    "glove":lambda b,by: max((b.J["lhan"],b.J["rhan"]),key=lambda h: h@b.ahead)+b.ahead*.04*b.k}

def limb(p, k):
    """Where a limb points in a pose that may not mention it: a hand goes along with its forearm."""
    return p.get(k) or (limb(p,k[0]+"fore") if k[1:]=="hand" else (.25 if k[0]=="l" else -.25,-.25,1) if k[1:]=="foot" else stage.rest(k))
def between(a, b, u):
    """The body on its way from a to b. Limbs turn, so that no arm gets shorter in between."""
    out={}
    for k in {*a,*b}&{*WAYS,*TURNS,"head","under","lift"}:
        if k in stage.LIMBS:
            x,y=(unit(V(*limb(p,k))) for p in (a,b)); w=math.acos(max(-1,min(1,x@y)))
            out[k]=(x if w<1e-4 else unit(x*(1-u)+y*u+V(1e-6,0,0)) if w>3.1 else (x*math.sin((1-u)*w)+y*math.sin(u*w))/math.sin(w)).tolist()
        else: x,y=(p.get(k,HEAD.get(k,.035 if k=="under" else 0)) for p in (a,b)); out[k]=[i+(j-i)*u for i,j in zip(x,y)] if k in HEAD else x+(y-x)*u
    return out

def track(role):
    """The moments of one person as whole bodies: [{t, body, at, turn, ...}]. at: where the hips are, so that the foot that carries (plant) stays where it stands."""
    out=[]; keys=sorted(role["keys"],key=lambda k: k["t"]); posed=[k for k in keys if k.get("pose")]; at=V(role["at"][0],0,role["at"][1]); turn=role["at"][2]; size=V(1,0,1)*role.get("tall",1.75)/1.75
    for k in keys:
        a=max((p for p in posed if p["t"]<=k["t"]),key=lambda p: p["t"]); b=min((p for p in posed if p["t"]>=k["t"]),key=lambda p: p["t"],default=a)  # a moment without a pose of its own lies on the way between two that have one
        body={**between(stage.POSES[a["pose"]]|a.get("limbs",{}),stage.POSES[b["pose"]]|b.get("limbs",{}),k.get("way",(k["t"]-a["t"])/((b["t"]-a["t"]) or 1))),**k.get("limbs",{})}; new=turn+k.get("turn",0); J=stage.joints(body)[0]; toes={s:J[s+"toe"]*size for s in "lr"}
        if out:
            foot=k.get("plant"); before=out[-1]
            if foot: at=at+ry(turn)@before["toes"][foot]-ry(new)@toes[foot]
            go=k.get("go",(0,0)); at=at+ry(turn)@V(go[0],0,go[1])
        turn=new; out.append({**k,"body":body,"at":at,"turn":turn,"size":size,"toes":toes})
    return out
def when(keys, t):
    """One person at a second of the move."""
    if t<=keys[0]["t"]: a=b=keys[0]; u=0
    else:
        n=next((n for n,k in enumerate(keys) if k["t"]>=t),len(keys)-1); a,b=keys[max(n-1,0)],keys[n]; u=EASE[b.get("ease","")](min(1,(t-a["t"])/((b["t"]-a["t"]) or 1)))
    body=between(a["body"],b["body"],u); turn=a["turn"]+(b["turn"]-a["turn"])*u; at=a["at"]+(b["at"]-a["at"])*u; foot=b.get("plant")
    if foot and u: at=a["at"]+ry(a["turn"])@a["toes"][foot]-ry(turn)@stage.joints(body)[0][foot+"toe"]*a["size"]+(b["at"]-a["at"]-(ry(a["turn"])@a["toes"][foot]-ry(b["turn"])@b["toes"][foot]))*u
    return body,at,turn
def long(move): return max(k["t"] for r in move["roles"] for k in r["keys"])
def bodies(move, tracks, t):
    """Everybody in the move at a second of it, for stage.picture."""
    out=[]
    for n,keys in enumerate(tracks): body,at,turn=when(keys,t); out.append(stage.Body({"id":"abcdefgh"[n],"who":"","pose":"stand","body":body,"x":at[0],"z":at[2],"turn":turn,"gaze":"ahead","tall":move["roles"][n].get("tall",1.75)}))
    return out

def mirrored(m):
    """The move in a mirror, see stage.mirrored: from an orthodox boxer to a southpaw, and everybody on the other side."""
    side=lambda k: {"l":"r","r":"l"}[k]; q=stage.mirrored({k:v for k,v in m.items() if k in ("name","words","stance","tags")})
    def names(n): other=stage.mirrored({"name":n})["name"]; return other if other in stage.POSES else n
    def key(k): return {**k,**({"pose":names(k["pose"])} if k.get("pose") else {}),**({"limbs":stage.mirrored(k["limbs"])} if "limbs" in k else {}),**({"plant":side(k["plant"])} if k.get("plant") else {}),**({"turn":-k["turn"]} if "turn" in k else {}),**({"go":[-k["go"][0],k["go"][1]]} if "go" in k else {})}
    return {**m,**q,"roles":[{**r,"at":[-r["at"][0],r["at"][1],-r["at"][2]],"keys":[key(k) for k in r["keys"]]} for r in m["roles"]],"blows":[{**b,"by":side(b["by"][0])+b["by"][1:]} for b in m.get("blows",[])]}

def legs(body, left, right):
    """The same body with its feet moved against the hips, in metres of somebody of 1.75; the knees do it. Up means that the hips go down."""
    J=stage.joints(body)[0]; B=stage.BONES; out={}
    for s,by in (("l",left),("r",right)):
        hip=J[s+"hip"]; to=J[s+"ank"]+V(*by)-hip; far=min(np.linalg.norm(to),B["thigh"]+B["shin"]-.004); d=unit(to); knee=J[s+"kne"]-hip; out_=unit(knee-d*(knee@d)+V(0,0,1e-6)); along=(B["thigh"]**2-B["shin"]**2+far*far)/2/far
        knee=d*along+out_*math.sqrt(max(B["thigh"]**2-along**2,0)); out|={s+"thigh":unit(knee).tolist(),s+"shin":unit(d*far-knee).tolist()}
    return body|out
def knees(body): return [180-math.degrees(math.acos(max(-1,min(1,unit(V(*body[s+"thigh"]))@unit(V(*body[s+"shin"])))))) for s in "lr"]
def bent(body, hand): return 180-math.degrees(math.acos(max(-1,min(1,unit(V(*limb(body,hand[0]+"arm")))@unit(V(*limb(body,hand[0]+"fore")))))))  # the angle in an elbow: 180 is a straight arm
def spin(v, n, degrees): a=math.radians(degrees); return v*math.cos(a)+np.cross(n,v)*math.sin(a)+n*(n@v)*(1-math.cos(a))
def aimed(body, hand, up, elbow=0):
    """The arm that strikes turned up in the shoulder by some degrees. elbow: opened this far first, on the line from the shoulder to the fist, so that who reaches up reaches farther."""
    s=hand[0]; way={k:unit(V(*limb(body,s+k))) for k in ("arm","fore","hand")}; more=elbow-bent(body,hand)
    if more>0:
        sho,elb,fist=(stage.joints(body)[0][k] for k in (s+"sho",s+"elb",hand)); line=unit(fist-sho); n=unit(np.cross(way["arm"],way["fore"])); way["fore"],way["hand"]=(spin(way[k],n,-more) for k in ("fore","hand"))
        new=way["arm"]*np.linalg.norm(elb-sho)+way["fore"]*np.linalg.norm(fist-elb); back=math.degrees(math.acos(max(-1,min(1,unit(new)@line)))); way={k:spin(v,n,back) for k,v in way.items()}
    J=stage.joints(body)[0]; n=np.cross(unit((J[hand]-J[s+"sho"])*V(1,0,1)),V(0,1,0))
    return body|{s+k:spin(v,n,up).tolist() for k,v in way.items()}
def rise(body, hand): J=stage.joints(body)[0]; return math.degrees(math.asin(unit(J[hand]-J[hand[0]+"sho"])[1]))  # degrees above level from the shoulder to the fist

PARTS = [("pelvis","chest",.10),("head","head",.085),*((s+a,s+b,r) for s in "lr" for a,b,r in (("sho","elb",.046),("elb","han",.032),("hip","kne",.066),("kne","ank",.043),("ank","toe",.035)))]  # how thick a body is, in metres
def inside(a, b, by):
    """How far two bodies are in each other, in metres; the arm that strikes (by) does not count, nor do the hands of the other one."""
    def points(b,out): return [np.concatenate(x) for x in zip(*((np.linspace(b.J[p],b.J[q],7),np.full(7,r*b.k)) for p,q,r in PARTS if (p,q) not in out))]
    (p,r),(q,s)=points(a,((by[0]+"sho",by[0]+"elb"),(by[0]+"elb",by))),points(b,(("lelb","lhan"),("relb","rhan"))); return float((r[:,None]+s[None]-np.linalg.norm(p[:,None]-q[None],axis=2)).max())
STEP = .32  # metres that one step takes a boxer in or out
STEEP, OPEN = 45, 160  # an estimate, no study found: degrees from level where a blow is no blow of its kind any more; and how far an elbow opens as the blow lands
def fit(move, tall=(1.75,1.75), at="", other="", apart=None):
    """The move for two people as they are, and "" or what keeps it from working. at: where the blow lands. other: the stance of the one who is hit. apart: metres between them at the beginning; who strikes steps in or out.
    What gives, in this order: how far they stand from each other, the knees as far as was measured, the arm (upwards the elbow opens before the shoulder turns, in a blow that ends with a straight arm), deep knees, and the arm again as far as STEEP."""
    m=json.loads(json.dumps(move)); blow=m["blows"][0]; by=blow["by"]; one,two=(m["roles"][blow[k]] for k in ("from","to")); at=blow["at"]=at or blow["at"]; one["tall"],two["tall"]=map(float,tall)
    if other and other!=m.get("stance",other):
        for k in two["keys"]:
            if k.get("pose"): k["pose"]=stage.mirrored({"name":k["pose"]})["name"]
            if k.get("plant"): k["plant"]={"l":"r","r":"l"}[k["plant"]]
    keys=one["keys"]; hit=next(n for n,k in enumerate(keys) if k["t"]==blow["t"]); full=keys[hit+1]; felt=next(n for n,k in enumerate(two["keys"]) if k["t"]>blow["t"]); low=at in ("body","stomach","liver")
    if low and at!=move["blows"][0]["at"]:
        end=two["keys"][felt+1]; end.pop("limbs",None); end["pose"]="hit in the body, "+(other or m.get("stance","orthodox")); two["keys"][felt]["limbs"]={"spine":[0,1,.12]}
    pace=lambda m: (lambda tr: np.linalg.norm(bodies(m,tr,m["blows"][0]["t"])[blow["from"]].J[by]-bodies(m,tr,m["blows"][0]["t"]-.01)[blow["from"]].J[by]))([track(r) for r in m["roles"]])
    was=pace(move); size=one["tall"]/1.75; there=lambda: bodies(m,[track(r) for r in m["roles"]],blow["t"])
    y=AIMS[at](there()[blow["to"]],by)[1]; tracks=track(one); land,reach=tracks[hit]["body"],tracks[hit+1]["body"]; held=stage.POSES[keys[hit]["pose"]].get("holds",{}).get("knees",(125,165))
    sink=turn=0.; opens=max(0,min(OPEN,bent(reach,by))-bent(land,by)); elbow=lambda a: bent(land,by)+opens*min(1,max(0,a)/20); shaped=lambda b,s,a: aimed(legs(b,(0,s,0),(0,s,0)),by,a,elbow(a)); steep=max(STEEP,abs(rise(land,by)))-rise(land,by); high=lambda s,a: stage.joints(shaped(land,s,a))[0][by][1]*size-y; miss=lambda s,a: abs(high(s,a))
    def until(good, a, b):  # the farthest from a toward b that is still good
        if good(b): return b
        for _ in range(9): a,b=((a+b)/2,b) if good((a+b)/2) else (a,(a+b)/2)
        return a
    for lo,hi,most in ((*held,25),(105,172,25),(105,172,90)):  # deeper or higher until the height is right or the joint is at its end
        if miss(sink,turn)>.005: up=high(sink,turn)<0; sink=until(lambda s: all(lo<=k<=hi for k in knees(legs(land,(0,s,0),(0,s,0)))) and (high(s,turn)<=0)==up,sink,-.12 if up else .4)
        if miss(sink,turn)>.005: up=high(sink,turn)<0; turn=until(lambda a: (high(sink,a)<=0)==up,turn,min(most,steep) if up else -min(most,steep+2*rise(land,by)))
    limbs=lambda b: {k:v for k,v in b.items() if k[1:] in ("thigh","shin") or k[0]==by[0] and k[1:] in ("arm","fore","hand")}
    keys[hit].setdefault("limbs",{}).update(limbs(shaped(land,sink,turn))); ends=shaped(reach,sink,turn); start=shaped(land,sink,turn)
    def crowded(by_):  # the other one stands where the fist arrives, turned a little so that the two are not in each other
        two["at"][2]=facing+by_
        for _ in range(2): a=there(); gap=a[blow["from"]].J[by]-AIMS[at](a[blow["to"]],by); two["at"][0]+=float(gap[0]); two["at"][1]+=float(gap[2])
        tr=[track(r) for r in m["roles"]]; return max(inside(a[blow["from"]],a[blow["to"]],by) for t in (0,blow["t"],full["t"],full["t"]+.12,keys[hit+2]["t"]) for a in [bodies(m,tr,t)])
    facing=two["at"][2]; tight=9.; turned_=0
    for t in (0,12,-12,24,-24,36,-36,48,-48):
        if (now:=crowded(t))<tight-.004: tight,turned_=now,t
        if tight<=0: break
    crowded(turned_)
    # the one who is hit goes along with the blow, and the fist stops where it would go through
    snap=two["keys"][felt].setdefault("limbs",{}); lean=0.; far=1.; mid=(lambda b: b.J["chest"]*.5+b.J["pelvis"]*.5) if low else lambda b: b.J["head"]
    def clear():
        full["limbs"]={**full.get("limbs",{}),**{k:v for k,v in between(start,ends,far).items() if k in limbs(ends) or k in ("spine","twist","hips")}}; tr=[track(r) for r in m["roles"]]; end=keys[hit+2]["t"]
        return min(np.linalg.norm((a[blow["from"]].J[by]-mid(a[blow["to"]]))*(V(1,0,1) if low else 1)) for t in np.linspace(blow["t"]+.004,end,14) for a in [bodies(m,tr,t)])>=(.075 if low else .085)*two["tall"]/1.75  # a belly gives way a little
    while not (ok:=clear()) and (lean<.3 or far>.1):
        if lean<.3 and not low: lean+=.06; s=snap.get("spine",[0,1,0]); snap["spine"]=[s[0],1,round(s[2]-.06,2)]
        else: lean=.3; far-=.15
    # a longer arm is a faster one: the times stretch until the fist lands as fast as before
    a,b,f=keys[hit-2]["t"],full["t"],float(pace(m)/was); warp=lambda t: round(t if t<=a else a+(t-a)*f if t<=b else t+(b-a)*(f-1),4)
    for k in [*one["keys"],*two["keys"],blow]: k["t"]=warp(k["t"])
    if apart is not None: walk(m,one,two,apart)
    far=np.linalg.norm((a:=there())[blow["from"]].J[by]-AIMS[at](a[blow["to"]],by)); why=""
    if miss(sink,turn)>NEAR or far>NEAR: why=f"The fist comes {miss(sink,turn)*100:.0f} cm too {'high' if stage.joints(start)[0][by][1]*size>y else 'low'} for the {at}."
    elif not ok: why="The fist would go through."
    elif tight>.03: why=f"The two would stand {tight*100:.0f} cm in each other: too close for this blow."
    return m,why
def reaches(move, tall=(1.75,1.75), other=""):
    """Where this blow can land on this person: what helps when it does not reach."""
    return [at for at in AIMS if at!="body" and not fit(move,tall,at,other)[1]]
def walk(m, one, two, apart):
    """Who strikes begins farther away, or nearer, and steps in or out before the move: one foot goes, then the other comes after."""
    size=one["tall"]/1.75; x,z=(two["at"][i]-one["at"][i] for i in (0,1)); go=math.sqrt(max(apart**2-x*x,0))-z; n=math.ceil(abs(go)/STEP-.02); guard=one["keys"][0]; base=stage.POSES[guard["pose"]]|guard.get("limbs",{}); front=max("lr",key=lambda s: stage.joints(base)[0][s+"toe"][2]); first=front if go>0 else {"l":"r","r":"l"}[front]; stay={"l":"r","r":"l"}[first]
    if not n: return
    d=go/n; wide=legs(base,*((0,0,d/2/size*(1 if s==first else -1)) for s in "lr")); new=[]
    for i in range(n): new+=[{"t":round(.2*i+.1,3),"moment":"steps "+("in" if go>0 else "out"),"pose":guard["pose"],"limbs":{k:wide[k] for k in ("lthigh","lshin","rthigh","rshin")},"plant":stay},{**guard,"t":round(.2*i+.2,3),"moment":"stands","plant":first}]
    for r in (one,two): r["keys"]=[r["keys"][0],*(new if r is one else []),*({**k,"t":round(k["t"]+.2*n,4)} for k in r["keys"][1:])]
    for b in m["blows"]: b["t"]=round(b["t"]+.2*n,4)
    two["at"][1]+=float(d*n)

def wrong(m):
    """What keeps this from being a move, in words; "" when nothing does. For files that somebody else wrote."""
    real=stage.real; ways=lambda l: isinstance(l,dict) and all(k in WAYS and stage.way(v) or k in TURNS and real(v) and abs(v)<=90 or k=="head" and (v==[0,0,0] or stage.bowed(v)==v) for k,v in l.items()); roles=m.get("roles") if isinstance(m,dict) else None
    if not (isinstance(roles,list) and 1<=len(roles)<=stage.MOST and all(isinstance(r,dict) for r in roles) and all(isinstance(m.get(k),str) and m[k].strip() for k in ("name","words","source")) and isinstance(m.get("blows",[]),list) and isinstance(m.get("tags",[]),list) and all(isinstance(t,str) for t in m.get("tags",[])) and isinstance(m.get("stance",""),str)): return "A move has a name, words, a source and one to four roles; tags and blows are lists."
    for r in roles:
        keys=r.get("keys"); who=r["role"] if isinstance(r.get("role"),str) and r["role"] else "somebody"
        if not (isinstance(r.get("at"),list) and len(r["at"])==3 and all(map(real,r["at"]))): return f"Where {who} stands is missing: metres to the left, metres ahead, degrees turned."
        if not (real(r.get("tall",1.75)) and .8<=r.get("tall",1.75)<=2.3): return f"{who} is between 0.8 and 2.3 metres tall."
        if not (isinstance(keys,list) and len(keys)>1 and all(isinstance(k,dict) and real(k.get("t")) and 0<=k["t"]<=60 for k in keys)): return f"{who} needs at least two moments, each with its second."
        if len({k["t"] for k in keys})<len(keys) or min(k["t"] for k in keys)!=0 or not min(keys,key=lambda k: k["t"]).get("pose"): return f"The moments of {who} begin at second 0 with a pose, and no two are at the same second."
        for k in keys:
            if not all(isinstance(k.get(n,""),str) for n in ("pose","ease","moment","plant")) or k.get("pose") and (k["pose"] not in stage.POSES or "thing" in stage.POSES[k["pose"]]) or not ways(k.get("limbs",{})) or k.get("plant") not in (None,"l","r") or k.get("ease","") not in EASE or not (real(k.get("turn",0)) and abs(k.get("turn",0))<=3600) or not (real(k.get("way",0)) and 0<=k.get("way",0)<=1) or not (isinstance(g:=k.get("go",[0,0]),list) and len(g)==2 and all(map(real,g))): return f"The moment of {who} at {k['t']} s says something that no body does."
    for b in m.get("blows",[]):
        if not (isinstance(b,dict) and all(type(b.get(k)) is int and 0<=b[k]<len(roles) for k in ("from","to")) and isinstance(b.get("by"),str) and isinstance(b.get("at"),str) and b["from"]!=b["to"] and b.get("by") in ("lhan","rhan") and b.get("at") in AIMS and real(b.get("t")) and real(b.get("delay")) and b["delay"]>=0): return "A blow says who strikes whom, with which hand, where, when, and after how long it is felt."
        a=bodies(m,[track(r) for r in roles],b["t"]); far=np.linalg.norm(a[b["from"]].J[b["by"]]-AIMS[b["at"]](a[b["to"]],b["by"]))
        if far>NEAR: return f"The blow at {b['t']} s misses by {far*100:.0f} cm."
    return ""

MOVES = {m["name"]:{**m,"group":f.parent.name} for f in sorted(FOLDER.glob("*/*.json")) for m in [json.loads(f.read_text(encoding="utf-8"))]}
MOVES |= {q["name"]:q for m in list(MOVES.values()) if m.get("stance") for q in [mirrored(m)]}

def frames(move, fps=24, w=832, h=480, angle="profile", slow=1):
    """The move as pictures (BGR) from a camera that stands still and has room for all of it. slow: 4 makes one second last four."""
    tracks=[track(r) for r in move["roles"]]; n=max(2,round(long(move)*slow*fps)+1); all_=[bodies(move,tracks,min(long(move),i/fps/slow)) for i in range(n)]
    cam=stage.camera([b for i in all_[::max(1,n//12)] for b in i],"full",angle,"",w,h)
    for now in all_: yield stage.picture(now,cam)

if __name__=="__main__":
    import cv2
    m=MOVES[sys.argv[1]]; out=cv2.VideoWriter(sys.argv[2],cv2.VideoWriter_fourcc(*"mp4v"),24,(480,320)); [out.write(f) for f in frames(m,24,480,320,slow=4)]; out.release(); print(sys.argv[2])
