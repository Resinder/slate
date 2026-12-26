"""Slate Studio with pretend engines, to try the pages without a graphics card or a model: pictures are test cards, voices are tones, and all of it is thrown away at the end.
Your own films, models, engines and settings are left alone. Run: python -X utf8 tools/pretend.py [port, else 7898]"""
import logging, os, sys
from pathlib import Path
port=int(sys.argv[1]) if len(sys.argv)>1 else 7898
os.environ["SLATE_LLM_BASE"]="http://127.0.0.1:9/v1"  # no real writer: a film always gets the same three scenes
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import config, scratch
# before the other modules copy them. The ports are nobody's: an engine is found, and ended, by its port
home=scratch.folder(); config.MODELS=home/"models"; config.COMFY_APP=home/"none"; config.ENGINE=home/"engine"; config.DUB=home/"dub"; config.NATURAL_HOME=home/"natural"; config.SPEECH=home/"speech"/"llama-server"
config.COMFY_PORT=17890; config.COMFY,config.VOICE,config.STEADY,config.ACTED,config.NATURAL=(f"http://127.0.0.1:{p}" for p in (17890,17891,17892,17893,17894))
import test_film as t  # its engines and its own folders
import captions, dub, engines, faces, fresh, models, setup, uvicorn
from web import studio

t.fake_engines(); t.P.picture=lambda prompt,model,w,h,*a,**k: config.COMFY_IN/t.P.first_frame(prompt,model,w,h,"picture"); models.has=lambda sid: True; models.start_scan=lambda *a: None
engines.states=lambda: {id:{"name":e.name,"state":"ready","error":""} for id,e in engines.ALL.items()}; engines.ready=lambda *a: None
def no(*a, **k): raise models.Problem("This is the pretend studio: it changes nothing on your computer.")
t.P.cutout=lambda src,out: (t.P.ff("-i",src,"-vf","format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*lt(hypot(X/W-.5,Y/H-.5),.4)'",out),out)[1]; faces.ready=lambda: False  # everything has a round subject, and nobody is recognised
dub.listen=lambda *a: ("",[])  # nobody hears words here; breaths and pauses are found all the same
captions.heard_in=lambda sound,tag,lang,tell: (lang or "en",[[w,round(n*.4,2),round(n*.4+.35,2)] for n,w in enumerate(("These are the words of the pretend studio. "*200).split()) if n*.4+.35<len(sound)/16000])  # but captions have some
setup.get=setup.shortcut=fresh.get=no
logging.getLogger("asyncio").setLevel(logging.CRITICAL)  # Windows reports every connection that a browser drops
studio.SERVER=uvicorn.Server(uvicorn.Config(t.server.app,host="127.0.0.1",port=port,proxy_headers=False,timeout_graceful_shutdown=5,log_level="warning"))
print(f"The pretend studio: http://127.0.0.1:{port}",flush=True); studio.SERVER.run()
