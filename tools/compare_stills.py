"""Pictures at the film's size, as before, beside pictures at the size of stills.py, with the same words and seeds, on your own graphics card.
Run it while Slate Studio does nothing: python -X utf8 tools/compare_stills.py [folder, else stills_compared] [megapixels, else what stills.py says] [seed, else 7]
It draws with Z-Image and with FLUX.2 klein from a cast picture, prints the seconds of each, and saves every picture and, for each pair, a sheet: before, now,
and now as the video model gets it. A whole film the old way: start Slate Studio with SLATE_STILL_MP=0."""
import sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import cv2, numpy as np
import draw, faces, film, stills, pipeline as P

W,H=832,480
WORDS={"face":"close-up of an elderly fisherman with a grey beard looking at the camera, harbour at dawn","hands":"medium shot of a woman kneading dough with both hands at a wooden table, warm window light",
       "small":"wide shot of three friends walking towards the camera on a beach, evening sun"}

def sheet(old, new, f):
    """The pictures under each other at the size of the large one."""
    a,b=faces.read(old),faces.read(new); w,h=b.shape[1],b.shape[0]; up=lambda im: cv2.resize(im,(w,h),interpolation=cv2.INTER_CUBIC)
    cv2.imencode(".png",np.vstack([up(a),b,up(cv2.resize(b,(W,H),interpolation=cv2.INTER_AREA))]))[1].tofile(f)

def main(to, mp, seed):
    to.mkdir(parents=True,exist_ok=True); own=draw.best(draw.usable()); big=stills.size(W,H,mp); print(f"{W}×{H} beside {big[0]}×{big[1]}, seed {seed}, {own[0]} and FLUX.2 klein")
    def timed(name, at, make):
        t0=time.monotonic(); made=make(*at); sec=time.monotonic()-t0; f=to/f"{name}_{at[0]}x{at[1]}.png"; f.write_bytes(made.read_bytes()); print(f"{name:14}{at[0]}×{at[1]:<6}{sec:6.1f} s",flush=True); return f
    def pair(name, make): sheet(timed(name,(W,H),make),timed(name,big,make),to/f"{name}_sheet.png")
    draws=lambda words: lambda w,h: P.picture(words+", cinematic, highly detailed",own[0],w,h,seed=seed)
    draws("a wall")(W,H)  # loads the model, which is not the picture's time
    for name,words in WORDS.items(): pair("words_"+name,draws(words))
    pose,w,h=film.POSES["person"]; look=pose.format("woman in her 30s, short red hair, freckles, green coat"); cast=lambda w,h: P.klein(look,[],w,h,seed=seed)
    cast(W,H); ada=timed("cast",(w,h),cast); timed("cast",stills.size(w,h,mp),cast)
    for name,words in (("close","close-up, she smiles in a busy market"),("wide","wide shot, she waves from a bridge over a canal")): pair("klein_"+name,lambda w,h: P.klein(f"The person from image 1. {words}, cinematic",[ada],w,h,seed=seed))
    print("saved in",to.resolve())

if __name__=="__main__":
    a=sys.argv[1:]; main(Path(a[0] if a else "stills_compared"),float(a[1]) if len(a)>1 else stills.MP,int(a[2]) if len(a)>2 else 7)
