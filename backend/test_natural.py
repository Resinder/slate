"""Self-check for natural.py: the small server that speaks with FireRedTTS3, with a stand-in for the network, which needs torch and a card."""
import base64, contextlib, io, json, os, re, subprocess, sys, threading, urllib.error, urllib.request, wave
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import engines, natural
from config import LANG_NAMES

def sound(sec, rate=24000, ways=1):
    b=io.BytesIO(); w=wave.open(b,"wb"); w.setnchannels(ways); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes((np.sin(np.arange(int(sec*rate)*ways)/20)*9000).astype("<i2").tobytes()); w.close(); return b.getvalue()

class Voice:
    """Stands in for natural.Voice and keeps what it was asked."""
    def __init__(self): self.asked=[]
    def say(self, **a):
        self.asked.append(a)
        if a["text"]=="too much": raise MemoryError("no room on the card")
        return np.sin(np.arange(12000)/20).astype(np.float32)*2  # louder than a file can be

def test_server():
    v=Voice(); s=natural.server(0,v); threading.Thread(target=s.serve_forever,daemon=True).start(); url=f"http://127.0.0.1:{s.server_address[1]}"
    def post(body, path="/tts", **head):
        r=urllib.request.Request(url+path,body if isinstance(body,bytes) else json.dumps(body).encode(),{"Content-Type":"application/json",**head})
        try: return 200,urllib.request.urlopen(r,timeout=20).read()
        except urllib.error.HTTPError as e: return e.code,e.read()
    try:
        assert urllib.request.urlopen(url+"/health",timeout=20).status==200
        ref=base64.b64encode(sound(1,48000,2)).decode(); good={"input":"Merhaba.","speaker_ref_b64":ref,"speaker_ref_text":"Selam.","lang":"tr","seed":7}
        code,got=post(good); w=wave.open(io.BytesIO(got)); a=v.asked[-1]
        assert code==200 and (w.getnchannels(),w.getframerate(),w.getnframes())==(1,24000,12000)
        assert np.abs(np.frombuffer(w.readframes(12000),"<i2").astype(int)).max()==32767  # cut off, not turned over into noise
        assert (a["text"],a["like_text"],a["lang"],a["seed"],a["rate"])==("Merhaba.","Selam.","Turkish",7,48000) and a["like"].shape==(48000,)  # one ear is enough
        for bad in ({**good,"input":" "},{**good,"speaker_ref_b64":""},{**good,"speaker_ref_text":""},{**good,"lang":"xx"},{**good,"speaker_ref_b64":"AAAA"},b"{"): assert post(bad)[0]==400,bad
        n=len(v.asked); assert post(good,Origin="https://example.com")[0]==403 and post(good,"/else")[0]==404 and len(v.asked)==n  # a page in the browser does not make it speak
        with contextlib.redirect_stderr(io.StringIO()): code,said=post({**good,"input":"too much"})
        assert code==500 and b"no room on the card" in said and post(good)[0]==200  # and it goes on
    finally: s.shutdown(); s.server_close()

def test_stand_in():
    """A Python without torchaudio: the makers' files can import it, and afterwards it is gone, because transformers trips over one that is not real."""
    was={k:sys.modules.pop(k) for k in [*sys.modules] if k.split(".")[0]=="torchaudio"}; sys.modules["torchaudio"]=None  # None: importing it fails, as when it is not there
    try:
        with natural.stand_in():
            import torchaudio, torchaudio.compliance.kaldi as kaldi
            assert torchaudio.functional.resample is natural.resample and kaldi.fbank is natural.fbank
        assert not [k for k in sys.modules if k.startswith("torchaudio") and sys.modules[k]]
    finally: sys.modules.pop("torchaudio",None); sys.modules.update(was)

def test_languages():
    """It speaks every language that a film can have."""
    assert natural.LANGS==LANG_NAMES

def test_transformers():
    """The makers' code works with transformers below 5.40 (see NATURAL_CODE in setup.py). Asked is ComfyUI's Python, where there is one."""
    python=engines.comfy_python() or sys.executable
    v=subprocess.run([str(python),"-c","import importlib.util as u\nif u.find_spec('transformers'): from importlib.metadata import version; print(version('transformers'))"],capture_output=True,text=True).stdout.strip()
    assert not v or tuple(map(int,v.split(".")[:2]))<(5,40),f"transformers {v} is here: FireRedTTS3 cannot speak with it, see NATURAL_CODE in setup.py"

def test_page():
    """The page takes a model for installed when it is told nothing of it: so it is told of every one that it asks for."""
    root=Path(__file__).resolve().parents[1]; asks={k for f in root.glob("frontend/*.js") for k in re.findall(r'\bcan\("(\w+)"\)',f.read_text(encoding="utf-8"))}
    told=re.search(r'"can":\{k:M\.has\(k\) for k in \(([^)]*)',(root/"backend/web/store.py").read_text(encoding="utf-8"))[1]; assert "natural" in asks and asks<=set(re.findall(r"\w+",told)),asks

if __name__=="__main__":
    test_server(); test_stand_in(); test_languages(); test_transformers(); test_page(); print("ok: speaks, refuses, goes on after an error, stands in for torchaudio, knows Slate's languages")
