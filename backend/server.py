"""Slate Studio — HTTP layer: FastAPI app, the job queue and endpoints.
Film projects in film.py, media engine in pipeline.py, planning in planner.py, verification in reviewer.py, starting the engines in engines.py, config in config.py."""
import base64, copy, sys, os, json, mimetypes, re, shutil, subprocess, uuid, threading, time, traceback, urllib.error, webbrowser
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I/embedded python: script dir not on sys.path
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote
import api, brands, draw, dub, engines, export, film, filmfile, flow, fresh, help, library, logo, planner, posed, poster, presets, report, reviewer, setup, solid, stage, titles, trash, writer
import models as M
import pipeline as P
from config import *
import cv2, numpy as np, psutil
from fastapi import FastAPI, Form, Body, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI(); JOBS = {}
mimetypes.add_type("model/gltf-binary",".glb")

@app.middleware("http")
async def same_origin_only(request, call_next):
    # any web page can POST a form to 127.0.0.1; only our own page may start renders or updates
    origin=request.headers.get("origin")
    if request.method!="GET" and origin and origin.split("://",1)[-1]!=request.headers.get("host"):
        return api.problem(403,"cross-site request refused") if request.scope["path"].startswith(api.ROOT+"/") else JSONResponse({"error":"cross-site request refused"},status_code=403)
    r=await call_next(request)
    if request.url.path.startswith("/static/"): r.headers["Cache-Control"]="no-cache"  # an update must reach the browser
    return r
app.add_middleware(api.Gate)  # the last one added is the first that sees a request
app.mount("/static", StaticFiles(directory=FRONTEND))

# ================= JOBS (one at a time: there is one GPU) =================
GPU = threading.Lock()
def running(jid): j=JOBS.get(jid); return j if j and j["status"]=="running" else None

def watch_memory(j, every=1):
    """Makes room when the computer is about to run out of memory, and stops the job when that does not help: a full memory freezes the whole computer."""
    low=0; step=""
    while j["active"]:
        low=low+1 if psutil.virtual_memory().available<MIN_FREE_RAM else 0
        if step and not P.LOW.is_set():
            if j["step"]==ROOM: j["step"]=step  # not when the user has cancelled it
            step=""
        if low>=(45 if step else 3):  # ComfyUI needs some seconds to stop and to give its memory back
            if not P.YIELDS.is_set(): j["step"]=step or j["step"]; j["starved"]=True; P.STOP.set(); return
            P.YIELDS.clear(); P.LOW.set(); step=j["step"]; j["step"]=ROOM
        time.sleep(every)
ROOM="Low on memory: making room, then going on"

def hungry():
    """The other programs that use the most memory, as a sentence."""
    ours={os.getpid(),*(p.pid for p in engines.children(psutil.Process()))}; use={}
    for p in psutil.process_iter(["name","memory_info"]):
        name=(p.info["name"] or "").removesuffix(".exe"); m=p.info["memory_info"]
        if m and p.pid not in ours and not re.match("python|svchost|system|memory compression|memcompression",name,re.I): use[name]=use.get(name,0)+getattr(m,"private",m.rss)
    top=[f"{n[:1].upper()+n[1:]} ({b/2**30:.0f} GB)" for n,b in sorted(use.items(),key=lambda x:-x[1])[:2] if b>2**30]
    return f" Most of the rest is used by {' and '.join(top)}." if top else ""

def start_job(jid, fn, failed=lambda msg:None, done=lambda:None, **extra):
    j=JOBS[jid]={"status":"running","step":"Waiting for the current job to finish","result":None,"error":None,"active":False,"cancel":False,"at":time.time(),**extra}
    def work():
        end="error"
        with GPU:
            P.STOP.clear(); j["active"]=True; threading.Thread(target=watch_memory,args=(j,),daemon=True).start()
            try:
                if j["cancel"]: raise P.Cancelled()
                j["step"]="Starting"; j["result"]=fn(j); end="done"
            except P.Cancelled:
                if j.get("starved") and not j["cancel"]:
                    P.release("comfy"); j["error"]=f"Stopped at “{j['step']}”: this computer was almost out of memory.{hungry()} Close other programs, or choose a smaller format or shorter scenes, and render again. What is finished is kept."
                    failed(j["error"])
                end="error" if j["error"] else "cancelled"
            except Exception as e:
                traceback.print_exc(); j["error"]=str(e)[:600] or repr(e); failed(j["error"])
            finally:
                try:
                    if engines.watching.is_set(): engines.tidy(0)  # what is worth keeping is copied by now; tests and scripts leave the folders alone
                finally:
                    try: done()
                    finally: j["ended"]=time.time(); j["status"]=end; j["active"]=False  # last: who sees the end finds nothing half cleared away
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
    if p["imgmodel"]=="auto" and (p["kind"]=="image" and p["topic"] or p["kind"]=="video" and not src):  # AI picks the image model from the topic
        j["step"]="Choosing an image model"; p["imgmodel"]=planner.pick_model(p["topic"], P.image_models(p["lora"]))
    if p["kind"]=="music":
        j["step"]="Remixing your music" if src else "Composing music"; args=[]
        if src: args=[P.own_sound(src,OUTDIR/f"{jid}_song.wav",p["musicseconds"],loop=True),p["change"]]
        a=P.g_music(p["musicstyle"] or p["topic"], p["musicseconds"], *args, ends=True, **p["song"]); dst=OUTDIR/f"{jid}{a.suffix}"; shutil.copy(a,dst)
    elif p["kind"]=="voice":
        j["step"]="Speaking"; a=P.g_voice(p["topic"],**p["speech"]); dst=OUTDIR/f"{jid}.wav"; os.replace(a,dst)
    elif p["kind"]=="image":
        a=src and P.own_photo(src,OUTDIR/f"{jid}_start.png")
        if p["refs"]: j["step"]="Drawing from your pictures"; a=P.klein(p["scene"],[P.own_photo(f,f.with_suffix(".png")) for f in p["refs"]],p["w"],p["h"])
        elif p["topic"]: j["step"]=f"Drawing with {draw.titles().get(p['imgmodel'],p['imgmodel'])}"; a=P.picture(p["scene"],p["imgmodel"],p["w"],p["h"],p["lora"],src=a,change=p["change"])
        dst=OUTDIR/f"{jid}{'.png' if p['cutout'] else a.suffix}"
        if p["cutout"]: j["step"]="Removing the background"; P.cutout(a,dst)
        else: shutil.copy(a,dst)
    else:
        w,h,fps=p["w"],p["h"],p["fps"]; rate=base_rate(fps); frames=int(p["seconds"]*rate)+1; bp=MOTION_EN[p["motion"]]+" "+p["scene"]
        voice=sfx=music=None; tmp=[]; clip=src and P.probe(src)[0]=="video"
        if p["voicetext"].strip():
            j["step"]="Recording narration"; voice=P.g_voice(p["voicetext"],**p["speech"]); tmp.append(voice)
            frames=max(frames, int((P.ff_dur(voice)+0.5)*rate)+2)  # the picture must cover the narration
        if clip:  # the user's video is kept; it gets the sound asked for
            j["step"]="Fitting your video"; video=P.own_clip(src,w,h,OUTDIR/f"{jid}_raw.mp4",P.ff_dur(voice)+0.5 if voice else 0,fps)
            if p["restyle"]:
                j["step"]="Changing your video"; words=P.in_english(p["restyle"]); tmp.append(video)
                video=P.change(video,words,OUTDIR/f"{jid}_changed.mp4",fps,[P.own_photo(f,f.with_suffix(".png")) for f in p["refs"]],lambda part:j.__setitem__("step","Changing your video"+(f", {part}" if part else "")))
            if P.probe(src)[1] and not p["sfx"]: sfx=P.own_sound(src,OUTDIR/f"{jid}_sound.wav")
        else:
            if src: start=P.to_input(P.own_photo(src,OUTDIR/f"{jid}_start.png"),jid)
            else: j["step"]="Drawing the first image"; start=P.first_frame(p["scene"],p["imgmodel"],w,h,jid,p["lora"])
            if voice and p["lips"]:
                j["step"]="Animating, the lips follow the voice"; video=P.talk(start,voice,f'{p["topic"]}. The person speaks, the lips clearly forming the words: "{p["voicetext"]}"',p["seconds"],w,h,OUTDIR/f"{jid}_raw.mp4",fps); P.glide(video,p["motion"])
                voice=P.build_track([(None,P.LEAD),(voice,P.ff_dur(video))],P.ff_dur(video),OUTDIR/f"{jid}_said.wav"); tmp.append(voice)
            else: video=P.render_one_scene(bp,frames,start,w,h,f"{jid}_raw",lambda part:j.__setitem__("step","Animating"+(f", {part}" if part else "")),fps)
            if p["motion"]=="handheld": P.handheld(video)
        if p["detail"]: tmp.append(video); video=P.detail(video,OUTDIR/f"{jid}_large.mp4",fps,lambda part:j.__setitem__("step","Drawing fine detail"+(f", {part}" if part else "")))
        dur=P.ff_dur(video); tmp.append(video)
        if p["sfx"]: j["step"]="Making sound effects"; sfx=P.g_sfx(p["topic"],dur)
        if p["music"]: j["step"]="Composing music"; music=P.g_music(p["musicstyle"] or p["topic"],dur,**p["song"])
        j["step"]="Mixing the sound"; mixed=P.master_mix(video,voice,music,sfx,OUTDIR/f"{jid}_mixed.mp4"); tmp.append(mixed)
        dst=OUTDIR/f"{jid}.mp4"
        short=film.LARGE.get(p["upscale"],0)
        if short and not (p["detail"] and short==P.LARGE): j["step"]=f"Upscaling to {p['upscale']}"; P.upscale_video(mixed,dst,short)
        else: shutil.copy(mixed,dst)
        for f in tmp: f.unlink(missing_ok=True)
    (OUTDIR/f"{jid}.json").write_text(json.dumps({"title":(p["topic"] or p["name"])[:200],"kind":p["kind"],"asked":p["asked"]}),encoding="utf-8")
    return dst.name

def speech(voice, instruct, speed, effect, seed, how):
    """The voice settings of a request, as g_voice takes them. instruct: a description of a voice; a chosen voice needs none. how: the way it speaks."""
    if effect not in ("",*VOICE_EFFECTS): raise HTTPException(400,"unknown effect")
    try: who=library.speaks(voice)
    except KeyError: raise HTTPException(404,"This voice is not in your library any more.")
    return {**who,"instruct":"" if voice else instruct.strip()[:300],"speed":0 if speed==1 else max(0.5,min(1.5,speed)),"effect_preset":effect,"seed":seed,**({"how":how} if (how:=how.strip()[:120]) else {})}

NO_CHANGE="Changing a video needs Bernini-R. You can download it on the Models page."
NO_DETAIL="Drawing fine detail needs SeedVR2. You can download it on the Models page, or enlarge without it."
@app.post("/generate")
def generate(kind:str=Form("video"),topic:str=Form(""),motion:str=Form("static"),seconds:float=Form(5),imgmodel:str=Form("auto"),lora:str=Form(""),
    sfx:bool=Form(False),music:bool=Form(False),musicstyle:str=Form(""),voicetext:str=Form(""),voice:str=Form(""),
    musicseconds:float=Form(30),fmt:str=Form("Square 1:1 (640²)"),cw:int=Form(0),ch:int=Form(0),upscale:str=Form("None"),detail:bool=Form(False),
    file:UploadFile=File(None),change:float=Form(0.5),restyle:bool=Form(False),cutout:bool=Form(False),refs:list[UploadFile]=File([]),look:str=Form(""),shot:str=Form(""),angle:str=Form(""),lens:str=Form(""),light:str=Form(""),fps:int=Form(24),lips:bool=Form(False),
    tempo:int=Form(0),key:str=Form(""),beat:str=Form("4"),lyrics:str=Form(""),lyrics_lang:str=Form("en"),instruct:str=Form(""),how:str=Form(""),speed:float=Form(1.0),effect:str=Form(""),seed:int=Form(0)):
    """file: the user's own picture (image, video), video (video) or song (music) to start from; change: how far a redraw or remix may go.
    refs: pictures to draw a new one from, or for restyle to put in the video, called image 1, image 2, ... in the topic. restyle: change the video as the topic says. kind voice: the topic is spoken.
    cutout: a picture with a clear ground; without a topic only the background of the file goes."""
    asked={k:v for k,v in locals().items() if isinstance(v,(str,int,float)) and v}|{"files":bool(file and file.filename or any(f.filename for f in refs))}  # kept with the result, so that the page can ask again with a change
    if fps not in FPS or motion not in MOTION_EN or beat not in ("2","3","4","6") or key not in ("",*KEYS): raise HTTPException(400,"unknown choice")
    cutout=cutout and kind=="image"; topic=topic.strip()
    if not (topic or cutout and file and file.filename): raise HTTPException(422,"Say in words what you want.")
    if cutout and not M.has("cutout"): raise HTTPException(400,"Removing a background needs the Cut-out models. You can download them on the Models page.")
    said=speech(voice,instruct,speed,effect,seed,how); refs=[f for f in refs if f.filename][:4]
    restyle=restyle and kind=="video"
    if restyle and not M.has("change"): raise HTTPException(400,NO_CHANGE)
    if refs and kind=="image" and not M.has("references"): raise HTTPException(400,"Drawing from pictures needs FLUX.2 klein. You can download it on the Models page.")
    if sfx and kind=="video" and not M.has("effects"): raise HTTPException(400,"Sound effects need Stable Audio 3. You can download it on the Models page.")
    if detail and upscale in film.LARGE and kind=="video" and not M.has("detail"): raise HTTPException(400,NO_DETAIL)
    if lips and not M.has("lips"): raise HTTPException(400,"Lip sync needs LTX-2. You can download it on the Models page.")
    jid=uuid.uuid4().hex[:12]; w,h=P.resolve_fmt(fmt,cw,ch); src=None
    if file and file.filename:
        src=receive(file,jid)
        try: got,sound=P.probe(src)
        except RuntimeError: got=sound=None
        if not (sound if kind=="music" else got=="image" or kind=="video" and got=="video"):
            src.unlink(); raise HTTPException(400,f"This file is not {'music' if kind=='music' else 'a picture' if kind=='image' else 'a picture or video'} Slate Studio can read.")
        if restyle and got!="video": src.unlink(); raise HTTPException(400,"Choose a video to change, not a picture.")
    elif restyle: raise HTTPException(400,"Choose the video that should be changed.")
    p=dict(asked=asked,kind=kind,topic=topic,cutout=cutout,name=Path(file.filename).stem if src else "",restyle=restyle and topic.rstrip(" .")+(f". Give the whole video this look: {LOOKS[look]}" if look in LOOKS else ""),motion=motion,seconds=max(1,min(60,seconds)),imgmodel=imgmodel,lora=lora,sfx=sfx,music=music,musicstyle=musicstyle,
        voicetext=voicetext,musicseconds=max(5,min(240,musicseconds)),w=w,h=h,upscale=upscale,detail=detail and upscale in film.LARGE and min(w,h)<P.LARGE,src=src,change=max(0.05,min(1,change)),
        fps=fps,lips=lips,scene=", ".join(x for x in (LOOKS.get(look),SHOTS.get(shot),ANGLES.get(angle),topic.rstrip(" ,"),LIGHTS.get(light),LENSES.get(lens),"on a plain light background, nothing else in the picture" if cutout else "") if x),refs=[receive(f,jid) for f in refs] if kind=="image" or restyle else [],
        song={k:v for k,v in (("tempo",tempo and max(40,min(220,tempo))),("key",key),("beat",beat if beat!="4" else ""),("lyrics",lyrics.strip()[:4000]),("language",lyrics_lang if lyrics.strip() else "")) if v},
        speech=said)
    for f in p["refs"]:
        try: ok=P.probe(f)[0]=="image"
        except RuntimeError: ok=False
        if not ok:
            for x in OUTDIR.glob(f"{jid}_*"): x.unlink(missing_ok=True)
            raise HTTPException(400,"One of these files is not a picture Slate Studio can read.")
    def clean():
        for f in OUTDIR.glob(f"{jid}_*"): f.unlink(missing_ok=True)  # the upload and what was made from it, also after a stop
    return start_job(jid, lambda j: run_job(j,jid,p), done=clean, kind=kind)

# ================= LOGOS =================
# A logo is <id>.png and <id>.svg; the note beside them holds its shapes and its layout, so it can be changed as long as it is there.
logo_lock=threading.Lock()
def keep_logo(jid, l, note):
    """Draw a logo again and write its files, the note last: what cannot be drawn (ValueError) changes nothing."""
    pic,line=logo.coded(logo.png(l)),logo.svg(l); film.put(OUTDIR/f"{jid}.svg",line.encode()); film.put(OUTDIR/f"{jid}.png",pic)
    film.put(OUTDIR/f"{jid}.json",json.dumps({**note,"title":(l["name"] or note["asked"].get("topic") or "Logo")[:200],"kind":"logo","logo":l}).encode())
def read_logo(id):
    f=inside(OUTDIR,f"{id}.json") if re.fullmatch("[0-9a-f]{12}",id) else None; note=json.loads(f.read_text(encoding="utf-8")) if f else {}
    if not note.get("logo"): raise HTTPException(404,"There is no such logo.")
    return note
def show_logo(id, l): return {"id":id,"at":(OUTDIR/f"{id}.png").stat().st_mtime,**{k:v for k,v in l.items() if k!="mark"},"mark":bool(l["mark"])}

@app.post("/logo")
def logo_new(topic:str=Form(""),name:str=Form(""),tagline:str=Form(""),mark:str=Form("Symbol"),colours:int=Form(2),hues:str=Form(""),font:str=Form("Modern"),layout:str=Form("beside"),keep:bool=Form(False),file:UploadFile=File(None)):
    """topic: what the mark shows; without it and without a file the logo is the name alone. file: the user's sketch, drawn again as a clean mark, or with keep a finished mark that is only traced."""
    asked={k:v for k,v in locals().items() if isinstance(v,(str,int)) and v}|{"files":bool(file and file.filename)}; drawn=bool(file and file.filename)
    if mark not in logo.MARKS or colours not in logo.COLOURS or font not in titles.LETTERING or layout not in logo.LAYOUTS: raise HTTPException(400,"unknown choice")
    if not (topic.strip() or name.strip() or drawn): raise HTTPException(400,"Say what the logo should show, or give a name.")
    if drawn and not keep and not M.has("references"): raise HTTPException(400,"Drawing your sketch again needs FLUX.2 klein. You can download it on the Models page, or keep your picture as it is.")
    try: logo.new(None,0,name,tagline,font) if name.strip() else None  # letters that the lettering lacks: now, not after the drawing
    except ValueError as e: raise HTTPException(400,str(e))
    jid=uuid.uuid4().hex[:12]; src=None
    if drawn:
        src=receive(file,jid)
        try: ok=P.probe(src)[0]=="image"
        except RuntimeError: ok=False
        if not ok: src.unlink(); raise HTTPException(400,"This file is not a picture Slate Studio can read.")
    def work(j):
        pic=src and P.own_photo(src,OUTDIR/f"{jid}_sketch.png",clear=keep); words=logo.ask(topic,mark,colours,hues.strip()[:100],bool(src))
        if not (src and keep) and (src or topic.strip()):
            j["step"]="Drawing the mark"; pic=P.klein(words,[pic] if pic else [],logo.SIDE,logo.SIDE) if M.has("references") else P.picture(words,planner.pick_model(words,P.image_models("")),logo.SIDE,logo.SIDE)
        j["step"]="Turning it into clean shapes" if pic else "Setting the letters"
        l=logo.new(pic and cv2.imdecode(np.fromfile(pic,np.uint8),cv2.IMREAD_UNCHANGED),colours,name,tagline,font,layout); keep_logo(jid,l,{"asked":asked}); return f"{jid}.png"
    def clean():
        for f in OUTDIR.glob(f"{jid}_*"): f.unlink(missing_ok=True)
    return start_job(jid,work,done=clean,kind="logo")

@app.get("/logo/{id}.zip")
def logo_kit(id:str):
    note=read_logo(id); l=note["logo"]; name=re.sub(r"[^\w -]+","",note["title"])[:40].strip() or "Logo"
    return Response(logo.kit(l),media_type="application/zip",headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(name)}.zip"})
@app.get("/logo/{id}")
def logo_show(id:str): return show_logo(id,read_logo(id)["logo"])
@app.post("/logo/{id}")
def logo_change(id:str, change:dict=Body(...)):
    """Change its words, lettering, layout or colours: whatever logo.DEFAULTS names."""
    with logo_lock:
        note=read_logo(id)
        try: l=logo.bound({**note["logo"],**{k:v for k,v in change.items() if k in logo.DEFAULTS}}); keep_logo(id,l,note)
        except (ValueError,TypeError,AttributeError) as e: raise HTTPException(400,str(e) if type(e) is ValueError else "unknown choice")
    return show_logo(id,l)
@app.get("/logo/{id}/{on}.{ext}")
def logo_file(id:str, on:str, ext:str):
    """on: colour, black or white on a clear ground; paper: in the middle of a white square (png)."""
    l=read_logo(id)["logo"]
    if ext=="svg" and on in logo.ON: return Response(logo.svg(l,on),media_type="image/svg+xml")
    if ext=="png" and on in (*logo.ON,"paper"): return Response(logo.coded(logo.paper(l) if on=="paper" else logo.png(l,on=on)),media_type="image/png")
    raise HTTPException(404,"There is no such file.")
@app.get("/lettering/{font}.svg")
def lettering(font:str, text:str=""):
    """A name in one lettering, for choosing."""
    if font not in titles.LETTERING: raise HTTPException(404,"There is no such lettering.")
    try: return Response(logo.sample(text,font),media_type="image/svg+xml",headers={"Cache-Control":"max-age=86400"})
    except ValueError as e: raise HTTPException(404,str(e))

@app.get("/lettering/{font}.ttf")
def lettering_font(font:str):
    """The font itself: the quick preview writes with it."""
    if font not in titles.LETTERING: raise HTTPException(404,"There is no such lettering.")
    return FileResponse(titles.FONTS/titles.LETTERING[font][2],media_type="font/ttf",headers={"Cache-Control":"max-age=86400"})

# ================= 3D MODELS =================
# A 3D model is <id>.glb, with a picture of it on a clear ground beside it: <id>.view.png. "yaw" in its note is the side to look at it from.
TURNS={"16:9":(1920,1080),"9:16":(1080,1920),"1:1":(1080,1080),"4:5":(1080,1350)}
def stands(f):
    """Whether what a picture shows already stands on a clear ground, so that nothing has to be cut out."""
    img=cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_UNCHANGED); return img.ndim==3 and img.shape[2]==4 and .02<(img[...,3]<128).mean()<.999

@app.post("/object")
def object_new(topic:str=Form(""),keep:bool=Form(True),label:bool=Form(False),file:UploadFile=File(None)):
    """A 3D model of one object. file: a picture of it, made into 3D as it is, or with keep off drawn first as topic says. Without a file it is drawn from topic alone.
    label: there is print on it, so the sides that the picture does not show are cleaned of garbled letters."""
    topic=topic.strip()[:2000]; mine=bool(file and file.filename); keep=keep and mine; asked={"topic":topic,"files":mine,"label":label,**({"keep":keep} if mine else {})}
    if not M.has("solid"): raise HTTPException(400,"A 3D model needs TRELLIS.2. You can download it on the Models page.")
    if not (topic or keep): raise HTTPException(400,"Say what the object is, or choose a picture of it.")
    if mine and not keep and not M.has("references"): raise HTTPException(400,"Drawing your picture again needs FLUX.2 klein. You can download it on the Models page, or use your picture as it is.")
    if label and not M.has("references"): raise HTTPException(400,"Cleaning the other sides needs FLUX.2 klein. You can download it on the Models page.")
    if not keep and not (M.has("references") or P.image_models("")): raise HTTPException(400,"No picture model is installed yet. Download one on the Models page, or use your own picture.")
    jid=uuid.uuid4().hex[:12]; pic=picture_in(file,jid,"thing") if mine else None; title=topic or Path(file.filename).stem
    def work(j):
        src=pic
        if not keep:
            j["step"]="Drawing the object"; words=f"{topic.rstrip(' .')}. One single whole object, seen from slightly above and from the front at an angle, all of it in the picture, nothing cut off. Plain light grey background, soft even light, no shadow, nothing else"
            src=P.klein(words+(". The object is the one from image 1" if mine else ""),[pic] if mine else [],1024,1024) if M.has("references") else P.picture(words,planner.pick_model(words,P.image_models("")),1024,1024)
        if not (keep and stands(src)): j["step"]="Cutting it out"; src=P.cutout(src,OUTDIR/f"{jid}_cut.png")
        j["step"]="Making it solid"; glb,view=OUTDIR/f"{jid}_made.glb",OUTDIR/f"{jid}_made.png"; solid.make(src,glb); seen=solid.dress(src,glb,label,lambda s: j.update(step=s)); yaw=-25 if seen and seen[0]<0 else 25; solid.look(glb,view,yaw); P.check_stop()
        os.replace(view,OUTDIR/f"{jid}.view.png"); film.put(OUTDIR/f"{jid}.json",json.dumps({"title":title[:200],"kind":"object","yaw":yaw,"asked":asked}).encode()); os.replace(glb,OUTDIR/f"{jid}.glb"); return f"{jid}.glb"
    return start_job(jid,work,done=lambda: swept(jid),kind="object")

@app.post("/object/{id}/turn")
def object_turn(id:str, shape:str=Form("16:9"), seconds:int=Form(6), ground:str=Form("#e8e4dc"), yaw:float=Form(None), file:UploadFile=File(None)):
    """A video in which the model turns round once. ground: the colour behind it; file: a picture behind it instead. yaw: the side it begins with."""
    glb=inside(OUTDIR,id+".glb") if re.fullmatch("[0-9a-f]{12}",id) else None
    if not glb: raise HTTPException(404,"There is no such 3D model.")
    if shape not in TURNS or not 2<=seconds<=20 or not re.fullmatch("#[0-9a-fA-F]{6}",ground) or not -360<=(yaw or 0)<=360: raise HTTPException(400,"unknown choice")
    note=about(glb); jid=uuid.uuid4().hex[:12]; w,h=TURNS[shape]; pic=picture_in(file,jid,"ground") if file and file.filename else None; yaw=note.get("yaw",25) if yaw is None else yaw
    def work(j):
        if pic: P.ff("-i",pic,"-vf",P.fill(w,h),"-frames:v","1",back:=OUTDIR/f"{jid}_back.png"); behind=cv2.imdecode(np.fromfile(back,np.uint8),cv2.IMREAD_COLOR)
        else: behind=np.full((h,w,3),[int(ground[i:i+2],16) for i in (5,3,1)],np.uint8)
        made=OUTDIR/f"{jid}_made.mp4"; solid.turn(glb,made,seconds,w,h,behind,yaw,lambda s: j.update(step=s)); P.check_stop()
        film.put(OUTDIR/f"{jid}.json",json.dumps({"title":note["title"],"kind":"video"}).encode()); os.replace(made,OUTDIR/f"{jid}.mp4"); return f"{jid}.mp4"
    return start_job(jid,work,done=lambda: swept(jid),kind="video")

# ================= WORKFLOWS FROM COMFYUI =================
def of_flow(fn, *args):
    """A function of flow.py that may have to ask ComfyUI."""
    try: return from_library(fn,*args)
    except OSError as e: print("flow:",repr(e)[:200]); raise HTTPException(409,"ComfyUI is not ready yet. It starts together with Slate Studio, so try again in a minute.")

@app.get("/flows")
def flows(): return {"items":flow.entries()}
@app.post("/flows")
def flow_add(file:UploadFile=File(...)): return {"id":of_flow(flow.add,file.file.read(flow.BIG+1),Path(file.filename or "").stem or "Workflow")}
@app.get("/flows/{id}")
def flow_show(id:str): return of_flow(flow.show,id)
@app.post("/flows/{id}")
def flow_rename(id:str, name:str=Body(...,embed=True)): from_library(flow.rename,id,name); return {"ok":True}
@app.delete("/flows/{id}")
def flow_delete(id:str): from_library(flow.delete,id); return {"ok":True}

def flow_file(file, kind, jid, label):
    """An uploaded file for a field of a workflow, as ComfyUI can read it."""
    raw=receive(file,jid); wrong=HTTPException(400,f"{label}: this file is not a {kind if kind!='model' else '3D model'} Slate Studio can read."); end=Path(file.filename or "").suffix.lower()
    if kind=="model":
        if end not in (".glb",".gltf",".obj",".fbx",".stl",".ply"): raise wrong
        return raw,end
    try: what,sound=P.probe(raw)
    except RuntimeError: raise wrong
    if kind=="picture" and what=="image": out=raw.with_suffix(".png"); P.own_photo(raw,out,clear=True); return out,""
    if kind=="video" and what=="video" or kind=="sound" and sound: return raw,end if re.fullmatch(r"\.\w{2,5}",end) else ".mp4" if kind=="video" else ".wav"
    raise wrong

@app.post("/flows/{id}/run")
def flow_run(id:str, values:str=Form("{}"), fields:list[str]=Form([]), files:list[UploadFile]=File([])):
    """values: {key: value} as JSON, for the fields that should differ from the workflow. files go into the fields that are named in the same order."""
    try: given=json.loads(values); assert isinstance(given,dict)
    except (ValueError,AssertionError,RecursionError): raise HTTPException(400,"values must be an object")
    if len(fields)!=len(files) or len(set(fields))<len(fields): raise HTTPException(400,"every file needs a field of its own")
    d=from_library(flow.get,id); said=of_flow(flow.specs,d["graph"]); form={f["key"]:f for f in flow.fields(d["graph"],said)}; jid=uuid.uuid4().hex[:12]; own={}
    from_library(flow.fill,d["graph"],said,given,dict.fromkeys(fields,""))  # what does not fit is refused before anything is read or waits
    try:
        for key,file in zip(fields,files): own[key]=flow_file(file,form[key]["kind"],jid,form[key]["label"])
    except BaseException: swept(jid); raise
    def work(j):
        j["step"]=f"Running {d['name']}"; sent={}
        for key,(f,end) in own.items(): name=f.with_name(f.name+end) if end else f; f.replace(name); sent[key]=P.to_input(name,"flow")
        graph,used=flow.fill(d["graph"],said,given,sent); P.only("flow")
        got=[f for f in P.comfy_run(graph,3600,every=True) if f.suffix[1:].lower() in KINDS or f.suffix.lower() in PLAIN]
        if not got: raise RuntimeError("The workflow has run, but it made no picture, video, sound or 3D model that Slate Studio can show.")
        got.sort(key=lambda f: ("video","model","image","audio").index(KINDS[PLAIN.get(f.suffix.lower(),f.suffix.lower())[1:]]))  # the first stands for the run
        title=next((used[k].strip() for k,f in form.items() if f["main"] and f["kind"]=="words" and used[k].strip()),"")[:200] or d["name"]; ids=[jid]+[uuid.uuid4().hex[:12] for _ in got[1:]]; names=[]
        for i,f in reversed([*zip(ids,got)]):  # so the first is the newest, also when all are written within one tick of the clock
            j["step"]="Saving the result"; P.check_stop(); end=f.suffix.lower(); note={"title":title,"asked":{"flow":id,"values":used,"files":bool(own)}}; new=OUTDIR/f"{i}{PLAIN.get(end,end)}"; part=OUTDIR/f"{jid}_{i}{new.suffix}"
            if end in PLAIN: P.ff("-i",f,part)
            else: shutil.copy(f,part)
            kind={"audio":"music","model":"object"}.get(t:=KINDS[new.suffix[1:]],t)
            if kind=="object": solid.look(part,OUTDIR/f"{jid}_seen.png",note.setdefault("yaw",25)); os.replace(OUTDIR/f"{jid}_seen.png",OUTDIR/f"{i}.view.png")
            os.utime(part,(time.time()-ids.index(i)*.05,)*2); names.insert(0,new.name); film.put(OUTDIR/f"{i}.json",json.dumps({**note,"kind":kind}).encode()); os.replace(part,new)
        film.put(OUTDIR/f"{jid}.json",json.dumps({**json.loads((OUTDIR/f"{jid}.json").read_text(encoding="utf-8")),"made":names}).encode()); return names[0]
    return start_job(jid,work,done=lambda: swept(jid),kind="flow")
PLAIN={".opus":".mp3",".mov":".mp4"}  # what not every browser plays -> what it becomes

# ================= POSTERS AND SOCIAL PICTURES =================
# A poster is a design in the note <id>.json, laid out anew in every size when it is asked for; <id>.png is its portrait. What it is made of lies beside it: <id>.picture.png, <id>.cut.png and <id>.logo.png.
poster_lock=threading.Lock(); STUFF=("picture","cut","logo")
@lru_cache(9)
def loaded(f, at): return cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_UNCHANGED)
def stuff(id): return [loaded(f,f.stat().st_mtime_ns) if (f:=OUTDIR/f"{id}.{k}.png").is_file() else None for k in STUFF]
def poster_of(id, d): pic,cut,sign=stuff(id); return {**d,"mark":poster.mark(sign) if d["logo"] and sign is not None else None},pic,cut
def keep_poster(id, d, note):
    d=poster.bound(d); full,pic,cut=poster_of(id,d); film.put(OUTDIR/f"{id}.png",logo.coded(poster.draw(full,"portrait",pic,cut)))
    film.put(OUTDIR/f"{id}.json",json.dumps({**note,"title":(" ".join(d["head"].split()) or note["asked"].get("topic") or "Poster")[:200],"kind":"poster","poster":d}).encode()); return d
def read_poster(id):
    f=inside(OUTDIR,f"{id}.json") if re.fullmatch("[0-9a-f]{12}",id) else None; note=json.loads(f.read_text(encoding="utf-8")) if f else {}
    if not note.get("poster"): raise HTTPException(404,"There is no such poster.")
    note["poster"]={**poster.DEFAULTS,**note["poster"]}; return note
def show_poster(id):
    d=read_poster(id)["poster"]; pic,cut,sign=stuff(id); a,b,c,e=poster.subject(cut)[0] if cut is not None else (.25,.25,.75,.75)
    return {"id":id,"v":(OUTDIR/f"{id}.png").stat().st_mtime,**d,"has":[k for k,x in zip(STUFF,(pic,cut,sign)) if x is not None],"focus":[(a+c)/2,(b+e)/2],"palettes":poster.palettes(cut if cut is not None else pic,sign)}
def picture_in(file, jid, tag):
    """An uploaded picture, upright, as a file of the job."""
    raw=receive(file,jid)
    try:
        if P.probe(raw)[0]=="image": return P.own_photo(raw,OUTDIR/f"{jid}_{tag}.png",clear=tag in ("logo","thing"))
    except RuntimeError: pass
    finally: raw.unlink(missing_ok=True)
    raise HTTPException(400,"This file is not a picture Slate Studio can read.")
def poster_picture(j, id, words, src, keep):
    """The picture of a poster and its cut-out. src: the user's picture, taken as it is (keep) or put into a new one."""
    pic=src
    if not (src and keep):
        j["step"]="Drawing the picture"; words=f"{words.rstrip(' .')}. One clear main subject, whole in the picture, with calm empty space around it. A clean picture without any writing"
        pic=P.klein(f"{words}. The product or person is the one from image 1, unchanged",[src],1216,1216) if src else P.picture(words,planner.pick_model(words,P.image_models("")),1216,1216)
    cut=None
    if M.has("cutout"): j["step"]="Finding the subject"; cut=P.cutout(pic,OUTDIR/f"{id}_cut.png")
    P.check_stop(); film.put(OUTDIR/f"{id}.picture.png",Path(P.own_photo(pic,OUTDIR/f"{id}_whole.png")).read_bytes())
    if cut: film.put(OUTDIR/f"{id}.cut.png",Path(cut).read_bytes())
    else: (OUTDIR/f"{id}.cut.png").unlink(missing_ok=True)
def swept(id):
    for f in OUTDIR.glob(f"{id}_*"): f.unlink(missing_ok=True)
def keep_sign(id, src): film.put(OUTDIR/f"{id}.logo.png",logo.coded(poster.cleared(cv2.imdecode(np.fromfile(src,np.uint8),cv2.IMREAD_UNCHANGED))))

@app.post("/poster")
def poster_new(topic:str=Form(""),head:str=Form(""),text:str=Form(""),call:str=Form(""),small:str=Form(""),picture:str=Form(""),style:str=Form("photo"),font:str=Form("Heavy"),keep:bool=Form(True),brand:str=Form(""),file:UploadFile=File(None),logo:UploadFile=File(None)):
    """topic: what it is for; the writer makes the words and the picture of it, unless they are given: head, text, call, small are used as they are, picture says what it shows.
    file: the user's own picture, used as it is, or with keep off put into a new one. logo: a picture of a logo.
    brand: the id of a brand; its colours and lettering come before the others, its logo when there is none here."""
    asked={k:v for k,v in locals().items() if isinstance(v,(str,int)) and v}|{"keep":keep,"files":bool(file and file.filename or logo and logo.filename)}
    own={k:v for k,v in (("head",head),("text",text),("call",call),("small",small)) if v.strip()}; topic,picture=topic.strip()[:2000],picture.strip()[:1000]; mine=bool(file and file.filename)
    if not (topic or own): raise HTTPException(400,"Say what it is for, or write the words yourself.")
    worn=from_library(brands.get,brand) if brand else None; its=worn and brands.picture(worn)
    try: d=poster.bound({**own,"style":style,"font":font})
    except ValueError as e: raise HTTPException(400,str(e))
    if style=="cut" and not M.has("cutout"): raise HTTPException(400,"Cutting out the subject needs the Cut-out models. You can download them on the Models page, or choose another style.")
    if mine and not keep and not M.has("references"): raise HTTPException(400,"Putting your picture into a new one needs FLUX.2 klein. You can download it on the Models page, or use your picture as it is.")
    draws=style!="words" and not (mine and keep)
    if draws and not (M.has("references") if mine else P.image_models("")): raise HTTPException(400,"No picture model is installed yet. Download one on the Models page, or use your own picture.")
    jid=uuid.uuid4().hex[:12]
    try: src=picture_in(file,jid,"own") if mine else None; sign=picture_in(logo,jid,"logo") if logo and logo.filename else None
    except HTTPException: swept(jid); raise
    def work(j):
        words=dict(own)
        if not own or draws and not picture:
            j["step"]="Writing the words"; P.release("comfy"); got=planner.poster("\n".join([topic,*own.values()]).strip()); asked["picture"]=picture or got["picture"]
            if not own:
                words={k:got[k] for k in poster.TEXTS}
                for f in dict.fromkeys((font,*titles.LETTERING)):  # a language whose letters the chosen lettering does not have
                    try: d.update(poster.bound({**d,**words,"font":f})); break
                    except ValueError as e: last=e
                else: raise last
        P.check_stop()
        if style!="words" or mine: poster_picture(j,jid,picture or asked.get("picture") or topic,src,keep)
        if sign: keep_sign(jid,sign)
        elif its is not None: film.put(OUTDIR/f"{jid}.logo.png",cv2.imencode(".png",its)[1].tobytes())
        j["step"]="Laying it out"; pic,cut,s=stuff(jid); d.update(brands.on_poster(d,worn) if worn else poster.palettes(cut if cut is not None else pic,s)[0]); keep_poster(jid,d,{"asked":asked}); return f"{jid}.png"
    def done():
        swept(jid)
        if not (OUTDIR/f"{jid}.json").is_file():  # stopped or failed: nothing that belongs to no poster stays
            for f in OUTDIR.glob(f"{jid}.*"): f.unlink(missing_ok=True)
    return start_job(jid,work,done=done,kind="poster")

@app.post("/poster/{id}/picture")
def poster_redraw(id:str, picture:str=Form(""), keep:bool=Form(True), file:UploadFile=File(None)):
    """Give a poster another picture: from words, the user's own, or the user's own put into a new one."""
    note=read_poster(id); mine=bool(file and file.filename)
    if running(id): raise HTTPException(409,"This poster is being worked on.")
    if not mine and not picture.strip(): raise HTTPException(400,"Say what the picture should show, or choose one.")
    if mine and not keep and not M.has("references"): raise HTTPException(400,"Putting your picture into a new one needs FLUX.2 klein. You can download it on the Models page, or use your picture as it is.")
    try: src=picture_in(file,id,"own") if mine else None
    except HTTPException: swept(id); raise
    def work(j):
        poster_picture(j,id,picture.strip()[:1000] or note["asked"].get("picture") or note["title"],src,keep); j["step"]="Laying it out"
        with poster_lock: n=read_poster(id); d=n["poster"]; n["asked"]|={"picture":picture.strip()[:1000]} if picture.strip() else {}; keep_poster(id,{**d,"at":None,"zoom":1,"style":"photo" if d["style"]=="words" else d["style"]},n)
        return f"{id}.png"
    return start_job(id,work,done=lambda: swept(id),kind="poster")

@app.post("/poster/{id}/logo")
def poster_logo(id:str, file:UploadFile=File(...)):
    read_poster(id)
    try: src=picture_in(file,id,"logo"); keep_sign(id,src)
    except RuntimeError as e: raise HTTPException(400,str(e))
    finally:
        if not running(id): swept(id)
    with poster_lock: note=read_poster(id); keep_poster(id,{**note["poster"],"logo":True},note)
    return show_poster(id)

@app.post("/poster/{id}/brand")
def poster_brand(id:str, brand:str=Body(...,embed=True)):
    """Dress a poster in a brand: its colours, lettering and logo, and its line where the small print is empty."""
    with poster_lock:
        note=read_poster(id); b=from_library(brands.get,brand); sign=brands.picture(b)
        if sign is not None: film.put(OUTDIR/f"{id}.logo.png",logo.coded(sign))
        keep_poster(id,brands.on_poster(note["poster"],b),note)
    return show_poster(id)

@app.get("/poster/{id}.zip")
def poster_kit(id:str):
    note=read_poster(id); name=re.sub(r"[^\w -]+","",note["title"])[:40].strip() or "Poster"
    return Response(poster.kit(*poster_of(id,note["poster"])),media_type="application/zip",headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(name)}.zip"})
@app.get("/poster/{id}")
def poster_show(id:str): return show_poster(id)
@app.post("/poster/{id}")
def poster_change(id:str, change:dict=Body(...)):
    """Change its words, style, lettering, colours or where the picture sits: whatever poster.DEFAULTS names."""
    with poster_lock:
        note=read_poster(id)
        try: keep_poster(id,{**note["poster"],**{k:v for k,v in change.items() if k in poster.DEFAULTS}},note)
        except (ValueError,TypeError,AttributeError) as e: raise HTTPException(400,str(e) if type(e) is ValueError else "unknown choice")
    return show_poster(id)
@app.get("/poster/{id}/{size}.{ext}")
def poster_file(id:str, size:str, ext:str, w:int=0, draft:str=""):
    """One size as png, as jpg, small with w (its width), or as a page to print (print.pdf). draft: a changed design as JSON, which is not kept."""
    d=read_poster(id)["poster"]
    if draft:
        try: d=poster.bound({**d,**{k:v for k,v in json.loads(draft).items() if k in poster.DEFAULTS}})
        except (ValueError,TypeError,AttributeError): raise HTTPException(400,"unknown choice")
    if size not in poster.SIZES or ext not in ("png","jpg","pdf") or ext=="pdf" and size!="print": raise HTTPException(404,"There is no such file.")
    full,pic,cut=poster_of(id,d); img=poster.draw(full,size,pic,cut,scale=min(1,max(64,w)/poster.SIZES[size][1]) if w else 1)
    if ext=="pdf": return Response(poster.pdf(img,595.28,841.89),media_type="application/pdf")
    return Response(logo.coded(img) if ext=="png" else cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,90])[1].tobytes(),media_type=f"image/{'png' if ext=='png' else 'jpeg'}",headers={"Cache-Control":"max-age=3600"} if w else {})

# ================= OUTPUT FILES =================
KINDS = {"mp4":"video","webm":"video","wav":"audio","flac":"audio","mp3":"audio","png":"image","jpg":"image","jpeg":"image","webp":"image","glb":"model"}

def inside(folder, name):
    """The file, when it is right in this folder (on Windows a backslash in the name escapes it), or None."""
    f=(folder/name).resolve(); return f if f.parent==folder.resolve() and f.is_file() else None

@app.get("/outputs/{name}")
def out(name:str):
    f=inside(OUTDIR,name); return FileResponse(f) if f else JSONResponse({"error":"not found"},status_code=404)

@app.get("/wave/{name}")
def wave(name:str):
    """A sound as a picture: how loud it is from beginning to end."""
    f=inside(OUTDIR,name)
    if not f or KINDS.get(f.suffix[1:])!="audio": raise HTTPException(404,"There is no such sound.")
    lines="".join(f"M{i+.5} {50-48*max(p,.03):.1f}V{50+48*max(p,.03):.1f}" for i,p in enumerate(P.peaks(f)))
    return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 100" preserveAspectRatio="none"><path d="{lines}" fill="none" stroke="#ffcb3d" stroke-width="3" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>',
                    media_type="image/svg+xml",headers={"Cache-Control":"max-age=31536000, immutable"})  # a result never changes under its name

def about(f):
    """What was asked for, from the note beside a result: title, kind and, for newer ones, the fields of the form."""
    try: d=json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError,ValueError): d={}  # made before notes were kept
    return {"title":d.get("title",""),"kind":d.get("kind") or {"audio":"voice" if f.suffix==".wav" else "music"}.get(t:=KINDS[f.suffix[1:].lower()],t),"asked":d.get("asked"),**{k:d[k] for k in ("yaw","made") if k in d}}

@app.get("/gallery")
def gallery():
    """Everything made outside a film (id.ext), newest first. Films have their own list."""
    items=[]
    for f in sorted(OUTDIR.glob("*.*"), key=lambda p:p.stat().st_mtime, reverse=True):
        t=KINDS.get(f.suffix.lower()[1:])
        if t and re.fullmatch("[0-9a-f]{12}",f.stem) and not film.manifest(f.stem).exists():
            items.append({"id":f.stem,"file":f.name,"type":t,"at":f.stat().st_mtime,**about(f)})
    return {"items":items}

@app.delete("/item/{id}")
def delete_item(id:str):
    """Delete a film or a quick-create output with every file made for it. For a month it can be brought back."""
    if not re.fullmatch("[0-9a-f]{12}",id): raise HTTPException(400,"bad id")
    if running(id): raise HTTPException(409,"Stop the render first.")
    for n in range(15):  # the browser needs a moment to let go of what it was playing
        with film.lock, dub.lock:
            if trash.put(id): return {"ok":True}
        time.sleep(.2)
    raise HTTPException(409,"It was not deleted: a file of it is open in another program.")
@app.get("/deleted")
def deleted(): return {"items":trash.items()}
@app.post("/deleted/{id}/restore")
def restore(id:str):
    if not re.fullmatch("[0-9a-f]{12}",id) or not (trash.DIR/id).is_dir(): raise HTTPException(404,"This is not there any more.")
    with film.lock, dub.lock:
        if not trash.back(id): raise HTTPException(409,"It was not restored: a file of it is open in another program.")
    return {"ok":True}
@app.delete("/deleted")
def empty(): trash.empty(); return {"ok":not trash.items()}

# ================= DUBBING =================
def get_dub(did):
    d=dub.load(did) if re.fullmatch("[0-9a-f]{12}",did) else None
    if not d: raise HTTPException(404,"This video does not exist any more.")
    return d
def dub_words(**langs):
    """Refuse a language that is not in the list, and to work without what dubbing needs."""
    for l in langs.values():
        if l and l not in LANG_NAMES: raise HTTPException(400,f"There is no language “{l}” here.")
    if not (M.has("dub") and engines.comfy_python()): raise HTTPException(400,"Slate Studio cannot listen yet. Download Dubbing on the Models page; ComfyUI is needed as well.")
    if not M.has("speech"): raise HTTPException(400,"Dubbing needs VoxCPM2 to speak. You can download it on the Models page.")
def new_dub(raw, name, to, lang, people, move=os.replace):
    """raw: the video or the recording, which goes with the dub (move) or stays where it is (a copy)."""
    try: kind,sound=P.probe(raw)
    except RuntimeError: sound=False
    if not sound or kind not in ("video","audio"): raise HTTPException(400,"Choose a video with sound or a recording: MP4, MOV, MKV, WEBM, MP3, WAV or M4A.")
    did=uuid.uuid4().hex[:12]; end=Path(name or "").suffix.lower()
    if kind=="audio":  # as FLAC it has a length, and a browser finds every second in it
        src=OUTDIR/f"{did}_source.flac"; told=P.ff("-i",raw,"-map","0:a:0","-map_metadata","-1","-sample_fmt","s16",src)
        d=dub.create(did,src,name or "Recording",to,lang,people,".wav" if re.search(r" Audio: (pcm_|flac|alac)",told.split("Output #")[0]) else ".mp3"); dub.save(d); return d
    src=OUTDIR/f"{did}_source{end if end in ('.mp4','.mov','.mkv','.webm','.avi','.m4v') else '.mp4'}"
    move(raw,src)
    try: P.ff_dur(src)
    except ValueError: whole=src.with_name(f"{did}_whole"); P.ff("-i",src,"-map","0:v:0","-map","0:a:0","-c","copy","-f","matroska",whole); os.replace(whole,src)  # a browser's recording does not say how long it is
    d=dub.create(did,src,name,to,lang,people); dub.save(d); return d
def dub_job(did, work, **extra):
    dub.change(did,lambda d: d.update(error=None))
    return start_job(did,work,lambda msg: dub.change(did,lambda d: d.update(error=msg)),**extra)

@app.get("/dubs")
def dubs(): return {"items":[{**{k:v[k] for k in ("id","title","to","src","file","sound","ready","step","error")},"lines":len(v["lines"]),"at":dub.manifest(d["id"]).stat().st_mtime} for d in dub.all_dubs() for v in (dub.view(d,running(d["id"])),)]}
@app.post("/dub")
def dub_create(file:UploadFile=File(...), to:str=Form(...), lang:str=Form(""), people:int=Form(0,ge=0,le=20), sure:bool=Form(False)):
    """Listen to a video or a recording and translate it. sure: the user says that they may use the voices."""
    if not sure: raise HTTPException(400,"Confirm first that you may use these voices.")
    if not to: raise HTTPException(400,"Choose the new language.")
    dub_words(to=to,lang=lang); raw=receive(file,"dub")
    try: d=new_dub(raw,file.filename,to,lang,people)
    finally: raw.unlink(missing_ok=True)
    dub_job(d["id"],lambda j: dub.analyse(j,d["id"])); return dub.view(d,running(d["id"]))
@app.get("/dub/{did}")
def dub_get(did:str): j=running(did); return dub.view(get_dub(did),j)
def dub_change(did, fn):
    with dub.lock:
        if running(did): raise HTTPException(409,"Slate Studio is working on this one. Stop it first, or wait until it is done.")
        d=get_dub(did)
        try: fn(d)
        except (KeyError,TypeError): raise HTTPException(400,"bad edit")
        except ValueError as e: raise HTTPException(400,str(e))
        dub.save(d)
    return dub.view(d)
@app.post("/dub/{did}")
def dub_edit(did:str, lines:list[dict]=Body([]), names:dict=Body({})): return dub_change(did,lambda d: dub.edit(d,lines,names))
@app.post("/dub/{did}/lines")
def dub_lines(did:str, what:Literal["split","join","drop","add","undo"]=Body(), line:str=Body(""), at:float=Body(0,ge=0,allow_inf_nan=False)):
    """Split, join, take out or add a line: see dub.rearrange."""
    def work(d):
        if not d["lines"] or what in ("split","join","drop") and not any(l["id"]==line for l in d["lines"]): raise ValueError("There is no such line any more.")
        dub.rearrange(d,what,line,at)
    return dub_change(did,work)
@app.get("/dub/{did}/subtitles.srt")
def dub_subtitles(did:str, of:Literal["said","text"]="said"):
    """What is said as a subtitle file: the new words, or the original ones (text)."""
    return Response(titles.srt([(l["start"],l["end"]-l["start"],l[of]) for l in get_dub(did)["lines"] if l[of]]),media_type="application/x-subrip")
@app.post("/dub/{did}/make")
def dub_make(did:str, what:str=Body("all"), line:str=Body(""), to:str=Body(""), lang:str=Body(""), people:int=Body(0,ge=0,le=20)):
    """what: all (say what is missing, then the video), say (one line again), translate (one line, or all of them, also into another language: to),
    listen (from the beginning; lang and people when Slate got them wrong)."""
    with dub.lock:
        if running(did): raise HTTPException(409,"Slate Studio is already working on this one.")
        d=get_dub(did); dub_words(to=to,lang=lang); one=next((l for l in d["lines"] if l["id"]==line),None)
        if what not in ("all","say","translate","listen"): raise HTTPException(400,"unknown work")
        if line and not one or what=="say" and not (one and one["said"]): raise HTTPException(400,"There is no line to say yet.")
        if what=="translate" and one and not one["text"]: raise HTTPException(400,"Write first what is said in the original, or write the new words yourself.")
        if what=="all" and not any(l["said"] for l in d["lines"]): raise HTTPException(400,"No line has a translation yet.")
        dub.change(did,lambda x: (x.pop("before",None),x.update(to=to if to and not one and what in ("translate","listen") else x["to"])))
        if what=="listen": dub.change(did,lambda x: x.update(lang=lang,people=people))
        dub_job(did,(lambda j: dub.analyse(j,did)) if what=="listen" else lambda j: dub.make(j,did,what,line)); return dub.view(get_dub(did),running(did))

# ================= FILMS =================
def get_film(fid):
    try: ctx=film.load(fid)
    except ValueError: ctx=None
    if not ctx: raise HTTPException(404,"This film does not exist any more.")
    return ctx
def show(ctx): return film.view(ctx, running(ctx["fid"]))
def idle(fid):
    if running(fid): raise HTTPException(409,"This film is rendering. Stop it first, or wait until it is done.")

def film_job(ctx, work, **extra):
    """Start a job of this film; if it fails, the film says why."""
    def failed(msg): c=film.load(ctx["fid"]); c.update(error=msg,failed=extra); film.save(c)
    ctx["error"]=None; film.save(ctx); start_job(ctx["fid"], work, failed, kind="film", **extra)

@app.get("/films")
def films(): return {"items":[film.card(c, running(c["fid"])) for c in film.all_films() if c]}

@app.post("/film")
def film_create(synopsis:str=Body(""), mode:str=Body("film"), cta:str=Body(""), scenes:int=Body(4), settings:dict=Body({}), style:str=Body(""), blank:bool=Body(False), brand:str=Body("")):
    """Start a film project: the AI writes the storyboard from the synopsis, or it starts with one empty scene. style: the look, when the user chose one. brand: the id of the brand it is for."""
    if not (blank or synopsis.strip()): raise HTTPException(400,"Describe the film first.")
    ctx=new_film(synopsis,mode,cta,scenes,settings,style,blank,brand=brand); film.save(ctx); return show(ctx)

def new_film(synopsis, mode, cta, scenes, settings, style, blank=False, seen=(), fid="", brand=""):
    """A film that is not saved yet. seen: what the user's pictures and videos show, see planner.plan_film. fid: its id, when it has files already."""
    lang=settings.get("lang"); voice=str(settings.get("voice") or ""); ours=voice.startswith("lib:")
    if ours: from_library(library.get,voice[4:])  # before the writer works for minutes
    if brand: from_library(brands.get,brand)
    if blank: plan={"scenes":[{}]}
    else:
        if not synopsis.strip() and lang not in LANG_NAMES: lang="en"  # there are no words whose language it could follow
        ln=LANG_NAMES.get(lang,planner.SAME); n=max(1,min(MAX_SCENES,scenes))
        talk=settings.get("dialogue") is True; plan=planner.plan_ad(synopsis,n,ln,cta,talk,seen=seen) if mode=="ad" else planner.plan_film(synopsis,n,ln,talk,seen=seen)
        if not plan: raise HTTPException(502,"The writer (Ollama) did not answer with a storyboard. Check that Ollama is running, or start with a blank storyboard.")
    if lang not in LANG_NAMES: lang=plan.get("lang") or "en"
    settings={"lyrics_lang":lang,**settings,"lang":lang}
    if style.strip(): plan["style"]=style.strip()[:4000]
    try: ctx=film.create(synopsis.strip(), mode, cta, {**settings,"voice":""} if ours else settings, plan)
    except (ValueError,TypeError) as e: raise HTTPException(400,f"bad settings: {e}")
    ctx["fid"]=fid or ctx["fid"]
    if ours: from_library(library.to_film,ctx,voice[4:],voice=True)
    if brand:
        if mode=="ad": ctx["settings"]["card"]=settings.get("card",True)
        from_library(lambda: brands.on_film(ctx,brands.get(brand)))
    return ctx

@app.post("/film/pictures")
def film_pictures(refs:list[UploadFile]=File(...), synopsis:str=Form(""), mode:str=Form("film"), cta:str=Form(""), settings:str=Form("{}"), style:str=Form(""), brand:str=Form("")):
    """Start a film from the user's own pictures and videos: a job that writes one scene for each, in this order. A video is its scene as it is. The synopsis may be empty. The result is the film's id."""
    try: settings=json.loads(settings)
    except ValueError: settings=None
    if not isinstance(settings,dict): raise HTTPException(400,"bad settings")
    if len(refs)>MAX_PICTURES: raise HTTPException(400,f"Use at most {MAX_PICTURES} pictures and videos.")
    if brand: from_library(brands.get,brand)
    fid=uuid.uuid4().hex[:12]; pics=[]
    def clean():
        if film.manifest(fid).is_file(): return
        for f in OUTDIR.glob(f"{fid}_*"): f.unlink(missing_ok=True)
    for n,file in enumerate(refs,1):
        raw=receive(file,fid)
        try:
            if P.probe(raw)[0]=="video": sec=P.ff_dur(raw); pics.append((raw,sec,[P.frame_at(raw,sec*k,raw.with_name(f"{raw.name}{i}.png")) for i,k in enumerate((.1,.5,.9))]))
            else: pics.append((None,0,[OUTDIR/film.prepare({"fid":fid},"end",raw,file.filename)["image"]])); raw.unlink()  # end: pictures only
        except (ValueError,RuntimeError) as e: print("pictures:",e)
        if len(pics)<n: clean(); raise HTTPException(400,f"Slate Studio cannot read file {n}. Save it as JPG, PNG or MP4 and try again.")
    def work(j):
        P.release("comfy"); seen=[]
        try:
            for n,(_,sec,looks) in enumerate(pics,1):
                j["step"]=f"Looking at {'video' if sec else 'picture'} {n} of {len(pics)}"; P.check_stop()
                try: seen.append((reviewer.describe(looks if sec else looks[0],"scene",True),sec))
                except OSError as e: print("describe:",e); raise RuntimeError("The scene checker (Ollama) did not answer. Check that it is running.")
            j["step"]="Writing the storyboard"
            try: ctx=new_film(synopsis.strip(),mode,cta,len(pics),settings,style,seen=seen,fid=fid,brand=brand)
            except HTTPException as e: raise RuntimeError(e.detail)
        finally: reviewer.unload()
        for n,(s,(raw,_,looks)) in enumerate(zip(ctx["scenes"],pics),1):
            if raw: P.check_stop(); j["step"]=f"Preparing video {n}"; new=film.prepare(ctx,"picture",raw,""); [f.unlink() for f in looks]
            else: new={"image":looks[0].name}
            film.attach(ctx,"picture",s["id"],new)
        P.check_stop(); film.save(ctx); return fid
    return start_job(fid,work,done=clean)

@app.post("/film/open")
def film_open(file:UploadFile=File(...)):
    """A film from a .slate file, saved here or on another computer."""
    try: return show(filmfile.unpack(file.file))
    except filmfile.Problem as e: raise HTTPException(400,str(e))

CHANGED="The film changed while it was copied. Try again."
def abroad(j, ctx, lang, new=""):
    """Copy a film with its words in another language. new: the id of the copy. Returns its id."""
    P.release("comfy"); P.release("voice")
    try: writer.translate(ctx,lang,lambda t: j.__setitem__("step",t))
    finally: reviewer.unload()
    try: return filmfile.copy(ctx,f"({LANG_NAMES[lang]})",new)
    except FileNotFoundError: raise RuntimeError(CHANGED)

@app.post("/film/{fid}/copy")
def film_copy(fid:str, lang:str=Body("",embed=True)):
    """The same film once more, with files of its own. lang: with its words in this language; the writer needs a while for that, so it is a job whose result is the copy's id."""
    if lang and lang not in LANG_NAMES: raise HTTPException(400,"unknown language")
    idle(fid); ctx=get_film(fid)
    if lang==ctx["settings"]["lang"]: lang=""
    if lang: return start_job(uuid.uuid4().hex[:12],lambda j: {"fid":abroad(j,ctx,lang),"recordings":sum(bool(film.recording(s)) for s in ctx["scenes"])})
    try: return show(get_film(filmfile.copy(ctx)))
    except filmfile.Problem as e: raise HTTPException(400,str(e))
    except FileNotFoundError: raise HTTPException(409,CHANGED)

@app.get("/film/{fid}/file")
def film_file(fid:str):
    """The whole film as one file, to keep or to open on another computer."""
    idle(fid); ctx=get_film(fid)
    return StreamingResponse(filmfile.pack(ctx),media_type="application/octet-stream",headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(re.sub(r'[^\w -]+','',ctx['title'])[:60].strip() or 'Film')}.slate"})

@app.get("/film/{fid}")
def film_get(fid:str):
    j=running(fid)  # before the film is read: a job that ends in between would show the film from before its last step
    return film.view(get_film(fid), j)

@app.post("/film/{fid}")
def film_edit(fid:str, edit:dict=Body(...)):
    with film.lock:
        idle(fid); ctx=get_film(fid)
        try: film.edit(ctx, edit)
        except (ValueError,TypeError,AttributeError,StopIteration) as e: raise HTTPException(400,f"bad edit: {e}")
        film.save(ctx)
    return show(ctx)

@app.post("/film/{fid}/render")
def film_render(fid:str, what:str=Body("film"), scene:str=Body(""), text:str=Body(""), who:list[str]=Body([])):
    """what: film (everything missing or edited, then the mix), take / animate / image (one scene), rest (it and the scenes that continue its shot), stills (preview images);
    end / voice / sound / score / cast / retouch / change: see film.render. scene: also the id of a cast member, for cast and retouch. who: the cast members change puts in the video."""
    with film.lock:
        idle(fid); ctx=get_film(fid)
        if what not in ("film","stills","take","animate","image","rest","end","voice","sound","score","cast","retouch","change","speed","fit"): raise HTTPException(400,"unknown render")
        if what in ("end","cast","retouch") and not M.has("references"): raise HTTPException(400,"This needs FLUX.2 klein. You can download it on the Models page.")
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
        if what=="voice" and not (one and film.turns(one)): raise HTTPException(400,"There is no line to say yet.")
        if what=="sound" and not (one and film.sounds(ctx,one)): raise HTTPException(400,"Say first what is heard in this scene.")
        if (what=="sound" or ctx["settings"]["sfx"] and what in ("film","take","animate","rest")) and not M.has("effects"):  # said now, not after an hour of work
            raise HTTPException(400,"Sound effects need Stable Audio 3. You can download it on the Models page, or turn the effects off under Finish.")
        if what=="film" and film.finer(ctx) and not M.has("detail"): raise HTTPException(400,NO_DETAIL)
        if what=="end" and not (one and (one["ending"] or one["stage_end"] and one["motion"]!="orbit")): raise HTTPException(400,"Describe first how the scene ends.")
        if what=="cast" and not (someone["look"] if someone else not scene and any(c["look"] for c in ctx["cast"])): raise HTTPException(400,"Describe first how they look.")
        if what in ("voice","sound","score","cast") or someone: todo=[]
        elif what in ("film","stills"): todo=ctx["scenes"]
        else: todo=[s for s in ctx["scenes"] if s["id"]==scene]
        if not todo and not (what in ("voice","sound","score","cast") or someone): raise HTTPException(400,"There is no scene to render.")
        for i,s in enumerate(ctx["scenes"]):
            if s in todo and not (s["visual"] or s["own"] and what!="image" or what in ("retouch","change") or what in ("film","stills") and (film.own_take(s) or film.take(ctx,s))): raise HTTPException(400,f"Scene {i+1} has no description yet.")
        film_job(ctx, lambda j: film.render(j,ctx,what,scene,text.strip()[:1000],who), what=what, scene=scene or None)
    return show(ctx)

@app.post("/film/{fid}/export")
def film_export(fid:str, to:str|list[str]=Body(...), look:str=Body("fill")):
    """The finished film for a video editor (to: editor, a zip) or for PLATFORMS, one or several. look: fill the frame, or fit into it."""
    to=list(dict.fromkeys([to] if isinstance(to,str) else to))
    with film.lock:
        idle(fid); ctx=get_film(fid)
        if not to or not {*to}<={"editor",*PLATFORMS} or look not in ("fill","fit"): raise HTTPException(400,"unknown export")
        if film.view(ctx)["status"]!="done": raise HTTPException(400,"The film is not up to date. Update it first.")
        film_job(ctx, lambda j: export.make(j,ctx,to,look), what="export")
    return show(ctx)

@app.post("/film/{fid}/rewrite")
def film_rewrite(fid:str, wish:str=Body(""), scene:str=Body(""), add:bool=Body(False)):
    """The writer changes a scene, adds one after it, or goes through the whole script (no scene). The film stays as it is: the UI gets what would be different."""
    idle(fid); ctx=get_film(fid); wish=wish.strip()[:1000]
    if not (wish or add): raise HTTPException(400,"Say what should change.")
    if (scene or add) and not any(s["id"]==scene for s in ctx["scenes"]): raise HTTPException(404,"This scene does not exist any more.")
    def work(j): j["step"]="Writing"; P.release("comfy"); return {"scenes":writer.rewrite(ctx,wish,scene,add)}
    return start_job(uuid.uuid4().hex[:12],work)

@app.post("/film/{fid}/upload")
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
    except RuntimeError as e: print("upload:",e); raise HTTPException(400,"Slate Studio cannot read this file. Save it as JPG, PNG, MP4, MP3 or WAV and try again.")
    finally: raw.unlink(missing_ok=True)
    with film.lock:
        idle(fid); ctx=get_film(fid)
        try: film.attach(ctx,use,scene,new,at)
        except KeyError: raise HTTPException(404,"This scene does not exist any more.")
        except ValueError as e: raise HTTPException(400,str(e))
        film.save(ctx)
    return show(ctx)

@app.get("/film/{fid}/text/{part}.jpg")
def film_text(fid:str, part:str):
    if part not in ("caption","title","card"): raise HTTPException(404,"not found")
    return Response(film.sample(get_film(fid),part),media_type="image/jpeg")

@app.get("/film/{fid}/subtitles.srt")
def film_subtitles(fid:str): return Response(titles.srt(get_film(fid).get("said") or []),media_type="application/x-subrip")

@app.post("/film/{fid}/voice")
def film_voice(fid:str, file:str=Body(...), member:str=Body("")):
    """Give the narrator, or a cast member, a voice that was tried out (see /voice/try)."""
    src=OUTDIR/file
    if not re.fullmatch(r"try_[0-9a-f]{12}\.wav",file) or not src.is_file(): raise HTTPException(404,"This voice is not there any more. Try it out once more.")
    with film.lock:
        idle(fid); ctx=get_film(fid); dst=OUTDIR/f"{fid}_{uuid.uuid4().hex[:6]}_voice.wav"; shutil.copy(src,dst)
        try: film.attach(ctx,"voice",member,{"wav":dst.name,"name":"Designed voice","sec":P.ff_dur(dst)})
        except KeyError: dst.unlink(); raise HTTPException(404,"This cast member does not exist any more.")
        film.save(ctx)
    return show(ctx)

@app.post("/voice/try")
def voice_try(text:str=Body(...), voice:str=Body(""), instruct:str=Body(""), how:str=Body(""), speed:float=Body(1.0), effect:str=Body(""), seed:int=Body(0)):
    """Say something in a voice, to hear it before it is used."""
    if not text.strip(): raise HTTPException(400,"Write something to say.")
    said=speech(voice,instruct,speed,effect,seed,how); jid=uuid.uuid4().hex[:12]
    def work(j):
        j["step"]="Speaking"; old=sorted(OUTDIR.glob("try_*.wav"),key=lambda p:p.stat().st_mtime)[:-9]
        out=P.g_voice(text[:500],**said)
        dst=OUTDIR/f"try_{jid}.wav"; os.replace(out,dst)
        for f in old: film.discard(f.name)
        return dst.name
    return start_job(jid,work)

# ================= LIBRARY =================
def from_library(fn, *args, **more):
    try: return fn(*args,**more)
    except KeyError: raise HTTPException(404,"This is not there any more.")
    except ValueError as e: raise HTTPException(400,str(e))

@app.get("/library")
def library_all(): return {"items":[library.show(e) for e in library.entries()]}

@app.post("/library")
def library_put(id:str=Form(""), kind:str=Form("person"), name:str=Form(""), look:str=Form(""), speed:float=Form(1.0), photo:UploadFile=File(None),
    recording:UploadFile=File(None), without:list[str]=Form([])):
    """Create or change an entry. without: photo and/or voice, to remove them."""
    if not name.strip(): raise HTTPException(400,"Give it a name.")
    tag=f"lib_{uuid.uuid4().hex[:12]}"; new={}
    try:
        if photo and photo.filename:
            raw=receive(photo,tag)
            if P.probe(raw)[0]!="image": raise ValueError("There is no picture in this file.")
            new.update(image=P.own_photo(raw,OUTDIR/f"{tag}.png"),own=True)
        elif "photo" in without: new.update(image=False,own=False)
        if recording and recording.filename:
            raw=receive(recording,tag)
            if not P.probe(raw)[1]: raise ValueError("There is no sound in this file.")
            wav=P.own_voice(raw,OUTDIR/f"{tag}.wav"); new.update(voice="",sample={"wav":wav,"name":recording.filename[:120],"sec":P.ff_dur(wav)})
        elif "voice" in without: new.update(voice="",sample=False)
        return library.show(from_library(library.put,id,kind=kind,name=name.strip()[:60],look=look.strip()[:1000],speed=max(0.5,min(1.5,speed)),**new))
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: print("library:",e); raise HTTPException(400,"Slate Studio cannot read this file. Save it as JPG, PNG, MP3 or WAV and try again.")
    finally:
        for f in OUTDIR.glob(f"{tag}*"): f.unlink(missing_ok=True)

@app.get("/library/{id}/{name}")
def library_file(id:str, name:str):
    f=inside(from_library(library.folder,id),name)
    if not f: raise HTTPException(404,"not found")
    return FileResponse(f)

@app.delete("/library/{id}")
def library_delete(id:str): from_library(library.delete,id); return {"ok":True}

@app.post("/film/{fid}/keep")
def film_keep(fid:str, member:str=Body(""), name:str=Body("")):
    """Save a cast member, or the narrator's voice, in the library."""
    with film.lock:
        idle(fid); ctx=get_film(fid); from_library(library.from_film,ctx,member,name); film.save(ctx)
    return show(ctx)

@app.post("/film/{fid}/bring")
def film_bring(fid:str, entry:str=Body(...), member:str=Body(""), voice:bool=Body(False)):
    """Put someone or something from the library in the film; see library.to_film."""
    with film.lock:
        idle(fid); ctx=get_film(fid); from_library(library.to_film,ctx,entry,member,voice); film.save(ctx)
    return show(ctx)

@app.post("/film/{fid}/brand")
def film_brand(fid:str, brand:str=Body(...,embed=True)):
    """Dress a film in a brand; see brands.on_film."""
    with film.lock:
        idle(fid); ctx=get_film(fid); from_library(lambda: brands.on_film(ctx,brands.get(brand))); film.save(ctx)
    return show(ctx)

# ================= BRANDS =================
@app.get("/brands")
def brands_all(): return {"items":[brands.show(b) for b in brands.entries()]}
@app.post("/brands")
def brand_new(name:str=Form(""), made:str=Form("")):
    """A new brand, empty or (made) from a logo of the Logo room, with its name, tagline and lettering."""
    note=read_logo(made) if made else None; l=note["logo"] if note else {}
    return brands.show(from_library(brands.put,"",logo.png(l,1000) if l else None,name=name or (l["name"] or note["title"] if l else ""),line=l.get("tagline"),font=l.get("font")))
@app.post("/brands/{id}")
def brand_change(id:str, change:dict=Body(...)):
    """Change its name, line, colours or lettering; {"logo": false} takes the logo away."""
    try: return brands.show(from_library(brands.put,id,False if change.get("logo") is False else None,**{k:v for k,v in change.items() if k in ("font",*brands.FIELDS,*poster.COLOURS)}))
    except (TypeError,AttributeError): raise HTTPException(400,"unknown choice")
@app.post("/brands/{id}/logo")
def brand_logo(id:str, file:UploadFile=File(...)):
    tag=uuid.uuid4().hex[:12]
    try: return brands.show(from_library(brands.put,id,cv2.imdecode(np.fromfile(picture_in(file,tag,"logo"),np.uint8),cv2.IMREAD_UNCHANGED)))
    except RuntimeError as e: raise HTTPException(400,str(e))
    finally: swept(tag)
@app.get("/brands/{id}/{name}")
def brand_file(id:str, name:str, w:int=720):
    """Its logo, or how it looks: poster.jpg or card.jpg (the end card of an ad), w pixels wide."""
    b=from_library(brands.get,id); w=max(120,min(1920,w))&~1; more={"headers":{"Cache-Control":"max-age=3600"}}
    if name=="poster.jpg": return Response(cv2.imencode(".jpg",brands.poster_sample(b,w),[cv2.IMWRITE_JPEG_QUALITY,90])[1].tobytes(),media_type="image/jpeg",**more)
    if name=="card.jpg": return Response(brands.card_sample(b,w,round(w*9/32)*2),media_type="image/jpeg",**more)
    if not (f:=inside(brands.folder(id),name)): raise HTTPException(404,"not found")
    return FileResponse(f)
@app.delete("/brands/{id}")
def brand_delete(id:str): from_library(brands.delete,id); return {"ok":True}

@app.get("/presets")
def presets_all(): return {"items":from_library(presets.entries)}

@app.post("/presets")
def presets_put(id:str=Body(""), fid:str=Body(""), name:str=Body("")):
    """Rename a preset (id), or make one from a film (fid)."""
    if id: from_library(presets.rename,id,name)
    else:
        with film.lock: ctx=get_film(fid); from_library(presets.from_film,ctx,name); film.save(ctx)
    return presets_all()

@app.delete("/presets/{id}")
def presets_delete(id:str): from_library(presets.delete,id); return {"ok":True}

@app.post("/describe")
def describe(file:str=Body(...), kind:str=Body("person")):
    """Put a picture into words. file: as the UI knows it, a name in outputs or /library/<entry>/<name>."""
    if kind not in reviewer.LOOK: raise HTTPException(400,"unknown kind")
    m=re.fullmatch("/library/([0-9a-f]{12})/([^/]+)",file); f=inside(library.folder(m[1]),m[2]) if m else inside(OUTDIR,file)
    if not f: raise HTTPException(404,"This picture is not there any more.")
    def work(j):
        j["step"]="Looking at the picture"; P.release("comfy")
        try: return reviewer.describe(f,kind)
        except OSError as e: print("describe:",e); raise RuntimeError("The scene checker (Ollama) did not answer. Check that it is running.")
    return start_job(uuid.uuid4().hex[:12],work)

# ================= HELP =================
@app.get("/help")
def help_parts(): return {"parts":help.parts()}

@app.post("/help/ask")
def help_ask(question:str=Body(...), page:str=Body("")):
    """An answer from the help: a job when the writer can write one, else at once the parts that fit, and why (busy, writer)."""
    question=question.strip()[:500]
    if not question: raise HTTPException(400,"Write your question first.")
    fits=lambda why: {"parts":help.matching(question),"why":why}
    if M.busy(): return fits("busy")  # a render keeps the graphics card and its models
    w=setup.writer()
    if not (w["running"] and w["has"]): return fits("writer")
    def work(j):
        j["step"]="Reading the help"; P.release("comfy")
        try: got=help.answer(question,page)
        except OSError as e: print("help:",e); got=None
        return got or fits("writer")
    return start_job(uuid.uuid4().hex[:12],work)

# ================= APP =================
@app.get("/", response_class=HTMLResponse)
def index(): return INDEX_HTML.read_text(encoding="utf-8")


@app.post("/stage")
def stage_preview(scene:dict=Body(...), w:int=Body(832), h:int=Body(480)):
    """How the scene's camera sees its stage at the beginning and at the end. Nothing is saved."""
    s=planner.normalize_scene(scene); s["continues"]=scene.get("continues") is True; w,h=(max(64,min(4096,x)) for x in (w,h)); out={"stage":s["stage"],"stage_end":s["stage_end"]}
    for k,there in (("start",stage.start(s)),("end",s["stage_end"])):
        if there: out[k]=stage_seen(*stage.preview(s,w,h,k=="end"))
    return out
def stage_seen(jpg, cam, outside): return {"out":outside,"image":"data:image/jpeg;base64,"+base64.b64encode(jpg).decode(),"camera":cam}

@app.post("/stage/pull")
def stage_pull(scene:dict=Body(...), w:int=Body(832), h:int=Body(480), end:bool=Body(False), id:str=Body(...), grip:str=Body(...), x:float|None=Body(None), y:float|None=Body(None), near:float=Body(0)):
    """Somebody's hand, foot, knee, elbow or upper body goes to a point of the picture (0 to 1), or nearer to the camera (metres): how the limbs are then, and a small picture."""
    s=planner.normalize_scene(scene); s["continues"]=scene.get("continues") is True; w,h=(max(64,min(4096,v)) for v in (w,h)); who=next((p for p in (s["stage_end"] if end else stage.start(s)) if p["id"]==id),None)
    if grip not in stage.GRIPS or not who or "thing" in stage.POSES[who["pose"]] or (x is None)!=(y is None) or not all(stage.real(v) for v in (near,x or 0,y or 0)): raise HTTPException(400,"There is nothing to move here.")
    was=copy.deepcopy(s); inside=lambda v: v if v is None else max(0,min(1,v)); who["limbs"]=stage.pull(who,stage.setting(was,w,h,end)[1],grip,inside(x),inside(y),max(-1,min(1,near)))
    return {"limbs":who["limbs"],**stage_seen(*stage.preview(s,w,h,end,was,360))}

@app.post("/stage/photo")
def stage_photo(file:UploadFile=File(...)):
    """How the person in a photo holds their body. The photo is not kept."""
    if not M.has("pose"): raise HTTPException(400,"Taking a pose from a photo needs the pose reader. You can download it on the Models page.")
    pic=picture_in(file,f"pose_{uuid.uuid4().hex[:8]}","photo")
    try: got=posed.read(cv2.imdecode(np.fromfile(pic,np.uint8),cv2.IMREAD_COLOR))
    finally: pic.unlink(missing_ok=True)
    if not got: raise HTTPException(422,"Nobody was found in this photo. Take one that shows a person from the head to the hips at least.")
    return stage.checked([got])[0]

@app.get("/options")
def options():
    return {"cameras":list(MOTION_EN),"shots":list(SHOTS),"angles":list(ANGLES),"lenses":list(LENSES),"lights":list(LIGHTS),"looks":LOOKS,"transitions":list(TRANSITIONS),"glides":TALK_MOVES,
            "poses":[{"name":k,"group":p["group"],"about":p["words"],"tags":p["tags"],"thing":p.get("thing"),"tall":p.get("tall",1.75)} for k,p in stage.POSES.items()],
            "actions":[{"name":k,"about":p["words"],"from":p["from"],"to":p["to"],"path":p.get("path",[0,0,0])} for k,p in stage.ACTIONS.items()],"gazes":stage.GAZES,"most_on_stage":stage.MOST,
            "fps":[{"fps":k,"about":v} for k,v in FPS_ABOUT.items()],"voice_design":VOICE_DESIGN,"voice_effects":list(VOICE_EFFECTS),"voice_how":{k:list(v) for k,v in VOICE_HOW.items()},"keys":KEYS,"kinds":planner.KINDS,"formats":[{"name":k,"w":w,"h":h} for k,(w,h) in FORMATS.items()],
            "upscales":["None",*film.LARGE],"captions":{k:v["about"] for k,v in titles.CAPTIONS.items()},"places":titles.PLACES,"corners":titles.CORNERS[1:],"lettering":list(titles.LETTERING),"text_sizes":{f:{k:v*x[1] for k,v in titles.TEXTS.items()} for f,x in titles.LETTERING.items()},"max_sounds":film.SOUNDS_MAX,"marks":list(logo.MARKS),"layouts":logo.LAYOUTS,"poster_sizes":[{"id":k,"name":v[0],"w":v[1],"h":v[2]} for k,v in poster.SIZES.items()],"poster_styles":poster.STYLES,"poster_sides":poster.SIDES,"langs":LANG_NAMES,"defaults":film.DEFAULTS,"max_pictures":MAX_PICTURES,"max_scenes":MAX_SCENES,"platforms":PLATFORMS}

@app.get("/models")
def models():
    return {"image_models":draw.usable(),"image_titles":draw.titles(),"loras":P.loras(),"voices":library.voices(),"brands":brands.listed(),"can":{k:M.has(k) for k in ("references","faces","lips","speech","music","effects","detail","dub","cutout","acting","pose","follow","solid")}}

def more_parts(path):
    """Download the text encoders and the VAE that a picture model (its path in MODELS) still needs."""
    m=next((m for m in draw.all_models().values() if f"{m['folder']}/{m['file']}"==path),None)
    if m: M.fetch(Path(path).stem,[PARTS[p] for p in draw.missing(m)])
M.busy=lambda: any(j["status"]=="running" for j in list(JOBS.values())); M.arrived=more_parts

def ask_site(fn, *args):
    """Call a function that asks Civitai or Hugging Face; what goes wrong there reaches the user in words."""
    try: return fn(*args)
    except M.Problem as e: raise HTTPException(400,str(e))
    except urllib.error.HTTPError as e:
        raise HTTPException(502,"The site refused your API key. Check it, or clear it to go on without one." if e.code in (401,403) else f"The site answered with an error ({e.code}). Try again in a minute.")
    except OSError: raise HTTPException(502,"The site did not answer. Check your internet connection.")

@app.get("/models/installed")
def models_installed():
    """What is there, whether Slate can work with it, and which files it still needs for that."""
    r=M.installed(); mine={f"{m['folder']}/{m['file']}":m for m in draw.all_models().values()}; fits={m["family"] for m in mine.values()}
    loras={"loras/"+l["file"] for l in draw.all_loras().values() if l["family"] in fits}
    for i in r["items"]:
        m=mine.get(i["path"]); i["works"]=bool(m) or i["path"] in loras
        i["needs"]=[{"file":Path(PARTS[p][1]).name,"size":PARTS[p][3]} for p in (draw.missing(m) if m else [])]
    return {**r,"bases":[b for b,f in draw.OF_BASE.items() if f in fits]}
@app.get("/models/search")
def models_search(site:str="civitai", q:str="", kind:str="picture", base:str="", cursor:str=""): return ask_site(M.search,site,q.strip()[:200],kind,base,cursor)
@app.get("/models/files")
def models_files(repo:str): return {"files":ask_site(M.hugging_files,repo)}
@app.get("/models/downloads")
def models_downloads(): return M.downloads()
@app.post("/models/download")
def models_download(site:str=Body(...), id:str|int=Body(...), file:str=Body("")):
    if site=="parts": ask_site(more_parts,id); return M.downloads()
    return ask_site(M.download,site,id,file)
@app.post("/models/stop/{did}")
def models_stop(did:str): M.stop(did); return M.downloads()
@app.post("/models/again/{did}")
def models_again(did:str): M.again(did); return M.downloads()
@app.post("/models/delete")
def models_delete(path:str=Body(...,embed=True)): ask_site(M.delete,path); return models_installed()
@app.post("/models/keys")
def models_keys(keys:dict=Body(...)): ask_site(M.set_keys,keys); return M.has_keys()

# ================= SETUP =================
SERVER = None  # uvicorn's, when this file is the program that runs
def restart():
    """Start Slate again once nothing runs that would be lost: only at its start it looks for programs and folders."""
    if restart.on: return
    restart.on=M.hold=True
    def work():
        while M.busy() or any(d["status"]=="running" and d["how"] for d in list(M.DOWNLOADS.values())): time.sleep(.5)  # a model goes on from where it was
        time.sleep(2)  # open pages hear of it, and do not say that Slate has stopped
        if SERVER: SERVER.should_exit=True
    threading.Thread(target=work,daemon=True).start()
restart.on=False; setup.changed=restart

@app.get("/setup")
def setup_show(): return setup.status()
@app.post("/setup/get")
def setup_get(what:str=Body(...,embed=True)): ask_site(setup.get,what); return M.downloads()
@app.post("/setup/folders")
def setup_folders(folders:dict=Body(...)): ask_site(setup.set_folders,folders); return health()
@app.post("/setup/restart")
def setup_restart(): restart(); return health()
@app.post("/setup/shortcut")
def setup_shortcut(): ask_site(setup.shortcut); return {"ok":True}
@app.post("/quit")
def quit():
    """End Slate and its engines, as closing its window does. Downloads go on with the next start."""
    no_job("Shut down Slate Studio")
    if SERVER: threading.Timer(.5,setattr,(SERVER,"should_exit",True)).start()  # after this answer
    return {"ok":True}
@app.get("/setup/version")
def setup_version(): return ask_site(fresh.news)
@app.post("/setup/version")
def setup_update():
    """Update Slate itself. A job like any other, so nothing renders in the meantime; then Slate starts again."""
    no_job("Update Slate Studio")
    def work(j): fresh.get(lambda s: j.update(step=s)); restart()
    return start_job(uuid.uuid4().hex[:12],work)
@app.get("/setup/api")
def setup_api(): return setup.api_status()
@app.post("/setup/api")
def setup_api_open(on:bool=Body(...,embed=True)): setup.save(api_open=on); restart(); return setup.api_status()  # the gate follows at once, the address with the restart
@app.post("/setup/api/keys")
def setup_api_key(name:str=Body(...,embed=True)):
    """Make a key. This is the only time it is shown."""
    if not name.strip(): raise HTTPException(400,"Give the key a name, for example the tool that will use it.")
    return {"key":setup.new_key(name),**setup.api_status()}
@app.delete("/setup/api/keys/{id}")
def setup_api_key_remove(id:str): setup.remove_key(id); return setup.api_status()

def no_job(what):
    if M.busy(): raise HTTPException(409,f"A render is running. {what} when it is done.")
@app.post("/update")
def update():
    """Update ComfyUI. A job like any other, so nothing renders in the meantime."""
    no_job("Update")
    if not engines.updater(): raise HTTPException(400,"Slate Studio can only update the portable version of ComfyUI. Update yours the way you installed it.")
    def work(j): j["step"]="Updating ComfyUI"; engines.update()
    return start_job(uuid.uuid4().hex[:12],work)
@app.post("/engines/{what}")
def engines_do(what:str):
    if what=="start": engines.wake()
    elif what=="stop": no_job("Stop the engines"); engines.stop()
    else: raise HTTPException(404,"not found")
    return health()

RUNS=fresh.version()[0]; SINCE=time.time()  # what this program is, whatever happens to its files
def outdated():
    """Whether the program on the disk is newer than the one that runs."""
    return any(f.name.endswith(".py") and not f.name.startswith("test_") and f.stat().st_mtime>SINCE for f in os.scandir(HERE))

def lately():
    """The long jobs that ended in the last ten minutes: a page tells of them, whatever it shows."""
    out=[]
    for id,j in list(JOBS.items()):
        if j["status"] not in ("done","error") or time.time()-j["ended"]>600 or j["ended"]-j["at"]<20: continue
        f=film.load(id); note=f or dub.load(id); kind="film" if f else "dub" if note else j.get("kind")
        if kind: out.append({"id":id,"kind":kind,"what":j.get("what"),"status":j["status"],"at":j["ended"],"mode":(note or {}).get("mode"),"title":(note or (about(m) if (m:=api.made(id)) else {})).get("title","")})
    return out

@app.get("/health")
def health():
    s=engines.states()  # a dead port takes seconds to refuse on Windows; the engines are watched in the background
    w=setup.writer()
    voice=next((s[v] for v in engines.VOICES if s[v]["state"] in ("ready","starting","failed")),s["voice"])
    return {"engine":s["comfy"],"voice":voice,"writer":{"name":"Ollama","state":"ready" if w["running"] else "stopped","error":"" if w["has"] or not w["running"] else f"Its model {w['model']} is not on this computer yet."},
            "needs":setup.needs(),"restarting":restart.on,"runs":RUNS,"outdated":outdated(),"ended":lately()}

@app.get("/disk")
def disk():
    """Bytes that the films, and everything else made with Slate, take on the disk, and what is free there."""
    films={p.name[:12] for p in OUTDIR.glob("*.job.json")}; size={True:0,False:0}
    for f in os.scandir(OUTDIR):
        try:
            if f.is_file(): size[f.name[:12] in films]+=f.stat().st_size
        except OSError: pass  # removed a moment ago
    return {"films":size[True],"count":len(films),"other":size[False],"deleted":sum(map(trash.size,trash.folders())),"free":setup.disk(OUTDIR)}

@app.get("/report")
def problem():
    """What somebody who helps needs to know. The page shows it to the user, who sends it or not."""
    return {"text":report.text((RUNS,fresh.version()[1]),[j for j in list(JOBS.values()) if j["error"]][-3:])}

# ================= PUBLIC API =================
api.srv=sys.modules[__name__]; app.include_router(api.router)
import mcp; app.include_router(mcp.router)  # it needs api.srv
for e in (StarletteHTTPException,RequestValidationError,Exception): app.add_exception_handler(e,api.failed)

if __name__=="__main__":
    import uvicorn; report.keep(); engines.start(); M.resume()
    if "--open" in sys.argv: threading.Timer(2,webbrowser.open,("http://127.0.0.1:7860",)).start()
    # proxy_headers: uvicorn would believe a local program that says for whom it asks
    SERVER=uvicorn.Server(uvicorn.Config(app,host="0.0.0.0" if SETTINGS.get("api_open") else "127.0.0.1",port=7860,proxy_headers=False,timeout_graceful_shutdown=5))
    def sweeping():
        while True: api.sweep(); trash.empty(trash.KEEP); time.sleep(3600)
    threading.Thread(target=sweeping,daemon=True).start()
    try: SERVER.run()
    finally: engines.end()
    # shortcut: this process waits for the new one and keeps its memory (about 100 MB); it only happens during the setup
    if restart.on: sys.exit(subprocess.call([sys.executable,*(a for a in sys.orig_argv[1:] if a!="--open")]))
