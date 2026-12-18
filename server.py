"""AI-Studio Lite: basit arayüz, arka planda SwarmUI motoru.
Video (SwarmUI) + SFX/Müzik (SwarmUI'nin ComfyUI'si, ComfyBackendDirect) + Seslendirme (VoiceStudio) + birleştirme (ffmpeg)."""
import sys, os, json, uuid, time, random, shutil, threading, urllib.request, urllib.error, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I/embedded python: script dizini path'te değil
import planner, qc
from pathlib import Path
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse

SWARM = "http://127.0.0.1:7801"
COMFY = SWARM + "/ComfyBackendDirect"          # SwarmUI'nin yönettiği ComfyUI (ses grafikleri)
VOICE = "http://127.0.0.1:3900"                # VoiceStudio TTS
SWARM_OUT = Path(r"D:/AI-Studio/SwarmUI/Output")
COMFY_OUT = Path(r"D:/AI-Studio/ComfyUI/ComfyUI_windows_portable/ComfyUI/output")
HERE = Path(__file__).parent
OUTDIR = HERE / "outputs"; OUTDIR.mkdir(exist_ok=True)
import imageio_ffmpeg
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

LORA = (" <video> <lora:wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise:1> "
        "<videoswap> <lora:wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise:1>")
VIDEO_CORE = {"videomodel":"wan2.2_i2v_high_noise_14B_fp8_scaled",
    "videoswapmodel":"wan2.2_i2v_low_noise_14B_fp8_scaled","videoswappercent":0.5,"videosteps":4,"videocfg":1,
    "videofps":16,"videoframeinterpolationmethod":"RIFE","videoframeinterpolationmultiplier":2}
def base_params(model, w, h):
    """Base/ilk-kare görsel parametreleri. z-image turbo için özel; diğerlerinde SwarmUI varsayılanları."""
    b={"model":model,"width":int(w),"height":int(h)}
    if "z_image" in model or "z-image" in model:
        b.update({"steps":8,"cfgscale":1,"sampler":"res_multistep","scheduler":"simple"})
    return b
FORMATS = {  # 16GB'a uygun, Wan için 16'nın katı
    "Square 1:1 (640²)": (640,640),
    "YouTube 16:9 (832×480)": (832,480),
    "YouTube HD 16:9 (1280×720) — heavy": (1280,720),
    "Shorts 9:16 (480×832)": (480,832),
    "Shorts HD 9:16 (720×1280) — heavy": (720,1280),
    "Cinematic 21:9 (960×416)": (960,416),
}
def resolve_fmt(fmt, cw=0, ch=0):
    if fmt=="Custom" and int(cw)>0 and int(ch)>0:
        r=lambda x:max(16,(int(x)//16)*16); return r(cw),r(ch)
    return FORMATS.get(fmt, (640,640))

MOTIONS = {
    "Düz (hareketsiz)":"", "Dolly In (içeri)":"the camera slowly dollies in toward the subject, cinematic push-in",
    "Dolly Out (dışarı)":"the camera slowly pulls back, revealing the wider scene",
    "Orbit (etrafında)":"the camera smoothly orbits around the subject",
    "Crane Up (yüksel)":"the camera cranes upward in a rising reveal",
    "Bullet Time":"dramatic bullet-time rotation around the subject",
    "Slow Zoom":"slow subtle cinematic zoom in","Handheld (elde)":"handheld camera, subtle natural shake"}
NEG_WAN = "色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走"

app = FastAPI(); JOBS = {}

def jpost(url, obj, timeout=1800):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(obj).encode(),
        headers={"Content-Type":"application/json"}), timeout=timeout).read())
def jget(url, timeout=60):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())

# Planlama beyni ayrı modülde (planner.py). MOTION_EN render tarafı: planner'ın motion etiketi -> İngilizce kamera cümlesi.
LANG_NAMES = {"en":"English","tr":"Turkish","es":"Spanish","de":"German","fr":"French",
    "it":"Italian","pt":"Portuguese","ru":"Russian","ja":"Japanese","zh":"Chinese","ar":"Arabic","hi":"Hindi"}
MOTION_EN = {"static":"","dolly in":"the camera slowly dollies in toward the subject",
    "dolly out":"the camera slowly pulls back revealing the wider scene",
    "orbit":"the camera smoothly orbits around the subject","crane up":"the camera cranes upward in a rising reveal",
    "slow zoom":"slow subtle cinematic zoom in","handheld":"handheld camera, subtle natural shake"}

# ---- SwarmUI (video/görsel) ----
def swarm_gen(req):
    req["session_id"] = jpost(SWARM+"/API/GetNewSession", {})["session_id"]
    r = jpost(SWARM+"/API/GenerateText2Image", req)
    if r.get("error"): raise RuntimeError("SwarmUI: "+str(r["error"]))
    return r.get("images", [])
def swarm_file(view_path):
    rel = view_path.split("View/",1)[-1] if "View/" in view_path else view_path
    return SWARM_OUT / rel

# ---- ComfyUI (ses grafikleri) via ComfyBackendDirect ----
def comfy_run(graph, timeout=1200):
    pid = jpost(COMFY+"/prompt", {"prompt":graph})["prompt_id"]
    t0 = time.time()
    while time.time()-t0 < timeout:
        h = jget(COMFY+f"/history/{pid}")
        if pid in h:
            st = h[pid].get("status",{})
            if st.get("status_str")=="error": raise RuntimeError("ComfyUI ses: "+json.dumps(st)[:300])
            if st.get("completed") or st.get("status_str")=="success":
                for _,o in h[pid].get("outputs",{}).items():
                    for v in o.values():
                        if isinstance(v,list):
                            for it in v:
                                if isinstance(it,dict) and it.get("filename"):
                                    return COMFY_OUT/it.get("subfolder","")/it["filename"]
                return None
        time.sleep(1.5)
    raise TimeoutError("ses üretimi zaman aşımı")

def g_music(tags, seconds):
    seed=random.randint(1,2**31)
    g={"ck":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"ace_step_v1_3.5b.safetensors"}},
       "te":{"class_type":"TextEncodeAceStepAudio","inputs":{"clip":["ck",1],"tags":tags,"lyrics":"","lyrics_strength":0.99}},
       "zo":{"class_type":"ConditioningZeroOut","inputs":{"conditioning":["te",0]}},
       "la":{"class_type":"EmptyAceStepLatentAudio","inputs":{"seconds":float(seconds),"batch_size":1}},
       "ms":{"class_type":"ModelSamplingSD3","inputs":{"model":["ck",0],"shift":5.0}},
       "ks":{"class_type":"KSampler","inputs":{"model":["ms",0],"positive":["te",0],"negative":["zo",0],"latent_image":["la",0],"seed":seed,"steps":50,"cfg":5.0,"sampler_name":"euler","scheduler":"simple","denoise":1.0}},
       "da":{"class_type":"VAEDecodeAudio","inputs":{"samples":["ks",0],"vae":["ck",2]}},
       "sa":{"class_type":"SaveAudio","inputs":{"audio":["da",0],"filename_prefix":"lite_music"}}}
    return comfy_run(g)

def g_sfx(video_path, prompt, seconds):
    seed=random.randint(1,2**31)
    g={"load":{"class_type":"VHS_LoadVideoPath","inputs":{"video":str(video_path).replace("\\","/"),"force_rate":25,"custom_width":0,"custom_height":0,"frame_load_cap":0,"skip_first_frames":0,"select_every_nth":1}},
       "mm":{"class_type":"MMAudioModelLoader","inputs":{"mmaudio_model":"mmaudio_large_44k_v2_fp16.safetensors","base_precision":"fp16"}},
       "feat":{"class_type":"MMAudioFeatureUtilsLoader","inputs":{"vae_model":"mmaudio_vae_44k_fp16.safetensors","synchformer_model":"mmaudio_synchformer_fp16.safetensors","clip_model":"apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors","mode":"44k","precision":"fp16"}},
       "samp":{"class_type":"MMAudioSampler","inputs":{"mmaudio_model":["mm",0],"feature_utils":["feat",0],"duration":float(seconds),"steps":25,"cfg":4.5,"seed":seed,"prompt":prompt,"negative_prompt":"music, speech, voice","mask_away_clip":False,"force_offload":True,"images":["load",0]}},
       "save":{"class_type":"SaveAudio","inputs":{"audio":["samp",0],"filename_prefix":"lite_sfx"}}}
    return comfy_run(g)

def g_voice(text, lang="en"):
    bnd="----lite"+uuid.uuid4().hex
    body="".join(f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n"
                 for k,v in [("text",text),("language",lang),("engine","omnivoice")])
    body=(body+f"--{bnd}--\r\n").encode("utf-8")
    out=OUTDIR/f"voice_{uuid.uuid4().hex}.wav"
    with urllib.request.urlopen(urllib.request.Request(VOICE+"/generate",data=body,
         headers={"Content-Type":f"multipart/form-data; boundary={bnd}"}),timeout=300) as r:
        out.write_bytes(r.read())
    return out

def ff_dur(p):
    r=subprocess.run([FFMPEG,"-i",str(p)],capture_output=True,text=True)
    for ln in r.stderr.splitlines():
        if "Duration" in ln:
            h,m,s=ln.split("Duration:")[1].split(",")[0].strip().split(":"); return int(h)*3600+int(m)*60+float(s)
    return 0.0

def combine(video, tracks, out):
    vdur=ff_dur(video); cmd=[FFMPEG,"-y","-i",str(video)]
    for a in tracks: cmd+=["-i",str(a)]
    n=len(tracks)
    if n==0: shutil.copy(video,out); return out
    if n==1: cmd+=["-map","0:v:0","-map","1:a:0"]
    else:
        inp="".join(f"[{i+1}:a]" for i in range(n))
        cmd+=["-filter_complex",f"{inp}amix=inputs={n}:duration=longest:normalize=0[a]","-map","0:v:0","-map","[a]"]
    cmd+=["-c:v","copy","-c:a","aac","-b:a","192k","-t",f"{vdur:.3f}",str(out)]
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode!=0: raise RuntimeError("ffmpeg: "+r.stderr[-300:])
    return out

def run_job(jid, p):
    j=JOBS[jid]
    try:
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
def index(): return (HERE/"index.html").read_text(encoding="utf-8")
@app.get("/options")
def options():
    try:
        s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
        r=jpost(SWARM+"/API/ListModels",{"session_id":s,"path":"","depth":2,"subtype":"Stable-Diffusion"})
        models=[f["name"] for f in r.get("files",[])]
    except Exception: models=["z_image_turbo_bf16"]
    return {"motions":list(MOTIONS.keys()),"models":models,"formats":list(FORMATS.keys())+["Custom"],"upscales":["None","1080p","4K"]}
@app.post("/generate")
def generate(kind:str=Form("video"),topic:str=Form(...),motion:str=Form("Düz (hareketsiz)"),
    frames:int=Form(49),width:int=Form(1024),height:int=Form(1024),imgmodel:str=Form("z_image_turbo_bf16"),
    sfx:bool=Form(False),music:bool=Form(False),musicstyle:str=Form(""),voice:bool=Form(False),voicetext:str=Form(""),
    musicseconds:float=Form(30),fmt:str=Form("Square 1:1 (640²)"),cw:int=Form(0),ch:int=Form(0),upscale:str=Form("None")):
    jid=uuid.uuid4().hex[:12]
    vw,vh=resolve_fmt(fmt,cw,ch)
    JOBS[jid]={"status":"running","step":"Starting...","result":None,"error":None}
    threading.Thread(target=run_job,args=(jid,dict(kind=kind,topic=topic,motion=motion,frames=frames,
        width=width,height=height,imgmodel=imgmodel,sfx=sfx,music=music,musicstyle=musicstyle,
        voice=voice,voicetext=voicetext,musicseconds=musicseconds,vw=vw,vh=vh,upscale=upscale)),daemon=True).start()
    return {"job_id":jid}
@app.get("/status/{jid}")
def status(jid:str): return JSONResponse(JOBS.get(jid,{"status":"unknown"}))
@app.get("/outputs/{name}")
def out(name:str):
    f=OUTDIR/name; return FileResponse(f) if f.exists() else JSONResponse({"error":"yok"},status_code=404)
@app.get("/gallery")
def gallery():
    """Teslim edilen çıktılar (jid.ext — ara dosyalar _raw/_scene/_thumb vb. hariç), en yeni önce."""
    VID={"mp4","webm"}; AUD={"wav","flac","mp3"}; IMG={"png","jpg","jpeg"}
    def final(name):
        stem,_,ext=name.rpartition("."); ext=ext.lower()
        return len(stem)==12 and all(c in "0123456789abcdef" for c in stem) and ext in VID|AUD|IMG
    items=[]
    for f in sorted(OUTDIR.glob("*"), key=lambda p:p.stat().st_mtime, reverse=True):
        if f.is_file() and final(f.name):
            ext=f.suffix.lower().lstrip("."); t="video" if ext in VID else "audio" if ext in AUD else "image"
            items.append({"file":f.name,"type":t});
            if len(items)>=48: break
    return {"items":items}
# ================= FİLM MODU (uzun, kare-zincirli) =================
COMFY_IN = Path(r"D:/AI-Studio/ComfyUI/ComfyUI_windows_portable/ComfyUI/input")

def comfy_first_frame(prompt, tag, w=640, h=640):
    """z-image ile ilk kareyi üret -> ComfyUI input'a png yaz, dosya adını dön."""
    seed=random.randint(1,2**31)
    g={"u":{"class_type":"UNETLoader","inputs":{"unet_name":"z_image_turbo_bf16.safetensors","weight_dtype":"default"}},
       "m":{"class_type":"ModelSamplingAuraFlow","inputs":{"model":["u",0],"shift":3.0}},
       "c":{"class_type":"CLIPLoader","inputs":{"clip_name":"qwen_3_4b.safetensors","type":"lumina2","device":"default"}},
       "p":{"class_type":"CLIPTextEncode","inputs":{"clip":["c",0],"text":prompt}},
       "z":{"class_type":"ConditioningZeroOut","inputs":{"conditioning":["p",0]}},
       "l":{"class_type":"EmptySD3LatentImage","inputs":{"width":int(w),"height":int(h),"batch_size":1}},
       "k":{"class_type":"KSampler","inputs":{"model":["m",0],"positive":["p",0],"negative":["z",0],"latent_image":["l",0],"seed":seed,"steps":8,"cfg":1.0,"sampler_name":"res_multistep","scheduler":"simple","denoise":1.0}},
       "v":{"class_type":"VAELoader","inputs":{"vae_name":"ae.safetensors"}},
       "d":{"class_type":"VAEDecode","inputs":{"samples":["k",0],"vae":["v",0]}},
       "s":{"class_type":"SaveImage","inputs":{"images":["d",0],"filename_prefix":f"film_{tag}_frame"}}}
    img=comfy_run(g); dst=COMFY_IN/f"film_{tag}_{uuid.uuid4().hex[:6]}.png"; shutil.copy(img,dst); return dst.name

def swarm_first_frame(prompt, model, w, h, tag):
    """İlk kareyi SwarmUI ile (SEÇİLEN model) üret -> ComfyUI input'a png, dosya adını dön."""
    imgs=swarm_gen({"images":1,"prompt":prompt,**base_params(model,w,h)})
    pics=[x for x in imgs if not x.lower().endswith((".mp4",".webm"))] or imgs
    src=swarm_file(pics[-1]); dst=COMFY_IN/f"film_{tag}_{uuid.uuid4().hex[:6]}.png"; shutil.copy(src,dst); return dst.name

def comfy_i2v(start_name, prompt, frames, w=640, h=640):
    """Wan 2.2 i2v (4-step lightning) + RIFE 32fps. start_name: ComfyUI input'ta bir png."""
    seed=random.randint(1,2**31)
    g={"clip":{"class_type":"CLIPLoader","inputs":{"clip_name":"umt5_xxl_fp8_e4m3fn_scaled.safetensors","type":"wan","device":"default"}},
       "vae":{"class_type":"VAELoader","inputs":{"vae_name":"wan_2.1_vae.safetensors"}},
       "pos":{"class_type":"CLIPTextEncode","inputs":{"clip":["clip",0],"text":prompt}},
       "neg":{"class_type":"CLIPTextEncode","inputs":{"clip":["clip",0],"text":NEG_WAN}},
       "img":{"class_type":"LoadImage","inputs":{"image":start_name}},
       "mhi":{"class_type":"UNETLoader","inputs":{"unet_name":"wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors","weight_dtype":"default"}},
       "mlo":{"class_type":"UNETLoader","inputs":{"unet_name":"wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors","weight_dtype":"default"}},
       "lhi":{"class_type":"LoraLoaderModelOnly","inputs":{"model":["mhi",0],"lora_name":"wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors","strength_model":1.0}},
       "llo":{"class_type":"LoraLoaderModelOnly","inputs":{"model":["mlo",0],"lora_name":"wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors","strength_model":1.0}},
       "shi":{"class_type":"ModelSamplingSD3","inputs":{"model":["lhi",0],"shift":5.0}},
       "slo":{"class_type":"ModelSamplingSD3","inputs":{"model":["llo",0],"shift":5.0}},
       "i2v":{"class_type":"WanImageToVideo","inputs":{"positive":["pos",0],"negative":["neg",0],"vae":["vae",0],"width":int(w),"height":int(h),"length":int(frames),"batch_size":1,"start_image":["img",0]}},
       "khi":{"class_type":"KSamplerAdvanced","inputs":{"model":["shi",0],"add_noise":"enable","noise_seed":seed,"steps":4,"cfg":1.0,"sampler_name":"euler","scheduler":"simple","positive":["i2v",0],"negative":["i2v",1],"latent_image":["i2v",2],"start_at_step":0,"end_at_step":2,"return_with_leftover_noise":"enable"}},
       "klo":{"class_type":"KSamplerAdvanced","inputs":{"model":["slo",0],"add_noise":"disable","noise_seed":seed,"steps":4,"cfg":1.0,"sampler_name":"euler","scheduler":"simple","positive":["i2v",0],"negative":["i2v",1],"latent_image":["khi",0],"start_at_step":2,"end_at_step":4,"return_with_leftover_noise":"disable"}},
       "dec":{"class_type":"VAEDecode","inputs":{"samples":["klo",0],"vae":["vae",0]}},
       "rife":{"class_type":"RIFE VFI","inputs":{"ckpt_name":"rife49.pth","frames":["dec",0],"clear_cache_after_n_frames":10,"multiplier":2,"fast_mode":True,"ensemble":True,"scale_factor":1.0,"dtype":"float32","torch_compile":False,"batch_size":1}},
       "cv":{"class_type":"CreateVideo","inputs":{"images":["rife",0],"fps":32}},
       "save":{"class_type":"SaveVideo","inputs":{"video":["cv",0],"filename_prefix":"film_clip","format":"auto","codec":"auto"}}}
    v=comfy_run(g, timeout=1800); return v

def last_frame_to_input(mp4, tag):
    """mp4'ün TAM son karesini ComfyUI input'a png olarak çıkar (zincirleme sürekliliği için)."""
    name=f"film_{tag}_{uuid.uuid4().hex[:6]}.png"; dst=COMFY_IN/name
    # son 1 sn'yi tarayıp sürekli üzerine yaz -> dosyada gerçek son kare kalır
    subprocess.run([FFMPEG,"-y","-sseof","-1","-i",str(mp4),"-update","1",str(dst)],capture_output=True)
    if not dst.exists():
        subprocess.run([FFMPEG,"-y","-i",str(mp4),"-update","1",str(dst)],capture_output=True)
    return name

def concat_clips(clips, out):
    """Klipleri birleştir; ilk klip dışındakilerin İLK karesini atla (paylaşılan kare = tekrar/atlama)."""
    if len(clips)==1: shutil.copy(clips[0],out); return out
    cmd=[FFMPEG,"-y"]
    for c in clips: cmd+=["-i",str(c)]
    parts=[]
    for i in range(len(clips)):
        trim="" if i==0 else "trim=start_frame=1,"
        parts.append(f"[{i}:v]{trim}setpts=PTS-STARTPTS[v{i}]")
    fc=";".join(parts)+";"+"".join(f"[v{i}]" for i in range(len(clips)))+f"concat=n={len(clips)}:v=1[o]"
    cmd+=["-filter_complex",fc,"-map","[o]","-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18","-r","32",str(out)]
    subprocess.run(cmd,capture_output=True)
    return out

MAX_CLIP_FRAMES = 81  # ~5s @16fps base; 16GB VRAM'de güvenli tek Wan klibi. OOM olursa düşür.
def chunk_frames(total):
    """İstenen toplam kareyi güvenli parçalara böl (her biri 4k+1, <=MAX_CLIP_FRAMES, eşit dağılım)."""
    total=max(17,int(total)); n=max(1,-(-total//MAX_CLIP_FRAMES))  # ceil
    per=max(17,((total//n-1)//4)*4+1)  # Wan temporal stride 4 -> 4k+1
    return [per]*n

def render_chain(segments, w, h, imgmodel, status, tag):
    """segments: [(prompt,frames)]. Kesintisiz kare-zinciri (klip N'in son karesi N+1'in başı). Klip yollarını döner."""
    clips=[]; prev_last=None
    for i,(prompt,frames) in enumerate(segments):
        status(f"Generating clip {i+1}/{len(segments)}...")
        start=prev_last or swarm_first_frame(prompt+", cinematic, highly detailed", imgmodel, w, h, f"{tag}s{i}")
        clip=comfy_i2v(start, prompt+", cinematic, smooth motion, highly detailed", frames, w, h)
        loc=OUTDIR/f"{tag}_clip{i}.mp4"; shutil.copy(clip, loc); clips.append(loc)
        prev_last=last_frame_to_input(loc, f"{tag}s{i+1}")
    return clips

def upscale_video(src, out, target_h):
    subprocess.run([FFMPEG,"-y","-i",str(src),"-vf",f"scale=-2:{int(target_h)}:flags=lanczos",
        "-c:v","libx264","-pix_fmt","yuv420p","-crf","17","-c:a","copy",str(out)],capture_output=True)
    return out if Path(out).exists() else src

def frame_at(mp4, t, out_png):
    """mp4'ten t saniyedeki kareyi png olarak çıkar (QC için)."""
    subprocess.run([FFMPEG,"-y","-ss",f"{max(0,t):.2f}","-i",str(mp4),"-frames:v","1",str(out_png)],capture_output=True)
    return out_png

def render_scene_clips(scene_defs, w, h, imgmodel, status, tag, on_scene=None):
    """scene_defs: [{prompt,frames}]. Sahne başına TEK klip (parçalardan birleştirilmiş), kare-zinciri sahneler arası korunur.
    on_scene(i, clip): her sahne bitince çağrılır (canlı ilerleme için)."""
    clips=[]; prev_last=None
    for si,sc in enumerate(scene_defs):
        status(f"Generating scene {si+1}/{len(scene_defs)}...")
        chunks=[]
        for ci,f in enumerate(chunk_frames(sc["frames"])):
            start=prev_last or swarm_first_frame(sc["prompt"]+", cinematic, highly detailed", imgmodel, w, h, f"{tag}s{si}c{ci}")
            clip=comfy_i2v(start, sc["prompt"]+", cinematic, smooth motion, highly detailed", f, w, h)
            loc=OUTDIR/f"{tag}_s{si}c{ci}.mp4"; shutil.copy(clip, loc); chunks.append(loc)
            prev_last=last_frame_to_input(loc, f"{tag}s{si}c{ci}n")
        scene_clip=OUTDIR/f"{tag}_scene{si}.mp4"; concat_clips(chunks, scene_clip); clips.append(scene_clip)
        if on_scene:
            try: on_scene(si, scene_clip)
            except Exception: pass
    return clips

def build_voice_track(items, total_dur, out):
    """items: [(wav|None, scene_seconds)] tüm sahneler sırayla. Her anlatımı sahne başlangıç offset'ine koy; total_dur'a sığdır. Ses yoksa None."""
    cmd=[FFMPEG,"-y"]; fc=[]; labels=[]; off=0.0; k=0
    for wav,dur in items:
        if wav:
            cmd+=["-i",str(wav)]; ms=int(off*1000)
            # anlatımı sahne süresine kırp (sonraki sahneye taşmasın), sonra sahne başına geciktir
            fc.append(f"[{k}:a]atrim=0:{float(dur):.3f},asetpts=PTS-STARTPTS,adelay={ms}|{ms}[a{k}]"); labels.append(f"[a{k}]"); k+=1
        off+=float(dur)
    if k==0: return None
    mix=labels[0] if k==1 else "".join(labels)+f"amix=inputs={k}:duration=longest:normalize=0"
    fc.append(f"{mix},apad,atrim=0:{total_dur:.3f}[a]")
    cmd+=["-filter_complex",";".join(fc),"-map","[a]","-c:a","pcm_s16le",str(out)]
    subprocess.run(cmd,capture_output=True)
    return out if Path(out).exists() else None

def master_mix(video, voice, music, sfx, out):
    """Film ses mastering: anlatım loudnorm (-16 LUFS), müzik anlatımın altına duck, amix + limiter. Hiç ses yoksa video kopyalanır."""
    vdur=ff_dur(video); cmd=[FFMPEG,"-y","-i",str(video)]; idx={}; n=1
    for key,path in (("voice",voice),("music",music),("sfx",sfx)):
        if path: cmd+=["-i",str(path)]; idx[key]=n; n+=1
    if not idx: shutil.copy(video,out); return out
    fc=[]; mix=[]
    if "voice" in idx:
        if "music" in idx:
            fc.append(f"[{idx['voice']}:a]loudnorm=I=-16:TP=-1.5:LRA=11,asplit=2[vmix][vsc]")
        else:
            fc.append(f"[{idx['voice']}:a]loudnorm=I=-16:TP=-1.5:LRA=11[vmix]")
        mix.append("[vmix]")
    if "music" in idx:
        if "voice" in idx:
            fc.append(f"[{idx['music']}:a]volume=0.6[m0];[m0][vsc]sidechaincompress=threshold=0.05:ratio=6:attack=20:release=300[m]")
        else:
            fc.append(f"[{idx['music']}:a]volume=0.85[m]")
        mix.append("[m]")
    if "sfx" in idx:
        fc.append(f"[{idx['sfx']}:a]volume=0.7[s]"); mix.append("[s]")
    if len(mix)==1:
        fc.append(f"{mix[0]}alimiter=limit=0.95[a]")
    else:
        fc.append("".join(mix)+f"amix=inputs={len(mix)}:duration=longest:normalize=0,alimiter=limit=0.95[a]")
    cmd+=["-filter_complex",";".join(fc),"-map","0:v:0","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-t",f"{vdur:.3f}",str(out)]
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode!=0: raise RuntimeError("master ffmpeg: "+r.stderr[-400:])
    return out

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
        imgmodel:str=Form("z_image_turbo_bf16"), use_planner:bool=Form(True), scenes:int=Form(4), narrate:bool=Form(True),
        qc_check:bool=Form(True), plan_json:str=Form(""), lang:str=Form("en")):
    fid=uuid.uuid4().hex[:12]; w,h=resolve_fmt(fmt,cw,ch)
    JOBS[fid]={"status":"running","step":f"Preparing film ({w}×{h})...","result":None,"error":None,"qc":None,"scenes_done":[]}
    def work():
        j=JOBS[fid]
        try:
            plan=None
            if plan_json.strip():  # UI'dan düzenlenmiş plan geldiyse onu kullan (planlayıcıyı atla)
                try: plan=planner.normalize_plan(json.loads(plan_json))
                except Exception: plan=None
            if plan is None and use_planner:
                plan=planner.plan_film(synopsis, max(1,min(8,int(scenes))), LANG_NAMES.get(lang,"English"))
            scene_defs=[]; narr=[]; intents=[]  # narr:(wav|None,saniye); intents:(görsel,anlatım) QC için
            if plan:
                style=plan.get("style",""); sc_list=plan["scenes"]
                for i,sc in enumerate(sc_list):
                    sec=int(sc["seconds"]); wav=None
                    if narrate and sc["narration"]:
                        j["step"]=f"Generating narration {i+1}/{len(sc_list)}..."
                        wav=g_voice(sc["narration"], lang); sec=max(sec, int(ff_dur(wav)+0.8))  # clip must cover narration
                    narr.append((wav,sec)); intents.append((sc["visual"], sc["narration"]))
                    mv=MOTION_EN.get(sc["motion"],"")
                    pr=((style+", ") if style else "")+sc["visual"]+(f", {mv}" if mv else "")  # stil çapası her sahnede
                    scene_defs.append({"prompt":pr,"frames":sec*16+1})
                music_prompt=musicstyle or ", ".join(dict.fromkeys(s["music_mood"] for s in sc_list if s["music_mood"])) or synopsis
            else:
                scene_list=[s.strip() for s in synopsis.replace("\n",".").split(".") if s.strip()][:8] or [synopsis]
                sec=max(2,int(seconds_per))
                scene_defs=[{"prompt":sc,"frames":sec*16+1} for sc in scene_list]; narr=[(None,sec)]*len(scene_list)
                intents=[(sc,"") for sc in scene_list]; music_prompt=musicstyle or synopsis
            j["step"]=f"{len(scene_defs)} scenes. Generating video..."
            def on_scene(i, clip):  # canlı ilerleme: her sahne bitince thumbnail
                th=frame_at(clip, ff_dur(clip)/2, OUTDIR/f"{fid}_thumb{i}.png")
                j["scenes_done"].append({"scene":i+1,"thumb":th.name})
            clips=render_scene_clips(scene_defs, w, h, imgmodel, lambda s:j.__setitem__("step",s), fid, on_scene=on_scene)
            narr=[(narr[i][0], ff_dur(c)) for i,c in enumerate(clips)]  # anlatım offset'leri GERÇEK sahne süresinden (kayma önlenir)
            j["step"]="Stitching scenes..."
            silent=OUTDIR/f"{fid}_silent.mp4"; concat_clips(clips, silent); dur=ff_dur(silent)
            voice=mus=sfxp=None
            if any(w_ for w_,_ in narr):
                j["step"]="Placing narration..."; voice=build_voice_track(narr, dur, OUTDIR/f"{fid}_voice.wav")
            if sfx: j["step"]="Generating sound effects..."; sfxp=g_sfx(silent, synopsis, dur)
            if music: j["step"]="Generating music..."; mus=g_music(music_prompt, dur)
            j["step"]="Ses miksleniyor (mastering)..."
            mixed=OUTDIR/f"{fid}_mixed.mp4"; master_mix(silent, voice, mus, sfxp, mixed)
            final=OUTDIR/f"{fid}.mp4"
            if upscale and upscale!="None":
                j["step"]=f"Upscaling to {upscale}..."; upscale_video(mixed, final, 2160 if "4K" in upscale else 1080)
            else: shutil.copy(mixed, final)
            if qc_check:  # VLM doğrulama: her sahne karesi niyete uyuyor mu?
                j["step"]="Verifying scenes (QC)..."; report=[]
                for i,c in enumerate(clips):
                    fr=frame_at(c, ff_dur(c)/2, OUTDIR/f"{fid}_qc{i}.png")
                    v=qc.verify_scene(str(fr), intents[i][0], intents[i][1])
                    report.append({"scene":i+1, **(v or {"match":None,"depicts":"","issues":"VLM unavailable"})})
                j["qc"]=report
            j["result"]={"type":"video","file":final.name}; j["status"]="done"; j["step"]="Film ready"
        except Exception as e:
            j["status"]="error"; j["error"]=str(e)[:600]
    threading.Thread(target=work,daemon=True).start(); return {"job_id":fid}

# ================= EDITOR MODU (kanal paneli) =================
PROJECTS = {}
def _remux(pr):
    tracks=[pr["tracks"][k] for k in ("sfx","music","voice") if pr["tracks"].get(k)]
    final=OUTDIR/f"{pr['id']}_final.mp4"; combine(pr["video"],tracks,final); pr["final"]=final.name; return final.name

@app.post("/editor/create")
def editor_create(topic:str=Form(...),motion:str=Form("Düz (hareketsiz)"),frames:int=Form(49)):
    pid=uuid.uuid4().hex[:12]
    PROJECTS[pid]={"id":pid,"status":"running","step":"Video üretiliyor...","video":None,"tracks":{},
        "prompts":{"topic":topic,"motion":motion,"music":"","sfx":"","voice":""},"final":None,"error":None,"qc":None,"frames":int(frames)}
    def work():
        pr=PROJECTS[pid]
        try:
            m=MOTIONS.get(motion,""); prompt=topic+(f", {m}" if m else "")+", cinematic, highly detailed"+LORA
            imgs=swarm_gen({"images":1,"prompt":prompt,"videoframes":int(frames),**VIDEO_PARAMS})
            vids=[x for x in imgs if x.lower().endswith((".mp4",".webm"))]; vf=swarm_file((vids or imgs)[-1])
            v=OUTDIR/f"{pid}_video.mp4"; shutil.copy(vf,v); pr["video"]=v; _remux(pr); pr["status"]="done"; pr["step"]="Hazır"
        except Exception as e: pr["status"]="error"; pr["error"]=str(e)[:500]
    threading.Thread(target=work,daemon=True).start(); return {"project_id":pid}

@app.post("/editor/regen")
def editor_regen(pid:str=Form(...),channel:str=Form(...),prompt:str=Form("")):
    pr=PROJECTS.get(pid)
    if not pr: return {"error":"proje yok"}
    pr["status"]="running"; pr["step"]=f"{channel} yeniden üretiliyor..."
    def work():
        try:
            vdur=ff_dur(pr["video"])
            if channel=="video":
                m=MOTIONS.get(pr["prompts"]["motion"],""); t=prompt or pr["prompts"]["topic"]
                p=t+(f", {m}" if m else "")+", cinematic, highly detailed"+LORA
                imgs=swarm_gen({"images":1,"prompt":p,"videoframes":pr["frames"],**VIDEO_PARAMS})
                vids=[x for x in imgs if x.lower().endswith((".mp4",".webm"))]; vf=swarm_file((vids or imgs)[-1])
                v=OUTDIR/f"{pid}_video.mp4"; shutil.copy(vf,v); pr["video"]=v
                if prompt: pr["prompts"]["topic"]=prompt
            elif channel=="music": pr["tracks"]["music"]=g_music(prompt or pr["prompts"]["topic"],vdur); pr["prompts"]["music"]=prompt
            elif channel=="sfx": pr["tracks"]["sfx"]=g_sfx(pr["video"],prompt or pr["prompts"]["topic"],vdur); pr["prompts"]["sfx"]=prompt
            elif channel=="voice":
                pr["tracks"]["voice"]=g_voice(prompt) if prompt.strip() else None; pr["prompts"]["voice"]=prompt
            elif channel.startswith("remove-"): pr["tracks"].pop(channel.split("-",1)[1],None)
            _remux(pr); pr["status"]="done"; pr["step"]="Hazır"
        except Exception as e: pr["status"]="error"; pr["error"]=str(e)[:500]
    threading.Thread(target=work,daemon=True).start(); return {"ok":True}

@app.get("/editor/{pid}")
def editor_state(pid:str):
    pr=PROJECTS.get(pid)
    if not pr: return JSONResponse({"error":"yok"},status_code=404)
    return {"status":pr["status"],"step":pr["step"],"error":pr["error"],"final":pr["final"],
        "prompts":pr["prompts"],"tracks":{k:bool(v) for k,v in pr["tracks"].items()},"qc":pr.get("qc")}

@app.post("/refresh")
def refresh():
    """Modelleri yeniden tara (yeni indirdiklerin görünsün)."""
    try:
        s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
        jpost(SWARM+"/API/TriggerRefresh",{"session_id":s})
        r=jpost(SWARM+"/API/ListModels",{"session_id":s,"path":"","depth":2,"subtype":"Stable-Diffusion"})
        return {"ok":True,"models":[f["name"] for f in r.get("files",[])]}
    except Exception as e: return {"ok":False,"error":str(e)[:200]}

@app.post("/update")
def update():
    """Arka uç bileşenlerini güncelle: SwarmUI (UpdateAndRestart) + ComfyUI node'ları (cm_cli). SwarmUI yeniden başlar."""
    def work():
        try:
            s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
            jpost(SWARM+"/API/UpdateAndRestart",{"session_id":s,"updateComfy":True},timeout=600)
        except Exception: pass
    threading.Thread(target=work,daemon=True).start()
    return {"ok":True,"note":"SwarmUI + ComfyUI güncelleniyor ve yeniden başlıyor (~1-2 dk). Sağlık ışığı tekrar yeşile dönünce hazır."}

@app.get("/health")
def health():
    def ok(u):
        try: urllib.request.urlopen(u,timeout=3); return True
        except Exception: return False
    return {"swarmui":ok(SWARM+"/"),"voicestudio":ok(VOICE+"/.well-known/voicestudio-speech")}

if __name__=="__main__":
    import uvicorn; uvicorn.run(app,host="127.0.0.1",port=7860)
