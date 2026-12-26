"""Slate Studio — HTTP: a video, picture, song, sound or voice from one form."""
import os, json, shutil, uuid
from pathlib import Path
import animate, draw, film, library, planner, rig
import models as M
import motion as moving
import pipeline as P
from config import *
from fastapi import APIRouter, Form, Body, File, UploadFile, HTTPException
from web.common import receive
from web.jobs import start_job

router=APIRouter()

def run_job(j, jid, p):
    src=p["src"]; draws=p["kind"]=="image" and p["topic"] and not p["refs"] or p["kind"]=="video" and not src; moves=p["kind"]=="video" and not (src and P.probe(src)[0]=="video") and not (p["lips"] and p["voicetext"].strip())
    for model,as_,on in ((p["imgmodel"],"picture",draws),(p["vidmodel"],"video",moves)):
        if on and model.startswith(rig.MARK): j["step"]="Checking your workflow"; rig.ready(model,as_,p["lora"] if as_=="picture" and rig.takes(model,p["lora"]) else "")
    if p["imgmodel"]=="auto" and (p["kind"]=="image" and p["topic"] or p["kind"]=="video" and not src):  # AI picks the image model from the topic
        j["step"]="Choosing an image model"; p["imgmodel"]=planner.pick_model(p["topic"], P.image_models(p["lora"]))
    if p["kind"]=="music":
        j["step"]="Remixing your music" if src else "Composing music"; args=[]
        if src: args=[P.own_sound(src,OUTDIR/f"{jid}_song.wav",p["musicseconds"],loop=True),p["change"]]
        a=P.g_music(p["musicstyle"] or p["topic"], p["musicseconds"], *args, ends=True, **p["song"]); dst=OUTDIR/f"{jid}_made{a.suffix}"; shutil.copy(a,dst)
    elif p["kind"]=="voice":
        j["step"]="Speaking"; a=P.g_voice(p["topic"],**p["speech"]); dst=OUTDIR/f"{jid}_made.wav"; os.replace(a,dst)
    elif p["kind"]=="image":
        a=src and P.own_photo(src,OUTDIR/f"{jid}_start.png")
        if p["refs"]: j["step"]="Drawing from your pictures"; a=P.klein(p["scene"],[P.own_photo(f,f.with_suffix(".png")) for f in p["refs"]],p["w"],p["h"])
        elif p["topic"]: j["step"]=f"Drawing with {rig.title(p['imgmodel']) if p['imgmodel'].startswith(rig.MARK) else draw.titles().get(p['imgmodel'],p['imgmodel'])}"; a=P.picture(p["scene"],p["imgmodel"],p["w"],p["h"],p["lora"],src=a,change=p["change"])
        dst=OUTDIR/f"{jid}_made{'.png' if p['cutout'] else a.suffix}"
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
            else: j["step"]="Drawing the first image"; start=P.first_frame(p["first"],p["imgmodel"],w,h,jid,p["lora"])
            if voice and p["lips"]:
                j["step"]="Animating, the lips follow the voice"; video=P.talk(start,voice,f'{p["topic"]}. The person speaks, the lips clearly forming the words: "{p["voicetext"]}"',p["seconds"],w,h,OUTDIR/f"{jid}_raw.mp4",fps); P.glide(video,p["motion"])
                voice=P.build_track([(None,P.LEAD),(voice,P.ff_dur(video))],P.ff_dur(video),OUTDIR/f"{jid}_said.wav"); tmp.append(voice)
            else:
                video=P.render_one_scene(bp,frames,start,w,h,f"{jid}_raw",lambda part:j.__setitem__("step","Animating"+(f", {part}" if part else "")),fps,model=animate.films(p["vidmodel"],p["motion"],p["roomy"]))
                if (heard:=OUTDIR/f"{jid}_raw_sound.wav").is_file() and not p["sfx"]: sfx=heard  # a workflow can make its own
            if p["motion"]=="handheld": P.handheld(video)
        if p["detail"]: tmp.append(video); video=P.detail(video,OUTDIR/f"{jid}_large.mp4",fps,lambda part:j.__setitem__("step","Drawing fine detail"+(f", {part}" if part else "")))
        dur=P.ff_dur(video); tmp.append(video)
        if p["sfx"]: j["step"]="Making sound effects"; sfx=P.g_sfx(p["topic"],dur)
        if p["music"]: j["step"]="Composing music"; music=P.g_music(p["musicstyle"] or p["topic"],dur,**p["song"])
        j["step"]="Mixing the sound"; mixed=P.master_mix(video,voice,music,sfx,OUTDIR/f"{jid}_mixed.mp4"); tmp.append(mixed)
        dst=OUTDIR/f"{jid}_made.mp4"
        short=film.LARGE.get(p["upscale"],0)
        if short and not (p["detail"] and short==P.LARGE): j["step"]=f"Upscaling to {p['upscale']}"; P.upscale_video(mixed,dst,short)
        else: shutil.copy(mixed,dst)
        for f in tmp: rid(f)
    P.check_stop(); (OUTDIR/f"{jid}.json").write_text(json.dumps({"title":(p["topic"] or p["name"])[:200],"kind":p["kind"],"asked":p["asked"],**({"take":p["take"]} if p["take"] else {})}),encoding="utf-8")
    os.replace(dst,made:=OUTDIR/f"{jid}{dst.suffix}"); return made.name  # last and at once: a list never shows half a file, and none stays after a failure

def speech(voice, instruct, speed, effect, seed, how):
    """The voice settings of a request, as g_voice takes them. instruct: a description of a voice; a chosen voice needs none. how: the way it speaks."""
    if effect not in ("",*VOICE_EFFECTS): raise HTTPException(400,"unknown effect")
    try: who=library.speaks(voice)
    except KeyError: raise HTTPException(404,"This voice is not in your library any more.")
    return {**who,"instruct":"" if voice else instruct.strip()[:300],"speed":0 if speed==1 else max(0.5,min(1.5,speed)),"effect_preset":effect,"seed":seed,**({"how":how} if (how:=how.strip()[:120]) else {})}

NO_CHANGE="Changing a video needs Bernini-R. You can download it on the Models page."

NO_DETAIL="Drawing fine detail needs SeedVR2. You can download it on the Models page, or enlarge without it."
def can_animate(model):
    """Refuse a video model that is not whole now, not when it is its turn."""
    if model.startswith(rig.MARK): return  # the job asks ComfyUI first of all, see film.workflows_ready
    try: animate.pick(model)
    except RuntimeError as e: raise HTTPException(400,str(e))
@router.post("/generate")
def generate(kind:str=Form("video"),topic:str=Form(""),motion:str=Form("static"),seconds:float=Form(5),imgmodel:str=Form("auto"),vidmodel:str=Form("auto"),lora:str=Form(""),
    sfx:bool=Form(False),music:bool=Form(False),musicstyle:str=Form(""),voicetext:str=Form(""),voice:str=Form(""),
    musicseconds:float=Form(30),fmt:str=Form("Square 1:1 (640²)"),cw:int=Form(0),ch:int=Form(0),upscale:str=Form("None"),detail:bool=Form(False),
    file:UploadFile=File(None),change:float=Form(0.5),restyle:bool=Form(False),cutout:bool=Form(False),refs:list[UploadFile]=File([]),look:str=Form(""),shot:str=Form(""),angle:str=Form(""),lens:str=Form(""),light:str=Form(""),fps:int=Form(24),lips:bool=Form(False),
    tempo:int=Form(0),key:str=Form(""),beat:str=Form("4"),lyrics:str=Form(""),lyrics_lang:str=Form("en"),instruct:str=Form(""),how:str=Form(""),speed:float=Form(1.0),effect:str=Form(""),seed:int=Form(0),take:int=Form(0)):
    """file: the user's own picture (image, video), video (video) or song (music) to start from; change: how far a redraw or remix may go.
    refs: pictures to draw a new one from, or for restyle to put in the video, called image 1, image 2, ... in the topic. restyle: change the video as the topic says. kind voice: the topic is spoken.
    cutout: a picture with a clear ground; without a topic only the background of the file goes. take: which of several with the same words this is; its title says so."""
    asked={k:v for k,v in locals().items() if isinstance(v,(str,int,float)) and v and k!="take"}|{"files":bool(file and file.filename or any(f.filename for f in refs))}  # kept with the result, so that the page can ask again with a change
    if kind not in ("video","image","music","voice") or fps not in FPS or motion not in MOTION_EN or beat not in ("2","3","4","6") or key not in ("",*KEYS): raise HTTPException(400,"unknown choice")
    cutout=cutout and kind=="image"; topic=topic.strip()
    if not (topic or cutout and file and file.filename): raise HTTPException(422,"Say in words what you want.")
    if cutout and not M.has("cutout"): raise HTTPException(400,"Removing a background needs the Cut-out models. You can download them on the Models page.")
    said=speech(voice,instruct,speed,effect,seed,how); refs=[f for f in refs if f.filename][:4]
    restyle=restyle and kind=="video"
    if restyle and not M.has("change"): raise HTTPException(400,NO_CHANGE)
    if refs and kind=="image" and not M.has("references"): raise HTTPException(400,"Drawing from pictures needs FLUX.2 klein. You can download it on the Models page.")
    if sfx and kind=="video" and not M.has("effects"): raise HTTPException(400,"Sound effects need Stable Audio 3. You can download it on the Models page.")
    if detail and upscale in film.LARGE and kind=="video" and not M.has("detail"): raise HTTPException(400,NO_DETAIL)
    if kind=="video" and not restyle: can_animate(vidmodel)
    if kind=="image" and imgmodel.startswith(rig.MARK) and file and file.filename and topic and not refs: raise HTTPException(400,"This workflow draws from words alone. Choose another picture model to change a picture.")
    if kind in ("video","image") and not (file and file.filename or refs or imgmodel.startswith(rig.MARK)):
        try: P.image_models(lora)
        except RuntimeError as e: raise HTTPException(400,str(e))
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
    told=lambda *seen: ", ".join(x for x in (LOOKS.get(look),*seen,topic.rstrip(" ,"),LIGHTS.get(light),LENSES.get(lens),"on a plain light background, nothing else in the picture" if cutout else "") if x)
    p=dict(asked=asked,take=max(0,take),kind=kind,topic=topic,cutout=cutout,name=Path(file.filename).stem if src else "",restyle=restyle and topic.rstrip(" .")+(f". Give the whole video this look: {LOOKS[look]}" if look in LOOKS else ""),motion=motion,seconds=max(1,min(60,seconds)),imgmodel=imgmodel,vidmodel=vidmodel,lora=lora,sfx=sfx,music=music,musicstyle=musicstyle,
        voicetext=voicetext,musicseconds=max(5,min(240,musicseconds)),w=w,h=h,upscale=upscale,detail=detail and upscale in film.LARGE and min(w,h)<P.LARGE,src=src,change=max(0.05,min(1,change)),
        fps=fps,lips=lips,scene=told(SHOTS.get(shot),ANGLES.get(angle)),first=told(*moving.begins(motion,shot,angle)),roomy=shot in WIDE or not shot and not src,refs=[receive(f,jid) for f in refs] if kind=="image" or restyle else [],
        song={k:v for k,v in (("tempo",tempo and max(40,min(220,tempo))),("key",key),("beat",beat if beat!="4" else ""),("lyrics",lyrics.strip()[:4000]),("language",lyrics_lang if lyrics.strip() else "")) if v},
        speech=said)
    for f in p["refs"]:
        try: ok=P.probe(f)[0]=="image"
        except RuntimeError: ok=False
        if not ok:
            for x in OUTDIR.glob(f"{jid}_*"): x.unlink(missing_ok=True)
            raise HTTPException(400,"One of these files is not a picture Slate Studio can read.")
    def clean():
        for f in OUTDIR.glob(f"{jid}_*"): rid(f)  # the upload and what was made from it, also after a stop
    return start_job(jid, lambda j: run_job(j,jid,p), done=clean, kind=kind, title=film.called(topic or p["name"]))

@router.post("/voice/try")
def voice_try(text:str=Body(...), voice:str=Body(""), instruct:str=Body(""), how:str=Body(""), speed:float=Body(1.0), effect:str=Body(""), seed:int=Body(0), steady:bool=Body(True)):
    """Say something in a voice, to hear it before it is used. steady: ZONOS3-Mini may say it; False for a narrator, whom VoxCPM2 reads."""
    if not text.strip(): raise HTTPException(400,"Write something to say.")
    said=speech(voice,instruct,speed,effect,seed,how); jid=uuid.uuid4().hex[:12]
    def work(j):
        j["step"]="Speaking"; old=sorted(OUTDIR.glob("try_*.wav"),key=mtime)[:-9]
        out=P.g_voice(text[:500],**said,steady=steady)
        dst=OUTDIR/f"try_{jid}.wav"; os.replace(out,dst)
        for f in old: film.discard(f.name)
        return dst.name
    return start_job(jid,work)
