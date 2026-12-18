"""Slate Studio — HTTP layer: FastAPI app, job state and endpoints.
Media engine in pipeline.py, planning in planner.py, verification in qc.py, config in config.py."""
import sys, os, json, uuid, threading, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I/embedded python: script dir not on sys.path
import planner, reviewer
from config import *
from pipeline import *
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse

app = FastAPI(); JOBS = {}; STATE = {}  # STATE[fid]: render context kept after a film, for per-scene regenerate

def finalize(fid, clips, narr_wavs, synopsis, music_prompt, do_music, do_sfx, upscale):
    """Stitch scene clips + (narration/music/sfx) -> mastered final. Reused by initial render and regenerate."""
    j=JOBS[fid]
    narr=[(narr_wavs[i], ff_dur(c)) for i,c in enumerate(clips)]  # durations from current clips
    j["step"]="Stitching scenes..."
    silent=OUTDIR/f"{fid}_silent.mp4"; concat_clips(clips, silent); dur=ff_dur(silent)
    voice=mus=sfxp=None
    if any(narr_wavs):
        j["step"]="Placing narration..."; voice=build_voice_track(narr, dur, OUTDIR/f"{fid}_voice.wav")
    if do_sfx: j["step"]="Generating sound effects..."; sfxp=g_sfx(silent, synopsis, dur)
    if do_music: j["step"]="Generating music..."; mus=g_music(music_prompt, dur)
    j["step"]="Mixing audio (mastering)..."
    mixed=OUTDIR/f"{fid}_mixed.mp4"; master_mix(silent, voice, mus, sfxp, mixed)
    final=OUTDIR/f"{fid}.mp4"
    if upscale and upscale!="None":
        j["step"]=f"Upscaling to {upscale}..."; upscale_video(mixed, final, 2160 if "4K" in upscale else 1080)
    else: shutil.copy(mixed, final)
    return final.name

# ================= SIMPLE MODES (video / image / music) =================
def run_job(jid, p):
    j=JOBS[jid]
    try:
        if p.get("imgmodel")=="auto" and p["kind"]!="music":  # AI picks the image model from the topic
            j["step"]="AI picking model..."; p["imgmodel"]=planner.pick_model(p["topic"], image_models())
            j["step"]=f"Model: {p['imgmodel']}"
        if p["kind"]=="music":
            j["step"]="Generating music (ACE-Step)..."
            a=g_music(p.get("musicstyle") or p["topic"], float(p.get("musicseconds") or 30))
            dst=OUTDIR/f"{jid}{a.suffix}"; shutil.copy(a,dst)
            j["result"]={"type":"audio","file":dst.name}
        elif p["kind"]=="image":
            j["step"]="Generating image..."
            imgs=swarm_gen({"images":1,"prompt":p["topic"],"model":p["imgmodel"],"steps":8,"cfgscale":1,
                "sampler":"res_multistep","scheduler":"simple","width":p["width"],"height":p["height"]})
            src=swarm_file(imgs[-1]); dst=OUTDIR/f"{jid}.png"; shutil.copy(src,dst)
            j["result"]={"type":"image","file":dst.name}
        else:
            m=MOTIONS.get(p["motion"],""); bp=p["topic"]+(f", {m}" if m else "")
            segs=[(bp,f) for f in chunk_frames(p["frames"])]
            j["step"]=f"Generating video ({p['motion']}) — {p['vw']}×{p['vh']}, {len(segs)} clips, 32fps..."
            clips=render_chain(segs,p["vw"],p["vh"],p.get("imgmodel") or "z_image_turbo_bf16",
                               lambda s:j.__setitem__("step",s),jid)
            video=OUTDIR/f"{jid}_raw.mp4"; concat_clips(clips,video)
            vdur=ff_dur(video); tracks=[]
            if p["sfx"]:
                j["step"]="Generating sound effects (MMAudio)..."; tracks.append(g_sfx(video,p["topic"],vdur))
            if p["music"]:
                j["step"]="Generating music (ACE-Step)..."; tracks.append(g_music(p.get("musicstyle") or p["topic"],vdur))
            if p["voice"] and p.get("voicetext"):
                j["step"]="Generating voiceover..."; tracks.append(g_voice(p["voicetext"]))
            j["step"]="Combining..."; mixed=OUTDIR/f"{jid}_mixed.mp4"; combine(video,tracks,mixed)
            dst=OUTDIR/f"{jid}.mp4"
            if p.get("upscale") and p["upscale"]!="None":
                j["step"]=f"Upscaling to {p['upscale']}..."; upscale_video(mixed,dst,2160 if '4K' in p['upscale'] else 1080)
            else: shutil.copy(mixed,dst)
            j["result"]={"type":"video","file":dst.name}
        j["status"]="done"; j["step"]="Done"
    except Exception as e:
        j["status"]="error"; j["error"]=str(e)[:600]

@app.get("/", response_class=HTMLResponse)
def index(): return INDEX_HTML.read_text(encoding="utf-8")

@app.get("/options")
def options():
    try:
        s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
        r=jpost(SWARM+"/API/ListModels",{"session_id":s,"path":"","depth":2,"subtype":"Stable-Diffusion"})
        models=[f["name"] for f in r.get("files",[])]
    except Exception: models=["z_image_turbo_bf16"]
    return {"motions":list(MOTIONS.keys()),"models":models,"image_models":image_models(),
            "formats":list(FORMATS.keys())+["Custom"],"upscales":["None","1080p","4K"]}

@app.post("/generate")
def generate(kind:str=Form("video"),topic:str=Form(...),motion:str=Form("Static (none)"),
    frames:int=Form(49),width:int=Form(1024),height:int=Form(1024),imgmodel:str=Form("auto"),
    sfx:bool=Form(False),music:bool=Form(False),musicstyle:str=Form(""),voice:bool=Form(False),voicetext:str=Form(""),
    musicseconds:float=Form(30),fmt:str=Form("Square 1:1 (640²)"),cw:int=Form(0),ch:int=Form(0),upscale:str=Form("None")):
    jid=uuid.uuid4().hex[:12]; vw,vh=resolve_fmt(fmt,cw,ch)
    JOBS[jid]={"status":"running","step":"Starting...","result":None,"error":None}
    threading.Thread(target=run_job,args=(jid,dict(kind=kind,topic=topic,motion=motion,frames=frames,
        width=width,height=height,imgmodel=imgmodel,sfx=sfx,music=music,musicstyle=musicstyle,
        voice=voice,voicetext=voicetext,musicseconds=musicseconds,vw=vw,vh=vh,upscale=upscale)),daemon=True).start()
    return {"job_id":jid}

@app.get("/status/{jid}")
def status(jid:str): return JSONResponse(JOBS.get(jid,{"status":"unknown"}))

@app.get("/outputs/{name}")
def out(name:str):
    f=OUTDIR/name; return FileResponse(f) if f.exists() else JSONResponse({"error":"not found"},status_code=404)

@app.get("/gallery")
def gallery():
    """Delivered outputs (jid.ext — intermediates like _raw/_scene/_thumb excluded), newest first."""
    VID={"mp4","webm"}; AUD={"wav","flac","mp3"}; IMG={"png","jpg","jpeg"}
    def final(name):
        stem,_,ext=name.rpartition("."); ext=ext.lower()
        return len(stem)==12 and all(c in "0123456789abcdef" for c in stem) and ext in VID|AUD|IMG
    items=[]
    for f in sorted(OUTDIR.glob("*"), key=lambda p:p.stat().st_mtime, reverse=True):
        if f.is_file() and final(f.name):
            ext=f.suffix.lower().lstrip("."); t="video" if ext in VID else "audio" if ext in AUD else "image"
            items.append({"file":f.name,"type":t})
            if len(items)>=48: break
    return {"items":items}

# ================= FILM / AD (long, frame-chained) =================
@app.post("/film/plan")
def film_plan(synopsis:str=Form(...), scenes:int=Form(4), lang:str=Form("en"), mode:str=Form("film"), cta:str=Form("")):
    """Synopsis/brief -> scene plan (for preview/editing before render). mode=film|ad; lang=narration language."""
    ln=LANG_NAMES.get(lang,"English"); n=max(1,min(8,int(scenes)))
    p=planner.plan_ad(synopsis, n, ln, cta) if mode=="ad" else planner.plan_film(synopsis, n, ln)
    if not p: return JSONResponse({"error":"planner failed (is the local LLM running?)"},status_code=502)
    return p  # {style, scenes}

@app.post("/film/create")
def film_create(synopsis:str=Form(...), seconds_per:int=Form(3), music:bool=Form(False), musicstyle:str=Form(""),
        sfx:bool=Form(False), fmt:str=Form("Square 1:1 (640²)"), cw:int=Form(0), ch:int=Form(0), upscale:str=Form("None"),
        imgmodel:str=Form("auto"), use_planner:bool=Form(True), scenes:int=Form(4), narrate:bool=Form(True),
        qc_check:bool=Form(True), plan_json:str=Form(""), lang:str=Form("en"), autofix:bool=Form(True)):
    fid=uuid.uuid4().hex[:12]; w,h=resolve_fmt(fmt,cw,ch)
    JOBS[fid]={"status":"running","step":f"Preparing film ({w}×{h})...","result":None,"error":None,"qc":None,"scenes_done":[]}
    def work():
        j=JOBS[fid]
        try:
            plan=None
            if plan_json.strip():  # edited plan from the UI -> use it, skip the planner
                try: plan=planner.normalize_plan(json.loads(plan_json))
                except Exception: plan=None
            if plan is None and use_planner:
                plan=planner.plan_film(synopsis, max(1,min(8,int(scenes))), LANG_NAMES.get(lang,"English"))
            scene_defs=[]; narr=[]; intents=[]  # narr:(wav|None,seconds); intents:(visual,narration) for QC
            if plan:
                style=plan.get("style",""); sc_list=plan["scenes"]
                for i,sc in enumerate(sc_list):
                    sec=int(sc["seconds"]); wav=None
                    if narrate and sc["narration"]:
                        j["step"]=f"Generating narration {i+1}/{len(sc_list)}..."
                        wav=g_voice(sc["narration"], lang); sec=max(sec, int(ff_dur(wav)+0.8))  # clip must cover narration
                    narr.append((wav,sec)); intents.append((sc["visual"], sc["narration"]))
                    mv=MOTION_EN.get(sc["motion"],"")
                    pr=((style+", ") if style else "")+sc["visual"]+(f", {mv}" if mv else "")  # style anchor on every scene
                    scene_defs.append({"prompt":pr,"frames":sec*16+1})
                music_prompt=musicstyle or ", ".join(dict.fromkeys(s["music_mood"] for s in sc_list if s["music_mood"])) or synopsis
            else:
                scene_list=[s.strip() for s in synopsis.replace("\n",".").split(".") if s.strip()][:8] or [synopsis]
                sec=max(2,int(seconds_per))
                scene_defs=[{"prompt":sc,"frames":sec*16+1} for sc in scene_list]; narr=[(None,sec)]*len(scene_list)
                intents=[(sc,"") for sc in scene_list]; music_prompt=musicstyle or synopsis
            mdl=imgmodel
            if mdl=="auto":  # AI picks the image model from the film's style (Auto vs Analog)
                j["step"]="AI picking model..."; mdl=planner.pick_model((plan.get("style","") if plan else "") or synopsis, image_models()); j["step"]=f"Model: {mdl}"
            j["step"]=f"{len(scene_defs)} scenes. Generating video..."
            def on_scene(i, clip):  # live progress: a thumbnail per finished scene
                th=frame_at(clip, ff_dur(clip)/2, OUTDIR/f"{fid}_thumb{i}.png")
                j["scenes_done"].append({"scene":i+1,"thumb":th.name})
            clips,starts=render_scene_clips(scene_defs, w, h, mdl, lambda s:j.__setitem__("step",s), fid, on_scene=on_scene)
            # QC + self-correct BEFORE stitching: re-render low-scoring scenes once, keep the better
            if qc_check:
                j["step"]="Verifying scenes (QC)..."; report=[]
                for i,c in enumerate(clips):
                    fr=frame_at(c, ff_dur(c)/2, OUTDIR/f"{fid}_qc{i}.png")
                    report.append(reviewer.verify_scene(str(fr), intents[i][0], intents[i][1]) or {"match":None,"depicts":"","issues":"VLM unavailable"})
                if autofix:
                    for i,v in enumerate(report):
                        if v.get("match") is not None and v["match"]<QC_REGEN_THRESHOLD:
                            j["step"]=f"Improving scene {i+1} (QC {v['match']})..."
                            cand,_,_=render_one_scene(scene_defs[i], starts[i], w, h, mdl, fid, i, suffix="r")
                            fr=frame_at(cand, ff_dur(cand)/2, OUTDIR/f"{fid}_qc{i}r.png")
                            cv=reviewer.verify_scene(str(fr), intents[i][0], intents[i][1])
                            if cv and (cv.get("match") or 0)>v["match"]: clips[i]=cand; cv["regenerated"]=True; report[i]=cv
                j["qc"]=[{"scene":i+1, **report[i]} for i in range(len(report))]
            narr_wavs=[w for w,_ in narr]
            STATE[fid]={"scene_defs":scene_defs,"starts":starts,"clips":clips,"intents":intents,"narr_wavs":narr_wavs,
                "w":w,"h":h,"imgmodel":mdl,"synopsis":synopsis,"music_prompt":music_prompt,
                "music":music,"sfx":sfx,"upscale":upscale,"qc":j.get("qc")}  # kept for per-scene regenerate
            fn=finalize(fid, clips, narr_wavs, synopsis, music_prompt, music, sfx, upscale)
            j["result"]={"type":"video","file":fn}; j["status"]="done"; j["step"]="Film ready"
        except Exception as e:
            j["status"]="error"; j["error"]=str(e)[:600]
    threading.Thread(target=work,daemon=True).start(); return {"job_id":fid}

@app.post("/film/regenerate-scene")
def regenerate_scene(fid:str=Form(...), scene:int=Form(...)):
    """Re-render one scene of a finished film (new seed, same start frame), re-verify, re-stitch."""
    st=STATE.get(fid)
    if not st: return JSONResponse({"error":"film state not found (regenerate works only on the latest run)"},status_code=404)
    i=int(scene)-1
    if i<0 or i>=len(st["clips"]): return JSONResponse({"error":"bad scene index"},status_code=400)
    j=JOBS.setdefault(fid,{}); j.update({"status":"running","step":f"Regenerating scene {scene}...","error":None})
    def work():
        try:
            cand,_,_=render_one_scene(st["scene_defs"][i], st["starts"][i], st["w"], st["h"], st["imgmodel"], fid, i, suffix="m"+uuid.uuid4().hex[:4])
            st["clips"][i]=cand
            j["step"]=f"Verifying scene {scene} (QC)..."
            fr=frame_at(cand, ff_dur(cand)/2, OUTDIR/f"{fid}_qc{i}m.png")
            v=reviewer.verify_scene(str(fr), st["intents"][i][0], st["intents"][i][1]) or {"match":None,"depicts":"","issues":"VLM unavailable"}
            v={"scene":scene, **v, "regenerated":True}
            if not st.get("qc"): st["qc"]=[{"scene":k+1} for k in range(len(st["clips"]))]
            st["qc"][i]=v; j["qc"]=st["qc"]
            fn=finalize(fid, st["clips"], st["narr_wavs"], st["synopsis"], st["music_prompt"], st["music"], st["sfx"], st["upscale"])
            j["result"]={"type":"video","file":fn}; j["status"]="done"; j["step"]="Film ready"
        except Exception as e:
            j["status"]="error"; j["error"]=str(e)[:600]
    threading.Thread(target=work,daemon=True).start(); return {"job_id":fid}

# ================= MAINTENANCE =================
@app.post("/refresh")
def refresh():
    """Rescan models (so newly added ones show up)."""
    try:
        s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
        jpost(SWARM+"/API/TriggerRefresh",{"session_id":s})
        r=jpost(SWARM+"/API/ListModels",{"session_id":s,"path":"","depth":2,"subtype":"Stable-Diffusion"})
        return {"ok":True,"models":[f["name"] for f in r.get("files",[])],"image_models":image_models()}
    except Exception as e: return {"ok":False,"error":str(e)[:200]}

@app.post("/update")
def update():
    """Update backend components: SwarmUI (UpdateAndRestart) + ComfyUI. SwarmUI restarts."""
    def work():
        try:
            s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
            jpost(SWARM+"/API/UpdateAndRestart",{"session_id":s,"updateComfy":True},timeout=600)
        except Exception: pass
    threading.Thread(target=work,daemon=True).start()
    return {"ok":True,"note":"SwarmUI + ComfyUI are updating and restarting (~1-2 min). Ready when the health light turns green again."}

@app.get("/health")
def health():
    def ok(u):
        try: urllib.request.urlopen(u,timeout=3); return True
        except Exception: return False
    return {"swarmui":ok(SWARM+"/"),"voicestudio":ok(VOICE+"/.well-known/voicestudio-speech")}

if __name__=="__main__":
    import uvicorn; uvicorn.run(app,host="127.0.0.1",port=7860)
