"""A sound that has to last longer than it is: it goes on from a place that sounds like its end, so that a song keeps its beat and wind keeps blowing. And a sound slower or faster at the same pitch.
Only numpy and ffmpeg: no model, a second of work."""
import subprocess
import numpy as np
import pipeline as P

RATE = 44100
LONGEST = 900      # seconds a sound can be made to last
SPEED = (.8,1.25)  # further away a voice sounds like a machine
HOP = .02

def _read(f): return np.frombuffer(subprocess.run([P.FFMPEG,"-v","error","-i",str(f),"-ac","2","-ar",str(RATE),"-f","f32le","-"],capture_output=True).stdout,np.float32).reshape(-1,2)
def _write(x, out):
    got=subprocess.run([P.FFMPEG,"-v","error","-y","-f","f32le","-ar",str(RATE),"-ac","2","-i","-","-c:a","pcm_s16le",str(out)],input=np.clip(x,-1,1).astype(np.float32).tobytes(),capture_output=True)
    if got.returncode: raise RuntimeError(got.stderr.decode("utf-8","replace")[-300:])

def _alike(a, b):
    """How much two pieces of the same length look like each other, 0 to 1."""
    a,b=a-a.mean(0),b-b.mean(0); return float((a*b).sum()/(np.sqrt((a*a).sum()*(b*b).sum())+1e-9))
def _beats(mono):
    """What a listener follows, for every HOP seconds: how much louder each of five ranges of pitch gets there."""
    hop=int(RATE*HOP); n=max(1,(len(mono)-2*hop)//hop); at=np.arange(n)[:,None]*hop+np.arange(2*hop)[None]
    edges=np.searchsorted(np.fft.rfftfreq(2*hop,1/RATE),(30,200,500,1500,4000,12000)); out=[]
    for part in np.array_split(at,max(1,n//2000)):  # a long song does not fill the memory
        s=np.abs(np.fft.rfft(mono[part]*np.hanning(2*hop),axis=1)); out.append(np.stack([s[:,a:b].mean(1) for a,b in zip(edges,edges[1:])],1))
    level=np.log1p(100*np.concatenate(out)); return np.maximum(0,np.diff(level,axis=0,prepend=level[:1]))
def _loud(mono):
    """(from, to) in samples, without the silence around it and without the end of a song that dies away."""
    n=RATE//10; e=np.array([np.abs(p).max() for p in np.array_split(mono,max(1,len(mono)//n))]); e=np.array([e[max(0,i-4):i+5].max() for i in range(len(e))]); on=np.flatnonzero(e>=np.median(e)*.5)
    return (on[0]*n,min(len(mono),(on[-1]+1)*n)) if len(on) else (0,len(mono))

def seam(x):
    """(a, b, f, same) in samples: after b the sound goes on from a, and the two cross over for f. same: they have the same beat."""
    mono=x.mean(1); lo,hi=_loud(mono); long=hi-lo; best=None
    if long>2*RATE:
        beats=_beats(mono[lo:hi]); n=len(beats); w=int(min(2/HOP,n//4))
        for a in range(0,n//3,max(1,n//24)):
            piece=beats[a:a+w]
            for b in range(a+int(n*.4),n-w): 
                if (s:=_alike(piece,beats[b:b+w])+.15*(b-a)/n)>(best or (0,))[0]: best=(s,a,b)
        if best and _alike(beats[best[1]:best[1]+w],beats[best[2]:best[2]+w])>.6:
            hop=int(RATE*HOP); a,b=lo+best[1]*hop,lo+best[2]*hop; long=min(w*hop,len(mono)-b-hop); piece=mono[a:a+long:4]; near=range(max(a+1,b-hop),b+hop,4)
            b=max(near,key=lambda b:_alike(piece,mono[b:b+long:4])); return a,b,min(int(.05*RATE),len(mono)-b),True
    f=max(1,int(min(RATE,long/4))); return lo,hi-f,f,False

def longer(src, out, sec):
    """The sound, made to last sec seconds. Returns the second at which it goes on for the first time."""
    x=_read(src); want=int(sec*RATE)
    if len(x)<RATE//10: raise ValueError("This sound is too short to go on.")
    a,b,f,same=seam(x); t=np.linspace(0,1,f,dtype=np.float32)[:,None]; go,come=(1-t,t) if same else (np.cos(t*np.pi/2),np.sin(t*np.pi/2))
    turn=np.concatenate([x[b:b+f]*go+x[a:a+f]*come,x[a+f:b]]); parts=[x[:b]]; have=b
    while have<want: parts.append(turn); have+=len(turn)
    _write(np.concatenate(parts)[:want],out); return b/RATE

def fit(sound, upto, speed, new):
    """What changes in a sound of the film so that it plays up to this second of itself, at this speed. new: makes the name of a file. The file it came with stays: every change starts from that one."""
    first=sound.get("base") or {k:sound[k] for k in ("wav","sec")}; was=sound.get("speed",1); speed=round(max(SPEED[0],min(SPEED[1],speed or was)),2); src=P.OUTDIR/first["wav"]; sec=first["sec"]; k=was/speed; more={}; on=sound["from"]+sound["len"]>sec/was+.05  # on: more is heard than the file has
    if k!=1: more["from"]=round(sound["from"]*k,3)
    if speed!=1: src=P.paced(src,speed,new()); sec=P.ff_dur(src)
    if k!=1: upto=more["from"]+sound["len"]*(1 if on else k)
    upto=min(LONGEST,upto); goes=None
    if upto>sec+.02: dst=new(); goes=longer(src,dst,upto); src,sec=dst,P.ff_dur(dst)
    at=more.get("from",sound["from"]); return {**more,"wav":src.name,"sec":sec,"base":first,"speed":speed,"len":round(max(.1,min(upto,sec)-at),3)},goes
