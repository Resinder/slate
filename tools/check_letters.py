"""Do the real programs start in a folder with letters outside the Windows code page? Slate Studio gets whisper.cpp, sherpa-onnx and llama.cpp's server as on the
Models page (75 MB), with tiny models in the place of the large ones (80 MB), and each does its work once. All of it is thrown away at the end. Run: python -X utf8 tools/check_letters.py"""
import locale, sys, time, traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import config, scratch
# before the other modules copy them
home=scratch.folder()/"Şükrü 日本"; config.HERE=home/"backend"; config.DATA=home/"data"; config.ENGINE=config.DATA/"engine"; config.MODELS=home/"models"; config.OUTDIR=home/"outputs"; config.DUB=config.DATA/"dub"
config.SPEECH=config.DATA/"speech"/config.SPEECH.name; config.COMFY_APP=None; config.SETTINGS.clear(); config.VOICE="http://127.0.0.1:17891"; config.OUTDIR.mkdir(parents=True)
import dub, engines, setup
import models as M

def fetch(url, to):
    to.parent.mkdir(parents=True,exist_ok=True)
    with M.ask(url) as r: to.write_bytes(r.read())
HF="https://huggingface.co/"; GEMMA=HF+"ggml-org/tinygemma3-GGUF/resolve/main/"
setup.get("dub"); setup.get("speech"); talk=config.OUTDIR/"talk.wav"
fetch("https://raw.githubusercontent.com/ggml-org/whisper.cpp/b5907/samples/jfk.wav",talk)
fetch(HF+"ggerganov/whisper.cpp/resolve/main/ggml-tiny-q5_1.bin",config.MODELS/"dub/ggml-large-v3-turbo-q5_0.bin"); dub.DTW="tiny"
for url,to in zip((GEMMA+"tinygemma3-Q8_0.gguf",GEMMA+"mmproj-tinygemma3.gguf"),engines.ALL["voice"].files): fetch(url,to)
while any(d["status"] in ("waiting","running") for d in M.downloads()["items"]): time.sleep(.5)
assert all(d["status"]=="done" for d in M.downloads()["items"]),M.downloads()

def whisper():
    lang,heard=dub.listen(talk,"en",lambda k:None,"Iıı, eee, şey."); said=" ".join(w for w,_,_ in heard); assert "country" in said,said; return said
def sherpa(): turns=dub.speakers(talk,1,lambda k:None); assert turns; return turns
def llama():
    engines.watching.set()
    try: engines.ready("voice"); return "it answers"
    finally: engines.ALL["voice"].stop()
print("code page:",locale.getencoding(),"- folder:",home); bad=0
for name,works in (("whisper-cli",whisper),("sherpa-onnx",sherpa),("llama-server",llama)):
    try: print("WORKS",name,works(),flush=True)
    except Exception: bad=1; print("FAILS",name,traceback.format_exc(),flush=True)
sys.exit(bad)
