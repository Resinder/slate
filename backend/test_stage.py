"""Self-check of the stage: what the camera sees and what the words say must agree. `python test_stage.py`"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import config, stage

W,H=832,480
def seen(end=False, **k): s={**k,"stage":stage.checked(k.get("stage")),"stage_end":stage.checked(k.get("stage_end"))}; return (*stage.setting(s,W,H,end),s)
def height(cam): return math.degrees(math.asin(-cam["f"][1]))  # degrees the camera looks down

# every word of the scene's choices has a camera
assert set(stage.SHOT)|set(stage.CLOSE)>=set(config.SHOTS) and set(stage.ANGLE)>=set(config.ANGLES) and set(stage.LENS)>=set(config.LENSES)
assert set(stage.MOVE)|set(stage.TURN)|set(stage.SLIDE)|set(stage.WITH)|{"static","handheld"}==set(config.MOTION_EN)
assert all(a["from"] in stage.POSES and a["to"] in stage.POSES for a in stage.ACTIONS.values())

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
# the picture: the first mannequin is blue, the second orange
bodies,cam,_=seen(stage=two,shot="full"); im=stage.picture(bodies,cam); assert im.shape==(H,W,3)
for n,(_,colour) in enumerate(stage.COLOURS[:2]):
    x,y,_=stage.project(cam,(bodies[n].J["pelvis"]+bodies[n].J["chest"])/2); got=im[int(y),int(x)].astype(float); assert np.argmax(got)==np.argmax(colour),(n,got)
jpg,cam,out=stage.preview(s,480,832); assert jpg[:2]==b"\xff\xd8" and set(cam)=={"at","to","high","half"} and set(out)<={p["id"] for p in s["stage"]}
far={"shot":"close-up","stage":stage.checked([{"id":"a","pose":"stand"},{"id":"b","pose":"stand","x":7}])}; assert stage.preview(far,832,480)[2]==["b"]  # the page says who a close-up leaves out
print("stage self-check OK")
