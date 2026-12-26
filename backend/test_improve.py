"""Self-check for improve.py: sounds and pictures made here with one known fault each. What is wrong is found, what is fine is left alone, and what was mended is nearer to the clean one. No model. Run: python test_improve.py"""
import subprocess
import test_enhance as T  # first: it gives the films a folder of their own
import numpy as np
import enhance, film, improve as I
P=T.C.P; O=T.C.OUT; R=T.R; RATE=I.RATE

def up(a): n=len(a)*RATE//R; return np.interp(np.arange(n)*R/RATE,np.arange(len(a)),a)
def save(name, a, r=R):
    with T.wave.open(str(O/name),"wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(r); f.writeframes((a.clip(-1,1)*32767).astype("<i2").tobytes())
    return O/name
def kinds(found): return {x["kind"]:x["settings"] for x in found if x["sure"]>=I.SURE}
def rooms(a, seconds, seed=1):
    """The sound in a room that rings for so long."""
    n=int(1.5*R); ir=np.random.default_rng(seed).normal(size=n)*10**(-3*np.arange(n)/R/seconds); ir/=np.sqrt((ir**2).sum()); ir*=.7; ir[0]=1; y=np.fft.irfft(np.fft.rfft(a,2*len(a))*np.fft.rfft(ir,2*len(a)))[:len(a)]; return y/np.abs(y).max()*.6
def test_sound():
    a,_,_,said=T.talk(300,-75,-40,14); a=a/np.abs(a).max()*.6; rng=np.random.default_rng(1); t=np.arange(len(a))/R; clean=up(a); half=np.where(np.arange(len(a))<len(a)//2,1,.2)
    gaps=[(q+.08,p-.05) for (_,q),(p,_) in zip(said,said[1:]) if p-q>.25]
    def loud(x, parts): return float(I.db(np.mean(np.concatenate([x[int(p*RATE):int(q*RATE)] for p,q in parts])**2)))
    def like(x): return float(np.median([np.corrcoef(x[int(p*RATE):int(q*RATE)],clean[int(p*RATE):int(q*RATE)])[0,1] for p,q in said]))
    assert not kinds(I.listen(save("a.wav",a))) and not kinds(I.listen(save("a.wav",rooms(a,.3)))), "nothing is wrong with these"
    hum=.01*np.sin(2*np.pi*50*t)+.006*np.sin(2*np.pi*150*t)+.004*np.sin(2*np.pi*100*t); s=np.zeros(len(clean))
    f=np.fft.rfft(np.random.default_rng(1).normal(size=4000)); hz=np.fft.rfftfreq(4000,1/RATE); f[(hz<5500)|(hz>10000)]=0; hiss=np.fft.irfft(f,4000)*np.hanning(4000)
    for _,q in said[::2]: i=int(q*RATE)-4000; s[i:i+4000]=hiss
    for kind,x,rate in (("noise",a+rng.normal(size=len(a))*.01,R),("hum",a+hum,R),("echo",rooms(a,1.4),R),("quiet",a*.08,R),("clipping",(a*4).clip(-.9,.9),R),("uneven",a*half,R),("sharp",clean*.6+s*.55,RATE)):
        src=save("a.wav",x,rate); found=kinds(I.listen(src)); assert kind in found and not {*found}-{kind,"quiet","loud"}, (kind,found)
        b=enhance.read(src,RATE); c=enhance.read(I.clean(src,O/"b.wav",{kind:found[kind]},.7),RATE); assert abs(len(b)-len(c))<=1 and P.ff_dur(O/"b.wav")==P.ff_dur(src), (kind,len(b),len(c))
        assert like(c)>like(b)-.002, (kind,like(b),like(c))  # also: nothing is late
        if kind=="noise": assert loud(b,gaps)-loud(c,gaps)>12 and abs(loud(b,said)-loud(c,said))<.6
        if kind=="hum": assert loud(b,gaps)-loud(c,gaps)>6
        if kind=="echo": assert loud(b,gaps)-loud(b,said)-loud(c,gaps)+loud(c,said)>5
        if kind=="quiet": assert abs(I.loudness(O/"b.wav")-I.SPEECH)<.6
        if kind=="uneven": n=len(said)//2; far=lambda x: abs(loud(x,said[:n-1])-loud(x,said[n+1:])); assert far(b)>9 and far(c)<far(b)/2, (far(b),far(c))
        if kind=="sharp": assert like(c)>like(b)+.02
    low=enhance.read(save("a.wav",a),RATE)*10**((-54-I.loudness(O/"a.wav"))/20); src=save("a.wav",low,RATE); I.clean(src,O/"b.wav",kinds(I.listen(src)),.7); assert "quiet" not in kinds(I.listen(O/"b.wav")) and abs(I.loudness(O/"b.wav")-I.SPEECH)<1.5, I.loudness(O/"b.wav")  # hardly to be heard
    quiet=np.zeros(R*3); assert I.listen(save("a.wav",quiet))==[] and I.listen(save("a.wav",quiet[:200]))==[]

W,H=640,360
def scene():
    """Soft shapes, as a photo has them, larger than the clip so that a camera can move over it."""
    r=np.random.default_rng(3); h,w=460,800; f=1/(np.hypot(*np.meshgrid(np.fft.rfftfreq(w),np.fft.fftfreq(h)))+.002)**1.8; one=lambda: (lambda z:(z-z.mean())/z.std())(np.fft.irfft2(np.fft.rfft2(r.normal(size=(h,w)))*f,(h,w))); base=one()
    return (.5+.24*np.stack([base+.25*one() for _ in range(3)],-1)).clip(0,1).astype(np.float32)
def filmed(name, im, path=lambda k:(40+k,40), change=lambda x,k:x, n=48, more=()):
    p=subprocess.Popen([I.FFMPEG,"-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r","24","-i","-",*map(str,more),"-c:v","libx264","-crf","12","-preset","ultrafast","-pix_fmt","yuv420p","-f","mp4",str(O/name)],stdin=subprocess.PIPE)
    for k in range(n):
        x,y=path(k); i,j=int(x),int(y); g=x-i; v=y-j; a=im[j:j+H+1,i:i+W+1]; a=a[:,:-1]*(1-g)+a[:,1:]*g; a=a[:-1]*(1-v)+a[1:]*v; p.stdin.write((change(a,k).clip(0,1)*255).astype(np.uint8).tobytes())
    p.stdin.close(); assert not p.wait(); return O/name
import contextlib, re, sys, time
@contextlib.contextmanager
def told(kind):
    """TEMPORARY (T5059): when ffmpeg refuses a repair, its whole message, and which other way of saying it works on this machine."""
    ff=P.ff
    def loud(*args):
        try: return ff(*args)
        except RuntimeError:
            args=[*map(str,args)]; run=lambda a: subprocess.run([I.FFMPEG,"-hide_banner","-nostdin","-y",*a],capture_output=True,text=True,errors="replace")
            print("REFUSED",kind,args,run(args).stderr[-6000:],sep="\n",flush=True); n=args.index("-vf")+1; vf=args[n]
            for name,new,more in (("one thread",vf,["-filter_threads","1"]),("ultrafast",vf,None),("no neighbours",re.sub(":prev=1:next=1","",vf),[]),("next only",re.sub(":prev=1","",vf),[]),("prev only",re.sub(":next=1","",vf),[]),("small overlap",re.sub("overlap=.6","overlap=.5",vf),[]),("block 32",re.sub("block=16","block=32",vf),[]),
                                  ("float dots",re.sub("fftdnoiz","format=gbrpf32le,fftdnoiz",vf),[]),("bilinear",re.sub("bicubic","bilinear",vf),[]),("no zoom",re.sub("optzoom=1","optzoom=0",vf),[]),("gbrp",re.sub("format=rgb24","format=gbrp",vf),[]),("hqdn3d",re.sub("fftdnoiz=[^,]*","hqdn3d=6:4:9:9",vf),[]),("nothing","null",[])):
                a=[*args]; a[n]=new
                if more is None: a[a.index("fast")]="ultrafast"
                t=time.time(); r=run([*(more or []),*a]); print(f"  {name}: {r.returncode}, {time.time()-t:.1f} s, {r.stderr[-160:]!r}" if new!=vf or more!=[] else f"  {name}: does not apply",flush=True)
            raise
    P.ff=loud
    try: yield
    finally: P.ff=ff
def test_picture():
    im=scene(); rng=np.random.default_rng(5); hand=rng.normal(size=(60,2))*2+60; still=lambda x,k: x
    bad=lambda f: {x["kind"]:x["how_bad"] for x in I.look(f) if x["kind"]!="detail"}
    good=filmed("good.mp4",im); assert not bad(good), "nothing is wrong with this one"
    for kind,path,change in (("dark",None,lambda x,k:(x*.75)**2.4),("flat",None,lambda x,k:.35+x*.35),("cast",None,lambda x,k:x*np.float32([.7,.95,1.15])),("grainy",None,lambda x,k:x+np.random.default_rng(k).normal(size=x.shape)*.05),("shaky",lambda k:hand[k],still)):
        f=filmed("c.mp4",im,*([path] if path else [lambda k:(40+k,40)]),change); was=bad(f); assert kind in was, (kind,was)
        if kind=="shaky" and not I.steadies(): continue
        found={x["kind"]:x["settings"] for x in I.look(f) if x["kind"] in was}
        with told(kind): g=I.redraw(f,O/"better",found,.8)
        now=bad(g)
        off=lambda v: np.mean([np.abs(I.pictures(v,t,1,f"scale={W}:{H}").astype(float)-I.pictures(good,t,1,f"scale={W}:{H}")).mean() for t in (.5,1,1.5)])
        assert kind=="shaky" or off(g)<off(f)*.8, (kind,off(f),off(g))  # nearer to the good one, not only smoother
        assert now.get(kind,0)<was[kind]*.6 and P.frames_in(f)==P.frames_in(g) and abs(P.ff_dur(f)-P.ff_dur(g))<.03 and P.ff_size(g)==P.ff_size(f), (kind,was,now)
    dim=lambda x,k: (x*.6)**2.2; dusk=lambda x,k: dim(x,k)*np.float32([.7,.95,1.25]); sure=lambda change: {x["kind"]:x["sure"]>=I.SURE for x in I.look(filmed("c.mp4",im,change=change)) if x["kind"] in ("dark","cast","flat")}
    assert sure(dusk)=={"cast":False,"dark":False,"flat":False} and sure(dim)["dark"], "a mood is not mended unasked, a dark picture is"
    up_=I.look(f,(1080,1920)); assert {"upright","detail"}<={x["kind"] for x in up_} and all(set(x)=={"id","kind","part","how_bad","sure","why","settings"} and 0<=x["how_bad"]<=1 for x in up_)
    assert I.named("C:\\a b\\it's.trf").count(":")==1 and "\\" in I.named("C:\\a.trf")

def test_film():
    """In a film: every piece of the recording changes, with its trim and speed; the user's file does not; and there is a way back."""
    a,_,_,_=T.talk(200,-46,-27,8); a=a/np.abs(a).max()*.5; save("t.wav",a+np.random.default_rng(1).normal(size=len(a))*.01); n=int(len(a)/R*24); own=filmed("own_raw",scene(),lambda k:(40+k%80,40),lambda x,k:.35+x*.35,n,["-i",O/"t.wav"]); I.models.has=lambda x: False
    ctx=film.create("x","edit","",{"fmt":"Custom","cw":128,"ch":224,"music":False},{"title":"x","scenes":[{}]}); film.attach(ctx,"picture",ctx["scenes"][0]["id"],film.prepare(ctx,"picture",own,"own.mp4")); [s]=ctx["scenes"]; j={}
    first=dict(s["takes"][0]); file=(O/first["source"]).read_bytes(); film.recut(j,ctx,s,"speed",2.0); fast=film.twin(s,"abcabc"); film.trim(fast["takes"][fast["take"]],(1,.5)); s["take"]=0; film.trim(s["takes"][0],(1,2)); ctx["scenes"].append(fast)
    got=I.measure(ctx,s["id"]); on=[x["kind"] for x in got["findings"]]; assert {"noise","flat","upright"}<={*on} and got["on"]==[], got
    was=film.signature(ctx); assert I.apply(j,ctx,s["id"],["noise","flat","upright","nothing"],.7)=={"pieces":2,"kinds":["noise","flat","upright"]}; x,y=(film.take(ctx,z) for z in ctx["scenes"])
    assert x["trim"]==[1,2] and y["trim"]==[1,.5] and y["speed"]==2 and x["source"]==y["source"]!=first["source"] and x["clip"]!=y["clip"] and x["sound"]!=first["sound"] and abs(x["sec"]-first["sec"])<.05 and abs(P.ff_dur(O/y["sound"])*2-P.ff_dur(O/first["sound"]))<.1, (x,y)
    assert not x["blur"] and x["aim"]==[.5,.5] and film.signature(ctx)!=was and (O/first["source"]).read_bytes()==file and not list(O.glob("*_part*"))
    # again with less: from the user's own file, not from the copy. The same once more makes nothing new
    I.apply(j,ctx,s["id"],["noise"],.7); x=film.take(ctx,s); assert x["source"]==first["source"] and x["better"]["of"]["source"]==first["source"] and x["sound"]!=first["sound"] and "aim" not in x and x["blur"]==first["blur"] and I.measure(ctx,s["id"])["on"]==["noise"]
    sounds=len(list(O.glob("*_better.wav"))); takes=len(s["takes"]); I.apply(j,ctx,s["id"],["noise"],.7); assert len(list(O.glob("*_better.wav")))==sounds and len(s["takes"])==takes
    film.trim(film.take(ctx,s),(1,1)); I.apply(j,ctx,s["id"],[]); x=film.take(ctx,s); assert len(s["takes"])==takes and x["clip"]==first["clip"] and x["trim"]==[1,1], "back is the user's own take, trimmed as it is now"
    film.trim(x,(1,2)); assert "better" not in x and (x["source"],x["sound"],x.get("fit",""),x["trim"])==(first["source"],first["sound"],first.get("fit",""),[1,2]), x
    # the same over HTTP, with what is refused, and one step back
    import time
    from fastapi import HTTPException
    from web import films as W, jobs
    def end(jid):
        for _ in range(1200):
            if (j:=jobs.JOBS[jid])["status"] not in ("queued","running"): break
            time.sleep(.1)
        assert j["status"]=="done", j; return j
    fid,sid=ctx["fid"],s["id"]; film.save(ctx); assert "noise" in [x["kind"] for x in end(W.film_improve(fid,sid)["job_id"])["result"]["findings"]]
    v=W.film_improve_apply(fid,sid,["noise"],.4); assert v["status"]=="running"; end(fid); assert film.take(c:=film.load(fid),c["scenes"][0])["better"]["kinds"]==["noise"]
    for code,fn,*a in ((404,W.film_improve,fid,"nobody"),(400,W.film_improve_apply,fid,sid,["magic"],.7),(400,W.film_improve_apply,fid,sid,["noise"],float("nan")),(400,W.film_improve_apply,fid,sid,["noise"],7)):
        try: fn(*a); raise SystemExit(f"not refused: {a}")
        except HTTPException as e: assert e.status_code==code, (a,e)
    bare=T.C.made({"sec":2})
    try: I.apply(j,bare,bare["scenes"][0]["id"],["noise"]); raise SystemExit("mended a clip that is not the user's")
    except ValueError: pass

def test_carried():
    """A mended video goes along in a copy of the film and in a .slate file, and works there. A file from a stranger names no other file in it, and gives ffmpeg no words."""
    import copy, filmfile
    a,_,_,_=T.talk(200,-46,-27,8); save("t.wav",a/np.abs(a).max()*.5); own=filmed("own_raw",scene(),change=lambda x,k:.35+x*.35,more=["-i",O/"t.wav","-shortest"]); I.models.has=lambda x: False
    ctx=film.create("x","edit","",{"fmt":"Custom","cw":128,"ch":224,"music":False},{"title":"x","scenes":[{}]}); film.attach(ctx,"picture",ctx["scenes"][0]["id"],film.prepare(ctx,"picture",own,"own.mp4")); [s]=ctx["scenes"]; raw=(O/s["takes"][0]["source"]).read_bytes()
    I.apply({},ctx,s["id"],["flat","upright"],.7); film.save(ctx); t=film.take(ctx,s); assert t["better"]["kinds"]==["flat","upright"] and t["aim"] and t["source"]!=t["better"]["of"]["source"]
    f=O/"x.slate"; f.write_bytes(b"".join(filmfile.pack(ctx)))
    for c in (film.load(filmfile.copy(ctx)),filmfile.unpack(f)):
        [z]=c["scenes"]; x=film.take(c,z); assert c["fid"]!=ctx["fid"] and {k:x["better"][k] for k in ("kinds","strength","fit")}=={k:t["better"][k] for k in ("kinds","strength","fit")} and x["aim"]==t["aim"], x
        assert (O/x["source"]).read_bytes()==(O/t["source"]).read_bytes() and x["source"].startswith(c["fid"]), x
        film.recut({},c,z,"speed",2.0); I.apply({},c,z["id"],[]); assert (O/film.take(c,z)["source"]).read_bytes()==raw, "back shows the user's own file"
    before={x.name for x in O.iterdir()}
    for where,what in ((("better","of","source"),"../../../etc/hostname"),(("better","of","source"),"hostname"),(("better","of","source"),None),(("better","of","sound"),"/etc/hostname"),(("better","of"),"x"),(("better","kinds"),["<b>"]),(("better","strength"),"x"),(("better","fit"),["a,b"]),(("better","more"),"x"),(("better",),"x"),
                       (("aim",),"0,movie=x"),(("aim",),["0,movie=x",.5]),(("aim",),[.5]),(("aim",),[.5,2])):
        evil=copy.deepcopy(ctx); at=film.take(evil,evil["scenes"][0])
        for k in where[:-1]: at=at[k]
        at[where[-1]]=what; f.write_bytes(b"".join(filmfile.pack(evil)))
        try: filmfile.unpack(f)
        except filmfile.Problem: continue
        raise SystemExit(f"not refused: {where} {what}")
    assert {x.name for x in O.iterdir()}==before, "nothing of them is left"

if __name__=="__main__":
    import sys
    for n in sys.argv[1:] or ("sound","picture","film","carried"): globals()["test_"+n]()
    print("ok: improve")
