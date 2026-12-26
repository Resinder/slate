"""Slate Studio — what can go from somebody speaking: breaths, long pauses, filler words, words said twice. find() only says what there is; cut() takes the chosen
seconds out of a clip on the timeline. Breaths and pauses are found in the sound alone; the words come from whisper.cpp when the Dubbing models are here (dub.py).
A cut always lies where nobody speaks: a finding that has no quiet on both sides is not one."""
import math, re, subprocess, uuid
import numpy as np
import dub, film, models
from config import FFMPEG, OUTDIR
from pipeline import ff

RATE, HOP, WIN = 16000, 160, 640   # a look at the sound every hundredth of a second, .04 s long: a low voice swings three times in it
BREATH = (.1,1.1)                  # seconds
LEAST = .1                         # seconds: this much rest stays between two words
SURE = .7                          # from here on a finding is chosen before anybody looked at it
FILLERS = {"en":"um uh uhm umm erm er hmm mm mhm","tr":"ııı ıı ı eee ee ıh hımm hmm mmm şey","de":"äh ähm öh hm hmm","fr":"euh heu hum","es":"eh em este mmm","it":"ehm eh uhm mmm","pt":"hum é ahn"}
ALONE = {"en":"like well so","tr":"yani işte hani"}  # words that mean something in a sentence: only when they stand alone, between two rests
SAID = {"en":"Um, uh, so, I, I mean, like, hmm.","tr":"Iıı, eee, şey, yani, ben, ben de, hımm."}  # whisper leaves fillers out unless the text before has some

def read(f, rate=RATE):
    raw=subprocess.run([FFMPEG,"-v","error","-i",str(f),"-ac","1","-ar",str(rate),"-f","f32le","-"],capture_output=True).stdout
    return np.frombuffer(raw,np.float32)
def words(f, lang, tell):
    """(language, [(word, from, to)]) of a sound, or ("",[]) without the Dubbing models. lang: "" when nobody knows."""
    if not models.has("dub"): return lang,[]
    wav=f.with_name(f"{f.stem}_{uuid.uuid4().hex[:6]}_16.wav")
    try:
        ff("-i",f,"-ac","1","-ar",str(RATE),wav); got,heard=dub.listen(wav,lang,tell,SAID.get(lang,""))
        if not lang and got in SAID: got,heard=dub.listen(wav,got,tell,SAID[got])  # once more, now that the language is known: without its fillers before it, it leaves them out
        return got,heard
    finally: wav.unlink(missing_ok=True)
def look(a):
    """Of every hundredth of a second: how loud (dB), how much it swings like a voice (0-1), where its middle pitch is (Hz), and its spectrum."""
    n=max(0,(len(a)-WIN)//HOP+1); out=[]; f=np.arange(WIN+1)*RATE/2/WIN; lo,hi=RATE//400,RATE//70
    for k in range(0,n,4096):
        x=np.lib.stride_tricks.sliding_window_view(a[k*HOP:(min(n,k+4096)-1)*HOP+WIN],WIN)[::HOP]; x=(x-x.mean(1,keepdims=True))*np.hanning(WIN)
        s=np.abs(np.fft.rfft(x,2*WIN))**2; c=np.fft.irfft(s)[:,:hi+1]; h=np.fft.irfft(np.abs(np.fft.rfft(np.hanning(WIN),2*WIN))**2)[:hi+1]; c=c/h*h[0]/(c[:,:1]+1e-12)
        e=s[:,f>80]; g=f[f>80]; bands=np.add.reduceat(e,np.searchsorted(g,np.geomspace(100,7000,18)),1)
        out.append((10*np.log10((x**2).mean(1)+1e-10),c[:,lo:].max(1).clip(0,1),(e*g).sum(1)/(e.sum(1)+1e-12),np.log10(bands+1e-9)))
    return [np.concatenate(x) for x in zip(*out)] if out else [np.zeros(0)]*3+[np.zeros((0,18))]
def runs(on):
    """[(from, to)) of what is True."""
    e=np.flatnonzero(np.diff(np.r_[0,on.astype(int),0])); return list(zip(e[::2].tolist(),e[1::2].tolist()))

def hear(a):
    """(where somebody speaks [(from, to)], the breaths [(from, to, sure)], what sounds like a long uh [(from, to)]) in seconds."""
    db,voice,mid,spec=look(a)
    if len(db)<20: return [],[],[]
    loud=np.percentile(db,92); floor=max(np.percentile(db,4),loud-65); on=db>min(floor+7,loud-14)
    for x,y in runs(~on):
        if 0<x and y<len(on) and y-x<3: on[x:y]=True  # a hole in a sound
    talk=np.zeros(len(db),bool); breaths=[]; sung=(voice>.55)&(db>max(floor+9,loud-32))
    for x,y in runs(on):
        v=np.flatnonzero(sung[x:y])
        if len(v)>=3: # a word; noise before it that is parted from it by a dip, or simply long and soft, is the breath that was taken for it
            x0=x+v[0]; lead=x0-x
            if lead>=22 and db[x:x0].max()<loud-9 and (dip:=x+lead//2+int(db[x+lead//2:x0].argmin()))-x>=12 and db[dip]<np.percentile(db[x:dip],80)-3: breaths.append((x,dip,.55)); x=dip
            talk[x:y]=True; continue
        long=(y-x)/100; top=np.percentile(db[x:y],85); hiss=np.median(mid[x:y])
        if long<.05: continue  # a click
        near=min((abs(x-e) for s,e in runs(talk[max(0,x-40):x]) for e in [e+max(0,x-40)]),default=99)/100
        if BREATH[0]<=long<=BREATH[1] and top<loud-9 and hiss<4300: breaths.append((x,y,min(.95,.95-.2*(top>loud-13)-.2*(long<.14)-.25*(hiss>3600)-.1*(near<.05))))
        elif long>=.2 and long<=BREATH[1] and top<loud-5 and hiss<3600: breaths.append((x,y,.6))  # nearly as loud as the voice: somebody should listen first
        elif top>loud-26: talk[x:y]=True  # an s or a t that stands alone belongs to a word
    words=[(x,y) for x,y in runs(talk)]; steady=[]
    for n,(x,y) in enumerate(words):
        if 18<=y-x<=140 and (sung[x:y]).mean()>.75:
            core=spec[x+3:y-3][db[x+3:y-3]>np.percentile(db[x:y],90)-12]; core=core-core.mean(1,keepdims=True)
            if len(core)>8 and np.abs(core[5:]-core[:-5]).mean()<.28 and core.std(0).mean()<.28: steady.append((x,y))
    at=lambda k: round(k/100+WIN/2/RATE-.005,3)  # the middle of the look
    return [(at(x),at(y)) for x,y in words],[(at(x),at(y),round(s,2)) for x,y,s in breaths],[(at(x),at(y)) for x,y in steady]

def usual(rests):
    """How long this speaker rests between two words, in seconds."""
    r=[b-a for a,b in rests if .15<=b-a<=1.5]; return float(np.clip(np.median(r),.25,.7)) if len(r)>3 else .45
def plain(w): return re.sub(r"[^\w']+","",w.replace("I","ı").replace("İ","i").lower() if re.search("[ıİşğ]",w) else w.lower())

def find(a, words=(), lang="", fps=30, a0=0, a1=None):
    """[{id, kind, from, to, words, sure, why}] between second a0 and a1 of a sound (as read gives it). words: [(word, from, to)] as dub.listen hears them. from and to are whole pictures at fps."""
    a1=len(a)/RATE if a1 is None else a1; talk,breaths,steady=hear(a); talk=[(x,y) for x,y in talk if y>a0 and x<a1]; out=[]
    if not talk: return []
    rests=[(y,x) for (_,y),(x,_) in zip(talk,talk[1:])]; own=usual(rests); every=[(a0,talk[0][0]),*rests,(talk[-1][1],a1)]
    def add(kind, x, y, lo, hi, sure, why, said=""): # as much as the pictures allow, never past lo and hi: there somebody speaks
        p,q=math.floor(x*fps+1e-6),math.ceil(y*fps-1e-6); p+=p/fps<lo; q-=q/fps>hi
        if q-p>=2: out.append({"id":f"{kind}{p}","kind":kind,"from":round(p/fps,4),"to":round(q/fps,4),"words":said,"sure":round(sure,2),"why":why})
    for x,y in every:
        first,last=x==a0,y==a1; long=y-x; keep=.25 if first or last else own
        still=long-sum(q-p for p,q,_ in breaths if x-.02<=p and q<=y+.02)  # a breath fills a rest, it does not make it a long one
        if still>(keep+.3 if first or last else max(own*1.7,own+.3)): add("pause",x if first else x+keep/2,y if last else y-keep/2,a0 if first else x+LEAST/2,a1 if last else y-LEAST/2,min(.98,.72+.2*(long-keep)),
            "Nobody speaks before the first word" if first else "Nobody speaks after the last word" if last else f"{long:.1f} s; the usual pause here is {own:.1f} s")
    for x,y,sure in breaths:
        r=next(((p,q) for p,q in every if p-.02<=x and y<=q+.02),None)
        if r and x>=a0 and y<=a1: add("breath",x-.01,y+.01,r[0]+.02,r[1]-.02,sure,"A breath between two words")
    def island(x, y):
        """The stretch of speech that is this word and nothing else: (its number in talk, first, last), else None."""
        inside=[n for n,(p,q) in enumerate(talk) if min(q,y)-max(p,x)>.5*min(q-p,y-x)]
        return (inside[0],inside[-1]) if inside and talk[inside[-1]][1]-talk[inside[0]][0]<(y-x)+.45 else None
    def out_of(m, n, kind, sure, why, said): # these stretches of speech go, and one rest stays where they were
        lo=talk[m-1][1] if m else a0; hi=talk[n+1][0] if n+1<len(talk) else a1; b,e=talk[m][0]-lo,hi-talk[n][1]
        if (m and b<.05) or (n+1<len(talk) and e<.05): return False
        stay=min(max(b,e,LEAST),own); left=min(b,stay/2); add(kind,lo+left,hi-min(e,stay-left),lo+.02,hi-.02,sure,why,said); return True
    heard=[(plain(w),w,x,y) for w,x,y in words]; fills=set(FILLERS.get(lang,"").split()); lone=set(ALONE.get(lang,"").split()); gone=set()
    for k,(p,w,x,y) in enumerate(heard):
        if (p in fills or p in lone) and (i:=island(x,y)) and i[0] not in gone and out_of(*i,"filler",.9 if p in fills else .6,"A word that says nothing" if p in fills else "It stands alone, between two pauses",w.strip()): gone.update(range(i[0],i[1]+1))
    for x,y in steady:
        n=next((n for n,t in enumerate(talk) if t==(x,y)),None)
        if n is None or n in gone or any(min(y,q)-max(x,p)>.5*min(q-p,y-x) for _,_,p,q in heard): continue
        out_of(n,n,"filler",.75 if heard else .5,"One long sound, no word was heard in it" if heard else "It sounds like a long “uh”",""); gone.add(n)
    at=lambda t: min((n for n in range(len(talk)) if abs(talk[n][0]-t)<.3),key=lambda n:abs(talk[n][0]-t),default=None)  # the stretch of speech that begins with a word
    k=0
    while k<len(heard):  # the same words again: what was said first goes
        kind=""; same=lambda n: len(heard)>=k+2*n and all(x[0] and x[0]==y[0] for x,y in zip(heard[k:k+n],heard[k+n:k+2*n])) and not re.search(r"[.!?…]$",heard[k+n-1][1].strip())
        broken=lambda n: len(heard)>k+n and heard[k][0] and heard[k][0]==heard[k+n][0] and re.search(r"([-–—]|\.\.\.|…)$",heard[k+n-1][1].strip())
        if size:=next((n for n in (4,3,2,1) if same(n)),0): kind="repeat"
        elif size:=next((n for n in (3,2,1) if broken(n)),0): kind="false_start"
        if not kind: k+=1; continue
        m,n=at(heard[k][2]),at(heard[k+size][2])
        # "very very", "yavaş yavaş": one word twice without a rest between is a way of speaking, and it is one stretch of speech here
        if None not in (m,n) and n>m: out_of(m,n-1,kind,.7 if kind=="false_start" else .85 if size>1 else .75,"Broken off and begun again" if kind=="false_start" else "Said again right after it"," ".join(x[1].strip() for x in heard[k:k+size]))
        k+=size
    return sorted(out,key=lambda x:(x["from"],x["to"]))

MOST = 150     # clips in a film that ffmpeg joins in one go, see test_film.py
CLOSER = 8     # per cent: every second piece is seen this much larger, so that a jump looks like another camera
def cut(ctx, sid, gone, zoom=True, follow=True):
    """Take these seconds of a clip [(from, to)] out of the film: the clip becomes several, picture and sound together. zoom: hide the jumps in the picture. follow: the user's sounds move
    with what they lie under. Returns {cuts, seconds, left}: how many places went, how long they were, and how many had to stay, because less than half a second would have been left between two."""
    i=next(i for i,s in enumerate(ctx["scenes"]) if s["id"]==sid); s=ctx["scenes"][i]; t=film.take(ctx,s)
    if not t or not t.get("source"): raise ValueError("Only a video of your own can be cut like this.")
    fps=t.get("fps",32); a,b=(round(x*fps) for x in film.ends(t)); end=round(t["sec"]*fps)-b; least=math.ceil(film.KEEP*fps)+1; places=[]
    for x,y in sorted((max(a,round(float(x)*fps)),min(end,round(float(y)*fps))) for x,y in gone):
        if y-x<1: continue
        if places and x<=places[-1][1]: places[-1][1]=max(places[-1][1],y)
        else: places.append([x,y])
    asked=len(places)
    while True:
        edges=[a,*(k for p in places for k in p),end]; parts=list(zip(edges[::2],edges[1::2]))
        n=next((n for n,(x,y) in enumerate(parts) if y-x<least and not (y==x and n in (0,len(parts)-1))),None)
        if n is None or not places: break
        near=[k for k in (n-1,n) if 0<=k<len(places)]; places.pop(min(near,key=lambda k:places[k][1]-places[k][0]))  # the shorter of the two stays in
    parts=[p for p in parts if p[1]>p[0]]
    if not places or not parts: raise ValueError("Nothing can be cut here: too little of the clip would be left.")
    if len(ctx["scenes"])+len(parts)-1>MOST: raise ValueError(f"The film would have more than {MOST} clips. Cut fewer places, or only the long ones.")
    start=film.spans(ctx)[sid][0]-(a+bool(i))/fps; whole=s.get("closer",0); made=[]; bare={**s,"narration":"","replies":[],"continues":False,"enter":""}; bare.pop("narr",None); bare.pop("sfx",None); bare.pop("noises",None); bare.pop("voices",None)
    for n,(x,y) in enumerate(parts):
        piece=film.twin(bare,uuid.uuid4().hex[:6]) if n else s; now=piece["takes"][piece["take"]]; made.append(piece)
        film.trim(now,((x-bool(n))/fps,t["sec"]-y/fps))  # the join leaves out the first picture of every clip after the first
        if zoom: piece["closer"]=whole+CLOSER*(n%2)
    ctx["scenes"][i:i+1]=made
    if follow:
        for x in ctx.get("sounds",[]): x["at"]=round(max(0,x["at"]-sum(max(0,min(x["at"],start+q/fps)-(start+p/fps)) for p,q in places)),3)
    return {"cuts":len(places),"seconds":round(sum(y-x for x,y in places)/fps,2),"left":asked-len(places)}

def listen(ctx, sid, lang="", tell=lambda part:None):
    """What find() says about a clip of the film: {findings, language, words: were words heard, sound: the file that was listened to}."""
    s=next(s for s in ctx["scenes"] if s["id"]==sid); t=film.take(ctx,s)
    if not t or not t.get("source") or not t.get("sound"): raise ValueError("Choose a video of your own that has sound.")
    f=OUTDIR/t["sound"]; lang,heard=words(f,lang,tell); a,b=film.ends(t)
    return {"findings":find(read(f),heard,lang,t.get("fps",32),a,t["sec"]-b),"language":lang,"words":bool(heard),"sound":t["sound"]}
