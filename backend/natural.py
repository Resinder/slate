"""Slate Studio — the natural voice: a small server that speaks with FireRedTTS3. Runs in ComfyUI's Python, which has torch (engines.py starts it):

    python natural.py port code models [address]        code: the folder that setup.py unpacked; models: the four folders of its weights; address: where it listens when Slate runs on another computer (SLATE_NATURAL), such as 0.0.0.0

The code is its makers' own (https://github.com/FireRedTeam/FireRedTTS3, Apache 2.0) and stays as it is; what it needs changed is set from here.
It answers like llama.cpp's server, so that pipeline.py asks every voice the same way: GET /health, and POST /tts with "input",
"speaker_ref_b64" (a wav), "speaker_ref_text" (the words in it), "lang" and "seed"; back comes a wav."""
import base64, contextlib, http.server, io, json, math, sys, threading, traceback, types, wave
from pathlib import Path
import numpy as np

LANGS = {"en":"English","tr":"Turkish","es":"Spanish","de":"German","fr":"French","it":"Italian","pt":"Portuguese","ru":"Russian","ja":"Japanese","zh":"Chinese","ar":"Arabic","hi":"Hindi"}
def heard(b):
    """A wav file as one row of numbers from -1 to 1, and its rate."""
    with wave.open(io.BytesIO(b)) as w:
        if w.getsampwidth()!=2 or not w.getnframes(): raise ValueError("The voice to copy has to be a wav of 16 bits.")
        return np.frombuffer(w.readframes(w.getnframes()),"<i2").reshape(-1,w.getnchannels())[:,0].astype(np.float32)/32768,w.getframerate()
def written(a, rate=24000):
    b=io.BytesIO()
    with wave.open(b,"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((np.clip(a,-1,1)*32767).round().astype("<i2").tobytes())
    return b.getvalue()

def server(port, voice, host="127.0.0.1"):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def answer(self, code, b, kind="text/plain; charset=utf-8"):
            self.send_response(code); self.send_header("Content-Type",kind); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self): self.answer(*((200,b"ok") if self.path=="/health" else (404,b"")))
        def do_POST(self):
            raw=self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path!="/tts": return self.answer(404,b"")
            if self.headers.get("Origin"): return self.answer(403,b"Only Slate Studio asks here.")  # a web page in the user's browser
            try:
                q=json.loads(raw); like,rate=heard(base64.b64decode(q["speaker_ref_b64"])); a={"text":q["input"].strip(),"like_text":q["speaker_ref_text"].strip(),"lang":LANGS[q["lang"]],"seed":int(q.get("seed",0))}
                if not (a["text"] and a["like_text"]): raise ValueError("It needs words to say, and the words of the recording.")
            except (ValueError,KeyError,TypeError,AttributeError,EOFError,wave.Error) as e: return self.answer(400,repr(e).encode())
            try: self.answer(200,written(voice.say(**a,like=like,rate=rate)),"audio/wav")
            except ConnectionError: pass  # Slate did not wait for it
            except Exception as e: traceback.print_exc(); self.answer(500,repr(e)[:300].encode())
    # not HTTPServer: it asks for its own name first, which takes a Mac long. Threads: it says that it is there while it speaks
    class Server(http.server.socketserver.ThreadingTCPServer): allow_reuse_address=sys.platform!="win32"; daemon_threads=True
    return Server((host,port),Handler)

def resample(a, was, now):
    """A sound (1, samples) at another rate, by a windowed sinc with torchaudio's numbers."""
    import torch, torch.nn.functional as F
    g=math.gcd(was,now); was,now=was//g,now//g
    if was==now: return a
    low=min(was,now)*.99; wide=math.ceil(6*was/low); at=torch.arange(-wide,wide+was,dtype=torch.float64)/was
    t=((at-torch.arange(now,dtype=torch.float64)[:,None]/now)*low).clamp(-6,6); k=torch.sinc(t)*torch.cos(t*math.pi/12)**2*low/was
    return F.conv1d(F.pad(a[:,None],(wide,wide+was)),k.to(a)[:,None],stride=was).transpose(1,2).flatten(1)[:,:math.ceil(now*a.shape[1]/was)]
def fbank(a, num_mel_bins, dither, sample_frequency):
    """The loudness of mel bands every 10 ms, as Kaldi counts it. a: (1, samples) from -1 to 1, at 16000 a second."""
    import torch, torch.nn.functional as F
    x=a[0].unfold(0,400,160); x=x-x.mean(1,keepdim=True); x=torch.cat((x[:,:1]*(1-.97),x[:,1:]-.97*x[:,:-1]),1)*torch.hann_window(400,periodic=False,device=a.device)**.85
    power=torch.fft.rfft(x,512).abs()**2; mel=lambda f: 1127*math.log(1+f/700); lo=mel(20); step=(mel(8000)-lo)/(num_mel_bins+1)
    m=torch.tensor([mel(i*31.25) for i in range(256)]); left=lo+torch.arange(num_mel_bins)[:,None]*step; w=F.pad(torch.minimum((m-left)/step,(left+2*step-m)/step).clamp(0),(0,1)).to(a.device)
    return (power@w.T).clamp(torch.finfo(torch.float32).eps).log()
@contextlib.contextmanager
def stand_in():
    """While the makers' files are imported: the two things that they take from torchaudio, for a ComfyUI without it (its requirements do
    not name it). Afterwards it is gone again: transformers looks for torchaudio by itself, and trips over one that is not real."""
    try: import torchaudio; there=True  # noqa: F401
    except (ImportError,OSError): there=False
    parts={} if there else {n:types.ModuleType(n) for n in ("torchaudio","torchaudio.functional","torchaudio.compliance","torchaudio.compliance.kaldi")}; sys.modules.update(parts)
    for n in list(parts)[1:]: setattr(parts[n.rpartition(".")[0]],n.rpartition(".")[2],parts[n])
    if parts: parts["torchaudio.functional"].resample=resample; parts["torchaudio.compliance.kaldi"].fbank=fbank
    try: yield
    finally: [sys.modules.pop(n) for n in parts]

class Voice:
    def __init__(self, code, models):
        sys.path.insert(0,str(code))
        import torch
        # shortcut: their code gives Qwen3Model `past_key_values`, which transformers 5.40 will not take any more; see NATURAL_CODE in setup.py
        from transformers import AutoTokenizer, PretrainedConfig, PreTrainedModel, Qwen3Config, Qwen3Model  # noqa: F401  before the stand-in is there
        with stand_in():
            from fireredtts3.llm import fireredtts3_base as base
            from fireredtts3.redae import redae
        plain=redae.Qwen3Config; redae.Qwen3Config=lambda **k: plain(**{**k,"attn_implementation":"sdpa"}); base.Qwen3_1_7B_ConfigDict["attn_implementation"]="sdpa"  # flash_attn is a package that nobody has
        # as FireRedTTS3Base.__init__ does it, but what goes to the card is made small before: its language model works in bfloat16, and the codec has three tables of words, 1.6 GB, that nothing reads
        codec=redae.RedAE.from_pretrained(models/"redae"); speech=base.FireRedTTS3BaseCore.from_pretrained(models/"fireredtts3_base"); speech.backbone_llm.to(torch.bfloat16)
        for q in (codec.encoder.qwen3,codec.encoder.downsample.qwen3,codec.decoder.qwen3): q.embed_tokens=None
        self.it=t=base.FireRedTTS3Base.__new__(base.FireRedTTS3Base); t.device=torch.device("cuda"); t.redae=codec.eval().to(t.device); t.tts_core=speech.eval().to(t.device)
        t.text_tokenizer=base.load_text_tokenizer(str(models/"text_tokenizer")); t.spk_extractor=base.CamppEmbedding(str(models/"campp/campplus_voxceleb.bin")).to(t.device); self.lock=threading.Lock()
    def say(self, text, like_text, like, rate, lang, seed):
        import torch
        with self.lock: a,_=self.it.generate(language=lang,prompt_text=like_text+" ",prompt_audio=torch.tensor(like)[None],prompt_audio_sr=rate,text=text,seed=seed)
        return a[0].float().cpu().numpy()

if __name__=="__main__":
    server(int(sys.argv[1]),Voice(*map(Path,sys.argv[2:4])),*sys.argv[4:5]).serve_forever()
