"""Slate Studio — the public API under /api/v1, for n8n, Make, scripts and other apps (docs/api.md), and the gate that
decides who gets in. The work is done by the functions of web/, the same that the pages use."""
import asyncio, ipaddress, json, math, os, re, shutil, socket, threading, time, urllib.request, uuid
from typing import Annotated, Literal
from urllib.parse import urlsplit
import animate, brands, draw, dub, enhance, export, film, finish, library, logo, phones, poster, reviewer, rig, setup, titles
import models as M
import pipeline as P
from config import *
from fastapi import APIRouter, Body, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from starlette.datastructures import Headers
from web import jobs as J, store
from web.common import Answer, KINDS, about, inside, receive
from web.jobs import JOBS, cancel, running, start_job
from web.dubs import dub_job, dub_words, new_dub
from web.files import results
from web.films import abroad, chosen, film_export, get_film, idle, new_film, script
from web.flows import flow_run, flow_show, flows
from web.logos import logo_new
from web.objects import object_new, object_turn
from web.posters import poster_file, poster_new, read_poster
from web.quick import NO_DETAIL, generate

ROOT = "/api/v1"; router = APIRouter(prefix=ROOT)
DAY = 86400; MAX_FILE = 2*2**30; MAX_JSON = 2**20  # bytes
PAUSES = (5,30,120)  # seconds between the tries of a callback

# ================= ERRORS =================
CODES = {400:"bad_request",403:"forbidden",404:"not_found",405:"method_not_allowed",409:"conflict",413:"too_large",422:"invalid",500:"internal",502:"no_answer",507:"disk_full"}
def problem(status, message): return Answer({"error":{"code":CODES.get(status,"error"),"message":str(message)}},status_code=status)

async def failed(request, e):
    """Every error of the app comes here: under ROOT it gets the API's shape, elsewhere the one it always had."""
    ours=request.scope["path"].startswith(ROOT+"/")
    if isinstance(e,RequestValidationError):
        return problem(422,"; ".join(f"{'.'.join(map(str,x['loc'][1:]))}: {x['msg']}" for x in e.errors())) if ours else Answer({"detail":[{k:x[k] for k in ("type","loc","msg")} for x in e.errors()]},422)  # not what was sent: NaN cannot be sent back
    if hasattr(e,"status_code"): return problem(e.status_code,e.detail) if ours else await http_exception_handler(request,e)
    if J.full(e): return problem(507,J.told(e)) if ours else Answer({"detail":J.told(e)},507)
    return problem(500,"Something went wrong in Slate Studio. Its window says what.") if ours else PlainTextResponse("Internal Server Error",500)

# ================= WHO GETS IN =================
def here(scope):
    """Does the connection come from this computer?"""
    try: ip=ipaddress.ip_address(scope["client"][0])
    except (TypeError,ValueError): return False
    return (getattr(ip,"ipv4_mapped",None) or ip).is_loopback

def is_far(scope):
    """Another computer, or something that asks in the name of one: another Host (a web page after DNS rebinding, or a container), or a proxy that runs here."""
    h=Headers(scope=scope); hosts=h.getlist("host")
    return not here(scope) or len(hosts)!=1 or hosts[0].split(":")[0] not in ("127.0.0.1","localhost") or any(k in h for k in ("forwarded","x-forwarded-for","x-real-ip"))

PAIR=FRONTEND/"pair.html"  # what a device sees that is not connected
class Gate:
    """In front of everything else. This computer gets in as it always did. Others get in only when that is switched on: to the
    API with a key, to the pages with the cookie of a connected phone. A page of another name (DNS rebinding) never has that
    cookie. SETTINGS is read each time: switching it off counts at once, also before the restart."""
    def __init__(self, app): self.app=app; self.near=TrustedHostMiddleware(app,allowed_hosts=["127.0.0.1","localhost"])  # blocks DNS rebinding
    async def __call__(self, scope, receive, send):
        if scope["type"]=="lifespan": return await self.app(scope,receive,send)
        path=scope["path"]; app=self.near
        far=not here(scope) or (SETTINGS.get("api_open") or phones.on()) and is_far(scope)
        if far and phones.on() and scope["type"]=="http" and not path.startswith(ROOT+"/"):
            device=phones.who(Request(scope).cookies.get(phones.COOKIE,""))
            if path!="/pair" and not device:
                return await (HTMLResponse(PAIR.read_text(encoding="utf-8"),403) if path=="/" else JSONResponse({"error":"This device is not connected to Slate Studio. Scan the code on its Setup page, or type it."},403))(scope,receive,send)
            if re.search(r"[\x00-\x1f\x7f]",path): return await JSONResponse({"error":"This is no address of Slate Studio."},400)(scope,receive,send)  # an older Starlette lets a path end before a new line, and the two rules below compare whole paths
            if phones.home_only(scope["method"],path): return await JSONResponse({"error":"This can only be done on the computer that Slate Studio runs on."},403)(scope,receive,send)
            if device and not phones.deletes(device) and phones.is_delete(scope["method"],path): return await JSONResponse({"error":"This device may not delete. The computer that Slate Studio runs on can allow it, under Setup, On other devices."},403)(scope,receive,send)
            app=self.app; phones.asks.set(device)  # each request has a context of its own
        elif far:
            # letters as they are: nothing encoded and no "..", so no path can mean something else further on
            clean=re.fullmatch(ROOT+r"(/[\w-][\w.-]*)+",path,re.A) and scope.get("raw_path",path.encode())==path.encode()
            kind,_,key=Headers(scope=scope).get("authorization","").partition(" ")
            if not (SETTINGS.get("api_open") and scope["type"]=="http" and clean and kind.lower()=="bearer" and setup.key_fits(key)):
                return await problem(403,"From another computer only /api/v1 answers, with a key: Authorization: Bearer <key>. Slate Studio makes keys on its Setup page.")(scope,receive,send)
            app=self.app
        if not path.startswith(ROOT+"/"): return await app(scope,receive,send)
        most=MAX_FILE if path==ROOT+"/files" else MAX_JSON; got=0; large=problem(413,f"At most {most//2**20} MB.")
        if int(Headers(scope=scope).get("content-length") or 0)>most: return await large(scope,receive,send)
        async def counted():  # a chunked body does not say how long it is
            nonlocal got; m=await receive(); got+=len(m.get("body",b""))
            if got>most: raise RuntimeError("too large")
            return m
        async def told(m):
            if got<=most: await send(m)  # else it is FastAPI's word for a body that broke off
        await app(scope,counted,told)
        if got>most: await large(scope,receive,send)

# ================= WHAT CAN BE ASKED FOR =================
class Clip(BaseModel):
    """One picture, video, piece of music or spoken text. /options has the words for fmt (formats), look (looks), shot, angle, lens, light, motion (cameras), voice (voices), how (voice_how), effect (voice_effects), key (keys), imgmodel (image_models), vidmodel (video_models) and lora (loras)."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["image","video","music","voice"]
    prompt:str=Field("",description="What it shows or sounds like. For voice: the words that are spoken. Only a cutout of start does without.")
    start:str=Field("",description="Id of a file to start from: a picture or video, for music a song.")
    refs:list[str]=Field([],max_length=4,description="Ids of pictures: image 1, image 2, ... in the prompt.")
    seconds:float|None=Field(None,gt=0,description="Video: 1 to 60, or 5. Music: 5 to 240, or 30.")
    fmt:str=Field("Square 1:1 (640²)",description="The size. Custom takes cw and ch, in pixels."); cw:int=Field(0,ge=0,le=4096); ch:int=Field(0,ge=0,le=4096); fps:int=24; upscale:str=Field("None",description="A video made larger at the end: 1080p or 4K."); detail:bool=Field(False,description="With upscale: draw finer detail. It takes much longer.")
    look:str=""; shot:str=""; angle:str=""; lens:str=""; light:str=""; motion:str=Field("static",description="What the camera does in a video."); imgmodel:str="auto"; vidmodel:str="auto"; lora:str=""
    change:float=Field(0.5,description="How far a redrawn picture or remixed song may go, 0 to 1."); restyle:bool=Field(False,description="Change the video in start as the prompt says.")
    cutout:bool=Field(False,description="A picture without its background, as a PNG with a clear ground. With start and no prompt, that picture is cut out as it is.")
    voicetext:str=Field("",description="What is said in a video."); lips:bool=Field(False,description="The person in the picture says voicetext, with moving lips."); voice:str=""; instruct:str=Field("",description="A voice in words, when no voice is chosen."); how:str=""; speed:float=1; effect:str=""; seed:int=0
    sfx:bool=Field(False,description="A video with sounds that fit it."); music:bool=Field(False,description="A video with music."); musicstyle:str=Field("",description="The music in words, when prompt does not say it."); tempo:int=0; key:str=""; beat:str="4"; lyrics:str=Field("",description="The words of a song. Without them the music is instrumental."); lyrics_lang:str="en"
    callback:str=""

class Logo(BaseModel):
    """A logo: a mark as clean shapes, and a name in a real font. The files are a PNG with a clear ground and an SVG."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["logo"]
    prompt:str=Field("",description="What the mark shows. Without it and without start, the logo is the name alone.")
    name:str=""; tagline:str=""; mark:str="Symbol"; colours:int=Field(2,ge=1,le=4); hues:str=Field("",description="The colours in words, for example: deep green and cream.")
    font:str=Field("Modern",description="One of lettering in /options."); layout:Literal["beside","above","mark","words"]="beside"
    start:str=Field("",description="Id of a picture: a sketch to draw cleanly, or with keep a finished mark to trace."); keep:bool=False
    callback:str=""

class Poster(BaseModel):
    """A poster or social picture: one design in every size, as PNG, and the print size also as PDF. With pages it is a post of several pictures to swipe through."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["poster"]
    prompt:str=Field("",description="What it is for. The writer makes the words of it, unless you give your own.")
    head:str=Field("",max_length=160); text:str=Field("",max_length=400); call:str=Field("",max_length=40,description="The button."); small:str=Field("",max_length=160)
    picture:str=Field("",description="What the picture shows, in words. Without it the writer thinks of one."); style:str=Field("photo",description="One of poster_styles in /options."); font:str=Field("Heavy",description="One of lettering in /options.")
    start:str=Field("",description="Id of your own picture."); keep:bool=Field(True,description="false: do not use your picture as it is, but put what it shows into a new one."); logo:str=Field("",description="Id of a picture of your logo.")
    brand:str=Field("",description="Id of one of the brands in /options: its logo, colours, lettering and line. It comes before font. The writer knows what it says about itself.")
    pages:int=Field(1,ge=1,le=poster.PAGES,description="How many pictures the post has. The writer makes the words of those after the first.")
    callback:str=""

class Solid(BaseModel):
    """A 3D model of one object. The files are a GLB, and a PNG of it on a clear ground."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["object"]
    prompt:str=Field("",description="What the object is. Not needed with a picture in start.")
    start:str=Field("",description="Id of a picture of the object."); keep:bool=Field(True,description="false: do not use your picture as it is, but draw it again first, as prompt says.")
    label:bool=Field(False,description="true: there is print on it. The sides that the picture does not show come out clean, not with garbled letters.")
    callback:str=""

class Turntable(BaseModel):
    """A silent video in which a finished 3D model turns round once. It can run in a loop."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["turntable"]
    start:str=Field(min_length=1,description="Id of the job that made the 3D model.")
    shape:Literal["16:9","9:16","1:1","4:5"]="16:9"; seconds:int=Field(6,ge=2,le=20)
    ground:str=Field("#e8e4dc",pattern="^#[0-9a-fA-F]{6}$",description="The colour behind it."); picture:str=Field("",description="Id of your own picture to put behind it.")
    callback:str=""

class Shapes(BaseModel):
    platforms:list[str]=Field([],max_length=len(PLATFORMS)+1,description="Also make the film in the shape of these platforms, as /options names them: tiktok, youtube, ... “editor” is a zip for DaVinci Resolve or Premiere Pro.")
    frame:Literal["fill","fit"]=Field("fill",description="How the picture gets into the shape of a platform. fill: what does not fit is cut off, faces stay in view. fit: the whole picture, on a blurred copy of itself.")

class Film(Shapes):
    """A whole film from a few words: storyboard, pictures, voice, music and mix in one job."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["film"]
    prompt:str=Field(min_length=1,validation_alias=AliasChoices("prompt","synopsis"),description="What the film is about. May also be called synopsis.")
    scenes:int=Field(4,ge=1,le=MAX_SCENES); mode:Literal["film","ad"]="film"; cta:str=Field("",description="For an ad: what the viewer should do.")
    brand:str=Field("",description="Id of one of the brands in /options: its logo, colours, lettering, line, voice and music. A voice or music you give comes first. The writer knows what it says about itself.")
    cast:list[str]=Field([],description="Ids of people, places and things under library in /options. The film is about them, and they look the same in every scene.")
    exact:bool=Field(False,description="The prompt is a finished script: it decides the scenes, and its words are spoken as they stand. “Name: line”, a screenplay, a table of picture and sound, or plain text for a narrator, with what is seen in [brackets].")
    style:str=""; settings:dict=Field({},description="See defaults in /options.")
    callback:str=""

class Versions(Shapes):
    """A finished film of Slate Studio in the shape of one or several platforms, or for a video editor. The job has the id of the film, and the versions are among its files."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["versions"]
    start:str=Field(min_length=1,description="Id of the film.")
    platforms:list[str]=Field(min_length=1,max_length=len(PLATFORMS)+1,description="As /options names them: tiktok, youtube, ... “editor” is a zip for DaVinci Resolve or Premiere Pro.")
    callback:str=""

class Translation(Shapes):
    """A finished film of Slate Studio in another language, as a film of its own: what is said and written is translated and spoken again, the pictures stay. For any other video there is the kind dub."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["translation"]
    start:str=Field(min_length=1,description="Id of the film.")
    to:str=Field(min_length=1,description="The new language, as langs in /options names it: en, tr, ...")
    callback:str=""

class Dub(BaseModel):
    """A video or a recording in another spoken language, in the voices of its people. What is behind the voices stays."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["dub"]
    start:str=Field(min_length=1,description="Id of the uploaded video or recording.")
    to:str=Field(min_length=1,description="The new language, as langs in /options names it: en, tr, ...")
    sure:Literal[True]=Field(description="true: you may use the voices of the people in it.")
    lang:str=Field("",description="What is spoken in it, when Slate should not find out."); people:int=Field(0,ge=0,le=20,description="How many people speak, when Slate should not find out.")
    title:str=Field("",max_length=120); callback:str=""

class Tidy(Shapes):
    """A video of somebody speaking, without the breaths, long pauses, filler words and words said twice. The result is a film of Slate Studio: the user can bring every one of them back there. The words are only heard when Dubbing is downloaded; breaths and pauses always."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["tidy"]
    start:str=Field(min_length=1,description="Id of the uploaded video.")
    what:list[Literal["pause","breath","filler","repeat","false_start"]]=Field(["pause","breath","filler","repeat","false_start"],min_length=1,description="What goes. A long pause gets as short as this speaker's usual one.")
    zoom:bool=Field(True,description="Every second piece is seen a little larger, so that the picture does not jump at a cut.")
    lang:str=Field("",description="What is spoken in it, when Slate should not find out: en, tr, ...")
    callback:str=""

class Workflow(BaseModel):
    """One of your own ComfyUI workflows, that you added on the page Workflow. GET /workflows/{id} lists its fields."""
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind:Literal["workflow"]
    workflow:str=Field(min_length=1,description="Its id, from workflows in /options.")
    values:dict[str,str|bool|int|float]=Field({},description="Values by the key of the field. What you leave out stays as it is in the workflow; a seed is a new one each time.")
    files:dict[str,str]=Field({},description="Ids of uploaded files by the key of the field.")
    callback:str=""

def choose(**values):
    """Refuse a word that is not in the vocabulary: the pages only offer what there is, so the pages' endpoints go on without it."""
    known={"fmt":FORMATS,"finish":finish.LOOKS,"upscale":("None",*film.LARGE),"look":LOOKS,"shot":SHOTS,"angle":ANGLES,"lens":LENSES,"light":LIGHTS,"motion":MOTION_EN,"lang":LANG_NAMES,"lyrics_lang":LANG_NAMES,"font":titles.LETTERING,"mark":logo.MARKS,"style":poster.STYLES}
    if values.get("imgmodel","auto")!="auto": known["imgmodel"]=draw.usable()+[x["id"] for x in rig.named() if x["as"]=="picture"]
    if values.get("vidmodel","auto")!="auto": known["vidmodel"]=animate.usable()+[x["id"] for x in rig.named() if x["as"]=="video"]
    if values.get("lora"): known["lora"]=[l["id"] for l in rig.loras()]
    if values.get("voice"): known["voice"]=[v["id"] for v in library.voices()]
    if values.get("brand"): known["brand"]=[b["id"] for b in brands.listed()]
    for k,v in values.items():
        if v and k in known and v not in known[k] and (k,v)!=("fmt","Custom"): raise HTTPException(400,f"{k}: there is no “{v}”. {ROOT}/options lists what there is.")

def upload(fid):
    """A file by its id: an uploaded one, which stays for another day when it is used again, or the result of a job."""
    if not re.fullmatch("[0-9a-f]{12}",fid): f=None
    elif f:=next(OUTDIR.glob(f"api_{fid}_*"),None): os.utime(f)
    else: f=result(fid)
    if not f: raise HTTPException(404,f"There is no uploaded file and no finished job “{fid}”. Uploads are kept for a day.")
    return f
def sweep():
    for f in OUTDIR.glob("api_*"):
        try:
            if time.time()-f.stat().st_mtime>DAY: f.unlink()
        except OSError: pass  # being read, or gone already

def make_clip(c):
    choose(**c.model_dump()); files=[]
    if c.refs and not (c.kind=="image" or c.kind=="video" and c.restyle): raise HTTPException(400,"refs go with an image, or with a video that is changed (restyle).")
    try:
        for i in filter(None,(c.start,*c.refs)): files.append(UploadFile(upload(i).open("rb"),filename=i))
        said=c.model_dump(exclude={"prompt","start","refs","seconds","callback"})
        return generate(topic=c.prompt,file=files[0] if c.start else None,refs=files[bool(c.start):],seconds=c.seconds or 5,musicseconds=c.seconds or 30,take=0,**said)["job_id"]
    finally:
        for f in files: f.file.close()

def make_logo(c):
    choose(font=c.font,mark=c.mark); f=UploadFile(upload(c.start).open("rb"),filename=c.start) if c.start else None
    try: return logo_new(topic=c.prompt,file=f,**c.model_dump(exclude={"kind","prompt","start","callback"}))["job_id"]
    finally:
        if f: f.file.close()

def make_object(c):
    f=UploadFile(upload(c.start).open("rb"),filename=c.start) if c.start else None
    try: return object_new(topic=c.prompt,keep=c.keep,label=c.label,file=f)["job_id"]
    finally:
        if f: f.file.close()

def make_turntable(c):
    f=UploadFile(upload(c.picture).open("rb"),filename=c.picture) if c.picture else None
    try: return object_turn(c.start,shape=c.shape,seconds=c.seconds,ground=c.ground,yaw=None,file=f)["job_id"]
    finally:
        if f: f.file.close()

def make_poster(c):
    choose(font=c.font,style=c.style,brand=c.brand); files={}
    try:
        for k,i in (("file",c.start),("logo",c.logo)):
            if i: files[k]=UploadFile(upload(i).open("rb"),filename=i)
        return poster_new(topic=c.prompt,file=files.get("file"),logo=files.get("logo"),**c.model_dump(exclude={"kind","prompt","start","logo","callback"}))["job_id"]
    finally:
        for f in files.values(): f.file.close()

def shapes(c):
    for k in c.platforms:
        if k not in ("editor",*PLATFORMS): raise HTTPException(400,f"platforms: there is no “{k}”. {ROOT}/options lists what there is.")
def renders(ctx):
    """Refuse a film that needs a model which is not here."""
    if ctx["settings"]["sfx"] and not M.has("effects"): raise HTTPException(400,"Sound effects need Stable Audio 3. You can download it on the Models page.")
    if film.finer(ctx) and not M.has("detail"): raise HTTPException(400,NO_DETAIL)
def film_job(fid, c, write):
    """One job from the storyboard, which write(j) gives, to the finished film and its versions."""
    def work(j):
        ctx=write(j); P.check_stop(); film.begin(ctx,"film",None,["render",{"what":"film","scene":"","text":"","who":[]}]); film.render(j,ctx)
        if to:=list(dict.fromkeys(c.platforms)): film.begin(ctx,"export",None,["export",{"to":to,"look":c.frame}]); export.make(j,ctx,to,c.frame)
    def failed(msg):
        with film.lock:
            if ctx:=film.load(fid): ctx["error"]=msg; film.save(ctx)
    return start_job(fid,work,failed,lambda: film.ended(fid),kind="film",what="film")["job_id"]

def make_film(c):
    """Write the storyboard and render it. What can be refused is refused now, not after the writer has worked for minutes."""
    shapes(c)
    if unknown:=set(c.settings)-set(film.DEFAULTS): raise HTTPException(400,f"settings: there is no “{sorted(unknown)[0]}”. {ROOT}/options lists them under defaults.")
    try: choose(**c.settings,brand=c.brand); dry=film.create(c.prompt,c.mode,c.cta,c.settings,{"scenes":[{}]})
    except (ValueError,TypeError) as e: raise HTTPException(400,f"bad settings: {e}")
    if c.exact: script(c.prompt)
    renders(dry); known=chosen(c.cast); fid=uuid.uuid4().hex[:12]
    def write(j):
        j["step"]="Writing the storyboard"; P.release("comfy")
        try: return new_film(c.prompt,c.mode,c.cta,c.scenes,c.settings,c.style,fid=fid,brand=c.brand,known=known,exact=c.exact)
        except HTTPException as e: raise RuntimeError(e.detail)
        finally: reviewer.unload()
    return film_job(fid,c,write)

def make_versions(c): shapes(c); film_export(c.start,c.platforms,c.frame); return c.start

def make_translation(c):
    choose(lang=c.to); shapes(c); idle(c.start); ctx=get_film(c.start); renders(ctx)
    if c.to==ctx["settings"]["lang"]: raise HTTPException(400,f"to: this film is in {LANG_NAMES[c.to]} already.")
    if film.view(ctx)["status"]!="done": raise HTTPException(400,"The film is not up to date. Update it first.")
    fid=uuid.uuid4().hex[:12]; return film_job(fid,c,lambda j: film.load(abroad(j,ctx,c.to,fid)))

def make_workflow(c):
    files=[]
    try:
        for i in c.files.values(): f=upload(i); files.append(UploadFile(f.open("rb"),filename=f.name))
        return flow_run(c.workflow,json.dumps(c.values),list(c.files),files)["job_id"]
    finally:
        for f in files: f.file.close()

def make_tidy(c):
    """The video in a film of its own, cut, and put together. What was only perhaps a breath or a filler stays in."""
    choose(lang=c.lang); shapes(c); f=upload(c.start)
    try: kind,sound=P.probe(f)
    except RuntimeError: sound=False
    if not sound or kind!="video": raise HTTPException(400,"start: choose a video with sound.")
    fid=uuid.uuid4().hex[:12]; w,h=P.ff_size(f); fmt=min(FORMATS,key=lambda k: (round(abs(math.log(FORMATS[k][0]/FORMATS[k][1]*h/w)),1),-FORMATS[k][0]))  # the nearest shape, and of those the largest
    def write(j):
        ctx=film.create("","edit","",{"fmt":fmt,"music":False,"sfx":False,"narrate":False},{"title":"Without pauses","scenes":[{}]}); ctx["fid"]=fid
        j["step"]="Preparing your video"; raw=shutil.copy(f,OUTDIR/f"{fid}_{uuid.uuid4().hex[:6]}_raw"); film.attach(ctx,"picture",ctx["scenes"][0]["id"],film.prepare(ctx,"picture",raw,f.name)); s=ctx["scenes"][0]; s["speech"]=True; j["step"]="Listening"
        got=[(x["from"],x["to"]) for x in enhance.listen(ctx,s["id"],c.lang,lambda k: j.__setitem__("step",f"Writing down what is said, {min(99,int(k*100))}%"))["findings"] if x["sure"]>=enhance.SURE and x["kind"] in c.what]
        if got: enhance.cut(ctx,s["id"],got,c.zoom)
        return ctx
    return film_job(fid,c,write)

def make_dub(c):
    """Listen, translate and speak in one go. The page (#/make/dub) opens the same video, to correct a line and mix it again."""
    dub_words(to=c.to,lang=c.lang); f=upload(c.start); d=new_dub(f,c.title and c.title+".x",c.to,c.lang,c.people,shutil.copy); did=d["id"]
    def work(j): dub.analyse(j,did); return dub.make(j,did)
    return dub_job(did,work,kind="dub")["job_id"]

# ================= JOBS =================
TYPES={".pdf":"document",".zip":"archive"}
def made(jid):
    """The finished file of a quick creation, or None."""
    return next((f for f in OUTDIR.glob(jid+".*") if f.stem==jid and f.suffix[1:] in KINDS),None)

def result(jid):
    """The file of a finished job, a film too, or None."""
    ctx=film.load(jid); return made(jid) if not ctx else inside(OUTDIR,ctx["file"]) if ctx.get("file") else None

def show(jid, base):
    """What a job is and what came out of it: from memory while it is there, and after a restart from what is on the disk."""
    if not re.fullmatch("[0-9a-f]{12}",jid): raise HTTPException(404,"There is no such job.")
    j=dict(JOBS.get(jid) or {}); ctx=film.load(jid)  # the job first: one that ends in between must not show the film from before its last step
    if ctx: kind="film"; f=OUTDIR/ctx["file"] if ctx.get("file") else None; error=ctx.get("error")
    else:
        f=made(jid); kind=j.get("kind") or (about(f)["kind"] if f else None); error=j.get("error")
        if kind=="flow" or f and (about(f)["asked"] or {}).get("flow"): kind="workflow"
    if not kind: raise HTTPException(404,"There is no such job.")
    state=j.get("status","done")
    if state=="running": state="running" if j["active"] else "queued"; error=None
    elif state!="cancelled":
        if f and not f.is_file(): f=None
        if not error and not f: error="It was not finished: Slate Studio was stopped, or the result was deleted."
        state="failed" if error else "done"
    files=[f] if f and (state in ("done","failed") or ctx and state=="cancelled") else []  # a film that was there stays when its next job is stopped
    shaped={x["file"]:x["to"] for x in ctx["exports"] if x["to"]!="review"} if ctx and files else {}; files+=[g for n in shaped if (g:=OUTDIR/n).is_file()]
    if kind=="logo" and files and (line:=f.with_suffix(".svg")).is_file(): files.append(line)
    if kind=="workflow" and files: files=[g for n in about(f).get("made") or [f.name] if (g:=OUTDIR/n).is_file()]
    if kind=="object" and files and (view:=f.with_suffix(".view.png")).is_file(): files.append(view)
    if kind=="poster" and files: n=len(read_poster(jid)["poster"]["pages"]); files=[f.with_name(x) for x in (*(f"{jid}.{k}.png" for k in poster.SIZES),*(f"{jid}.{k}.{i}.png" for i in range(2,n+2) for k in poster.SWIPED),*[f"{jid}.portrait.pdf"]*(n>0),f"{jid}.print.pdf")]  # laid out when they are fetched
    return {"id":jid,"kind":kind,"status":state,"step":": ".join(filter(None,(j.get("part"),j["step"]))) if state in ("queued","running") else None,"error":error,
            "files":[{"url":f"{base}{ROOT}/files/{f.name}","type":TYPES.get(f.suffix) or KINDS.get(f.suffix[1:],"image"),"name":f.name,**({"platform":shaped[f.name]} if f.name in shaped else {})} for f in files]}
def base_of(request): return str(request.base_url).rstrip("/")

@router.post("/files",status_code=201)
def files_add(file:UploadFile=File(...)):
    """Send a picture, video or sound that jobs can use by its id."""
    sweep(); fid=uuid.uuid4().hex[:12]; f=receive(file,f"api_{fid}")
    try: kind,_=P.probe(f)
    except RuntimeError: kind=None
    if not kind: f.unlink(); raise HTTPException(400,"Slate Studio cannot read this file. Save it as JPG, PNG, MP4, MP3 or WAV and try again.")
    return {"id":fid,"kind":kind,**({} if kind=="image" else {"seconds":round(P.ff_dur(f),2)})}

@router.get("/files/{name}")
def files_get(name:str):
    """Download a result: a name from a job's files, or the id of the job."""
    if m:=re.fullmatch(r"([0-9a-f]{12})\.(?!view\.)(\w+)(?:\.(\d+))?\.(png|pdf)",name):
        got=poster_file(m[1],m[2],m[4],page=m[3] or ""); got.headers["Content-Disposition"]=f'attachment; filename="{name}"'; return got
    if re.fullmatch("[0-9a-f]{12}",name): f=(m:=result(name)) and m.name
    else: f=re.fullmatch(r"[0-9a-f]{12}(_(film|export)[0-9a-f]{8}|\.view)?\.(\w+)",name) and name.rsplit(".")[-1] in (*KINDS,"svg","zip") and name  # results only: not what a film is made of, and not its manifest
    f=f and inside(OUTDIR,f)
    if not f: raise HTTPException(404,"There is no such file.")
    return FileResponse(f,filename=f.name)

@router.post("/jobs",status_code=202)
def jobs_add(request:Request, job:Annotated[Clip|Logo|Poster|Solid|Turntable|Film|Versions|Translation|Dub|Tidy|Workflow,Body(discriminator="kind")]):
    """Make something. The answer comes at once; ask for the job with ?wait=60, or give a callback, to hear when it is ready."""
    far=is_far(request.scope); base=base_of(request)
    if job.callback: may_call(job.callback,far)
    jid={"film":make_film,"versions":make_versions,"translation":make_translation,"logo":make_logo,"poster":make_poster,"object":make_object,"turntable":make_turntable,"dub":make_dub,"tidy":make_tidy,"workflow":make_workflow}.get(job.kind,make_clip)(job)
    if job.callback: threading.Thread(target=call_back,args=(job.callback,jid,base,far),daemon=True).start()
    return {"id":jid,"status":"queued","url":f"{base}{ROOT}/jobs/{jid}"}

@router.get("/jobs")
def jobs_all(request:Request, limit:int=Query(20,ge=1,le=200)):
    """Jobs and finished work, the newest first."""
    at={i["id"]:i["at"] for i in results()}|{c["fid"]:mtime(film.manifest(c["fid"])) for c in film.all_films() if c and c.get("file")}
    at|={i:j["at"] for i,j in list(JOBS.items()) if j.get("kind")}
    out=[]
    for jid in sorted(at,key=at.get,reverse=True):
        if len(out)==limit: break
        try: out.append(show(jid,base_of(request)))
        except HTTPException: pass  # deleted a moment ago
    return {"jobs":out}

@router.get("/jobs/{id}")
async def jobs_get(request:Request, id:str, wait:float=Query(0,ge=0,le=60,description="Seconds to wait for the end of the job.")):
    end=time.monotonic()+wait
    while running(id) and time.monotonic()<end: await asyncio.sleep(.2)
    return await run_in_threadpool(show,id,base_of(request))

@router.delete("/jobs/{id}")
def jobs_stop(request:Request, id:str):
    """Stop a job. What is finished of a film stays."""
    show(id,""); cancel(id); return show(id,base_of(request))

@router.get("/options")
def options():
    """Every value that a job may have, and which models are missing."""
    return {**store.options(),**store.models(),"library":[{k:e[k] for k in ("id","name","kind","look","about")} for e in library.entries() if e["kind"]!="voice"],"workflows":[{k:w[k] for k in ("id","name","makes")} for w in flows()["items"]],"missing":[{k:s[k] for k in ("id","name","job")} for s in MODEL_SETS if not M.has(s["id"])]}

@router.get("/workflows/{id}")
def workflow(id:str):
    """One of your workflows with its fields: what you can give, and what it does without it."""
    return flow_show(id)

@router.get("/openapi.json",include_in_schema=False)
def openapi(): return get_openapi(title="Slate Studio API",version="1",routes=router.routes)
@router.get("/docs",include_in_schema=False)
def docs(): return get_swagger_ui_html(openapi_url=ROOT+"/openapi.json",title="Slate Studio API")

# ================= CALLBACKS =================
def may_call(url, far):
    """Who sits at another computer may not make Slate call services of this one: they trust it, Slate itself does too."""
    try: u=urlsplit(url); port=u.port or (443 if u.scheme=="https" else 80)
    except ValueError: u=None
    if not u or u.scheme not in ("http","https") or not u.hostname: raise HTTPException(400,"callback: give a whole address that starts with http:// or https://.")
    if not far: return
    # shortcut: the name is looked up again for the call itself, connect to the address checked here when keys go to people you do not trust
    try: found=[ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(u.hostname,port,type=socket.SOCK_STREAM)]
    except (OSError,UnicodeError): raise HTTPException(400,"callback: this address does not exist.")
    if any((ip:=getattr(a,"ipv4_mapped",None) or a).is_loopback or ip.is_link_local or ip.is_unspecified for a in found): raise HTTPException(400,"callback: from another computer it cannot go to localhost. Use the network address of the computer that should hear of it.")

class Straight(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None  # it could lead to where may_call refuses to go
def call_back(url, jid, base, far):
    """Tell another tool that the job has ended. shortcut: a callback is lost when Slate stops before it, keep them on the disk when that matters."""
    while running(jid): time.sleep(.2)
    for pause in (*PAUSES,None):
        try:
            may_call(url,far); ask=urllib.request.Request(url,json.dumps(show(jid,base)).encode(),{"Content-Type":"application/json","User-Agent":"slate-studio"})
            with urllib.request.build_opener(Straight).open(ask,timeout=15): return
        except Exception as e: print("callback:",jid,repr(e)[:200])
        if pause is None: return
        time.sleep(pause)
