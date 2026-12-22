"""Slate Studio — HTTP layer: FastAPI app, the job queue and endpoints.
Film projects in film.py, media engine in pipeline.py, planning in planner.py, verification in reviewer.py, config in config.py."""
import sys, os, json, re, shutil, uuid, threading, traceback, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I/embedded python: script dir not on sys.path
from concurrent.futures import ThreadPoolExecutor
import film, planner, reviewer
import models as M
import pipeline as P
from config import *
from fastapi import FastAPI, Form, Body, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI(); JOBS = {}

@app.middleware("http")
async def same_origin_only(request, call_next):
    # any web page can POST a form to 127.0.0.1; only our own page may start renders or updates
    origin=request.headers.get("origin")
    if request.method!="GET" and origin and origin.split("://",1)[-1]!=request.headers.get("host"):
        return JSONResponse({"error":"cross-site request refused"},status_code=403)
    r=await call_next(request)
    if request.url.path.startswith("/static/"): r.headers["Cache-Control"]="no-cache"  # an update must reach the browser
    return r
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1","localhost"])  # blocks DNS rebinding
app.mount("/static", StaticFiles(directory=FRONTEND))

# ================= JOBS (one at a time: there is one GPU) =================
GPU = threading.Lock()
def running(jid): j=JOBS.get(jid); return j if j and j["status"]=="running" else None

def start_job(jid, fn, failed=lambda msg:None, done=lambda:None, **extra):
    j=JOBS[jid]={"status":"running","step":"Waiting for the current job to finish","result":None,"error":None,"active":False,"cancel":False,**extra}
    def work():
        with GPU:
            P.STOP.clear(); j["active"]=True
            try:
                if j["cancel"]: raise P.Cancelled()
                j["step"]="Starting"; j["result"]=fn(j); j["status"]="done"
            except P.Cancelled: j["status"]="cancelled"
            except Exception as e:
                traceback.print_exc(); j["error"]=str(e)[:600] or repr(e); failed(j["error"]); j["status"]="error"
            finally: j["active"]=False; done()
    threading.Thread(target=work,daemon=True).start()
    return {"job_id":jid}

@app.post("/cancel/{jid}")
def cancel(jid:str):
    j=running(jid)
    if j:
        j["cancel"]=True; j["step"]="Stopping"
        if j["active"]: P.STOP.set()
    return {"ok":bool(j)}

@app.get("/status/{jid}")
def status(jid:str): return JOBS.get(jid) or {"status":"unknown"}

def receive(file, tag):
    raw=OUTDIR/f"{tag}_{uuid.uuid4().hex[:6]}_upload"
    with raw.open("wb") as f: shutil.copyfileobj(file.file,f)
    return raw

# ================= QUICK CREATE (video / image / music) =================
def run_job(j, jid, p):
    src=p["src"]
    if p["imgmodel"]=="auto" and (p["kind"]=="image" or p["kind"]=="video" and not src):  # AI picks the image model from the topic
        j["step"]="Choosing an image model"; p["imgmodel"]=planner.pick_model(p["topic"], P.image_models(p["lora"]))
    if p["kind"]=="music":
        j["step"]="Remixing your music" if src else "Composing music"; args=[]
        if src: args=[P.own_sound(src,OUTDIR/f"{jid}_song.wav",p["musicseconds"],loop=True),p["change"]]
        a=P.g_music(p["musicstyle"] or p["topic"], p["musicseconds"], *args); dst=OUTDIR/f"{jid}{a.suffix}"; shutil.copy(a,dst)
    elif p["kind"]=="image":
        j["step"]=f"Drawing with {p['imgmodel']}"
        imgs=P.swarm_gen({"images":1,"prompt":p["topic"]+P.trigger(p["lora"]),**P.base_params(p["imgmodel"],p["w"],p["h"],p["lora"]),**(P.redraw_params(src,p["w"],p["h"],p["change"]) if src else {})})
        dst=P.swarm_file(imgs[-1],OUTDIR/f"{jid}.png")
    else:
        w,h=p["w"],p["h"]; frames=int(p["seconds"]*16)+1; m=MOTIONS.get(p["motion"],""); bp=p["topic"]+(f", {m}" if m else "")
        voice=sfx=music=None; tmp=[]; clip=src and P.probe(src)[0]=="video"
        if p["voicetext"].strip():
            j["step"]="Recording narration"; voice=P.g_voice(p["voicetext"],p["lang"],p["voice"]); tmp.append(voice)
            frames=max(frames, int((P.ff_dur(voice)+0.5)*16)+2)  # the picture must cover the narration
        if clip:  # the user's video is kept; it gets the sound asked for
            j["step"]="Fitting your video"; video=P.own_clip(src,w,h,OUTDIR/f"{jid}_raw.mp4",P.ff_dur(voice)+0.5 if voice else 0)
            if P.probe(src)[1] and not p["sfx"]: sfx=P.own_sound(src,OUTDIR/f"{jid}_sound.wav")
        else:
            if src: start=P.to_input(P.own_photo(src,OUTDIR/f"{jid}_start.png"),jid)
            else: j["step"]="Drawing the first image"; start=P.swarm_first_frame(bp,p["imgmodel"],w,h,jid,p["lora"])
            video=P.render_one_scene(bp,frames,start,w,h,f"{jid}_raw",lambda part:j.__setitem__("step","Animating"+(f", {part}" if part else "")))
        dur=P.ff_dur(video); tmp.append(video)
        if p["sfx"]: j["step"]="Making sound effects"; sfx=P.g_sfx(video,p["topic"],dur)
        if p["music"]: j["step"]="Composing music"; music=P.g_music(p["musicstyle"] or p["topic"],dur)
        j["step"]="Mixing the sound"; mixed=P.master_mix(video,voice,music,sfx,OUTDIR/f"{jid}_mixed.mp4"); tmp.append(mixed)
        dst=OUTDIR/f"{jid}.mp4"
        if p["upscale"]!="None": j["step"]=f"Upscaling to {p['upscale']}"; P.upscale_video(mixed,dst,2160 if p["upscale"]=="4K" else 1080)
        else: shutil.copy(mixed,dst)
        for f in tmp: f.unlink(missing_ok=True)
    (OUTDIR/f"{jid}.json").write_text(json.dumps({"title":p["topic"][:200]}),encoding="utf-8")
    return dst.name

@app.post("/generate")
def generate(kind:str=Form("video"),topic:str=Form(...),motion:str=Form("Static (none)"),seconds:float=Form(5),imgmodel:str=Form("auto"),lora:str=Form(""),
    sfx:bool=Form(False),music:bool=Form(False),musicstyle:str=Form(""),voicetext:str=Form(""),lang:str=Form("en"),voice:str=Form(""),
    musicseconds:float=Form(30),fmt:str=Form("Square 1:1 (640²)"),cw:int=Form(0),ch:int=Form(0),upscale:str=Form("None"),
    file:UploadFile=File(None),change:float=Form(0.5)):
    """file: the user's own picture (image, video), video (video) or song (music) to start from; change: how far a redraw or remix may go."""
    jid=uuid.uuid4().hex[:12]; w,h=P.resolve_fmt(fmt,cw,ch); src=None
    if file and file.filename:
        src=receive(file,jid)
        try: got,sound=P.probe(src)
        except RuntimeError: got=sound=None
        if not (sound if kind=="music" else got=="image" or kind=="video" and got=="video"):
            src.unlink(); raise HTTPException(400,f"This file is not {'music' if kind=='music' else 'a picture' if kind=='image' else 'a picture or video'} Slate can read.")
    p=dict(kind=kind,topic=topic,motion=motion,seconds=max(1,min(60,seconds)),imgmodel=imgmodel,lora=lora,sfx=sfx,music=music,musicstyle=musicstyle,
        voicetext=voicetext,lang=lang,voice=voice,musicseconds=max(5,min(240,musicseconds)),w=w,h=h,upscale=upscale,src=src,change=max(0.05,min(1,change)))
    def clean():
        for f in OUTDIR.glob(f"{jid}_*"): f.unlink(missing_ok=True)  # the upload and what was made from it, also after a stop
    return start_job(jid, lambda j: run_job(j,jid,p), done=clean)

# ================= OUTPUT FILES =================
KINDS = {"mp4":"video","webm":"video","wav":"audio","flac":"audio","mp3":"audio","png":"image","jpg":"image","jpeg":"image","webp":"image"}

@app.get("/outputs/{name}")
def out(name:str):
    f=(OUTDIR/name).resolve()  # "..\x" escapes the folder on Windows
    return FileResponse(f) if f.parent==OUTDIR.resolve() and f.is_file() else JSONResponse({"error":"not found"},status_code=404)

@app.get("/gallery")
def gallery():
    """Quick-create outputs (id.ext), newest first. Films have their own list."""
    items=[]
    for f in sorted(OUTDIR.glob("*.*"), key=lambda p:p.stat().st_mtime, reverse=True):
        t=KINDS.get(f.suffix.lower()[1:])
        if t and re.fullmatch("[0-9a-f]{12}",f.stem) and not film.manifest(f.stem).exists():
            try: title=json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))["title"]
            except (OSError,ValueError,KeyError): title=""  # made before titles were saved
            items.append({"id":f.stem,"file":f.name,"type":t,"title":title})
    return {"items":items}

@app.delete("/item/{id}")
def delete_item(id:str):
    """Delete a film or a quick-create output with every file made for it."""
    if not re.fullmatch("[0-9a-f]{12}",id): raise HTTPException(400,"bad id")
    if running(id): raise HTTPException(409,"Stop the render first.")
    left=0
    for f in OUTDIR.glob(f"{id}*"):
        try: f.unlink()
        except OSError: left+=1  # open in a player
    return {"ok":not left,"left":left}

# ================= FILMS =================
def get_film(fid):
    try: ctx=film.load(fid)
    except ValueError: ctx=None
    if not ctx: raise HTTPException(404,"This film does not exist any more.")
    return ctx
def show(ctx): return film.view(ctx, running(ctx["fid"]))
def idle(fid):
    if running(fid): raise HTTPException(409,"This film is rendering. Stop it first, or wait until it is done.")

@app.get("/films")
def films(): return {"items":[film.card(c, running(c["fid"])) for c in film.all_films() if c]}

@app.post("/film")
def film_create(synopsis:str=Body(""), mode:str=Body("film"), cta:str=Body(""), scenes:int=Body(4), settings:dict=Body({}), blank:bool=Body(False)):
    """Start a film project: the AI writes the storyboard from the synopsis, or it starts with one empty scene."""
    if blank: plan={"scenes":[{}]}
    else:
        if not synopsis.strip(): raise HTTPException(400,"Describe the film first.")
        ln=LANG_NAMES.get(settings.get("lang"),"English"); n=max(1,min(MAX_SCENES,scenes))
        plan=planner.plan_ad(synopsis,n,ln,cta) if mode=="ad" else planner.plan_film(synopsis,n,ln)
        if not plan: raise HTTPException(502,"The writer (Ollama) did not answer with a storyboard. Check that Ollama is running, or start with a blank storyboard.")
    try: ctx=film.create(synopsis.strip(), mode, cta, settings, plan)
    except (ValueError,TypeError) as e: raise HTTPException(400,f"bad settings: {e}")
    film.save(ctx); return show(ctx)

@app.get("/film/{fid}")
def film_get(fid:str):
    j=running(fid)  # before the film is read: a job that ends in between would show the film from before its last step
    return film.view(get_film(fid), j)

@app.post("/film/{fid}")
def film_edit(fid:str, edit:dict=Body(...)):
    with film.lock:
        idle(fid); ctx=get_film(fid)
        try: film.edit(ctx, edit)
        except (ValueError,TypeError,AttributeError) as e: raise HTTPException(400,f"bad edit: {e}")
        film.save(ctx)
    return show(ctx)

@app.post("/film/{fid}/render")
def film_render(fid:str, what:str=Body("film"), scene:str=Body("")):
    """what: film (everything missing or edited, then the mix), take / animate / image (one scene), rest (it and the scenes that continue its shot), stills (preview images)."""
    with film.lock:
        idle(fid); ctx=get_film(fid)
        if what not in ("film","stills","take","animate","image","rest"): raise HTTPException(400,"unknown render")
        if what in ("film","stills"): todo=ctx["scenes"]
        else: todo=[s for s in ctx["scenes"] if s["id"]==scene]
        if not todo: raise HTTPException(400,"There is no scene to render.")
        for i,s in enumerate(ctx["scenes"]):
            if s in todo and not (s["visual"] or s["own"] and what!="image" or what in ("film","stills") and (film.own_take(s) or film.take(ctx,s))): raise HTTPException(400,f"Scene {i+1} has no description yet.")
        ctx["error"]=None; film.save(ctx)
        def failed(msg):
            c=film.load(fid); c["error"]=msg; film.save(c)
        start_job(fid, lambda j: film.render(j,ctx,what,scene), failed, what=what, scene=scene or None)
    return show(ctx)

@app.post("/film/{fid}/upload")
def film_upload(fid:str, file:UploadFile=File(...), use:str=Form("picture"), scene:str=Form("")):
    """The user's own file. use: picture (or video) or recording for a scene, music or voice (a sample of the narrator) for the film."""
    if use not in ("picture","recording","music","voice"): raise HTTPException(400,"unknown use")
    idle(fid); ctx=get_film(fid); raw=receive(file,fid)
    try: new=film.prepare(ctx,use,raw,file.filename)
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: print("upload:",e); raise HTTPException(400,"Slate cannot read this file. Save it as JPG, PNG, MP4, MP3 or WAV and try again.")
    finally: raw.unlink(missing_ok=True)
    with film.lock:
        idle(fid); ctx=get_film(fid)
        try: film.attach(ctx,use,scene,new)
        except KeyError: raise HTTPException(404,"This scene does not exist any more.")
        film.save(ctx)
    return show(ctx)

# ================= APP =================
@app.get("/", response_class=HTMLResponse)
def index(): return INDEX_HTML.read_text(encoding="utf-8")

def voices():
    try: return [{"id":v["id"],"name":v["name"]} for v in P.jget(VOICE+"/profiles",timeout=5)]
    except Exception: return []  # voice engine not up (yet): the default voice still works

@app.get("/options")
def options():
    return {"motions":list(MOTIONS),"cameras":list(MOTION_EN),"formats":[{"name":k,"w":w,"h":h} for k,(w,h) in FORMATS.items()],
            "upscales":["None","1080p","4K"],"langs":LANG_NAMES,"defaults":film.DEFAULTS,"max_scenes":MAX_SCENES}

@app.get("/models")
def models():  # asks the engines: slow while they start
    try: loras=P.loras()
    except Exception: loras=[]
    return {"image_models":P.image_models(),"loras":loras,"voices":voices()}

@app.post("/refresh")
def refresh():
    """Rescan models (so newly added ones show up)."""
    try:
        P.jpost(SWARM+"/API/TriggerRefresh",{"session_id":P.jpost(SWARM+"/API/GetNewSession",{})["session_id"]})
        return {"ok":True}
    except Exception as e: return {"ok":False,"error":str(e)[:200]}

M.busy=lambda: any(j["status"]=="running" for j in list(JOBS.values())); M.arrived=refresh

def ask_site(fn, *args):
    """Call a function that asks Civitai or Hugging Face; what goes wrong there reaches the user in words."""
    try: return fn(*args)
    except M.Problem as e: raise HTTPException(400,str(e))
    except urllib.error.HTTPError as e:
        raise HTTPException(502,"The site refused your API key. Check it, or clear it to go on without one." if e.code in (401,403) else f"The site answered with an error ({e.code}). Try again in a minute.")
    except OSError: raise HTTPException(502,"The site did not answer. Check your internet connection.")

@app.get("/models/installed")
def models_installed(): return M.installed()
@app.get("/models/search")
def models_search(site:str="civitai", q:str="", kind:str="picture", base:str="", cursor:str=""): return ask_site(M.search,site,q.strip()[:200],kind,base,cursor)
@app.get("/models/files")
def models_files(repo:str): return {"files":ask_site(M.hugging_files,repo)}
@app.get("/models/downloads")
def models_downloads(): return M.downloads()
@app.post("/models/download")
def models_download(site:str=Body(...), id:str|int=Body(...), file:str=Body("")): return ask_site(M.download,site,id,file)
@app.post("/models/stop/{did}")
def models_stop(did:str): M.stop(did); return M.downloads()
@app.post("/models/again/{did}")
def models_again(did:str): M.again(did); return M.downloads()
@app.post("/models/delete")
def models_delete(path:str=Body(...,embed=True)): ask_site(M.delete,path); refresh(); return M.installed()
@app.post("/models/keys")
def models_keys(keys:dict=Body(...)): M.set_keys(keys); return M.has_keys()

@app.post("/update")
def update():
    """Update backend components: SwarmUI (UpdateAndRestart) + ComfyUI. SwarmUI restarts."""
    if any(j["status"]=="running" for j in JOBS.values()): raise HTTPException(409,"A render is running. Update when it is done.")
    def work():
        try: P.jpost(SWARM+"/API/UpdateAndRestart",{"session_id":P.jpost(SWARM+"/API/GetNewSession",{})["session_id"],"updateComfy":True},timeout=600)
        except Exception as e: print("update:", repr(e)[:300])
    threading.Thread(target=work,daemon=True).start()
    return {"ok":True}

@app.get("/health")
def health():
    def ok(u):
        try: urllib.request.urlopen(u,timeout=3); return True
        except Exception: return False
    with ThreadPoolExecutor(3) as ex:  # a dead port takes seconds to refuse on Windows
        return dict(zip(("engine","voice","writer"), ex.map(ok,(COMFY+"/system_stats",VOICE+"/.well-known/voicestudio-speech",planner.LLM_BASE+"/models"))))

if __name__=="__main__":
    import uvicorn; uvicorn.run(app,host="127.0.0.1",port=7860)
