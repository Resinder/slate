"""Slate Studio — configuration: service URLs, paths, model names and lookup tables.
Retarget a machine by editing here (full portability is tracked in ROADMAP #1)."""
from pathlib import Path
import imageio_ffmpeg

# --- services ---
SWARM = "http://127.0.0.1:7801"
COMFY = SWARM + "/ComfyBackendDirect"   # ComfyUI managed by SwarmUI (audio graphs)
VOICE = "http://127.0.0.1:3900"         # VoiceStudio TTS

# --- paths ---
SWARM_OUT = Path(r"D:/AI-Studio/SwarmUI/Output")
COMFY_OUT = Path(r"D:/AI-Studio/ComfyUI/ComfyUI_windows_portable/ComfyUI/output")
COMFY_IN  = Path(r"D:/AI-Studio/ComfyUI/ComfyUI_windows_portable/ComfyUI/input")
HERE       = Path(__file__).parent              # backend/
FRONTEND   = HERE.parent / "frontend"           # frontend/ (UI)
INDEX_HTML = FRONTEND / "index.html"
MODELS = COMFY_OUT.parent / "models"             # one folder per kind: checkpoints, loras, vae, ...
DATA = HERE.parent / "data"                     # what is known about models, API keys; never inside OUTDIR, which is served
OUTDIR = HERE / "outputs"; OUTDIR.mkdir(exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# --- generation constants ---
MAX_CLIP_FRAMES = 81  # ~5s @16fps base; safe single Wan clip on 16 GB VRAM. Lower if OOM.
QC_REGEN_THRESHOLD = 40  # default: scenes scoring below this (0-100) are auto-regenerated (tunable per film in the UI)
MAX_SCENES = 24  # most scenes the planner is asked for; a hand-edited plan may have more
QC_MAX_RETRIES = 3  # upper bound for auto-regenerate attempts per scene (each one is a full scene render)
# name fragments that mark a model as NOT a text-to-image (first-frame) model
IMG_EXCLUDE = ("ace_step","wan","ltx","rife","mmaudio","synchformer","bigvgan","umt5","upscal")
NEG_WAN = "色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走"

# --- models ---
SDXL = {"steps":28,"cfgscale":6}
BASES = {  # base model, as Civitai names it -> SwarmUI settings to draw with it
    "ZImageTurbo": {"steps":8,"cfgscale":1,"sampler":"res_multistep","scheduler":"simple"},
    "ZImageBase": {"steps":30,"cfgscale":4},
    "Flux.2 Klein 4B": {"steps":4,"cfgscale":1}, "Flux.2 Klein 9B": {"steps":4,"cfgscale":1},
    "Flux.1 D": {"steps":20,"cfgscale":1}, "Flux.1 S": {"steps":4,"cfgscale":1},
    "SDXL 1.0": SDXL, "Illustrious": SDXL, "Pony": SDXL, "NoobAI": SDXL, "SD 1.5": {"steps":25,"cfgscale":7},
}
HF_BASES = (  # the same, for the repository names Hugging Face uses
    (r"z-?_?image-?_?turbo","ZImageTurbo"), (r"flux\.?2-klein-(base-)?4b","Flux.2 Klein 4B"), (r"flux\.?2-klein-(base-)?9b","Flux.2 Klein 9B"),
    (r"flux\.?1-dev","Flux.1 D"), (r"flux\.?1-schnell","Flux.1 S"), (r"illustrious","Illustrious"), (r"pony","Pony"), (r"noobai","NoobAI"),
    (r"stable-diffusion-xl|sdxl","SDXL 1.0"), (r"stable-diffusion-v1-5","SD 1.5"))
_ZIT, _WAN, _ACE, _MMA = "Comfy-Org/Z-Image-Turbo", "Comfy-Org/Wan-2.2", "Comfy-Org/ACE-Step", "Kijai/MMAudio_safetensors"
MODEL_SETS = [  # what Slate itself works with. about: the repository that describes it; files: repository, path in it, model folder, bytes
    {"id":"picture","name":"Z-Image Turbo","job":"Draws the first picture of every scene","about":"Tongyi-MAI/Z-Image-Turbo","files":[
        (_ZIT,"split_files/diffusion_models/z_image_turbo_bf16.safetensors","diffusion_models",12309866400),
        (_ZIT,"split_files/text_encoders/qwen_3_4b.safetensors","text_encoders",8044982048),
        (_ZIT,"split_files/vae/ae.safetensors","vae",335304388)]},
    {"id":"video","name":"Wan 2.2 image to video","job":"Brings the pictures to life","about":"Wan-AI/Wan2.2-I2V-A14B","files":[
        (_WAN,"split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors","diffusion_models",14294742832),
        (_WAN,"split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors","diffusion_models",14294742832),
        (_WAN,"split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors","loras",1226977424),
        (_WAN,"split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors","loras",1226977424),
        (_WAN,"split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors","text_encoders",6735906897),
        (_WAN,"split_files/vae/wan_2.1_vae.safetensors","vae",253815318)]},
    {"id":"music","name":"ACE-Step","job":"Composes the music","about":"ACE-Step/ACE-Step-v1-3.5B","files":[
        (_ACE,"all_in_one/ace_step_v1_3.5b.safetensors","checkpoints",7699743341)]},
    {"id":"effects","name":"MMAudio","job":"Makes the sound effects","about":"hkchengrex/MMAudio","ads":False,"files":[  # the code is MIT, the weights are not for commercial use
        (_MMA,"mmaudio_large_44k_v2_fp16.safetensors","mmaudio",2061198424),
        (_MMA,"mmaudio_vae_44k_fp16.safetensors","mmaudio",610966060),
        (_MMA,"mmaudio_synchformer_fp16.safetensors","mmaudio",474981098),
        (_MMA,"apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors","mmaudio",1973509450)]},
]

# --- lookup tables ---
FORMATS = {  # 16 GB friendly; multiples of 16 for Wan
    "Square 1:1 (640²)": (640,640),
    "YouTube 16:9 (832×480)": (832,480),
    "YouTube HD 16:9 (1280×720) — heavy": (1280,720),
    "Shorts 9:16 (480×832)": (480,832),
    "Shorts HD 9:16 (720×1280) — heavy": (720,1280),
    "Cinematic 21:9 (960×416)": (960,416),
}
MOTIONS = {  # simple Video tab camera presets -> English prompt clause
    "Static (none)":"", "Dolly In":"the camera slowly dollies in toward the subject, cinematic push-in",
    "Dolly Out":"the camera slowly pulls back, revealing the wider scene",
    "Orbit":"the camera smoothly orbits around the subject",
    "Crane Up":"the camera cranes upward in a rising reveal",
    "Bullet Time":"dramatic bullet-time rotation around the subject",
    "Slow Zoom":"slow subtle cinematic zoom in","Handheld":"handheld camera, subtle natural shake"}
MOTION_EN = {  # planner motion tag -> English camera clause (film/ad)
    "static":"","dolly in":"the camera slowly dollies in toward the subject",
    "dolly out":"the camera slowly pulls back revealing the wider scene",
    "orbit":"the camera smoothly orbits around the subject","crane up":"the camera cranes upward in a rising reveal",
    "slow zoom":"slow subtle cinematic zoom in","handheld":"handheld camera, subtle natural shake"}
LANG_NAMES = {"en":"English","tr":"Turkish","es":"Spanish","de":"German","fr":"French",
    "it":"Italian","pt":"Portuguese","ru":"Russian","ja":"Japanese","zh":"Chinese","ar":"Arabic","hi":"Hindi"}
