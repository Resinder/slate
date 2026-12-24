"""Slate Studio — the program: the app with its pages, who may ask it, and the start.
The endpoints are in web/, one module per kind of work; the public API in api.py and mcp.py; config in config.py."""
import mimetypes, os, subprocess, sys, threading, time, webbrowser
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I/embedded python: script dir not on sys.path
import api, engines, mcp, place, report, trash
import models as M
from config import FRONTEND, INDEX_HTML, SETTINGS
from web import dubs, files, films, flows, jobs, kept, logos, objects, packages, posters, quick, stages, store, studio
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI()
mimetypes.add_type("model/gltf-binary",".glb")

# what can be done while the disk with the films is not connected: everything else could write films
ALWAYS={"setup","models","finds","accounts","engines","update","cancel","quit","help"}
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
    studio.SERVER=uvicorn.Server(uvicorn.Config(app,host="0.0.0.0" if SETTINGS.get("api_open") else "127.0.0.1",port=7860,proxy_headers=False,timeout_graceful_shutdown=5,use_colors=False))
    def sweeping():
        while True: api.sweep(); trash.empty(trash.KEEP); time.sleep(3600)
    threading.Thread(target=sweeping,daemon=True).start()
    try: studio.SERVER.run()
    finally: engines.end(); place.finish()
    # shortcut: this process waits for the new one and keeps its memory (about 100 MB); it only happens during the setup
    if studio.restart.on: sys.exit(subprocess.call([sys.executable,*(a for a in sys.orig_argv[1:] if a!="--open")]))
