"""Slate Studio — the finish: one look over the whole film (tone, colour, glow round bright things, darker corners, grain), and how films are encoded.
Everything about a look is in LOOKS; graph() makes ffmpeg's filters of it and shown() what the page needs to show the same before anything is rendered."""
import os, re
import numpy as np

ON = os.getenv("SLATE_FINISH")!="0"  # 0: no look, colours matched and films encoded as before
BEST = "natural"
def _look(title, about, colour=1, contrast=0, red=(0,1,1), green=(0,1,1), blue=(0,1,1), glow=0, corners=0, grain=0):
    """colour: 0 is black and white. red, green, blue: (what black becomes, what white becomes, gamma: below 1 is brighter)."""
    return dict(title=title,about=about,colour=colour,contrast=contrast,curves=(red,green,blue),glow=glow,corners=corners,grain=grain)
LOOKS = {
    "none":_look("None","The pictures as they are"),
    "natural":_look("Natural","A little contrast and very fine grain",contrast=.18,glow=.08,corners=.06,grain=2),
    "warm film":_look("Warm film","Golden light, soft shadows",.96,.15,(.02,1,.93),(.015,.96,1.03),(.015,.93,1.06),.2,.12,3),
    "cool thriller":_look("Cool thriller","Cold shadows, less colour, more contrast",.78,.4,(0,.97,1.08),(.01,.98,1.02),(.03,1,.95),.08,.22,3),
    "vintage":_look("Vintage","Faded blacks and pale, warm colours",.72,.1,(.07,.98,.95),(.055,.925,1.02),(.065,.87,1.02),.26,.2,4),
    "black and white":_look("Black and white","Silver tones, deep blacks",0,.4,glow=.16,corners=.16,grain=4)}
# Words of a style -> the look that suits it. First the ones that must not be missed
WORDS = (("black and white",r"black[- ]and[- ]white|monochrom|noir|black & white"),
    ("none",r"anim[ea]|cartoon|water ?colou?r|comic|pixel|clay|felt|illustration|painting|hand-drawn|sketch|3d"),  # nobody filmed these
    ("vintage",r"19[2-8]0s|vintage|retro|faded|super ?8|old film|nostalgi"),
    ("cool thriller",r"thriller|icy|cold|teal|steel|bleak|suspense|science fiction"),
    ("warm film",r"warm|golden|cosy|cozy|sunlit|35 ?mm|romantic"))
def suits(style): return next((look for look,words in WORDS if re.search(rf"\b(?:{words})",style.lower())),BEST)
def picked(name, style):
    """What the writer chose for the film, or what its style asks for."""
    return name if name in LOOKS else suits(style)

def matrix(look):
    grey=np.array([.2126,.7152,.0722]); return look["colour"]*np.eye(3)+(1-look["colour"])*grey
def tables(look, n=17):
    """What n evenly spaced values of red, green and blue become."""
    x=np.linspace(0,1,n); return [lo+(hi-lo)*((1-look["contrast"])*y+look["contrast"]*y*y*(3-2*y)) for lo,hi,gamma in look["curves"] for y in [x**gamma]]
def shown():
    """{name: how the page draws it}. Glow and grain are left to the film."""
    return {k:{"title":v["title"],"about":v["about"],"matrix":matrix(v).round(4).tolist(),"tables":[t.round(4).tolist() for t in tables(v)],"corners":v["corners"]} for k,v in LOOKS.items()}

def graph(name, w, h, into="[i]", out="[o]"):
    """ffmpeg's filter graph for a look on pictures of w x h, or "" when there is nothing to do. In 10 bits as far as ffmpeg can, so that no sky gets steps;
    the corners and the grain come last, and hide the steps of 8 bits. setpts: see pipeline.tint."""
    if not ON or not (look:=LOOKS.get(name)) or name=="none": return ""
    x=np.linspace(0,1,17); curves=":".join(f"{c}='"+" ".join(f"{a:.4f}/{min(1,max(0,b)):.4f}" for a,b in zip(x,t))+"'" for c,t in zip("rgb",tables(look)))
    mix=":".join(f"{a}{b}={v:.4f}" for a,row in zip("rgb",matrix(look)) for b,v in zip("rgb",row)); grey=":".join(f"{a}r=.2126:{a}g=.7152:{a}b=.0722" for a in "rgb")
    light=":".join(f"{c}='clip((val/maxval-.8)*5,0,1)*{look['glow']*k:.3f}*maxval'" for c,k in zip("rgb",(1,1,1) if not look["colour"] else (1,.42,.14)))  # light that spreads in film comes back red
    p=out.strip("[]"); small=lambda x: max(2,round(x/4)); dark=np.arccos((1-look["corners"])**.25)
    return (f"{into}format=gbrp10le,colorchannelmixer={mix},curves={curves},split[{p}a][{p}b];[{p}b]scale={small(w)}:{small(h)},colorchannelmixer={grey},lutrgb={light},gblur=sigma={max(1,min(w,h)*.006):.2f},scale={w}:{h}:flags=bicubic[{p}c];"
            f"[{p}a][{p}c]blend=all_mode=screen,format=yuv420p,vignette=angle={dark:.4f},noise=c0s={look['grain']}:c0f=t,format=yuv420p,setpts=N/FR/TB{out}")

def encode(last=True, was=18):
    """last: the film as people get it. Else a step on the way there, nearly without loss: every pass at 18 took something away, and the last one had to keep the marks of all before it. was: the rate this step had before."""
    if not ON: return ["-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf",str(was)]
    return ["-c:v","libx264","-pix_fmt","yuv420p",*(("-preset","medium","-crf","17") if last else ("-preset","fast","-crf","10"))]
