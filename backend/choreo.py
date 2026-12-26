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
AIMS = {"face":lambda b: b.J["head"]+(b.ahead*.09-V(0,.03,0))*b.k,"chin":lambda b: b.J["head"]+(b.ahead*.08-V(0,.09,0))*b.k,"body":lambda b: (b.J["chest"]*.55+b.J["pelvis"]*.45)+b.ahead*.11*b.k}  # where a blow lands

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
    out=[]; keys=sorted(role["keys"],key=lambda k: k["t"]); posed=[k for k in keys if k.get("pose")]; at=V(role["at"][0],0,role["at"][1]); turn=role["at"][2]
    for k in keys:
        a=max((p for p in posed if p["t"]<=k["t"]),key=lambda p: p["t"]); b=min((p for p in posed if p["t"]>=k["t"]),key=lambda p: p["t"],default=a)  # a moment without a pose of its own lies on the way between two that have one
        body={**between(stage.POSES[a["pose"]]|a.get("limbs",{}),stage.POSES[b["pose"]]|b.get("limbs",{}),k.get("way",(k["t"]-a["t"])/((b["t"]-a["t"]) or 1))),**k.get("limbs",{})}; new=turn+k.get("turn",0)
        if out:
            foot=k.get("plant"); before=out[-1]
            if foot: at=at+ry(turn)@stage.joints(before["body"])[0][foot+"toe"]*V(1,0,1)-ry(new)@stage.joints(body)[0][foot+"toe"]*V(1,0,1)
            go=k.get("go",(0,0)); at=at+ry(turn)@V(go[0],0,go[1])
        turn=new; out.append({**k,"body":body,"at":at,"turn":turn})
    return out
def when(keys, t):
    """One person at a second of the move."""
    if t<=keys[0]["t"]: a=b=keys[0]; u=0
    else:
        n=next((n for n,k in enumerate(keys) if k["t"]>=t),len(keys)-1); a,b=keys[max(n-1,0)],keys[n]; u=EASE[b.get("ease","")](min(1,(t-a["t"])/((b["t"]-a["t"]) or 1)))
    body=between(a["body"],b["body"],u); turn=a["turn"]+(b["turn"]-a["turn"])*u; at=a["at"]+(b["at"]-a["at"])*u; foot=b.get("plant")
    if foot and u: at=a["at"]+ry(a["turn"])@stage.joints(a["body"])[0][foot+"toe"]*V(1,0,1)-ry(turn)@stage.joints(body)[0][foot+"toe"]*V(1,0,1)+(b["at"]-a["at"]-(ry(a["turn"])@stage.joints(a["body"])[0][foot+"toe"]-ry(b["turn"])@stage.joints(b["body"])[0][foot+"toe"])*V(1,0,1))*u
    return body,at,turn
def long(move): return max(k["t"] for r in move["roles"] for k in r["keys"])
def bodies(move, tracks, t, tall=()):
    """Everybody in the move at a second of it, for stage.picture."""
    out=[]
    for n,keys in enumerate(tracks): body,at,turn=when(keys,t); out.append(stage.Body({"id":"abcdefgh"[n],"who":"","pose":"stand","body":body,"x":at[0],"z":at[2],"turn":turn,"gaze":"ahead","tall":tall[n] if n<len(tall) else 1.75}))
    return out

def mirrored(m):
    """The move in a mirror, see stage.mirrored: from an orthodox boxer to a southpaw, and everybody on the other side."""
    side=lambda k: {"l":"r","r":"l"}[k]; q=stage.mirrored({k:v for k,v in m.items() if k in ("name","words","stance","tags")})
    def names(n): other=stage.mirrored({"name":n})["name"]; return other if other in stage.POSES else n
    def key(k): return {**k,**({"pose":names(k["pose"])} if k.get("pose") else {}),**({"limbs":stage.mirrored(k["limbs"])} if "limbs" in k else {}),**({"plant":side(k["plant"])} if k.get("plant") else {}),**({"turn":-k["turn"]} if "turn" in k else {}),**({"go":[-k["go"][0],k["go"][1]]} if "go" in k else {})}
    return {**m,**q,"roles":[{**r,"at":[-r["at"][0],r["at"][1],-r["at"][2]],"keys":[key(k) for k in r["keys"]]} for r in m["roles"]],"blows":[{**b,"by":side(b["by"][0])+b["by"][1:]} for b in m.get("blows",[])]}

def wrong(m):
    """What keeps this from being a move, in words; "" when nothing does. For files that somebody else wrote."""
    real=stage.real; ways=lambda l: isinstance(l,dict) and all(k in WAYS and stage.way(v) or k in TURNS and real(v) and abs(v)<=90 or k=="head" and (v==[0,0,0] or stage.bowed(v)==v) for k,v in l.items()); roles=m.get("roles") if isinstance(m,dict) else None
    if not (isinstance(roles,list) and 1<=len(roles)<=stage.MOST and all(isinstance(r,dict) for r in roles) and all(isinstance(m.get(k),str) and m[k].strip() for k in ("name","words","source")) and isinstance(m.get("blows",[]),list) and isinstance(m.get("tags",[]),list) and all(isinstance(t,str) for t in m.get("tags",[])) and isinstance(m.get("stance",""),str)): return "A move has a name, words, a source and one to four roles; tags and blows are lists."
    for r in roles:
        keys=r.get("keys"); who=r["role"] if isinstance(r.get("role"),str) and r["role"] else "somebody"
        if not (isinstance(r.get("at"),list) and len(r["at"])==3 and all(map(real,r["at"]))): return f"Where {who} stands is missing: metres to the left, metres ahead, degrees turned."
        if not (isinstance(keys,list) and len(keys)>1 and all(isinstance(k,dict) and real(k.get("t")) and 0<=k["t"]<=60 for k in keys)): return f"{who} needs at least two moments, each with its second."
        if len({k["t"] for k in keys})<len(keys) or min(k["t"] for k in keys)!=0 or not min(keys,key=lambda k: k["t"]).get("pose"): return f"The moments of {who} begin at second 0 with a pose, and no two are at the same second."
        for k in keys:
            if not all(isinstance(k.get(n,""),str) for n in ("pose","ease","moment","plant")) or k.get("pose") and (k["pose"] not in stage.POSES or "thing" in stage.POSES[k["pose"]]) or not ways(k.get("limbs",{})) or k.get("plant") not in (None,"l","r") or k.get("ease","") not in EASE or not (real(k.get("turn",0)) and abs(k.get("turn",0))<=3600) or not (real(k.get("way",0)) and 0<=k.get("way",0)<=1) or not (isinstance(g:=k.get("go",[0,0]),list) and len(g)==2 and all(map(real,g))): return f"The moment of {who} at {k['t']} s says something that no body does."
    for b in m.get("blows",[]):
        if not (isinstance(b,dict) and all(type(b.get(k)) is int and 0<=b[k]<len(roles) for k in ("from","to")) and isinstance(b.get("by"),str) and isinstance(b.get("at"),str) and b["from"]!=b["to"] and b.get("by") in ("lhan","rhan") and b.get("at") in AIMS and real(b.get("t")) and real(b.get("delay")) and b["delay"]>=0): return "A blow says who strikes whom, with which hand, where, when, and after how long it is felt."
        a=bodies(m,[track(r) for r in roles],b["t"]); far=np.linalg.norm(a[b["from"]].J[b["by"]]-AIMS[b["at"]](a[b["to"]]))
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
