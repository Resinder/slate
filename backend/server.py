"""Slate Studio — the program: the app with its pages, who may ask it, and the start.
The endpoints are in web/, one module per kind of work; the public API in api.py and mcp.py; config in config.py."""
import errno, http.client, json, mimetypes, os, signal, socket, subprocess, sys, threading, time, urllib.request, webbrowser
if os.name=="nt": import msvcrt
else: import fcntl
AGAIN=75  # the exit code that asks for a new start
def serve(args):
    """Run the program with these arguments, and again each time it asks for that. Here and not in the start scripts: an old one runs on after an update."""
    stop=lambda s,_: s==signal.SIGTERM and p.terminate()  # Ctrl+C reaches the program itself, which then ends in its own time
    for s in (signal.SIGINT,signal.SIGTERM): signal.signal(s,stop)
    while True:
        p=subprocess.Popen([sys.executable,*args,"--served"]); code=p.wait()
        if code!=AGAIN: return code
        args=[a for a in args if a!="--open"]
# before anything big is loaded: this process stays as long as Slate runs
if __name__=="__main__" and "--served" not in sys.argv: sys.exit(serve(sys.orig_argv[1:]))
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")  # numpy reserves about 25 MB for each thread, 800 MB on a big processor; ComfyUI gets this too
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I/embedded python: script dir not on sys.path
import api, engines, mcp, phones, place, report, setup, trash, words
import models as M
import psutil
from config import DATA, FRONTEND, INDEX_HTML
from web import dubs, files, films, flows, jobs, kept, logos, objects, packages, posters, quick, serials, stages, store, studio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI(default_response_class=api.Answer)
mimetypes.add_type("model/gltf-binary",".glb")

# what can be done while the disk with the films is not connected: everything else could write films
ALWAYS={"setup","models","finds","accounts","engines","update","cancel","quit","help","pair"}
@app.middleware("http")
async def films_are_there(request, call_next):
    path=request.scope["path"]; say="The disk with your films is not connected. Connect it, or choose another folder under Setup."
    if place.lost and request.method not in ("GET","HEAD") and path.split("/")[1] not in ALWAYS:
        return api.problem(409,say) if path.startswith(api.ROOT+"/") else JSONResponse({"error":say},status_code=409)
    return await call_next(request)

@app.middleware("http")
async def same_origin_only(request, call_next):
    # any web page can POST a form to 127.0.0.1; only our own page may start renders or updates
    origin=request.headers.get("origin")
    if request.method!="GET" and origin and origin.split("://",1)[-1]!=request.headers.get("host"):
        return api.problem(403,"cross-site request refused") if request.scope["path"].startswith(api.ROOT+"/") else JSONResponse({"error":"cross-site request refused"},status_code=403)
    r=await call_next(request)
    if request.url.path.startswith("/static/"): r.headers["Cache-Control"]="no-cache"  # an update must reach the browser
    return r
app.add_middleware(api.Gate)  # the last one added is the first that sees a request
app.mount("/static", StaticFiles(directory=FRONTEND))

@app.get("/", response_class=HTMLResponse)
def index(request:Request): return words.page(INDEX_HTML,request)

for m in (jobs,quick,logos,objects,flows,posters,files,dubs,films,packages,kept,serials,stages,store,studio,api,mcp): app.include_router(m.router)
for e in (StarletteHTTPException,RequestValidationError,Exception): app.add_exception_handler(e,api.failed)

PORT=setup.PORT; HOME=f"http://127.0.0.1:{PORT}"
def running():
    """Is it Slate that answers at the address?"""
    try:
        with urllib.request.urlopen(HOME+"/health",timeout=10) as r: return "runs" in json.loads(r.read())
    except (OSError,ValueError,TypeError,http.client.HTTPException): return False
def holder():
    """The name of the program that has the port, or ""."""
    try: return next((psutil.Process(c.pid).name() for c in psutil.net_connections("tcp") if c.pid and c.status==psutil.CONN_LISTEN and c.laddr.port==PORT),"")
    except psutil.Error: return ""
def alone(every=5):
    """Two Slates on two ports would write over each other's films: the second one waits. The system frees the file when its Slate ends, however that happens. None: Slate runs already, at this address."""
    f=(DATA/"slate.lock").open("a"); said=False
    while True:
        try:
            if os.name=="nt": f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            return f
        except (BlockingIOError,PermissionError):
            if running(): f.close(); return None
            if not said: said=True; report.say("Slate Studio still runs at another address. Shut it down there, or close its window: this one then goes on by itself.")
        except OSError: return f  # a disk that knows no locks
        time.sleep(every)
def both():
    """How to run Slate beside the program that has its port. Not 7861: Gradio programs take the next free one from 7860 on."""
    other=7980 if PORT!=7980 else 7981
    return "To use both, give Slate Studio another port: "+(f"press Windows+R, enter setx SLATE_PORT {other}, close this window and start Slate Studio again." if os.name=="nt" else f"end it here and start it with SLATE_PORT={other} ./start-slate.sh")
def claim(host, every=5):
    """Take the address before any engine starts, and wait while another program has it. None: Slate runs already."""
    said=False
    while True:
        s=socket.socket()
        if os.name!="nt": s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)  # on Windows it would let two programs share it
        try: s.bind((host,PORT)); s.listen(); return s
        except OSError as e:
            s.close()
            if e.errno not in (errno.EADDRINUSE,errno.EACCES,getattr(errno,"WSAEADDRINUSE",0),getattr(errno,"WSAEACCES",0)): raise
            if running(): return None
            if not said:
                who=holder(); said=True; kept=os.name=="nt" and not who and getattr(e,"winerror",0)==10013
                report.say(f"Windows keeps port {PORT} for itself, often for WSL, Hyper-V or Docker. Restart the computer, then start Slate Studio again. {both()}" if kept else
                    f"{who or 'Another program'} already uses the address {HOME}, which Slate Studio needs. Close it: Slate Studio then goes on by itself. {both()}")
        time.sleep(every)

if __name__=="__main__":
    import uvicorn; report.keep(); lock=alone(); door=lock and claim(setup.listens())  # lock: held as long as this runs
    if not door: report.say("Slate Studio runs already: this one ends."); "--open" in sys.argv and webbrowser.open(HOME); sys.exit(0)
    engines.start(); M.resume()
    if setup.HOST: phones.announce()
    if "--open" in sys.argv: threading.Timer(2,webbrowser.open,(HOME,)).start()
    # proxy_headers: uvicorn would believe a local program that says for whom it asks
    studio.SERVER=uvicorn.Server(uvicorn.Config(app,host=setup.listens(),port=PORT,proxy_headers=False,timeout_graceful_shutdown=5,use_colors=False))
    def sweeping():
        setup.writer()  # which model writes, also when no page is open
        while True: api.sweep(); trash.empty(trash.KEEP); time.sleep(3600)
    threading.Thread(target=sweeping,daemon=True).start()
    try: studio.SERVER.run(sockets=[door])
    finally: engines.end(); place.finish()
    if studio.restart.on: sys.exit(AGAIN)
