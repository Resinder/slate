"""Slate Studio — brands: the logo, colours, lettering, line, voice and music that a company's films and posters share, and what their writer should know.
One folder per brand under DATA/brands, with brand.json, its logo and its voice; one that breaks never costs the others.
Whatever wears a brand gets copies, so changing or deleting a brand never changes a film or a poster."""
import json, os, re, shutil, threading, time, uuid
import cv2, numpy as np
import config, film, library, logo, poster, titles, trash

FIELDS = {"name":60, "line":80, "music":200, "about":800}  # the words, and how many letters each may have. line: a slogan or an address; music: what its music sounds like; about: what the writer should know
START = {"line":"", "font":"Modern", **{k:poster.DEFAULTS[k] for k in poster.COLOURS}, "logo":None, "shape":None, "music":"", "about":"", "voice":None}
lock = threading.RLock()  # taken after film.lock, never before it

def folder(bid):
    if not re.fullmatch("[0-9a-f]{12}",bid): raise KeyError(bid)
    return config.DATA/"brands"/bid

def get(bid):
    try: return {**START,**json.loads((folder(bid)/"brand.json").read_text(encoding="utf-8"))}  # an older one knows less
    except (OSError,ValueError,TypeError): raise KeyError(bid)

def entries():
    """All of them, the last changed first."""
    out=[]
    with lock:
        for d in (config.DATA/"brands").glob("*"):
            if not (d/"brand.json").exists(): shutil.rmtree(d,ignore_errors=True); continue  # deleted while its logo was open
            try: out.append(get(d.name))
            except KeyError: print("brands: cannot read",d)
    return sorted(out,key=lambda b:-b["at"])

def picture(b):
    """The logo as BGRA, or None."""
    f=b["logo"] and folder(b["id"])/b["logo"]; return cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_UNCHANGED) if f and f.is_file() else None
def worn(b):
    """The logo as the brand's own ground needs it: as it is, or in one colour or on a plate where it could not be seen. BGRA or None."""
    sign=picture(b); return None if sign is None else poster.mark(sign)(b["ground"])

def put(bid="", sign=None, hue="", voice=None, **more):
    """Create a brand (without bid), or change one. sign: the logo as a picture; False removes it. A brand whose colours nobody
    has chosen yet takes them from its logo, or from hue (#rrggbb) when that is black, white or grey. voice: the entry of the library whose voice it gets a copy of; "" removes it."""
    more={k:v for k,v in more.items() if v is not None and k in ("font",*FIELDS,*poster.COLOURS)}
    for k,n in FIELDS.items():
        if k in more: more[k]="\n".join(" ".join(l.split()) for l in more[k].strip().split("\n"))[:n] if k=="about" else " ".join(more[k].split())[:n]
    poster.bound({k:v for k,v in more.items() if k in ("font",*poster.COLOURS)}|({"accent":hue} if hue else {}))  # ValueError for what does not exist
    said=library.get(voice.removeprefix("lib:")) if voice else None
    if said and not said["sample"]: raise ValueError("There is no voice in this entry.")
    with lock:
        b=get(bid) if bid else {"id":uuid.uuid4().hex[:12],**START}; b={**b,**more}
        if not b.get("name"): raise ValueError("Give the brand a name.")
        if sign is not None:
            b.update(logo=None,shape=None)
            if sign is not False:
                sign=poster.cleared(sign); b.update(logo=f"{uuid.uuid4().hex[:8]}.png",shape=sign.shape[1]/sign.shape[0])  # a new name, so that no browser shows the old one
        drawn=sign if sign is not False else None
        if (drawn is not None or hue) and all(b[k]==START[k] for k in poster.COLOURS): b.update(poster.palettes(np.full((64,64,3),poster.bgr(hue),np.uint8) if hue else None,drawn)[0])
        d=folder(b["id"]); d.mkdir(parents=True,exist_ok=True); b["at"]=time.time()
        if voice is not None: b["voice"]=None
        if said:
            src=library.folder(said["id"])/said["sample"]["wav"]; b["voice"]={"wav":f"{uuid.uuid4().hex[:8]}{src.suffix}","name":said["name"],"sec":said["sample"]["sec"]}; shutil.copy(src,d/b["voice"]["wav"])
        if drawn is not None: (d/b["logo"]).write_bytes(logo.coded(sign))
        tmp=d/"brand.tmp"; tmp.write_text(json.dumps(b),encoding="utf-8"); os.replace(tmp,d/"brand.json")
        for f in d.iterdir():
            if f.name not in ("brand.json",b["logo"],(b["voice"] or {}).get("wav")):
                try: f.unlink()
                except OSError: pass  # still being sent or played; gone with the next change
        return b

def delete(bid):
    """To "Recently deleted". False while a file of it is open."""
    with lock: return trash.take(folder(bid))
def restore(bid):
    with lock: return trash.give(bid,folder(bid))
def copy(bid):
    with lock: return library.twin(folder(bid),"brand.json",get(bid))

def settable(b, **words):
    """The words that the brand's lettering has the letters for; the others are left out."""
    out={}
    for k,v in words.items():
        try: poster.bound({"font":b["font"],k:v}); out[k]=v
        except ValueError: pass
    return out

def show(b):
    sign=picture(b)
    return {**b,"logo":b["logo"] and f"/brands/{b['id']}/{b['logo']}","voice":b["voice"] and {**b["voice"],"wav":f"/brands/{b['id']}/{b['voice']['wav']}"},"readable":poster.contrast(b["ink"],b["ground"])>=4.5,
            "lacks":len(settable(b,head=b["name"],small=b["line"]))<2,"palettes":poster.palettes(None,sign) if sign is not None else []}

def listed(): return [{**{k:b[k] for k in ("id","name","at","font",*poster.COLOURS)},"voice":b["voice"] and {"name":b["voice"]["name"]}} for b in entries()]

# ---------------- what wears it ----------------
def on_film(ctx, b, new=False):
    """Dress a film: the logo, the colours and lettering of its titles and its end card, the brand's line on that card, the narrator's voice and
    the kind of music. What another brand brought goes. new: the film was just made, so a voice or music it has is what the user chose for it."""
    st=dict(ctx["settings"]); was=ctx.get("brand") or {}; old=was.get("line"); lines=[l for l in st["card_text"].splitlines() if l.strip()!=old] if old else st["card_text"].splitlines()
    st.update(accent=b["accent"],card_color=b["ground"],lettering=b["font"])
    if st["card"]:
        if not lines and not b["logo"]: lines=[b["name"]]
        if b["line"] and b["line"] not in map(str.strip,lines): lines.append(b["line"])
    if b["music"] and not (new and st["musicstyle"].strip()): st["musicstyle"]=b["music"]
    elif was.get("music") and st["musicstyle"]==was["music"]: st["musicstyle"]=""
    st["card_text"]="\n".join(lines); titles.bound(st); ctx["settings"].update(st); sign=worn(b)
    if sign is not None:
        f=film.OUTDIR/f"{ctx['fid']}_logo_{uuid.uuid4().hex[:6]}.png"; f.write_bytes(logo.coded(sign))
        film.attach(ctx,"logo","",{"image":f.name,"name":b["name"],"shape":sign.shape[1]/sign.shape[0],"of":b["id"]})
    elif (ctx.get("logo") or {}).get("of"): ctx["logo"]=None
    v,now=b["voice"],ctx.get("narrator") or {}  # of: the brand's file it was copied from
    if v and not (new and (now or ctx["settings"]["voice"])):
        if ctx["settings"]["voice"] or now.get("of")!=v["wav"]:  # the same voice again would mean saying everything again
            film.attach(ctx,"voice","",{**v,"wav":film.keep_picture(ctx,"voice",folder(b["id"])/v["wav"]),"of":v["wav"]})
    elif now.get("of"): film.narrate(ctx,None)
    ctx["brand"]={k:b[k] for k in ("id",*FIELDS)}

def on_poster(d, b):
    """The design in the brand's colours, and in its lettering when that has the letters; its line only where nothing is written."""
    d={**d,**{k:b[k] for k in poster.COLOURS},"logo":True}
    try: poster.bound({**d,"font":b["font"]}); d["font"]=b["font"]
    except ValueError: pass
    return d if d["small"].strip() else {**d,**settable({"font":d["font"]},small=b["line"])}

# ---------------- how it looks ----------------
def poster_sample(b, wide):
    """A poster with the name and the line -> BGR, that many pixels wide."""
    sign=picture(b); words=settable(b,head=b["name"],small=b["line"],call="Find out more")
    return poster.draw({**poster.DEFAULTS,**{k:b[k] for k in ("font",*poster.COLOURS)},**words,"style":"words","mark":poster.mark(sign) if sign is not None else None},"portrait",scale=wide/poster.SIZES["portrait"][1])

def card_sample(b, w=960, h=540):
    """The end card of an ad -> the bytes of a jpg."""
    sign=worn(b); tag=film.OUTDIR/f"brand_{uuid.uuid4().hex[:12]}"; pic,out=tag.with_suffix(".png"),tag.with_suffix(".jpg")
    try:
        if sign is not None: pic.write_bytes(logo.coded(sign))
        st={**titles.DEFAULTS,"card_color":b["ground"],"lettering":b["font"],"card_text":"\n".join(([] if b["logo"] else [b["name"]])+([b["line"]] if b["line"] else []))}
        titles.sample("card",None,out,w,h,st,"en","",pic if sign is not None else None); return out.read_bytes()
    finally: [f.unlink(missing_ok=True) for f in (pic,out)]
