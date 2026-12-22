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
