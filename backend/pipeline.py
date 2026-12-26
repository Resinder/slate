"""Slate Studio — media engine: what ComfyUI and the speech engine are asked for, generators (pictures/video/music/SFX/voice),
ffmpeg helpers, and the chunked frame-chained render. Pure orchestration; no HTTP layer.
The picture graphs are in draw.py, starting the engines in engines.py, transport in server.py and web/, planning in planner.py, verification in reviewer.py."""
import base64, json, math, re, uuid, time, random, shutil, subprocess, tempfile, threading, urllib.request, urllib.error, zlib, wave
import cv2, psutil
import numpy as np
from pathlib import Path
from config import *
import animate, draw, engines, finish, grade, models, motion, planner, spoken, stills
from draw import N

# ---- HTTP helpers ----
def told(raw):
    """What an engine says in a refusal: a sentence instead of its JSON. ComfyUI names the nodes that do not fit."""
    try: d=json.loads(raw); e=d["error"]; words=[e["message"]]
    except (ValueError,KeyError,TypeError): return raw.decode("utf-8","replace")[:300]
    for n in list((d.get("node_errors") or {}).values())[:3]: words+=[f'{n.get("class_type")}: {x.get("message")} {x.get("details") or ""}'.strip() for x in n.get("errors",[])[:2]]
    return ". ".join(str(w).strip(" .") for w in words)[:500]
def post(url, obj, timeout=1800):
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(obj).encode(),
            headers={"Content-Type":"application/json"}), timeout=timeout).read()
    except urllib.error.HTTPError as e:  # the engine's own explanation is in the body
        raise RuntimeError(f"engine error {e.code}: {told(e.read())}")
def jpost(url, obj, timeout=1800):
    r=post(url,obj,timeout); return json.loads(r) if r else {}
def jget(url, timeout=60):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())

class Cancelled(BaseException):
    """The user stopped the job. BaseException, so retry and auto-fix loops (except Exception) let it through."""
STOP = threading.Event()  # set by /cancel; one GPU job runs at a time, so one flag is enough
def check_stop():
    if STOP.is_set(): raise Cancelled()
class Crowded(Exception):
    """The memory was almost full while ComfyUI worked."""
LOW, YIELDS = threading.Event(), threading.Event()  # web/jobs.py sets LOW when the memory runs out and what runs now can be started again (YIELDS)

def release(engine):
    """Take an engine's models out of memory: the next step uses another engine, and 16 GB does not hold both."""
    if engine=="voice":
        for v in engines.VOICES:
            if engines.ALL[v].state!="stopped": engines.ALL[v].stop()  # it is back within seconds
        return
    try:
        jpost(COMFY+"/free", {"unload_models":True,"free_memory":True}, timeout=30)
        for _ in range(20):  # ComfyUI only notes the wish and frees a moment later
            d=jget(COMFY+"/system_stats", 10)["devices"][0]
            if d.get("type")=="mps" or d["torch_vram_total"]<1e9: break  # on a Mac it always tells the whole memory
            time.sleep(0.5)
    except Exception as e: print("release:", engine, repr(e)[:200])  # slower without it, not broken

def trigger(lora):
    """What a prompt has to say to wake the LoRA up, as its page tells it."""
    w=(models.known(lora,("loras",)).get("words") or [""])[0].strip(" ,"); return ", "+w[:200] if w else ""
def resolve_fmt(fmt, cw=0, ch=0):
    if fmt=="Custom" and int(cw)>0 and int(ch)>0:
        r=lambda x:max(16,(int(x)//16)*16); return r(cw),r(ch)
    return FORMATS.get(fmt, (640,640))

# ---- picture models ----
def loras():
    """Style add-ons for the user to choose from: [{id, name, words, family, base, image}]."""
    fits={m["family"] for m in draw.all_models().values()}; told=draw.told({n:l for n,l in draw.all_loras().items() if l["family"] in fits},("loras",))
    known={n:models.known(n,("loras",)) for n in told}
    return [{"id":n,"name":i.get("name") or n,"words":i.get("words") or [],**told[n]} for n,i in known.items()]
def image_models(lora=""):
    """The installed models that can draw a picture; with lora only those it works with. Never empty: raises instead."""
    if found:=draw.usable(lora): return found
    if not draw.usable(): raise RuntimeError("No picture model is installed yet. Download one on the Models page.")
    raise RuntimeError(f"No installed picture model works with the style add-on “{lora}”. Download one from the same family on the Models page, or choose another add-on.")

# ---- ComfyUI ----
def comfy_run(graph, timeout=1200, every=False):
    """Run a graph and return the file it saved (every: a list of all), which stays in COMFY_OUT until the job ends.
    timeout: seconds without a sign of life. A slow card may take as long as it needs.
    When the memory runs out, ComfyUI gives everything back and the same graph gets one more try. It also gets one when ComfyUI ends meanwhile or loses the graphics card."""
    check_stop(); release("voice"); LOW.clear(); YIELDS.set(); fell=False
    try:
        while True:
            try: return run_graph(graph,timeout,every)
            except engines.Fell as e:
                if fell: raise
                fell=True; print("once more:",e); continue
            except Crowded: release("comfy")
            for _ in range(20):
                check_stop()
                if psutil.virtual_memory().available>3*MIN_FREE_RAM: break
                time.sleep(1)
            LOW.clear()
    finally: YIELDS.clear(); LOW.clear()

# what CUDA, ROCm and Windows say when the card is gone for this program: every later graph fails too
LOST = re.compile(r"\b(CUDA|HIP)( \w+)? error|(CUDA|HIP)_ERROR|cudnn|illegal state|\bdevice\b.{0,40}\b(lost|removed|suspended)",re.I)
def run_graph(graph, timeout, every):
    engines.ready("comfy",check_stop); program=engines.ALL["comfy"].proc
    with engines.asked("comfy"): pid = jpost(COMFY+"/prompt", {"prompt":graph}, timeout=120)["prompt_id"]
    log=engines.ALL["comfy"].log; size=quiet=lost=0; last=time.monotonic()
    while True:
        now=time.monotonic(); quiet+=min(10,now-last); last=now  # a night asleep is no work
        try:
            if size!=(size:=log.stat().st_size): quiet=0  # ComfyUI writes every step there
        except OSError: pass
        if STOP.is_set() or LOW.is_set() or quiet>timeout:
            for url,body in (("/queue",{"delete":[pid]}),("/interrupt",{"prompt_id":pid})):
                try: jpost(COMFY+url, body, timeout=10)
                except Exception as e: print("interrupt:", repr(e)[:200])
            check_stop()
            if quiet>timeout: raise TimeoutError(f"ComfyUI has shown no progress for {timeout//60} minutes. Click the engine lights, stop the engines, then try again. What is finished is kept.")
            raise Crowded()
        try: h = jget(COMFY+f"/history/{pid}"); lost = 0
        except OSError as e:  # busy for a moment, or gone: engines.py starts it again, but the job is lost
            lost += 1; print("comfy:", repr(e)[:200])
            if lost==3: raise engines.fell("comfy",program)
            time.sleep(1); continue
        if pid in h:
            st = h[pid].get("status",{})
            if st.get("status_str")=="error":
                e=next((m[1] for m in st.get("messages",[]) if m[0]=="execution_error"),None)
                if e and "OutOfMemory" in str(e.get("exception_type")): raise stills.Full(f"The memory of the graphics card is too small for this ({e.get('node_type')}). Try a smaller picture, a shorter video or a smaller model.")
                why=str(e.get("exception_message")).strip() if e else ""
                if LOST.search(why) and "out of memory" not in why.lower(): raise engines.lost("comfy",program,why)
                raise RuntimeError(f"ComfyUI stopped at {e.get('node_type')}: {why[:400]}" if e else "ComfyUI: "+json.dumps(st)[:300])
            if st.get("completed") or st.get("status_str")=="success":
                saved=[COMFY_OUT/it.get("subfolder","")/it["filename"] for o in h[pid].get("outputs",{}).values() for v in o.values() if isinstance(v,list)
                       for it in v if isinstance(it,dict) and it.get("filename") and it.get("type")=="output"]  # LoadVideo shows its input here
                if not saved: raise RuntimeError("ComfyUI finished without producing a file")
                return saved if every else saved[0]
        time.sleep(1.5)

def guess_tempo(tags):
    """Beats per minute for a description that may not name them."""
    m=re.search(r"(\d{2,3}) ?bpm",tags,re.I)
    if m: return max(40,min(220,int(m[1])))
    return 72 if re.search("slow|ambient|calm|sad|tender|dreamy|lullaby|gentle|quiet|melanchol",tags,re.I) else 126 if re.search("techno|house|dance|energetic|fast|upbeat|driving|action|punk|chase",tags,re.I) else 98
def guess_key(tags): return "A minor" if re.search("sad|dark|tense|minor|melanchol|myster|noir|horror|epic|lonely|storm",tags,re.I) else "C major"

def peaks(f, n=90):
    """How loud a sound is from beginning to end: n numbers from 0 to 1, to draw it."""
    raw=subprocess.run([FFMPEG,"-v","error","-i",str(f),"-ac","1","-ar","4000","-f","f32le","-"],capture_output=True).stdout
    p=[float(np.abs(a).max()) if len(a) else 0.0 for a in np.array_split(np.frombuffer(raw,np.float32),n)]
    return [x/(max(p) or 1) for x in p]

def voiced(f, at, sec):
    """(from, to) in seconds: where somebody speaks in this part of a recording, without the silence around it. All of the part when it is never quiet."""
    raw=subprocess.run([FFMPEG,"-v","error","-ss",f"{at:.3f}","-t",f"{sec:.3f}","-i",str(f),"-ac","1","-ar","16000","-f","f32le","-"],capture_output=True).stdout
    a=np.frombuffer(raw,np.float32); a=a[:len(a)//160*160].reshape(-1,160)  # hundredths of a second, with the s and f that end a word
    if len(a)<5: return at,at+sec
    db=10*np.log10((a**2).mean(1)+1e-9); on=np.flatnonzero(np.convolve(db>np.percentile(db,95)-30,np.ones(4),"valid")>3)  # four in a row: a click is no voice
    return (at+on[0]/100,min(at+sec,at+on[-1]/100+.04)) if len(on) else (at,at+sec)

def read_wav(f): return np.frombuffer(subprocess.run([FFMPEG,"-v","error","-i",str(f),"-ac","1","-ar","48000","-f","f32le","-"],capture_output=True).stdout,np.float32)
def write_wav(f, a):
    with wave.open(str(f),"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes((np.clip(a,-1,1)*32767).astype("<i2").tobytes())
def _rests(a):
    a=a[:len(a)//480*480].reshape(-1,480); db=10*np.log10((a**2).mean(1)+1e-9) if len(a) else np.zeros(0); on=np.flatnonzero(db>np.percentile(db,90)-24) if len(a) else db
    if len(on)<2: return 0,len(a)/100,[]
    return on[0]/100,(on[-1]+1)/100,[((x+1)/100,y/100) for x,y in zip(on,on[1:]) if y-x>12]
def quiet(a):
    """[(from, to)] in seconds: the rests of .12 s and more between the words of a recording (as read_wav gives it)."""
    return _rests(a)[2]
MARK=re.compile(r"[，、；：。！？]+|[,;:.!?…–—]+[\"'”’»)]*(?=\s|$)")
STRAY=.3  # seconds: a rest this long without a mark is a mistake
def rest(mark):
    """The shortest and the longest rest after a mark, in seconds. The engine's own length stays when it is between them, so no two are the same."""
    has=lambda signs: any(x in mark for x in signs); return (.4,.7) if has("?？") else (.34,.64) if has(".!…。！") else (.25,.45) if has(";:；：") else (.18,.32)
def rests(a, text):
    """[((from, to), mark)] for the rests in a recording of the text: the match of MARK that each belongs to, or None. They are put side by side
    in their order, by how much of the text and how much of the voice went before."""
    first,last,gaps=_rests(a); size=len(text.rstrip()); marks=[m for m in MARK.finditer(text) if m.end()<size]
    voice=last-first-sum(e-s for s,e in gaps); far=.35+.06*voice; at=[]; gone=first
    for s,e in gaps: at.append(s-gone); gone+=e-s
    best={(0,0):(0,None)}  # (rests, marks) looked at -> (how badly they fit, where that came from)
    for i in range(len(gaps)+1):
        for k in range(len(marks)+1):
            ways=[]
            if i: ways.append((best[i-1,k][0]+2*(gaps[i-1][1]-gaps[i-1][0]),(i-1,k)))
            if k: ways.append((best[i,k-1][0]+(.5 if rest(marks[k-1][0])[1]>.5 else .15),(i,k-1)))
            if i and k and (off:=abs(at[i-1]-marks[k-1].start()/size*voice))<far: ways.append((best[i-1,k-1][0]+off,(i-1,k-1)))
            if ways: best[i,k]=min(ways)
    out=[]; i,k=len(gaps),len(marks)
    while i:
        x,y=best[i,k][1]
        if x<i: out.append((gaps[x],marks[y] if y<k else None))
        i,k=x,y
    return out[::-1]
def stray(f, text):
    """Seconds of the long rests in a recording where the text has no mark."""
    return sum(e-s for (s,e),m in rests(read_wav(f),text) if not m and e-s>STRAY)
def breathe(f, text):
    """Make the rests in a recording as long as the marks in the text ask for. What is added is the faint sound of the rest itself."""
    a=read_wav(f); out=[]; done=0; soft=480
    for (s,e),m in rests(a,text):
        low,high=rest(m[0]) if m else (0,.15 if e-s>STRAY else e-s); want=min(max(e-s,low),high)
        if abs(want-(e-s))<.005: continue
        i,k=round(s*48000),round(e*48000); half=round(want*24000); mid=(i+k)//2
        if want>e-s:
            some=a[mid-(k-i)//4:mid+(k-i)//4]; more=round(want*48000)-(k-i); out+=[a[done:mid],np.resize(np.concatenate([some[::-1],some]),more)]; done=mid
        else:
            up=np.linspace(0,1,soft); out+=[a[done:i+half-soft],a[i+half-soft:i+half]*(1-up)+a[k-half-soft:k-half]*up]; done=k-half
    if out: write_wav(f,np.concatenate([*out,a[done:]]))

def height(a):
    """How high somebody speaks in a recording (as read_wav gives it): the middle of it in Hz, 0 when nothing in it has a tone."""
    a=a[:len(a)//3*3].reshape(-1,3).mean(1); found=[]  # 16000 a second
    if len(a)<800: return 0
    x=np.lib.stride_tricks.sliding_window_view(a,800)[::320]; x=x-x.mean(1,keepdims=True); loud=(x**2).mean(1); x=x[loud>max(1e-7,np.percentile(loud,90)/100)]
    same=np.fft.irfft(abs(np.fft.rfft(x,1600))**2)[:,:267]*800/np.arange(800,533,-1)  # how much a piece is like itself some steps later: 60 to 500 Hz
    for s in same:
        at=np.flatnonzero((s[32:266]>=s[31:265])&(s[32:266]>=s[33:])&(s[32:266]>max(.5*s[0],.9*s[32:].max())))  # the first of the tops that are as good: the later ones are its double
        if len(at): found.append(16000/(32+at[0]))
    return float(np.median(found)) if len(found)>=5 else 0

def pause(f):
    """The longest time in seconds that a piece is almost silent. One at its end counts double: the film would end without music."""
    raw=subprocess.run([FFMPEG,"-v","error","-i",str(f),"-ac","1","-ar","8000","-f","f32le","-"],capture_output=True).stdout
    a=np.frombuffer(raw,np.float32); a=a[:len(a)//4000*4000].reshape(-1,4000)  # half seconds
    if not len(a): return 0
    db=20*np.log10(np.sqrt((a**2).mean(1))+1e-6); worst=run=0
    for quiet in db<np.percentile(db,75)-15: run=run+0.5 if quiet else 0; worst=max(worst,run)
    return max(worst,2*run)

def g_music(tags, seconds, song=None, change=0.5, tempo=0, key="", beat="4", lyrics="", language="en", ends=False):
    """Music from a description. With song (a file as long as wanted), change says how far to move away from it (0-1).
    tempo 0 and key "" are chosen from the description; nobody sings without lyrics. ends: a piece of its own, about as
    long as wanted, that comes to its end; without it the music plays all the time, to fade out with a film."""
    seed=random.randint(1,2**31); best=None
    if models.has("music"):
        # The model ends a piece about 5 seconds early, up to 10, and leaves silence. So it gets more time, and what is too much is cut off.
        # Recorded and planned seconds more than wanted; measured: under a film the music then played to the end in 28 of 28 pieces, before in 3 of 32.
        more,plan=(0,0) if song else (5,5) if ends or lyrics.strip() else (15,30)
        g={"ck":N("CheckpointLoaderSimple",ckpt_name="ace_step_1.5_turbo_aio.safetensors"),
           "te":N("TextEncodeAceStepAudio1.5",clip=["ck",1],tags=tags,lyrics=lyrics.strip() or "[Instrumental]",seed=seed,bpm=int(tempo) or guess_tempo(tags),duration=float(seconds+plan),timesignature=str(beat),language=language,
                  keyscale=key or guess_key(tags),generate_audio_codes=not song,cfg_scale=2.0,temperature=0.85,top_p=0.9,top_k=0,min_p=0.0),
           "zo":N("ConditioningZeroOut",conditioning=["te",0]),"la":N("EmptyAceStep1.5LatentAudio",seconds=float(seconds+more),batch_size=1),"ms":N("ModelSamplingAuraFlow",model=["ck",0],shift=3.0),
           "ks":N("KSampler",model=["ms",0],positive=["te",0],negative=["zo",0],latent_image=["la",0],seed=seed,steps=8,cfg=1.0,sampler_name="euler",scheduler="simple",denoise=1.0),
           "da":N("VAEDecodeAudio",samples=["ks",0],vae=["ck",2]),"sa":N("SaveAudio",audio=["da",0],filename_prefix="slate_music")}
        if song: g["lo"]=N("LoadAudio",audio=to_input(song,"song")); g["la"]=N("VAEEncodeAudio",audio=["lo",0],vae=["ck",2]); g["ks"]["inputs"]["denoise"]=float(change)
        cut=["-af","areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.3,areverse"] if ends else ["-t",f"{seconds:.3f}"]
        for n in range(3):  # one in five of the longer pieces has a pause that sounds like an error
            g["te"]["inputs"]["seed"]=g["ks"]["inputs"]["seed"]=seed+n
            a=comfy_run(g); out=a.with_name(a.stem+"_cut.flac"); ff("-i",a,*cut,out); gap=0 if ends or song else pause(out)
            if not best or gap<best[0]: best=(gap,out)
            if gap<=max(2,seconds/15): break
        return best[1]
    # the older model, for who has not downloaded the new one: it knows tempo and key only as words
    tags=", ".join(x for x in (tags,f"{tempo} bpm" if tempo else "",key) if x)
    g={"ck":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"ace_step_v1_3.5b.safetensors"}},
       "te":{"class_type":"TextEncodeAceStepAudio","inputs":{"clip":["ck",1],"tags":tags,"lyrics":lyrics,"lyrics_strength":0.99}},
       "zo":{"class_type":"ConditioningZeroOut","inputs":{"conditioning":["te",0]}},
       "la":{"class_type":"EmptyAceStepLatentAudio","inputs":{"seconds":float(seconds),"batch_size":1}},
       "ms":{"class_type":"ModelSamplingSD3","inputs":{"model":["ck",0],"shift":5.0}},
       "ks":{"class_type":"KSampler","inputs":{"model":["ms",0],"positive":["te",0],"negative":["zo",0],"latent_image":["la",0],"seed":seed,"steps":50,"cfg":5.0,"sampler_name":"euler","scheduler":"simple","denoise":1.0}},
       "da":{"class_type":"VAEDecodeAudio","inputs":{"samples":["ks",0],"vae":["ck",2]}},
       "sa":{"class_type":"SaveAudio","inputs":{"audio":["da",0],"filename_prefix":"slate_music"}}}
    if song:
        g["lo"]={"class_type":"LoadAudio","inputs":{"audio":to_input(song,"song")}}
        g["la"]={"class_type":"VAEEncodeAudio","inputs":{"audio":["lo",0],"vae":["ck",2]}}; g["ks"]["inputs"]["denoise"]=float(change)
    return comfy_run(g)

SFX_MIN = 12  # seconds: shorter ones often miss what was asked for
def g_sfx(words, seconds):
    """The sounds that the words describe, at least as long as wanted; the mix cuts them. They do not follow the picture."""
    if not models.has("effects"): raise RuntimeError("Sound effects need Stable Audio 3. Download it on the Models page, or turn the effects off.")
    sec=max(SFX_MIN,int(seconds)+2); text=f"{in_english(words)}. Length: {sec} seconds"
    return comfy_run({"ck":N("CheckpointLoaderSimple",ckpt_name="stable_audio_3_medium.safetensors"),"te":N("CLIPLoader",clip_name="t5gemma_b_b_ul2.safetensors",type="stable_audio"),
        "p":N("CLIPTextEncode",clip=["te",0],text=text),"n":N("CLIPTextEncode",clip=["te",0],text=""),"la":N("EmptyLatentAudio",seconds=float(sec),batch_size=1),
        "ks":N("KSampler",model=["ck",0],positive=["p",0],negative=["n",0],latent_image=["la",0],seed=random.randint(1,2**31),steps=8,cfg=1.0,sampler_name="lcm",scheduler="simple",denoise=1.0),
        "d":N("VAEDecodeAudio",samples=["ks",0],vae=["ck",2]),"save":N("SaveAudio",audio=["d",0],filename_prefix="slate_sfx")})

ENGLISH=re.compile(r"\b(?:a|the|and|with|voice|very|man|woman|boy|girl|male|female|old|young|child|teenager|elderly|calm|sad|angry|afraid|happy|warm|soft|deep|slow|fast|loud|quiet|tired|make|change|turn|replace|remove|put|into|\w+(?:ing|ed|ly))\b",re.I)
_english={}  # what was translated once
def in_english(words):
    """The speech engine, the sound effects and changing a video follow English and hardly any other language, so the writer translates.
    shortcut: words without accents count as English when one of ENGLISH is among them; a language detector if that misses too much."""
    if not words or words.isascii() and ENGLISH.search(words): return words
    if words not in _english:
        release("voice"); release("comfy")  # the writer needs the memory for a moment
        if new:=planner.in_english(words): _english[words]=new
    return _english.get(words,words)
def acted(how):
    """"ill, whispering" -> what the voice model is told. Known words have a direction that was tried; the rest stays in the user's words, in English."""
    known={k:v for group in VOICE_HOW.values() for k,v in group.items()}; words=[x.strip() for x in how.split(",") if x.strip()]
    return ", ".join([known[w.lower()] for w in words if w.lower() in known]+[x for x in [in_english(", ".join(w for w in words if w.lower() not in known))] if x])
def script(text, how):
    """A line as Drama 3 reads it: how it is said, and what the body does before, between and after its sentences."""
    text=" ".join(re.sub(r"[\[\]<>]"," ",text).split()); words=[x.strip() for x in how.split(",") if x.strip()]; known=[ACTING[w.lower()] for w in words if w.lower() in ACTING]
    ways=[k[0] for k in known]+[re.sub(r"[\[\]<>]"," ",x) for x in [in_english(", ".join(w for w in words if w.lower() not in ACTING))] if x]; before,mid,after=([x for k in known for x in k[i]] for i in (1,2,3))
    parts=re.split(r"(?<=[.!?…])\s+(?=\S)",text)
    if len(parts)==1: parts=re.split(r"(?<=[,;:])\s+(?=\S)",text)
    said="".join(p+(f" [{mid[i%len(mid)]}] " if mid else " ") for i,p in enumerate(parts[:-1]))+parts[-1]
    if "whisper" in ", ".join(ways): said=f"<whisper>{said}</whisper>"
    return " ".join([f"[{', '.join(ways)}]",*(f"[{x}]" for x in before[:2]),said,*(f"[{x}]" for x in after[:1])])
WHISPER="highpass=f=150,afftfilt=real='hypot(re,im)*cos((random(0)*2-1)*2*3.14)':imag='hypot(re,im)*sin((random(1)*2-1)*2*3.14)':win_size=512:overlap=0.8"  # takes the pitch out: the model only speaks softly
READS=("en","fr","de","es","it","pt","ja","zh")  # the languages whose numbers ZONOS3 reads
def language(text):
    """The language of a text nobody told it of, as far as its numbers need it: Turkish, English or "" (unknown)."""
    return "tr" if re.search("[ığşĞŞİ]",text) else "en" if text.isascii() and ENGLISH.search(text) else ""
def as_said(text, lang=""): return spoken.as_said(text,lang or language(text))
def aloud(text, lang):
    """The words as the engine gets them. What stands in brackets at the start is not said, it would be a direction."""
    text=as_said(" ".join(re.sub(r"^\s*[(（]([^)）]*)[)）]",r"\1 ",text).split()),lang); return spoken.turkish(text) if lang=="tr" else text
def g_voice(text, like=None, instruct="", how="", speed=0, effect_preset="", seed=0, plain=None, lang="", acted_only=False, steady=True, words=""):
    """A wav of somebody saying the text, in the language it is written in (lang, when it is known). like: a recording whose voice
    is copied; without one, instruct describes the voice. how: the way it is said (whispering, afraid). effect_preset: one of
    VOICE_EFFECTS; plain: a file for the recording without it and without the whisper, to copy the voice from.
    Calm lines are ZONOS3's when it is installed: it speaks clearer, but cannot act. The others are Drama 3's: it sobs, pants and shouts.
    Both only copy a voice; VoxCPM2 makes it up, and says what they cannot. acted_only: VoxCPM2 in any case. steady: False for a
    narrator, whom VoxCPM2 reads (chosen by ear); Drama 3 then only gets the states of ACTING.
    FireRedTTS3, when it is installed, says what nobody has to act, narrator or not, once it has a voice to copy and knows its words (words: what is said in like).
    The rests between the words follow the marks in the text, except where somebody acts."""
    seed=seed or random.randrange(1,2**31); played=any(w.strip().lower() in ACTING for w in how.split(","))
    ways=[re.sub("[()（）]"," ",y).strip() for y in (in_english(instruct),acted(how))]; acts=bool(ways[1]) and not acted_only and models.has("acting") and (steady or played)
    said=", ".join(x for x in ways[:1 if acts else 2] if x); said=f"({said})" if said else ""
    lang=lang or language(text); text=aloud(text,lang)
    calm=not how and not acted_only and (lang in READS or not re.search(r"\d",text)); me="acting" if acts else "natural" if calm and lang in LANG_NAMES and (words if like else steady) and models.has("natural") else "steady" if calm and steady and models.has("steady") else "voice"; parts=[""]; flow=not (acts or played or acted_only)
    for s in re.split(r"(?<=[.!?…。！？])\s*(?=\S)",text):  # the engine loses its way in long texts
        if parts[-1] and len(parts[-1])+len(s)>=300: parts.append(s)
        else: parts[-1]=f"{parts[-1]} {s}".strip()
    check_stop()
    if engines.ALL[me].state!="ready": release("comfy")
    files=[]; design=None; tag=uuid.uuid4().hex; out=OUTDIR/f"voice_{tag}.wav"
    try:
        if me!="voice" and not like: like=design=OUTDIR/f"voice_{tag}_design.wav"; words=parts[0]; _say(said+parts[0],len(parts[0]),None,seed,design)
        for i,part in enumerate(parts):
            files.append(OUTDIR/f"voice_{tag}_{i}.wav"); _say(script(part,how) if acts else said+part if me=="voice" else part,len(part),like or (files[0] if i else None),seed,files[-1],me,lang,part if flow else "",aloud(words,lang))
            if flow: breathe(files[-1],part)
        n=len(files); chain="".join(f"[{i}:a]{'apad=pad_dur=0.3' if i<n-1 else 'anull'}[a{i}];" for i in range(n))+"".join(f"[a{i}]" for i in range(n))+f"concat=n={n}:v=0:a=1"
        if speed and speed!=1: chain+=f",atempo={speed}"
        effect=",".join(x for x in ("whisper" in ways[1].lower() and WHISPER,VOICE_EFFECTS.get(effect_preset)) if x)
        def save(files, chain, to):
            src=[x for f in files for x in ("-i",f)]
            loud=float(re.findall(r"I:\s+(\S+) LUFS",ff(*src,"-filter_complex",chain+",ebur128[a]","-map","[a]","-f","null","-"))[-1])  # some voices come out much quieter than others
            ff(*src,"-filter_complex",chain+f",volume={max(-12,min(20,-18-loud)):.1f}dB,alimiter=limit=0.9:level=false[a]","-map","[a]","-ar","48000","-ac","1",to)
        save(files,chain+(","+effect if effect else ""),out)
        if plain: save([like],"[0:a]anull",plain) if acts else save(files,chain,plain)  # nobody copies a voice from its sobs
    finally:
        for f in (*files,design): f and rid(f)
    return out
def g_lines(texts, like, lang="", **more):
    """These lines, spoken in one breath so that the melody goes on from one to the next: a wav for each, or None when nobody can tell where one ends."""
    lang=lang or language(" ".join(texts)); ended=[t if MARK.search(t.rstrip()[-2:]) else t.rstrip()+"." for t in texts]; said=[aloud(t,lang) for t in ended]
    f=g_voice(" ".join(ended),like,lang=lang,**more); a=read_wav(f); rid(f); found=rests(a," ".join(said)); ends=np.cumsum([len(t)+1 for t in said])-1
    cuts=[next((r for r,m in found if m and m.end()==end),None) for end in ends[:-1]]
    if not all(cuts) or any(not m and e-s>STRAY for (s,e),m in found): return None
    first,last,_=_rests(a); spans=[(b,e) for b,e in zip([first,*(e for _,e in cuts)],[*(s for s,_ in cuts),last])]; pace=sum(e-b for b,e in spans)/sum(map(len,said))
    if any(not .5<(e-b)/len(t)/pace<2 for (b,e),t in zip(spans,said)): return None  # a line this fast or slow has words of its neighbour
    out=[OUTDIR/f"voice_{uuid.uuid4().hex}.wav" for _ in texts]
    for f,(b,e) in zip(out,spans): write_wav(f,a[round(max(0,b-.08)*48000):round((e+.08)*48000)])
    return out
SAY = 300  # seconds for one line; a voice that needs longer hangs
def _say(said, letters, like, seed, out, me="voice", lang="", text="", words=""):
    """One request to one of engines.VOICES. Now and then the engine repeats itself, stops early, or rests where the text (when it is given) has no mark: then another try with the next seed; the best one stays.
    The natural voice sometimes goes on as somebody else, which is heard by its height: more than 3 semitones from like is another person."""
    url={"voice":VOICE,"steady":STEADY,"acting":ACTED,"natural":NATURAL}[me]; most=letters/6+5 if me=="acting" else letters/3+2  # seconds. Acted lines took up to 15 for 84 letters; beyond that it only made noises
    for other in engines.VOICES:  # voice and steady need up to 15 GB together, beside what the screen takes; acting 12.5 alone, natural 8.5
        if other!=me and engines.ALL[other].state!="stopped" and models.hardware()["vram"]<(30 if {"acting","natural"}&{me,other} else 20)*models.GB: engines.ALL[other].stop()
    how={"voice":{"flow_steps":25,"cfg_scale":1.8},"steady":{},"acting":{"temperature":1.0,"top_p":0.9,"top_k":30},"natural":{"speaker_ref_text":words}}[me]
    body={"input":said,**how,**({"lang":lang} if me in ("acting","natural") and lang or me=="steady" and lang in READS else {}),**({"speaker_ref_b64":base64.b64encode(Path(like).read_bytes()).decode()} if like else {})}; tries=[]; own=height(read_wav(like)) if me=="natural" else 0
    for n in range(4 if own else 3):
        for again in (True,False):
            check_stop(); engines.ready(me,check_stop)
            try:
                with engines.asked(me): out.write_bytes(post(url+"/tts",{**body,"seed":seed+n},SAY)); break
            except engines.Fell as e:
                if not again: raise
                print("once more:",e)
        sec=ff_dur(out)
        if loudest(out)<-35: continue  # for some descriptions of a voice, about one take in 16 of VoxCPM2 is mute
        fits=letters/30<=sec<=most; wrong=stray(out,text) if text else 0; now=height(read_wav(out)) if own else 0; off=abs(12*math.log2(now/own)) if now else 0; off=off if off>3 else 0; tries.append((not fits,off,wrong,abs(sec-letters/14),n,out.read_bytes()))
        if fits and not off and not wrong: break
    if not tries: out.unlink(); raise RuntimeError("The speech engine only gave silence for this line. Try again, or describe the voice in other words.")
    out.write_bytes(min(tries)[-1])

# ---- ffmpeg helpers ----
FULL="No space left on device"
def crash(code):
    """How a program fell over, by the code it ended with; "" when it ended by itself. Windows' own codes for it begin with 0xC0; ffmpeg's errors are other large numbers there."""
    return f"signal {-code}" if code<0 else f"0x{code:08X}" if code>>24==0xC0 else ""
def ff(*args):
    """Run ffmpeg (overwriting the output) and return what it says; raise with its message when it fails."""
    args=[*map(str,args)]; plan=None
    if sum(map(len,args))>20000 and "-filter_complex" in args:  # Windows takes 32767 letters
        n=args.index("-filter_complex"); plan=Path(tempfile.gettempdir())/f"slate_{uuid.uuid4().hex}.txt"; plan.write_text(args[n+1],encoding="utf-8"); args[n:n+2]=["-/filter_complex",str(plan)]
    new=None if args[-1]=="-" or Path(args[-1]).exists() else Path(args[-1]); done=False
    p=subprocess.Popen([FFMPEG,"-nostdin","-y",*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        while not done:
            try: said=p.communicate(timeout=.5)[1].decode("utf-8","replace"); done=not p.returncode
            except subprocess.TimeoutExpired: planner.meanwhile(); continue  # a long film takes minutes: Stop does not wait for them
            if FULL in said and not done: raise RuntimeError("ffmpeg: "+FULL)  # the encoder's numbers come after it
            if how:=crash(p.returncode): print(said[-900:]); raise RuntimeError(f"ffmpeg: it crashed ({how}). Try again. If it happens again with a video of your own, save that video as MP4 with another program first.")
            if not done: raise RuntimeError("ffmpeg: "+said[-300:])
    finally:
        if p.poll() is None: p.kill(); p.communicate()
        plan and rid(plan)
        if new and not done: rid(new)  # half a file; on a full disk it takes the last of the room
    return said

def loudest(f):
    """The highest peak of a sound file, in dB: 0 is as loud as a file can be, -91 is silence."""
    return float(re.search(r"max_volume: (-?[\d.]+)",ff("-i",f,"-af","volumedetect","-f","null","-"))[1])

def _clock(before, said):
    t=re.findall(before+r"(\d+):(\d+):([\d.]+)",said); return int(t[-1][0])*3600+int(t[-1][1])*60+float(t[-1][2]) if t else None
def says(p, *more):
    """What ffmpeg says about a file without reading it through."""
    return subprocess.run([FFMPEG,*more,"-i",str(p)],capture_output=True).stderr.decode("utf-8","replace")
def told_dur(p):
    """The seconds a media file says it has. None: it does not say, like what a browser recorded."""
    said=says(p)
    if "Duration" not in said: raise RuntimeError(f"cannot read media file: {p}")
    return _clock("Duration: ",said)
def ff_dur(p, seen=False):
    """How many seconds a media file has; seen: only its pictures, because the sound often goes on longer."""
    sec=told_dur(p)
    if seen or sec is None:
        last=_clock("time=",ff("-i",p,*(["-map","0:v:0"] if seen else []),"-c","copy","-f","null","-"))  # where the last picture begins: a bit before the end
        if sec is None or last is not None and last<sec-.2: sec=last
    if sec is None: raise RuntimeError(f"cannot read media file: {p}")
    return sec

def frames(clip, fps):
    """How many pictures a clip has at this rate."""
    return int(re.findall(r"frame=\s*(\d+)",ff("-i",clip,"-map","0:v","-vf",f"fps={fps}","-f","null","-"))[-1])

def ff_size(p):
    """(width, height) of a video or picture."""
    return tuple(map(int,re.findall(r" Video: .*? (\d+)x(\d+)[, ]",ff("-i",p,"-vf",even(p)+"null","-frames:v","1","-f","null","-"))[-1]))  # the last line is what comes out: a phone's video turned upright

# ---- the user's own files ----
def _boxes(b):
    """(kind, content) of the boxes that lie one after the other in a HEIC, AVIF or MP4 file."""
    i=0
    while i+8<=len(b):
        n,at=int.from_bytes(b[i:i+4],"big"),8
        if n==1: n,at=int.from_bytes(b[i+8:i+16],"big"),16
        n=n or len(b)-i
        if n<at: return
        yield bytes(b[i+4:i+8]),b[i+at:i+n]; i+=n

def _heic_main(b):
    """(the number of the picture a HEIC file shows, the filters that turn and mirror it as the camera was held)."""
    num=lambda x: int.from_bytes(x,"big")
    meta=dict(_boxes(dict(_boxes(b))[b"meta"][4:])); pitm=meta[b"pitm"]; main=num(pitm[4:8] if pitm[0] else pitm[4:6])
    of=dict(_boxes(meta[b"iprp"])); has=[(k,v) for k,v in _boxes(of[b"ipco"])]; m=of[b"ipma"]; wide=4 if m[0] else 2; big=m[3]&1; i=8; turns=[]
    for _ in range(num(m[4:8])):
        item,n=num(m[i:i+wide]),m[i+wide]; i+=wide+1
        for _ in range(n):
            k,v=has[p-1] if (p:=num(m[i:i+1+big])&(0x7fff if big else 0x7f)) else (b"",b""); i+=1+big
            if item==main: turns+=[["transpose=2"],["hflip","vflip"],["transpose=1"]][(v[0]&3)-1] if k==b"irot" and v[0]&3 else ["hflip" if v[0]&1 else "vflip"] if k==b"imir" else []
    return main,turns

def _phone_colours(f):
    """The filters that bring a photo from the wider colours of phones (Display P3) to those of a screen, or none. Without them its colours look dull, as nothing after this reads the profile in the file."""
    with open(f,"rb") as x: head=x.read(1<<18)
    if head[:4]==b"\x89PNG" and (i:=head.find(b"iCCP"))>0:  # a PNG packs it, behind a name and two zeros
        try: head=zlib.decompressobj().decompress(head[head.index(b"\0",i)+2:],1<<18)
        except (ValueError,zlib.error): pass
    return ["format=gbrp|gbrap","setparams=color_primaries=smpte432:color_trc=iec61966-2-1:colorspace=gbr:range=pc","zscale=p=bt709","sidedata=mode=delete:type=ICC_PROFILE"] if "Display P3".encode("utf-16-be") in head else []

def open_heic(f):
    """Make an ordinary picture of a phone's HEIC photo, in its place. ffmpeg reads only the tiles it is made of, and not how the phone was held. Any other file, or one that cannot be read, stays as it is."""
    with open(f,"rb") as x: head=x.read(12)
    if head[4:8]!=b"ftyp" or head[8:] not in (b"heic",b"heix",b"heim",b"heis",b"mif1",b"avif"): return f
    out=Path(f"{f}.png")
    try:
        main,turns=_heic_main(memoryview(Path(f).read_bytes())); t=says(f,"-v","verbose"); tiles=[]
        for part in t.split("Stream group ")[1:]:
            if int(re.match(r"#0:\d+\[(\w+)\]",part)[1],16)==main: w,h=map(int,re.search(r" (\d\d+)x(\d+)",part).groups()); tiles=re.findall(r"Stream #(0:\d+)\[.* (\d\d+)x\d+.*\(dependent\)",part)
        if tiles:
            cols=-(-w//int(tiles[0][1])); join=(f"xstack=inputs={len(tiles)}:grid={cols}x{len(tiles)//cols}," if len(tiles)>1 else "")+f"crop={w}:{h}:0:0"
        else: tiles=[(re.search(rf"Stream #(0:\d+)\[0x{main:x}\]",t)[1],)]; join="null"
        ff("-noautorotate","-i",f,"-filter_complex","".join(f"[{x[0]}]" for x in tiles)+",".join([join,*turns,*_phone_colours(f),"format=rgb24"]),"-frames:v","1","-compression_level","1",out)
        os.replace(out,f)
    except (RuntimeError,LookupError,TypeError,ValueError) as e: print("heic:",e); out.unlink(missing_ok=True)
    return f

def probe(path):
    """("image"|"video"|"audio"|None, has sound) of any file."""
    t=says(path)
    if "Tile Grid" in t: raise RuntimeError("this HEIC picture could not be put together")  # ffmpeg would return one tile of it
    sound=" Audio: " in t; m=re.search(r"Duration: (\d+):(\d+):([\d.]+)",t)
    if not any(" Video: " in l and "attached pic" not in l for l in t.splitlines()): return ("audio" if sound else None), sound  # a cover is not a video
    sec=int(m[1])*3600+int(m[2])*60+float(m[3]) if m else None
    still=re.search(r"Input #0, (image2|\w+_pipe|mov,)",t) if sec is None else sec<=0.1  # a browser recording has no duration either
    return ("image" if still else "video"), sound

def fill(w, h, at=(.5,.5)): return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"+(f":(iw-ow)*{at[0]}:(ih-oh)*{at[1]}" if tuple(at)!=(.5,.5) else "")+",setsar=1"  # as Wan does with a start image

def framed(w, h, whole=False, at=(.5,.5)):
    """The filter that puts a picture in a frame of w x h: it fills the frame, or is seen whole before a blurred copy of itself."""
    if not whole: return fill(w,h,at)
    return (f"split[a][b];[a]{fill(w//8*2,h//8*2)},gblur=sigma={w/100:.1f},eq=brightness=-0.08,scale={w}:{h},setsar=1[back];"
            f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,setsar=1[whole];[back][whole]overlay=(W-w)/2:(H-h)/2")

def even(src):
    """What an old or a camcorder's video needs before any other filter, with a comma behind; "" for all others: whole pictures, where each is two halves of different moments, and square dots, where the picture is saved narrower than it is."""
    said=says(src); line=next((l for l in said.splitlines() if " Video: " in l and "attached pic" not in l),""); dots=re.search(r"\[SAR (\d+):(\d+) ",line)
    if re.search(r"Input #0, (image2|\w+_pipe)",said): return ""  # the dots of a scan: browsers show them square
    return ("bwdif=mode=send_frame:deint=interlaced," if re.search(r"(top|bottom)( coded)? first",line) else "")+("scale='trunc(iw*clip(sar,.25,4)/2)*2':ih,setsar=1," if dots and dots[1]!=dots[2] else "")
def sdr(src):
    """The filter that gives a phone's HDR video the colours of any other video; "" when it is none. Without it the picture is grey and flat."""
    hdr=re.search(r" Video: .*(arib-std-b67|smpte2084)",says(src))
    # 203 nits are white in HDR; up to half of that nothing changes, and what is brighter, up to the usual 1000 (4.93 times that), is drawn in above it. The filters work with eight times the data: scale down first
    return hdr and (f"setparams=color_primaries=bt2020:color_trc={hdr[1]}:colorspace=bt2020nc,zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,"
                    "tonemap=mobius:param=0.5:peak=4.93:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p") or ""

def own_photo(src, out, clear=False):
    """Also turns a phone photo upright. Smaller than the camera's: nothing here renders above 1920. The models do not know
    clear ground and would show whatever colour is hidden under it, so it becomes white unless clear."""
    size=",".join(["scale=w='min(2048,iw)':h='min(2048,ih)':force_original_aspect_ratio=decrease",*_phone_colours(src)])
    ff("-i",src,"-vf",size if clear else size+",format=rgba,split[a][b];[a]lutrgb=r=255:g=255:b=255:a=255[white];[white][b]overlay=format=rgb,format=rgb24","-frames:v","1",out)
    return out

def own_clip(src, w, h, out, sec=0, fps=32, speed=1, whole=False, at=(.5,.5)):
    """The user's video as a scene clip: the film's size and frame rate, no sound. Holds its last frame until sec. at: where the part sits that fills the frame, 0-1 across and down."""
    # shortcut: slow motion shows pictures twice; draw the ones in between with a frame interpolation model when that looks rough
    tone=sdr(src); tone=tone and f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,{tone},"
    enc=["-an","-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18",out]
    vf=even(src)+(f"setpts=PTS/{speed}," if speed!=1 else "")+f"fps={fps},"+tone+framed(w,h,whole,at)  # after a scale the fps filter no longer knows how long the last picture lasts and drops it
    ff("-i",src,"-map","0:v:0","-vf",vf,*enc); d=ff_dur(out)
    if sec>d: ff("-i",src,"-map","0:v:0","-vf",vf+f",tpad=stop_mode=clone:stop_duration={sec-d:.3f}",*enc)
    return out

def paced(src, speed, out):
    """A sound, faster or slower at the same pitch."""
    ff("-i",src,"-af",f"atempo={speed}" if speed>=.5 else f"atempo=0.5,atempo={speed*2}",out)  # atempo goes down to 0.5
    return out

def own_sound(src, out, sec=None, loop=False):
    """The sound of the user's file as a wav: the first sec seconds, with loop repeated to fill them."""
    ff(*(["-stream_loop","-1"] if loop else []),"-i",src,"-map","0:a:0","-ac","2","-ar","44100",*(["-t",f"{sec:.3f}"] if sec else []),out)
    return out

def looped(src, out, cross=2):
    """A recording that can be played round and round: its last seconds cross into its first ones. Every one comes out equally loud and even, without single bangs.
    Up to five minutes; ValueError when it is too short or silent."""
    sec=min(300,ff_dur(src)); even=out.with_name(f"{out.stem}_even.wav")
    if sec<4: raise ValueError("Slate Studio needs at least four seconds of it.")
    if loudest(src)<-60: raise ValueError("There is nothing to hear in this recording.")
    try:
        ff("-i",src,"-map","0:a:0","-t",f"{sec:.3f}","-af","loudnorm=I=-30:LRA=5:TP=-9,aresample=48000,alimiter=limit=0.25:level=disabled","-ac","2","-c:a","pcm_s16le",even)  # 0.25: -12 dB; loudnorm itself takes no lower peak than -9
        sec=min(sec,ff_dur(even)); ff("-i",even,"-i",even,"-filter_complex",f"[0:a]atrim={cross}:{sec},asetpts=PTS-STARTPTS[a];[1:a]atrim=0:{cross},asetpts=PTS-STARTPTS[b];[a][b]acrossfade=d={cross}:c1=qsin:c2=qsin[o]","-map","[o]",out)
    finally: rid(even)
    return out

def own_voice(src, out):
    """A sample to copy a voice from: the first minute. ValueError when there is too little to hear in it."""
    own_sound(src,out,60); sec=ff_dur(out)
    bad="Slate Studio needs at least two seconds of the voice." if sec<2 else "This recording is almost silent. Check the microphone, or choose a louder one." \
        if loudest(out)<-35 else ""
    if bad: out.unlink(); raise ValueError(bad)
    return out

# ---- first frames ----
def to_input(src, tag):
    """Copy an image into ComfyUI's input folder, return its name there."""
    dst=COMFY_IN/f"film_{tag}_{uuid.uuid4().hex[:6]}{Path(src).suffix}"; shutil.copy(src,dst); return dst.name

def picture(prompt, model, w, h, lora="", weight=0.8, src=None, change=1.0, seed=None):
    """Draw a picture -> file. src: a picture to redraw; change (0-1): how far to move away from it. model: also a workflow of the user, see rig.py."""
    if model.startswith("flow:"): import rig; return rig.picture(prompt,model,w,h,lora,weight)  # here, because rig.py needs this module
    return comfy_run(draw.graph(model,prompt+trigger(lora),w,h,lora,weight,src and to_input(src,"redraw"),change,seed))
FINE = ", cinematic, highly detailed"  # what is added to the words for a first picture
def first_frame(prompt, model, w, h, tag, lora="", weight=0.8):
    """Draw the picture a clip of w×h starts with, larger than the clip (stills.py) -> its name in ComfyUI's input folder."""
    return to_input(stills.large(lambda W,H: picture(prompt+FINE,model,W,H,lora,weight),w,h,draw.taught(model)),tag)

def klein(prompt, refs, w, h, seed=None, part=None):
    """Draw a picture with FLUX.2 klein -> file. refs: the pictures the prompt calls "image 1", "image 2", ...: people, places
    or things to show again, or the picture to change. part: a picture that is white where the first of them is drawn anew; around it the noise leaves it alone (paint.py)."""
    w,h=(max(256,round(x/16)*16) for x in (w,h))
    g={"m":N("UNETLoader",unet_name="flux-2-klein-4b-fp8.safetensors",weight_dtype="default"),"c":N("CLIPLoader",clip_name="qwen_3_4b.safetensors",type="flux2",device="default"),"v":N("VAELoader",vae_name="flux2-vae.safetensors"),
       "p":N("CLIPTextEncode",clip=["c",0],text=prompt),"z":N("ConditioningZeroOut",conditioning=["p",0]),"l":N("EmptyFlux2LatentImage",width=w,height=h,batch_size=1),
       "s":N("Flux2Scheduler",steps=4,width=w,height=h),"k":N("KSamplerSelect",sampler_name="euler"),"r":N("RandomNoise",noise_seed=random.randint(1,2**31) if seed is None else seed)}
    pos,neg=["p",0],["z",0]
    for i,f in enumerate(refs):
        g|={f"i{i}":N("LoadImage",image=to_input(f,"ref")),f"t{i}":N("ImageScaleToTotalPixels",image=[f"i{i}",0],upscale_method="lanczos",megapixels=1.0,resolution_steps=16),f"e{i}":N("VAEEncode",pixels=[f"t{i}",0],vae=["v",0]),
            f"rp{i}":N("ReferenceLatent",conditioning=pos,latent=[f"e{i}",0]),f"rn{i}":N("ReferenceLatent",conditioning=neg,latent=[f"e{i}",0])}
        pos,neg=[f"rp{i}",0],[f"rn{i}",0]
    if part: g|={"lm":N("LoadImageMask",image=to_input(part,"part"),channel="red"),"l":N("SetLatentNoiseMask",samples=["e0",0],mask=["lm",0])}
    g|={"g":N("CFGGuider",model=["m",0],positive=pos,negative=neg,cfg=1.0),"a":N("SamplerCustomAdvanced",noise=["r",0],guider=["g",0],sampler=["k",0],sigmas=["s",0],latent_image=["l",0]),
        "d":N("VAEDecode",samples=["a",0],vae=["v",0]),"o":N("SaveImage",images=["d",0],filename_prefix="slate_still")}
    return comfy_run(g)

def cutout(src, out):
    """The subject of a picture without what is behind it -> a PNG with a clear ground, as large as the picture.
    Either model at times takes a print for the subject and drops the cup or the sticker it is on, so what one of them sees stays: b, or a where it sees more.
    shortcut: glass keeps what was seen through it. Lucida alone makes it clear, but also a framed poster; ask the user when that matters."""
    mask=lambda n: N("RemoveBackground",bg_removal_model=["m"+n,0],image=["i",0]); both=lambda how,a,b: N("MaskComposite",destination=[a,0],source=[b,0],x=0,y=0,operation=how)
    g={"i":N("LoadImage",image=to_input(src,"cut")),"ma":N("LoadBackgroundRemovalModel",bg_removal_name="birefnet.safetensors"),"mb":N("LoadBackgroundRemovalModel",bg_removal_name="lucida.safetensors"),
       "a":mask("a"),"b":mask("b"),"more":both("subtract","a","b"),"all":both("add","b","more"),"n":N("InvertMask",mask=["all",0]),"j":N("JoinImageWithAlpha",image=["i",0],alpha=["n",0]),"o":N("SaveImage",images=["j",0],filename_prefix="slate_still")}
    img=cv2.imdecode(np.fromfile(comfy_run(g),np.uint8),cv2.IMREAD_UNCHANGED)
    if img[...,3].max()<128: raise RuntimeError("Slate Studio found nothing in this picture that stands before a background.")
    img[...,3]=np.clip((img[...,3]-6.)*255/208,0,255)  # white paper comes out a little see-through, and a veil stays outside
    cv2.imencode(".png",own_colours(img))[1].tofile(out); return Path(out)
def own_colours(img):
    """Take the old background out of the soft edges of a cut-out (BGRA), else hair and glass keep a rim of it.
    Blur fusion: the colours of subject and ground are estimated around every pixel, first widely, then closely."""
    c=img[...,:3].astype(np.float32)/255; a=img[...,3:].astype(np.float32)/255; blur=lambda x,r: cv2.blur(x,(r,r)).reshape(x.shape); f=b=c
    for r in (90,6):
        near,far=blur(a,r)+1e-5,blur(1-a,r)+1e-5; f,b=blur(f*a,r)/near,blur(b*(1-a),r)/far
        f=np.clip(f+a*(c-a*f-(1-a)*b),0,1)
    return np.dstack([np.where(a>0,f*255,0).round().astype(np.uint8),img[...,3]])

def only(family):
    """Two video models do not fit in the memory of a normal PC: the last one leaves before the other comes."""
    if only.last not in (None,family): release("comfy")
    only.last=family
only.last=None

def ltx(prompt, rate):
    """What every graph with LTX-2 has: the model with its speed-up (lo), the words (c), eight steps (s, k)."""
    ck="ltx-2-19b-dev-fp8.safetensors"
    return {"ck":N("CheckpointLoaderSimple",ckpt_name=ck),"av":N("LTXVAudioVAELoader",ckpt_name=ck),"lo":N("LoraLoaderModelOnly",model=["ck",0],lora_name="ltx-2-19b-distilled-lora-384.safetensors",strength_model=1.0),
            "te":N("LTXAVTextEncoderLoader",text_encoder="gemma_3_12B_it_fp4_mixed.safetensors",ckpt_name=ck,device="default"),"p":N("CLIPTextEncode",clip=["te",0],text=prompt),"z":N("ConditioningZeroOut",conditioning=["p",0]),
            "c":N("LTXVConditioning",positive=["p",0],negative=["z",0],frame_rate=float(rate)),
            "s":N("ManualSigmas",sigmas="1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"),"k":N("KSamplerSelect",sampler_name="euler")}

LEAD = 0.3      # seconds before a character starts to speak
TALK_MAX = 12   # seconds of one speaking clip. shortcut: a longer line would have to be cut between words and chained; do that when people ask for speeches
class Wandered(RuntimeError): """The model left the picture and showed the speaker somewhere else."""
def talk(start, wav, prompt, sec, w, h, out, fps=32):
    """A clip of the picture (in ComfyUI input) speaking the wav, with LTX-2. The voice starts LEAD seconds in. The prompt is
    about the people only: words for something that is not in the picture make the model cut to another place, and "tripod" draws one."""
    prompt=f"Static shot, the picture does not move. One continuous shot. {prompt}"
    said=ff_dur(wav); least=LEAD+said+0.4; sec=min(max(sec,least),TALK_MAX)  # shortcut: a longer scene with a short line is this long; go on without the voice when people miss the rest
    if least>TALK_MAX: raise RuntimeError(f"This line takes {said:.0f} seconds to say, and lip sync works up to {TALK_MAX-1}. Split the line over two scenes, or switch lip sync off for this scene.")
    only("ltx"); tag=uuid.uuid4().hex[:6]; level,voice=(OUTDIR/f"{Path(out).stem}_{tag}{x}.wav" for x in ("_level","_said"))
    rate=30 if fps==60 else fps; k=min(1,(832*480/(w*h))**0.5); gw,gh=(max(256,round(x*k/32)*32) for x in (w,h))
    skip=round(rate*0.7); frames=-(-round(sec*rate+skip)//8)*8+1  # skip: the compressed start picture shows for this long
    try:
        ff("-i",wav,"-af","loudnorm=I=-16:TP=-1.5","-ar","48000","-ac","2",level)
        heard=to_input(build_track([(None,LEAD+skip/rate),(level,sec)],frames/rate,voice),"talk")
        for seed in (random.randint(1,2**31),random.randint(1,2**31)):
            g=ltx(prompt,rate)|{
               "cam":N("LoraLoaderModelOnly",model=["lo",0],lora_name="ltx-2-19b-lora-camera-control-static.safetensors",strength_model=1.0),
               # img_compression: from a clean picture the model likes to make a clip that does not move at all
               "im":N("LoadImage",image=start),"sc":N("ImageScale",image=["im",0],upscale_method="lanczos",width=gw,height=gh,crop="center"),"pp":N("LTXVPreprocess",image=["sc",0],img_compression=60),
               "lv":N("EmptyLTXVLatentVideo",width=gw,height=gh,length=frames,batch_size=1),"iv":N("LTXVImgToVideoInplace",vae=["ck",2],image=["pp",0],latent=["lv",0],strength=1.0,bypass=False),
               "la":N("LoadAudio",audio=heard),"ae":N("LTXVAudioVAEEncode",audio=["la",0],audio_vae=["av",0]),"mk":N("SolidMask",value=0.0,width=1024,height=1024),"am":N("SetLatentNoiseMask",samples=["ae",0],mask=["mk",0]),
               "al":N("LTXVConcatAVLatent",video_latent=["iv",0],audio_latent=["am",0]),"g":N("CFGGuider",model=["cam",0],positive=["c",0],negative=["c",1],cfg=1.0),
               "r":N("RandomNoise",noise_seed=seed),
               "sa":N("SamplerCustomAdvanced",noise=["r",0],guider=["g",0],sampler=["k",0],sigmas=["s",0],latent_image=["al",0]),"sp":N("LTXVSeparateAVLatent",av_latent=["sa",0]),
               "d":N("VAEDecodeTiled",samples=["sp",0],vae=["ck",2],tile_size=512,overlap=64,temporal_size=64,temporal_overlap=8)}
            g|={"cv":N("CreateVideo",images=smooth(g,["d",0],fps//rate),fps=float(fps)),"o":N("SaveVideo",video=["cv",0],filename_prefix="slate_talk",format="auto",codec="auto")}
            raw=comfy_run(g,timeout=1800)
            if cut:="pts_time" in ff("-i",raw,"-vf","select='gte(scene,0.2)',showinfo","-an","-f","null","-"): continue  # somebody tiny in a wide view: it cuts to a face of its own
            ff("-i",raw,"-an","-vf",f"trim=start_frame={skip*fps//rate},setpts=PTS-STARTPTS,"+fill(w,h),*finish.encode(False,18),out)
            if "freeze_start" not in ff("-i",out,"-vf","freezedetect=n=0.001:d=1.2","-f","null","-"): break
        if cut: raise Wandered("The speaker is too small in this picture for moving lips. Choose a closer shot, or switch the moving lips off.")
        return Path(out)
    finally:
        for f in (level,voice): rid(f)

def smooth(g, images, times):
    """Add to a graph what draws the pictures between its frames: times as many of them -> the link to take instead."""
    if times==1: return images
    if not (MODELS/"frame_interpolation"/SMOOTH).is_file(): raise RuntimeError("Smooth motion needs one more file (70 MB), which belongs to Slate Studio's video model. Download it on the Models page.")
    g|={"fm":N("FrameInterpolationModelLoader",model_name=SMOOTH),"fi":N("FrameInterpolate",interp_model=["fm",0],images=images,multiplier=times)}
    return ["fi",0]

QUICK_AREA = 1280*704  # pixels of a frame that quick_i2v draws, whatever the film's frame: at half of it LTX-2 made things up
def quick_i2v(start, prompt, frames, w, h, fps, end=None, seed=None):
    """What comfy_i2v does, with LTX-2: first at half the size, then doubled and gone over again. As many frames as comfy_i2v gives for the same number. Its own sound is not taken."""
    only("ltx"); seed=random.randint(1,2**31) if seed is None else seed; up,nth=FPS[fps]; rate=30 if fps==60 else fps; want=(frames-1)*up*rate//(nth*fps)+1; made=-(-(want-1)//8)*8+1
    k=(QUICK_AREA/(w*h))**0.5; gw,gh=(max(256,round(x*k/64)*32) for x in (w,h)); g=ltx(prompt,rate)
    size=lambda n: {"width":gw*n,"height":gh*n}
    g|={"l1":N("EmptyLTXVLatentVideo",**size(1),length=made,batch_size=1),"um":N("LatentUpscaleModelLoader",model_name="ltx-2-spatial-upscaler-x2-1.0.safetensors"),"l2":N("LTXVLatentUpsampler",samples=["v1",2],upscale_model=["um",0],vae=["ck",2]),
        "la":N("LTXVEmptyLatentAudio",frames_number=made,frame_rate=rate,batch_size=1,audio_vae=["av",0]),"s2":N("ManualSigmas",sigmas="0.909375, 0.725, 0.421875, 0.0"),"im":N("LoadImage",image=start),**({"last":N("LoadImage",image=end)} if end else {})}
    for n,steps,sound in ((1,"s",["la",0]),(2,"s2",["sp1",1])):
        # the first pass gets its pictures compressed, as LTX-2 expects of a video; the second gets them clean, so the clip starts exactly with its picture
        def pic(of): g.update({f"{of}s{n}":N("ImageScale",image=[of,0],upscale_method="lanczos",**size(n),crop="center"),f"{of}{n}":N("LTXVPreprocess",image=[f"{of}s{n}",0],img_compression=33 if n==1 else 0)}); return [f"{of}{n}",0]
        g[f"i{n}"]=N("LTXVImgToVideoInplace",vae=["ck",2],image=pic("im"),latent=[f"l{n}",0],strength=1.0,bypass=False); pos,neg,video=["c",0],["c",1],[f"i{n}",0]
        if end: g[f"e{n}"]=N("LTXVAddGuide",positive=pos,negative=neg,vae=["ck",2],latent=video,image=pic("last"),frame_idx=want-1,strength=1.0); pos,neg,video=([f"e{n}",i] for i in range(3))
        g|={f"g{n}":N("CFGGuider",model=["lo",0],positive=pos,negative=neg,cfg=1.0),f"r{n}":N("RandomNoise",noise_seed=seed+n),f"al{n}":N("LTXVConcatAVLatent",video_latent=video,audio_latent=sound),
            f"sa{n}":N("SamplerCustomAdvanced",noise=[f"r{n}",0],guider=[f"g{n}",0],sampler=["k",0],sigmas=[steps,0],latent_image=[f"al{n}",0]),f"sp{n}":N("LTXVSeparateAVLatent",av_latent=[f"sa{n}",0]),
            f"v{n}":N("LTXVCropGuides",positive=pos,negative=neg,latent=[f"sp{n}",0])}
    g|={"d":N("VAEDecodeTiled",samples=["v2",2],vae=["ck",2],tile_size=512,overlap=64,temporal_size=64,temporal_overlap=8),"cut":N("ImageFromBatch",image=["d",0],batch_index=0,length=want)}
    g|={"cv":N("CreateVideo",images=smooth(g,["cut",0],fps//rate),fps=float(fps)),"o":N("SaveVideo",video=["cv",0],filename_prefix="film_clip",format="auto",codec="auto")}
    raw=comfy_run(g,timeout=1800); out=raw.with_name(raw.stem+"_n.mp4"); ff("-i",raw,"-an","-vf",fill(w,h),*finish.encode(False,15),out); return out

def comfy_i2v(start_name, prompt, frames, w=640, h=640, fps=32, end=None, model="auto", seed=None):
    """Wan 2.2 i2v, brought to the frame rate by drawing frames in between. start_name: a png in ComfyUI input; end: one to arrive at. The speed-up LoRA
    keeps the camera nearly still, so the first quarter, where the movement is decided, is made without it (k0). cfg 3.5 there burned the colours in 2 of 4 clips.
    model: one of animate.usable(). LTX-2 has a graph of its own. A Wan model with the speed-up built in cannot do that first quarter without it."""
    own=animate.pick(model); seed=random.randint(1,2**31) if seed is None else seed
    if own==animate.QUICK: return quick_i2v(start_name,prompt,frames,w,h,fps,end,seed)
    only("wan")
    g={"clip":{"class_type":"CLIPLoader","inputs":{"clip_name":"umt5_xxl_fp8_e4m3fn_scaled.safetensors","type":"wan","device":"default"}},
       "vae":{"class_type":"VAELoader","inputs":{"vae_name":"wan_2.1_vae.safetensors"}},
       "pos":{"class_type":"CLIPTextEncode","inputs":{"clip":["clip",0],"text":prompt}},
       "neg":{"class_type":"CLIPTextEncode","inputs":{"clip":["clip",0],"text":NEG_WAN}},
       "img":{"class_type":"LoadImage","inputs":{"image":start_name}},
       "mhi":{"class_type":"UNETLoader","inputs":{"unet_name":"wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors","weight_dtype":"default"}},
       "mlo":{"class_type":"UNETLoader","inputs":{"unet_name":"wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors","weight_dtype":"default"}},
       "lhi":{"class_type":"LoraLoaderModelOnly","inputs":{"model":["mhi",0],"lora_name":"wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors","strength_model":1.0}},
       "llo":{"class_type":"LoraLoaderModelOnly","inputs":{"model":["mlo",0],"lora_name":"wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors","strength_model":1.0}},
       "shi":{"class_type":"ModelSamplingSD3","inputs":{"model":["lhi",0],"shift":5.0}},
       "slo":{"class_type":"ModelSamplingSD3","inputs":{"model":["llo",0],"shift":5.0}},
       "i2v":{"class_type":"WanImageToVideo","inputs":{"positive":["pos",0],"negative":["neg",0],"vae":["vae",0],"width":int(w),"height":int(h),"length":int(frames),"batch_size":1,"start_image":["small",0]}},
       "small":N("ImageScale",image=["img",0],upscale_method="lanczos",width=int(w),height=int(h),crop="center"),  # the node itself scales bilinear, which makes a large picture jagged
       "shi0":N("ModelSamplingSD3",model=["mhi",0],shift=5.0),
       "k0":N("KSamplerAdvanced",model=["shi0",0],add_noise="enable",noise_seed=seed,steps=8,cfg=2.0,sampler_name="euler",scheduler="simple",positive=["i2v",0],negative=["i2v",1],latent_image=["i2v",2],start_at_step=0,end_at_step=2,return_with_leftover_noise="enable"),
       "khi":{"class_type":"KSamplerAdvanced","inputs":{"model":["shi",0],"add_noise":"disable","noise_seed":seed,"steps":4,"cfg":1.0,"sampler_name":"euler","scheduler":"simple","positive":["i2v",0],"negative":["i2v",1],"latent_image":["k0",0],"start_at_step":1,"end_at_step":2,"return_with_leftover_noise":"enable"}},
       "klo":{"class_type":"KSamplerAdvanced","inputs":{"model":["slo",0],"add_noise":"disable","noise_seed":seed,"steps":4,"cfg":1.0,"sampler_name":"euler","scheduler":"simple","positive":["i2v",0],"negative":["i2v",1],"latent_image":["khi",0],"start_at_step":2,"end_at_step":4,"return_with_leftover_noise":"disable"}},
       "dec":{"class_type":"VAEDecode","inputs":{"samples":["klo",0],"vae":["vae",0]}}}
    if end: g["last"]=N("LoadImage",image=end); g["i2v"]["class_type"]="WanFirstLastFrameToVideo"; g["i2v"]["inputs"]["end_image"]=["lasts",0]; g["lasts"]=N("ImageScale",image=["last",0],upscale_method="lanczos",width=int(w),height=int(h),crop="center")
    if own: g["mhi"]["inputs"]["unet_name"],g["mlo"]["inputs"]["unet_name"]=(own[k].replace("/",os.sep) for k in ("high","low"))
    if own and own["fast"]:
        for k in ("lhi","llo","shi0","k0"): del g[k]
        g["shi"]["inputs"]["model"],g["slo"]["inputs"]["model"]=["mhi",0],["mlo",0]; g["khi"]["inputs"]|={"add_noise":"enable","latent_image":["i2v",2],"start_at_step":0}
    return filmed(g,["dec",0],fps)

def filmed(g, images, fps):
    """Run a graph whose pictures come at base_rate(fps), and bring them to the frame rate -> the clip."""
    up,nth=FPS[fps]; g["cv"]=N("CreateVideo",images=smooth(g,images,up),fps=float(fps*nth)); g["save"]=N("SaveVideo",video=["cv",0],filename_prefix="film_clip",format="auto",codec="auto")
    clip=comfy_run(g, timeout=1800)
    if nth>1:  # every nth frame of the finer steps; ComfyUI itself cannot leave frames out
        out=clip.with_name(clip.stem+"_n.mp4"); ff("-i",clip,"-vf",f"framestep={nth}",*finish.encode(False,15),out); clip=out
    return clip

def last_frame_to_input(mp4, tag, frame=None):
    """Extract the exact last frame of mp4 (or the one with this number) as a png in ComfyUI input (for chaining continuity)."""
    name=f"film_{tag}_{uuid.uuid4().hex[:6]}.png"; dst=COMFY_IN/name
    if frame is not None: ff("-i",mp4,"-vf",f"select='eq(n,{frame})'","-frames:v","1",dst); return name
    try: ff("-sseof","-1","-i",mp4,"-update","1",dst)
    except RuntimeError: pass
    if not dst.exists(): ff("-i",mp4,"-update","1",dst)
    return name

BLEND = 0.6  # seconds a transition takes when nothing else is chosen
def tint(gain):
    """The filter that multiplies red, green and blue, and then sets contrast and black when gain has them (see grade.gains). setpts: the change to RGB loses how long the last frame lasts, and a later fps would drop that frame."""
    return "format=gbrp10le,colorchannelmixer=rr={:.4f}:gg={:.4f}:bb={:.4f}".format(*gain)+(",lutrgb="+":".join(f"{c}='clip(val*{gain[3]:.4f}+{gain[4]:.4f}*maxval,0,maxval)'" for c in "rgb") if len(gain)>3 else "")+",format=yuv420p,setpts=N/FR/TB"
def nearer(clip, by): w,h=ff_size(clip); W,H=(round(x*(1+by/100)/2)*2 for x in (w,h)); return f",scale={W}:{H}:flags=lanczos,crop={w}:{h}:{(W-w)//2}:{round((H-h)*.4)},setsar=1"
GROUP = 6  # clips one ffmpeg joins: it decodes ahead in all of them at once. 12 in 4K took over 5 GB, and 7 GB with 16 threads for each, as many as a large processor would start
def concat_clips(clips, out, fps=32, enter=(), fade=False, hold=0, cuts=(), gains=(), long=(), look="none", last=False, closer=(), late=0):
    """Concat clips; drop the first (shared/duplicate) frame of every clip after the first. enter: per clip the xfade transition it
    comes in with, or "", and long: the seconds it takes. Meanwhile the clip before it goes on with what was cut off its end, and then holds its last
    frame: so a transition never changes how long the film is, and the sound stays in step. fade: from and to black, or (from, to). hold: seconds the
    last picture stays (the end card is drawn on it, and then fades instead). cuts: per clip the seconds to leave out at its start and end.
    gains: per clip what its red, green and blue are multiplied with. look: one of finish.LOOKS, over all of it. last: nothing is encoded after this.
    closer: per clip by how many per cent it is seen larger, a little above the middle, where faces are.
    More than GROUP clips are joined in parts, which are then put together as they are, without encoding them again. late: for such a part, by how many seconds the film before it is too long, so that the next transition is in step again."""
    fade=fade if isinstance(fade,tuple) else (fade,fade); closer=closer or [0]*len(clips); cuts=cuts or [(0,0)]*len(clips); gains=gains or [(1,1,1)]*len(clips)
    if len(clips)==1 and not any(fade) and not hold and not any(cuts[0]) and set(gains[0])=={1} and not closer[0] and not finish.graph(look,2,2): shutil.copy(clips[0],out); return out
    cmd=[]; parts=[]; groups=[]; same=f"fps={fps},settb=1/{fps},format=yuv420p"  # groups: clips joined by cuts, [transition, labels, seconds, how long the transition takes]
    durs=[ff_dur(c) for c in clips]; secs=[d-a-b-(1/fps if i else 0) for i,(d,(a,b)) in enumerate(zip(durs,cuts))]
    mix=[min(long[i] if long else BLEND,max(0.1,sec-0.1)) if i and i<len(enter) and enter[i] else 0 for i,sec in enumerate(secs)]+[0]
    if (n:=len(clips))>GROUP:
        count=-(-(n-1)//(GROUP-1)); made=[]; a=0; enter=[*enter,*[""]*n]; cuts=list(cuts); names=out.with_name(out.stem+"_parts.txt")
        try:
            for k in range(1,count+1):
                b=1+(n-1)*k//count; i=b-1; some=cuts[a:b]; off=sum(map(ff_dur,made))-(sum(secs[:a])+at-start if made else 0)
                if k<count:  # the last clip of a part goes on in the next one, from a picture in the middle of what no transition covers
                    start=cuts[i][0]+1/fps; at=(round((durs[i]-cuts[i][1])*fps)-max(1,int((secs[i]-mix[i])*fps/2)))/fps; some[-1]=(some[-1][0],durs[i]-at); cuts[i]=(at,cuts[i][1])
                made.append(out.with_name(f"{out.stem}_part{k}.mp4"))
                concat_clips(clips[a:b],made[-1],fps,enter[a:b],(fade[0] and k==1,fade[1] and k==count),hold if k==count else 0,some,gains[a:b],long[a:b],look,last,closer[a:b],off); a=i
            names.write_text("".join(f"file '{p.name}'\n" for p in made),encoding="utf-8"); ff("-f","concat","-safe","0","-i",names,"-c","copy",out)
        finally:
            for p in (*made,names): rid(p)
        return out
    for i,(c,d,(a,b),gain) in enumerate(zip(clips,durs,cuts,gains)):
        first=bool(i)+round(a*fps); stop=f":end_frame={round((d-b+min(b,mix[i+1]))*fps)}" if b else ""
        cmd+=["-threads",2,"-i",c]; parts.append(f"[{i}:v]{f'fps={fps},trim=start_frame={first}{stop},' if first or stop else ''}setpts=PTS-STARTPTS,{same}"
            +(nearer(c,closer[i]) if closer[i] else "")+(","+tint(gain) if set(gain)!={1} else "")+f"[v{i}]")
        if mix[i] or not i: groups.append([enter[i] if i else "","",0.0,mix[i]])
        groups[-1][1]+=f"[v{i}]"; groups[-1][2]+=secs[i]
    now=""; end=-late
    for n,(blend,labels,sec,took) in enumerate(groups):
        parts.append(labels+f"concat=n={labels.count('[')}:v=1,{same}"+(f",tpad=stop_mode=clone:stop_duration={groups[n+1][3]+0.2:.3f}" if n+1<len(groups) else "")+f"[g{n}]")
        if n: parts.append(f"{now}[g{n}]xfade=transition={blend}:duration={took:.3f}:offset={max(0,end):.3f}[x{n}]")
        now=f"[{'x' if n else 'g'}{n}]"; end+=sec
    if graded:=finish.graph(look,*ff_size(clips[0]),now,"[look]"): parts.append(graded+f";[look]{same}[seen]"); now="[seen]"  # same: setpts forgets the frame rate in some ffmpegs, and tpad then adds nothing
    parts.append(now+",".join([f"tpad=stop_mode=clone:stop_duration={hold}"]*bool(hold)+["fade=t=in:d=0.8"]*bool(fade[0])+[f"fade=t=out:st={max(0,end-1):.3f}:d=1"]*bool(fade[1] and not hold) or ["null"])+"[o]")
    ff(*cmd,"-filter_complex",";".join(parts),"-map","[o]",*finish.encode(last),"-r",fps,out)
    return out

def chunk_frames(total):
    """Split the requested frame count into safe chunks (each 4k+1, <=MAX_CLIP_FRAMES, evenly).
    Chunks share one frame, and lengths round up: a clip shorter than asked for cuts its narration off."""
    steps=max(17,int(total))-1; n=-(-steps//(MAX_CLIP_FRAMES-1))
    return [-(-steps//(4*n))*4+1]*n  # Wan temporal stride 4 -> 4k+1

def upscale_video(src, out, short):
    """Enlarge until the short side has that many lines: 1080p is 1920x1080, and 1080x1920 upright."""
    ff("-i",src,"-vf",f"scale=w='if(gt(iw,ih),-2,{int(short)})':h='if(gt(iw,ih),{int(short)},-2)':flags=lanczos",*finish.encode(was=17),"-c:a","copy",out)

LARGE = 1080  # lines on the short side that detail() draws. shortcut: 4K is that, enlarged; drawing 4K itself takes about 5 s a frame here, one frame at a time
DETAIL_RATE = 0.65  # seconds per megapixel-frame, measured on an RTX 5070 Ti
PIECE = 100   # million pixels drawn in one go, 49 frames of 1080p: all of them are in memory at once, 27 GB with everything else
LAP = 4       # frames a piece sees of the one before; they are left out, so that it starts in step
def larger(w, h, lines=LARGE): k=lines/min(w,h); return round(w*k/2)*2, round(h*k/2)*2
def pieces(n, size):
    """Cut n frames into pieces of at most size (4k+1 is what the model takes) that share LAP frames: [(start, end)]."""
    count=max(1,math.ceil((n-LAP)/(size-LAP))); step=min(size-LAP, math.ceil(((n-LAP)/count+3)/4)*4-3)
    return [(i*step, min(n,i*step+step+LAP)) for i in range(count)]
def detail(src, out, fps, status=lambda s:None):
    """Draw a silent clip again, larger, with the detail a larger picture has: skin, hair, cloth (SeedVR2)."""
    only("detail"); w,h=larger(*ff_size(src)); cut=pieces(frames(src,fps),int(PIECE*1e6/w/h)//4*4+1); parts=[]
    for i,(a,b) in enumerate(cut,1):
        status(f"part {i} of {len(cut)}" if len(cut)>1 else ""); name=f"film_large_{uuid.uuid4().hex[:6]}.mp4"
        ff("-i",src,"-an","-vf",f"fps={fps},trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS","-r",fps,"-c:v","libx264","-pix_fmt","yuv420p","-crf","8",COMFY_IN/name)
        parts.append(comfy_run({"v":N("LoadVideo",file=name),"c":N("GetVideoComponents",video=["v",0]),
            "big":N("ImageScale",image=["c",0],upscale_method="lanczos",width=w,height=h,crop="disabled"),"pre":N("SeedVR2Preprocess",resized_images=["big",0]),
            "vae":N("VAELoader",vae_name="seedvr2_ema_vae_fp16.safetensors"),"m":N("UNETLoader",unet_name="seedvr2_3b_old_int8_convrot.safetensors",weight_dtype="default"),
            "enc":N("VAEEncode",pixels=["pre",0],vae=["vae",0]),"few":N("SeedVR2TemporalChunk",latent=["enc",0],temporal_overlap=1,chunking_mode="auto"),  # as many frames at once as the card holds
            "con":N("SeedVR2Conditioning",model=["m",0],vae_conditioning=["few",0]),
            "k":N("KSampler",model=["m",0],seed=7,steps=1,cfg=1,sampler_name="euler",scheduler="simple",denoise=1,positive=["con",0],negative=["con",1],latent_image=["few",0]),
            "all":N("SeedVR2TemporalMerge",latents=["k",0],temporal_overlap=["few",1]),"dec":N("VAEDecode",samples=["all",0],vae=["vae",0]),
            "post":N("SeedVR2PostProcessing",images=["dec",0],original_resized_images=["big",0],color_correction_method="lab"),
            "cv":N("CreateVideo",images=["post",0],fps=float(fps)),"save":N("SaveVideo",video=["cv",0],filename_prefix="film_clip",format="auto",codec="auto")},1800))
    ff(*(x for p in parts for x in ("-i",p)),"-filter_complex",";".join(f"[{i}:v]trim=start_frame={LAP*bool(i)},setpts=PTS-STARTPTS,fps={fps},settb=1/{fps}[v{i}]" for i in range(len(parts)))+";"
        +"".join(f"[v{i}]" for i in range(len(parts)))+f"concat=n={len(parts)}:v=1[o]","-map","[o]",*finish.encode(False,15),"-r",fps,out)
    return out

CHANGE_AREA = 832*480  # pixels Bernini-R draws; larger clips are enlarged again. shortcut: a card with more than 16 GB could draw more; measure one before raising it
CHANGE_RATE = 8  # seconds per megapixel-frame, measured on an RTX 5070 Ti
def change(src, words, out, fps, refs=(), status=lambda s:None):
    """Draw a silent clip again as the words (in English) say, with its own movement, size and length (Bernini-R). refs: pictures the words call image 1, image 2, ..."""
    only("change"); w,h=ff_size(src); k=min(1,(CHANGE_AREA/w/h)**.5); W,H=(round(x*k/16)*16 for x in (w,h)); up,nth=FPS[fps]; rate=base_rate(fps)
    n=frames(src,fps); lens=chunk_frames(math.ceil((n-1)*nth/up)+1); parts=[]; refs=[to_input(r,"ref") for r in refs]
    for i,f in enumerate(lens):
        status(f"part {i+1} of {len(lens)}" if len(lens)>1 else ""); a=i*(f-1); name=f"film_change_{uuid.uuid4().hex[:6]}.mp4"; seen=[*refs]; said=words.rstrip(" .")+"."
        if parts:  # without this the light jumps between the parts. A seed of its own for each part: with the same one the colours grew stronger from part to part
            seen.append(last_frame_to_input(parts[-1],f"change{i}")); said+=f" The look, the light and the colours are the same as in image {len(seen)}."
        ff("-i",src,"-an","-vf",f"{fill(W,H)},fps={rate},tpad=stop_mode=clone:stop_duration={sum(lens)/rate:.3f},trim=start_frame={a}:end_frame={a+f},setpts=PTS-STARTPTS","-r",rate,"-c:v","libx264","-pix_fmt","yuv420p","-crf","10",COMFY_IN/name)
        said+=" Keep the movement, the poses, the framing and the camera movement unchanged, and everything else that is not mentioned."
        said="You are a helpful assistant specialized in video editing"+(" with reference." if seen else ".")+re.sub(r"\bimage (\d)\b",lambda m:f"image{int(m[1])-1}",said,flags=re.I)  # the model counts from 0
        g={"v":N("LoadVideo",file=name),"c":N("GetVideoComponents",video=["v",0]),"clip":N("CLIPLoader",clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors",type="wan",device="default"),"vae":N("VAELoader",vae_name="wan_2.1_vae.safetensors"),
           "p":N("CLIPTextEncode",clip=["clip",0],text=said),"q":N("CLIPTextEncode",clip=["clip",0],text=NEG_WAN),"k":N("KSamplerSelect",sampler_name="res_multistep")}
        g|={f"r{x}":N("LoadImage",image=r) for x,r in enumerate(seen)}
        g["b"]=N("BerniniConditioning",positive=["p",0],negative=["q",0],vae=["vae",0],width=W,height=H,length=f,batch_size=1,source_video=["c",0],ref_max_size=848,**{f"reference_images.reference_image_{x}":[f"r{x}",0] for x in range(len(seen))})
        for x,strength in (("high",3.0),("low",1.5)):
            g["u"+x]=N("UNETLoader",unet_name=f"wan2.2_bernini_r_{x}_noise_int8_convrot.safetensors",weight_dtype="default")
            g["m"+x]=N("LoraLoaderModelOnly",model=["u"+x,0],lora_name="Wan21_T2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors",strength_model=strength)
        g|={"s":N("BasicScheduler",model=["ulow",0],scheduler="simple",steps=6,denoise=1),"two":N("SplitSigmas",sigmas=["s",0],step=3)}
        draw=lambda x,sigmas,latent: N("SamplerCustom",model=["m"+x,0],add_noise=x=="high",noise_seed=random.randint(1,2**31),cfg=1,positive=["b",0],negative=["b",1],sampler=["k",0],sigmas=["two",sigmas],latent_image=latent)
        g|={"hi":draw("high",0,["b",2]),"lo":draw("low",1,["hi",0]),"d":N("VAEDecode",samples=["lo",0],vae=["vae",0])}
        part=filmed(g,["d",0],fps)
        if parts: even=part.with_name(part.stem+"_e.mp4"); ff("-i",part,"-vf",grade.like(part,COMFY_IN/seen[-1]),"-c:v","libx264","-pix_fmt","yuv420p","-crf","14",even); part=even
        parts.append(part)
    joined=out.with_name(out.stem+"_j.mp4"); concat_clips(parts,joined,fps); ff("-i",joined,"-vf",fill(w,h),"-frames:v",n,*finish.encode(False,16),out); rid(joined)
    return out

FOLLOW_AREA, FOLLOW_PIECE, FOLLOW_LAP = 832*480, 81, 5  # pixels SCAIL-2 draws; frames of one piece and how many of them the next one starts from, as it was trained
def follow(start, lead, words, sec, w, h, out, fps):
    """The people in the picture (in ComfyUI input) move like the people in the video lead, from left to right (SCAIL-2). words: what is seen, in English. Lasts at least sec; when lead is shorter, they stay as they are at its end."""
    only("follow"); k=min(1,(FOLLOW_AREA/w/h)**.5); W,H=(max(256,round(x*k/32)*32) for x in (w,h)); rate=base_rate(fps); name=f"film_lead_{uuid.uuid4().hex[:6]}.mp4"
    n=max(5,math.ceil((sec*rate-1)/4)*4+1)  # the model counts in fours
    ff("-i",lead,"-an","-vf",f"{fill(W,H)},fps={rate},tpad=stop_mode=clone:stop_duration={sec+1:.3f}","-frames:v",str(n),"-c:v","libx264","-pix_fmt","yuv420p","-crf","12",COMFY_IN/name); seed=random.randint(1,2**31)
    g={"v":N("LoadVideo",file=name),"c":N("GetVideoComponents",video=["v",0]),"im":N("LoadImage",image=start),"ref":N("ImageScale",image=["im",0],upscale_method="lanczos",width=W,height=H,crop="center"),
       "sam":N("CheckpointLoaderSimple",ckpt_name="sam3.1_multiplex_fp16.safetensors"),"who":N("CLIPTextEncode",clip=["sam",1],text="person"),
       "tv":N("SAM3_VideoTrack",images=["c",0],model=["sam",0],conditioning=["who",0],detection_threshold=0.5,max_objects=4,detect_interval=1),
       "tr":N("SAM3_VideoTrack",images=["ref",0],model=["sam",0],conditioning=["who",0],detection_threshold=0.5,max_objects=4,detect_interval=1),
       "mk":N("SCAIL2ColoredMask",driving_track_data=["tv",0],ref_track_data=["tr",0],object_indices="",sort_by="left_to_right",replacement_mode=False),
       "clip":N("CLIPLoader",clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors",type="wan",device="default"),"vae":N("VAELoader",vae_name="wan_2.1_vae.safetensors"),
       "p":N("CLIPTextEncode",clip=["clip",0],text=words),"q":N("CLIPTextEncode",clip=["clip",0],text=""),
       "eye":N("CLIPVisionLoader",clip_name="clip_vision_h.safetensors"),"see":N("CLIPVisionEncode",clip_vision=["eye",0],image=["ref",0],crop="none"),
       "u":N("UNETLoader",unet_name="wan2.1_14B_SCAIL_2_int8_convrot.safetensors",weight_dtype="default"),"m1":N("LoraLoaderModelOnly",model=["u",0],lora_name="wan2.1_SCAIL_2_DPO_lora_bf16.safetensors",strength_model=1.0),
       "m2":N("LoraLoaderModelOnly",model=["m1",0],lora_name="Wan21_I2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors",strength_model=0.8),"m":N("ModelSamplingSD3",model=["m2",0],shift=5.0),
       "k":N("KSamplerSelect",sampler_name="euler"),"s":N("BasicScheduler",model=["m2",0],scheduler="simple",steps=6,denoise=1)}
    done=0; whole=None
    while done<n:
        i=str(done); f=min(FOLLOW_PIECE,n-done+(FOLLOW_LAP if done else 0)); more={"previous_frames":whole} if done else {}
        g["w"+i]=N("WanSCAILToVideo",positive=["p",0],negative=["q",0],vae=["vae",0],width=W,height=H,length=f,batch_size=1,pose_video=["c",0],pose_video_mask=["mk",0],replacement_mode=False,pose_strength=1.0,pose_start=0.0,pose_end=1.0,
                    reference_image=["ref",0],reference_image_mask=["mk",1],clip_vision_output=["see",0],video_frame_offset=done,previous_frame_count=FOLLOW_LAP,**more)
        g["d"+i]=N("SamplerCustom",model=["m",0],add_noise=True,noise_seed=seed,cfg=1,positive=["w"+i,0],negative=["w"+i,1],sampler=["k",0],sigmas=["s",0],latent_image=["w"+i,2])
        g["o"+i]=N("VAEDecode",samples=["d"+i,1],vae=["vae",0]); new=["o"+i,0]
        if done:  # the colours of a later piece drift
            g|={"n"+i:N("ImageFromBatch",image=new,batch_index=FOLLOW_LAP,length=4096),"l"+i:N("ImageFromBatch",image=whole,batch_index=-1,length=1),
                "x"+i:N("ColorTransfer",image_target=["n"+i,0],image_ref=["l"+i,0],method="reinhard_lab",source_stats="per_frame",strength=1.0),"b"+i:N("ImageBatch",image1=whole,image2=["x"+i,0])}; new=["b"+i,0]
        whole=new; done+=f-(FOLLOW_LAP if done else 0)
    ff("-i",filmed(g,whole,fps),"-an","-vf",fill(w,h),*finish.encode(False,16),out)
    return out

def frame_at(mp4, t, out_png):
    """Extract the frame at t seconds from mp4 as an image (for QC / thumbnails)."""
    at=("-ss",f"{max(0,t):.2f}"); out=("-vf",even(mp4)+(sdr(mp4) or "null"),"-frames:v","1",out_png); Path(out_png).unlink(missing_ok=True)
    ff(*at,"-i",mp4,*out)
    if not Path(out_png).exists(): ff("-i",mp4,*at,*out)  # a .ts or .mts with few whole pictures: ffmpeg jumps behind the last of them and finds nothing. Slower: from the start
    return out_png

def render_one_scene(prompt, frames, start, w, h, name, status=lambda s:None, fps=32, end=None, before=None, model="auto", tail=motion.TAIL):
    """Animate from the start image (a file in ComfyUI input, like end, the picture to arrive at) for any length: chunked, each
    chunk continues from the previous one's last frame. before: the words for all chunks but the last, so that what happens in the end happens once. tail: what is added to them. frames: at base_rate(fps). Returns the clip OUTDIR/name.mp4."""
    if model.startswith("flow:"): import rig; return rig.clip(prompt+tail,(frames-1)/base_rate(fps),start,w,h,name,status,fps,end,before and before+tail,model)
    lens=chunk_frames(frames); chunks=[]
    for ci,f in enumerate(lens):
        status(f"part {ci+1} of {len(lens)}" if len(lens)>1 else "")
        if ci: start=last_frame_to_input(chunks[-1], f"{name}c{ci}")
        loc=OUTDIR/f"{name}_c{ci}.mp4"
        last=ci==len(lens)-1
        shutil.copy(comfy_i2v(start, (prompt if last else before or prompt)+tail, f, w, h, fps, end if last else None, model), loc); chunks.append(loc)
    clip=OUTDIR/f"{name}.mp4"; concat_clips(chunks, clip, fps)
    for c in chunks: rid(c)
    return clip

def frames_in(clip): return int(re.findall(r"frame=\s*(\d+)",ff("-i",clip,"-map","0:v","-f","null","-"))[-1])

def handheld(clip, after=False, before=False):
    """Sway like a camera held by hand, in place: a view 5% smaller than the picture that wanders on slow sines which do not repeat.
    after, before: the shot comes from or goes on in another clip, so the first or last picture stays as it is and the sway grows out of it or dies away."""
    n=frames_in(clip); fps=n/ff_dur(clip); t=f"((on-1)/{fps})"; out=clip.with_name(clip.stem+"_h.mp4")  # on: the number of the frame, from 1
    k="*".join(["1",*[f"min(1,(on-1)/{fps*.6})"]*after,*[f"min(1,({n}-on)/{fps*.6})"]*before]); m=f"(0.05*{k})"
    l=f"(W*{m}*(0.5+0.28*sin(2.1*{t})+0.14*sin(5.3*{t}+1)+0.05*sin(13*{t})))"; o=f"(H*{m}*(0.5+0.26*sin(2.9*{t})+0.16*sin(6.1*{t}+2)+0.05*sin(15*{t})))"; r,b=f"{l}+W*(1-{m})",f"{o}+H*(1-{m})"
    ff("-i",clip,"-vf",f"perspective=x0='{l}':y0='{o}':x1='{r}':y1='{o}':x2='{l}':y2='{b}':x3='{r}':y3='{b}':interpolation=cubic:eval=frame",
       *finish.encode(False,15),"-c:a","copy",out)
    swap(out,clip); return clip

def glide(clip, move):
    """The camera moves of TALK_MOVES, in place, on a clip that was filmed standing still."""
    if move not in TALK_MOVES: return clip
    n=float(frames_in(clip)); out=clip.with_name(clip.stem+"_g.mp4")
    ff("-i",clip,"-vf",moving(move,n),*finish.encode(False,15),"-c:a","copy",out)
    swap(out,clip); return clip

def moving(move, n):
    """The filter for a camera move over n frames. perspective, unlike crop, does not jump from pixel to pixel."""
    p=f"clip((on-{n*.15})/{n*.08},0,1)" if move=="crash zoom" else f"min(1,on/{n})"
    z,x,y=(f"({a}+({b-a})*{p})" for a,b in zip(*TALK_MOVES[move])); l,t=f"(W-W/{z})*{x}",f"(H-H/{z})*{y}"; r,b=f"{l}+W/{z}",f"{t}+H/{z}"
    return f"perspective=x0='{l}':y0='{t}':x1='{r}':y1='{t}':x2='{l}':y2='{b}':x3='{r}':y3='{b}':interpolation=cubic:eval=frame"

def photo(src, out, w, h, sec, fps, move="", whole=False):
    """A picture as a clip of sec seconds and one frame (join leaves the first one out): still, or with a move of TALK_MOVES. The move is made on a larger picture, so that its closest point is still sharp."""
    n=round(sec*fps)+1; path=TALK_MOVES.get(move); k=max(z for z,_,_ in path) if path else 1
    ff("-i",src,"-vf",f"{framed(*(round(x*k/2)*2 for x in (w,h)),whole)},format=yuv420p,loop=loop=-1:size=1,setpts=N/{fps}/TB"+(f",{moving(move,n)},scale={w}:{h},setsar=1" if path else ""),
       "-r",fps,"-frames:v",n,*finish.encode(False,16),out)
    return handheld(out) if move=="handheld" else out

def build_track(items, total_dur, out):
    """items: [(wav|None, scene_seconds[, seconds of the wav to skip[, how loud (1: as it is)[, fade in and out; ((seconds, curve), (seconds, curve)): in and out like this]]])] for all scenes in order; negative seconds go back. Place each scene's audio (narration or SFX) at its scene offset; fit to total_dur. None if no audio."""
    cmd=[]; fc=[]; labels=[]; off=0.0; k=0
    for wav,dur,*more in items:
        if wav:
            cmd+=["-i",str(wav)]; ms=f"{off*1000:.3f}"; at,loud,fade=(*more,*(0,1,False)[len(more):])
            how=f",volume={loud}" if loud!=1 else ""
            if fade: (a,come),(b,go)=fade if isinstance(fade,tuple) else ((min(1,dur/2),"tri"),)*2; how+=f",afade=t=in:d={a:.3f}:curve={come},afade=t=out:st={dur-b:.6f}:d={b:.3f}:curve={go}"
            # trim to the scene length (no bleed into the next), then delay to the scene start
            fc.append(f"[{k}:a]atrim={at:.6f}:{at+dur:.6f},asetpts=PTS-STARTPTS{how},adelay={ms}|{ms}[a{k}]"); labels.append(f"[a{k}]"); k+=1
        off+=float(dur)
    if k==0: return None
    # a silent base of the full length sets the duration. Not apad+atrim: that makes ffmpeg 7 hang now and then (5 of 60 runs)
    fc.append(f"anullsrc=r=48000:cl=stereo:d={total_dur:.3f}[base];[base]"+"".join(labels)+f"amix=inputs={k+1}:duration=first:normalize=0[a]")
    cmd+=["-filter_complex",";".join(fc),"-map","[a]","-c:a","pcm_s16le",out]
    ff(*cmd)
    return out

def master_mix(video, voice, music, sfx, out, volume=(1,1,1), mixed=False):
    """Film audio master: loudnorm narration, duck music under it, then bring the whole mix to -14 LUFS, the level of
    streaming sites, with peaks under -1.5 dB. volume: of voice, music and effects; 1 is Slate's own balance. Copies video if no audio.
    The voice keeps its own loud and soft. mixed: sounds of the user's own speak in it too, and those are as loud as they are: then it is evened out."""
    vdur=ff_dur(video); cmd=["-i",video]; idx={}; n=1
    for key,path in (("voice",voice),("music",music),("sfx",sfx)):
        if path: cmd+=["-i",str(path)]; idx[key]=n; n+=1
    if not idx: shutil.copy(video,out); return out
    fc=[]; mix=[]
    if "voice" in idx:
        lufs=0 if mixed else float(re.findall(r"I:\s+(\S+) LUFS",ff("-i",voice,"-af","ebur128","-f","null","-"))[-1])
        level="loudnorm=I=-16:TP=-1.5:LRA=11" if mixed else f"volume={-16-lufs if lufs>-50 else 0:.2f}dB"
        if "music" in idx:
            fc.append(f"[{idx['voice']}:a]{level},asplit=2[v0][vsc];[v0]volume={volume[0]}[vmix]")
        else:
            fc.append(f"[{idx['voice']}:a]{level},volume={volume[0]}[vmix]")
        mix.append("[vmix]")
    if "music" in idx:
        fade=f"afade=t=out:st={max(0,vdur-2):.3f}:d=2"  # end on a fade, not a cut
        if "voice" in idx:
            fc.append(f"[{idx['music']}:a]{fade},volume={0.6*volume[1]:.3f}[m0];[m0][vsc]sidechaincompress=threshold=0.05:ratio=6:attack=20:release=300[m]")
        else:
            fc.append(f"[{idx['music']}:a]{fade},volume={0.85*volume[1]:.3f}[m]")
        mix.append("[m]")
    if "sfx" in idx:
        fc.append(f"[{idx['sfx']}:a]volume={0.7*volume[2]:.3f}[s]"); mix.append("[s]")
    fc.append("".join(mix)+f"amix=inputs={len(mix)}:duration=longest:normalize=0"); gain=0
    if "voice" in idx or "music" in idx:  # effects alone keep their level: a quiet scene stays quiet
        lufs=float(re.findall(r"I:\s+(\S+) LUFS",ff(*cmd,"-filter_complex",";".join(fc)+",ebur128[a]","-map","[a]","-t",f"{vdur:.3f}","-f","null","-"))[-1])
        if lufs>-50: gain=max(-12,min(12,-14-lufs))
    fc[-1]+=f",volume={gain:.2f}dB,alimiter=limit=0.84:level=0,aresample=48000[a]"  # level=0: the limiter would push the peaks back up to 0 dB
    cmd+=["-filter_complex",";".join(fc),"-map","0:v:0","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-t",f"{vdur:.3f}",out]
    ff(*cmd)
    return out
