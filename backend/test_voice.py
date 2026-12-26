"""Self-check for the narrator: pauses, lines spoken in one breath, the voice made for a film. Needs only ffmpeg. Run: python test_voice.py"""
import json, os, re, sys, wave
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import config, scratch; config.OUTDIR=scratch.folder()  # before pipeline copies it: never the user's films
import film, pipeline as P, planner
OUT=config.OUTDIR; RATE=48000

def spoken(name, *parts):
    """A recording: seconds of a voice (above 0) and of the faint noise between words (below 0), one after the other."""
    rng=np.random.default_rng(1); a=[]
    for sec in parts:
        n=round(abs(sec)*RATE); a.append(.3*np.sin(2*np.pi*200*np.arange(n)/RATE) if sec>0 else rng.normal(0,.0005,n))
    f=OUT/name; P.write_wav(f,np.concatenate(a)); return f
def rests(f): return [round(b-a,2) for a,b in P.quiet(P.read_wav(f))]
near=lambda a,b,by=.05: len(a)==len(b) and all(abs(x-y)<=by for x,y in zip(a,b))

def test_pauses():
    # the owner's sample: 1.32 s after a full stop, .18 after a question. The lengths follow the marks now, the voice itself stays
    text="Deniz o gece susmuştu. Peki bu sessizlik neydi? Kimse, hiç kimse bilmiyordu."
    f=spoken("a.wav",1.5,-1.32,1.7,-.18,.35,-.15,1.4); assert near(rests(f),[1.32,.18,.15]),rests(f)
    P.breathe(f,text); got=rests(f); assert .6<=got[0]<=.66 and .38<=got[1]<=.44 and .15<=got[2]<=.21,got
    assert abs(P.ff_dur(f)-(1.5+1.7+.35+1.4+sum(got)))<.05
    # what lies within the usual lengths stays as the engine said it: two pauses are never exactly the same
    f=spoken("a.wav",1.5,-.52,1.7,-.62,.35,-.24,1.4); was=f.read_bytes(); P.breathe(f,text); assert f.read_bytes()==was
    # a long stop where the text has no mark: it is a reason for another take, and shortened when none is better
    plain="Deniz o gece bütün kıyı boyunca sustu."; f=spoken("a.wav",1.2,-.6,1.5); assert .55<P.stray(f,plain)<.65; P.breathe(f,plain); assert rests(f)[0]<.2
    # small rests between words are how people speak
    f=spoken("a.wav",1.2,-.14,1.5); was=f.read_bytes(); assert not P.stray(f,plain); P.breathe(f,plain); assert f.read_bytes()==was
    # no join clicks: nothing in the rests is louder than the noise that was there
    f=spoken("a.wav",1.5,-1.32,1.7,-.18,.35,-.15,1.4); P.breathe(f,text); a=P.read_wav(f); s,e=P.quiet(a)[0]; assert abs(a[int((s+.03)*RATE):int((e-.03)*RATE)]).max()<.004
    f=spoken("a.wav",-.5); P.breathe(f,plain); f=spoken("a.wav",2); P.breathe(f,plain); P.breathe(f,"")  # nothing to do

def test_person():
    """How high somebody speaks tells whether a copied voice is still the same person."""
    def person(hz, sec=2, rough=.02):  # a throat: a buzz with overtones that get weaker, a melody around its own height, a rest and some hiss
        t=np.arange(round(sec*RATE))/RATE; at=2*np.pi*np.cumsum(hz*(1+.12*np.sin(2*np.pi*.8*t)))/RATE
        a=sum(np.sin(k*at)/k for k in range(1,12))*.1; a[len(a)//3:len(a)//3+RATE//4]=0; return (a+np.random.default_rng(1).normal(0,rough,len(a))).astype(np.float32)
    for hz in (85,130,210,300,380): assert abs(12*np.log2(P.height(person(hz))/hz))<1,(hz,P.height(person(hz)))
    assert not P.height(np.zeros(RATE,np.float32)) and not P.height(np.zeros(0,np.float32)) and not P.height(np.random.default_rng(1).normal(0,.1,RATE).astype(np.float32))  # a whisper has none
    # the natural voice now and then goes on as somebody else: then another take, at most four, and the nearest stays
    asked=[]; answers=[]; real=P.post,P.engines.ready; P.engines.ready=lambda *a: None
    def post(url, body, timeout=0): asked.append(body["seed"]); return answers.pop(0)
    def wav(hz): f=OUT/"p.wav"; P.write_wav(f,person(hz)); return f.read_bytes()
    P.post=post; ref=OUT/"ref.wav"; ref.write_bytes(wav(210)); out=OUT/"said.wav"; say=lambda me: (asked.clear(),P._say("x"*30,30,ref,7,out,me,"tr","","y"))
    try:
        answers[:]=[wav(225)]; say("natural"); assert asked==[7]
        answers[:]=[wav(120),wav(215)]; say("natural"); assert asked==[7,8] and abs(P.height(P.read_wav(out))-215)<13,(asked,P.height(P.read_wav(out)))
        answers[:]=[wav(120),wav(150),wav(320),wav(100)]; say("natural"); assert asked==[7,8,9,10] and abs(P.height(P.read_wav(out))-150)<9
        answers[:]=[wav(120)]; say("voice"); assert asked==[7]  # the others may be asked for a mood, which lifts a voice
        ref.write_bytes(spoken("hiss.wav",-2).read_bytes()); answers[:]=[wav(120)]; say("natural"); assert asked==[7]  # nothing to compare with
    finally: P.post,P.engines.ready=real; [f.unlink(missing_ok=True) for f in (OUT/"p.wav",ref,out,OUT/"hiss.wav")]

def test_asked():
    """Which engine reads, how often it is asked, and lines in one breath."""
    asked=[]; answers=[]; has=P.models.has; P.models.has=lambda sid: sid in ("steady","acting"); real=P.post,P.engines.ready,P.release; P.engines.ready=lambda *a: None; P.release=lambda e: None
    def post(url, body, timeout=0): asked.append((url,body)); return answers.pop(0).read_bytes()
    P.post=post; ref=spoken("ref.wav",2); text="Deniz o gece bütün kıyı boyunca sustu."
    say=lambda *a,**k: (asked.clear(),P.g_voice(*a,**k))[1]
    try:
        good=lambda: spoken("good.wav",2.6)
        answers[:]=[good()]; say(text,like=ref); assert asked[0][0].startswith(P.STEADY)
        answers[:]=[good()]; say(text,like=ref,steady=False); assert asked[0][0].startswith(P.VOICE)
        answers[:]=[good()]; say(text,like=ref,how="slower, as if telling a secret",steady=False); assert asked[0][0].startswith(P.VOICE) and asked[0][1]["input"].startswith("(slower")  # Drama 3 would play it
        answers[:]=[good()]; say(text,like=ref,how="crying",steady=False); assert asked[0][0].startswith(P.ACTED)
        # a stop in the wrong place: another take, and the one without it is kept
        answers[:]=[spoken("bad.wav",1.2,-.7,1.4),good()]; f=say(text,like=ref,steady=False); assert len(asked)==2 and not rests(f)
        answers[:]=[spoken("bad.wav",1.2,-.7,1.4)]; say(text,like=ref,acted_only=True); assert len(asked)==1  # a dub has its own times
        # one request, cut in the middle of the pauses between the lines
        lines=["Deniz o gece sustu.","Peki bu sessizlik neydi?","Kimse bilmiyordu"]; answers[:]=[spoken("three.wav",1.3,-.9,1.6,-.2,1.15)]; asked.clear()
        got=P.g_lines(lines,ref,steady=False); assert len(asked)==1 and asked[0][1]["input"]==" ".join(lines)+"."
        assert near([P.ff_dur(f) for f in got],[1.3,1.6,1.15],.25) and all(not rests(f) for f in got),[P.ff_dur(f) for f in got]
        # nobody can tell where a line ends: None, and nothing is left behind
        answers[:]=[spoken("one.wav",4)]*3; assert P.g_lines(lines,ref,steady=False) is None
    finally: P.models.has=has; P.post,P.engines.ready,P.release=real
    [f.unlink() for f in OUT.glob("voice_*") if f.name.count("_")==1]; assert not list(OUT.glob("voice_*")),list(OUT.glob("voice_*"))

def test_film():
    """The narrator of a film: a voice made for its tone, one breath for lines that follow each other, and what a change costs."""
    said=[]; n=iter(range(999)); real=P.g_voice,P.g_lines,P.release; P.release=lambda e: None
    def voice(text, like=None, **more): said.append(("one",text,like and Path(like).name,more)); f=OUT/f"voice_{next(n)}.wav"; os.replace(spoken("x.wav",1),f); return f
    def lines(texts, like, **more):
        said.append(("breath",list(texts),Path(like).name,more)); out=[OUT/f"voice_{next(n)}.wav" for _ in texts] if works[0] else None
        for f in out or (): os.replace(spoken("x.wav",1),f)
        return out
    P.g_voice,P.g_lines=voice,lines; works=[True]
    def new(*words, **settings):
        ctx=film.create("x","film","",{"lang":"tr","music":False,**settings},{"scenes":[{"visual":"sea","narration":w} for w in words]}); return ctx
    def speak(ctx): said.clear(); film.narrations({},ctx,ctx["scenes"]); return said
    long="Her akşam, lambalar yanmadan hemen önce, biri rıhtıma iner ve bekler."
    try:
        ctx=new(long,"Kimse onun adını bilmez.","Ama herkes onu tanır.",manner="dry documentary")
        got=speak(ctx); made=got[0]; assert made[0]=="one" and made[2] is None and made[3]["instruct"]=="dry documentary" and made[3]["steady"] is False and long in made[1] and len(made[1])>80,got
        teller=film.teller(ctx); assert got[1:]==[("breath",[s["narration"] for s in ctx["scenes"]],teller["wav"],{"steady":False,"lang":"tr","words":made[1]})],got  # what the voice to copy says goes along
        assert film.view(ctx)["teller"]==teller["wav"] and not film.view(ctx)["narrator"] and all(film.view(ctx)["scenes"][i]["line"]["fresh"] for i in range(3))
        assert not speak(ctx)
        # one line changed: the ones beside it are said with it, but keep their recordings
        was=[s["narr"]["wav"] for s in ctx["scenes"]]; ctx["scenes"][1]["narration"]="Kimse onun nereden geldiğini bilmez."; got=speak(ctx)
        assert [x[0] for x in got]==["breath"] and len(got[0][1])==3 and [s["narr"]["wav"]==w for s,w in zip(ctx["scenes"],was)]==[True,False,True],got
        # another tone: another voice, and undo finds the first one
        first=film.teller(ctx); ctx["settings"]["manner"]="warm storyteller"; assert not film.view(ctx)["scenes"][0]["line"]["fresh"]; assert speak(ctx)[0][3]["instruct"]=="warm storyteller"
        ctx["settings"]["manner"]="dry documentary"; assert film.teller(ctx)==first and [x[0] for x in speak(ctx)]==["breath"]
        # when the lines cannot be told apart, each is said alone
        works[0]=False; ctx["scenes"][0]["narration"]=long+" Hep."; assert [x[0] for x in speak(ctx)]==["breath","one"]; works[0]=True
        # with a direction of its own a line is said alone; a character, an own recording or a silent scene ends the breath
        ctx=new(long,"Kimse bilmez.","Sonra bir gün gelmedi.","Bekledik.",manner="x"); ctx["scenes"][2]["how"]="slower, darker"; got=speak(ctx)
        assert [x[0] for x in got]==["one","breath","one","one"] and got[1][1]==[long,"Kimse bilmez."] and got[-1][3]["how"]=="slower, darker",got
        # a voice of the user's own is copied as it is: no direction, no made voice
        ctx=new(long,"Kimse bilmez.",manner="dry documentary"); mine=OUT/f"{ctx['fid']}_mine.wav"; mine.write_bytes(spoken("x.wav",3).read_bytes()); film.attach(ctx,"voice","",{"wav":mine.name,"name":"Me","sec":3})
        assert speak(ctx)==[("breath",[long,"Kimse bilmez."],mine.name,{"steady":False,"lang":"tr"})] and not film.view(ctx)["teller"]
        # ZONOS3-Mini for who picks it
        ctx["settings"]["reader"]="steady"; assert not film.view(ctx)["scenes"][0]["line"]["fresh"] and speak(ctx)[0][3]["steady"] is True and "words" not in said[0][3]
        # a film from before: its recordings are still right, and a new line copies them
        ctx=new(long,"Kimse bilmez."); a=ctx["scenes"][0]; w=OUT/f"{ctx['fid']}_old.wav"; w.write_bytes(spoken("x.wav",1).read_bytes()); a["narr"]={"key":[long,"tr",""],"wav":w.name,"sec":1}
        got=speak(ctx); assert len(got)==1 and got[0][2]==w.name and got[0][3]["words"]==long and a["narr"]["wav"]==w.name and not film.view(ctx)["teller"],got
    finally: P.g_voice,P.g_lines,P.release=real

def test_writer():
    """The writer gives the narrator a direction for the film, and in few scenes one of its own."""
    scene=lambda how="",**k: {"visual":"sea","narration":"Bir söz.","how":how,**k}
    plan=lambda *s,**k: planner.normalize_plan({"scenes":list(s),**k})
    p=plan(scene(),scene("slower, darker"),scene(),manner=" Dry documentary. "); assert p["manner"]=="Dry documentary" and [s["how"] for s in p["scenes"]]==["","slower, darker",""],p
    assert [s["how"] for s in plan(scene(),scene("sad"),scene())["scenes"]]==["","",""]  # those words are for people who act
    assert [s["how"] for s in plan(scene("softly"),scene("darker"),scene())["scenes"]]==["","",""]  # everywhere is nowhere
    real=planner._plan; seen=[]; planner._plan=lambda sys,usr,*a: seen.append(usr)
    try: planner.plan_film("x",3,"Turkish"); assert '"manner"' in seen[0] and '"how"' in seen[0] and planner.ALOUD in seen[0]; planner.plan_ad("x",3,"Turkish",dialogue=True); assert planner.ALOUD in seen[1]
    finally: planner._plan=real
    ctx=film.create("x","film","",{},plan(scene(),manner="dry documentary")); assert ctx["settings"]["manner"]=="dry documentary"
    assert film.create("x","film","",{"manner":"mine"},plan(scene(),manner="dry documentary"))["settings"]["manner"]=="mine"

def test_master():
    """The voice keeps its own loud and soft in the finished film; sounds of the user's own are still brought together."""
    a=np.concatenate([np.sin(2*np.pi*200*np.arange(RATE*4)/RATE)*k for k in (.05,.2,.05,.2)]); f=OUT/"v.wav"; P.write_wav(f,a); v=OUT/"v.mp4"; P.ff("-f","lavfi","-i","color=s=64x64:r=8:d=16","-pix_fmt","yuv420p",v)
    def step(**k):
        out=P.master_mix(v,f,None,None,OUT/"m.mp4",**k); b=P.read_wav(out); db=lambda s: 20*np.log10(np.sqrt((b[int(s*RATE):int((s+2)*RATE)]**2).mean())); return db(13)-db(9)
    assert abs(step()-12)<1,step(); assert step(mixed=True)<11

if __name__=="__main__":
    for name,t in list(globals().items()):
        if name.startswith("test_"): t()
    print("voice self-check OK")
