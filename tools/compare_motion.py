"""Clips made from the whole description of a scene, as before, beside clips made from the words about what moves, from the same picture and seeds, on your own graphics card.
Run it while Slate Studio does nothing: python -X utf8 tools/compare_motion.py [folder, else motion_compared] [seed, else 7] [seconds, else 5]
It does so with every video model that is installed, prints the words and the seconds, and saves each clip and, for each pair, one video: before on the left, now on the
right. With the word moves first (compare_motion.py moves [folder] [seed] [seconds]) it tries camera moves instead: one scene with each move,
Wan on the left, LTX-2 on the right; it needs both. A whole film the old way: start Slate Studio with SLATE_MOTION_WORDS=0."""
import shutil, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import animate, draw, film, motion, planner, pipeline as P
from config import MOTION_EN, base_rate

W,H,FPS=832,480,24
SCENES={"turn":dict(visual="A harbour at dawn, light mist. An elderly fisherman with a grey beard and a dark wool coat stands on the pier and turns his head to the camera",shot="medium",light="golden hour",motion="static",
            action="The old man slowly turns his head from the water to the camera and blinks. His beard and coat stir in the wind, small waves roll under the pier, mist drifts past"),
        "walk":dict(visual="A wide beach in the evening, low sun. Three friends walk towards the camera and laugh",shot="wide",motion="static",
            action="The three friends walk steadily towards the camera and swing their arms, one looks at the other and laughs. Their hair and shirts flutter, waves run up the sand behind them"),
        "pour":dict(visual="A small kitchen in the morning, sun through the window. A woman pours tea from a pot into a white cup on a wooden table",shot="close-up",motion="dolly in",
            action="The woman tilts the pot and tea runs in a thin stream into the cup, which fills slowly. Steam rises and curls in the light, her hand stays steady"),
        "still":dict(visual="A meadow in summer, midday. A red fox sits in the high grass and looks around",shot="wide",motion="pan right",
            action="The fox turns its head quickly to one side, its ears twitch, then it lowers its nose. The grass bends in waves in the wind")}

def main(to, seed, sec):
    to.mkdir(parents=True,exist_ok=True); own=draw.best(draw.usable()); frames=P.chunk_frames(sec*base_rate(FPS)+1)[0]; print(f"{W}×{H}, {sec} s, seed {seed}")
    ctx=lambda model: {"style":"cinematic film still","cast":[],"settings":{**film.DEFAULTS,"vidmodel":model,"fps":FPS}}
    starts={n:P.first_frame(film.prompt(ctx("auto"),film.new_scene(**planner.normalize_scene(s)),still=True)+", cinematic, highly detailed",own[0],W,H,f"compare_{n}") for n,s in SCENES.items()}
    for model in ["auto"]*film.models.has("video")+animate.usable():
        for n,words in SCENES.items():
            s=film.new_scene(**planner.normalize_scene(words)); c=ctx(model); pair=[]
            for name,on in (("before",False),("now",True)):
                motion.ON=on; said=film.prompt(c,s)+motion.tail(s,film.quick(c,s)); t0=time.monotonic(); made=P.comfy_i2v(starts[n],said,frames,W,H,FPS,model=model,seed=seed)
                f=to/f"{Path(model).stem}_{n}_{name}.mp4"; shutil.copy(made,f); pair.append(f); print(f"{f.name:50}{time.monotonic()-t0:6.1f} s  {said}",flush=True)
            P.ff("-i",pair[0],"-i",pair[1],"-filter_complex","hstack","-c:v","libx264","-pix_fmt","yuv420p","-crf","15",to/f"{Path(model).stem}_{n}_both.mp4")
    print("saved in",to.resolve())

MOVES=("aerial","crane up","crane down","truck left","truck right","zoom out","orbit","tilt up")  # fpv is not a move Slate Studio has

def moves(to, seed, sec):
    if not (film.models.has("video") and film.models.has("quick")): sys.exit("This needs both Wan 2.2 and LTX-2.")
    to.mkdir(parents=True,exist_ok=True); own=draw.best(draw.usable()); frames=P.chunk_frames(sec*base_rate(FPS)+1)[0]; starts={}; print(f"{W}×{H}, {sec} s, seed {seed}")
    for move in MOVES:
        s=film.new_scene(**planner.normalize_scene({**SCENES["turn"],"shot":"wide","motion":move})); pair=[]; high=film.begins(s); name=move.replace(" ","_")
        c={"style":"cinematic film still","cast":[],"settings":{**film.DEFAULTS,"fps":FPS}}; auto=film.films(c,s)
        if high not in starts: starts[high]=P.first_frame(film.prompt(c,s,still=True)+", cinematic, highly detailed",own[0],W,H,f"compare_move{len(starts)}")
        for model,title in (("auto","wan"),(animate.QUICK,"ltx-2")):
            c["settings"]["vidmodel"]=model; ltx=model==animate.QUICK; words=film.prompt(c,s) if ltx else motion.words(MOTION_EN[move],motion.action(s))
            t0=time.monotonic(); made=P.comfy_i2v(starts[high],words+motion.tail(s,ltx),frames,W,H,FPS,model=model,seed=seed); f=to/f"{name}_{title}.mp4"; shutil.copy(made,f); pair.append(f)
            print(f"{f.name:28}{time.monotonic()-t0:6.1f} s  {'auto takes it  ' if ltx==(auto==animate.QUICK) else ''}{words}",flush=True)
        P.ff("-i",pair[0],"-i",pair[1],"-filter_complex","hstack","-c:v","libx264","-pix_fmt","yuv420p","-crf","15",to/f"{name}_both.mp4")
    print("saved in",to.resolve())

if __name__=="__main__":
    a=sys.argv[1:]; run=main
    if a[:1]==["moves"]: run=moves; a=a[1:]
    run(Path(a[0] if a else "motion_compared"),int(a[1]) if len(a)>1 else 7,float(a[2]) if len(a)>2 else 5)
