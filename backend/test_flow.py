"""Self-check for workflows from ComfyUI: reading the file, the form, filling it in, and a run through the HTTP API with the fake engines of test_film.py. Run: python test_flow.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch
config.DATA=scratch.folder()/"data"
from test_film import *
import re, struct, urllib.error, zlib
import cv2, numpy as np, engines, flow, solid
from web import jobs

COMBO=lambda *o,**more: ["COMBO",{"options":list(o),**more}]
NODES={  # as ComfyUI describes them
  "Loader":{"input":{"required":{"ckpt_name":[["real.safetensors","toon.safetensors"],{}]}}},
  "Encode":{"input":{"required":{"text":["STRING",{"multiline":True,"tooltip":"What to draw"}],"clip":["CLIP"]}},"display_name":"CLIP Text Encode (Prompt)"},
  "Sampler":{"input":{"required":{"model":["MODEL"],"positive":["CONDITIONING"],"negative":["CONDITIONING"],"latent":["LATENT"],"seed":["INT",{"min":0,"max":2**64-1}],"steps":["INT",{"min":1,"max":100}],"cfg":["FLOAT",{"min":0,"max":30,"step":.1}],"tiled":["BOOLEAN",{}],"plan":["PLAN"]}}},
  "Empty":{"input":{"required":{"width":["INT",{"min":16,"max":4096,"step":8}],"height":["INT",{"min":16,"max":4096,"step":8}]}}},
  "PrimitiveInt":{"input":{"required":{"value":["INT",{"min":-2**63,"max":2**63-1}]}},"display_name":"Int"},
  "LoadImage":{"input":{"required":{"image":[["example.png"],{"image_upload":True}]}}},
  "Paid":{"input":{"required":{}},"api_node":True,"display_name":"Cloud Video"},
  "SaveImage":{"input":{"required":{"images":["IMAGE"],"filename_prefix":["STRING",{}]}},"output_node":True},
  "SaveVideo":{"input":{"required":{"video":["VIDEO"],"filename_prefix":["STRING",{}],"format":["COMFY_DYNAMICCOMBO_V3",{"options":[{"key":"mp4","inputs":{"required":{"quality":["INT",{"min":0,"max":63}],"codec":["COMFY_DYNAMICCOMBO_V3",{"options":[{"key":"h264","inputs":{"optional":{"speed":COMBO("slow","fast")}}}]}]}}},{"key":"gif","inputs":{}}]}]}},"output_node":True},
  "SaveText":{"input":{"required":{"text":["STRING",{}],"filename_prefix":["STRING",{}]}},"output_node":True},
  "PreviewImage":{"input":{"required":{"images":["IMAGE"]}},"output_node":True},
}
def node(kind, title="", **inputs): return {"class_type":kind,"inputs":inputs,"_meta":{"title":title},"is_changed":1}
def drawing(**more): return {
  "1":node("Loader",ckpt_name="gone.safetensors"),"2":node("Encode","CLIP Text Encode (Prompt)",text="a fox",clip=["1",1]),"3":node("Encode",text="blurry",clip=["1",1]),
  "4":node("Sampler",model=["1",0],positive=["2",0],negative=["3",0],latent=["5",0],seed=7,steps=20,cfg=7.5,tiled=False,plan="x",odd=1),"5":node("Empty",width=["12:6",0],height=512),
  "12:6":node("PrimitiveInt","Wide",value=768),"7":node("LoadImage","Your cat",image="example.png"),"9":node("SaveImage",images=["4",0],filename_prefix="mine/x"),**more}
raw=lambda d: json.dumps(d).encode()
def wrong(fn, *args):
    try: fn(*args)
    except ValueError as e: return str(e)
    raise AssertionError(args)
def chunk(kind, data): return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))

def test_read():
    g=flow.read(raw(drawing())); assert len(g)==8 and set(g["1"])=={"class_type","inputs","_meta"} and flow.read(raw({"prompt":drawing()}))==g and flow.read(b"\xef\xbb\xbf"+raw(drawing()))==g
    p=cv2.imencode(".png",np.zeros((9,9,3),np.uint8))[1].tobytes(); assert "no workflow in this picture" in wrong(flow.read,p)
    assert flow.read(p[:33]+chunk(b"tEXt",b"workflow\0{}")+chunk(b"tEXt",b"prompt\0"+raw(drawing()))+p[33:])==g
    said=wrong(flow.read,raw({"nodes":[],"links":[]})); assert "Export Workflow (API)" in said and "editor" in said
    for bad in (b"",b"\x89PNG",p[:40],b"{",b"[]",b"{}",b"["*100000,raw({"a":1}),raw({"1":{"class_type":"X"}}),raw({"a.b":node("Loader")}),raw({"1":{"class_type":3,"inputs":{}}})): wrong(flow.read,bad)
    assert "up to" in wrong(flow.read,raw({str(i):node("Loader") for i in range(flow.MOST+1)})) and "too large" in wrong(flow.read,b" "*(flow.BIG+1))

def test_form():
    g=flow.read(raw(drawing())); said=flow.specs(g); form=flow.fields(g,said); by={f["key"]:f for f in form}
    assert [f["key"] for f in form if f["main"]]==["1.ckpt_name","2.text","7.image","3.text","5.height","12:6.value"],[f["key"] for f in form]
    assert by["1.ckpt_name"]["missing"] and by["1.ckpt_name"]["label"]=="Model" and by["2.text"]["label"]=="Description" and by["2.text"]["about"]=="What to draw" and by["3.text"]["label"]=="What it should avoid"
    assert by["7.image"]["kind"]=="picture" and by["7.image"]["label"]=="Your cat" and by["7.image"]["value"] is None and by["12:6.value"]["label"]=="Wide" and "min" not in by["12:6.value"]
    assert by["4.seed"]["kind"]=="seed" and by["4.tiled"]["kind"]=="switch" and by["4.cfg"]["step"]==.1 and not {"4.plan","4.odd","4.model","5.width","9.filename_prefix"}&set(by)
    # two of a kind get the name of their node; a number that feeds a seed is one
    two=flow.read(raw(drawing(**{"8":node("Encode","The sky",text="blue",clip=["1",1]),"10":node("PrimitiveInt",value=3),"11":node("Sampler",seed=["10",0],positive=["8",0],negative=["8",0])}))); by={f["key"]:f for f in flow.fields(two,flow.specs(two))}
    assert by["8.text"]["label"]=="The sky" and by["10.value"]["kind"]=="seed"
    # settings that belong to a choice
    v={"1":node("SaveVideo",video=["2",0],filename_prefix="",format="mp4",**{"format.quality":20,"format.codec":"h264","format.codec.speed":"slow","format.none":1}),"2":node("Loader")}; g2=flow.read(raw(v)); s2=flow.specs(g2)
    assert {f["key"]:f["kind"] for f in flow.fields(g2,s2)}=={"1.format.quality":"number","1.format.codec.speed":"choice"} and flow.makes(g2,s2)==["video"]
    # filled in: clamped, checked, a new name for the files every time, a new seed unless one is given
    ok={"1.ckpt_name":"toon.safetensors"}; pic={"7.image":"cat.png"}; a,used=flow.fill(g,said,{**ok,"2.text":"a cat","4.steps":"900","4.cfg":2,"5.height":"","4.seed":""},pic); b,_=flow.fill(g,said,{**ok,"4.seed":5},pic)
    assert a["2"]["inputs"]["text"]=="a cat" and a["4"]["inputs"]["steps"]==100 and a["4"]["inputs"]["cfg"]==2.0 and a["5"]["inputs"]=={"width":["12:6",0],"height":512} and a["7"]["inputs"]["image"]=="cat.png" and b["4"]["inputs"]["seed"]==5
    name=a["9"]["inputs"]["filename_prefix"]; assert name!=b["9"]["inputs"]["filename_prefix"] and engines.OURS.fullmatch(name+"_00001_.png") and "7.image" not in used and used["4.seed"]==a["4"]["inputs"]["seed"] and g["2"]["inputs"]["text"]=="a fox"
    assert "not on this computer" in wrong(flow.fill,g,said,{},pic) and "choose a file" in wrong(flow.fill,g,said,ok,{}) and "no setting" in wrong(flow.fill,g,said,{**ok,"9.filename_prefix":"../x"},pic)
    for bad in ({"4.cfg":"nan"},{"4.steps":"many"},{"4.steps":1e999},{"4.steps":True},{"4.tiled":"yes"},{"2.text":3},{"2.text":None},{"4.seed":[1]},{"7.image":"../secret.png"}): wrong(flow.fill,g,said,{**ok,**bad},{} if "7.image" in bad else pic)
    wrong(flow.fill,g,said,ok,{**pic,"2.text":"x.png"})
    # what is only shown is saved, unless something else is
    shown=flow.read(raw({"1":node("LoadImage",image="x.png"),"2":node("PreviewImage",images=["1",0]),"3":node("SaveText",text="x",filename_prefix="")})); s3=flow.specs(shown); assert flow.makes(shown,s3)==["image"]
    out,_=flow.fill(shown,s3,{},{"1.image":"y.png"}); assert out["2"]["class_type"]=="SaveImage" and out["2"]["inputs"]["images"]==["1",0] and out["2"]["inputs"]["filename_prefix"].startswith("slate_flow")
    del shown["2"]; assert "does not save" in wrong(flow.makes,shown,s3)
    assert "Mystery" in wrong(flow.specs,{"1":node("Mystery")}) and "Cloud Video" in wrong(flow.specs,{"1":node("Paid")})

def test_titles():
    """Model files under the names people know, unless two would be called the same."""
    old=flow.models.stored; own=next(p.rsplit("/",1)[-1] for s in flow.models.MODEL_SETS if s["id"]=="picture" for _,p,folder,_ in s["files"] if folder in flow.models.MAIN)
    flow.models.stored=lambda name: {"checkpoints/a.safetensors":{"name":"Toon"},"loras/sub/b.safetensors":{"name":"Fox"},"loras/c.safetensors":{"name":"Fox"},"set:x":{"name":"No"},"vae/d.safetensors":{}}
    try: form=flow.titled([{"kind":"choice","options":o} for o in (["a.safetensors",own,"d.safetensors"],["sub"+chr(92)+"b.safetensors","c.safetensors"],["sub"+chr(92)+"b.safetensors"],[1,2])]+[{"kind":"number"}])
    finally: flow.models.stored=old
    assert form[0]["names"]=={"a.safetensors":"Toon",own:next(s["name"] for s in flow.models.MODEL_SETS if s["id"]=="picture")} and form[2]["names"]=={"sub"+chr(92)+"b.safetensors":"Fox"} and not any("names" in f for f in (form[1],form[3],form[4]))

def test_errors():
    """What an engine answers becomes a sentence."""
    assert P.told(raw({"error":{"message":"Prompt outputs failed validation"},"node_errors":{"4":{"class_type":"KSampler","errors":[{"message":"Value not in list","details":"sampler_name: 'x'"}]}}}))=="Prompt outputs failed validation. KSampler: Value not in list sampler_name: 'x'"
    assert P.told(raw({"error":{"code":500,"message":"no slot"}}))=="no slot" and P.told(b"<html>")=="<html>" and P.told(raw({"error":"plain"}))=='{"error": "plain"}'
    real=P.jpost,P.jget; P.jpost=lambda *a,**k: {"prompt_id":"p"}
    try:
        for kind,want in (("ValueError","ComfyUI stopped at KSampler: bad size"),("torch.OutOfMemoryError","memory of the graphics card")):
            P.jget=lambda *a: {"p":{"status":{"status_str":"error","messages":[["execution_start",{}],["execution_error",{"node_type":"KSampler","exception_message":"bad size\n","exception_type":kind}]]}}}
            try: P.run_graph({},9,False); assert False
            except RuntimeError as e: assert want in str(e),e
        for said in ("CUDA error: unknown error","CUDA driver error: device not ready","cuDNN error: CUDNN_STATUS_INTERNAL_ERROR","HIP error: invalid device context","GPU device instance has been suspended","The device was removed"): assert P.LOST.search(said),said
        for said in ("Torch not compiled with CUDA enabled","Expected all tensors to be on the same device, but found two","bad size"): assert not P.LOST.search(said),said
        P.jget=lambda *a: {"p":{"status":{"status_str":"error","messages":[["execution_error",{"node_type":"KSampler","exception_message":"CUDA error: out of memory","exception_type":"torch.AcceleratorError"}]]}}}
        try: P.run_graph({},9,False); assert False
        except RuntimeError as e: assert not isinstance(e,P.engines.Fell),e  # a full card is not a lost one
    finally: P.jpost,P.jget=real

def post(path, fail=None, file=(), **fields):
    """A form with files (field, name, data)."""
    edge="x7"; parts=[(f'name="{k}"',x.encode()) for k,v in fields.items() for x in (v if isinstance(v,list) else [v])]+[(f'name="{k}"; filename="{n}"',d) for k,n,d in file]
    body=b"".join(f"--{edge}\r\nContent-Disposition: form-data; {h}\r\n\r\n".encode()+d+b"\r\n" for h,d in parts)+f"--{edge}--\r\n".encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",body,{"Content-Type":"multipart/form-data; boundary="+edge}),timeout=60) as r: assert not fail; return json.load(r)
    except urllib.error.HTTPError as e: said=e.read(); assert e.code==fail,(e.code,said); return json.loads(said)["detail"]
def over(jid):
    for _ in range(400):
        j=api("GET","/status/"+jid)
        if j["status"]!="running": return j
        time.sleep(.05)
    raise AssertionError(j)

def test_run():
    sent=[]; made=[]
    def run(g,timeout,every=False):
        sent.append(g); out=[]
        for i,(end,data) in enumerate(made): f=OUT/f"slate_flow_{i}{end}"; f.write_bytes(data); out.append(f)
        return out
    fake_engines(); P.comfy_run=run; P.to_input=lambda f,tag: (sent.append(Path(f).suffix),f"{tag}{Path(f).suffix}")[1]; solid.look=lambda glb,view,yaw: view.write_bytes(b"png")
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert api("GET","/flows")=={"items":[]}; break
        except OSError: time.sleep(.2)
    add=lambda d,fail=None: post("/flows",fail,[("file","My fox.json",d)])
    assert "Export" in add(b"nope",400); id=add(raw(drawing()))["id"]; assert [(w["name"],w["makes"]) for w in api("GET","/flows")["items"]]==[("My fox",["image"])] and api("GET","/flows/"+id)["fields"][0]["missing"]
    api("POST","/flows/"+id,{"name":" Fox  maker "}); api("POST","/flows/"+id,{"name":" "},400); api("GET","/flows/"+"0"*12,None,404); api("GET","/flows/..%5cx",None,404)
    cat=cv2.imencode(".jpg",np.zeros((40,60,3),np.uint8))[1].tobytes(); wav,mov=(media(n,"-f","lavfi","-i",s) for n,s in (("a.wav","sine=d=1"),("a.mov","color=red:s=64x64:d=1")))
    go=lambda fail=None,files=(("7.image",cat),),**v: post(f"/flows/{id}/run",fail,[("files","cat.jpg",d) for _,d in files],values=json.dumps({"1.ckpt_name":"real.safetensors",**v}),fields=[k for k,_ in files])
    before=set(OUT.iterdir())
    for bad in ((),(("7.image",b"nothing"),),(("7.image",wav),),(("2.text",cat),),(("7.image",cat),)*2): go(400,bad)
    go(400,x=1); post(f"/flows/{id}/run",400,values="[]"); post("/flows/"+"0"*12+"/run",404,values="{}"); assert set(OUT.iterdir())==before
    # a picture, a video, a file of a kind that is not known and a 3D model: each is a work of its own
    made[:]=[(".png",cat),(".mov",mov),(".txt",b"x"),(".glb",b"glTF")]; j=go(**{"2.text":"a red fox"})["job_id"]; r=over(j); assert r["status"]=="done" and r["result"]==j+".mp4",r
    assert sent[0]==".png" and sent[1]["7"]["inputs"]["image"]=="flow.png" and sent[1]["2"]["inputs"]["text"]=="a red fox"
    items={x["type"]:x for x in api("GET","/gallery")["items"]}; assert set(items)=={"image","video","model"} and items["video"]["id"]==j and items["model"]["kind"]=="object" and items["model"]["yaw"]==25 and items["video"]["file"].endswith(".mp4")
    assert all(x["title"]=="a red fox" and x["asked"]["flow"]==id and x["asked"]["files"] and x["asked"]["values"]["2.text"]=="a red fox" for x in items.values()) and items["video"]["made"]==[items[k]["file"] for k in ("video","model","image")]
    assert [x["type"] for x in api("GET","/gallery")["items"]]==["video","model","image"] and (OUT/f"{items['model']['id']}.view.png").exists() and not list(OUT.glob(j+"_*"))
    made[:]=[(".txt",b"x")]; assert "made no picture" in over(go()["job_id"])["error"] and not list(OUT.glob("*_upload*"))
    # the public API
    V="/api/v1"; assert api("GET",V+"/options")["workflows"]==[{"id":id,"name":"Fox maker","makes":["image"]}] and api("GET",f"{V}/workflows/{id}")["fields"]; up=post(V+"/files",file=[("file","cat.jpg",cat)])["id"]; made[:]=[(".png",cat),(".mov",mov)]
    job=lambda **k: {"kind":"workflow","workflow":id,"values":{"1.ckpt_name":"real.safetensors","4.steps":4},"files":{"7.image":up},**k}; r=api("POST",V+"/jobs",job()); over(r["id"]); assert sent[-1]["4"]["inputs"]["steps"]==4
    for _ in range(2):
        v=api("GET",f"{V}/jobs/{r['id']}"); assert v["status"]=="done" and v["kind"]=="workflow" and [f["name"].rsplit(".",1)[1] for f in v["files"]]==["mp4","png"],v
        jobs.JOBS.clear()  # as after a restart
    api("POST",V+"/jobs",job(files={}),400); api("POST",V+"/jobs",job(workflow="x"),404)
    # ComfyUI is not there; a workflow that is deleted leaves its works
    real=P.jget
    def gone(url,*a): raise urllib.error.URLError("refused")
    P.jget=gone; api("GET","/flows/"+id,None,409); assert api("GET","/flows")["items"]; P.jget=real
    was=api("GET","/flows/"+id); api("DELETE","/flows/"+id); x=next(x for x in api("GET","/deleted")["items"] if x["id"]==id); assert (x["kind"],x["title"])==("workflow",was["name"]),x
    api("POST",f"/deleted/{id}/restore",{}); assert api("GET","/flows/"+id)==was
    api("DELETE","/flows/"+id); api("GET","/flows/"+id,None,404); assert api("GET","/flows")=={"items":[]} and len(api("GET","/gallery")["items"])==5

if __name__=="__main__":
    test_read(); known=lambda url,*a: {k:NODES[k]} if (k:=url.rsplit("/",1)[1]) in NODES else {}
    P.jget=known; test_form(); test_titles(); test_errors(); test_run()
    print("ok: workflows",flush=True); P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
