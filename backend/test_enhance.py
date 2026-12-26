"""Breaths, pauses, fillers and words said twice in made recordings, where every one of them is known. Run: python test_enhance.py"""
import wave
import test_cuts as C  # first: it gives the films a folder of their own
import numpy as np
import enhance as E, film

R=E.RATE
def band(x, lo, hi): s=np.fft.rfft(x); f=np.fft.rfftfreq(len(x),1/R); s[(f<lo)|(f>hi)]=0; return np.fft.irfft(s,len(x))
def shape(n, up, down): e=np.ones(n); u,d=int(up*R),int(down*R); e[:u]=np.linspace(0,1,u); e[-d:]*=np.linspace(1,0,d); return e
def vowel(rng, sec, pitch, forms):
    """A voice: harmonics of a moving pitch through two or three formants that move from one to the next."""
    n=int(sec*R); t=np.arange(n)/R; f0=pitch*(1+.05*np.sin(2*np.pi*rng.uniform(1.5,4)*t+rng.uniform(0,6))); ph=2*np.pi*np.cumsum(f0)/R; out=np.zeros(n); k=np.linspace(0,len(forms)-1,n)
    F=[np.interp(k,range(len(forms)),[f[i] for f in forms]) for i in range(3)]
    for h in range(1,int(4500/pitch)): out+=np.sin(h*ph)*sum(g/(1+((h*f0-f)/w)**2) for f,w,g in zip(F,(90,130,200),(1,.6,.3)))/h**.3
    return out/np.abs(out).max()
FORMS=[(730,1090,2440),(270,2290,3010),(300,870,2240),(530,1840,2480),(570,840,2410),(660,1720,2410)]
def word(rng, pitch):
    """One to three syllables, and often an s, sh or t before or after them."""
    x=np.concatenate([vowel(rng,rng.uniform(.13,.24),pitch*rng.uniform(.9,1.15),[FORMS[i] for i in rng.integers(0,6,3)])*rng.uniform(.6,1) for _ in range(rng.integers(1,4))]); x*=shape(len(x),.015,.03)
    s=lambda: band(rng.normal(size=int(rng.uniform(.06,.14)*R)),3500,7800)*rng.uniform(.05,.12)
    if rng.random()<.4: x=np.r_[x,(y:=s())*shape(len(y),.01,.03)]
    if rng.random()<.3: x=np.r_[(y:=s())*shape(len(y),.02,.01),x]
    return x*.5
def breath(rng, level): n=int(rng.uniform(.18,.55)*R); return band(rng.normal(size=n),350,rng.uniform(3500,6000))*shape(n,n/R*.45,n/R*.35)*10**(level/20)
def uh(rng, pitch): n=rng.uniform(.3,.7); x=vowel(rng,n,pitch*.92,[(500,1500,2450)]*2); return x*shape(len(x),.04,.06)*.3
def talk(seed, noise=-60, breaths=-27, count=40):
    """(sound, {kind: [(from, to)]}, words): what whisper would say, with times that are up to .08 s wrong."""
    rng=np.random.default_rng(seed); pitch=rng.uniform(95,220); usual=rng.uniform(.18,.4); out=[np.zeros(int(.2*R))]; at=.2; true={k:[] for k in ("pause","breath","filler","repeat")}; words=[]; speech=[]
    def put(x, kind="", said=None):
        nonlocal at
        b=at; out.append(x); at+=len(x)/R
        if kind: true[kind].append((b,at))
        if kind!="breath" and np.any(x): speech.append((b,at))
        if said: words.append((said,b+rng.uniform(-.08,.08),at+rng.uniform(-.08,.08)))
    rest=lambda sec: put(np.zeros(int(sec*R)))
    for n in range(count):
        w=word(rng,pitch); name=f"w{n}"; what=rng.random(); put(w,said=name)
        if rng.random()<.35: put(word(rng,pitch),said=f"x{n}")  # joined to it, without a rest
        if what<.22: rest(rng.uniform(.06,.2)); put(breath(rng,breaths+rng.uniform(-4,4)),"breath"); rest(rng.uniform(.05,.2))
        elif what<.32: b=at; rest(rng.uniform(1.1,2.5)); true["pause"].append((b,at))
        elif what<.42: rest(rng.uniform(.12,.3)); put(uh(rng,pitch),"filler"); rest(rng.uniform(.12,.3))
        elif what<.5: rest(rng.uniform(.12,.3)); v=word(rng,pitch); put(v,"repeat",said="again"); rest(rng.uniform(.12,.3)); put(v,said="again"); rest(usual*rng.uniform(.7,1.3))
        else: rest(usual*rng.uniform(.7,1.3))
    rest(.2); a=np.concatenate(out); return (a+band(rng.normal(size=len(a)),60,7000)*10**(noise/20)).astype(np.float32),true,words,speech

def score(made, know=True):
    """{kind: [there, found, wrong]}, and the seconds of speech that a chosen cut would take away."""
    got={k:[0,0,0] for k in ("pause","breath","filler","repeat")}; hurt=[]
    for a,true,words,speech in made:
        f=E.find(a,words if know else (),"en",30); keep=[x for x in f if x["sure"]>=E.SURE]
        for k,g in got.items():
            here=[(x["from"],x["to"]) for x in keep if x["kind"]==k]; hit=lambda b,e,p,q: min(e,q)-max(b,p)>.5*min(e-b,q-p)
            g[0]+=len(true[k]); g[1]+=sum(any(hit(*t,*h) for h in here) for t in true[k]); g[2]+=sum(not any(hit(*t,*h) for t in true[k]) for h in here)
        for b,e in speech:
            if (b,e) in true["filler"] or (b,e) in true["repeat"]: continue
            hurt+=[(round(over,3),x["kind"],x["from"]) for x in keep if (over:=min(e,x["to"])-max(b,x["from"]))>.03]
    return got,hurt
def test_found():
    """What is known to be there is found, and nothing is cut that is a word."""
    for noise,level,seed in ((-62,-27,100),(-48,-26,103)):
        made=[talk(seed+n,noise,level,16) for n in range(2)]; got,hurt=score(made); alone,none=score(made,False)
        assert not hurt and not none, (hurt,none)
        for k,(there,found,wrong) in got.items(): assert found>=.8*there and wrong<=1, (k,got)
        assert alone["breath"]==got["breath"] and alone["filler"][1]==alone["repeat"][1]==0, "without words only breaths and pauses are sure"
def test_words():
    a=np.zeros(R*6,np.float32); rng=np.random.default_rng(5); at=[(.5,.9),(1.2,1.6),(2.1,2.5),(2.8,3.2),(3.5,3.9),(4.3,4.7)]; a+=rng.normal(size=len(a)).astype(np.float32)*.0005
    for b,e in at: x=vowel(rng,e-b,140,FORMS[:3]); a[int(b*R):int(b*R)+len(x)]+=(x*shape(len(x),.02,.03)*.4).astype(np.float32)
    say=lambda lang,*w: [(x["kind"],x["words"],x["sure"]>=E.SURE) for x in E.find(a,[(t,*p) for t,p in zip(w,at)],lang) if x["kind"]!="pause"]
    assert say("en","I","think","I","think","now","yes")==[("repeat","I think",True)], say("en","I","think","I","think","now","yes")
    assert say("en","We","go","um,","go","there","now")==[("filler","um,",True)] and say("tr","Biz","Iıı,","gittik","yani","orada","kaldık")==[("filler","Iıı,",True),("filler","yani",False)]
    assert say("en","We","wan-","want","to","go","now")==[] and say("en","We","go-","go","to","see","now")==[("repeat","go-",True)] and say("en","I","was...","I","went","home","now")==[("false_start","I was...",True)]
    assert say("en","No.","No.","I","went","home","now")==[] and say("de","um","go","there","now","and","then")==[], "a sentence said twice, a word of another language"
    assert E.find(np.zeros(R*3,np.float32))==[] and E.find(np.zeros(10,np.float32))==[]

def clip(a, *more, **settings):
    """A film with this sound in a video of the user's own."""
    with wave.open(str(C.OUT/"talk.wav"),"wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(R); f.writeframes((a.clip(-1,1)*32767).astype("<i2").tobytes())
    return C.made({"sec":int(len(a)/R*24)/24,"speech":True,"take":{"clip":"one.mp4","sound":"talk.wav","source":"own.mp4"}},*more,**settings)
def test_cut():
    """The words are all still there, in order; the room is heard without a hole; and the sounds lie under what they lay under."""
    a,true,_,speech=talk(200,-46,-27,14); ctx=clip(a,{"sec":3}); [s,last]=[s["id"] for s in ctx["scenes"]]; found=[(x["from"],x["to"]) for x in E.find(a,fps=24) if x["sure"]>=E.SURE]
    long=film.spans(ctx)[s][1]; word=speech[len(speech)//2]; whole=C.heard(ctx,0)[0]; ctx["sounds"]=[{"at":word[0]},{"at":long+1},{"at":0}]; got=E.cut(ctx,s,found); laid=ctx.pop("sounds"); x,at=C.heard(ctx,0); now=film.spans(ctx)
    assert got["cuts"]>3 and abs(long-now[last][0]-got["seconds"])<.006 and len(ctx["scenes"])==got["cuts"]+2-(min(found)[0]<=0)-(max(e for _,e in found)>=long-.05), (got,len(ctx["scenes"]))
    assert ctx["scenes"][0]["id"]==s and [p.get("closer",0) for p in ctx["scenes"][:4]]==[0,8,0,8] and ctx["scenes"][-1].get("closer",0)==0
    # every stretch of speech, looked up at the place where its sound must be now
    gone=[]; end=0; first=0
    for p in ctx["scenes"][:-1]: t=p["takes"][0]; b,e=film.ends(t); b+=(1/24 if first else 0); gone.append((end,b)); end=t["sec"]-e; first=1
    to=lambda t: t-sum(max(0,min(t,q)-p) for p,q in gone); RT=C.RATE
    for b,e in speech:
        y=whole[int((b+.03)*RT):int((e-.03)*RT)]; o=int((to(b)+.03)*RT); assert max(np.corrcoef(y,x[o+d:o+d+len(y)])[0,1] for d in range(-12,13))>.999, ("a word is not where it belongs",b,e)
    assert abs(laid[0]["at"]-to(word[0]))<.05 and abs(laid[1]["at"]-(long+1-got["seconds"]))<.006 and laid[2]["at"]==0, laid
    room=np.percentile(C.levels(whole,0,long-.1,.01),10); assert min(C.levels(x,.05,now[last][0]-.1,.01))>.45*room, "a hole at a cut"
def test_limits():
    a=np.zeros(R*8,np.float32)+.01; ctx=clip(a); s=ctx["scenes"][0]["id"]
    assert E.cut(ctx,s,[(1.2,2),(1.5,2.5),(2.8,3.2),(4,4.5),(-3,.5),(7,99)],False)=={"cuts":4,"seconds":3.29,"left":1} and not any("closer" in x for x in ctx["scenes"]), "too short a piece keeps the shorter cut out"
    for what,why in (([],"nothing"),([(0,99)],"everything"),([(3,3)],"no length")):
        ctx=clip(a); s=ctx["scenes"][0]["id"]; was=str(ctx)
        try: E.cut(ctx,s,what); raise SystemExit(f"cut {why}")
        except ValueError: assert str(ctx)==was, why
    ctx=clip(a); del ctx["scenes"][0]["takes"][0]["source"]
    try: E.cut(ctx,ctx["scenes"][0]["id"],[(1,2)]); raise SystemExit("cut an AI clip")
    except ValueError: pass

def test_web():
    """From the page and as one job for other programs, with a real video: found, cut, undone, finished."""
    import time, uuid, types, dub, api as A
    from fastapi import HTTPException
    from web import films as W, jobs
    a,true,_,_=talk(200,-46,-27,14); clip(a); film.EDIT["upscale"]="None"; own=C.OUT/"api_0123456789ab_talk.mp4"; dub.listen=lambda *a: ("",[])
    P=C.P; P.ff("-f","lavfi","-i",f"testsrc=s=128x72:r=24:d={len(a)/R}","-i",C.OUT/"talk.wav","-pix_fmt","yuv420p","-c:a","aac",own)
    def end(jid):
        for _ in range(900):
            j=jobs.JOBS[jid]
            if j["status"] not in ("queued","running"): break
            time.sleep(.1)
        assert j["status"]=="done", j; return j
    def refused(code, fn, *a):
        try: fn(*a); raise SystemExit(f"not refused: {a}")
        except HTTPException as e: assert e.status_code==code, e
    order=types.SimpleNamespace(lang="",start="0123456789ab",what=["breath","pause"],zoom=True,platforms=[],frame="fill"); jid=A.make_tidy(order); end(jid); ctx=film.load(jid); parts=ctx["scenes"]
    assert own.exists() and len(parts)>3 and ctx["file"] and abs(P.ff_dur(C.OUT/ctx["file"])-sum(b-a for a,b in film.spans(ctx).values()))<.1 and P.ff_dur(C.OUT/ctx["file"])<len(a)/R-2, "one job from the upload to the film"
    # the same from the page, on what is left of the first piece's recording
    s=parts[0]; s["takes"][0]["trim"]=[0,0]; s.pop("trims",None); ctx["scenes"]=[s]; film.save(ctx); got=end(W.film_enhance(jid,s["id"],"")["job_id"])["result"]
    assert {x["kind"] for x in got["findings"]}>={"breath","pause"} and got["words"] is False, got
    v=W.film_enhance_cut(jid,s["id"],[(x["from"],x["to"]) for x in got["findings"] if x["sure"]>=E.SURE],True,True); assert v["cut"]["cuts"]>2 and len(v["scenes"])>2, v["cut"]
    refused(404,W.film_enhance,jid,"nobody",""); refused(400,W.film_enhance,jid,s["id"],"xx"); refused(404,W.film_enhance_cut,jid,"nobody",[(1,2)],True,True); refused(400,W.film_enhance_cut,jid,s["id"],[(float("nan"),2)],True,True); refused(400,W.film_enhance_cut,jid,s["id"],[],True,True)

if __name__=="__main__": test_found(); test_words(); test_cut(); test_limits(); test_web(); print("ok: found, words, cut, limits, web")
