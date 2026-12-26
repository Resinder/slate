"""Slate Studio — better sound and picture for a video of the user's own. measure() says what is wrong with it, and by how much; apply() makes an improved copy of what was chosen.
The user's file is never changed: the copy is one more take of the clip, and taking the choice back shows the first one again. Everything here runs in ffmpeg and numpy; only the voice in
heavy noise (Mel-Band RoFormer, dub.py) and new detail (SeedVR2, pipeline.detail) need a model."""
import functools, json, math, os, re, subprocess, uuid, wave
import numpy as np
import dub, enhance, film, models
import pipeline as P
from config import FFMPEG, OUTDIR

RATE = 44100
SURE = enhance.SURE          # from here on a finding is chosen before anybody looked at it
SPEECH = -16                 # LUFS of a voice on its own, as podcasts have it; master_mix sets the level of the whole film
SOUND = ("clipping","hum","noise","echo","sharp","uneven","quiet","loud")   # in the order in which they are mended
PICTURE = ("shaky","grainy","cast","dark","flat","detail","upright")
SPOTS, RUN, WIDE = 12, 12, 320   # looks at the picture: places in the clip, pictures in a row at each, how wide they are looked at

def finding(kind, bad, why, sure=None, **settings):
    """The same fields as enhance.find gives, without a place: it is true of the whole clip."""
    bad=float(min(1,max(0,bad))); return {"id":kind,"kind":kind,"part":"sound" if kind in SOUND else "picture","how_bad":round(bad,2),"sure":round(.6+.35*bad if sure is None else sure,2),"why":why,"settings":settings}
def db(x): return 10*np.log10(np.asarray(x)+1e-12)

# ---------------- the sound ----------------
def loudness(f): m=re.findall(r"I:\s+(\S+) LUFS",P.ff("-i",f,"-af","ebur128","-f","null","-")); return float(m[-1]) if m else -70
def hum(a):
    """(50 or 60, how many of its multiples are heard, dB) of the tone that mains current leaves in a recording, or None. It never stops, so it is looked for in the quietest fifth of every tone."""
    n=len(a)//RATE*2-1
    if n<3: return None
    w=np.hanning(RATE); s=np.stack([np.abs(np.fft.rfft(a[k*RATE//2:k*RATE//2+RATE]*w))[:1000]**2 for k in np.linspace(0,n-1,min(n,240)).astype(int)]); s=np.percentile(s,20,axis=0)/(w.sum()/2)**2/2; best=None
    for base in (50,60):
        tones=[k for k in range(1,9) if s[base*k-1:base*k+2].max()>20*np.median(np.r_[s[base*k-14:base*k-4],s[base*k+5:base*k+15]])]; level=float(db(sum(s[base*k-1:base*k+2].sum() for k in tones))) if tones else -99
        if len(tones)>1 and min(tones)<4 and (not best or level>best[2]): best=(base,max(tones),level)
    return best
def listen(f):
    """What is wrong with a sound: [finding]."""
    a=enhance.read(f,RATE); out=[]
    if len(a)<RATE or not a.any(): return out
    talk,breaths,_=enhance.hear(enhance.read(f)); step=RATE//100; n=len(a)//step; x=a[:n*step].reshape(n,step); e=np.convolve((x**2).mean(1),np.ones(5)/5,"same"); at=lambda t: int(t*100)
    said=np.zeros(n,bool); rest=calm(n,talk,breaths)
    for p,q in talk: said[at(p):at(q)]=True
    speech=said.sum()>100; voice=float(db(np.percentile(e[said],70))) if speech else None; floor=float(db(np.percentile(e[rest],30) if rest.sum()>20 else np.percentile(e,4)))
    # the tops of a wave that was cut off are all about as high: many more moments there than a little below
    many=np.histogram(np.abs(a),50,(0,max(.5,float(np.abs(a).max()))))[0]; peak=20+int(many[20:].argmax()) if many[20:].any() else 0; cut=many[max(0,peak-1):peak+2].sum()/len(a); below=many[max(0,peak-7):max(1,peak-2)].mean()+1
    if peak>26 and many[peak]>2.2*below and cut>5e-4: out.append(finding("clipping",.25+cut*8,"The loudest moments were cut off: the microphone was too loud"))
    if tone:=hum(a):
        base,many,level=tone
        floor=max(-90.,float(db(max(0,10**(floor/10)-10**(level/10)))))  # what is left of the room without it
        if level>(voice if speech else -20)-50: out.append(finding("hum",(level-(voice if speech else -20)+55)/35,f"A steady hum at {base} Hz, from the mains",hz=base,many=many))
    if speech:
        gap=voice-floor
        if gap<40:
            heavy=gap<14; out.append(finding("noise",(42-gap)/32,f"The room is only {gap:.0f} dB below the voice" if gap<25 else f"The room is heard between the words, {gap:.0f} dB below the voice",heavy=heavy,sure=.75))
        # how long a word goes on in the room: from where it ends to a hundredth of it
        falls=[]; level=db(e)
        if db(np.percentile(e,3))<voice-27:
            for _,k in enhance.runs(level>voice-8):
                d=np.flatnonzero((level[k:k+300]<voice-23)|(level[k:k+300]>voice-8))
                if len(d) and level[k+d[0]]<voice-23: falls.append(d[0]/100*4)  # 15 dB of the 60; else the next sound came first
        if len(falls)>2 and (long:=float(np.median(falls)))>.6:
            out.append(finding("echo",(long-.4)/1.2,f"The room rings: a word needs {long:.1f} s to fade",sure=.6 if long<.9 else .72,ring=round(long,2)))
            if gap>25: out=[x for x in out if x["kind"]!="noise"]  # that was the echo
        s=np.abs(np.fft.rfft(x*np.hanning(step),axis=1))**2; hz=np.arange(s.shape[1])*100; hiss=db(s[:,(hz>=5000)&(hz<11000)].sum(1)*2/(np.hanning(step)**2).sum()/step); body=db(s[:,(hz>0)&(hz<3000)].sum(1)*2/(np.hanning(step)**2).sum()/step)
        sharp=said&(hiss>body+4)
        if sharp.sum()>12 and (over:=float(np.percentile(hiss[sharp],75))-voice)>-5: out.append(finding("sharp",(over+8)/14,"S and SH are nearly as loud as the voice",over=round(voice-14,1)))
        parts=phrases(talk); loud=[float(db(np.mean(e[at(p):at(q)][said[at(p):at(q)]]))) for p,q in parts]
        if len(loud)>2 and (wide:=float(np.percentile(loud,90)-np.percentile(loud,10)))>7: out.append(finding("uneven",(wide-3)/14,f"Some sentences are {wide:.0f} dB louder than others"))
    i=loudness(f)
    if -60<i<SPEECH-4 and speech: out.append(finding("quiet",(SPEECH-1-i)/18,f"The voice is {SPEECH-i:.0f} dB quieter than it should be"))
    if i>SPEECH+5: out.append(finding("loud",(i-SPEECH)/12,f"It is {i-SPEECH:.0f} dB louder than a voice should be"))
    return out
def calm(n, talk, breaths, per=100):
    """Where nobody speaks or breathes, at so many looks a second."""
    rest=np.ones(n,bool)
    for p,q,after in [*((p,q,.12) for p,q in talk),*((p,q,.06) for p,q,_ in breaths)]: rest[max(0,int((p-.06)*per)):int((q+after)*per)]=False
    return rest
def phrases(talk):
    """Words with less than .35 s between them belong together."""
    out=[]
    for p,q in talk:
        if out and p-out[-1][1]<.35: out[-1][1]=q
        else: out.append([p,q])
    return [x for x in out if x[1]-x[0]>.3]
def stereo(f): return np.frombuffer(subprocess.run([FFMPEG,"-v","error","-i",str(f),"-ac","2","-ar",str(RATE),"-f","f32le","-"],capture_output=True).stdout,np.float32).reshape(-1,2)
def keep(a, out):
    # shortcut: the whole sound is in memory, 21 MB a minute; do it in pieces when somebody brings hours
    r=subprocess.run([FFMPEG,"-y","-v","error","-f","f32le","-ar",str(RATE),"-ac","2","-i","-","-c:a","pcm_f32le",str(out)],input=a.astype(np.float32).tobytes(),capture_output=True)
    if r.returncode: raise RuntimeError("ffmpeg: "+r.stderr.decode("utf-8","replace")[-300:])
    return out
def level(src, out, strength):
    """Every sentence nearly as loud as the middle one; between two sentences the change is slow, so that the room does not jump."""
    talk=phrases(enhance.hear(enhance.read(src))[0]); a=stereo(src)
    if not talk: return src
    loud=[float(db(np.mean(a[int(p*RATE):int(q*RATE)]**2))) for p,q in talk]; mid=np.median(loud); by=[float(np.clip((mid-x)*.85,-12,12))*strength for x in loud]
    k=np.interp(np.arange(len(a))/RATE,[t for p,q in talk for t in (p-.05,q+.05)],[g for g in by for _ in (0,1)]); return keep(a*10**(k/20)[:,None],out)
def sift(src, out, strength, noise=False, ring=0, sharp=None):
    """Turn down, tone by tone and 86 times a second, what is not the voice. noise: the room, as it sounds where nobody speaks. ring: seconds in which the room fades; what was said a
    twentieth of a second ago is still in it, that much weaker (Lebart 2001). sharp: dB over which S and SH are pressed down. The gain follows Ephraim and Malah (1984), so that no chirping is left."""
    a=stereo(src); N=2048; H=N//4; w=np.sqrt(np.hanning(N+1)[:N]); x=np.pad(a,((N,2*N),(0,0))); n=(len(x)-N)//H; y=np.zeros_like(x); least=10**(-(6+18*strength)/20); hz=np.arange(N//2+1)*RATE/N; high=(hz>=5000)&(hz<11000); wide=hz>4200
    talk,breaths,_=enhance.hear(enhance.read(src)); rest=np.flatnonzero(calm(n,talk,breaths,RATE/H)[:max(1,len(a)//H-4)]); room=np.zeros(N//2+1)+1e-12
    if noise:
        look=(rest if len(rest)>12 else np.arange(max(1,len(a)//H-4)))[:4000]; s=np.stack([(np.abs(np.fft.rfft(a[k*H:k*H+N].mean(1)*w))**2) for k in look if k*H+N<=len(a)]); room=s.mean(0) if len(rest)>12 else np.percentile(s,10,axis=0)*2; room=np.convolve(np.pad(room,3,"edge"),np.ones(7)/7,"valid")*1.3+1e-12
    fade=10**(-6*4*H/RATE/ring)*(.4+.6*strength) if ring else 0; past=np.zeros((4,N//2+1)); tail=np.zeros(N//2+1); before=np.zeros(N//2+1); press=1.0
    for k in range(n):
        if k%4000==0: P.check_stop()
        X=np.fft.rfft(x[k*H:k*H+N]*w[:,None],axis=0); s=np.abs(X.mean(1))**2; g=np.ones(N//2+1)
        if noise or ring:
            tail=.6*tail+.4*past[k%4]*fade; past[k%4]=s; bad=(room if noise else 1e-12)+tail; post=s/bad; prior=.96*before/bad+.04*np.maximum(post-1,0); g=np.maximum(least,prior/(1+prior)); before=g*g*s
        if sharp is not None:
            now=min(1.,10**((sharp-float(db(s[high].sum()*2/(w**2).sum()/N)))*(.3+.6*strength)/20)); press=min(now,press+.12); g=g*np.where(wide,press,1)
        y[k*H:k*H+N]+=np.fft.irfft(X*g[:,None],N,axis=0)*w[:,None]/2
    return keep(y[N:N+len(a)],out)
def clean(src, out, found, strength, tell=lambda s:None):
    """Mend the sound: found is {kind: settings}. The same length to the sample, never louder than a film may be."""
    tmp=[]; now=src
    def new(): tmp.append(out.with_name(f"{out.stem}_{len(tmp)}.wav")); return tmp[-1]
    def run(*af, whole=""):
        nonlocal now; dst=new(); P.ff("-i",now,*(["-filter_complex",whole,"-map","[o]"] if whole else ["-af",",".join(af)]),"-ar",RATE,"-ac","2","-c:a","pcm_f32le",dst); now=dst
    try:
        af=[]
        if "clipping" in found: tell("Mending what was cut off"); af+=["volume=-6dB:precision=float","adeclip=window=55:overlap=75:arorder=8:threshold=2","volume=6dB:precision=float"]
        if "hum" in found: h=found["hum"]; af+=[f"bandreject=f={h['hz']*k}:width_type=h:w={3+k*.5}:m={min(1,.4+.6*strength):.2f}" for k in range(1,h["many"]+1)]
        if af: run(*af)
        if "noise" in found:
            tell("Taking the noise out"); n=found["noise"]
            if n["heavy"] and models.has("dub") and dub.engines.comfy_python():  # the voice alone, and as much of the room as is asked for
                a,b=(out.with_name(f"{out.stem}_{x}.raw") for x in "ab"); tmp+=[a,b]; P.ff("-i",now,"-f","f32le","-ar",RATE,"-ac","2",a); dub.separate(a,b,lambda part: tell(f"Taking the voice out of the noise, {min(99,int(part*100))}%")); dst=new(); raw=("-f","f32le","-ar",RATE,"-ac","2","-i")
                P.ff(*raw,a,*raw,b,"-filter_complex",f"[0:a]volume={1-.95*strength:.3f}[x];[1:a]volume={.95*strength:.3f}[y];[x][y]amix=inputs=2:duration=first:normalize=0","-c:a","pcm_f32le",dst); now=dst
                found={k:v for k,v in found.items() if k!="noise"}
        if {"noise","echo","sharp"}&{*found}: tell("Cleaning the sound"); now=sift(now,new(),strength,"noise" in found,found.get("echo",{}).get("ring",0),found.get("sharp",{}).get("over"))
        if "uneven" in found: tell("Evening out the voice"); now=level(now,new(),strength)
        gain=0
        if {"quiet","loud"}&{*found} and (i:=loudness(now))>-60: gain=max(-20,min(40,SPEECH-i))
        with wave.open(str(src),"rb") as w: n=round(w.getnframes()*RATE/w.getframerate())
        P.ff("-i",now,"-af",f"volume={gain:.2f}dB:precision=float,alimiter=limit=0.89:level=0:latency=1,aresample={RATE},apad=whole_len={n},atrim=end_sample={n}","-ar",RATE,"-ac","2",out)
    finally:
        for f in tmp: f.unlink(missing_ok=True)
    return out

# ---------------- the picture ----------------
def pictures(f, at, many, vf):
    """Pictures in a row from second at, as an array (n, height, width, 3)."""
    w,h=map(int,re.search(r"scale=(\d+):(\d+)",vf).groups()); r=subprocess.run([FFMPEG,"-v","error","-nostdin","-ss",f"{at:.3f}","-i",str(f),"-map","0:v:0","-frames:v",str(many),"-vf",vf+",format=rgb24","-fps_mode","passthrough","-f","rawvideo","-"],capture_output=True)
    return np.frombuffer(r.stdout,np.uint8)[:len(r.stdout)//(w*h*3)*w*h*3].reshape(-1,h,w,3)
def moved(a, b):
    """By how many dots, and parts of one, the second grey picture lies beside the first: (across, down)."""
    w=np.outer(np.hanning(a.shape[0]),np.hanning(a.shape[1])); x=np.fft.rfft2((b-b.mean())*w)*np.conj(np.fft.rfft2((a-a.mean())*w)); c=np.fft.irfft2(x/(np.abs(x)+1e-3*np.abs(x).max()),a.shape); y0,x0=np.unravel_index(c.argmax(),c.shape); out=[]
    for k,m,line in ((x0,c.shape[1],c[y0]),(y0,c.shape[0],c[:,x0])):
        l,t,r=line[k-1],line[k],line[(k+1)%m]; d=l-2*t+r; out.append((k-m if k>m//2 else k)+(.5*(l-r)/d if d else 0))
    return out
def grain(y, after=None):
    """How much the dots of a grey picture differ where nothing is drawn, in 1/255 (Immerkaer 1996), in its calmest places. after: the next picture. Cloth and grass stay between the two, grain does not."""
    def rough(n): h,w=(k//24 for k in n.shape); return np.abs(n[:h*24,:w*24]).reshape(h,24,w,24).mean((1,3))*math.sqrt(math.pi/2)
    lone=lambda y: rough(y[:-2,:-2]+y[:-2,2:]+y[2:,:-2]+y[2:,2:]-2*(y[:-2,1:-1]+y[2:,1:-1]+y[1:-1,:-2]+y[1:-1,2:])+4*y[1:-1,1:-1])/6
    b=lone(y) if after is None else np.minimum(lone(y),lone(after-y)/math.sqrt(2)); h,w=b.shape; light=y[1:-1,1:-1][:h*24,:w*24].reshape(h,24,w,24).mean((1,3)); b=b[(light>20)&(light<235)]; return float(np.percentile(b,20)) if len(b)>8 else 0.0
def look(f, frame=None):
    """What is wrong with a picture: [finding]. frame: (width, height) of the film it is in."""
    w,h=P.ff_size(f); sec=P.ff_dur(f); pre=P.even(f)+(P.sdr(f)+"," if P.sdr(f) else ""); W=WIDE if w>=h else round(WIDE*w/h/2)*2; H=round(W*h/w/2)*2; seen=[]; jumps=[]; dots=[]; out=[]
    for k in range(n:=max(1,min(SPOTS,int(sec*2)))):
        P.check_stop(); t=sec*(k+.3)/n; x=pictures(f,t,RUN,pre+f"scale={W}:{H}:flags=area")
        if not len(x): continue
        seen.append(x[0]); y=x.astype(np.float32)@np.float32([.299,.587,.114]); m=np.array([moved(p,q) for p,q in zip(y,y[1:]) if np.abs(p-q).mean()>.05])
        if len(m)>4: jumps.append(float(np.sqrt((np.diff(m,2,axis=0)**2).sum(1).mean()/6)))  # a camera that glides has none; a hand has one at every picture. shortcut: only what trembles is seen, not a slow sway
        if k%3==0 and len(z:=pictures(f,t,2,pre+f"scale={w//2*2}:{h//2*2}")): dots.append(grain(*(z.astype(np.float32)@np.float32([.299,.587,.114]))))
    if not seen: return out
    px=np.stack(seen).reshape(-1,3)/255; light=px@[.299,.587,.114]; lo,mid,hi=(float(x) for x in np.percentile(light,[1,50,99]))
    if jumps and (j:=float(np.median(jumps))*100/W)>.12: out.append(finding("shaky",(j-.05)/.6,f"The camera trembles, by {j:.1f}% of the picture from one moment to the next" if steadies() else "The camera trembles. This ffmpeg has no vid.stab, so it cannot be held still here",*([] if steadies() else [.3]),can=steadies()))
    if dots and (g:=float(np.median(dots)))>2.5: out.append(finding("grainy",(g-1)/11,"The picture is grainy, as in little light",grain=round(g,1)))
    # the colour of the light: what is nearly grey should be grey. Coloured things say nothing about it
    top=px.max(1); wash=(top-px.min(1))/(top+1e-6); some=px[(light>.12)&(light<.95)&(wash<np.percentile(wash,50)+1e-6)]
    if len(some)>200:
        m=np.log2(some.mean(0)+.01); m-=m@[.299,.587,.114]; off=float(np.abs(m).max())
        if off>.16: name=("blue" if m[2]>.08 else "green" if m[1]>0 and m[0]<0 else "yellow" if m[1]>-.02 else "red") if m[2]>=m[0] or m[2]<-.08 else "red"; out.append(finding("cast",(off-.05)/.7,f"Everything is a little {name}",sure=.65 if off<.25 else .72 if off<.7 else .55,gain=[round(float(2**-k),4) for k in m]))
    if mid<.27 and hi<.93: out.append(finding("dark",(.36-mid)/.36,"The picture is too dark",sure=.75 if mid>.06 else .6,mid=round(mid,3)))  # nearly black may be meant
    if hi-lo<.72: out.append(finding("flat",(.85-hi+lo)/.6,"Nothing in it is really dark or really bright",lo=round(lo,3),hi=round(hi,3)))
    if {"dark","cast"}<={x["kind"] for x in out}:  # dusk, or a mood that is meant: shown, but chosen only by the user
        for x in out:
            if x["kind"] in ("dark","cast","flat"): x["sure"]=min(x["sure"],.6)
    if min(w,h)<700: out.append(finding("detail",(1000-min(w,h))/800,f"It has only {min(w,h)} lines"+("" if models.has("detail") else ". New detail needs the model SeedVR2"),.5 if models.has("detail") else .3,can=models.has("detail"),minutes=round(P.DETAIL_RATE*30*sec*math.prod(P.larger(w,h))/6e7,1)))
    if frame and frame[1]>frame[0] and w/h>1.3*frame[0]/frame[1]: out.append(finding("upright",.6,"The film is upright and this clip is wide: it can fill the frame, with the faces in it",.6))
    return out
@functools.cache
def steadies(): return "vidstabtransform" in subprocess.run([FFMPEG,"-hide_banner","-filters"],capture_output=True,text=True).stdout
def colours(found, strength):
    """One curve for red, green and blue: the colour of the light goes out, dark and bright are pulled apart, and the middle becomes lighter. In that order, and none of it more than half as much again."""
    gain=[k**strength for k in found.get("cast",{}).get("gain",(1,1,1))]; lo,hi=0,1
    if "flat" in found: f=found["flat"]; lo=max(0,f["lo"]-.02)*strength; hi=1-(1-min(1,f["hi"]+.03))*strength; hi=max(hi,lo+.45)
    mid=found["dark"]["mid"] if "dark" in found else None; g=1
    if mid is not None: m=min(.9,max(.02,(mid-lo)/(hi-lo))); g=1+(max(.5,math.log(.4)/math.log(m))-1)*strength
    return "lutrgb="+":".join(f"{c}='clip(255*pow(clip((val/255*{k:.4f}-{lo:.4f})/{hi-lo:.4f},0,1),{g:.4f}),0,255)'" for c,k in zip("rgb",gain))
def redraw(src, out, found, strength, tell=lambda s:None, fps=30):
    """Mend the picture: a silent video with the same pictures at the same times."""
    first=[x.rstrip(",") for x in (P.even(src),P.sdr(src) or "") if x]; vf=[*first]; trf=out.with_name(out.stem+".trf"); part=out.with_name(out.stem+"_part.mp4")
    try:
        if "shaky" in found:
            tell("Looking at how the camera moves"); vf.append(f"vidstabtransform=input={named(trf)}:smoothing={round(8+22*strength)}:optzoom=1:interpol=bicubic")
            P.ff("-i",src,"-map","0:v:0","-vf",",".join([*first,f"vidstabdetect=result={named(trf)}:shakiness=7:accuracy=12:fileformat=ascii"]),"-f","null","-")  # as text: the ffmpeg for Macs cannot read its own binary file
        if "grainy" in found: vf.append(f"fftdnoiz=sigma={min(20,found['grainy']['grain']*1.7)*(.5+.7*strength):.1f}:block=16:overlap=.6:prev=1:next=1")
        if {"cast","dark","flat"}&{*found}: vf+=["format=rgb24",colours(found,strength)]
        tell("Improving the picture"); P.ff("-i",src,"-map","0:v:0","-an","-vf",",".join([*vf,"scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv","format=yuv420p"]) ,"-fps_mode","passthrough","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-c:v","libx264","-preset","fast","-crf","14","-f","mp4",part)
        if "detail" in found: P.detail(part,out.with_suffix(".mp4"),fps,lambda more: tell("Drawing new detail"+(f", {more}" if more else ""))); os.replace(out.with_suffix(".mp4"),out)
        else: os.replace(part,out)
    finally: trf.unlink(missing_ok=True); part.unlink(missing_ok=True)
    return out
def named(f): return "'"+str(f).replace("\\","/").replace(":","\\:").replace("'","'\\\\\\''")+"'"  # a path inside a filter

# ---------------- in a film ----------------
def first(t):
    """The user's own file and sound behind a take, also behind an improved one."""
    return (t.get("better") or {}).get("of") or {"source":t["source"],"sound":t.get("sound0") or t.get("sound")}
@functools.lru_cache(64)
def _measure(source, sound, frame): return json.dumps((listen(OUTDIR/sound) if sound else [])+look(OUTDIR/source,frame))  # a file never changes under its name
def mine(ctx, sid):
    s=next(s for s in ctx["scenes"] if s["id"]==sid); t=film.take(ctx,s)
    if not t or not t.get("source") or t["source"]==t["clip"]: raise ValueError("Choose a video of your own.")
    return s,t
def measure(ctx, sid):
    """What can be better about a clip, always of the user's own file: {findings, on: what is mended now, strength}."""
    _,t=mine(ctx,sid); o=first(t); b=t.get("better") or {}; return {"findings":json.loads(_measure(o["source"],o["sound"],tuple(film.frame_size(ctx)))),"on":b.get("kinds",[]),"strength":b.get("strength",.7)}
def apply(j, ctx, sid, kinds, strength=.7):
    """Mend these kinds of what measure found, in every piece of the same recording in the film; none: the user's own file is shown again. What is trimmed, the speed and the format stay."""
    def tell(s): P.check_stop(); j["step"]=s
    _,t=mine(ctx,sid); o=first(t); tell("Measuring"); strength=round(min(1,max(.1,float(strength))),2)
    found={x["kind"]:x["settings"] for x in measure(ctx,sid)["findings"] if x["kind"] in kinds and x["settings"].get("can",True)}; name=f"{ctx['fid']}_{uuid.uuid4().hex[:6]}"; better={"of":o,"kinds":[k for k in (*SOUND,*PICTURE) if k in found],"strength":strength}
    pieces=[(s,x) for s in ctx["scenes"] if (x:=film.take(ctx,s)) and x.get("source") and first(x)==o]
    same=next((x for s in ctx["scenes"] for x in s["takes"] if found and x.get("better")==better and (OUTDIR/x["source"]).is_file()),None)
    source,sound=(same["source"],same.get("sound0") or same.get("sound")) if same else (o["source"],o["sound"])
    if not same:
        if o["sound"] and {*SOUND}&{*found}: sound=clean(OUTDIR/o["sound"],OUTDIR/f"{name}_better.wav",found,strength,tell).name
        if {*PICTURE}-{"upright"}&{*found}: source=redraw(OUTDIR/o["source"],OUTDIR/f"{name}_better_source",found,strength,tell,ctx["settings"]["fps"]).name
    aim=None
    if "upright" in found: import export; tell("Looking for faces"); aim=[round(x,3) for x in export.window([(OUTDIR/source,0,P.ff_dur(OUTDIR/source))],*film.frame_size(ctx),OUTDIR)]
    done={}; made=lambda y: [y.get("source"),y.get("better"),y.get("speed",1),y.get("fit",""),y["size"],y.get("fps",32)]
    for s,x in pieces:
        speed=x.get("speed",1); fit="fill" if aim else (x.get("fit","") if not (x.get("better") or {}).get("fit") else x["better"]["fit"][0]); key=(speed,fit); new={**x,"source":source,"fit":fit}
        for k in ("better","aim","said","small"): new.pop(k,None)
        if found: new["better"]={**better,**({"fit":[(x.get("better") or {}).get("fit",[x.get("fit","")])[0]]} if aim else {})}
        if aim: new["aim"]=aim
        at=next((n for n,y in enumerate(s["takes"]) if made(y)==made(new) and y["size"]==film.frame_size(ctx) and (OUTDIR/y["clip"]).is_file()),None)
        if at is not None:  # made before, or the user's own: used again
            if s["takes"][at] is not x: film.renamed(ctx,x["clip"],s["takes"][at]["clip"]); film.trim(s["takes"][at],film.ends(x))
            s["take"]=at; s["stale"]=False; continue
        if key not in done:
            tell("Fitting your video"); fresh={k:v for k,v in new.items() if k!="trim"}
            if sound: fresh["sound0"]=sound; fresh["sound"]=sound if speed==1 else P.paced(OUTDIR/sound,speed,OUTDIR/f"{name}_{len(done)}_sound.wav").name
            film.fit(ctx,fresh,OUTDIR/source); done[key]=fresh
        new.update({k:done[key][k] for k in ("clip","thumb","size","sec","fps","blur",*(("sound","sound0") if sound else ()))}); film.trim(new,film.ends(x))
        s["take"]=len(s["takes"]); s["takes"].append(new); s["stale"]=False
    return {"pieces":len(pieces),"kinds":better["kinds"]}
