"""Slate Studio — the program: the app with its pages, who may ask it, and the start.
The endpoints are in web/, one module per kind of work; the public API in api.py and mcp.py; config in config.py."""
import mimetypes, os, signal, subprocess, sys, threading, time, webbrowser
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
import api, engines, mcp, place, report, setup, trash
import models as M
from config import FRONTEND, INDEX_HTML
from web import dubs, files, films, flows, jobs, kept, logos, objects, packages, posters, quick, stages, store, studio
from fastapi import FastAPI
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
def index(): return INDEX_HTML.read_text(encoding="utf-8")

for m in (jobs,quick,logos,objects,flows,posters,files,dubs,films,packages,kept,stages,store,studio,api,mcp): app.include_router(m.router)
for e in (StarletteHTTPException,RequestValidationError,Exception): app.add_exception_handler(e,api.failed)

if __name__=="__main__":
    import uvicorn; report.keep(); engines.start(); M.resume()
    if "--open" in sys.argv: threading.Timer(2,webbrowser.open,("http://127.0.0.1:7860",)).start()
    # proxy_headers: uvicorn would believe a local program that says for whom it asks
    studio.SERVER=uvicorn.Server(uvicorn.Config(app,host=setup.listens(),port=7860,proxy_headers=False,timeout_graceful_shutdown=5,use_colors=False))
    def sweeping():
        setup.writer()  # which model writes, also when no page is open
        while True: api.sweep(); trash.empty(trash.KEEP); time.sleep(3600)
    threading.Thread(target=sweeping,daemon=True).start()
    try: studio.SERVER.run()
    finally: engines.end(); place.finish()
    if studio.restart.on: sys.exit(AGAIN)
