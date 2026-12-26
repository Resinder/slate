"""Slate Studio — matching the colours of the scenes, so that a cut does not jump. Every take gets one gain for red, green and blue
from its first to its last frame, so nothing flickers; pipeline.concat_clips applies it."""
import subprocess
import numpy as np
from config import FFMPEG
import finish

# Takes within about this far of each other, in stops of the pixel values, are meant to look the same; further apart they are left as they are
NEAR, TINT = 0.6, 0.3   # brightness, colour
MOST = 0.3              # the largest correction of a channel (a factor of 1.23)
GREEN = 0.08            # how much more than red green may rise: skin that turns green is seen at once, a cut that is a little off is not
SPREAD, SHIFT = 1.2, 0.06  # the largest change of the contrast (a factor) and of black (a part of white)

def measure(clip, start, sec):
    """How bright the red, green and blue of a take are, in stops: the mean of the logarithm, which bright spots and dark corners pull less than the mean."""
    r=subprocess.run([FFMPEG,"-v","error","-nostdin","-ss",str(start),"-t",str(sec),"-i",str(clip),"-vf","select='not(mod(n,12))',scale=64:36:flags=area,format=rgb24","-fps_mode","passthrough","-f","rawvideo","-"],capture_output=True)
    if r.returncode or not r.stdout: raise RuntimeError("ffmpeg: "+(r.stderr.decode("utf-8","replace")[-300:] or f"no picture in {clip}"))
    return np.log2(np.frombuffer(r.stdout,np.uint8).reshape(-1,3)/255+0.02).mean(0)  # +0.02: black says nothing about the colour

def levels(clip, start, sec):
    """(black, white) of a take, 0 to 1: what 3 % of its picture is darker than, and what 3 % is brighter than."""
    r=subprocess.run([FFMPEG,"-v","error","-nostdin","-ss",str(start),"-t",str(sec),"-i",str(clip),"-vf","select='not(mod(n,12))',scale=64:36:flags=area,format=gray","-fps_mode","passthrough","-f","rawvideo","-"],capture_output=True)
    if r.returncode or not r.stdout: raise RuntimeError("ffmpeg: "+(r.stderr.decode("utf-8","replace")[-300:] or f"no picture in {clip}"))
    return tuple(float(x) for x in np.percentile(np.frombuffer(r.stdout,np.uint8),(3,97))/255)

def like(clip, still):
    """ffmpeg's filter that gives a clip whose first frame shows the same as this picture its colours: brightness and contrast of red, green and blue."""
    look=[]
    for f in (clip,still):
        r=subprocess.run([FFMPEG,"-v","error","-nostdin","-i",str(f),"-vf","scale=160:90:flags=area,format=rgb24","-frames:v","1","-f","rawvideo","-"],capture_output=True)
        if r.returncode or not r.stdout: raise RuntimeError("ffmpeg: "+(r.stderr.decode("utf-8","replace")[-300:] or f"no picture in {f}"))
        x=np.frombuffer(r.stdout,np.uint8).reshape(-1,3).astype(float); look.append((x.mean(0),x.std(0)))
    (m,s),(want,wide)=look; k=np.clip(wide/np.maximum(s,1),.6,1.6)
    return "lutrgb="+":".join(f"{c}='clip(val*{a:.4f}+{b:.3f},0,255)'" for c,a,b in zip("rgb",k,want-m*k))

def gains(looks, secs, lights, joined, strength, tones=None):
    """(red, green, blue) gain of every take. Each one moves towards the average of the film, in which takes count less the more they
    differ from it, and not at all when both name a light and it is not the same one: a night beside a dawn stays a night.
    joined: takes that go on from the last frame of the one before; they share one gain. tones: the levels() of the takes, to match black and
    contrast as well: then (red, green, blue, contrast, black), the last two the same for all colours, so that they change none."""
    shots=[]
    for i,j in enumerate(joined): shots[-1].append(i) if j and i else shots.append([i])
    long=np.array([sum(secs[i] for i in s) for s in shots]); look=np.array([np.average([looks[i] for i in s],axis=0,weights=[secs[i] for i in s]) for s in shots])
    tone=tones and np.array([np.average([tones[i] for i in s],axis=0,weights=[secs[i] for i in s]) for s in shots]); out=[]
    for n,s in enumerate(shots):
        far=look-look[n]; bright=far.mean(1); tint=np.linalg.norm(far-bright[:,None],axis=1); w=long*np.exp(-(bright/NEAR)**2-(tint/TINT)**2)
        for m,o in enumerate(shots):
            if (a:=lights[s[0]]) and (b:=lights[o[0]]) and a!=b: w[m]=0
        by=(w@far)/w.sum(); by*=min(1,MOST/max(abs(by).max(),1e-9))*strength
        if finish.ON and (green:=by[1]-by[0])>GREEN: by=by.mean()+(by-by.mean())*GREEN/green
        gain=tuple(float(x) for x in 2**by)
        if tones:
            lo,hi=was=tone[n]*2**by.mean(); want=was+((w@tone)/w.sum()-was)*strength; k=float(np.clip((want[1]-want[0])/max(hi-lo,.05),1/SPREAD,SPREAD)); black=float(np.clip(want.mean()-k*was.mean(),-SHIFT,SHIFT))
            if (w>1e-3*w[n]).sum()>1 and max(abs(k-1),abs(black))>.004: gain+=(k,black)
        out+=[gain]*len(s)
    return out
