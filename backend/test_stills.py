"""Self-check for stills.py: how large pictures are drawn, and that the video model gets them made smaller well. No engine needed."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()
import draw, stills, pipeline as P

SIZES=[*config.FORMATS.values(),(768,1024),(1216,704),(1024,1024)]
# every format is drawn at 1 to 2 megapixels in its own shape, in steps the models can draw
for w,h in SIZES:
    W,H=stills.size(w,h); assert 1e6<W*H<=2e6 and W%16==H%16==0 and W>=w and H>=h and abs(W*h/(H*w)-1)<.01,(w,h,W,H)
assert stills.size(832,480)==(1664,960) and stills.size(1920,1088)==(1920,1088)  # exactly twice; and nothing is drawn smaller than the film
assert .84e6<=(lambda s:s[0]*s[1])(stills.size(832,480,1.05))<=1.32e6 and stills.size(832,480,.4)==(832,480)  # a family that was taught on one size gets that one
# the switch: pictures as large as the film, as before
now,stills.MP=stills.MP,0; assert all(stills.size(w,h)==(w,h) for w,h in SIZES) and stills.size(832,480,1.05)==(832,480) and stills.seconds(8)==8; stills.MP=now

# too large for the card: the film's own size. Any other trouble is told
asked=[]
def tight(w,h):
    asked.append((w,h))
    if w>832: raise stills.Full("too small")
    return "pic"
assert stills.large(tight,832,480)=="pic" and asked==[(1664,960),(832,480)]
asked.clear(); stills.MP=0
def never(w,h): asked.append((w,h)); raise stills.Full("too small")
try: stills.large(never,832,480); assert False
except stills.Full: assert asked==[(832,480)]  # there is nothing smaller to try
stills.MP=now

# the graphs: an SDXL model draws its size and is not scaled after it, and a clip gets both of its pictures scaled with Lanczos
seen=[]; P.comfy_run=lambda g,*a,**k: seen.append(g) or TMP/"x.png"; P.to_input=lambda f,tag: "in.png"; P.release=lambda *a: None
draw.all_models=lambda: {n:{"family":f,"whole":True,"folder":"checkpoints","file":n} for n,f in (("z","zimage"),("xl","sdxl"))}
for name,most in (("z",2e6),("xl",1.32e6)):
    P.first_frame("a hand",name,832,480,"t"); g=seen[-1]; l=g["l"]["inputs"]; assert .84e6<l["width"]*l["height"]<=most and "fit" not in g,(name,l)
assert draw.graph("xl","a hand",832,480)["fit"]["inputs"]["width"]==832  # who asks for a small picture still gets it
P.picture("a hand","z",64,64,seed=7); assert seen[-1]["a"]["inputs"]["seed"]==7
P.klein("a hand",[],64,64,seed=7); assert seen[-1]["r"]["inputs"]["noise_seed"]==7
P.animate.pick=lambda model: None; P.filmed=lambda g,*a: seen.append(g); P.comfy_i2v("a.png","p",33,832,480,24,"b.png"); g=seen[-1]
for k in ("start_image","end_image"):
    n=g[g["i2v"]["inputs"][k][0]]; assert n["class_type"]=="ImageScale" and n["inputs"]["upscale_method"]=="lanczos" and (n["inputs"]["width"],n["inputs"]["height"])==(832,480),n
print("ok: sizes, the switch, a card that is too small, graphs")
