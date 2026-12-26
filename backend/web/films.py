"""Slate Studio — HTTP: films and ads, from the storyboard to the export."""
import json, re, shutil, uuid
from urllib.parse import quote
import cv2
import brands, captions, enhance, export, faces, film, filmfile, improve, library, planner, projects, review, reviewer, screenplay, scriptfile, series as serial, stars, stretch, titles, webpage, writer
import models as M
import pipeline as P
from config import LANG_NAMES, MAX_PICTURES, MAX_SCENES, OUTDIR, PLATFORMS
from fastapi import APIRouter, Form, Body, File, UploadFile, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from web.common import from_library, no_room, receive
from web.jobs import GPU, full, running, start_job
from web.quick import NO_CHANGE, NO_DETAIL, can_animate

router=APIRouter()

def get_film(fid):
    try: ctx=film.load(fid)
    except ValueError: ctx=None
    if not ctx: raise HTTPException(404,"This film does not exist any more.")
    return ctx
def show(ctx): return film.view(ctx, running(ctx["fid"]))
BACK={}  # {name: (film, film.snapshot)}: how films were before the server changed them, for undo. shortcut: gone after a restart and after film_clear_out, the page says so
def shown(ctx, was):
    """The changed film for the page, with a name under which it can go back to what it was."""
    name=uuid.uuid4().hex[:12]; BACK[name]=(ctx["fid"],was)
    while len(BACK)>100: BACK.pop(next(iter(BACK)))
    return {**show(ctx),"was":name}
def idle(fid):
    if running(fid): raise HTTPException(409,"This film is rendering. Stop it first, or wait until it is done.")

def film_job(ctx, work, again, **extra):
    """Start a job of this film; if it fails, the film says why. again: see film.begin."""
    def failed(msg):
        with film.lock: c=film.load(ctx["fid"]); c.update(error=msg,failed=extra); film.save(c)
    def done(): film.ended(ctx["fid"]); ctx.pop("began",None)  # also in the one that the answer to the page is made from
    ctx["error"]=None; film.begin(ctx,extra["what"],extra.get("scene"),again)
    try: start_job(ctx["fid"], work, failed, done, kind="film", **extra)
    except HTTPException: done(); raise

@router.get("/films")
def films():
    fav=stars.all_(); of=projects.all_(); out=[]
    with M.once():
        for c in film.all_films():
            try: out.append({**film.card(c, running(c["fid"])),"starred":c["fid"] in fav,"project":of.get(c["fid"],"")})
            except Exception as e: print("film without a card:",c["fid"],repr(e)[:200])  # one film that is broken must not hide the others
    return {"items":out}

@router.post("/film")
def film_create(synopsis:str=Body(""), mode:str=Body("film"), cta:str=Body(""), scenes:int=Body(4), settings:dict=Body({}), style:str=Body(""), blank:bool=Body(False), brand:str=Body(""), cast:list[str]=Body([]), exact:bool=Body(False), later:bool=Body(False), series:str=Body(""), looks:dict[str,str]=Body({})):
    """Start a film project: the AI writes the storyboard from the synopsis, or it starts with one empty scene. style: the look, when the user chose one. brand: the id of the brand it is for. cast: ids of the library, who and what it is about; when something is written about them there, the synopsis may be empty. exact: the synopsis is a finished script; it decides the scenes, and its words stay as they are. later: answer at once with a job whose result is the film's id; a slow computer writes longer than a browser waits."""
    known=chosen(cast)
    if not (blank or synopsis.strip() or not exact and any(e["about"] for e in known)): raise HTTPException(400,"Describe the film first.")
    write=lambda fid="": new_film(synopsis,mode,cta,scenes,settings,style,blank,fid=fid,brand=brand,known=known,exact=exact and not blank,series=series,looks=looks)
    if series: from_library(serial.get,series)
    if blank or not later: ctx=write(); film.save(ctx); joined(series,ctx["fid"]); return show(ctx)
    fid=uuid.uuid4().hex[:12]
    def work(j):
        if not GPU.locked(): P.release("comfy")
        j["step"]="Writing the storyboard"
        try: ctx=write(fid)
        except HTTPException as e: raise RuntimeError(e.detail)
        planner.meanwhile(); film.save(ctx); joined(series,fid); return fid
    return start_job(fid,work,beside=True,title="A new storyboard",what="write")

def joined(name, fid):
    """A new episode is in its series, unless that is gone by now: then the film is there all the same."""
    if name:
        try: serial.add(name,fid,running)
        except KeyError: print("series: gone:",fid)
def script(text):
    try: return screenplay.read(text)
    except screenplay.Problem as e: raise HTTPException(400,str(e))
@router.post("/script")
def script_read(text:str=Body(...,embed=True)):
    """How a finished script would be divided into scenes: see screenplay.read; or into several films, when it is too long for one: see screenplay.parts. Nothing is kept and no model works."""
    try: return screenplay.read(text)
    except screenplay.TooLong as e:
        if parts:=screenplay.parts(text): return {"title":screenplay.opened(text)[0],"scenes":[],"parts":parts}
        raise HTTPException(400,str(e))
    except screenplay.Problem as e: raise HTTPException(400,str(e))
@router.post("/script/file")
def script_file(file:UploadFile=File(...)):
    """The words of a script in a file: see scriptfile.document."""
    try: return {"text":scriptfile.document(file.file.read(scriptfile.FILE_MAX))}
    except screenplay.Problem as e: raise HTTPException(400,str(e))

@router.post("/page")
def page_read(url:str=Body(...,embed=True)):
    """What a page on the internet says about a product: name, brand, about, price, and its pictures as data addresses. Nothing is kept."""
    try: return webpage.read(url)
    except ValueError as e: raise HTTPException(400,str(e))

CHOSEN_MAX = 8  # as many as one scene can show
def chosen(ids):
    """The entries of the library that the user chose for a film."""
    if len(ids:=list(dict.fromkeys(ids)))>CHOSEN_MAX: raise HTTPException(400,f"Choose at most {CHOSEN_MAX}. You can add more to the film later.")
    known=[from_library(library.get,i) for i in ids]; names=[planner.known_as(e["name"]) for e in known]
    for e,name in zip(known,names):
        if e["kind"]=="voice": raise HTTPException(400,f"“{e['name']}” is only a voice. Choose it as the voice of the film.")
        if names.count(name)>1: raise HTTPException(400,f"Two of them are called “{e['name']}”. Give one another name in the library, so that the writer can tell them apart.")
    return known
def look_at(e):
    """An entry with a picture and no words about it gets them: the writer cannot see it."""
    if e["look"] or not e["image"]: return e
    try: return library.put(e["id"],look=reviewer.describe(library.folder(e["id"])/e["image"],e["kind"]))
    except (OSError,ValueError,KeyError) as err: print("describe:",repr(err)); return e  # the writer gets only the name

def new_film(synopsis, mode, cta, scenes, settings, style, blank=False, seen=(), fid="", brand="", known=(), exact=False, series="", looks={}):
    """A film that is not saved yet. series, looks: see series.begin. seen: what the user's pictures and videos show, see planner.plan_film. fid: its id, when it has files already. known: see chosen(). exact: see film_create."""
    lang=settings.get("lang"); voice=str(settings.get("voice") or ""); ours=voice.startswith("lib:")
    if ours: from_library(library.get,voice[4:])  # before the writer works for minutes
    own=synopsis.strip()  # what the user wrote for this film; what is true about the chosen ones comes after it and stays with the film, for the writer's later work
    if not (blank or exact): synopsis="\n\n".join([own]*bool(own)+[f"About {e['name']}: {e['about']}" for e in known if e["about"]])
    b=from_library(brands.get,brand) if brand else None; asked=planner.for_brand(synopsis.strip(),b) if b else synopsis; now=()
    lines=script(synopsis) if exact else None
    if blank: plan={"scenes":[{}]}
    else:
        if not synopsis.strip() and lang not in LANG_NAMES: lang="en"  # there are no words whose language it could follow
        if (b and b["about"] or series or own and own!=synopsis.strip()) and not exact and lang not in LANG_NAMES: lang=planner.tongue(own or synopsis)
        ln=LANG_NAMES.get(lang,planner.SAME); n=max(1,min(MAX_SCENES,scenes))
        known=[look_at(e) for e in known]
        known=[{**e,"looks":[l for l in e["looks"] if library.mark(l,e) in ("same","close","agreed","made","")]} for e in known]  # the writer takes none that looks like somebody else
        talk=settings.get("dialogue") is True; told=known
        if series:
            before,now,told=from_library(serial.writers,series,known,looks); asked=planner.for_series(asked,before,now)
        if exact:
            plan=planner.plan_script(lines["scenes"],mode=="ad",told); settings={**settings,"dialogue":any(l["speaker"] for s in lines["scenes"] for l in s["lines"])}
            if plan: plan["title"]=lines["title"] or plan["title"]
        else: plan=planner.plan_ad(asked,n,ln,cta,talk,seen=seen,known=told) if mode=="ad" else planner.plan_film(asked,n,ln,talk,seen=seen,known=told)
        if plan: planner.who_wears(plan,known,own,{e["name"]:next((l["name"] or l["words"] for l in e["looks"] if l["id"]==looks.get(e["id"])),"") for e in known if e["kind"]=="person"} if series else {})
        if not plan: raise HTTPException(502,"The writer (Ollama) did not answer with a storyboard. Check that Ollama is running, or start with a blank storyboard.")
    if lang not in LANG_NAMES: lang=plan.get("lang") or "en"
    settings={"lyrics_lang":lang,**settings,"lang":lang}
    if style.strip(): plan["style"]=style.strip()[:4000]
    try: ctx=film.create(synopsis.strip(), mode, cta, {**settings,"voice":""} if ours else settings, plan)
    except (ValueError,TypeError) as e: raise HTTPException(400,f"bad settings: {e}")
    ctx["fid"]=fid or ctx["fid"]
    if ours: from_library(library.to_film,ctx,voice[4:],voice=True)
    for e in known: from_library(library.to_film,ctx,e["id"],next((c["id"] for c in ctx["cast"] if planner.known_as(c["name"])==planner.known_as(e["name"])),""))
    for s,p in zip(ctx["scenes"],plan["scenes"]): s["wears"]=film.fitting(ctx,{**s,"wears":p.get("wears")})  # only now they have their looks
    if series: from_library(serial.begin,ctx,series,looks,[[i for i,l in (p.get("wears") or {}).items() if l==""] for p in plan["scenes"]])
    if brand:
        if mode=="ad": ctx["settings"]["card"]=settings.get("card",True)
        from_library(lambda: brands.on_film(ctx,brands.get(brand),new=True))
    return ctx

@router.post("/film/pictures")
def film_pictures(refs:list[UploadFile]=File(...), synopsis:str=Form(""), mode:str=Form("film"), cta:str=Form(""), settings:str=Form("{}"), style:str=Form(""), brand:str=Form(""), cast:list[str]=Form([]), series:str=Form(""), looks:str=Form("{}")):
    """Start a film from the user's own pictures and videos: a job that writes one scene for each, in this order. A video is its scene as it is. The synopsis may be empty. The result is the film's id."""
    try: settings,looks=json.loads(settings),json.loads(looks)
    except ValueError: settings=None
    if not (isinstance(settings,dict) and isinstance(looks,dict)): raise HTTPException(400,"bad settings")
    if len(refs)>MAX_PICTURES: raise HTTPException(400,f"Use at most {MAX_PICTURES} pictures and videos.")
    if brand: from_library(brands.get,brand)
    if series: from_library(serial.get,series)
    known=chosen(cast); fid=uuid.uuid4().hex[:12]; pics=[]
    def clean():
        if film.manifest(fid).is_file(): return
        for f in OUTDIR.glob(f"{fid}_*"): f.unlink(missing_ok=True)
    for n,file in enumerate(refs,1):
        raw=receive(file,fid)
        try:
            if P.probe(raw)[0]=="video":
                sec=max(.04,P.ff_dur(raw,seen=True)); looks=[P.frame_at(raw,sec*k,raw.with_name(f"{raw.name}{i}.png")) for i,k in enumerate((0,.5,.9))]
                if looks:=[f for f in looks if f.is_file()]: pics.append((raw,sec,looks))
            else: pics.append((None,0,[OUTDIR/film.prepare({"fid":fid},"end",raw,file.filename)["image"]])); raw.unlink()  # end: pictures only
        except (ValueError,RuntimeError,OSError) as e:
            print("pictures:",e)
            if full(e): clean(); no_room(e)
            if isinstance(e,OSError): raise
        if len(pics)<n: clean(); raise HTTPException(400,f"Slate Studio cannot read file {n}. Save it as JPG, PNG or MP4 and try again.")
    def work(j):
        P.release("comfy"); seen=[]
        try:
            for n,(_,sec,looks) in enumerate(pics,1):
                j["step"]=f"Looking at {'video' if sec else 'picture'} {n} of {len(pics)}"; P.check_stop()
                try: seen.append((reviewer.describe(looks if sec else looks[0],"scene",True),sec))
                except OSError as e: print("describe:",e); raise RuntimeError("The scene checker (Ollama) did not answer. Check that it is running.")
            j["step"]="Writing the storyboard"
            try: ctx=new_film(synopsis.strip(),mode,cta,len(pics),settings,style,seen=seen,fid=fid,brand=brand,known=known,series=series,looks=looks)
            except HTTPException as e: raise RuntimeError(e.detail)
        finally: reviewer.unload()
        for n,(s,(raw,_,looks)) in enumerate(zip(ctx["scenes"],pics),1):
            if raw: P.check_stop(); j["step"]=f"Preparing video {n}"; new=film.prepare(ctx,"picture",raw,""); [f.unlink() for f in looks]
            else: new={"image":looks[0].name}
            film.attach(ctx,"picture",s["id"],new)
        P.check_stop(); film.save(ctx); joined(series,fid); return fid
    return start_job(fid,work,done=clean,title="A new storyboard",what="write")

@router.post("/film/open")
def film_open(file:UploadFile=File(...)):
    """A film from a .slate file, saved here or on another computer."""
    try: return show(filmfile.unpack(file.file))
    except filmfile.Problem as e: raise HTTPException(400,str(e))

CHANGED="The film changed while it was copied. Try again."

def whole(ctx):
    if not ctx["scenes"] or not all(film.take(ctx,s) for s in ctx["scenes"]): raise HTTPException(400,"Render the film first.")
def abroad(j, ctx, lang, new=""):
    """Copy a film with its words in another language. new: the id of the copy. Returns its id."""
    P.release("comfy"); P.release("voice")
    try: writer.translate(ctx,lang,lambda t: j.__setitem__("step",t))
    finally: reviewer.unload()
    try: return filmfile.copy(ctx,LANG_NAMES[lang],new)
    except FileNotFoundError: raise RuntimeError(CHANGED)

@router.post("/film/{fid}/copy")
def film_copy(fid:str, lang:str=Body(""), opening:dict=Body({}), shorter:dict=Body({}), name:str=Body("")):
    """The same film once more, with files of its own. lang: with its words in this language; the writer needs a while for that, so it is a job whose result is the copy's id.
    opening: another first scene for it, see film_openings, and its name. shorter: one of film_shorter's versions."""
    if lang and lang not in LANG_NAMES: raise HTTPException(400,"unknown language")
    idle(fid); ctx=get_film(fid)
    if opening:
        try: film.edit(ctx,{"scenes":[{**opening,"continues":False},*({**s,"continues":s["continues"] and n>0} for n,s in enumerate(ctx["scenes"][1:]))]})
        except (ValueError,TypeError,AttributeError) as e: raise HTTPException(400,f"bad opening: {e}")
    if shorter:
        whole(ctx)
        try: film.shorten(ctx,shorter)
        except (ValueError,TypeError,AttributeError,KeyError) as e: raise HTTPException(400,f"bad version: {e}")
    if lang==ctx["settings"]["lang"]: lang=""
    if lang: return start_job(uuid.uuid4().hex[:12],lambda j: {"fid":abroad(j,ctx,lang),"recordings":sum(bool(film.recording(s)) for s in ctx["scenes"])})
    try: return show(get_film(filmfile.copy(ctx,name.strip()[:40])))
    except filmfile.Problem as e: raise HTTPException(400,str(e))
    except FileNotFoundError: raise HTTPException(409,CHANGED)

@router.get("/film/{fid}/file")
def film_file(fid:str):
    """The whole film as one file, to keep or to open on another computer."""
    idle(fid); ctx=get_film(fid)
    return StreamingResponse(filmfile.pack(ctx),media_type="application/octet-stream",headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(re.sub(r'[^\w -]+','',ctx['title'])[:60].strip() or 'Film')}.slate"})

@router.get("/film/{fid}")
def film_get(fid:str):
    j=running(fid)  # before the film is read: a job that ends in between would show the film from before its last step
    return film.view(get_film(fid), j)

@router.get("/film/{fid}/told/{sid}")
def film_told(fid:str, sid:str):
    """What the picture model and the video model are told about a scene, in parts. A part can be said differently with the scene's `reworded`."""
    ctx=get_film(fid); i=next((i for i,s in enumerate(ctx["scenes"]) if s["id"]==sid),None)
    if i is None: raise HTTPException(404,"This scene is not in the film any more.")
    return film.tells(ctx,i)

@router.post("/film/{fid}")
def film_edit(fid:str, edit:dict=Body(...)):
    with film.lock:
        idle(fid); ctx=get_film(fid); now=film.mark(ctx)
        try: film.edit(ctx, edit)
        except (ValueError,TypeError,AttributeError,StopIteration) as e: raise HTTPException(400,f"bad edit: {e}")
        # an edit brings all scenes: one from a page that was open since before would undo what another window or a phone changed. The same edit sent twice, because the answer got lost, changes nothing
        if edit.get("rev",now)!=now and film.mark(ctx)!=now: raise HTTPException(409,"This film was changed in another window or on another device. Here is the newest version.")
        film.save(ctx)
    return show(ctx)

@router.post("/film/{fid}/back")
def film_back(fid:str, to:str=Body(...,embed=True)):
    """Undo or redo a change that the server made. to: what the answer to that change called was."""
    with film.lock:
        idle(fid); ctx=get_film(fid); of,snap=BACK.get(to,("",""))
        if of!=fid: raise HTTPException(410,"This cannot be undone any more: Slate Studio has started again since then, or takes were deleted to free up space.")
        was=film.snapshot(ctx); film.go_back(ctx,snap); film.save(ctx)
    return shown(ctx,was)

@router.post("/film/{fid}/render")
def film_render(fid:str, what:str=Body("film"), scene:str=Body(""), text:str=Body(""), who:list[str]=Body([])):
    """what: film (everything missing or edited, then the mix), take / animate / image (one scene), rest (it and the scenes that continue its shot), stills (preview images);
    end / voice / sound / score / cast / retouch / change / same / alike / hear (write down what is said in a video of the user's own, or in all of them; text: its language): see film.render. alike without a scene: as the library shows it. scene: also the id of a cast member, for cast and retouch. who: the cast members change puts in the video."""
    with film.lock:
        idle(fid); ctx=get_film(fid)
        if what not in ("film","stills","take","animate","image","rest","end","voice","sound","score","cast","retouch","change","speed","fit","same","alike","hear"): raise HTTPException(400,"unknown render")
        if what in ("end","cast","retouch","alike") and not M.has("references"): raise HTTPException(400,"This needs FLUX.2 klein. You can download it on the Models page.")
        someone=next((c for c in ctx["cast"] if c["id"]==scene),None) if what in ("cast","retouch") else None; one=next((s for s in ctx["scenes"] if s["id"]==scene),None)
        if what=="retouch" and not (text.strip() and ((someone or one or {}).get("image"))): raise HTTPException(400,"Say what should change, in a picture that exists.")
        if what=="change":
            if not M.has("change"): raise HTTPException(400,NO_CHANGE)
            if not (one and film.take(ctx,one)): raise HTTPException(400,"This scene has no video yet.")
            if len(who)>4 or not all(any(c["id"]==w and c["image"] for c in ctx["cast"]) for w in who): raise HTTPException(400,"Choose up to four of the cast who have a picture.")
            if not (text.strip() or who): raise HTTPException(400,"Say what should change.")
        if what in ("speed","fit"):
            if not (one and film.own_take(one)): raise HTTPException(400,"This works with videos of your own.")
            if not (text in ("fill","whole") if what=="fit" else re.fullmatch(r"\d(\.\d+)?",text) and .25<=float(text)<=8): raise HTTPException(400,"unknown choice")
        if what=="same" and sum(bool(film.take(ctx,s)) for s in ctx["scenes"])<2: raise HTTPException(400,"Render at least two scenes first.")
        if what=="alike" and not any(x["name"]==text and (any(q["id"]==scene and q["state"]=="same" for q in x["scenes"]) or not scene and x["id"]) and any(q["state"]=="other" for q in x["scenes"]) for x in (film.compared(ctx) or {"things":[]})["things"]): raise HTTPException(400,"Check the scenes again first.")
        if what=="hear":
            if not M.has("dub"): raise HTTPException(400,"Writing down what is said needs the model Dubbing. You can download it on the Models page.")
            if text and text not in LANG_NAMES: raise HTTPException(400,"unknown language")
            if scene and not one: raise HTTPException(404,"This scene does not exist any more.")
            if not any(captions.can_hear(ctx,s) for s in ([one] if scene else ctx["scenes"])): raise HTTPException(400,"Choose a video of your own that has sound.")
        if what=="voice" and not (one and film.turns(one)): raise HTTPException(400,"There is no line to say yet.")
        if what=="voice" and text and not (re.fullmatch(r"\d{1,2}",text) and int(text)<len(film.turns(one))): raise HTTPException(400,"unknown line")
        if what=="sound" and not (one and film.sounds(ctx,one)): raise HTTPException(400,"Say first what is heard in this scene.")
        if (what=="sound" or ctx["settings"]["sfx"] and what in ("film","take","animate","rest")) and not M.has("effects"):  # said now, not after an hour of work
            raise HTTPException(400,"Sound effects need Stable Audio 3. You can download it on the Models page, or turn the effects off under Finish.")
        for model in {film.mover(ctx,s) for s in ctx["scenes"] if (s["id"]==scene if what in ("take","animate") else what in ("film","rest") and not film.take(ctx,s))}: can_animate(model)
        if what=="film" and film.finer(ctx) and not M.has("detail"): raise HTTPException(400,NO_DETAIL)
        if what=="end" and not (one and (one["ending"] or one["stage_end"] and one["motion"]!="orbit")): raise HTTPException(400,"Describe first how the scene ends.")
        if what=="cast" and not (someone["look"] if someone else not scene and any(c["look"] for c in ctx["cast"])): raise HTTPException(400,"Describe first how they look.")
        if what in ("voice","sound","score","cast","same","alike","hear") or someone: todo=[]
        elif what in ("film","stills"): todo=ctx["scenes"]
        else: todo=[s for s in ctx["scenes"] if s["id"]==scene]
        if not todo and not (what in ("voice","sound","score","cast","same","alike","hear") or someone): raise HTTPException(400,"There is no scene to render.")
        for i,s in enumerate(ctx["scenes"]):
            if s in todo and not (s["visual"] or s["own"] and what!="image" or what in ("retouch","change") or what in ("film","stills") and (film.own_take(s) or film.take(ctx,s))): raise HTTPException(400,f"Scene {i+1} has no description yet.")
        if what in ("film","take","animate","rest","change"):  # said now, not when the disk is full half-way
            try: filmfile.room(film.need(ctx,[s["id"] for s in todo] if what!="film" else ()))
            except filmfile.Problem as e: raise HTTPException(507,str(e))
        was=film.snapshot(ctx)
        if what=="alike" and not scene: from_library(library.base_to_film,ctx,next(x["id"] for x in film.compared(ctx)["things"] if x["name"]==text)); film.save(ctx)  # the picture in the library counts
        film_job(ctx, lambda j: film.render(j,ctx,what,scene,text.strip()[:1000],who), ["render",{"what":what,"scene":scene,"text":text,"who":who}], what=what, scene=scene or None)
    return shown(ctx,was)

@router.get("/film/{fid}/unused")
def film_unused(fid:str):
    """What of this film can be deleted because the film does not show it: {takes, own: how many videos that the user uploaded are among it, size in bytes}. See film.unused."""
    _,files,takes=film.unused(get_film(fid)); return {"takes":takes,"own":sum(f.name.endswith("_source") for f in files),"size":sum(f.stat().st_size for f in files)}
@router.delete("/film/{fid}/unused")
def film_clear_out(fid:str):
    """Delete that for good. The film stays as it is; what was changed before cannot be undone any more, because undo would need these files. freed in the answer: the bytes."""
    with film.lock:
        idle(fid); ctx,freed=film.clear_out(get_film(fid))
        for name in [n for n,(of,_) in BACK.items() if of==fid]: del BACK[name]
    return {**show(ctx),"freed":freed}

@router.post("/film/{fid}/export")
def film_export(fid:str, to:str|list[str]=Body(...), look:str=Body("fill")):
    """The finished film for a video editor (to: editor, a zip), as a page for whoever has to approve it (review) or for PLATFORMS, one or several. look: fill the frame, or fit into it."""
    to=list(dict.fromkeys([to] if isinstance(to,str) else to))
    with film.lock:
        idle(fid); ctx=get_film(fid)
        if not to or not {*to}<={"editor","review",*PLATFORMS} or look not in ("fill","fit"): raise HTTPException(400,"unknown export")
        if film.view(ctx)["status"]!="done": raise HTTPException(400,"The film is not up to date. Update it first.")
        film_job(ctx, lambda j: export.make(j,ctx,to,look), ["export",{"to":to,"look":look}], what="export")
    return show(ctx)

@router.post("/film/{fid}/notes")
def film_note(fid:str, text:str=Body(...), at:float|None=Body(None)):
    """What should be different. at: the second of the film that the user's own note is about; without it the text is the answer to a review page, or a message with times in it. Works while the film renders."""
    if at is not None and not 0<=at<=86400: raise HTTPException(400,"This is not a second of the film.")
    if not text.strip(): raise HTTPException(400,"Write something first.")
    with film.lock:
        ctx=get_film(fid)
        try: new=review.answer(ctx,text[:500_000]) if at is None else review.note(ctx,text,at)
        except ValueError as e: raise HTTPException(400,str(e))
    return {"review":review.of(fid),"new":new}
@router.post("/film/{fid}/notes/{id}")
def film_note_done(fid:str, id:str, done:bool=Body(...,embed=True)): return changed(fid,id,lambda notes,n: n.update(done=done))
@router.delete("/film/{fid}/notes/{id}")
def film_note_delete(fid:str, id:str): return changed(fid,id,lambda notes,n: notes.remove(n))
def changed(fid, id, fn):
    with film.lock:
        get_film(fid); r=review.of(fid); n=next((n for n in r["notes"] if n["id"]==id),None)
        if not n: raise HTTPException(404,"This note does not exist any more.")
        fn(r["notes"],n); film.beside(fid,review=r)
    return {"review":r}

@router.post("/film/{fid}/rewrite")
def film_rewrite(fid:str, wish:str=Body(""), scene:str=Body(""), add:bool=Body(False)):
    """The writer changes a scene, adds one after it, or goes through the whole script (no scene). The film stays as it is: the UI gets what would be different."""
    idle(fid); ctx=get_film(fid); wish=wish.strip()[:1000]
    if not (wish or add): raise HTTPException(400,"Say what should change.")
    if (scene or add) and not any(s["id"]==scene for s in ctx["scenes"]): raise HTTPException(404,"This scene does not exist any more.")
    def work(j): j["step"]="Writing"; P.release("comfy"); return {"scenes":writer.rewrite(ctx,wish,scene,add)}
    return start_job(uuid.uuid4().hex[:12],work)

@router.post("/film/{fid}/openings")
def film_openings(fid:str):
    """Other first scenes for the film: [{name, set}]. The film stays as it is; POST /film/{fid}/copy makes one that begins like that."""
    idle(fid); ctx=get_film(fid)
    if not ctx["scenes"]: raise HTTPException(400,"There is no scene yet.")
    def work(j): j["step"]="Writing"; P.release("comfy"); return {"openings":writer.openings(ctx)}
    return start_job(uuid.uuid4().hex[:12],work)

@router.post("/film/{fid}/shorter")
def film_shorter(fid:str, lengths:list[int]=Body(...,embed=True)):
    """Shorter versions of a finished film, one for each length in seconds: {versions: [{sec, scenes}], failed: [sec]}. The film stays as it is; POST /film/{fid}/copy makes one of them."""
    idle(fid); ctx=get_film(fid); whole(ctx); lengths=sorted(set(lengths))
    if not 0<len(lengths)<=6 or not all(3<=n<=600 for n in lengths): raise HTTPException(400,"Choose a length.")
    def work(j):
        P.release("comfy"); got=[]; failed=[]
        for n in lengths:
            P.check_stop(); j["step"]=f"Writing the version of {n} seconds"
            try: got.append(writer.shorter(ctx,n))
            except RuntimeError as e: failed.append(n); last=e
        if not got: raise last
        return {"versions":got,"failed":failed}
    return start_job(uuid.uuid4().hex[:12],work)

@router.post("/film/{fid}/post")
def film_post(fid:str, post:dict|None=Body(None,embed=True)):
    """What stands beside the film where it is put online: {title, words, tags}. post: as the user wants it; without it the writer writes it, which is a job. It is kept with the film, which stays as it is."""
    if post is not None:
        get_film(fid); post={k:str(post.get(k) or "")[:n] for k,n in (("title",100),("words",2000),("tags",300))}
        return film.beside(fid,post=post if "".join(post.values()).strip() else None)
    idle(fid); ctx=get_film(fid)
    if not ctx["scenes"]: raise HTTPException(400,"There is no scene yet.")
    def work(j): j["step"]="Writing"; P.release("comfy"); got=writer.post(ctx); film.beside(fid,post=got); return {"post":got}
    return start_job(uuid.uuid4().hex[:12],work)

@router.post("/film/{fid}/cover")
def film_cover(fid:str, file:UploadFile=File(...)):
    """The picture that people see before they press play. The page takes it out of the film, so that it is the one the user stopped at."""
    get_film(fid); raw=receive(file,fid)
    try: im=faces.read(raw)
    except Exception: im=None  # nothing in it
    finally: raw.unlink(missing_ok=True)
    if im is None: raise HTTPException(400,"This is not a picture.")
    with film.lock:
        get_film(fid); old=film.beside(fid).get("cover"); f=OUTDIR/f"{fid}_cover{uuid.uuid4().hex[:8]}.jpg"
        film.put(f,cv2.imencode(".jpg",im,[cv2.IMWRITE_JPEG_QUALITY,95])[1].tobytes()); film.beside(fid,cover=f.name)
        if old: film.discard(old)
    return {"cover":f.name}

@router.post("/film/{fid}/upload")
def film_upload(fid:str, file:UploadFile|None=File(None), use:str=Form("picture"), scene:str=Form(""), at:float=Form(-1), of:str=Form(""), frame:float=Form(0)):
    """The user's own file. use: see film.prepare. scene: a scene, or for cast and voice a cast member. at: a picture or video becomes a new scene at this place; a sound starts at this second.
    of: instead of a file, the picture that this scene shows at the second frame of its take; it becomes a photo at at."""
    if use not in ("picture","end","follow","cast","recording","music","voice","logo","sound") or at!=at or frame!=frame: raise HTTPException(400,"unknown use")
    if not (file or of and use=="picture" and not scene): raise HTTPException(422,"Choose a file.")
    idle(fid); ctx=get_film(fid)
    if file: raw=receive(file,fid)
    else: raw=OUTDIR/f"{fid}_{uuid.uuid4().hex[:6]}_still.png"
    try:
        kept=None if file else film.still(ctx,of,frame,raw); new=film.prepare(ctx,use,raw,file and file.filename)
        if kept: new["still"]=kept
    except KeyError: raise HTTPException(404,"This scene does not exist any more.")
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: print("upload:",e); no_room(e); raise HTTPException(400,"Slate Studio cannot read this file. Save it as JPG, PNG, MP4, MP3 or WAV and try again.")
    finally: raw.unlink(missing_ok=True)
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx)
        try: film.attach(ctx,use,scene,new,at)
        except KeyError: raise HTTPException(404,"This scene does not exist any more.")
        except ValueError as e: raise HTTPException(400,str(e))
        film.save(ctx)
    return shown(ctx,was)

@router.post("/film/{fid}/sound/{sid}")
def film_sound(fid:str, sid:str, upto:float=Body(0), speed:float=Body(0)):
    """Make one of the user's sounds last until second upto of itself, longer than its file: it goes on from a place that sounds like its end. Or play it at another speed, .8 to 1.25, at the same pitch.
    seam in the answer: the second of the film at which it goes on for the first time."""
    if not (0<=upto<1e6 and 0<=speed<10): raise HTTPException(400,"unknown length")
    idle(fid); ctx=get_film(fid); find=lambda ctx: next((x for x in ctx.get("sounds",[]) if x["id"]==sid),None); x=find(ctx)
    if not x: raise HTTPException(404,"This sound is not in the film any more.")
    try: more,seam=stretch.fit(x,upto or x["from"]+x["len"],speed,lambda: OUTDIR/f"{fid}_{uuid.uuid4().hex[:6]}_sound.wav")
    except ValueError as e: raise HTTPException(400,str(e))
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx); now=find(ctx)
        if not now or now["wav"]!=x["wav"]: raise HTTPException(409,"The film was changed in the meantime. Try it again.")
        now.update(more); film.save(ctx)
    return {**shown(ctx,was),"seam":seam and round(now["at"]+seam-now["from"],3)}

@router.post("/film/{fid}/enhance")
def film_enhance(fid:str, scene:str=Body(...), lang:str=Body("")):
    """Listen to a video of the user's own: a job whose result is {findings: [{id, kind, from, to, words, sure, why}], language, words, sound}. kind: pause, breath, filler, repeat or false_start; from and to are
    seconds of the clip; from sure .7 on it is worth cutting without listening first. Nothing is changed: POST /film/{fid}/enhance/cut does that."""
    if lang and lang not in LANG_NAMES: raise HTTPException(400,"unknown language")
    idle(fid); ctx=get_film(fid); s=next((s for s in ctx["scenes"] if s["id"]==scene),None)
    if not s: raise HTTPException(404,"This scene does not exist any more.")
    t=film.take(ctx,s)
    if not t or not t.get("source") or not t.get("sound"): raise HTTPException(400,"Choose a video of your own that has sound.")
    def work(j): j["step"]="Listening"; return enhance.listen(ctx,scene,lang,lambda k: j.__setitem__("step",f"Writing down what is said, {min(99,int(k*100))}%"))
    return start_job(uuid.uuid4().hex[:12],work)

@router.post("/film/{fid}/enhance/cut")
def film_enhance_cut(fid:str, scene:str=Body(...), cuts:list[tuple[float,float]]=Body(...), zoom:bool=Body(True), follow:bool=Body(True)):
    """Take these seconds of a clip [[from, to]] out: it becomes several clips. One step to undo. zoom: every second piece is seen a little larger, so that the picture does not jump. follow: the user's own sounds
    stay under what they lie under. cut in the answer: {cuts, seconds, left}."""
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx)
        if not any(s["id"]==scene for s in ctx["scenes"]): raise HTTPException(404,"This scene does not exist any more.")
        if not all(abs(k)<1e6 for c in cuts for k in c): raise HTTPException(400,"unknown second")
        try: got=enhance.cut(ctx,scene,cuts,zoom,follow)
        except ValueError as e: raise HTTPException(400,str(e))
        film.save(ctx)
    return {**shown(ctx,was),"cut":got}

class Line(BaseModel):
    start:int=Field(alias="from"); to:int; was:str; text:str=Field(max_length=2000)
@router.get("/film/{fid}/heard/{scene}")
def film_heard(fid:str, scene:str):
    """What was heard in a video of the user's own: {sound, language, lines: [{from, to: numbers of words, start, end: seconds of the sound, text}]}."""
    ctx=get_film(fid); s=next((s for s in ctx["scenes"] if s["id"]==scene),None); x=s and captions.entry(ctx,s)
    if not x: raise HTTPException(404,"Nothing was written down for this clip yet.")
    return {"sound":x["wav"],"language":x["lang"],"lines":captions.lines(ctx,s)}
@router.post("/film/{fid}/heard/{scene}")
def film_correct(fid:str, scene:str, lines:list[Line]=Body(...,embed=True)):
    """Correct what was heard: [{from, to, was, text}]. Without text a line is not shown. One step to undo."""
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx); s=next((s for s in ctx["scenes"] if s["id"]==scene),None)
        if not s: raise HTTPException(404,"This scene does not exist any more.")
        try: captions.correct(ctx,s,[{"from":l.start,"to":l.to,"was":l.was,"text":l.text} for l in lines])
        except ValueError: raise HTTPException(409,"These words have changed meanwhile. Open them again.")
        film.save(ctx)
    return shown(ctx,was)

@router.post("/film/{fid}/improve")
def film_improve(fid:str, scene:str=Body(...,embed=True)):
    """Measure the sound and the picture of a video of the user's own: a job whose result is {findings: [{id, kind, part, how_bad, sure, why, settings}], on, strength}. part: sound or picture; how_bad: 0-1; from
    sure .7 on it is worth mending without looking first; settings.can is false when this computer cannot. on: what is mended now. POST /film/{fid}/improve/apply mends."""
    idle(fid); ctx=get_film(fid); own_video(ctx,scene)
    def work(j): j["step"]="Listening and looking"; return improve.measure(ctx,scene)
    return start_job(uuid.uuid4().hex[:12],work)
@router.post("/film/{fid}/improve/apply")
def film_improve_apply(fid:str, scene:str=Body(...), kinds:list[str]=Body(...), strength:float=Body(.7)):
    """Mend these kinds, in every piece of the same recording; none: the user's own file again, which is never changed. A job like a render, one step to undo. strength: 0.1-1."""
    if unknown:=set(kinds)-{*improve.SOUND,*improve.PICTURE}: raise HTTPException(400,f"There is nothing called “{sorted(unknown)[0][:40]}”.")
    if not .1<=strength<=1: raise HTTPException(400,"strength: 0.1 to 1.")
    with film.lock:
        idle(fid); ctx=get_film(fid); own_video(ctx,scene); was=film.snapshot(ctx)
        def work(j): improve.apply(j,ctx,scene,kinds,strength); P.check_stop(); film.save(ctx)
        film_job(ctx,work,["improve/apply",{"scene":scene,"kinds":kinds,"strength":strength}],what="improve",scene=scene)
    return shown(ctx,was)
def own_video(ctx, sid):
    s=next((s for s in ctx["scenes"] if s["id"]==sid),None)
    if not s: raise HTTPException(404,"This scene does not exist any more.")
    try: improve.mine(ctx,sid)
    except ValueError as e: raise HTTPException(400,str(e))

@router.get("/film/{fid}/text/{part}.jpg")
def film_text(fid:str, part:str):
    if part not in ("caption","title","card"): raise HTTPException(404,"not found")
    return Response(film.sample(get_film(fid),part),media_type="image/jpeg")

@router.get("/film/{fid}/subtitles.srt")
def film_subtitles(fid:str, lang:str=""):
    """What is said in the finished film, as its captions have it, or in one of the languages that the film names under subtitles."""
    ctx=get_film(fid); said=film.subtitles(ctx).get(lang) if lang else ctx.get("said") or []
    if said is None: raise HTTPException(404,"There are no subtitles in this language yet.")
    return Response(titles.srt(said),media_type="application/x-subrip")
@router.post("/film/{fid}/subtitles")
def film_translate_subtitles(fid:str, langs:list[str]=Body(...,embed=True)):
    """Subtitles of the finished film in more languages. What it says and shows stays as it is."""
    with film.lock:
        idle(fid); ctx=get_film(fid)
        if not langs or not {*langs}<={*LANG_NAMES}: raise HTTPException(400,"unknown language")
        have=film.subtitles(ctx); words=film.spoken_words(ctx)[1]
        if not have: raise HTTPException(400,"Nobody speaks in this film, or it is not rendered yet.")
        def work(j):
            for lang in dict.fromkeys(langs):
                if lang not in have: P.check_stop(); film.translated(j,ctx,words,lang)
        film_job(ctx, work, ["subtitles",{"langs":langs}], what="export")
    return show(ctx)

@router.post("/film/{fid}/voice")
def film_voice(fid:str, file:str=Body(...), member:str=Body("")):
    """Give the narrator, or a cast member, a voice that was tried out (see /voice/try)."""
    src=OUTDIR/file
    if not re.fullmatch(r"try_[0-9a-f]{12}\.wav",file) or not src.is_file(): raise HTTPException(404,"This voice is not there any more. Try it out once more.")
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx); dst=OUTDIR/f"{fid}_{uuid.uuid4().hex[:6]}_voice.wav"; shutil.copy(src,dst)
        try: film.attach(ctx,"voice",member,{"wav":dst.name,"name":"Designed voice","sec":P.ff_dur(dst)})
        except KeyError: dst.unlink(); raise HTTPException(404,"This cast member does not exist any more.")
        film.save(ctx)
    return shown(ctx,was)

@router.post("/film/{fid}/keep")
def film_keep(fid:str, member:str=Body(""), name:str=Body("")):
    """Save a cast member, or the narrator's voice, in the library."""
    with film.lock:
        idle(fid); ctx=get_film(fid); from_library(library.from_film,ctx,member,name); film.save(ctx)
    return show(ctx)

@router.post("/film/{fid}/bring")
def film_bring(fid:str, entry:str=Body(...), member:str=Body(""), voice:bool=Body(False)):
    """Put someone or something from the library in the film; see library.to_film."""
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx); from_library(library.to_film,ctx,entry,member,voice); film.save(ctx)
    return shown(ctx,was)

@router.post("/film/{fid}/looks")
def film_looks(fid:str, member:str=Body(...,embed=True)):
    """Take over the looks that a cast member has in the library now; see library.looks_to_film."""
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx); from_library(library.looks_to_film,ctx,member); film.save(ctx)
    return shown(ctx,was)

@router.get("/film/{fid}/newer")
def film_newer(fid:str):
    """Who of the cast is newer in the library; see library.all_newer. Nothing changes by itself."""
    return {"items":library.all_newer(get_film(fid))}
@router.post("/film/{fid}/newer")
def film_take_newer(fid:str, member:str=Body(...), take:bool=Body(...)):
    """Take over what is newer in the library, or leave the film as it is; then it is not said again until the library changes once more."""
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx); from_library(library.take_newer if take else library.leave_newer,ctx,member); film.save(ctx)
    return shown(ctx,was)

@router.post("/film/{fid}/brand")
def film_brand(fid:str, brand:str=Body(...,embed=True)):
    """Dress a film in a brand; see brands.on_film."""
    with film.lock:
        idle(fid); ctx=get_film(fid); was=film.snapshot(ctx); from_library(lambda: brands.on_film(ctx,brands.get(brand))); film.save(ctx)
    return shown(ctx,was)
