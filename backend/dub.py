"""Slate Studio — dubbing: a video or a recording gets another spoken language, in the voices of its people. analyse() takes the voices out of
the sound, writes down what is said, by whom and when, and translates it; the user corrects the lines; make() says them and
puts them in the place of the old ones. Where nobody gets a new voice, the sound stays the original.
One dub is <id>_dub.json in OUTDIR with files beside it; the finished video is <id>.mp4, a recording .mp3 or .wav, like everything else in the library."""
import contextlib, copy, json, os, re, shutil, subprocess, threading, time, traceback, uuid
import numpy as np
from pathlib import Path
import config, engines, planner, remote, reviewer
import pipeline as P
from config import *

RATE = 48000              # of the sound that is mixed: what videos have
LETTERS = {"ja":7,"zh":5} # letters that are spoken in a second, where it is not 14
PAUSE = 0.6               # seconds of silence that end a line
SHORT = 2.5               # seconds: a sentence does not stand alone when it, or what follows it, is shorter. One word is hard to say well
LONG = 10                 # seconds after which a line may also end at a comma
AIR = 0.12                # seconds that stay free before the next line
FAST = 1.15               # a line may be sped up by this much before its words are shortened, ...
FASTEST = 1.35            # ... and by this much when that did not help
DTW = "large.v3.turbo"    # which model whisper.cpp runs: it finds the times of words in another place of each
FADE = 0.05               # seconds in which the old voice goes and comes
SAMPLE = (10,25)          # seconds of a voice to copy it from; the engine does not listen to more than 30
lock = threading.RLock()  # hold it around load -> change -> save

# ---------------- the dub on the disk ----------------
def manifest(did): return OUTDIR/f"{did}_dub.json"
def load(did):
    with lock:  # Windows cannot replace a file while somebody reads it
        try: return config.read_note(manifest(did),"id","title","src","to","lines","speakers")
        except (OSError,ValueError): return None
def save(d):
    with lock: put(manifest(d["id"]),json.dumps(d,ensure_ascii=False).encode("utf-8","replace"))
def change(did, fn):
    """Change what is on the disk now. The dub may have been deleted meanwhile."""
    with lock:
        d=load(did)
        if d: fn(d); save(d)
        return d
def all_dubs():
    """The last changed first."""
    return [d for f in sorted(OUTDIR.glob("*_dub.json"),key=mtime,reverse=True) if (d:=load(f.name[:12]))]

def create(did, src, name, to, lang="", people=0, end=".mp4"):
    """src: the uploaded video or recording. lang: what is spoken in it, "" to find out. people: how many speak, 0 to find out. end: the kind of file that is made."""
    return {"id":did,"title":Path(name or "").stem[:120] or "Video","at":time.time(),"src":src.name,"end":end,"seconds":round(P.ff_dur(src),2),"to":to,"lang":lang,"people":people,
            "speakers":[],"lines":[],"done":None,"error":None}
def result(d): return OUTDIR/(d["id"]+d.get("end",".mp4"))  # dubs from before recordings could be dubbed do not say it
def said_as(d, l):
    """What the voice of a line depends on."""
    aloud=P.as_said(l["said"],d["to"]); return [l["said"],l["who"],*([aloud] if aloud!=l["said"] else [])]
def fresh(d, l): return bool(l["wav"]) and l["made"]==said_as(d,l)
def state_of(d): return [[l["start"],l["end"],l["wav"],*said_as(d,l)] for l in d["lines"] if l["said"]]
def view(d, job=None):
    """The dub as the page shows it. ready: the finished video is what the lines say."""
    out=result(d); file=out.name if d["done"] is not None and out.is_file() else None
    return {**{k:d[k] for k in ("id","title","seconds","to","lang","people","speakers","error","src")},"lines":[{**l,"fresh":fresh(d,l)} for l in d["lines"]],"file":file,"sound":out.suffix!=".mp4","at":d["done"] and d["done"]["at"],
            "ready":bool(file) and d["done"]["of"]==state_of(d) and all(fresh(d,l) for l in d["lines"] if l["said"]),"step":job and job["step"]}

def edit(d, lines=(), names=None):
    """What the user changed. ValueError when it cannot be. A line without a translation keeps its original voice. A line may be given to somebody "new"."""
    d.pop("before",None)
    for s in d["speakers"]: s["name"]=str((names or {}).get(s["id"]) or s["name"]).strip()[:60]
    have={l["id"]:l for l in d["lines"]}; who={s["id"] for s in d["speakers"]}
    for new in lines:
        l=have[new["id"]]; start,end=(round(float(new.get(k,l[k])),2) for k in ("start","end"))
        if not 0<=start<end<=d["seconds"]+.01: raise ValueError(f"The time of “{l['text'][:40]}” is not in the recording, or ends before it begins.")
        if new.get("who")=="new":
            n=1+max(int(w[1:]) for w in who); new={**new,"who":f"s{n}"}; who.add(f"s{n}"); d["speakers"].append({"id":f"s{n}","name":f"Speaker {n}","sample":None})
        if new.get("who",l["who"]) not in who: raise ValueError("There is no such speaker.")
        said=" ".join(str(new.get("said",l["said"])).split())[:1000]
        if said!=l["said"]: l["own"]=bool(said)  # the user's own words are never shortened
        if new.get("who",l["who"])!=l["who"]:
            for s in d["speakers"]:
                if s["id"] in (l["who"],new["who"]): s["sample"]=None  # it may be of the wrong person: copy the voice again
        l.update(start=start,end=end,who=new.get("who",l["who"]),text=" ".join(str(new.get("text",l["text"])).split())[:1000],said=said)
    in_order(d); d["speakers"]=[s for s in d["speakers"] if any(l["who"]==s["id"] for l in d["lines"])] or d["speakers"][:1]
def in_order(d): d["lines"].sort(key=lambda l:(l["start"],l["end"]))

def blank(who, start, end, text="", said=""): return {"id":uuid.uuid4().hex[:6],"who":who,"start":start,"end":end,"text":text,"said":said,"own":False,"wav":None,"sec":0,"made":None,"note":""}
def near(text, share):
    """Where to cut a text so that about this share of it comes first: at the end of a sentence if one is not far, or between two words. None when it is one word."""
    at=share*len(text); ends=[m.end() for m in re.finditer(r"[.!?…]+[\"”’»')]*(?=\s)|[。！？]+",text) if m.end()<len(text) and abs(m.end()-at)<=len(text)/4]
    return min(ends or [m.start() for m in re.finditer(r"(?<=\S)\s+(?=\S)",text)] or (range(1,len(text)) if re.search(r"[぀-鿿]",text) else []),key=lambda k:abs(k-at),default=None)
def quiet(d, a, b):
    """The second between a and b at which the voices are softest: there is no word there."""
    x=decoded(OUTDIR/d["voices"],1,"-ss",f"{a:.2f}","-t",f"{b-a:.2f}")[:,0]; w=RATE//10
    return min(((rms(x[i:i+w]),a+(i+w/2)/RATE) for i in range(0,len(x)-w,w//2)),default=(0,(a+b)/2))[1]
def rearrange(d, what, line="", at=0):
    """Lines that were not heard as they were spoken. split (at: letters of the original before the cut, or Slate chooses), join (with the next line),
    drop (the original voice comes back there), add (at: the second), undo (the last of these, if nothing was changed since). ValueError when it cannot be."""
    if what=="undo":
        if "before" not in d: raise ValueError("Something was changed since, so this cannot be undone any more.")
        d["lines"]=d.pop("before"); return
    ls=d["lines"]; before=copy.deepcopy(ls)
    if what=="add":
        a=round(min(max(at,0),d["seconds"]-.5),2); prior=[l for l in ls if l["start"]<=a]
        if a<0: raise ValueError("This is too short for another line.")
        ls.append(blank((prior or ls)[-1 if prior else 0]["who"],a,round(min([a+3,d["seconds"],*(l["start"] for l in ls if l["start"]>=a+.5)]),2)))
    else:
        n=next(i for i,l in enumerate(ls) if l["id"]==line); l=ls[n]
        if what=="drop": del ls[n]
        elif what=="join":
            if n+1==len(ls): raise ValueError("There is no line after this one.")
            m=ls.pop(n+1); glue=lambda a,b: (a+("" if re.search(r"[぀-鿿]$",a) else " ")+b).strip(); both=all(x["said"] or not x["text"] for x in (l,m))  # half a translation is none
            l.update(end=max(l["end"],m["end"]),text=glue(l["text"],m["text"]),said=glue(l["said"],m["said"]) if both else "",own=both and (l["own"] or m["own"]),wav=None,made=None,note="")
        else:
            text,said=l["text"],l["said"]; k=int(at) if 0<at<len(text) else near(text,.5); long=l["end"]-l["start"]
            if not k or long<.6 or not text[:k].strip() or not text[k:].strip(): raise ValueError("This line is too short to split.")
            share=k/len(text); t=l["start"]+long*share; half=min(.75,long/4)
            t=round(quiet(d,max(l["start"]+.2,t-half),min(l["end"]-.2,t+half)),2); s=near(said,share)
            second=blank(l["who"],t,l["end"],text[k:].strip(),said[s:].strip() if s else ""); second["own"]=l["own"] and bool(s)
            l.update(end=t,text=text[:k].strip(),said=said[:s].strip() if s else said,wav=None,made=None,note=""); ls.append(second)
    in_order(d); d["before"]=before

# ---------------- programs ----------------
EXE = ".exe" if os.name=="nt" else ""
TOOLS = {"whisper":"whisper-cli"+EXE,"sherpa":"sherpa-onnx-offline-speaker-diarization"+EXE,"segmentation":"model.onnx","embedding":"model.onnx"}  # folder -> what is in it
def tool(folder, at=None):
    """The program or the small model that setup.py unpacked, or None."""
    return next((f for f in ((at or config.DUB)/folder).rglob(TOOLS[folder]) if f.is_file()),None)
def hears():
    """Can speech be written down here? Taking voices out of a sound (separate) needs more."""
    return bool(config.WHISPER) or P.models.has("dub")
def run(cmd, tell=lambda part:None, part=r"^([\d.]+)$", home=OUTDIR):
    """Run a program in the folder home, beside the job: it says how far it is (part finds the number, 0-1 or per cent), and stops with the job. Returns all it said."""
    P.check_stop(); said=[]
    p=subprocess.Popen([*map(str,cmd)],cwd=home,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    def read():
        for raw in p.stdout:
            line=raw.decode("utf-8","replace").strip(); said.append(line)
            if m:=re.search(part,line): tell(float(m[1])/(100 if "%" in line else 1))
    t=threading.Thread(target=read,daemon=True); t.start()
    try:
        while p.poll() is None: P.check_stop(); time.sleep(.1)
    finally:
        if p.poll() is None: p.kill(); p.wait()
    t.join(10); text="\n".join(said)
    if p.returncode: raise RuntimeError(f"{Path(cmd[0]).stem} ended with an error: {text[-300:]}")
    return text

@contextlib.contextmanager
def lent(wav, home):
    """A copy of a sound beside the models of a program that runs there. On Windows these programs cannot open a path with letters that the system's code page
    lacks (tools/check_letters.py), and the films, the models and the programs may be on three disks: so they get only plain names, all in one folder."""
    f=home/wav.name; shutil.copy(wav,f)
    try: yield f
    finally: config.rid(f)

def separate(src, out, tell):
    """Only the voices of a file of raw stereo sound at 44100 Hz, as another. ComfyUI's Python does it: it has torch."""
    P.release("voice"); P.release("comfy")
    run([engines.comfy_python(),"-I",HERE/"split.py",MODELS/"dub/MelBandRoformer.ckpt",src,out],tell)
def listen(wav, lang, tell, before=""):
    """before: words that seem to come before it, for the way it is written down. (language, [(word, seconds at which it begins, ... ends)]) of a mono wav at 16000 Hz. The times are rough at pauses: lines() mends them."""
    if config.WHISPER: P.check_stop(); lang,parts=remote.listen(wav,lang,before); P.check_stop(); return lang,words(parts,lang)
    home=MODELS/"dub"; out=home/f"{wav.stem}.words.json"; told=home/f"{wav.stem}.args"
    try:
        with lent(wav,home):
            # -nfa: whisper.cpp only finds the times of words (dtw) without flash attention
            told.write_bytes("\n".join(map(str,["-m","ggml-large-v3-turbo-q5_0.bin","-l",lang or "auto","-ojf","-nfa","--dtw",DTW,"-t",max(1,(os.cpu_count() or 4)//2),"-pp",*(["--prompt",before] if before else []),"-of",out.stem,"-f",wav.name])).encode())
            run([tool("whisper"),"@"+told.name],tell,r"progress =\s*(\d+)%",home)  # from a file: the letters of before would not survive the command line
        d=json.loads(out.read_bytes().decode("latin-1"))  # latin-1: a token may be half a letter
    finally: config.rid(told); config.rid(out)
    return d["result"]["language"],words([(t["text"],t["t_dtw"]/100) for s in d["transcription"] for t in s["tokens"] if t["t_dtw"]>=0 and not re.fullmatch(r"\[_.*\]",t["text"])],d["result"]["language"])
def words(tokens, lang):
    """Tokens are parts of words, as bytes, with the second at which they end. A space begins a word; where a language has none, every letter is one."""
    out=[]; raw=b""; began=last=0.0
    def close():
        nonlocal raw,began
        text=raw.decode("utf-8","replace").strip() if raw else ""
        if text: out.append((text,began,last))
        raw,began=b"",last
    for text,end in tokens:
        b=text.encode("latin-1")
        if raw and b.startswith(b" "): close()
        elif raw and lang in LETTERS:
            try: raw.decode(); close()
            except UnicodeDecodeError: pass
        raw+=b; last=max(last,end)
    close(); return out
def speakers(wav, people, tell):
    """[(start, end, number of the speaker)], in order."""
    model=lambda what: tool(what).relative_to(config.DUB)
    with lent(wav,config.DUB):
        said=run([tool("sherpa"),*([f"--clustering.num-clusters={people}"] if people else ["--clustering.cluster-threshold=0.7"]),"--segmentation.num-threads=4","--embedding.num-threads=4",
            f"--segmentation.pyannote-model={model('segmentation')}",f"--embedding.model={model('embedding')}",wav.name],tell,r"progress ([\d.]+)%",config.DUB)
    return sorted((float(a),float(b),int(n)) for a,b,n in re.findall(r"^([\d.]+) -- ([\d.]+) speaker_(\d+)",said,re.M))

# ---------------- lines ----------------
def lines(heard, turns):
    """[(speaker, start, end, text)] from words and from who speaks when. The first word of a turn begins with it and the last one ends
    with it: those times are exact. What was heard where nobody speaks is left out; whisper makes words up in silence."""
    if not turns: return []
    of={}  # turn -> its words
    for w,a,b in heard:
        a=max(a,b-1); n=max(range(len(turns)),key=lambda i:min(b,turns[i][1])-max(a,turns[i][0]))  # the most in common, or the nearest
        if min(b,turns[n][1])-max(a,turns[n][0])>-.5: of.setdefault(n,[]).append((w,a,b))
    out=[]; join=lambda a,b: a+b if re.search(r"[぀-鿿]$",a) else f"{a} {b}"
    for n in sorted(of):
        start,end,who=turns[n]; at=start
        for i,(w,a,b) in enumerate(of[n]):
            to=end if i==len(of[n])-1 else min(max(b,at+.05),end); l=out[-1] if out else None
            if l and l[0]==who and at-l[2]<PAUSE and not (re.search(r"[.!?…。！？][\"”’»')]*$",l[3]) and l[2]-l[1]>=SHORT and end-at>=SHORT) and not (l[2]-l[1]>LONG and re.search(r"[,;:、，]$",l[3])): l[2]=max(l[2],to); l[3]=join(l[3],w)
            else: out.append([who,at,to,w])
            at=to
    return [(who,round(a,2),round(b,2),t) for who,a,b,t in out if b-a>.05]

def room(d, l):
    """Seconds that a line may take: its own time and the pause that follows it."""
    after=min((x["start"] for x in d["lines"] if x["start"]>=l["start"] and x is not l),default=d["seconds"])
    return max(l["end"]-l["start"],after-AIR-l["start"])
def most(d, l, seconds): return max(6,round(seconds*LETTERS.get(d["to"],14)))
def translate(d, which, tell=lambda t:None):
    """Fill in "said" for these lines. The writer sees them in order and in groups, so it knows what is talked about."""
    which=[l for l in which if l["text"]]  # a line that the user added may have only new words
    if d["lang"]==d["to"]:
        for l in which: l.update(said=l["text"],own=False)
        return
    P.release("voice"); P.release("comfy"); span=lambda l: l["end"]-l["start"]
    try:
        for n in range(0,len(which),25):
            tell(f"Translating, line {n+1} of {len(which)}"); P.check_stop(); some=which[n:n+25]
            new=planner.dub([(l["who"],l["text"],most(d,l,min(room(d,l),span(l)+.5))) for l in some],LANG_NAMES[d["to"]])
            for l,said in zip(some,new): l.update(said=said,own=False)
    finally: reviewer.unload()

# ---------------- the two jobs ----------------
def wav_of(did, what): return OUTDIR/f"{did}_{what}"
def analyse(j, did, to=""):
    """to: another language than before. It is kept with the lines of it, so a failure leaves the old ones under their own language."""
    d=load(did); d["to"]=to or d["to"]; src=OUTDIR/d["src"]; a,b,mono=(wav_of(did,x) for x in ("all.f32","voices.f32","16.wav")); step=lambda t: j.__setitem__("step",t)
    part=lambda t: lambda k: step(f"{t}, {min(99,int(k*100))}%")
    try:
        step("Taking the voices out of the sound"); P.ff("-i",src,"-map","0:a:0","-af","aresample=async=1:first_pts=0","-ac","2","-ar","44100","-f","f32le",a)  # the filter: a sound that begins later than the picture stays in its place
        separate(a,b,part("Taking the voices out of the sound")); raw=("-f","f32le","-ar","44100","-ac","2","-i",b)
        voices=f"{did}_voices.flac"; P.ff(*raw,"-ar",RATE,"-sample_fmt","s32",OUTDIR/voices); P.ff(*raw,"-ac","1","-ar","16000",mono)
        step("Finding out who speaks"); turns=speakers(mono,d["people"],part("Finding out who speaks"))
        if not turns: raise RuntimeError("Slate Studio hears nobody speak here.")
        step("Writing down what is said"); lang,heard=listen(mono,d["lang"],part("Writing down what is said"))
    finally:
        for f in (a,b,mono): f.unlink(missing_ok=True)
    found=lines(heard,turns)
    if not found: raise RuntimeError("Slate Studio hears somebody speak, but does not understand a word.")
    order=list(dict.fromkeys(l[0] for l in found)); d.update(lang=lang,voices=voices)
    d["speakers"]=[{"id":f"s{i+1}","name":f"Speaker {i+1}","sample":None} for i in range(len(order))]
    d["lines"]=[blank(f"s{order.index(who)+1}",a,b,t) for who,a,b,t in found]
    def keep(x): x.update({k:d[k] for k in ("lang","to","voices","speakers","lines")})
    change(did,keep)  # what was heard is kept, also when the writer does not answer
    translate(d,d["lines"],step); change(did,keep); return did

def sample(d, s, voices):
    """The clearest pieces of what somebody says in the video, for the voice engine to copy: the loudest over what is behind them.
    None for somebody who is never heard, because the user added all their lines: they get a voice of their own."""
    pieces=[]
    if all(rms(voices[0][int(l["start"]*RATE):int(l["end"]*RATE)])<=.003 for l in d["lines"] if l["who"]==s["id"]): return None
    for l in d["lines"]:
        if l["who"]!=s["id"] or any(x["who"]!=s["id"] and x["start"]<l["end"] and x["end"]>l["start"] for x in d["lines"]): continue
        a,b=int(l["start"]*RATE),int(min(l["end"],l["start"]+SAMPLE[1])*RATE); v=voices[0][a:b]
        if len(v)>RATE//2 and rms(v)>.003: pieces.append((rms(v)/(rms(voices[1][a:b]-v)+.003)*min(1,len(v)/RATE/2),a,v.mean(1)))  # short ones say little about a voice
    if not pieces: raise RuntimeError(f"{s['name']} never speaks alone for long enough to copy the voice. Give their lines to another speaker, or empty the translation to keep the original there.")
    got=[]; sec=0
    for k,a,v in sorted(pieces,key=lambda p:-p[0]):
        if sec>=SAMPLE[0] or got and sec+len(v)/RATE>SAMPLE[1]: continue
        got.append((a,v)); sec+=len(v)/RATE
    x=np.concatenate([y for _,v in sorted(got,key=lambda p:p[0]) for y in (v,np.zeros(RATE//5,np.float32))]); x=x*min(.1/(rms(x)+1e-9),.95/(abs(x).max()+1e-9))
    f=OUTDIR/f"{d['id']}_{uuid.uuid4().hex[:6]}_{s['id']}.wav"; wav(x[:,None],f); return f.name

def say(d, l):
    """Say a line in its speaker's voice."""
    s=next(s for s in d["speakers"] if s["id"]==l["who"])
    out=P.g_voice(l["said"],like=s["sample"] and OUTDIR/s["sample"],lang=d["to"],acted_only=True); f=OUTDIR/f"{d['id']}_{uuid.uuid4().hex[:6]}_line.wav"
    try: x=decoded(out,1)[:,0]
    finally: out.unlink(missing_ok=True)
    loud=np.nonzero(abs(x)>.01)[0]
    if len(loud): x=x[max(0,loud[0]-RATE//50):loud[-1]+RATE//12]  # it begins when the line begins
    wav(x[:,None],f); old=l["wav"]; l.update(wav=f.name,sec=round(len(x)/RATE,2),made=said_as(d,l))
    if old: (OUTDIR/old).unlink(missing_ok=True)
    if not s["sample"]: s["sample"]=f"{d['id']}_{uuid.uuid4().hex[:6]}_{s['id']}.wav"; shutil.copy(f,OUTDIR/s["sample"])  # a voice that was made up now stays the same

def make(j, did, what="all", line="", to=""):
    """what: all (what is missing, then the video), say (one line again, in another way), translate (one line or all of them again; to: into this language)."""
    d=load(did); step=lambda t: j.__setitem__("step",t); one=next((l for l in d["lines"] if l["id"]==line),None); keep=lambda: change(did,lambda x: x.update(speakers=d["speakers"],lines=d["lines"],to=d["to"])); d["to"]=to or d["to"]
    if what=="translate": translate(d,[one] if one else d["lines"],step); keep(); return did
    todo=[one] if what=="say" else [l for l in d["lines"] if l["said"] and not fresh(d,l)]
    src=OUTDIR/d["src"]; raw=(wav_of(did,"all.f32"),wav_of(did,"voices.f32")); mix=wav_of(did,"mix.f32"); sound=()
    try:
        step("Reading the sound")
        P.ff("-i",src,"-map","0:a:0","-af","aresample=async=1:first_pts=0","-ac","2","-ar",RATE,"-f","f32le",raw[0]); P.ff("-i",OUTDIR/d["voices"],"-ac","2","-ar",RATE,"-f","f32le",raw[1])
        a,v=(np.memmap(f,np.float32,"r").reshape(-1,2) for f in raw); n=min(len(a),len(v)); sound=(v[:n],a[:n])
        for s in d["speakers"]:
            if not s["sample"] and any(l["who"]==s["id"] for l in todo): step(f"Copying the voice of {s['name']}"); s["sample"]=sample(d,s,sound)
        keep()
        for again in range(3):  # the writer and the voice do not fit in the memory together: all lines, then all that are too long
            for i,l in enumerate(todo): step(f"{'Saying the shorter lines' if again else 'Speaking'}, {i+1} of {len(todo)}"); say(d,l); keep()
            todo=[l for l in todo if not l["own"] and l["sec"]/room(d,l)>FAST]
            if not todo or again==2 or d["lang"]==d["to"]: break
            step("Shortening what is too long"); P.release("voice")
            try: new=planner.dub([(l["who"],l["said"],max(4,int(len(l["said"])*room(d,l)/l["sec"]*.97))) for l in todo],LANG_NAMES[d["to"]],shorter=True)
            except RuntimeError: break  # they are spoken faster instead, and the line says so
            finally: reviewer.unload()
            shorter=[(l,t) for l,t in zip(todo,new) if len(t)<len(l["said"])]; todo=[l for l,_ in shorter]
            for l,t in shorter: l["said"]=t
        if what=="all":
            step("Putting the voices in their place"); lay(d,sound,mix); keep()
            out=result(d); step(f"Saving the {'video' if out.suffix=='.mp4' else 'recording'}"); new=wav_of(did,"new"+out.suffix); made=("-f","f32le","-ar",RATE,"-ac","2","-i",mix)
            if out.suffix==".mp4":
                same=not (more:=P.even(src)) and re.search(r" Video: (h264|hevc|av1)\b",P.ff("-i",src,"-frames:v","1","-an","-f","null","-")); P.check_stop()
                P.ff("-i",src,*made,"-map","0:v:0","-map","1:a","-c:v",*(["copy"] if same else ["libx264","-vf",more+(P.sdr(src) or "null"),"-pix_fmt","yuv420p","-crf","18"]),"-c:a","aac","-b:a","256k","-movflags","+faststart",new)
            else: P.ff(*made,*(["-b:a","320k"] if out.suffix==".mp3" else []),new)
            os.replace(new,out); out.with_suffix(".json").write_text(json.dumps({"title":f"{d['title']} ({LANG_NAMES[d['to']]})","kind":"dub"}),encoding="utf-8")
            change(did,lambda x: x.update(done={"at":time.time(),"of":state_of(d)}))
            used={l["wav"] for l in d["lines"]}|{s["sample"] for s in d["speakers"]}
            for f in OUTDIR.glob(f"{did}_??????_*.wav"):  # of lines that are gone
                if f.name not in used: f.unlink(missing_ok=True)
        return did
    except BaseException as e: traceback.clear_frames(e.__traceback__); raise  # they hold the files too
    finally:
        a=v=sound=None  # Windows does not delete a file that is still mapped
        for f in (*raw,mix,wav_of(did,"new"+result(d).suffix)): f.unlink(missing_ok=True)

# ---------------- sound ----------------
def rms(x): return float(np.sqrt(np.mean(np.square(x,dtype=np.float64)))) if len(x) else 0.0
def decoded(f, channels, *filters):
    raw=subprocess.run([FFMPEG,"-v","error","-i",str(f),*filters,"-ac",str(channels),"-ar",str(RATE),"-f","f32le","-"],capture_output=True).stdout
    return np.frombuffer(raw,np.float32).reshape(-1,channels)
def wav(x, f):
    r=subprocess.run([FFMPEG,"-v","error","-y","-f","f32le","-ar",str(RATE),"-ac",str(x.shape[1]),"-i","-",str(f)],input=x.astype(np.float32).tobytes(),capture_output=True)
    if r.returncode: raise RuntimeError("ffmpeg: "+r.stderr.decode("utf-8","replace")[-300:])

def tail(v, at, limit):
    """Where a voice has really ended: its last sound rings on for a moment after the turn. In samples; at most half a second, and not into the next line."""
    step=RATE//50; end=min(at+RATE//2,limit,len(v))
    while at+step<=end and rms(v[at:at+step])>.003: at+=step
    return min(at,max(at,end))
def lay(d, sound, mix):
    """Write the new sound: the original, and in each line that is said anew the old voice out and the new one in. As loud as the old one, and
    from the same side. Outside these lines every sample is the original's: nothing here treats the sound as a whole."""
    v,a=sound; n=len(a); out=np.memmap(mix,np.float32,"w+",shape=a.shape)
    for at in range(0,n,RATE*60): out[at:at+RATE*60]=a[at:at+RATE*60]
    level=lambda l: [rms(v[int(l["start"]*RATE):min(n,int(l["end"]*RATE)),c]) for c in (0,1)]; of=lambda o: (sum(x*x for x in o)/2)**.5  # how loud a voice is on each side, and in all
    new=[l for l in d["lines"] if l["said"] and l["wav"]]; fade=int(FADE*RATE); gone=np.zeros(n,np.float32)
    for l in new:
        at,to=int(l["start"]*RATE),min(n,int(l["end"]*RATE)); limit=min((int(x["start"]*RATE) for x in d["lines"] if not (x["said"] and x["wav"]) and x["start"]>=l["end"]-.01),default=n)
        lo,hi=max(0,at-2*fade),min(n,max(to,tail(v,to,limit))+fade); g=np.minimum(1,np.minimum(np.arange(1,hi-lo+1),np.arange(hi-lo,0,-1))/fade)
        if lo==0: g[:fade]=1  # nothing to fade from
        gone[lo:hi]=np.maximum(gone[lo:hi],g)
    for at in range(0,n,RATE*60): s=slice(at,at+RATE*60); out[s]-=gone[s,None]*v[s]
    for l in new:
        P.check_stop(); at,to=int(l["start"]*RATE),min(n,int(l["end"]*RATE)); space=room(d,l); k=max(1,min(FASTEST,l["sec"]/space)); l["note"]=""
        x=decoded(OUTDIR/l["wav"],1,*(["-af",f"atempo={k:.4f}"] if k>1.005 else []))[:,0][:n-at]
        if k>1.005: l["note"]=f"Spoken {k*100-100:.0f}% faster to fit."
        if l["sec"]/k>space+.05: l["note"]=f"{l['sec']/k-space:.1f} seconds too long, also when it is spoken faster. Shorten it, or move the next line."
        old=level(l)
        if of(old)<.003: old=[float(np.median([s for m in d["lines"] if (s:=of(level(m)))>=.003] or [.1]))]*2  # nobody spoke here: as loud as the others
        loud=of(old); y=x[:,None]*np.float32([o/loud for o in old])*loud/max(1e-6,rms(x))
        top=max(.98,float(abs(a[at:at+len(y)]).max(initial=0))); here=np.asarray(out[at:at+len(y)])
        while abs(here+y).max(initial=0)>top and abs(y).max()>.05: y=y*.9  # never distorted, rather a little softer
        out[at:at+len(y)]=here+y
    out.flush(); del out
