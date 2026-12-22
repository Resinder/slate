"""Self-check for film projects through the HTTP API, with fake engines and real ffmpeg clips. Run: python test_film.py"""
import sys, os, json, shutil, tempfile, threading, time, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config
TMP=Path(tempfile.mkdtemp()); config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()  # before the imports below copy them
import film, pipeline as P, planner, reviewer, server, uvicorn
PORT=7863; OUT=config.OUTDIR; CALLS=[]; SCORES=[]; LIKE=[]; HOLD=threading.Event(); HOLD.set()

def fake_engines():
    n=iter(range(10**6)); hue=lambda: f"hue=h={next(n)*47%360}"
    def image(prompt,model,w,h,tag):
        P.check_stop(); CALLS.append("image"); f=config.COMFY_IN/f"{tag}_{next(n)}.png"
        P.ff("-f","lavfi","-i",f"testsrc=s={w}x{h}:d=1","-vf",hue(),"-frames:v","1",f); return f.name
    def clip(start,prompt,frames,w,h):
        while not HOLD.is_set(): P.check_stop(); time.sleep(0.02)
        P.check_stop(); CALLS.append(("clip",start)); f=TMP/f"clip{next(n)}.mp4"
        P.ff("-loop","1","-i",config.COMFY_IN/start,"-vf",f"scale={w}:{h}","-r","32","-frames:v",str(frames*2),"-pix_fmt","yuv420p",f); return f
    def tone(kind,sec):
        CALLS.append(kind); f=OUT/f"voice_{next(n)}.wav" if kind=="voice" else TMP/f"{kind}{next(n)}.wav"
        P.ff("-f","lavfi","-i",f"sine=frequency={300+next(n)}:duration={sec}",f); return f
    P.swarm_first_frame=image; P.comfy_i2v=clip; P.image_models=lambda:["m"]
    P.g_voice=lambda text,lang="en",profile="",like=None: LIKE.append(like and like[1]) or tone("voice",len(text)/15)
    P.g_music=lambda tags,sec: tone("music",sec); P.g_sfx=lambda v,p,sec: tone("sfx",sec)
    reviewer.verify_scene=lambda *a: {"match":SCORES.pop(0) if SCORES else 90,"depicts":"x","issues":"none"}
    plan={"title":"Robot","style":"ink","scenes":[{"visual":"a robot","seconds":2,"narration":"Hello there."},
        {"visual":"it walks","seconds":2,"narration":"","continues":True},{"visual":"a flower","seconds":2,"narration":""}]}
    planner.plan_film=lambda *a: planner.normalize_plan(plan)

def api(method, path, body=None, fail=None):
    r=urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type":"application/json"})
    try: d=json.loads(urllib.request.urlopen(r,timeout=30).read())
    except urllib.error.HTTPError as e: assert e.code==fail,(path,e.code,e.read()); return None
    assert not fail,(path,d); return d
def wait(fid, ok=True):
    for _ in range(600):
        v=api("GET",f"/film/{fid}")
        if v["status"]!="running": assert not (ok and v["error"]),v["error"]; return v
        time.sleep(0.1)
    raise AssertionError("render hangs")
def edit(v, **e): return api("POST",f"/film/{v['fid']}",e)
def run(v, what="film", scene=""): CALLS.clear(); api("POST",f"/film/{v['fid']}/render",{"what":what,"scene":scene}); return wait(v["fid"])
def states(v): return [s["state"] for s in v["scenes"]]
def clips(): return [c for c in CALLS if c[0]=="clip"]

def test_film():
    fake_engines(); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    small={"fmt":"Custom","cw":64,"ch":64,"sfx":True}
    v=api("POST","/film",{"synopsis":"a robot","settings":small}); fid=v["fid"]
    assert (v["title"],v["status"],v["size"],states(v))==("Robot","draft",[64,64],["new"]*3) and v["estimate"]>0, v

    v=run(v,"stills"); assert [bool(s["image"]) for s in v["scenes"]]==[True,False,True] and v["status"]=="draft", v
    v=run(v); assert v["status"]=="done" and v["estimate"]==0, v
    assert "image" not in CALLS and len(clips())==3, CALLS                   # the preview images are used
    assert v["scenes"][1]["takes"][0]["follows"]==v["scenes"][0]["takes"][0]["clip"] and v["scenes"][2]["takes"][0]["follows"] is None
    assert 5.5<P.ff_dur(OUT/v["file"])<7.5
    old=v["file"]; v=run(v); assert not CALLS and v["file"]!=old             # nothing to do: only a new mix

    # regenerate one scene: new image, new clip, and it reaches the film; the other scenes and the music are left alone
    old=v["file"]; a,b,c=v["scenes"]; v=run(v,"take",c["id"])
    assert CALLS.count("image")==1 and len(clips())==1 and "music" not in CALLS and CALLS.count("sfx")==1, CALLS
    assert v["file"]!=old and v["scenes"][2]["take"]==1 and v["scenes"][2]["image"]!=c["image"] and v["status"]=="done", v
    v=run(v,"animate",c["id"]); assert "image" not in CALLS and v["scenes"][2]["take"]==2, CALLS
    v=run(v,"take",a["id"]); assert [s["broken"] for s in v["scenes"]]==[False,True,False], v   # scene 2 continued the old take
    # picking another take
    s=v["scenes"]; s[0]["take"]=0; v=edit(v,scenes=s); assert v["status"]=="changed" and not v["scenes"][1]["broken"], v
    v=run(v); assert v["status"]=="done" and not clips(), CALLS
    # without a chosen voice, later narration copies the voice of the first one
    s=v["scenes"]; s[2]["narration"]="Good night."; LIKE.clear(); v=run(edit(v,scenes=s)); assert LIKE==["Hello there."], LIKE
    # repairing a shot redoes the scenes that continue it, and no others
    s=v["scenes"]; s[0]["take"]=1; v=run(edit(v,scenes=s),"rest",v["scenes"][1]["id"]); assert len(clips())==1 and not any(x["broken"] for x in v["scenes"]), v
    s=v["scenes"]; s[2]["continues"]=True; v=run(edit(v,scenes=s),"rest",a["id"]); assert len(clips())==3 and not any(x["broken"] for x in v["scenes"]), v
    s=v["scenes"]; s[0]["take"]=s[1]["take"]=s[2]["take"]=0; s[2]["continues"]=False; v=run(edit(v,scenes=s)); assert v["status"]=="done", v

    # edits: narration needs a new mix only; a new description needs a new render; "keep" accepts the take as it is
    s=v["scenes"]; s[2]["narration"]="New words."; v=edit(v,scenes=s); assert states(v)==["ok"]*3 and v["status"]=="changed", v
    s=v["scenes"]; s[2]["visual"]="a tree"; v=edit(v,scenes=s); assert states(v)[2]=="stale" and v["scenes"][2]["image"] is None, v
    s=v["scenes"]; s[2]["keep"]=True; v=edit(v,scenes=s); assert states(v)[2]=="ok", v
    # narration longer than the clip: the clip is made longer
    s=v["scenes"]; s[2]["narration"]="x"*60; v=run(edit(v,scenes=s)); assert v["scenes"][2]["takes"][-1]["sec"]>=4.4, v
    # reorder, remove, undo
    ids=[x["id"] for x in v["scenes"]]; full=v["scenes"]; v=edit(v,scenes=full[::-1]); assert [x["id"] for x in v["scenes"]]==ids[::-1]
    v=edit(v,scenes=full[:1]); v=edit(v,scenes=full); assert [len(x["takes"]) for x in v["scenes"]]==[len(x["takes"]) for x in full], v
    # another format: every scene has to be rendered again; switching back brings the film back
    v=edit(v,settings={"cw":96}); assert states(v)==["new"]*3, v
    v=edit(v,settings={"cw":64}); assert states(v)==["ok"]*3, v

    # auto-fix keeps the best take
    s=v["scenes"]; s[2]["visual"]="a bird"; v=edit(v,scenes=s,settings={"qc_threshold":60,"qc_retries":2}); n=len(v["scenes"][2]["takes"])
    SCORES[:]=[30,50,20]; v=run(v); t=v["scenes"][2]; assert len(t["takes"])==n+3 and t["take"]==n+1 and t["image"]==t["takes"][n+1]["image"], t

    # stop, then continue: what is finished stays; a failure is reported and does not cost the film
    s=v["scenes"]; s[0]["visual"]="a cat"; v=edit(v,scenes=s); HOLD.clear(); api("POST",f"/film/{fid}/render",{"what":"film"})
    api("POST",f"/film/{fid}",{"title":"x"},fail=409); api("POST",f"/film/{fid}/render",{},fail=409); api("DELETE",f"/item/{fid}",fail=409)
    assert api("POST",f"/cancel/{fid}")["ok"]; v=wait(fid); HOLD.set(); assert v["status"]=="changed" and v["file"] and not v["error"], v
    good=P.comfy_i2v
    def broken(*a): raise RuntimeError("out of memory")
    P.comfy_i2v=broken; api("POST",f"/film/{fid}/render",{"what":"film"}); v=wait(fid,ok=False); P.comfy_i2v=good
    assert "out of memory" in v["error"] and (OUT/v["file"]).is_file(), v
    v=run(v); assert v["status"]=="done" and not v["error"], v

    # the user's own picture is a scene's start image, also when the scene is regenerated
    img=(OUT/v["scenes"][0]["image"]).read_bytes(); sid=v["scenes"][0]["id"]
    def upload(data): return urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/film/{fid}/image/{sid}",
        data=b'--B\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\n\r\n'+data+b"\r\n--B--\r\n", headers={"Content-Type":"multipart/form-data; boundary=B"}))
    v=json.loads(upload(img).read()); mine=v["scenes"][0]["image"]; assert v["scenes"][0]["own"] and states(v)[0]=="stale", v
    v=run(v,"take",sid); assert v["scenes"][0]["image"]==mine and "image" not in CALLS, CALLS
    try: upload(b"not a picture"); raise AssertionError("accepted")
    except urllib.error.HTTPError as e: assert e.code==400
    assert api("GET",f"/film/{fid}")["scenes"][0]["image"]==mine

    # bad input
    api("POST",f"/film/{fid}",{"scenes":[{"seconds":"x"}]},fail=400); api("GET","/film/..%5Cx",fail=404); api("GET","/film/000000000000",fail=404)
    b=api("POST","/film",{"blank":True}); assert len(b["scenes"])==1; api("POST",f"/film/{b['fid']}/render",{},fail=400)
    assert {x["fid"] for x in api("GET","/films")["items"]}=={fid,b["fid"]}
    assert api("DELETE",f"/item/{fid}")["ok"] and not list(OUT.glob(f"{fid}*")), list(OUT.glob(f"{fid}*"))

def test_migrate():
    """A manifest from before film projects, with a scene that was redone but never reached the film."""
    fid="0123456789ab"; mk=lambda name: P.ff("-f","lavfi","-i","testsrc=s=64x64:d=2","-pix_fmt","yuv420p",OUT/name)
    for name in ("scene0","scene1"): mk(f"{fid}_{name}.mp4")
    mk(f"{fid}.mp4"); time.sleep(0.1); mk(f"{fid}_scene1r1.mp4")
    sc=lambda i,clip: {"visual":f"v{i}","prompt":f"ink, v{i}, {config.MOTION_EN['orbit']}","planned_sec":4,"narration":"","clip":clip}
    (OUT/f"{fid}.job.json").write_text(json.dumps({"fid":fid,"synopsis":"old film","w":64,"h":64,"scenes":[sc(0,f"{fid}_scene0.mp4"),sc(1,f"{fid}_scene1r1.mp4"),sc(2,None)],
        "qc":[{"scene":1,"match":80,"depicts":"d","issues":"none"},{"scene":2,"match":None}]}))
    v=api("GET",f"/film/{fid}"); a,b,c=v["scenes"]
    assert v["status"]=="changed" and v["file"] and v["style"]=="ink" and (a["visual"],a["motion"],a["takes"][0]["qc"]["match"])==("v0","orbit",80), v
    assert [len(x["takes"]) for x in v["scenes"]]==[1,2,0] and b["take"]==1 and not b["broken"] and c["state"]=="new", v

if __name__ == "__main__":
    test_film(); test_migrate(); shutil.rmtree(TMP,ignore_errors=True); print("film self-check OK")
