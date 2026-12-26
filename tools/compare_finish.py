"""Clips joined as before beside the same clips with matched contrast, a look and one good encode. No graphics card and no engine is needed: it takes clips that are there.
Run: python -X utf8 tools/compare_finish.py folder clip.mp4 [clip.mp4 ...]   (they must have one size, in the order of the film; they are only read)
It saves the film joined the old way, once with every look, and for each look one video, before on the left and now on the right; and it prints the size of each, the
time it took, and how much of the dark, smooth parts of the picture is flat steps. A whole film the old way: start Slate Studio with SLATE_FINISH=0."""
import sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import cv2, numpy as np
import finish, grade, pipeline as P

def steps(f, at):
    """The part of the smooth, darker picture, in %, whose neighbours to the right are all exactly the same for 8 pixels: a sky in steps has much of it."""
    pic=P.frame_at(f,at,Path(f).with_suffix(".png")); g=cv2.imdecode(np.fromfile(pic,np.uint8),0).astype(int); pic.unlink()
    smooth=(cv2.blur(g.astype(np.float32),(9,9))<150)&(abs(cv2.Laplacian(cv2.GaussianBlur(g.astype(np.float32),(0,0),4),cv2.CV_32F))<.6); same=np.diff(g,axis=1)==0
    runs=np.lib.stride_tricks.sliding_window_view(same,8,axis=1).all(2); s=smooth[:,:runs.shape[1]]; return 100*runs[s].mean() if s.any() else 0

def main(to, clips):
    to.mkdir(parents=True,exist_ok=True); w,h=P.ff_size(clips[0]); secs=[P.ff_dur(c) for c in clips]; none=[""]*len(clips),[False]*len(clips); looks=[grade.measure(c,0,s) for c,s in zip(clips,secs)]
    fps=24
    def film(name, on, look):
        finish.ON=on; t0=time.monotonic(); out=to/f"{name}.mp4"; gains=grade.gains(looks,secs,*none,.7,[grade.levels(c,0,s) for c,s in zip(clips,secs)] if on else None)
        first=P.concat_clips(clips,to/"step.mp4",fps,gains=gains,look=look); P.upscale_video(first,out,h); first.unlink()  # a second pass, as titles and a larger size need it
        print(f"{name:18}{out.stat().st_size/1e6:7.2f} MB {time.monotonic()-t0:6.1f} s   flat steps {steps(out,secs[0]/2):5.1f} %",flush=True); return out
    before=film("before",False,"none")
    for look in finish.LOOKS:
        now=film(look.replace(" ","_"),True,look); P.ff("-i",before,"-i",now,"-filter_complex","hstack","-c:v","libx264","-pix_fmt","yuv420p","-crf","15",to/f"both_{look.replace(' ','_')}.mp4")
    print("saved in",to.resolve())

if __name__=="__main__":
    if len(sys.argv)<3: sys.exit(__doc__)
    main(Path(sys.argv[1]),[Path(c) for c in sys.argv[2:]])
