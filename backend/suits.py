"""Slate Studio — which version of a model, and which of its files, suits this computer. The user need not know what "fp8" means: the page gets one answer and the reason for it."""
import re, time
from datetime import datetime
from families import BASES, FAMILIES

GB = 2**30
FITS = ["fits","slow","large","unknown"]
def fit(size, hw):
    """Will a model file of this size run? The engine keeps the part that does not fit in system memory, which is slower.
    shortcut: judged by the size of the file plus 2 GB to work in; measure per model when that misleads."""
    if not hw["vram"]: return "unknown"
    need=size+2*GB
    return "fits" if need<=hw["vram"] else "slow" if not hw.get("shared") and need<=hw["vram"]+0.6*hw["ram"] else "large"

# ---------------- files ----------------
# how a file keeps its numbers. Makers write it into the name; what they tell the site is often wrong, so the name counts first
GRADES = [(g,re.compile(rx,re.I)) for g,rx in (("nvfp4",r"nv[-_ ]?fp4"),("mxfp8",r"mx[-_ ]?fp8"),("nf4",r"nf4|bnb|svdq|nunchaku|df11|dfloat11"),("int4",r"int4|w4a\d"),("int8",r"int8"),
    ("fp8",r"fp8|(?<![a-z0-9])f8(?!\d)|e4m3|e5m2|float8"),("fp32",r"(fp|float)32"),("full",r"(bf|fp|float)16"))]
LIGHT, TINY = ("fp8","mxfp8","int8"), ("nvfp4","int4")
WHOLE = {b for f in FAMILIES.values() if "text" not in f for b in f["bases"]}  # families whose files hold everything, so a file with the model alone is of no use
SIZES = (*((b,f["size"]) for f in FAMILIES.values() for b in f["bases"]),("Flux.1",23.8e9),("Krea 2",26e9),("Wan Video 2.2 I2V-A14B",28.6e9),("Wan Video 2.2 T2V-A14B",28.6e9))  # of a file in full quality; Flux.1 has relatives that Slate does not draw with
full_size = lambda base: next((n for b,n in SIZES if (base or "").startswith(b)),0)
def load(name, size, base=""):
    """The bytes of a model file that sit on the card while it draws. Text encoders in the file work before that and leave, and the engine halves fp32."""
    full=full_size(base)
    if not full: return size
    if grade(name,size=size,base=base) in ("full","fp32"): size=min(size,full)
    return round(size*0.75) if base in WHOLE else size
def grade(name, fp="", size=0, base=""):
    """"full", "fp32" (twice the size, looks the same), one of LIGHT (half) or TINY (a quarter), or "nf4", which stands for all that the engine does not read."""
    g=next((g for text in (name.rsplit("/",1)[-1],fp or "") for g,rx in GRADES if rx.search(text)),"full"); full=full_size(base)
    if size and full:  # a name that says nothing, or the wrong thing
        if g=="fp32" and size<1.3*full: g="full"
        if g=="full" and size<0.7*full: g="fp8" if size>0.4*full else "int4"
    return g
def cardage(gpu):
    """Which small formats the card counts with: 50 (RTX 50), 40 (RTX 40) or 0. The others run them too, only without the speed-up."""
    m=re.search(r"RTX\s*(\d0)\d\d(?!\d)",gpu or "",re.I); return int(m[1]) if m and m[1] in ("40","50") else 50 if re.search(r"blackwell",gpu or "",re.I) else 40 if re.search(r"\bada\b",gpu or "",re.I) else 0
BEST = {50:("full","fp32","mxfp8","fp8","int8","nvfp4","int4"),40:("full","fp32","fp8","int8","mxfp8","int4","nvfp4"),0:("full","fp32","int8","fp8","mxfp8","int4","nvfp4")}
ODD = re.compile(r"in-?paint|out-?paint|refiner|(?<![a-z])fill(?![a-z])",re.I)  # for a special job, not for making pictures

def key(f, hw):
    """The best file has the smallest key: what fits in the best quality; when nothing fits, the smallest."""
    return bool(ODD.search(f["name"])),FITS.index(f["fit"]),BEST[cardage(hw.get("gpu"))].index(f["grade"]) if f["fit"] in ("fits","unknown") else 0,f["size"]
def rank(files, hw, lora=False):
    """Sort the files of one version, the best one first and parts last; that one gets why: the reason in words. The files of an add-on are small and stay as they are."""
    files.sort(key=lambda f:(1,) if f["part"] else (0,) if lora else (0,*key(f,hw)))
    if files and not files[0]["part"] and not lora: files[0]["why"]=why(files,hw)
    return files
def why(files, hw):
    f=files[0]; g=f["grade"]; fuller=any(not x["part"] and x["grade"] in ("full","fp32") for x in files[1:])
    if f["fit"]=="unknown": return "Slate Studio cannot tell which graphics card you have, so this is the file in full quality."
    if f["fit"]=="large": return "This model is too large for this computer. It will probably not run, so better choose another one."
    if f["fit"]=="slow": return ("Even the smallest file" if len([x for x in files if not x["part"]])>1 else "It")+" does not fit in your card's memory, so part of it works from system memory. It runs, but slowly."
    if g in LIGHT: return "The file in full quality is too large for your card. This compressed one fits, and its pictures look almost the same." if fuller else "It fits your card. Its maker compressed it, and the pictures look almost the same."
    if g in TINY: return "The larger files do not fit your card. This one is strongly compressed: it fits, but loses some detail." if len(files)>1 else "It fits your card. Its maker compressed it strongly, so it loses some detail."
    return "Full quality, and it fits your card."

# ---------------- versions ----------------
def paid(v):
    """"" when everybody may have this version of a model on Civitai, "always" when its maker sells it, or the time from which it is free."""
    p=v.get("paidAccess") or {}; until=p.get("endsAt") or v.get("earlyAccessDeadline") or ""
    return "always" if p.get("permanent") else until if until>time.strftime("%Y-%m-%dT%H:%M:%S",time.gmtime()) else ""
def day(at):
    try: return f"{(d:=datetime.fromisoformat(at.replace('Z','+00:00'))).day} {d:%B %Y}"
    except ValueError: return ""

STEM = re.compile(r"nv[-_ ]?fp4|mx[-_ ]?fp8|int[48]|w4a\d|nf4|bnb|(bf|fp|float|(?<![a-z0-9])f)(8|16|32)|e4m3(fn)?|e5m2|scaled|mixed|convrot|quant(o|s|ized)?|pruned|full|\.safetensors|[\W_]")
nice = lambda base: base.replace("ZImage","Z-Image ")
stem = lambda name: STEM.sub("",name.lower())  # the same for a model and its compressed copies

def pick(versions, hw, lora=False, own=(), asked=()):
    """(which of the versions suits best, why it is not the first one). versions: as Civitai lists them, the newest first, with the files of each sorted by rank().
    own: the base models that the user has, asked: the ones the search was for."""
    first={}  # some makers give the compressed file as a version of its own: those count as one, and the better file wins
    for n,v in enumerate(versions): first.setdefault((stem(v["name"]),v["base"]),n)
    def base(v):
        b=v["base"]
        if asked: return b not in asked
        if lora: return 0 if b in own else 1 if b in BASES else 2
        return not (b in BASES or v["files"][0].get("mate"))
    def order(n):
        v=versions[n]; f=v["files"][0]; same=first[stem(v["name"]),v["base"]]
        return (bool(v["paid"]),base(v),bool(ODD.search(v["name"])),FITS.index(f["fit"]),same,*(() if lora else key(f,hw)),n)
    best=min(range(len(versions)),key=order); v=versions[best]; top=versions[0]
    if not best: return 0,""
    them="The newer versions" if top["at"]>=v["at"] else "Other versions"
    if all(x["paid"] for x in versions[:best]): return best,f"{them} are not free on Civitai. This is the {'newest ' if them[4]=='n' else ''}one that is."
    if v["base"]!=top["base"] and base(v)<base(top): return best,f"This version is made for {nice(v['base'])}"+(", which you searched for." if asked else ", which you have." if lora and v["base"] in own else ", which Slate Studio can work with.")
    if ODD.search(top["name"]) and not ODD.search(v["name"]): return best,f"{them} are for special jobs, such as filling a part of a picture."
    if FITS.index(v["files"][0]["fit"])<FITS.index(top["files"][0]["fit"]): return best,f"{them} have no file that fits your card."
    return best,"Of the versions that are alike, this one suits your card best."

# ---------------- what Slate cannot use ----------------
GUESS = [(b,re.compile(r"(?<![a-z])(?:"+rx+r")(?![a-z])",re.I)) for b,rx in (("MiniMax H3",r"minimax[-_ ]?h3(?![-_ ]?image)"),("Krea 2",r"krea[-_ ]?2"),("Anima","anima"),("MOSS Image",r"moss[-_ ]?image"),("Ideogram","ideogram"),("ACE-Step",r"ace[-_ ]?step"),("Stable Audio",r"stable[-_ ]?audio"),("SeedVR2",r"seedvr2?"),
    ("Wan Video 2.2 TI2V-5B",r"wan[-_ ]?2[._]?2.*ti2v"),("Wan Video 2.2 T2V-A14B",r"wan[-_ ]?2[._]?2.*t2v"),("Wan Video 2.2 I2V-A14B",r"wan[-_ ]?2[._]?2.*i2v"),("LTXV 2.3",r"ltx[-_ ]?2[._]3"),("LTXV2",r"ltx[-_ ]?2"),("Hunyuan Video",r"hunyuan[-_ ]?video"))]
def base_of(base, name):
    """What a model is made for; by its name when nobody else says it."""
    return base or next((b for b,rx in GUESS if rx.search(name)),"")
def unused(kind, base, name):
    """{title, text} why Slate cannot use a model or an add-on, in words for somebody who knows no model names; url: where to read more; flow: the user can use it through a ComfyUI workflow (rig.py)."""
    base=base_of(base,name); all_=f"{base} {name}".lower(); lora=kind=="lora"; says=lambda title,text,**more: {"title":title,"text":text,**more}; has=lambda rx: re.search(rx,all_)
    if has(r"minimax[-_ ]?h3(?![-_ ]?image)"): return says("MiniMax H3","Its licence does not allow it in many countries, and films made with it may not be shown there. So Slate Studio leaves it out.",url="https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE")
    if has(r"hunyuan[-_ ]?video"): return says("Hunyuan Video","Its licence leaves out the European Union, the United Kingdom and South Korea, and films made with it may not be shown there. So Slate Studio leaves it out.",url="https://huggingface.co/tencent/HunyuanVideo/blob/main/LICENSE")
    if not lora and has(r"ace[-_ ]?step|stable[-_ ]?audio|seedvr"): return says("Slate Studio has its own","It already has a model for this job, and works with that one. These are other versions of it.")
    video=kind=="video" or has(r"\bwan|wan[-_ ]?\d|ltx|hunyuan[-_ ]?video|lightx2v")
    if lora and video: return says("Add-ons for speed","They make a video model finish in fewer steps. Slate Studio brings its own for that.") if has(r"lightx2v|lightning|turbo|distil|causvid|accvid|\d[-_ ]?steps?") else says("Add-ons for videos","Slate Studio uses add-ons for pictures only. Its videos start from a picture and keep the style of that.")
    if base in BASES: return says("Add-ons that wait for a model","Slate Studio can use them, once you have a picture model of the kind they are made for.") if lora else says("The kind is right, the file is not","Slate Studio works with this kind of model, but not with this file: it is made for a special job such as retouching, or parts of it are missing.")
    if video:
        if has(r"(?<!i)t2v"): return says("Videos from words alone","Slate Studio makes a picture first and lets it move, so that people and places stay the same. These models cannot start from a picture.")
        if has("i2v-a14b"): return says("Half a model","This kind of video model comes in two files that belong together, and one of them is missing.")
        return says("Other kinds of video models","Every kind has to be run in its own way, and Slate Studio knows that way for Wan 2.2 and LTX-2 only.",flow=True)
    if not base: return says("Nobody says what these are","Neither their page nor the file tells which kind of model they are, so Slate Studio does not know how to run them.")
    return says("Add-ons for other kinds of models","An add-on works only with the kind of model it was made for, and Slate Studio cannot run that kind yet.",flow=True) if lora else says("Other kinds of picture models","Every kind has to be run in its own way, and Slate Studio does not know the way for these yet.",flow=True)
