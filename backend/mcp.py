"""Slate Studio — for Claude, Cursor and other assistants: the public API as tools of the Model Context Protocol, at /api/v1/mcp (docs/api.md).
One POST is one message and nothing is kept between two of them. The version of 2026-07-28 says in every request who asks for what;
the versions before it begin with "initialize". Every tool is a function of api.py, and api.Gate decides who gets in here too."""
import base64, inspect, json, re, traceback
from typing import get_args
import cv2, numpy as np
import api as A
from config import *
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

router=APIRouter(); NOW="2026-07-28"; BEFORE=("2025-11-25","2025-06-18"); META="io.modelcontextprotocol/"
ME={"name":"slate-studio","title":"Slate Studio","version":"1"}; CAN={"tools":{}}
WAIT=45  # seconds; assistants give up on an answer after a minute

# ================= TOOLS =================
class Tool(BaseModel): model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
class GetJob(Tool):
    """How far a job is, and the addresses of its files when it is done, with a small view of a picture. It answers when the job ends or the wait is over: call it again while the status is queued or running."""
    id:str; wait:float=Field(WAIT,ge=0,le=WAIT,description="Seconds to wait for the end of the job.")
class ListJobs(Tool):
    """Jobs and finished work, the newest first, also what was made on the pages of Slate Studio."""
    limit:int=Field(10,ge=1,le=50)
class StopJob(Tool):
    """Stop a job. What is finished of a film stays."""
    id:str
class GetOptions(Tool):
    """Every value that a job may have (looks, camera, sizes, voices, languages, brands, workflows, the defaults of a film), and which models are missing."""
class GetWorkflow(Tool):
    """One of the user's own ComfyUI workflows with its fields: what can be given, and what it does without it."""
    id:str

def glance(files):
    """The first picture of a job, small, so that the assistant sees what it made."""
    name=next((f["name"] for f in files if f["type"]=="image" and not f["name"].endswith(".svg")),None)
    if not name: return []
    r=A.files_get(name); img=cv2.imdecode(np.frombuffer(Path(r.path).read_bytes() if isinstance(r,FileResponse) else r.body,np.uint8),cv2.IMREAD_UNCHANGED)
    if img is None or img.dtype!=np.uint8: return []
    if img.ndim==3 and img.shape[2]==4: a=img[...,3:]/255; img=(img[...,:3]*a+200*(1-a)).astype(np.uint8)  # a clear ground becomes light grey
    k=min(1,640/max(img.shape[:2])); img=cv2.resize(img,None,fx=k,fy=k,interpolation=cv2.INTER_AREA)
    return [{"type":"image","mimeType":"image/jpeg","data":base64.b64encode(cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,80])[1]).decode()}]
async def get_job(request, q):
    j=await A.jobs_get(request,q.id,q.wait); return j,await run_in_threadpool(glance,j["files"])
def get_options(request, q): return {k:v for k,v in A.options().items() if k not in ("poses","actions","gazes","most_on_stage","text_sizes")}  # those are for the pages

MAKE={"make_clip":A.Clip,"make_logo":A.Logo,"make_poster":A.Poster,"make_object":A.Solid,"make_turntable":A.Turntable,"make_film":A.Film,"make_versions":A.Versions,"make_translation":A.Translation,"make_dub":A.Dub,"make_tidy":A.Tidy,"run_workflow":A.Workflow}
TOOLS={**{k:(m,A.jobs_add) for k,m in MAKE.items()},"get_job":(GetJob,get_job),"list_jobs":(ListJobs,lambda r,q: A.jobs_all(r,q.limit)),"stop_job":(StopJob,lambda r,q: A.jobs_stop(r,q.id)),
       "get_options":(GetOptions,get_options),"get_workflow":(GetWorkflow,lambda r,q: A.workflow(q.id))}

def called(text): return re.sub(r"(/api/v1)?/options","get_options",text).replace("GET /workflows/{id}","get_workflow")  # what the API calls by its address has a name here
def kind_of(model):
    k=get_args(model.model_fields["kind"].annotation) if "kind" in model.model_fields else (); return k[0] if len(k)==1 else None
def described(name):
    model=TOOLS[name][0]; s=model.model_json_schema(); about=s.pop("description"); s.pop("title"); own=s["properties"]=s.get("properties",{}); gone=("callback","kind") if kind_of(model) else ("callback",)
    for k in gone: own.pop(k,None)
    for p in own.values(): p.pop("title",None)
    s["required"]=[k for k in s.get("required",[]) if k not in gone]; look=name.startswith(("get_","list_"))
    return {"name":name,"description":about,"inputSchema":s,"annotations":{"readOnlyHint":look,"openWorldHint":False,**({} if look else {"destructiveHint":name=="stop_job"})}}
LIST=json.loads(called(json.dumps([described(k) for k in TOOLS],ensure_ascii=False)))

def how(request):
    at=A.base_of(request)
    return f"""Slate Studio makes films, videos, pictures, music, speech, logos, posters, 3D models and dubbed videos on the user's own computer.
A make_ tool and run_workflow answer at once with the id of a job. Then call get_job until its status is done, failed or cancelled. There is one graphics card, so jobs run one after the other: a picture takes seconds, a film can take an hour. For a long job tell the user the id and go on; do not order it a second time.
Call get_options before you give a value that must be one of a list. A field that you leave out has a sensible value.
Where a tool wants the id of a file, give the id of a finished job, or upload a file: curl -F "file=@photo.jpg" {at}{A.ROOT}/files answers with its id. From another computer that needs the same Authorization header as this connection.
A finished film goes on with make_versions (TikTok, YouTube, a video editor) and make_translation (another language); make_film can make versions at once with platforms.
make_dub is for videos and recordings that Slate Studio did not make. Ask the user whether they may use the voices of the people in it, and set sure only when they say so.
make_tidy takes the breaths, long pauses and filler words out of a video of somebody speaking.
In a browser on that computer the user can change everything afterwards: a film at {at}/#/film/<id>, the rest under Your work."""

async def use(request, name, given):
    """Run a tool. What the assistant can put right itself is an answer with isError, not an error of the protocol."""
    model,run=TOOLS[name]; kind=kind_of(model); more=[]
    try:
        q=model(**({"kind":kind} if kind else {})|given)
        out=await run(request,q) if inspect.iscoroutinefunction(run) else await run_in_threadpool(run,request,q)
        if isinstance(out,tuple): out,more=out
        return {"content":[{"type":"text","text":json.dumps(out,ensure_ascii=False)},*more]}
    except ValidationError as e: said="; ".join(f"{'.'.join(map(str,x['loc']))}: {x['msg']}" for x in e.errors())
    except HTTPException as e: said=str(e.detail)
    except Exception: traceback.print_exc(); said="Something went wrong in Slate Studio. Its window says what."
    return {"content":[{"type":"text","text":called(said)}],"isError":True}

# ================= PROTOCOL =================
class Wrong(Exception):
    def __init__(self, status, code, message, **data): self.status=status; self.error={"code":code,"message":message,**({"data":data} if data else {})}

def modern(headers, method, params):
    """Does the request follow the newest version? Then its headers have to say the same as its body."""
    v=(params.get("_meta") or {}).get(META+"protocolVersion"); said=headers.get("mcp-protocol-version")
    if v is None and said!=NOW:
        if said and said not in BEFORE: raise Wrong(400,-32022,"Unsupported protocol version",supported=[NOW],requested=said)
        return False
    name=headers.get("mcp-name")
    if m:=re.fullmatch(r"=\?base64\?(.*)\?=",name or ""):
        try: name=base64.b64decode(m[1],validate=True).decode()
        except ValueError: name=None
    for head,is_,should in (("MCP-Protocol-Version",said,v),("Mcp-Method",headers.get("mcp-method"),method),*([("Mcp-Name",name,params.get("name"))] if method=="tools/call" else [])):
        if is_ is None or is_!=should: raise Wrong(400,-32020,f"Header mismatch: {head} does not say what the body says")
    if v!=NOW: raise Wrong(400,-32022,"Unsupported protocol version",supported=[NOW],requested=v)
    return True

async def answer(request, m):
    method=m["method"]; params=m.get("params") or {}
    if not isinstance(params,dict) or not isinstance(params.get("_meta") or {},dict): raise Wrong(400,-32602,"params must be an object")
    new=modern(request.headers,method,params); keep={"ttlMs":300000,"cacheScope":"public"} if new else {}
    if method=="tools/list": out={"tools":LIST,**keep}
    elif method=="tools/call":
        name=params.get("name"); given=params.get("arguments") or {}
        if not isinstance(name,str) or name not in TOOLS: raise Wrong(200,-32602,f"Unknown tool: {name}")
        if not isinstance(given,dict): raise Wrong(200,-32602,"arguments must be an object")
        out=await use(request,name,given)
    elif new and method=="server/discover": out={"supportedVersions":[NOW],"capabilities":CAN,"_meta":{META+"serverInfo":ME},"instructions":how(request),**keep}
    elif not new and method=="initialize": v=params.get("protocolVersion"); out={"protocolVersion":v if v in BEFORE else BEFORE[0],"capabilities":CAN,"serverInfo":ME,"instructions":how(request)}
    elif not new and method=="ping": out={}
    else: raise Wrong(404 if new else 200,-32601,f"Method not found: {method}")
    return {"resultType":"complete",**out} if new else out

@router.post(A.ROOT+"/mcp",include_in_schema=False)
async def mcp(request:Request):
    id=None
    try:
        try: m=await request.json()
        except Exception: raise Wrong(400,-32700,"Parse error")  # also a body that is too large: Gate has the last word on that
        if not isinstance(m,dict) or m.get("jsonrpc")!="2.0" or not isinstance(m.get("method",""),str): raise Wrong(400,-32600,"Invalid Request")
        if "method" not in m or "id" not in m: return Response(status_code=202)  # an answer or a notification: there is nothing to say to it
        if isinstance(m["id"],bool) or not isinstance(m["id"],(str,int)): raise Wrong(400,-32600,"Invalid Request")
        id=m["id"]; return A.Answer({"jsonrpc":"2.0","id":id,"result":await answer(request,m)})
    except Wrong as e: return A.Answer({"jsonrpc":"2.0","id":id,"error":e.error},status_code=e.status)
