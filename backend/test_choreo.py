"""Self-check of the moves: files that say how a body goes from pose to pose, for one or for two. `python test_choreo.py`"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import choreo, stage

M=choreo.MOVES; assert M and not any("southpaw" in f.stem for f in choreo.FOLDER.glob("*/*.json"))
for n,m in M.items():
    assert not choreo.wrong(m),(n,choreo.wrong(m)); assert m["tags"] and all(k.get("moment") for r in m["roles"] for k in r["keys"]),n
    tracks=[choreo.track(r) for r in m["roles"]]; end=choreo.long(m); times=np.linspace(0,end,25); every=[choreo.bodies(m,tracks,t) for t in times]
    for i,r in enumerate(tracks):
        for t,now in zip(times,every):  # nobody gets longer or shorter arms and legs on the way, and nobody floats
            J=now[i].J; assert all(abs(np.linalg.norm(J[s+a]-J[s+b])-stage.BONES[l])<1e-3 for s in "lr" for a,b,l in (("sho","elb","arm"),("elb","wri","fore"),("hip","kne","thigh"),("kne","ank","shin"))) and 0<=min(v[1] for v in J.values())<.05,(n,t)
        for a,b in zip(r,r[1:]):  # the foot that carries stays where it stands
            if b.get("plant") and not b.get("go"): spots=[choreo.bodies(m,tracks,t)[i].J[b["plant"]+"toe"][[0,2]] for t in np.linspace(a["t"],b["t"],6)]; assert np.ptp(spots,axis=0).max()<.01,(n,b["moment"],np.ptp(spots,axis=0))
    for b in m.get("blows",[]):  # until it lands nothing is felt, and the fist does not go through the head
        still=[choreo.bodies(m,tracks,t)[b["to"]].J["head"] for t in np.linspace(0,b["t"]+b["delay"],6)]; assert np.ptp(still,axis=0).max()<.02,(n,"felt too early")
        now=lambda t: choreo.bodies(m,tracks,t); assert min(np.linalg.norm(a[b["from"]].J[b["by"]]-a[b["to"]].J["head"]) for t in np.linspace(b["t"]+.004,end,40) for a in [now(t)])>.08,(n,"goes through")
        assert np.linalg.norm(now(b["t"]+.1)[b["to"]].J["head"]-still[-1])>.05,(n,"is not felt")
    if "punch" in m["tags"]:  # five moments at least, the hips before the chest, and the fist is fastest on its way to the target
        me=tracks[0]; k={x["moment"]:x for x in me}; assert ["guard","load","drive","contact","full reach","return","guard"]==[x["moment"] for x in me],n
        done=lambda w: (k["drive"]["body"][w]-k["load"]["body"][w])/(k["contact"]["body"][w]-k["load"]["body"][w]); assert done("hips")>done("twist"),(n,done("hips"),done("twist"))
        by=m["blows"][0]["by"]; pace=lambda a,b: np.linalg.norm(now(b)[0].J[by]-now(a)[0].J[by])/(b-a); land=k["contact"]["t"]; v=[pace(t-.005,t) for t in land+np.arange(-20,13)*.005]; top=int(np.argmax(v))-20
        for x in {b["t"],next(k["t"] for k in me if k["t"]>b["t"])}: assert abs(choreo.rise(choreo.when(me,x)[0],b["by"]))<=choreo.STEEP+.5,(say,"the arm is too steep",choreo.rise(choreo.when(me,x)[0],b["by"]))
    want,spread={"hook":(11.2,2.0),"uppercut":(10.2,1.8)}.get(n.split(",")[0].split()[-1],(8.1,2.1)); assert abs(v[20]-want)<=spread and abs(top)<=5 and max(np.diff(v[:21]))<3.5,(n,top,np.round(v,1))  # m/s, Dinu and Louis 2020: fastest as it lands, without a jump on the way there

# a mirror: the other hand, the other side, and the same again when mirrored twice
a,b=M["cross, orthodox"],M["cross, southpaw"]; assert b["blows"][0]["by"]=="lhan" and b["roles"][1]["at"][0]==-a["roles"][1]["at"][0] and "straight left cross" in b["words"]
x,y=(choreo.bodies(m,[choreo.track(r) for r in m["roles"]],.17) for m in (a,b)); assert all(np.allclose(p.J["r"+k]*[-1,1,1],q.J["l"+k],atol=1e-3) for p,q in zip(x,y) for k in ("han","toe","kne"))
assert choreo.mirrored(choreo.mirrored(a))=={**a,"roles":choreo.mirrored(b)["roles"]} and choreo.mirrored(b)["roles"][0]["keys"]==a["roles"][0]["keys"]

# what others write is looked at before it is used, and the answer says what is wrong
def bad(change): m=copy.deepcopy(a); change(m); return choreo.wrong(m)
assert choreo.wrong(None) and choreo.wrong({}) and choreo.wrong({"name":"x","words":"y","source":"z","roles":[3]})
assert "source" in bad(lambda m: m.pop("source")) and "Where" in bad(lambda m: m["roles"][0].pop("at")) and "two moments" in bad(lambda m: m["roles"][0].update(keys=[{"t":0}])) and "second 0" in bad(lambda m: m["roles"][0]["keys"][0].update(t=.01))
assert "no body does" in bad(lambda m: m["roles"][0]["keys"][1].update(pose="fly")) and "no body does" in bad(lambda m: m["roles"][0]["keys"][1].update(limbs={"tail":[0,1,0]})) and "no body does" in bad(lambda m: m["roles"][0]["keys"][1].update(limbs={"larm":[0,0,0]})) and "no body does" in bad(lambda m: m["roles"][0]["keys"][1].update(limbs={"twist":400}))
for change in (lambda m: m.update(blows=None),lambda m: m.update(tags=None),lambda m: m.update(tags=[1]),lambda m: m.update(tags="box"),lambda m: m.update(name=["x"]),lambda m: m.update(stance=[1]),lambda m: m["roles"][0].update(role=["x"],keys=None),lambda m: m["blows"].append(None),
    *(lambda m,k=k,v=v: m["roles"][0]["keys"][1].update({k:v}) for k in ("pose","ease","plant","moment","limbs","turn","go","way") for v in (["x"],{"a":1},None,float("nan"),7e9)),*(lambda m,k=k,v=v: m["blows"][0].update({k:v}) for k in ("from","to","by","at","t","delay") for v in (["x"],{},None,"no",float("inf")))):
    assert isinstance(said:=bad(change),str) and said,"accepted"
assert "misses by" in bad(lambda m: m["roles"][1]["at"].__setitem__(1,2)) and "strikes whom" in bad(lambda m: m["blows"][0].update(to=0))

# one person alone, with the smallest file there can be; and a step ahead
bow={"name":"bow","words":"bows","source":"made up for this test","roles":[{"at":[0,0,0],"keys":[{"t":0,"pose":"stand"},{"t":1,"pose":"stand","limbs":{"spine":[0,.7,.7]},"go":[0,.5]}]}]}; assert not choreo.wrong(bow)
t=[choreo.track(bow["roles"][0])]; assert choreo.bodies(bow,t,0)[0].at[2]==0 and abs(choreo.bodies(bow,t,.5)[0].at[2]-.25)<1e-6 and abs(choreo.bodies(bow,t,9)[0].at[2]-.5)<1e-6
f=list(choreo.frames(bow,fps=4,w=96,h=64)); assert len(f)==5 and f[0].shape==(64,96,3) and (f[0]!=f[-1]).any() and len(list(choreo.frames(bow,fps=4,w=32,h=32,slow=2)))==9
# two people as they are: any height, any stance, any place that the blow can reach
def fits(n, tall, at, other="", apart=None):
    """"" when the blow works for these two, else what keeps it from working; whatever it claims to work is measured."""
    m,why=choreo.fit(M[n],tall,at,other,apart); say=(n,tall,at,other,apart)
    if why: return why
    assert not choreo.wrong(m),(say,choreo.wrong(m)); b=m["blows"][0]; tracks=[choreo.track(r) for r in m["roles"]]; now=lambda t: choreo.bodies(m,tracks,t); end=choreo.long(m); me=tracks[0]
    assert [x.who["tall"] for x in now(0)]==list(tall) and b["at"]==at
    assert max(choreo.inside(*now(t),b["by"]) for t in np.linspace(0,end,16))<=.08,(say,"in each other",[round(choreo.inside(*now(t),b["by"]),2) for t in np.linspace(0,end,16)])
    v=[np.linalg.norm(now(t)[0].J[b["by"]]-now(t-.005)[0].J[b["by"]])/.005 for t in b["t"]+np.arange(-16,9)*.005]; top=int(np.argmax(v))-16
    want,spread={"hook":(11.2,2.0),"uppercut":(10.2,1.8)}.get(n.split(",")[0].split()[-1],(8.1,2.1)); assert abs(v[16]-want)<=spread and abs(top)<=5,(say,top,np.round(v,1))
    for p,q in zip(me,me[1:]):
        if q.get("plant"): spots=[now(t)[0].J[q["plant"]+"toe"][[0,2]] for t in np.linspace(p["t"],q["t"],4)]; assert np.ptp(spots,axis=0).max()<.015,(say,q["moment"],np.ptp(spots,axis=0))
    if apart: x=[now(0)[i].at for i in (0,1)]; assert abs(np.linalg.norm(x[0]-x[1])-apart)<.02,(say,np.linalg.norm(x[0]-x[1]))
    return ""
if __name__=="__main__":
    PUNCH=[n for n in M if "punch" in M[n]["tags"]]; TALL=((1.75,1.75),(1.95,1.6),(1.6,1.95),(1.85,1.7),(1.3,1.35)); SPOTS=("face","chin","temple","stomach","liver","glove")
    for i,n in enumerate(PUNCH[:6]): assert not (said:=fits(n,(1.75,1.75),SPOTS[i])),(n,said)
    for i,tall in enumerate(TALL):  # every pair of heights, all four pairs of stances
        for j,(n,other) in enumerate(((PUNCH[i],"orthodox"),(PUNCH[(i+1)%6],"southpaw"),(PUNCH[6+i],"southpaw"),(PUNCH[6+(i+3)%6],"orthodox"))): said=fits(n,tall,SPOTS[(i+j)%6],other); assert not said or "each other" in said or tall==(1.6,1.95) and "too low" in said,(n,tall,said)
    for n in PUNCH[:6]:  # up at somebody a head taller: a straight arm gets there, a bent one does not
        said=fits(n,(1.6,1.95),"face"); assert ("too low" in said)==(not n.startswith(("jab","cross"))),(n,said)
        if not said: m=choreo.fit(M[n],(1.6,1.95),"face")[0]; assert 150<choreo.bent(choreo.when(choreo.track(m["roles"][0]),m["blows"][0]["t"])[0],m["blows"][0]["by"])<=choreo.OPEN+.5
    assert "face" not in (can:=choreo.reaches(M["lead hook, orthodox"],(1.6,1.95))) and "stomach" in can,can
    for apart in (.6,1.3,1.9): assert not fits("cross, orthodox",(1.8,1.7),"face","",apart)  # steps out, or in
    assert "too low for the face" in fits("jab, orthodox",(1.2,2.1),"face") and (can:=choreo.reaches(M["jab, orthodox"],(1.2,2.1))) and "stomach" in can and "face" not in can,can
    same=choreo.fit(M["cross, orthodox"])[0]; k=[x["body"] for x in choreo.track(same["roles"][0]) if x["moment"]=="contact"][0]; assert all(127<=x<=170 for x in choreo.knees(k)); assert M["cross, orthodox"]["roles"][0].get("tall") is None  # the file stays as it is
    assert "metres tall" in bad(lambda m: m["roles"][0].update(tall=9)) and "metres tall" in bad(lambda m: m["roles"][0].update(tall=["x"]))
    print("moves self-check OK:",len(M))
