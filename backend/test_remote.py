"""Self-check for remote.py: engines on another computer, played by a small server that has folders of its own. No engine is needed."""
import json, os, re, shutil, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import scratch
TMP=scratch.folder(); THERE=TMP/"there"; (THERE/"input").mkdir(parents=True); (THERE/"output/sub").mkdir(parents=True); (TMP/"home").mkdir()
HAS={"diffusion_models":["z_image_turbo_bf16.safetensors","sub\\flux-2-klein-4b-fp8.safetensors","of_the_user.safetensors"],"text_encoders":["qwen_3_4b.safetensors"],"vae":["ae.safetensors"],"loras":["mine.safetensors"]}
DOWN=threading.Event(); SENT=[]; TOLD={}; BREAK=[]; HEARD=[]
class Other(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def say(self, b, code=200, more=0):
        b=b if isinstance(b,bytes) else json.dumps(b).encode(); self.send_response(code); self.send_header("Content-Length",str(len(b)+more)); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        at=urllib.parse.urlsplit(self.path); q=dict(urllib.parse.parse_qsl(at.query)); part=at.path.strip("/").split("/")
        if DOWN.is_set(): return self.say({},503)
        if part==["models"]: return self.say([*HAS])
        if part[0]=="models": return self.say(HAS[part[1]])
        if part[0]=="history": return self.say({part[1]:{"status":{"completed":True},"outputs":{"o":{"images":[TOLD]}}}})
        if part==["view"]: b=(THERE/q["type"]/q.get("subfolder","")/q["filename"]).read_bytes(); return self.say(b[:9],200,len(b)-9) if BREAK and BREAK.pop() else self.say(b)
        self.say({"devices":[{"name":"cuda:0 Far card : native","vram_total":16*2**30,"torch_vram_total":0}],"system":{"ram_total":2**35}})
    def do_POST(self):
        raw=self.rfile.read(int(self.headers["Content-Length"]))
        if self.path=="/upload/image":
            name=re.search(rb'name="image"; filename="([^"]+)"',raw)[1].decode(); mark=raw.split(b"\r\n")[0]; data=raw.split(b"octet-stream\r\n\r\n",1)[1].removesuffix(b"\r\n"+mark+b"--\r\n")
            if len(data)>5000: return self.say(b"too large",413)
            (THERE/"input"/name).write_bytes(data); SENT.append(name); return self.say({"name":name,"subfolder":"","type":"input"})
        if self.path=="/v1/audio/transcriptions": return self.say(HEARD[-1])
        if self.path=="/prompt":  # it reads its input, and saves that as its result
            g=json.loads(raw)["prompt"]; f=THERE/"input"/g["i"]["inputs"]["image"]; assert f.is_file(),"it did not get the file"
            shutil.copy(f,THERE/"output"/TOLD["subfolder"]/TOLD["filename"]); return self.say({"prompt_id":"p1"})
        self.say({})
far=ThreadingHTTPServer(("127.0.0.1",0),Other); far.daemon_threads=True; threading.Thread(target=far.serve_forever,daemon=True).start(); AT=f"127.0.0.1:{far.server_port}"
for k in [k for k in os.environ if k.startswith("SLATE_")]: del os.environ[k]
os.environ|={"SLATE_HOME":str(TMP/"home"),"SLATE_COMFY":AT+"/","SLATE_VOICE":f"http://{AT}","SLATE_WHISPER":f"http://{AT}/v1/"}
import animate, config, draw, dub, engines, enhance, models as M, remote, setup
import pipeline as P

def refused(kind, fn, *a):
    try: fn(*a)
    except kind as e: return str(e)
    raise AssertionError("not refused")

def test_places():
    """All that Slate keeps is in SLATE_HOME, and the addresses are read as people write them."""
    home=TMP/"home"; assert config.DATA==home/"data" and config.OUTDIR==home/"outputs" and config.MODELS==home/"data/models" and setup.HOME==home,config.OUTDIR
    assert config.COMFY==f"http://{AT}"==config.VOICE and config.WHISPER==f"http://{AT}/v1" and config.STEADY=="http://127.0.0.1:17862" and set(config.AFAR)=={"comfy","voice"}

def test_models():
    """What the other ComfyUI has counts as here; what Slate itself works with has to be here."""
    assert M.has("picture") and not M.has("references") and not M.has("video") and M.has("speech") and not M.has("steady") and not M.has("faces")
    assert draw.usable()==["z_image_turbo_bf16"] and draw.best(draw.usable())==["z_image_turbo_bf16"] and draw.all_loras()=={} and animate.usable()==[]  # one of the user cannot be looked into, one in a folder has a name that depends on the system
    assert setup.needs()==["video"]; s=setup.status(); assert s["comfyui"]==config.COMFY and not s["cannot"] and s["afar"]==["comfy","voice"]
    sets={x["id"]:x for x in M.installed()["sets"]}; assert not sets["picture"]["missing"] and not sets["speech"]["missing"] and sets["speech"]["program"]
    assert "other computer" in sets["video"]["why"] and not sets["video"]["first"] and not sets["faces"]["why"] and M.installed()["hardware"]["free"]>0  # the folder for models is not there yet
    no=refused(M.Problem,M.add,"Wan","https://huggingface.co/x",1,"","diffusion_models",None,"wan.safetensors"); assert "wan.safetensors" in no and "models/diffusion_models" in no and not M.DOWNLOADS
    assert not remote.refusal("a.onnx","faces") and "already here" in refused(M.Problem,setup.get,"comfyui")
    # it goes away: what it said still counts. One that never answered is not told to be empty
    DOWN.set(); remote.asked["at"]=None; assert M.has("picture"); remote.asked.update(at=None,of=""); assert not M.has("picture") and setup.needs()==[]
    DOWN.clear(); remote.asked["at"]=None; assert M.has("picture")
    os.environ["SLATE_MODELS"]="x"; assert not remote.listed() and not M.has("picture") and not remote.refusal("a","loras"); del os.environ["SLATE_MODELS"]  # its folder is reachable: then the files say it

def test_run():
    """A graph gets its files, only those it names, and its result comes back."""
    engines.tidy(); (config.COMFY_IN/"film_other_0a1b2c.png").write_bytes(b"x"); src=TMP/"é.png"; src.write_bytes(bytes(range(256))+b"\r\n--"); name=P.to_input(src,"ref")
    TOLD.update(filename="slate_still_00001_.png",subfolder="sub",type="output"); g={"i":P.N("LoadImage",image=name),"p":P.N("CLIPTextEncode",text="a cat. "*900,clip=["c",0])}
    f=P.comfy_run(g); assert f==config.COMFY_OUT/"sub/slate_still_00001_.png" and f.read_bytes()==src.read_bytes() and SENT==[name],(f,SENT)
    f.unlink(); BREAK.append(1); assert P.comfy_run(g).read_bytes()==src.read_bytes() and not [x for x in f.parent.iterdir() if x!=f]  # it broke off: once more, and nothing half stays
    TOLD.update(filename="../../up.png",subfolder=""); assert "outside" in refused(RuntimeError,remote.fetch,TOLD)
    TOLD.update(filename="a.png"); (config.COMFY_IN/name).write_bytes(b"x"*6000); assert "--max-upload-size" in refused(RuntimeError,P.comfy_run,g)

def test_engines():
    """Slate does not start or stop them, and says where one is missing."""
    e=engines.ALL["comfy"]; assert e.url==config.COMFY+"/system_stats" and engines.ALL["voice"].url==config.VOICE+"/health" and not isinstance(engines.ALL["steady"],engines.Away)
    e.look(); assert e.state=="ready"; e.stop(); e.wake(); assert e.state=="ready" and not e.alive(); P.release("voice")
    DOWN.set(); e.look(); assert e.state=="ready"; e.seen-=31; e.look(); assert e.state=="failed" and AT in e.error
    DOWN.clear(); e.look(); assert e.state=="ready" and not e.error

def test_listen():
    """The words of a server like OpenAI's: whole ones, or parts of them as whisper.cpp's server gives them."""
    wav=TMP/"a.wav"; P.ff("-f","lavfi","-i","sine=d=1",wav); assert dub.hears()
    HEARD.append({"language":"turkish","words":[{"word":"Günaydın","start":0,"end":.5},{"word":"dünya.","start":.5,"end":1}]}); lang,w=dub.listen(wav,"",print); assert lang=="tr" and [x[0] for x in w]==["Günaydın","dünya."] and w[1][2]==1,w
    HEARD.append({"language":"en","segments":[{"words":[{"word":" Hel","start":0,"end":.2},{"word":"lo","start":.2,"end":.5}]},{"words":[{"word":" you","start":.5,"end":.8},{"word":".","start":.8,"end":.9}]}]}); assert [x[0] for x in dub.listen(wav,"en",print)[1]]==["Hello","you."]
    HEARD.append({"language":"en","text":"Hello"}); assert "when the words" in refused(RuntimeError,dub.listen,wav,"en",print)
    HEARD.append({"language":"en","text":"","words":[]}); assert dub.listen(wav,"en",print)==("en",[])  # nobody speaks

if __name__=="__main__":
    test_places(); test_models(); test_run(); test_engines(); test_listen(); print("ok: places, models of the other computer, files there and back, engines left alone, listening")
