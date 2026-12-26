"""Self-check for the sound around a cut: effects go on where the picture does. Made-up tones and real ffmpeg, no model. Run: python test_cuts.py"""
import sys, os, json, re, wave
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch
TMP=scratch.folder(); config.DATA=TMP/"data"; config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.COMFY_OUT=TMP/"back"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()  # before the imports below copy them
import numpy as np, film, pipeline as P
OUT=config.OUTDIR; RATE=48000; MADE=[]

def tone(name, hz, sec=12, grows=False):
    """A tone; one that grows says by its level which second of it is heard."""
    t=np.arange(int(sec*RATE))/RATE; x=.4*np.cos(2*np.pi*hz*t)*(t/sec if grows else 1)
    with wave.open(str(OUT/name),"wb") as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(RATE); f.writeframes((np.repeat(x,2)*32767).astype("<i2").tobytes())
    return name
def made(*scenes, **settings):
    """A film of these scenes: sec, words (what is heard), wav (its recording), and what a scene or a take has besides."""
    ctx=film.create("x","film","",{"fmt":"Custom","cw":64,"ch":64,"sfx":True,"music":False,"narrate":False,"match":False,"qc_check":False,**settings},{"scenes":[{} for _ in scenes]})
    for n,(s,x) in enumerate(zip(ctx["scenes"],scenes)):
        x=dict(x); t={"clip":f"{s['id']}.mp4","size":[64,64],"sec":x.pop("sec",4),"fps":24,"image":None,"follows":None,**x.pop("take",{})}; (OUT/t["clip"]).touch()
        s.update(takes=[t],take=0,sound=x.pop("words",f"sound {n}")); w=x.pop("wav",None)
        if w: s["sfx"]={"of":s["sound"],"wav":w,"sec":P.ff_dur(OUT/w)}
        s.update(x)
    return ctx
def heard(ctx, which=1):
    """The effects (0: the voices) of the film as samples, and the second at which each scene begins."""
    takes=[film.take(ctx,s) for s in ctx["scenes"]]; secs=[b-a for a,b in film.spans(ctx).values()]
    f=film.tracks(ctx,takes,secs,[(None,0)]*len(secs),[(0,0)]*len(secs),sum(secs),lambda name:TMP/name)[which]
    with wave.open(str(f)) as w: x=np.frombuffer(w.readframes(w.getnframes()),"<i2").reshape(-1,w.getnchannels())[:,0]/32768
    return x,[sum(secs[:i]) for i in range(len(secs))]
def level(x, a, b): return float(np.sqrt(np.mean(x[round(a*RATE):round(b*RATE)]**2)))
def levels(x, a, b, step=.02): return [level(x,t,t+step) for t in np.arange(a,b-step/2,step)]
def part(x, hz, a, b):
    """How loud one of the tones is between two seconds."""
    y=x[round(a*RATE):round(b*RATE)]; return float(abs(np.mean(y*np.exp(-2j*np.pi*hz*np.arange(len(y))/RATE)))*2)
def clicks(x, a, b):
    """The largest bend from one sample to the next: a sound that breaks off has a much larger one than a tone."""
    return float(np.abs(np.diff(x[round(a*RATE):round(b*RATE)],2)).max())

def test_goes_on():
    """The old sound goes on under the new one, and they cross with one level: no dip, no bump, no click."""
    a,b=tone("a.wav",300),tone("b.wav",1130); x,(_,cut)=heard(made({"wav":a},{"wav":b,"continues":True})); full=level(x,1,2)
    got=levels(x,cut-.3,cut+1.3,.1); assert .85*full<min(got) and max(got)<1.15*full, (full,got)
    assert part(x,300,cut+.1,cut+.2)>.15 and part(x,300,cut+.9,cut+1.2)<.005 and part(x,1130,cut-.3,cut)<.005 and part(x,1130,cut+.9,cut+1.2)>.25, "they do not cross after the cut"
    assert clicks(x,cut-.2,cut+1.2)<1.5*clicks(x,cut+1.5,cut+2), "a click"
    # a short scene: never longer than half of it
    x,(_,cut,_)=heard(made({"wav":a},{"wav":b,"continues":True,"sec":.6},{"wav":a})); assert part(x,300,cut+.31,cut+.5)<.01, "too long for this scene"
    # little is left of the old recording: they cross as long as there is something
    x,(_,cut)=heard(made({"wav":tone("short.wav",300,4.3)},{"wav":b,"continues":True})); assert min(levels(x,cut-.3,cut+1,.1))>.85*level(x,1,2) and clicks(x,cut-.2,cut+1)<1.5*clicks(x,cut+1.5,cut+2)

def test_change_of_place():
    """A hard cut stays one: the old sound is gone at the cut, without a click."""
    a,b=tone("a.wav",300),tone("b.wav",1130); x,(_,cut)=heard(made({"wav":a,"sec":4.0007},{"wav":b}))
    assert part(x,300,cut+.005,cut+.1)<.02 and level(x,cut-.1,cut-.06)>.9*level(x,1,2) and level(x,cut+.06,cut+.1)>.9*level(x,cut+1,cut+2), "not a cut"
    assert clicks(x,cut-.1,cut+.1)<1.5*clicks(x,cut+1.5,cut+2), "a click"

def test_one_recording():
    """Scenes that go on and sound the same share one recording: it runs on from where it stopped, through trims and other volumes."""
    a=tone("grows.wav",300,12,True); same={"words":"rain","continues":True}; ctx=made({"words":"rain","wav":a},same,same); x,at=heard(ctx)
    full=.4/2**.5; right=lambda x,t,second,v=1: abs(level(x,t,t+.05)-full*v*(second+.025)/12)<.006
    assert all(right(x,t,t) for t in (.5,*(c+d for c in at[1:] for d in (-.06,-.02,.01,.5,2)))), levels(x,3.5,4.5,.05)
    assert clicks(x,3,9)<1.5*clicks(x,10,11), "a click"
    # what is left out at the start of the first scene is left out of the sound; in a later one the sound runs on
    ctx["scenes"][0]["takes"][0]["trim"]=[1,.5]; ctx["scenes"][1]["takes"][0]["trim"]=[1,0]; x,at=heard(ctx); assert all(right(x,t,1+t) for t in (.5,at[1]-.06,at[1]+.01,at[2]+.5)), at
    ctx["scenes"][1]["vol"]=50; x,at=heard(ctx); assert right(x,at[1]-.06,at[1]+.94) and right(x,at[1]+.06,at[1]+1.06,.5) and right(x,at[2]+.06,at[2]+1.06) and clicks(x,3,7)<2.5*clicks(x,7,8), "the volume of one scene"

def test_parts_of_a_clip():
    """A clip that was cut in two sounds as it did before, its own sound and its effects, also under a voice."""
    a=tone("grows.wav",300,12,True); full=.4/2**.5
    for more in ({"sound":a,"source":"own.mp4"},{}):
        for speech in ((True,False) if more else (False,)):
            # [4-1/24: as split() of timeline.js does it, the join leaves out the first picture of the second part
            cut=lambda trim: {"words":"rain","speech":speech,"take":{"clip":"one.mp4","sec":10,"trim":trim,**more},**({} if more else {"wav":a})}
            x,at=heard(made(cut([0,6]),cut([4-1/24 if more else 4,0])),0 if speech else 1); got=[(level(x,t,t+.02),full*(t+.01)/12) for t in np.arange(3.8,4.2,.02)]
            assert all(abs(g-w)<(.002 if more else .01) for g,w in got) and clicks(x,3.5,4.5)<1.5*clicks(x,6,7), (more,speech,got)

def test_transition():
    """Under a transition the old sound dies away and the new one is there at once, as before."""
    a,b=tone("a.wav",300),tone("b.wav",1130); x,(_,cut)=heard(made({"wav":a,"take":{"trim":[0,1]}},{"wav":b,"enter":"dissolve","enter_sec":.8}))
    old=[part(x,300,cut+t,cut+t+.1) for t in (0,.2,.4,.6)]; assert old==sorted(old,reverse=True) and old[0]>.3 and part(x,300,cut+.85,cut+1)<.01 and part(x,1130,cut+.1,cut+.2)>.35, old
    assert clicks(x,cut-.2,cut+1)<1.5*clicks(x,cut+1.5,cut+2), "a click"

def test_laid_sounds():
    """Sounds of the user's own lie where they were put, with the effects and with the voices."""
    for talk in (True,False):
        ctx=made({},{"continues":True}); ctx["sounds"]=[{"wav":tone("own.wav",700,2),"at":3.5,"from":0,"len":1,"vol":100,"talk":talk,"fade":False}]; x,_=heard(ctx,0 if talk else 1)
        assert part(x,700,3.6,4.4)>.35 and level(x,3,3.45)<.001 and level(x,4.55,5)<.001, talk

def test_made_once():
    """One recording is made for scenes that share it, long enough for all; another version is one for all of them too."""
    P.in_english=lambda x: x
    def g_sfx(words, sec): MADE.append((words,sec)); return OUT/tone(f"made{len(MADE)}.wav",300,sec+1)
    P.g_sfx=g_sfx; same={"words":"rain","continues":True}; ctx=made({"words":"rain"},same,{"words":"wind","continues":True},{"words":"wind"})
    before=film.estimate(ctx); film.effects({},ctx); assert MADE==[("rain",8),("wind",4),("wind",4)] and before>film.estimate(ctx)==0, (MADE,before)
    seen=lambda: [(e:=s["effect"])["fresh"] and (e["wav"],round(e["at"],2)) for s in film.view(ctx)["scenes"]]; one,two,*rest=seen(); assert one[0]==two[0] and (one[1],two[1])==(0,4) and rest[0]!=rest[1], seen()
    film.effects({},ctx); assert len(MADE)==3, "made again"
    film.render({},ctx,"sound",ctx["scenes"][1]["id"]); assert MADE[3:]==[("rain",8)] and seen()[0][0]==seen()[1][0]!=one[0] and (OUT/one[0]).is_file(), (MADE,seen())
    # tried in the second scene before the first has one: it is heard in both
    ctx=made({"words":"rain"},same); MADE.clear(); film.render({},ctx,"sound",ctx["scenes"][1]["id"]); assert MADE==[("rain",8)] and all(seen()), MADE
    # a minute is the most; then another one takes over
    ctx=made(*[{"words":"rain","sec":25,"continues":n>0} for n in range(3)]); MADE.clear(); film.effects({},ctx); assert MADE==[("rain",50),("rain",25)] and all(seen()), MADE

def test_versions():
    """The effects from before stay: one of them can go into the film again, and nothing is made for that."""
    P.in_english=lambda x: x; n=[0]
    def g_sfx(words, sec): n[0]+=1; MADE.append((words,sec)); return OUT/tone(f"version{n[0]}.wav",300,sec+1)
    P.g_sfx=g_sfx; first=tone("first.wav",200,9); ctx=made({"words":"rain","wav":first},{"words":"rain","continues":True}); a,b=(s["id"] for s in ctx["scenes"]); MADE.clear()
    view=lambda: film.view(ctx)["scenes"]; has=lambda i=0: [x["wav"] for x in view()[i]["effect"]["versions"]]; now=lambda: view()[0]["effect"]["wav"]
    use=lambda wav,sid=a: film.edit(ctx,{"scenes":[{**s,**({"noise":wav} if s["id"]==sid else {})} for s in view()]})
    assert has()==[first], "a film from before has one version"
    film.render({},ctx,"sound",b); second=now(); assert has()==has(1)==[first,second] and view()[1]["effect"]["from"]==a and "noises" not in view()[0], view()
    was=film.signature(ctx); use(first); assert now()==first and view()[1]["effect"]["wav"]==first and has()==[first,second] and len(MADE)==1 and film.signature(ctx)!=was
    use("other.wav"); use("../first.wav"); assert now()==first, "only a version of its own"
    # undo brings the choice back, and forgets no version
    shot=json.dumps(ctx); film.render({},ctx,"sound",a); assert len(has())==3 and now()!=first; film.go_back(ctx,shot); assert now()==first and len(has())==3, has()
    # a copy of the scene has a file of its own
    copy=film.twin(ctx["scenes"][0],"abcdef"); assert copy["sfx"]["wav"]!=first and (OUT/copy["sfx"]["wav"]).is_file() and "noises" not in copy
    # one that is too short for the scenes is not offered
    ctx["scenes"][0]["noises"].append({"of":"rain","wav":tone("short.wav",300,5),"sec":5}); assert "short.wav" not in has(); ctx["scenes"][0]["noises"].pop()
    for _ in range(film.VERSIONS): film.render({},ctx,"sound",a)
    assert len(has())==film.VERSIONS and first not in has() and not (OUT/first).exists() and not (OUT/second).exists() and all((OUT/x).is_file() for x in has()), has()
    old=has(); film.edit(ctx,{"scenes":[{**s,"sound":"wind"} for s in view()]}); film.effects({},ctx); assert len(has())==1 and not any((OUT/x).exists() for x in old), "made from other words"

def test_older_film():
    """A film from before keeps its recordings. It wants a new mix only when that would sound different."""
    a,b=tone("a.wav",300),tone("b.wav",1130); cut=made({"wav":a},{"wav":b}); assert "goes_on" not in json.dumps(film.signature(cut))
    ctx=made({"wav":a},{"wav":b}); was=film.signature(ctx); ctx["scenes"][1]["continues"]=True; assert film.signature(ctx)!=was, "the sound of the cut is different"
    ctx["settings"]["sfx"]=False; was=film.signature(ctx); ctx["scenes"][1]["continues"]=False; assert film.signature(ctx)==was, "without effects nothing is"

def test_place():
    """The sound of a place runs on under all scenes there, round and round, and goes on after a scene elsewhere; it is no voice, and nothing is guessed from the picture beside it."""
    tone("room.wav",440,7); P.looped(OUT/"room.wav",OUT/"loop.flac"); sec=P.ff_dur(OUT/"loop.flac"); assert abs(sec-5)<.01,sec
    ctx=made(*[{"words":"","visual":"a kiosk"}]*4); room=film.new_member(kind="place",name="Kiosk"); room["sample"]={"wav":"loop.flac","name":"hum","sec":sec,"air":True}; ctx["cast"]=[room]
    for i in (0,1,3): ctx["scenes"][i]["cast"]=[room["id"]]
    old=film.signature(ctx); x,at=heard(ctx); full=level(x,1,2); assert .008<full<.03 and level(x,8.1,11.9)<.0002, "heard where it is not"  # half as loud as an effect
    assert min(levels(x,.1,7.9))>.85*full and clicks(x,.1,7.9)<2*clicks(x,1,2), "the seam or the cut is heard"  # 5 s long, in 8 s of film
    assert not any(film.sounds(ctx,ctx["scenes"][i]) for i in (0,1,3)) and film.sounds(ctx,ctx["scenes"][2]) and film.view(ctx)["scenes"][0]["air"]=={"wav":"loop.flac","sec":sec,"name":"hum"} and film.view(ctx)["scenes"][2]["air"] is None
    ctx["scenes"][0]["speaker"]=room["id"]; assert film.voice_of(ctx,ctx["scenes"][0])[:2]==(None,"cast:"+room["id"])
    # it goes on where it stopped: one that grows is at the same second after the scene elsewhere
    tone("grows.wav",300,20,True); room["sample"].update(wav="grows.wav",sec=20); assert film.signature(ctx)!=old; x,at=heard(ctx); full=.5*.4/2**.5
    assert all(abs(level(x,t,t+.05)-full*s/20)<.004 for t,s in ((2,2),(6,6),(12.5,8.5),(15,11))), [level(x,t,t+.05) for t in (2,6,12.5,15)]
    # an effect that somebody described lies over it; a video with a sound of its own has its place in it
    ctx["scenes"][0].update(sound="a bell",sfx={"of":"a bell","wav":tone("bell.wav",1130),"sec":12}); x,_=heard(ctx); assert part(x,1130,1,2)>.3 and part(x,300,3,3.5)>.02
    # loud or quiet, even or with a bang: every place comes out alike, without the bang
    lufs=lambda f: float(re.findall(r"I:\s+(-?[\d.]+) LUFS",P.ff("-i",f,"-af","ebur128","-f","null","-"))[-1]); got=[]
    for n,vol in (("soft",.02),("loud",.6)): P.ff("-f","lavfi","-i",f"anoisesrc=d=20:c=pink:a={vol}:seed=1","-f","lavfi","-i","sine=900:d=0.1","-filter_complex","[1]volume=8,adelay=9000[b];[0][b]amix=2:duration=first:normalize=0",OUT/f"{n}.wav"); f=P.looped(OUT/f"{n}.wav",OUT/f"{n}.flac"); got.append((lufs(f),P.loudest(f)))
    assert all(-33<l<-27 and top<=-11.5 for l,top in got), got; assert not list(OUT.glob("*_even.wav"))
    ctx["scenes"][0]["takes"][0]["sound"]="bell.wav"; assert film.air(ctx,ctx["scenes"][0]) is None
    for bad,why in ((tone("short.wav",300,3),"four seconds"),):
        try: P.looped(OUT/bad,OUT/"no.flac"); assert 0
        except ValueError as e: assert why in str(e)

if __name__=="__main__":
    for name,test in list(globals().items()):
        if name.startswith("test_"): test()
    print("cuts self-check OK")
