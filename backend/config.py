"""Slate Studio — configuration: service URLs, paths, model names and lookup tables. Nothing here is about one computer:
the programs are looked for, and data/settings.json ({"comfyui","models","films"}: folders) says where when that fails."""
import json, os, sys, time
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS",str(2**28))  # before cv2 is loaded: a small file can hold a picture that fills the memory. Phones make 200 million
from pathlib import Path
import imageio_ffmpeg

# --- paths ---
HERE       = Path(__file__).resolve().parent    # backend/
FRONTEND   = HERE.parent / "frontend"           # frontend/ (UI)
INDEX_HTML = FRONTEND / "index.html"
DATA = HERE.parent / "data"                     # settings, what is known about models, API keys; never inside OUTDIR, which is served
BROKEN = {}  # the files of ours that could not be read, for the page to tell of
def read_note(p, *need):
    """One thing that Slate keeps: a dict in which none of need is missing. ValueError when the file is damaged: a power cut can leave it empty, half or full of zeros."""
    try:
        d=json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(d,dict) or any(d.get(k) is None for k in need): raise ValueError(f"{p} is damaged")
    except ValueError: BROKEN[p]=1; raise
    BROKEN.pop(p,None); return d
def read_own(p, new):
    """A file with one list or one dict of everything; new, an empty one, when there is none yet. A damaged one is put aside: what is saved next would else be written over all that may still be in it."""
    for n in range(5):
        try: d=json.loads(p.read_text(encoding="utf-8")); break
        except FileNotFoundError: return new
        except ValueError: d=None; break
        except PermissionError:  # Windows: it is being written
            if n==4: raise
            time.sleep(0.05)
    if type(d) is type(new): return d
    aside=p.with_name(f"{p.stem}.damaged-{time.time_ns()}{p.suffix}")
    try: os.replace(p,aside); BROKEN[aside]=1; print("cannot read",p,"- kept as",aside.name)
    except FileNotFoundError: pass  # another request was faster
    return new
def broken(): return sorted(str(p) for p in {*list(BROKEN),*DATA.glob("*.damaged-*.json")} if p.is_file() and not p.name.startswith("found."))  # found.json is only looked up again
try: SETTINGS = read_own(DATA/"settings.json",{})
except OSError: SETTINGS = {}
OUTDIR = Path(SETTINGS.get("films") or HERE)/"outputs"; AWAY = None  # AWAY: the user's folder for films, when its disk is not connected (place.py)
if SETTINGS.get("films") and not OUTDIR.is_dir(): AWAY,OUTDIR = OUTDIR.parent,DATA/"away"
OUTDIR.mkdir(parents=True,exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

def put(p, data):
    """Write a file whole or not at all."""
    tmp=p.with_name(p.name+".tmp")
    with tmp.open("wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())  # on the disk before it gets its name: a power cut would leave an empty file
    swap(tmp,p)
def swap(new, p):
    """Put a file in the place of another."""
    for n in range(5):  # Windows: an antivirus, an indexer or a page may hold the file for a moment
        try: os.replace(new,p); return
        except PermissionError:
            if n==4: raise
            time.sleep(0.2)
def rid(f):
    """Delete what is not needed any more. What another program holds open stays: that is no reason to lose the work it was for."""
    try: f.unlink(missing_ok=True)
    except OSError as e: print("left:",f.name,repr(e)[:120])
def mtime(f):
    """When a file was changed last; 0 when it was deleted a moment ago."""
    try: return f.stat().st_mtime
    except OSError: return 0

# --- engines (engines.py starts them) ---
def comfy_in(folder):
    """The ComfyUI in this folder, in the shapes it comes in (the code itself, the portable, inside SwarmUI), or None."""
    return next((d for x in ("","ComfyUI","ComfyUI_windows_portable/ComfyUI","ComfyUI/ComfyUI_windows_portable/ComfyUI","SwarmUI/dlbackend/comfy/ComfyUI","dlbackend/comfy/ComfyUI")
                 if (d:=Path(folder)/x).joinpath("main.py").is_file() and (d/"comfy").is_dir()),None)
def find_comfy():
    """Where the user says it is, else beside Slate, beside the Python that runs Slate, or in the home folder."""
    if SETTINGS.get("comfyui"): return comfy_in(SETTINGS["comfyui"])
    return next(filter(None,map(comfy_in,(HERE.parent,HERE.parent.parent,Path(sys.executable).parent.parent,Path.home()))),None)
COMFY_APP = find_comfy()
COMFY_PORT = 17860                              # Slate's own: a ComfyUI that the user runs keeps its port, folders and add-ons
COMFY = f"http://127.0.0.1:{COMFY_PORT}"        # pictures, video, music, effects
VOICE = "http://127.0.0.1:17861"                # speech: llama.cpp's server, which setup.py gets
STEADY = "http://127.0.0.1:17862"               # the same program with the model for calm lines
ACTED = "http://127.0.0.1:17863"                # and with the model that acts
NATURAL = "http://127.0.0.1:17864"              # the most natural voice, see natural.py
NATURAL_HOME = DATA/"natural"                    # its makers' code, which setup.py gets
SPEECH = DATA/"speech"/("llama-server.exe" if os.name=="nt" else "llama-server")
DUB = DATA/"dub"                                 # the programs that listen to a video, see dub.py; setup.py gets them
ENGINE = DATA / "engine"; COMFY_IN, COMFY_OUT = ENGINE/"input", ENGINE/"output"  # what goes to ComfyUI and comes from it; engines.py empties them
MODELS = Path(SETTINGS["models"]) if SETTINGS.get("models") else COMFY_APP/"models" if COMFY_APP else DATA/"models"  # one folder per kind: checkpoints, loras, vae, ...

# --- generation constants ---
MAX_CLIP_FRAMES = 81  # ~5s @16fps base; safe single Wan clip on 16 GB VRAM. Lower if OOM.
QC_REGEN_THRESHOLD = 40  # default: scenes scoring below this (0-100) are auto-regenerated (tunable per film in the UI)
MAX_PICTURES = 8  # a storyboard is written from at most so many
MAX_SCENES = 24  # most scenes the planner is asked for; a hand-edited plan may have more
MIN_FREE_RAM = 1<<30  # bytes; a job that leaves less than this for three seconds is stopped before the computer freezes
QC_MAX_RETRIES = 3  # upper bound for auto-regenerate attempts per scene (each one is a full scene render)
NEG_WAN = "色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走"

# --- models ---
SDXL = {"steps":28,"cfg":6,"sampler":"dpmpp_2m","scheduler":"karras"}
KLEIN, KLEIN_BASE = {"steps":4,"cfg":1}, {"steps":25,"cfg":4}  # base: the one that was not taught to be fast
BASES = {  # base model, as Civitai names it -> how draw.py draws with it, where that is not euler, simple and no guidance
    "ZImageTurbo": {"steps":8,"cfg":1,"sampler":"res_multistep"}, "ZImageBase": {"steps":30,"cfg":4},
    "Flux.2 Klein 4B": KLEIN, "Flux.2 Klein 9B": KLEIN, "Flux.2 Klein 4B-base": KLEIN_BASE, "Flux.2 Klein 9B-base": KLEIN_BASE,
    "Flux.1 D": {"steps":20,"cfg":1,"guidance":3.5}, "Flux.1 S": {"steps":4,"cfg":1},
    "SDXL 1.0": SDXL, "Illustrious": SDXL, "Pony": SDXL, "NoobAI": SDXL, "SD 1.5": {**SDXL,"steps":25,"cfg":7},
}
HF_BASES = (  # the same, for the repository names Hugging Face uses
    (r"z-?_?image-?_?turbo","ZImageTurbo"), (r"flux\.?2-klein-(base-)?4b","Flux.2 Klein 4B"), (r"flux\.?2-klein-(base-)?9b","Flux.2 Klein 9B"),
    (r"flux\.?1-dev","Flux.1 D"), (r"flux\.?1-schnell","Flux.1 S"), (r"illustrious","Illustrious"), (r"pony","Pony"), (r"noobai","NoobAI"),
    (r"stable-diffusion-xl|sdxl","SDXL 1.0"), (r"stable-diffusion-v1-5","SD 1.5"))
_ZIT, _WAN, _ACE, _SA, _LTX, _CV = "Comfy-Org/Z-Image-Turbo", "Comfy-Org/Wan-2.2", "Comfy-Org/ACE-Step-1.5", "Comfy-Org/stable-audio-3", "Lightricks/LTX-2", "opencv/face_recognition_sface"
PARTS = {  # text encoders and VAEs that picture models share: repository, path in it, model folder, bytes
    "qwen_3_4b": (_ZIT,"split_files/text_encoders/qwen_3_4b.safetensors","text_encoders",8044982048),
    "qwen_3_8b": ("Comfy-Org/flux2-klein-9B","split_files/text_encoders/qwen_3_8b_fp8mixed.safetensors","text_encoders",8664848742),
    "t5xxl": ("comfyanonymous/flux_text_encoders","t5xxl_fp8_e4m3fn_scaled.safetensors","text_encoders",5157348688),
    "clip_l": ("comfyanonymous/flux_text_encoders","clip_l.safetensors","text_encoders",246144152),
    "ae": (_ZIT,"split_files/vae/ae.safetensors","vae",335304388),
    "flux2-vae": ("Comfy-Org/flux2-dev","split_files/vae/flux2-vae.safetensors","vae",336213556),
}
SMOOTH = "film_net_fp16.safetensors"  # draws the pictures between two frames
_WAN_PARTS = [(_WAN,"split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors","text_encoders",6735906897),
    (_WAN,"split_files/vae/wan_2.1_vae.safetensors","vae",253815318),
    ("Comfy-Org/frame_interpolation",f"frame_interpolation/{SMOOTH}","frame_interpolation",68882302)]
_LTX_PARTS = [(_LTX,"ltx-2-19b-dev-fp8.safetensors","checkpoints",27078716018),
    (_LTX,"ltx-2-19b-distilled-lora-384.safetensors","loras",7674558424),
    ("Comfy-Org/ltx-2","split_files/text_encoders/gemma_3_12B_it_fp4_mixed.safetensors","text_encoders",9447702218)]
_CUT = [("Comfy-Org/BiRefNet","background_removal/birefnet.safetensors","background_removal",444473596),
    ("Comfy-Org/BiRefNet","background_removal/lucida.safetensors","background_removal",884878856)]
_FIRE = "FireRedTeam/FireRedTTS3"
MODEL_SETS = [  # what Slate itself works with. about: the repository that describes it; files: repository, path in it, model folder, bytes
    {"id":"picture","name":"Z-Image Turbo","job":"Draws the first picture of every scene","about":"Tongyi-MAI/Z-Image-Turbo","files":[
        (_ZIT,"split_files/diffusion_models/z_image_turbo_bf16.safetensors","diffusion_models",12309866400),PARTS["qwen_3_4b"],PARTS["ae"]]},
    {"id":"references","name":"FLUX.2 klein","job":"Keeps characters and places the same, and changes pictures as you ask","about":"black-forest-labs/FLUX.2-klein-4B","files":[
        ("black-forest-labs/FLUX.2-klein-4b-fp8","flux-2-klein-4b-fp8.safetensors","diffusion_models",4070690344),PARTS["qwen_3_4b"],PARTS["flux2-vae"]]},
    {"id":"faces","name":"Face check","job":"Compares every face with the cast, and draws it again when it looks like somebody else","about":_CV,"ads":True,"licence":"MIT and Apache 2.0","files":[  # in the order faces.py loads them
        ("opencv/face_detection_yunet","face_detection_yunet_2023mar.onnx","faces",232589),
        (_CV,"face_recognition_sface_2021dec.onnx","faces",38696353)]},
    {"id":"pose","name":"Pose from a photo","job":"Reads how somebody in a photo holds their body, for the people on the stage","about":"opencv/pose_estimation_mediapipe","ads":True,"licence":"Apache 2.0","files":[  # in the order posed.py loads them
        ("opencv/person_detection_mediapipe","person_detection_mediapipe_2023mar.onnx","poses",11990159),
        ("opencv/pose_estimation_mediapipe","pose_estimation_mediapipe_2023mar.onnx","poses",5557238)]},
    {"id":"video","name":"Wan 2.2 image to video","job":"Brings the pictures to life","about":"Wan-AI/Wan2.2-I2V-A14B","files":[
        (_WAN,"split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors","diffusion_models",14294742832),
        (_WAN,"split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors","diffusion_models",14294742832),
        (_WAN,"split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors","loras",1226977424),
        (_WAN,"split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors","loras",1226977424),
        *_WAN_PARTS]},
    {"id":"quick","name":"LTX-2 video","job":"Brings pictures to life in less than half the time, sharp in HD too. It strays more from the picture than Wan 2.2","about":_LTX,"ads":True,"licence":"LTX-2 Community: free below $10 million yearly revenue","files":[
        (_LTX,"ltx-2-spatial-upscaler-x2-1.0.safetensors","latent_upscale_models",995765578),*_LTX_PARTS]},
    {"id":"change","name":"Bernini-R","job":"Changes a video as you say: its look, its light, or who is in it. The movement stays","about":"ByteDance/Bernini-R","ads":True,"licence":"Apache 2.0","files":[
        ("Comfy-Org/Bernini-R","diffusion_models/wan2.2_bernini_r_high_noise_int8_convrot.safetensors","diffusion_models",14535868680),
        ("Comfy-Org/Bernini-R","diffusion_models/wan2.2_bernini_r_low_noise_int8_convrot.safetensors","diffusion_models",14535868680),
        ("lightx2v/Wan2.1-T2V-14B-StepDistill-CfgDistill-Lightx2v","loras/Wan21_T2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors","loras",631344264),
        *_WAN_PARTS]},
    {"id":"follow","name":"SCAIL-2","job":"Lets the people in a scene move like the people in your video","about":"zai-org/SCAIL-2","ads":True,"licence":"MIT. SAM 3.1, which finds the people: SAM License, not for military use","files":[
        ("Comfy-Org/SCAIL-2","diffusion_models/wan2.1_14B_SCAIL_2_int8_convrot.safetensors","diffusion_models",16654506256),
        ("Comfy-Org/SCAIL-2","loras/wan2.1_SCAIL_2_DPO_lora_bf16.safetensors","loras",1226936552),
        ("lightx2v/Wan2.1-I2V-14B-480P-StepDistill-CfgDistill-Lightx2v","loras/Wan21_I2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors","loras",739472104),
        ("Comfy-Org/Wan_2.1_ComfyUI_repackaged","split_files/clip_vision/clip_vision_h.safetensors","clip_vision",1264219396),
        ("Comfy-Org/sam3.1","checkpoints/sam3.1_multiplex_fp16.safetensors","checkpoints",1745546848),
        *_WAN_PARTS]},
    {"id":"lips","name":"LTX-2","job":"Makes characters speak: lips that follow the voice","about":_LTX,"ads":True,"licence":"LTX-2 Community: free below $10 million yearly revenue","files":[
        (f"{_LTX}-19b-LoRA-Camera-Control-Static","ltx-2-19b-lora-camera-control-static.safetensors","loras",2214978664),*_LTX_PARTS]},
    {"id":"speech","name":"VoxCPM2","job":"Speaks the narration and the dialogue, in a voice you describe or record","about":"openbmb/VoxCPM2","ads":True,"licence":"Apache 2.0","files":[  # in the order engines.py names them
        ("ggml-org/VoxCPM2-GGUF","VoxCPM2-Q8_0.gguf","speech",1565764064),
        ("ggml-org/VoxCPM2-GGUF","mmproj-VoxCPM2-BF16.gguf","speech",2007741504)]},
    {"id":"steady","name":"ZONOS3-Mini","job":"Speaks the calm lines of characters, and the narrator if you choose it under Voice. It does not act","about":"Zyphra/ZONOS3-Mini","ads":True,"licence":"Apache 2.0","files":[  # the same program runs it
        ("ggml-org/ZONOS3-Mini-GGUF","ZONOS3-Mini-BF16.gguf","speech",1605924288),
        ("ggml-org/ZONOS3-Mini-GGUF","mmproj-ZONOS3-Mini-F32.gguf","speech",1142502880)]},
    {"id":"acting","name":"Drama 3","job":"Acts the lines: it sobs, pants, shouts, laughs and coughs as the scene asks. Built with Fish Audio","about":"fishaudio/drama-3","ads":True,"licence":"Fish Audio Community: free below $500,000 yearly revenue, not for a voice service you offer to others","files":[  # and this one too
        ("LattifAI/Drama-3-GGUF","drama3-2bpw-k192.gguf","speech",8646023296),
        ("LattifAI/Drama-3-GGUF","mmproj-drama3-q8_0.gguf","speech",2171976224)]},
    {"id":"natural","name":"FireRedTTS3","job":"Reads the narration and the calm lines of characters, the most natural of the voices. It copies a voice, takes longer and needs an NVIDIA card, with 8.5 GB of its memory","about":"FireRedTeam/FireRedTTS3","ads":True,"licence":"Apache 2.0","files":[  # in the folders where its makers' code looks for them
        *((_FIRE,f"{d}/{f}","natural/"+d,size) for d,f,size in (("fireredtts3_base","model.safetensors",8482608484),("fireredtts3_base","config.json",420),("redae","model.safetensors",3775160672),("redae","config.json",853),
            ("campp","campplus_voxceleb.bin",29357703),("text_tokenizer","tokenizer.json",11422654),("text_tokenizer","tokenizer_config.json",9732)))]},
    {"id":"music","name":"ACE-Step 1.5","job":"Composes the music, with tempo, key and sung words","about":"ACE-Step/Ace-Step1.5","files":[
        (_ACE,"checkpoints/ace_step_1.5_turbo_aio.safetensors","checkpoints",10025478736)]},
    {"id":"effects","name":"Stable Audio 3","job":"Makes the sound effects, from what is heard in each scene","about":"stabilityai/stable-audio-3-medium","ads":True,"licence":"Stability AI Community: free below $1 million yearly revenue","files":[
        (_SA,"checkpoints/stable_audio_3_medium.safetensors","checkpoints",9222116660),
        (_SA,"text_encoders/t5gemma_b_b_ul2.safetensors","text_encoders",1187264003)]},
    {"id":"detail","name":"SeedVR2","job":"Draws the detail of a larger picture when a film is enlarged: skin, hair, cloth","about":"ByteDance-Seed/SeedVR2-3B","ads":True,"licence":"Apache 2.0","files":[  # "old": the newer weights draw patterns on cloth and water
        ("Comfy-Org/SeedVR2","diffusion_models/seedvr2_3b_old_int8_convrot.safetensors","diffusion_models",3458259704),
        ("Comfy-Org/SeedVR2","vae/seedvr2_ema_vae_fp16.safetensors","vae",501324814)]},
    {"id":"cutout","name":"Cut-out","job":"Removes the background of a picture, for stickers, products and layouts","about":"egeorcun/lucida","ads":True,"licence":"MIT","files":_CUT},
    {"id":"solid","name":"TRELLIS.2","job":"Makes a 3D model of an object, from a picture or from words","about":"microsoft/TRELLIS.2-4B","ads":True,"licence":"MIT. DINOv3, which looks at the picture: DINOv3 License, not for military use","files":[
        ("Comfy-Org/TRELLIS.2","diffusion_models/trellis_2_int8_convrot.safetensors","diffusion_models",5253048192),
        ("Comfy-Org/TRELLIS.2","vae/trellis_2_shape_vae_bf16.safetensors","vae",1095844024),
        ("Comfy-Org/TRELLIS.2","vae/trellis_2_texture_vae_bf16.safetensors","vae",948461364),
        ("Comfy-Org/TRELLIS.2","clip_vision/dino_v3_vit_l.safetensors","clip_vision",1212559776),
        *_CUT]},
    {"id":"dub","name":"Dubbing","job":"Hears who says what in a video and takes the voices out of its sound, so that it can speak another language","about":"KimberleyJSN/melbandroformer","ads":True,"licence":"MIT, Apache 2.0 and CC BY 4.0","files":[  # setup.py gets the programs that go with them
        ("KimberleyJSN/melbandroformer","MelBandRoformer.ckpt","dub",913106900),
        ("ggerganov/whisper.cpp","ggml-large-v3-turbo-q5_0.bin","dub",574041195)]},
]

# --- lookup tables ---
FORMATS = {  # 16 GB friendly; multiples of 16 for Wan
    "Square 1:1 (640²)": (640,640),
    "YouTube 16:9 (832×480)": (832,480),
    "YouTube HD 16:9 (1280×720) — heavy": (1280,720),
    "Shorts 9:16 (480×832)": (480,832),
    "Shorts HD 9:16 (720×1280) — heavy": (720,1280),
    "Cinematic 21:9 (960×416)": (960,416),
    "Classic 4:3 (736×560)": (736,560),
    "Feed 4:5 (560×704)": (560,704),
}
# frames per second of a film -> (how many frames FILM makes of one, which of them are kept): the video model moves naturally at about 16
FPS = {24:(3,2), 25:(3,2), 30:(2,1), 60:(4,1), 32:(2,1)}
FPS_ABOUT = {24:"Cinema: films, series and most ads", 25:"European television", 30:"Phones, social media, screen recordings", 60:"Very smooth: sport, games, product close-ups"}  # 32 only for films from before there was a choice
# where a film can go -> the frame, and [seconds, what to know about a film that is longer]. The limits were checked on 2026-12-23:
# TikTok: support.tiktok.com, "Camera tools". Instagram: help.instagram.com/225190788256708; a video in the feed is a reel too.
# YouTube: support.google.com/youtube/answer/12779649 (Shorts) and /71673 (long videos).
_REEL = [[180,"Instagram takes it, but shows reels over 3 minutes only to people who follow you."],[1200,"Instagram takes reels of up to 20 minutes."]]
PLATFORMS = {
    "tiktok": {"name":"TikTok","w":1080,"h":1920,"limits":[[3600,"TikTok takes uploads of up to 60 minutes."]]},
    "reels": {"name":"Reels","w":1080,"h":1920,"limits":_REEL},
    "shorts": {"name":"Shorts","w":1080,"h":1920,"limits":[[180,"YouTube takes Shorts of up to 3 minutes."]]},
    "feed": {"name":"Instagram feed","w":1080,"h":1350,"limits":_REEL},
    "square": {"name":"Square","w":1080,"h":1080,"limits":_REEL},
    "youtube": {"name":"YouTube","w":1920,"h":1080,"limits":[[900,"YouTube takes videos over 15 minutes only from verified accounts."],[43200,"YouTube takes videos of up to 12 hours."]]},
}
def base_rate(fps): up,nth=FPS[fps]; return fps*nth/up
# what the user (or the writer) chooses by name -> the words the models are given
# never the name of gear: the video model drew the tripod that the camera should have stood on. A camera move comes first in the text for the video model and says what the picture shows in the end: a short phrase at the end hardly moved the camera
MOTION_EN = {
    "static":"Static shot, the camera does not move.",
    "dolly in":"The camera pushes in: it moves forward toward the subject until the subject fills the frame.",
    "dolly out":"The camera pulls back: it moves away from the subject, the subject gets smaller and more of the place comes into view.",
    "slow zoom":"The camera creeps closer very slowly and evenly, the subject becomes a little larger.",
    "zoom out":"A slow, wide pull-back: the subject becomes smaller and smaller and the wide place around it appears.",
    "crash zoom":"Sudden crash zoom: the picture rushes in on the subject's face in an instant and stops.",
    "pan left":"The camera pans left: it turns to the left, the subject slides out toward the right edge and new scenery appears on the left.",
    "pan right":"The camera pans right: it turns to the right, the subject slides out toward the left edge and new scenery appears on the right.",
    "whip pan":"The camera whips to the right in one very fast pan, everything smears into horizontal motion blur, then it stops on new scenery.",
    "tilt up":"The camera tilts up slowly: the ground leaves the picture at the bottom, the sky above fills most of it, the tops of the scenery stay at the bottom edge.",
    "tilt down":"The camera tilts down: it turns downward to the ground, the sky leaves the picture at the top.",
    "truck left":"The camera slides sideways to the left, near things pass faster than the background.",
    "truck right":"The camera slides sideways to the right, near things pass faster than the background.",
    "crane up":"The camera goes up: it rises high above the subject and looks down on the place from above.",
    "crane down":"The camera sinks lower and lower, straight down, until it is just over the ground.",
    "orbit":"The camera orbits: it circles around the subject to the other side, the background sweeps past behind.",
    "tracking":"Tracking shot: the subject walks and the camera follows close behind at the same speed, the place passes by.",
    "leading":"Leading shot: the subject walks toward us and the camera moves backward in front at the same speed, the face stays in view.",
    "aerial":"Aerial shot: the camera climbs high into the air and glides over the place, the subject becomes tiny far below.",
    "handheld":"Static shot, the camera does not move."}  # the model hardly shakes, so pipeline.handheld does it
# the camera while somebody speaks: (zoom, x, y) at the first and the last frame; x and y say where in the picture the window sits, 0-1.
# LTX-2 closes the mouth when it moves the camera, so it films standing still and pipeline.glide moves the finished picture
TALK_MOVES = {
    "dolly in":((1,.5,.35),(1.25,.5,.35)), "slow zoom":((1,.5,.35),(1.12,.5,.35)), "crash zoom":((1,.5,.35),(1.4,.5,.35)),
    "dolly out":((1.25,.5,.35),(1,.5,.35)), "zoom out":((1.35,.5,.35),(1,.5,.35)),
    **dict.fromkeys(("pan left","truck left"),((1.18,1,.4),(1.18,0,.4))), **dict.fromkeys(("pan right","truck right"),((1.18,0,.4),(1.18,1,.4))),
    **dict.fromkeys(("tilt up","crane up"),((1.18,.5,1),(1.18,.5,0))), **dict.fromkeys(("tilt down","crane down"),((1.18,.5,0),(1.18,.5,1)))}
# moves that go up or down need room: a wide first picture, and its angle where the move has one of its own. From a medium shot LTX-2 climbs and comes back to the face;
# "sinks from above" in the words for the video sent the camera up
STARTS = {"aerial":"","crane up":"","crane down":"seen from high above, looking down at the subject and the wide ground around it"}
WIDE = ("wide","extreme wide")
SHOTS = {"extreme wide":"extreme wide shot, the subject is tiny in a vast place", "wide":"wide shot, the whole subject and its surroundings", "full":"full-length shot from some distance, the whole subject from the hair to the shoes, with room above the head and below the feet",
    "medium":"medium shot, the subject from the waist up", "close-up":"close-up, the face or object fills the frame", "extreme close-up":"extreme close-up of one detail",
    "over the shoulder":"over-the-shoulder shot, the blurred back of one person in the foreground, the other person faces the camera", "two shot":"two shot, both subjects in the frame",
    "point of view":"point-of-view shot, seen through the eyes of the character", "insert":"insert shot of an object in detail"}
ANGLES = {"eye level":"eye-level angle", "low":"low angle, looking up at the subject", "high":"high angle, looking down at the subject", "overhead":"bird's-eye view from directly above, the camera points straight down, the ground fills the whole picture",
    "ground":"worm's-eye view, the camera lies on the ground, the ground is huge and blurred in front, the subject towers above it", "dutch":"tilted dutch angle", "profile":"side view in profile", "from behind":"seen from behind", "three-quarter":"three-quarter view"}
LENSES = {"ultra wide":"14mm ultra wide lens, deep perspective", "wide 24mm":"24mm wide lens, everything in focus", "natural 35mm":"35mm lens", "portrait 85mm":"85mm lens, shallow depth of field, soft background",
    "telephoto 200mm":"200mm telephoto lens, the background looks large and close behind the subject and is strongly blurred", "macro":"macro lens, tiny details", "fisheye":"extreme fisheye lens, circular distortion, strongly curved horizon, straight lines bend outward", "anamorphic":"anamorphic lens, long horizontal blue lens flares across the picture, oval bokeh", "tilt-shift":"tilt-shift photograph from a high viewpoint, a thin sharp band, strong blur above and below it, everything looks like a tiny model"}
LIGHTS = {"golden hour":"warm golden hour sunlight, long shadows", "blue hour":"blue hour dusk light", "overcast":"soft overcast daylight", "midday sun":"hard midday sun", "moonlight":"night, cold moonlight",
    "candlelight":"warm candlelight in a dark room", "firelight":"flickering orange firelight", "window light":"soft light from a side window", "neon":"neon lights, coloured reflections at night", "studio softbox":"clean, soft, even studio light",
    "backlit":"strong backlight, glowing rim, silhouette", "low key":"low-key light, deep shadows, one light source", "high key":"bright high-key light, almost no shadows", "volumetric":"volumetric light beams through haze"}
LOOKS = {  # they only fill in the film's look, which the user can go on writing
    "Modern cinema":"cinematic film still, natural colours, fine film grain", "35 mm film":"shot on 35 mm film, warm halation, visible grain, muted colours", "Film noir":"monochrome black and white photograph without any colour, 1940s film noir, high contrast, hard shadows",
    "Documentary":"documentary photography, available light, honest colours", "Commercial":"premium commercial photography, crisp detail, clean colours, polished light", "Teal and orange":"blockbuster colour grade, teal shadows, orange highlights",
    "1970s":"1970s film stock, faded warm colours, soft contrast", "Storybook":"symmetrical composition, flat pastel colours, storybook production design",
    "Science fiction":"sleek science fiction, cold light, brushed metal, haze", "Dark fantasy":"dark fantasy, mist, desaturated greens, painterly light", "3D animation":"3D animated family film, soft shapes, expressive faces, warm light",
    "Anime":"hand-drawn anime film, painted backgrounds, clean lines", "Watercolour":"watercolour illustration, paper texture, soft edges", "Stop motion":"stop-motion film, handmade miniature sets, felt and clay",
    "Comic book":"comic book art, bold ink lines, halftone dots", "Pixel art":"detailed 16-bit pixel art"}
TRANSITIONS = {"dissolve":"fade", "through black":"fadeblack", "through white":"fadewhite", "blur":"hblur", "smooth":"smoothleft", "wipe":"wipeleft", "slide":"slideleft", "push up":"slideup", "circle":"circleopen", "zoom":"zoomin", "pixels":"pixelize"}  # -> ffmpeg's xfade; none is a cut
VOICE_DESIGN = {"gender":["female","male"], "age":["child","teenager","young adult","middle-aged","elderly"], "pitch":["very low pitch","low pitch","moderate pitch","high pitch","very high pitch"], "style":["whisper"],
    "accent":[f"{a} accent" for a in ("american","british","australian","canadian","indian","chinese","japanese","korean","portuguese","russian")]}  # suggestions: the voice model reads any description
VOICE_HOW = {  # how a line is said: the word people and the writer use -> what the voice model is told, each tried out by measuring how far the voice moves
    "body":{"ill":"sick with a bad cold, hoarse and congested, weak and slow, coughing","eating":"mumbling with food in the mouth, chewing, muffled and unclear",
        "out of breath":"panting and gasping for air after running, short broken phrases","crying":"sobbing, trembling voice breaking with tears, sniffling, slow",
        "sleepy":"half asleep, yawning, drowsy, very slow and low, mumbling","freezing":"freezing, teeth chattering, trembling shaky voice",
        "in pain":"badly hurt, groaning in pain, strained voice through clenched teeth","drunk":"very drunk, slurred speech, slow and dragging, unsteady"},
    "mood":{"whispering":"whispering very quietly, breathy, no voice, only air","shouting":"shouting at the top of the voice, loud and intense",
        "excited":"thrilled, bright, fast, high energy, smiling","laughing":"laughing out loud while speaking, giggling, breathless with laughter",
        "sad":"deeply sad, quiet, slow, low voice full of grief","angry":"furious, harsh, tense voice, almost shouting","afraid":"terrified, trembling, breathless, high tense voice"}}
ACTING = {  # the same words for the model that acts: how, and the sounds before the line, between its sentences and after it
    "ill":("very sick with a heavy cold, congested nose, hoarse and weak",["coughs"],["sniffles","coughs"],["groans"]),"eating":("talking with a mouth full of food, chewing loudly, muffled",["chewing"],["chewing","swallows"],["chewing"]),
    "out of breath":("exhausted from sprinting, panting heavily between every phrase",["panting"],["gasps","panting"],["panting"]),"crying":("crying hard, sobbing, voice breaking, gasping between words",["crying"],["sobbing","sniffles"],["sobs"]),
    "sleepy":("half asleep, drowsy, very slow and low",["yawns"],["sighs"],[]),"freezing":("freezing cold, teeth chattering, shivering voice",["shivering breath"],["teeth chattering"],["shivers"]),
    "in pain":("badly hurt, in agony, strained voice through clenched teeth",["groans in pain"],["gasps","groans"],["groans"]),"drunk":("very drunk, slurring, dragging the words, unsteady",[],["hiccups"],["burps"]),
    "whispering":("whispering very quietly, only breath, no voice",[],[],[]),"shouting":("shouting at the top of the lungs",[],["shouting"],[]),"excited":("thrilled, bright, fast, bursting with energy",["gasps"],[],["laughs"]),
    "laughing":("laughing so hard they can barely talk",["laughs"],["laughing"],["laughs"]),"sad":("deeply sad, quiet, voice full of grief",["sighs"],["sighs"],[]),
    "angry":("screaming in rage, furious",[],["angry breathing","shouting"],[]),"afraid":("terrified, voice shaking, hyperventilating",["gasps"],["whimpers"],[])}
SAMPLE = {  # what a narrator made for a film says first, when the film's own lines are too short to hear a melody in
    "en":"Every evening, just before the lamps are lit, somebody comes down to the quay and waits. Who is it? Nobody in the town has ever dared to ask.",
    "tr":"Her akşam, lambalar yanmadan hemen önce, biri rıhtıma iner ve bekler. Kim bu? Kasabada kimse sormaya cesaret edemedi.",
    "de":"Jeden Abend, kurz bevor die Lampen angehen, kommt jemand zum Kai und wartet. Wer ist das? Niemand in der Stadt hat je gewagt zu fragen.",
    "fr":"Chaque soir, juste avant qu'on allume les lampes, quelqu'un descend sur le quai et attend. Qui est-ce ? Personne en ville n'a jamais osé le demander.",
    "es":"Cada tarde, justo antes de que se enciendan las lámparas, alguien baja al muelle y espera. ¿Quién es? Nadie en el pueblo se ha atrevido a preguntar."}
VOICE_EFFECTS = {  # what the recording goes through -> ffmpeg's filters
    "broadcast":"highpass=f=80,equalizer=f=180:t=q:w=1:g=3,equalizer=f=4000:t=q:w=1:g=3,acompressor=threshold=0.1:ratio=4:attack=5:release=80",
    "cinematic":"equalizer=f=110:t=q:w=0.9:g=5,equalizer=f=3000:t=q:w=1:g=-1.5,acompressor=threshold=0.1:ratio=3,aecho=0.9:0.9:40|75:0.12|0.07",
    "podcast":"highpass=f=90,equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3500:t=q:w=1:g=2,acompressor=threshold=0.08:ratio=3",
    "warm":"equalizer=f=220:t=q:w=0.8:g=4,lowpass=f=9000", "bright":"equalizer=f=200:t=q:w=1:g=-2,equalizer=f=5000:t=q:w=0.8:g=4",
    "telephone":"highpass=f=400,highpass=f=400,lowpass=f=3200,lowpass=f=3200,acompressor=threshold=0.05:ratio=6",
    "old radio":"highpass=f=250,lowpass=f=4000,equalizer=f=1500:t=q:w=1:g=5,acrusher=bits=8:mode=log:mix=0.4",
    "large room":"aecho=0.8:0.8:45|90|160|260:0.35|0.25|0.18|0.1", "through a wall":"lowpass=f=500,lowpass=f=700"}
KEYS = [f"{n} {m}" for m in ("major","minor") for n in ("C","D","E","F","G","A","B","Bb","Eb","F#")]
LANG_NAMES = {"en":"English","tr":"Turkish","es":"Spanish","de":"German","fr":"French",
    "it":"Italian","pt":"Portuguese","ru":"Russian","ja":"Japanese","zh":"Chinese","ar":"Arabic","hi":"Hindi"}
