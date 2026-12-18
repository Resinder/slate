"""Slate Studio — media engine: SwarmUI/ComfyUI calls, generators (music/SFX/voice),
ffmpeg helpers, and the chunked frame-chained render. Pure orchestration; no HTTP layer.
Transport lives in server.py, planning in planner.py, verification in qc.py."""
import json, uuid, time, random, shutil, subprocess, urllib.request
from pathlib import Path
from config import *

# ---- HTTP helpers ----
def jpost(url, obj, timeout=1800):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(obj).encode(),
        headers={"Content-Type":"application/json"}), timeout=timeout).read())
def jget(url, timeout=60):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())

def base_params(model, w, h):
    """Base/first-frame image params. Special-cased for z-image turbo; SwarmUI defaults otherwise."""
    b={"model":model,"width":int(w),"height":int(h)}
    if "z_image" in model or "z-image" in model:
        b.update({"steps":8,"cfgscale":1,"sampler":"res_multistep","scheduler":"simple"})
    return b
def resolve_fmt(fmt, cw=0, ch=0):
    if fmt=="Custom" and int(cw)>0 and int(ch)>0:
        r=lambda x:max(16,(int(x)//16)*16); return r(cw),r(ch)
    return FORMATS.get(fmt, (640,640))

# ---- SwarmUI (video/image) ----
def swarm_gen(req):
    req["session_id"] = jpost(SWARM+"/API/GetNewSession", {})["session_id"]
    r = jpost(SWARM+"/API/GenerateText2Image", req)
    if r.get("error"): raise RuntimeError("SwarmUI: "+str(r["error"]))
    return r.get("images", [])
def swarm_file(view_path):
    rel = view_path.split("View/",1)[-1] if "View/" in view_path else view_path
    return SWARM_OUT / rel
def list_models():
    """All Stable-Diffusion-subtype model names from SwarmUI (raw, with extension)."""
    try:
        s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
        r=jpost(SWARM+"/API/ListModels",{"session_id":s,"path":"","depth":2,"subtype":"Stable-Diffusion"})
        return [f["name"] for f in r.get("files",[])]
    except Exception:
        return ["z_image_turbo_bf16.safetensors"]
def image_models():
    """Just the text-to-image (first-frame) models, extension stripped (excludes video/audio models)."""
    out=[]
    for m in list_models():
        if any(x in m.lower() for x in IMG_EXCLUDE): continue
        out.append(m[:-12] if m.lower().endswith(".safetensors") else m)
    return out or ["z_image_turbo_bf16"]

# ---- ComfyUI (audio graphs) via ComfyBackendDirect ----
def comfy_run(graph, timeout=1200):
    pid = jpost(COMFY+"/prompt", {"prompt":graph})["prompt_id"]
    t0 = time.time()
    while time.time()-t0 < timeout:
        h = jget(COMFY+f"/history/{pid}")
        if pid in h:
            st = h[pid].get("status",{})
            if st.get("status_str")=="error": raise RuntimeError("ComfyUI audio: "+json.dumps(st)[:300])
            if st.get("completed") or st.get("status_str")=="success":
                for _,o in h[pid].get("outputs",{}).items():
                    for v in o.values():
                        if isinstance(v,list):
                            for it in v:
                                if isinstance(it,dict) and it.get("filename"):
                                    return COMFY_OUT/it.get("subfolder","")/it["filename"]
                return None
        time.sleep(1.5)
    raise TimeoutError("audio generation timeout")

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

# ---- ffmpeg helpers ----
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

# ---- first frames ----
def comfy_first_frame(prompt, tag, w=640, h=640):
    """Generate the first frame with z-image -> write png to ComfyUI input, return filename."""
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
    """Generate the first frame with SwarmUI (selected model) -> png to ComfyUI input, return filename."""
    imgs=swarm_gen({"images":1,"prompt":prompt,**base_params(model,w,h)})
    pics=[x for x in imgs if not x.lower().endswith((".mp4",".webm"))] or imgs
    src=swarm_file(pics[-1]); dst=COMFY_IN/f"film_{tag}_{uuid.uuid4().hex[:6]}.png"; shutil.copy(src,dst); return dst.name

def comfy_i2v(start_name, prompt, frames, w=640, h=640):
    """Wan 2.2 i2v (4-step lightning) + RIFE 32fps. start_name: a png in ComfyUI input."""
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
    return comfy_run(g, timeout=1800)

def last_frame_to_input(mp4, tag):
    """Extract the exact last frame of mp4 as a png in ComfyUI input (for chaining continuity)."""
    name=f"film_{tag}_{uuid.uuid4().hex[:6]}.png"; dst=COMFY_IN/name
    subprocess.run([FFMPEG,"-y","-sseof","-1","-i",str(mp4),"-update","1",str(dst)],capture_output=True)
    if not dst.exists():
        subprocess.run([FFMPEG,"-y","-i",str(mp4),"-update","1",str(dst)],capture_output=True)
    return name

def concat_clips(clips, out):
    """Concat clips; drop the first (shared/duplicate) frame of every clip after the first."""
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

def chunk_frames(total):
    """Split the requested frame count into safe chunks (each 4k+1, <=MAX_CLIP_FRAMES, evenly)."""
    total=max(17,int(total)); n=max(1,-(-total//MAX_CLIP_FRAMES))  # ceil
    per=max(17,((total//n-1)//4)*4+1)  # Wan temporal stride 4 -> 4k+1
    return [per]*n

def render_chain(segments, w, h, imgmodel, status, tag):
    """segments: [(prompt,frames)]. Continuous frame chain (clip N's last frame seeds N+1). Returns clip paths."""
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
    """Extract the frame at t seconds from mp4 as a png (for QC / thumbnails)."""
    subprocess.run([FFMPEG,"-y","-ss",f"{max(0,t):.2f}","-i",str(mp4),"-frames:v","1",str(out_png)],capture_output=True)
    return out_png

def render_one_scene(sc, start_name, w, h, imgmodel, tag, si, suffix=""):
    """Render a single scene (chunked, chained) from start_name (first frame generated if None).
    Returns (scene_clip, last_frame_name, used_start_name). suffix keeps regenerated files distinct."""
    chunks=[]; prev=start_name; used=None
    for ci,f in enumerate(chunk_frames(sc["frames"])):
        start=prev or swarm_first_frame(sc["prompt"]+", cinematic, highly detailed", imgmodel, w, h, f"{tag}s{si}c{ci}{suffix}")
        if ci==0: used=start
        clip=comfy_i2v(start, sc["prompt"]+", cinematic, smooth motion, highly detailed", f, w, h)
        loc=OUTDIR/f"{tag}_s{si}c{ci}{suffix}.mp4"; shutil.copy(clip, loc); chunks.append(loc)
        prev=last_frame_to_input(loc, f"{tag}s{si}c{ci}{suffix}n")
    scene_clip=OUTDIR/f"{tag}_scene{si}{suffix}.mp4"; concat_clips(chunks, scene_clip)
    return scene_clip, prev, used

def render_scene_clips(scene_defs, w, h, imgmodel, status, tag, on_scene=None):
    """scene_defs: [{prompt,frames}]. One clip per scene, chain preserved across scenes.
    Returns (clips, starts): starts[i] = the input-frame each scene began from (reused for QC regenerate).
    on_scene(i, clip): called after each scene finishes (live progress)."""
    clips=[]; starts=[]; prev_last=None
    for si,sc in enumerate(scene_defs):
        status(f"Generating scene {si+1}/{len(scene_defs)}...")
        clip, last, used = render_one_scene(sc, prev_last, w, h, imgmodel, tag, si)
        clips.append(clip); starts.append(used); prev_last=last
        if on_scene:
            try: on_scene(si, clip)
            except Exception: pass
    return clips, starts

def build_voice_track(items, total_dur, out):
    """items: [(wav|None, scene_seconds)] for all scenes in order. Place each narration at its scene offset; fit to total_dur. None if no audio."""
    cmd=[FFMPEG,"-y"]; fc=[]; labels=[]; off=0.0; k=0
    for wav,dur in items:
        if wav:
            cmd+=["-i",str(wav)]; ms=int(off*1000)
            # trim narration to its scene length (no bleed into the next), then delay to the scene start
            fc.append(f"[{k}:a]atrim=0:{float(dur):.3f},asetpts=PTS-STARTPTS,adelay={ms}|{ms}[a{k}]"); labels.append(f"[a{k}]"); k+=1
        off+=float(dur)
    if k==0: return None
    mix=labels[0] if k==1 else "".join(labels)+f"amix=inputs={k}:duration=longest:normalize=0"
    fc.append(f"{mix},apad,atrim=0:{total_dur:.3f}[a]")
    cmd+=["-filter_complex",";".join(fc),"-map","[a]","-c:a","pcm_s16le",str(out)]
    subprocess.run(cmd,capture_output=True)
    return out if Path(out).exists() else None

def master_mix(video, voice, music, sfx, out):
    """Film audio master: loudnorm narration (-16 LUFS), duck music under narration, amix + limiter. Copies video if no audio."""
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
