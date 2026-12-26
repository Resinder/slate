"""Sounds that last longer than their file. Run: python test_stretch.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import scratch, stretch as X
TMP=scratch.folder(); R=X.RATE

def song(sec, beat, fade=0):
    """Drums with a bar of four, noise under them, and an end that dies away."""
    rng=np.random.default_rng(1); t=np.arange(int(sec*R))/R; y=.03*rng.standard_normal(len(t))
    for i in range(int(sec/beat)):
        k=int(i*beat*R); d=np.arange(int(.2*R))/R; hit=np.sin(2*np.pi*(60 if i%4==0 else 400+90*(i%4))*d)*np.exp(-15*d); y[k:k+len(d)]+=hit[:len(y)-k]
    if fade: y*=np.minimum(1,(sec-t)/fade)
    return np.stack([y,y],1).astype(np.float32)*.5

def test_song():
    """A song goes on in time: whole bars are repeated, and not its quiet end."""
    for beat in (.5,.6,.47):
        x=song(24,beat,4); a,b,f,same=X.seam(x); bars=(b-a)/R/beat/4; assert same and abs(bars-round(bars))<.02 and (b+f)/R<23, (beat,a/R,b/R,bars)

def test_noise():
    """Wind has no beat: it crosses over, without a hole and without a jump."""
    rng=np.random.default_rng(2); x=(.2*rng.standard_normal((3*R,2))).astype(np.float32); f=TMP/"wind.wav"; out=TMP/"long.wav"; X._write(x,f)
    at=X.longer(f,out,10); y=X._read(out); assert abs(len(y)/R-10)<.01 and 1<at<3, (len(y)/R,at)
    level=[float(np.sqrt((p**2).mean())) for p in np.array_split(y,100)]; assert max(level)<1.25*min(level), (min(level),max(level))

def test_short():
    """A click is too short to go on; a sound with silence around it leaves the silence out."""
    f=TMP/"click.wav"; X._write(np.zeros((R//20,2)),f)
    try: X.longer(f,TMP/"x.wav",3); raise AssertionError("a click went on")
    except ValueError: pass
    x=np.zeros((4*R,2),np.float32); x[R:3*R]=.3*np.sin(np.arange(2*R)*.05)[:,None]; a,b,f,_=X.seam(x); assert a>.8*R and b+f<3.3*R, (a/R,b/R)

test_song(); test_noise(); test_short(); print("ok: songs, wind, short sounds")
