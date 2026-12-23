"""Slate Studio — media engine: SwarmUI/ComfyUI calls, generators (music/SFX/voice),
ffmpeg helpers, and the chunked frame-chained render. Pure orchestration; no HTTP layer.
Transport lives in server.py, planning in planner.py, verification in reviewer.py."""
import base64, json, re, uuid, time, random, shutil, subprocess, threading, urllib.request, urllib.error, urllib.parse
from pathlib import Path
from config import *
import models

# ---- HTTP helpers ----
def jpost(url, obj, timeout=1800):
    try:
        r=urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(obj).encode(),
            headers={"Content-Type":"application/json"}), timeout=timeout).read()
    except urllib.error.HTTPError as e:  # the engine's own explanation is in the body
        raise RuntimeError(f"engine error {e.code}: {e.read().decode('utf-8','replace')[:300]}")
    return json.loads(r) if r else {}
def jget(url, timeout=60):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())

class Cancelled(BaseException):
    """The user stopped the job. BaseException, so retry and auto-fix loops (except Exception) let it through."""
STOP = threading.Event()  # set by /cancel; one GPU job runs at a time, so one flag is enough
def check_stop():
    if STOP.is_set(): raise Cancelled()

def release(engine):
    """Take an engine's models out of memory: the next step uses another engine, and 16 GB does not hold both."""
    url,body={"comfy":(COMFY+"/free",{"unload_models":True,"free_memory":True}),"voice":(VOICE+"/model/unload/tts",{})}[engine]
    try:
        jpost(url, body, timeout=30)
        for _ in range(20 if engine=="comfy" else 0):  # ComfyUI only notes the wish and frees a moment later
            if jget(COMFY+"/system_stats", 10)["devices"][0]["torch_vram_total"]<1e9: break
            time.sleep(0.5)
    except Exception as e: print("release:", engine, repr(e)[:200])  # slower without it, not broken

def base_params(model, w, h, lora="", weight=0.8):
    """Base/first-frame image params: the settings of the model's family; SwarmUI defaults when it is not known."""
    base=models.known(model).get("base") or ("ZImageTurbo" if re.search("z[_-]image",model) else ""); own=BASES.get(base,{})
    if own is SDXL and re.search("lightning|hyper|turbo|dmd|lcm",model,re.I): own={"steps":8,"cfgscale":2}  # made for few steps
    return {"model":model,"width":int(w),"height":int(h),**own,**({"loras":lora,"loraweights":str(weight)} if lora else {})}
def trigger(lora):
    """What a prompt has to say to wake the LoRA up, as its page tells it."""
    w=(models.known(lora,("loras",)).get("words") or [""])[0].strip(" ,"); return ", "+w[:200] if w else ""
def resolve_fmt(fmt, cw=0, ch=0):
    if fmt=="Custom" and int(cw)>0 and int(ch)>0:
        r=lambda x:max(16,(int(x)//16)*16); return r(cw),r(ch)
    return FORMATS.get(fmt, (640,640))

# ---- SwarmUI (video/image) ----
def swarm_gen(req):
    check_stop()
    req["session_id"] = jpost(SWARM+"/API/GetNewSession", {})["session_id"]
    r = jpost(SWARM+"/API/GenerateText2Image", req)
    if r.get("error"): raise RuntimeError("SwarmUI: "+str(r["error"]))
    return r.get("images", [])
def swarm_file(view_path, dst):
    """Save a picture SwarmUI made; dst gets its extension. Over HTTP: SwarmUI answers before the file is on the disk."""
    dst=dst.with_suffix(Path(view_path).suffix)
    with urllib.request.urlopen(f"{SWARM}/{urllib.parse.quote(view_path.lstrip('/'))}",timeout=60) as r: dst.write_bytes(r.read())
    return dst
def list_models(subtype="Stable-Diffusion"):
    """{name without extension: family}, as SwarmUI knows them. A LoRA only works with models of its own family."""
    s=jpost(SWARM+"/API/GetNewSession",{})["session_id"]
    r=jpost(SWARM+"/API/ListModels",{"session_id":s,"path":"","depth":3,"subtype":subtype})
    return {f["name"].removesuffix(".safetensors"):f.get("compat_class") for f in r.get("files",[])}
def loras():
    """Style add-ons for the user to choose from: [{id, name, words}]."""
    mine={Path(p).stem for s in MODEL_SETS for _,p,folder,_ in s["files"] if folder=="loras"}; fits=set(list_models().get(m) for m in image_models())
    known={n:models.known(n,("loras",)) for n,family in list_models("LoRA").items() if n not in mine and family in fits}
    return [{"id":n,"name":i.get("name") or n,"words":i.get("words") or []} for n,i in known.items()]
def image_models(lora=""):
    """Just the text-to-image (first-frame) models (excludes video/audio models); with lora only those it works with."""
    out=[]
    try: found=list_models(); family=lora and list_models("LoRA").get(lora)
    except Exception: found={}; family=None
    for m in found:
        if lora and found[m]!=family: continue
        info=models.known(m)
        if models.kind("checkpoints/"+m,info)!="picture" or info.get("base") not in BASES and any(x in m.lower() for x in IMG_EXCLUDE): continue
        out.append(m)
    if lora and not out: raise RuntimeError(f"No installed picture model works with the style add-on “{lora}”. Download one from the same family on the Models page, or choose another add-on.")
    return out or ["z_image_turbo_bf16"]

# ---- ComfyUI (audio graphs) via ComfyBackendDirect ----
def comfy_run(graph, timeout=1200):
    check_stop(); pid = jpost(COMFY+"/prompt", {"prompt":graph})["prompt_id"]
    t0 = time.time()
    while time.time()-t0 < timeout:
        if STOP.is_set():
            for url,body in (("/queue",{"delete":[pid]}),("/interrupt",{"prompt_id":pid})):
                try: jpost(COMFY+url, body, timeout=10)
                except Exception as e: print("interrupt:", repr(e)[:200])
            raise Cancelled()
        h = jget(COMFY+f"/history/{pid}")
        if pid in h:
            st = h[pid].get("status",{})
            if st.get("status_str")=="error": raise RuntimeError("ComfyUI: "+json.dumps(st)[:300])
            if st.get("completed") or st.get("status_str")=="success":
                for _,o in h[pid].get("outputs",{}).items():
                    for v in o.values():
                        if isinstance(v,list):
                            for it in v:
                                if isinstance(it,dict) and it.get("filename"):
                                    return COMFY_OUT/it.get("subfolder","")/it["filename"]
                raise RuntimeError("ComfyUI finished without producing a file")
        time.sleep(1.5)
    raise TimeoutError("ComfyUI generation timeout")

N = lambda kind,**inputs: {"class_type":kind,"inputs":inputs}

def guess_tempo(tags):
    """Beats per minute for a description that may not name them."""
    m=re.search(r"(\d{2,3}) ?bpm",tags,re.I)
    if m: return max(40,min(220,int(m[1])))
    return 72 if re.search("slow|ambient|calm|sad|tender|dreamy|lullaby|gentle|quiet|melanchol",tags,re.I) else 126 if re.search("techno|house|dance|energetic|fast|upbeat|driving|action|punk|chase",tags,re.I) else 98
def guess_key(tags): return "A minor" if re.search("sad|dark|tense|minor|melanchol|myster|noir|horror|epic|lonely|storm",tags,re.I) else "C major"

def g_music(tags, seconds, song=None, change=0.5, tempo=0, key="", beat="4", lyrics="", language="en"):
    """Music from a description. With song (a file as long as wanted), change says how far to move away from it (0-1).
    tempo 0 and key "" are chosen from the description; nobody sings without lyrics."""
    seed=random.randint(1,2**31)
    if models.has("music"):
        g={"ck":N("CheckpointLoaderSimple",ckpt_name="ace_step_1.5_turbo_aio.safetensors"),
           "te":N("TextEncodeAceStepAudio1.5",clip=["ck",1],tags=tags,lyrics=lyrics.strip() or "[Instrumental]",seed=seed,bpm=int(tempo) or guess_tempo(tags),duration=float(seconds),timesignature=str(beat),language=language,
                  keyscale=key or guess_key(tags),generate_audio_codes=not song,cfg_scale=2.0,temperature=0.85,top_p=0.9,top_k=0,min_p=0.0),
           "zo":N("ConditioningZeroOut",conditioning=["te",0]),"la":N("EmptyAceStep1.5LatentAudio",seconds=float(seconds),batch_size=1),"ms":N("ModelSamplingAuraFlow",model=["ck",0],shift=3.0),
           "ks":N("KSampler",model=["ms",0],positive=["te",0],negative=["zo",0],latent_image=["la",0],seed=seed,steps=8,cfg=1.0,sampler_name="euler",scheduler="simple",denoise=1.0),
           "da":N("VAEDecodeAudio",samples=["ks",0],vae=["ck",2]),"sa":N("SaveAudio",audio=["da",0],filename_prefix="slate_music")}
        if song: g["lo"]=N("LoadAudio",audio=to_input(song,"song")); g["la"]=N("VAEEncodeAudio",audio=["lo",0],vae=["ck",2]); g["ks"]["inputs"]["denoise"]=float(change)
        return comfy_run(g)
    # the older model, for who has not downloaded the new one: it knows tempo and key only as words
    tags=", ".join(x for x in (tags,f"{tempo} bpm" if tempo else "",key) if x)
    g={"ck":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"ace_step_v1_3.5b.safetensors"}},
       "te":{"class_type":"TextEncodeAceStepAudio","inputs":{"clip":["ck",1],"tags":tags,"lyrics":lyrics,"lyrics_strength":0.99}},
       "zo":{"class_type":"ConditioningZeroOut","inputs":{"conditioning":["te",0]}},
       "la":{"class_type":"EmptyAceStepLatentAudio","inputs":{"seconds":float(seconds),"batch_size":1}},
       "ms":{"class_type":"ModelSamplingSD3","inputs":{"model":["ck",0],"shift":5.0}},
       "ks":{"class_type":"KSampler","inputs":{"model":["ms",0],"positive":["te",0],"negative":["zo",0],"latent_image":["la",0],"seed":seed,"steps":50,"cfg":5.0,"sampler_name":"euler","scheduler":"simple","denoise":1.0}},
       "da":{"class_type":"VAEDecodeAudio","inputs":{"samples":["ks",0],"vae":["ck",2]}},
       "sa":{"class_type":"SaveAudio","inputs":{"audio":["da",0],"filename_prefix":"lite_music"}}}
    if song:
        g["lo"]={"class_type":"LoadAudio","inputs":{"audio":to_input(song,"song")}}
        g["la"]={"class_type":"VAEEncodeAudio","inputs":{"audio":["lo",0],"vae":["ck",2]}}; g["ks"]["inputs"]["denoise"]=float(change)
    return comfy_run(g)

SFX_MIN = 6.5  # seconds
def g_sfx(video_path, prompt, seconds):
    """Sound for a clip; for a short clip it is longer than the clip (the mix cuts it)."""
    # Clips under 5.9 s make cuDNN ask for a 19 GB block in MMAudio's first convolution: minutes of swapping, or a frozen PC
    if seconds<SFX_MIN:
        loop=OUTDIR/f"{Path(video_path).stem}_loop.mp4"; ff("-stream_loop",-1,"-i",video_path,"-t",SFX_MIN+0.2,"-an","-pix_fmt","yuv420p",loop)
        try: return g_sfx(loop,prompt,SFX_MIN)
        finally: loop.unlink(missing_ok=True)
    # 512 px wide: MMAudio looks at 384 px anyway, and full-size frames of a long clip fill the RAM
    seed=random.randint(1,2**31)
    g={"load":{"class_type":"VHS_LoadVideoPath","inputs":{"video":str(video_path).replace("\\","/"),"force_rate":25,"custom_width":512,"custom_height":0,"frame_load_cap":0,"skip_first_frames":0,"select_every_nth":1}},
       "mm":{"class_type":"MMAudioModelLoader","inputs":{"mmaudio_model":"mmaudio_large_44k_v2_fp16.safetensors","base_precision":"fp16"}},
       "feat":{"class_type":"MMAudioFeatureUtilsLoader","inputs":{"vae_model":"mmaudio_vae_44k_fp16.safetensors","synchformer_model":"mmaudio_synchformer_fp16.safetensors","clip_model":"apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors","mode":"44k","precision":"fp16"}},
       "samp":{"class_type":"MMAudioSampler","inputs":{"mmaudio_model":["mm",0],"feature_utils":["feat",0],"duration":float(seconds),"steps":25,"cfg":4.5,"seed":seed,"prompt":prompt,"negative_prompt":"music, speech, voice","mask_away_clip":False,"force_offload":True,"images":["load",0]}},
       "save":{"class_type":"SaveAudio","inputs":{"audio":["samp",0],"filename_prefix":"lite_sfx"}}}
    return comfy_run(g)

def g_voice(text, lang="en", profile="", like=None, **more):
    """Narration wav. profile: a VoiceStudio voice profile id. Without one the engine invents a voice on every call,
    so like=(wav, its text) makes it speak with the voice of an earlier recording.
    more: instruct (a designed voice, in the words of VOICE_DESIGN), speed, effect_preset, seed."""
    bnd="----lite"+uuid.uuid4().hex
    body="".join(f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n"
                 for k,v in [("text",text),("language",lang),("engine","omnivoice")]+([("profile_id",profile)] if profile else [])
                 +([("ref_text",like[1])] if like and like[1] and ff_dur(like[0])<=15 else [])+[(k,v) for k,v in more.items() if v]).encode("utf-8")  # it refuses the text of a longer sample
    if like: body+=f'--{bnd}\r\nContent-Disposition: form-data; name="ref_audio"; filename="voice.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode()+Path(like[0]).read_bytes()+b"\r\n"
    body+=f"--{bnd}--\r\n".encode()
    out=OUTDIR/f"voice_{uuid.uuid4().hex}.wav"
    with urllib.request.urlopen(urllib.request.Request(VOICE+"/generate",data=body,
         headers={"Content-Type":f"multipart/form-data; boundary={bnd}"}),timeout=300) as r:
        out.write_bytes(r.read())
    return out

# ---- ffmpeg helpers ----
def ff(*args):
    """Run ffmpeg (overwriting the output) and return what it says; raise with its message when it fails."""
    r=subprocess.run([FFMPEG,"-nostdin","-y",*map(str,args)],capture_output=True); said=r.stderr.decode("utf-8","replace")
    if r.returncode: raise RuntimeError("ffmpeg: "+said[-300:])
    return said

def ff_dur(p):
    r=subprocess.run([FFMPEG,"-i",str(p)],capture_output=True)
    for ln in r.stderr.decode("utf-8","replace").splitlines():
        if "Duration" in ln:
            h,m,s=ln.split("Duration:")[1].split(",")[0].strip().split(":"); return int(h)*3600+int(m)*60+float(s)
    raise RuntimeError(f"cannot read media file: {p}")

def ff_size(p):
    """(width, height) of a video or picture."""
    return tuple(map(int,re.search(r" Video: .*? (\d\d+)x(\d+)",ff("-i",p,"-frames:v","1","-f","null","-")).groups()))

# ---- the user's own files ----
def probe(path):
    """("image"|"video"|"audio"|None, has sound) of any file."""
    t=subprocess.run([FFMPEG,"-i",str(path)],capture_output=True).stderr.decode("utf-8","replace")
    if "Tile Grid" in t: raise RuntimeError("HEIC pictures are not supported")  # ffmpeg would return one tile of it
    sound=" Audio: " in t; m=re.search(r"Duration: (\d+):(\d+):([\d.]+)",t)
    if not any(" Video: " in l and "attached pic" not in l for l in t.splitlines()): return ("audio" if sound else None), sound  # a cover is not a video
    sec=int(m[1])*3600+int(m[2])*60+float(m[3]) if m else None
    still=re.search(r"Input #0, (image2|\w+_pipe|mov,)",t) if sec is None else sec<=0.1  # a browser recording has no duration either
    return ("image" if still else "video"), sound

def fill(w, h): return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"  # as Wan does with a start image

def own_photo(src, out):
    """Also turns a phone photo upright. Smaller than the camera's: nothing here renders above 1920."""
    ff("-i",src,"-vf","scale=w='min(2048,iw)':h='min(2048,ih)':force_original_aspect_ratio=decrease","-frames:v","1",out)
    return out

def own_clip(src, w, h, out, sec=0, fps=32):
    """The user's video as a scene clip: the film's size and frame rate, no sound. Holds its last frame until sec."""
    # shortcut: HDR phone video is not tone-mapped and can look flat; add zscale+tonemap when that comes up
    enc=["-an","-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18",out]
    ff("-i",src,"-map","0:v:0","-vf",fill(w,h)+f",fps={fps}",*enc); d=ff_dur(out)
    if sec>d: ff("-i",src,"-map","0:v:0","-vf",fill(w,h)+f",fps={fps},tpad=stop_mode=clone:stop_duration={sec-d:.3f}",*enc)
    return out

def own_sound(src, out, sec=None, loop=False):
    """The sound of the user's file as a wav: the first sec seconds, with loop repeated to fill them."""
    ff(*(["-stream_loop","-1"] if loop else []),"-i",src,"-map","0:a:0","-ac","2","-ar","44100",*(["-t",f"{sec:.3f}"] if sec else []),out)
    return out

def own_voice(src, out):
    """A sample to copy a voice from: the first minute. ValueError when there is too little to hear in it."""
    own_sound(src,out,60); sec=ff_dur(out)
    bad="Slate needs at least two seconds of the voice." if sec<2 else "This recording is almost silent. Check the microphone, or choose a louder one." \
        if float(re.search(r"max_volume: (-?[\d.]+)",ff("-i",out,"-af","volumedetect","-f","null","-"))[1])<-35 else ""
    if bad: out.unlink(); raise ValueError(bad)
    return out

def redraw_params(src, w, h, change):
    """SwarmUI parameters that make it redraw the user's picture; change (0-1) is how far it may move away from it."""
    png=OUTDIR/f"redraw_{uuid.uuid4().hex}.png"
    try: ff("-i",src,"-vf",fill(w,h),"-frames:v","1",png); b=base64.b64encode(png.read_bytes()).decode()
    finally: png.unlink(missing_ok=True)
    return {"initimage":"data:image/png;base64,"+b,"initimagecreativity":change}

# ---- first frames ----
def to_input(src, tag):
    """Copy an image into ComfyUI's input folder, return its name there."""
    dst=COMFY_IN/f"film_{tag}_{uuid.uuid4().hex[:6]}{Path(src).suffix}"; shutil.copy(src,dst); return dst.name

def swarm_first_frame(prompt, model, w, h, tag, lora="", weight=0.8):
    """Generate the first frame with SwarmUI (selected model) -> image in ComfyUI input, return filename."""
    imgs=swarm_gen({"images":1,"prompt":prompt+trigger(lora)+", cinematic, highly detailed",**base_params(model,w,h,lora,weight)})
    pics=[x for x in imgs if not x.lower().endswith((".mp4",".webm"))] or imgs
    return swarm_file(pics[-1], COMFY_IN/f"film_{tag}_{uuid.uuid4().hex[:6]}.png").name

def klein(prompt, refs, w, h):
    """Draw a picture with FLUX.2 klein -> file. refs: the pictures the prompt calls "image 1", "image 2", ...: people, places
    or things to show again, or the picture to change."""
    w,h=(max(256,round(x/16)*16) for x in (w,h))
    g={"m":N("UNETLoader",unet_name="flux-2-klein-4b-fp8.safetensors",weight_dtype="default"),"c":N("CLIPLoader",clip_name="qwen_3_4b.safetensors",type="flux2",device="default"),"v":N("VAELoader",vae_name="flux2-vae.safetensors"),
       "p":N("CLIPTextEncode",clip=["c",0],text=prompt),"z":N("ConditioningZeroOut",conditioning=["p",0]),"l":N("EmptyFlux2LatentImage",width=w,height=h,batch_size=1),
       "s":N("Flux2Scheduler",steps=4,width=w,height=h),"k":N("KSamplerSelect",sampler_name="euler"),"r":N("RandomNoise",noise_seed=random.randint(1,2**31))}
    pos,neg=["p",0],["z",0]
    for i,f in enumerate(refs):
        g|={f"i{i}":N("LoadImage",image=to_input(f,"ref")),f"t{i}":N("ImageScaleToTotalPixels",image=[f"i{i}",0],upscale_method="lanczos",megapixels=1.0,resolution_steps=16),f"e{i}":N("VAEEncode",pixels=[f"t{i}",0],vae=["v",0]),
            f"rp{i}":N("ReferenceLatent",conditioning=pos,latent=[f"e{i}",0]),f"rn{i}":N("ReferenceLatent",conditioning=neg,latent=[f"e{i}",0])}
        pos,neg=[f"rp{i}",0],[f"rn{i}",0]
    g|={"g":N("CFGGuider",model=["m",0],positive=pos,negative=neg,cfg=1.0),"a":N("SamplerCustomAdvanced",noise=["r",0],guider=["g",0],sampler=["k",0],sigmas=["s",0],latent_image=["l",0]),
        "d":N("VAEDecode",samples=["a",0],vae=["v",0]),"o":N("SaveImage",images=["d",0],filename_prefix="slate_still")}
    return comfy_run(g)

def only(family):
    """Two video models do not fit in the memory of a normal PC: the last one leaves before the other comes."""
    if only.last not in (None,family): release("comfy")
    only.last=family
only.last=None

LEAD = 0.3      # seconds before a character starts to speak
TALK_MAX = 12   # seconds of one speaking clip. shortcut: a longer line would have to be cut between words and chained; do that when people ask for speeches
def talk(start, wav, prompt, sec, w, h, out, fps=32):
    """A clip of the picture (in ComfyUI input) speaking the wav, with LTX-2. The voice starts LEAD seconds in. The prompt is
    about the people only: words for something that is not in the picture make the model cut to another place, and "tripod" draws one."""
    prompt=f"Static shot, the picture does not move. One continuous shot. {prompt}"
    said=ff_dur(wav); sec=max(sec,LEAD+said+0.4)
    if sec>TALK_MAX: raise RuntimeError(f"This line takes {said:.0f} seconds to say, and lip sync works up to {TALK_MAX-1}. Split the line over two scenes, or switch lip sync off for this scene.")
    only("ltx"); tag=uuid.uuid4().hex[:6]; level,voice=(OUTDIR/f"{Path(out).stem}_{tag}{x}.wav" for x in ("_level","_said"))
    rate=30 if fps==60 else fps; k=min(1,(832*480/(w*h))**0.5); gw,gh=(max(256,round(x*k/32)*32) for x in (w,h))
    skip=3; frames=-(-round(sec*rate+skip)//8)*8+1  # skip: the first frames still show the compressed start picture
    ck="ltx-2-19b-dev-fp8.safetensors"
    try:
        ff("-i",wav,"-af","loudnorm=I=-16:TP=-1.5","-ar","48000","-ac","2",level)
        heard=to_input(build_track([(None,LEAD+skip/rate),(level,sec)],frames/rate,voice),"talk")
        for seed in (random.randint(1,2**31),random.randint(1,2**31)):
            g={"ck":N("CheckpointLoaderSimple",ckpt_name=ck),"av":N("LTXVAudioVAELoader",ckpt_name=ck),"lo":N("LoraLoaderModelOnly",model=["ck",0],lora_name="ltx-2-19b-distilled-lora-384.safetensors",strength_model=1.0),
               "cam":N("LoraLoaderModelOnly",model=["lo",0],lora_name="ltx-2-19b-lora-camera-control-static.safetensors",strength_model=1.0),
               "te":N("LTXAVTextEncoderLoader",text_encoder="gemma_3_12B_it_fp4_mixed.safetensors",ckpt_name=ck,device="default"),"p":N("CLIPTextEncode",clip=["te",0],text=prompt),"z":N("ConditioningZeroOut",conditioning=["p",0]),
               "c":N("LTXVConditioning",positive=["p",0],negative=["z",0],frame_rate=float(rate)),
               # img_compression: from a clean picture the model likes to make a clip that does not move at all
               "im":N("LoadImage",image=start),"sc":N("ImageScale",image=["im",0],upscale_method="lanczos",width=gw,height=gh,crop="center"),"pp":N("LTXVPreprocess",image=["sc",0],img_compression=60),
               "lv":N("EmptyLTXVLatentVideo",width=gw,height=gh,length=frames,batch_size=1),"iv":N("LTXVImgToVideoInplace",vae=["ck",2],image=["pp",0],latent=["lv",0],strength=1.0,bypass=False),
               "la":N("LoadAudio",audio=heard),"ae":N("LTXVAudioVAEEncode",audio=["la",0],audio_vae=["av",0]),"mk":N("SolidMask",value=0.0,width=1024,height=1024),"am":N("SetLatentNoiseMask",samples=["ae",0],mask=["mk",0]),
               "al":N("LTXVConcatAVLatent",video_latent=["iv",0],audio_latent=["am",0]),"g":N("CFGGuider",model=["cam",0],positive=["c",0],negative=["c",1],cfg=1.0),
               "s":N("ManualSigmas",sigmas="1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"),"k":N("KSamplerSelect",sampler_name="euler"),"r":N("RandomNoise",noise_seed=seed),
               "sa":N("SamplerCustomAdvanced",noise=["r",0],guider=["g",0],sampler=["k",0],sigmas=["s",0],latent_image=["al",0]),"sp":N("LTXVSeparateAVLatent",av_latent=["sa",0]),
               "d":N("VAEDecodeTiled",samples=["sp",0],vae=["ck",2],tile_size=512,overlap=64,temporal_size=64,temporal_overlap=8)}
            if fps>rate: g["rife"]=rife(["d",0],fps//rate)
            g|={"cv":N("CreateVideo",images=["rife" if fps>rate else "d",0],fps=float(fps)),"o":N("SaveVideo",video=["cv",0],filename_prefix="slate_talk",format="auto",codec="auto")}
            ff("-i",comfy_run(g,timeout=1800),"-an","-vf",f"trim=start_frame={skip*fps//rate},setpts=PTS-STARTPTS,"+fill(w,h),"-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18",out)
            if "freeze_start" not in ff("-i",out,"-vf","freezedetect=n=0.001:d=1.2","-f","null","-"): break
        return Path(out)
    finally:
        for f in (level,voice): f.unlink(missing_ok=True)

def rife(images, times): return N("RIFE VFI",ckpt_name="rife49.pth",frames=images,clear_cache_after_n_frames=10,multiplier=times,fast_mode=True,ensemble=True,scale_factor=1.0,dtype="float32",torch_compile=False,batch_size=1)

def comfy_i2v(start_name, prompt, frames, w=640, h=640, fps=32, end=None):
    """Wan 2.2 i2v, brought to the frame rate by RIFE. start_name: a png in ComfyUI input; end: one to arrive at. The speed-up LoRA
    keeps the camera nearly still, so the first quarter, where the movement is decided, is made without it (k0). cfg 3.5 there burned the colours in 2 of 4 clips."""
    seed=random.randint(1,2**31); up,nth=FPS[fps]; only("wan")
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
       "shi0":N("ModelSamplingSD3",model=["mhi",0],shift=5.0),
       "k0":N("KSamplerAdvanced",model=["shi0",0],add_noise="enable",noise_seed=seed,steps=8,cfg=2.0,sampler_name="euler",scheduler="simple",positive=["i2v",0],negative=["i2v",1],latent_image=["i2v",2],start_at_step=0,end_at_step=2,return_with_leftover_noise="enable"),
       "khi":{"class_type":"KSamplerAdvanced","inputs":{"model":["shi",0],"add_noise":"disable","noise_seed":seed,"steps":4,"cfg":1.0,"sampler_name":"euler","scheduler":"simple","positive":["i2v",0],"negative":["i2v",1],"latent_image":["k0",0],"start_at_step":1,"end_at_step":2,"return_with_leftover_noise":"enable"}},
       "klo":{"class_type":"KSamplerAdvanced","inputs":{"model":["slo",0],"add_noise":"disable","noise_seed":seed,"steps":4,"cfg":1.0,"sampler_name":"euler","scheduler":"simple","positive":["i2v",0],"negative":["i2v",1],"latent_image":["khi",0],"start_at_step":2,"end_at_step":4,"return_with_leftover_noise":"disable"}},
       "dec":{"class_type":"VAEDecode","inputs":{"samples":["klo",0],"vae":["vae",0]}},
       "rife":rife(["dec",0],up), "cv":N("CreateVideo",images=["rife",0],fps=float(fps)),
       "save":{"class_type":"SaveVideo","inputs":{"video":["cv",0],"filename_prefix":"film_clip","format":"auto","codec":"auto"}}}
    if nth>1: g["nth"]=N("VHS_SelectEveryNthImage",images=["rife",0],select_every_nth=nth,skip_first_images=0); g["cv"]["inputs"]["images"]=["nth",0]
    if end: g["last"]=N("LoadImage",image=end); g["i2v"]["class_type"]="WanFirstLastFrameToVideo"; g["i2v"]["inputs"]["end_image"]=["last",0]
    return comfy_run(g, timeout=1800)

def last_frame_to_input(mp4, tag):
    """Extract the exact last frame of mp4 as a png in ComfyUI input (for chaining continuity)."""
    name=f"film_{tag}_{uuid.uuid4().hex[:6]}.png"; dst=COMFY_IN/name
    try: ff("-sseof","-1","-i",mp4,"-update","1",dst)
    except RuntimeError: pass
    if not dst.exists(): ff("-i",mp4,"-update","1",dst)
    return name

BLEND = 0.6  # seconds a transition takes
def concat_clips(clips, out, fps=32, enter=(), fade=False, hold=0):
    """Concat clips; drop the first (shared/duplicate) frame of every clip after the first. enter: per clip the xfade transition it
    comes in with, or ""; the clip before it holds its last frame meanwhile, so the sound stays in step. fade: from and to black. hold: seconds the
    last picture stays (the end card is drawn on it, and then fades instead)."""
    if len(clips)==1 and not fade and not hold: shutil.copy(clips[0],out); return out
    cmd=[]; parts=[]; groups=[]; same=f"fps={fps},settb=1/{fps},format=yuv420p"  # groups: clips joined by cuts, [transition, labels, seconds]
    for i,c in enumerate(clips):
        cmd+=["-i",c]; parts.append(f"[{i}:v]{f'fps={fps},trim=start_frame=1,' if i else ''}setpts=PTS-STARTPTS,{same}[v{i}]")
        blend=enter[i] if i and i<len(enter) else ""
        if blend or not i: groups.append([blend,"",0.0])
        groups[-1][1]+=f"[v{i}]"; groups[-1][2]+=ff_dur(c)-(1/fps if i else 0)
    now=""; end=0.0
    for n,(blend,labels,sec) in enumerate(groups):
        parts.append(labels+f"concat=n={labels.count('[')}:v=1,{same}"+(f",tpad=stop_mode=clone:stop_duration={BLEND+0.2}" if n+1<len(groups) else "")+f"[g{n}]")
        if n: parts.append(f"{now}[g{n}]xfade=transition={blend}:duration={min(BLEND,max(0.1,sec-0.1)):.3f}:offset={end:.3f}[x{n}]")
        now=f"[{'x' if n else 'g'}{n}]"; end+=sec
    parts.append(now+",".join([f"tpad=stop_mode=clone:stop_duration={hold}"]*bool(hold)+["fade=t=in:d=0.8"]*fade+[f"fade=t=out:st={max(0,end-1):.3f}:d=1"]*(fade and not hold) or ["null"])+"[o]")
    ff(*cmd,"-filter_complex",";".join(parts),"-map","[o]","-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18","-r",fps,out)
    return out

def chunk_frames(total):
    """Split the requested frame count into safe chunks (each 4k+1, <=MAX_CLIP_FRAMES, evenly).
    Chunks share one frame, and lengths round up: a clip shorter than asked for cuts its narration off."""
    steps=max(17,int(total))-1; n=-(-steps//(MAX_CLIP_FRAMES-1))
    return [-(-steps//(4*n))*4+1]*n  # Wan temporal stride 4 -> 4k+1

def upscale_video(src, out, short):
    """Enlarge until the short side has that many lines: 1080p is 1920x1080, and 1080x1920 upright."""
    ff("-i",src,"-vf",f"scale=w='if(gt(iw,ih),-2,{int(short)})':h='if(gt(iw,ih),{int(short)},-2)':flags=lanczos","-c:v","libx264","-pix_fmt","yuv420p","-crf","17","-c:a","copy",out)

def frame_at(mp4, t, out_png):
    """Extract the frame at t seconds from mp4 as an image (for QC / thumbnails)."""
    ff("-ss",f"{max(0,t):.2f}","-i",mp4,"-frames:v","1",out_png)
    return out_png

def render_one_scene(prompt, frames, start, w, h, name, status=lambda s:None, fps=32, end=None):
    """Animate from the start image (a file in ComfyUI input, like end, the picture to arrive at) for any length: chunked, each
    chunk continues from the previous one's last frame. frames: at base_rate(fps). Returns the clip OUTDIR/name.mp4."""
    lens=chunk_frames(frames); chunks=[]
    for ci,f in enumerate(lens):
        status(f"part {ci+1} of {len(lens)}" if len(lens)>1 else "")
        if ci: start=last_frame_to_input(chunks[-1], f"{name}c{ci}")
        loc=OUTDIR/f"{name}_c{ci}.mp4"
        shutil.copy(comfy_i2v(start, prompt+", cinematic, smooth motion, highly detailed", f, w, h, fps, end if ci==len(lens)-1 else None), loc); chunks.append(loc)
    clip=OUTDIR/f"{name}.mp4"; concat_clips(chunks, clip, fps)
    for c in chunks: c.unlink(missing_ok=True)
    return clip

def handheld(clip):
    """Sway like a camera held by hand, in place: a crop 5% smaller than the picture that wanders on slow sines which do not repeat."""
    w,h=ff_size(clip); out=clip.with_name(clip.stem+"_h.mp4")
    ff("-i",clip,"-vf",f"scale={w*2}:{h*2}:flags=bicubic,crop=iw*0.95:ih*0.95:x='(iw-ow)*(0.5+0.28*sin(2.1*t)+0.14*sin(5.3*t+1)+0.05*sin(13*t))':y='(ih-oh)*(0.5+0.26*sin(2.9*t)+0.16*sin(6.1*t+2)+0.05*sin(15*t))',scale={w}:{h},setsar=1",
       "-c:v","libx264","-pix_fmt","yuv420p","-crf","15","-c:a","copy",out)
    out.replace(clip); return clip

def glide(clip, move):
    """The camera moves of TALK_MOVES, in place, on a clip that was filmed standing still. perspective, unlike crop, does not jump from pixel to pixel."""
    if move not in TALK_MOVES: return clip
    n=float(re.findall(r"frame=\s*(\d+)",ff("-i",clip,"-map","0:v","-f","null","-"))[-1]); out=clip.with_name(clip.stem+"_g.mp4")
    p=f"clip((on-{n*.15})/{n*.08},0,1)" if move=="crash zoom" else f"min(1,on/{n})"
    z,x,y=(f"({a}+({b-a})*{p})" for a,b in zip(*TALK_MOVES[move])); l,t=f"(W-W/{z})*{x}",f"(H-H/{z})*{y}"; r,b=f"{l}+W/{z}",f"{t}+H/{z}"
    ff("-i",clip,"-vf",f"perspective=x0='{l}':y0='{t}':x1='{r}':y1='{t}':x2='{l}':y2='{b}':x3='{r}':y3='{b}':interpolation=cubic:eval=frame",
       "-c:v","libx264","-pix_fmt","yuv420p","-crf","15","-c:a","copy",out)
    out.replace(clip); return clip

def build_track(items, total_dur, out):
    """items: [(wav|None, scene_seconds)] for all scenes in order. Place each scene's audio (narration or SFX) at its scene offset; fit to total_dur. None if no audio."""
    cmd=[]; fc=[]; labels=[]; off=0.0; k=0
    for wav,dur in items:
        if wav:
            cmd+=["-i",str(wav)]; ms=int(off*1000)
            # trim to the scene length (no bleed into the next), then delay to the scene start
            fc.append(f"[{k}:a]atrim=0:{float(dur):.3f},asetpts=PTS-STARTPTS,adelay={ms}|{ms}[a{k}]"); labels.append(f"[a{k}]"); k+=1
        off+=float(dur)
    if k==0: return None
    # a silent base of the full length sets the duration. Not apad+atrim: that makes ffmpeg 7 hang now and then (5 of 60 runs)
    fc.append(f"anullsrc=r=48000:cl=stereo:d={total_dur:.3f}[base];[base]"+"".join(labels)+f"amix=inputs={k+1}:duration=first:normalize=0[a]")
    cmd+=["-filter_complex",";".join(fc),"-map","[a]","-c:a","pcm_s16le",out]
    ff(*cmd)
    return out

def master_mix(video, voice, music, sfx, out, volume=(1,1,1)):
    """Film audio master: loudnorm narration, duck music under it, then bring the whole mix to -14 LUFS, the level of
    streaming sites, with peaks under -1.5 dB. volume: of voice, music and effects; 1 is Slate's own balance. Copies video if no audio."""
    vdur=ff_dur(video); cmd=["-i",video]; idx={}; n=1
    for key,path in (("voice",voice),("music",music),("sfx",sfx)):
        if path: cmd+=["-i",str(path)]; idx[key]=n; n+=1
    if not idx: shutil.copy(video,out); return out
    fc=[]; mix=[]
    if "voice" in idx:
        if "music" in idx:
            fc.append(f"[{idx['voice']}:a]loudnorm=I=-16:TP=-1.5:LRA=11,asplit=2[v0][vsc];[v0]volume={volume[0]}[vmix]")
        else:
            fc.append(f"[{idx['voice']}:a]loudnorm=I=-16:TP=-1.5:LRA=11,volume={volume[0]}[vmix]")
        mix.append("[vmix]")
    if "music" in idx:
        fade=f"afade=t=out:st={max(0,vdur-2):.3f}:d=2"  # end on a fade, not a cut
        if "voice" in idx:
            fc.append(f"[{idx['music']}:a]{fade},volume={0.6*volume[1]:.3f}[m0];[m0][vsc]sidechaincompress=threshold=0.05:ratio=6:attack=20:release=300[m]")
        else:
            fc.append(f"[{idx['music']}:a]{fade},volume={0.85*volume[1]:.3f}[m]")
        mix.append("[m]")
    if "sfx" in idx:
        fc.append(f"[{idx['sfx']}:a]volume={0.7*volume[2]:.3f}[s]"); mix.append("[s]")
    fc.append("".join(mix)+f"amix=inputs={len(mix)}:duration=longest:normalize=0"); gain=0
    if "voice" in idx or "music" in idx:  # effects alone keep their level: a quiet scene stays quiet
        lufs=float(re.findall(r"I:\s+(\S+) LUFS",ff(*cmd,"-filter_complex",";".join(fc)+",ebur128[a]","-map","[a]","-t",f"{vdur:.3f}","-f","null","-"))[-1])
        if lufs>-50: gain=max(-12,min(12,-14-lufs))
    fc[-1]+=f",volume={gain:.2f}dB,alimiter=limit=0.84:level=0,aresample=48000[a]"  # level=0: the limiter would push the peaks back up to 0 dB
    cmd+=["-filter_complex",";".join(fc),"-map","0:v:0","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-t",f"{vdur:.3f}",out]
    ff(*cmd)
    return out
