"""Self-check for film projects through the HTTP API, with fake engines and real ffmpeg clips. Run: python test_film.py"""
import sys, os, base64, errno, io, json, shutil, socket, subprocess, threading, time, urllib.request, urllib.error, zipfile, zlib
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch
TMP=scratch.folder(); config.DATA=TMP/"data"; config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.COMFY_OUT=TMP/"back"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()  # before the imports below copy them
import cv2, numpy as np, engines, faces, film, library, models, pipeline as P, planner, posed, projects, reviewer, server, stills, trash, uvicorn
with socket.socket() as free: free.bind(("127.0.0.1",0)); PORT=free.getsockname()[1]  # several copies may be tested at once
OUT=config.OUTDIR; CALLS=[]; SCORES=[]; LIKE=[]; MUSIC=[]; ASKED=[]; HAVE=set(); HOLD=threading.Event(); HOLD.set()
REAL=P.comfy_i2v,P.g_music  # what fake_engines() takes the place of

def fake_engines():
    n=iter(range(10**6)); hue=lambda: f"hue=h={next(n)*47%360}"
    def image(prompt,model,w,h,tag,*lora):
        w,h=stills.size(w,h); P.check_stop(); CALLS.append("image"); f=config.COMFY_IN/f"{tag}_{next(n)}.png"
        P.ff("-f","lavfi","-i",f"testsrc=s={w}x{h}:d=1","-vf",hue(),"-frames:v","1",f); return f.name
    def klein(prompt,refs,w,h):
        P.check_stop(); CALLS.append("klein"); ASKED.append((prompt,[Path(r).name for r in refs])); f=TMP/f"klein{next(n)}.png"
        P.ff("-f","lavfi","-i",f"testsrc=s={w}x{h}:d=1","-vf",hue(),"-frames:v","1",f); return f
    def talk(start,wav,prompt,sec,w,h,out,fps=32):
        if "TINY" in prompt: raise P.Wandered("too small")
        CALLS.append(("talk",start)); ASKED.append((prompt,Path(wav).name)); d=max(sec,P.ff_dur(wav)+0.7)
        P.ff("-loop","1","-i",config.COMFY_IN/start,"-vf",f"scale={w}:{h},setsar=1","-r",fps,"-t",d,"-pix_fmt","yuv420p",out); return Path(out)
    def clip(start,prompt,frames,w,h,fps=32,end=None,model="auto"):
        while not HOLD.is_set(): P.check_stop(); time.sleep(0.02)
        P.check_stop(); CALLS.append(("clip",start)); ASKED.append((prompt,end)); up,nth=config.FPS[fps]; f=TMP/f"clip{next(n)}.mp4"
        P.ff("-loop","1","-i",config.COMFY_IN/start,"-vf",f"scale={w}:{h},setsar=1","-r",fps,"-frames:v",str(frames*up//nth),"-pix_fmt","yuv420p",f); return f
    def tone(kind,sec):
        CALLS.append(kind); f=OUT/f"voice_{next(n)}.wav" if kind=="voice" else TMP/f"{kind}{next(n)}.wav"
        P.ff("-f","lavfi","-i",f"sine=frequency={300+next(n)}:duration={sec}",f); return f
    def change(src,words,out,fps,refs=(),status=None): CALLS.append("change"); ASKED.append((words,[Path(r).name for r in refs])); P.ff("-i",src,"-vf","negate",out); return out
    def follow(start,lead,words,sec,w,h,out,fps):
        CALLS.append(("follow",Path(lead).name)); ASKED.append((words,sec)); P.ff("-loop","1","-i",config.COMFY_IN/start,"-vf",f"scale={w}:{h},setsar=1","-r",fps,"-t",sec,"-pix_fmt","yuv420p",out); return Path(out)
    P.follow=follow; P.change=change; P.release=lambda engine: None; reviewer.unload=lambda: None  # the real engines may be running
    models.has=lambda sid: sid in HAVE or sid=="effects"; P.klein=klein; P.talk=talk
    P.detail=lambda src,out,fps,status=None: CALLS.append("large") or P.upscale_video(src,out,P.LARGE) or out; P.first_frame=image; P.comfy_i2v=clip; P.image_models=lambda lora="":["m"]
    def say(text,like=None,plain=None,lang="",**more):
        ASKED.append((text,more)); LIKE.append(like and like.name); f=tone("voice",len(text)/15)
        if plain: shutil.copy(f,plain)
        return f
    P.g_voice=say; P.g_lines=lambda *a,**k: None  # each line alone; test_voice.py has several in one breath
    P.g_music=lambda tags,sec,song=None,change=None,**more: ASKED.append((tags,more)) or MUSIC.append((song and round(P.ff_dur(song)),change)) or tone("music",sec); P.g_sfx=lambda words,sec: ASKED.append((words,sec)) or tone("sfx",sec+1)
    planner.voice_for=lambda *a: ""; planner.seen_in_english=lambda texts,names: {}; film.props.look=lambda *a,**k: ""; reviewer.verify_scene=lambda *a: {"match":SCORES.pop(0) if SCORES else 90,"depicts":"x","issues":"none"}; reviewer.notes=lambda pic,more=False: []; reviewer.compare=lambda scenes,cast=(),more=False: []
    plan={"title":"Robot","style":"ink","scenes":[{"visual":"a robot","seconds":2,"narration":"Hello there."},
        {"visual":"it walks","seconds":2,"narration":"","continues":True},{"visual":"a flower","seconds":2,"narration":""}]}
    planner.plan_film=lambda *a,**k: planner.normalize_plan(plan)

def api(method, path, body=None, fail=None):
    r=urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type":"application/json"})
    try: d=json.loads(urllib.request.urlopen(r,timeout=30).read())
    except urllib.error.HTTPError as e: assert e.code==fail,(path,e.code,e.read()); return None
    assert not fail,(path,d); return d
def wait(fid, ok=True):
    for _ in range(1200):
        v=api("GET",f"/film/{fid}")
        if v["status"]!="running": assert not (ok and v["error"]),v["error"]; return v
        time.sleep(0.1)
    raise AssertionError("render hangs")
def send(path, data, fail=None, **fields):
    refs=fields.pop("refs",[]); called=fields.pop("_name","mine"); field=fields.pop("_field","file"); form="".join(f'--B\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{x}\r\n' for k,x in fields.items())+('' if data is None else f'--B\r\nContent-Disposition: form-data; name="{field}"; filename="{called}"\r\n\r\n')
    more=b"".join(b'--B\r\nContent-Disposition: form-data; name="refs"; filename="r"\r\n\r\n'+x+b"\r\n" for x in refs)
    r=urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",data=form.encode()+(b"" if data is None else data+b"\r\n")+more+b"--B--\r\n",headers={"Content-Type":"multipart/form-data; boundary=B"})
    try: d=json.loads(urllib.request.urlopen(r,timeout=30).read())
    except urllib.error.HTTPError as e: assert e.code==fail,(path,e.code,e.read()); return None
    assert not fail,(path,d); return d
def media(name, *args): f=TMP/name; P.ff(*args,f); return f.read_bytes()
def loud(name, a, b):
    """Peak volume in dB of a file between two seconds."""
    t=subprocess.run([P.FFMPEG,"-ss",str(a),"-t",str(b-a),"-i",str(OUT/name),"-af","volumedetect","-f","null","-"],capture_output=True,text=True).stderr
    return float(t.split("max_volume: ")[1].split(" dB")[0])
def edit(v, **e): return api("POST",f"/film/{v['fid']}",e)
def run(v, what="film", scene="", text="", who=()): CALLS.clear(); ASKED.clear(); api("POST",f"/film/{v['fid']}/render",{"what":what,"scene":scene,"text":text,"who":list(who)}); return wait(v["fid"])
def states(v): return [s["state"] for s in v["scenes"]]
def clips(): return [c for c in CALLS if c[0]=="clip"]

def test_later():
    """A storyboard as a job: a browser does not wait for minutes, and it can be stopped."""
    def ended(id):
        while (s:=api("GET",f"/status/{id}"))["status"]=="running": time.sleep(0.02)
        return s
    ask=lambda **more: api("POST","/film",{"synopsis":"A robot","later":True,**more})["job_id"]
    fid=ask(); s=ended(fid); assert s["status"]=="done" and s["result"]==fid and api("GET",f"/film/{fid}")["title"]=="Robot", s
    api("POST","/film",{"later":True},400); assert api("POST","/film",{"blank":True,"later":True})["scenes"]
    real,go=planner.plan_film,threading.Event()
    try:
        planner.plan_film=lambda *a,**k: go.wait(10) and real(); fid=ask(); api("POST",f"/cancel/{fid}",{}); go.set(); assert ended(fid)["status"]=="cancelled"; api("GET",f"/film/{fid}",fail=404)
        planner.plan_film=lambda *a,**k: None; s=ended(ask()); assert s["status"]=="error" and "Ollama" in s["error"], s
    finally: planner.plan_film=real

def test_film():
    fake_engines(); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    small={"fmt":"Custom","cw":64,"ch":64,"sfx":True}
    v=api("POST","/film",{"synopsis":"a robot","settings":small}); fid=v["fid"]
    assert (v["title"],v["status"],v["size"],states(v))==("Robot","draft",[64,64],["new"]*3) and v["estimate"]>0, v
    assert api("POST",f"/film/{v['fid']}",{"title":"half \ud83d"})["title"]=="half ?" and "half ?" in [f["title"] for f in api("GET","/films")["items"]]; api("POST",f"/film/{v['fid']}",{"title":"Robot"})
    # two windows: the one that is behind cannot write over the other
    at=f"/film/{fid}"; then=api("GET",at); more=api("POST",at,{"title":"From the phone","rev":then["rev"]}); assert more["rev"]!=then["rev"] and api("GET",at)["rev"]==more["rev"]
    api("POST",at,{"title":"Typed in the old window","rev":then["rev"]},fail=409); assert api("GET",at)["title"]=="From the phone"
    assert api("POST",at,{"title":"From the phone","rev":then["rev"]})["rev"]==more["rev"] and api("POST",at,{"title":"Robot","rev":more["rev"]})["rev"]==then["rev"]  # sent twice; and back

    v=run(v,"stills"); assert [bool(s["image"]) for s in v["scenes"]]==[True,False,True] and v["status"]=="draft", v
    v=run(v); assert v["status"]=="done" and v["estimate"]==0, v
    assert "image" not in CALLS and len(clips())==3, CALLS                   # the preview images are used
    assert v["scenes"][1]["takes"][0]["follows"]==v["scenes"][0]["takes"][0]["clip"] and v["scenes"][2]["takes"][0]["follows"] is None
    assert 5.5<P.ff_dur(OUT/v["file"])<7.5
    old=v["file"]; v=run(v); assert not CALLS and v["file"]!=old             # nothing to do: only a new mix

    # regenerate one scene: new image, new clip, and it reaches the film; the other scenes and the music are left alone
    old=v["file"]; a,b,c=v["scenes"]; v=run(v,"take",c["id"])
    assert CALLS.count("image")==1 and len(clips())==1 and "music" not in CALLS and "sfx" not in CALLS, CALLS  # the same words sound the same
    assert v["file"]!=old and v["scenes"][2]["take"]==1 and v["scenes"][2]["image"]!=c["image"] and v["status"]=="done", v
    v=run(v,"animate",c["id"]); assert "image" not in CALLS and v["scenes"][2]["take"]==2, CALLS

    # sound effects: made again when what is heard changes, or when asked for; refused before the work when the model is missing
    s=v["scenes"]; old=s[2]["effect"]; assert old["fresh"] and (OUT/old["wav"]).is_file(), s[2]
    s[2]["sound"]="wind in a pipe"; v=edit(v,scenes=s); assert v["status"]=="changed" and states(v)==["ok"]*3 and not v["scenes"][2]["effect"]["fresh"] and v["estimate"]>0, v
    v=run(v); new=v["scenes"][2]["effect"]; assert CALLS==["sfx"] and ASKED[0][0]=="wind in a pipe" and new["fresh"] and new["wav"]!=old["wav"] and not (OUT/old["wav"]).exists() and v["status"]=="done", (CALLS,v)
    v=run(v,"sound",c["id"]); assert CALLS==["sfx"] and v["scenes"][2]["effect"]["wav"]!=new["wav"] and (OUT/new["wav"]).is_file() and v["status"]=="changed", (CALLS,v)
    has=models.has; models.has=lambda sid: sid in HAVE; api("POST",f"/film/{fid}/render",{"what":"film"},400); api("POST",f"/film/{fid}/render",{"what":"sound","scene":c["id"]},400); models.has=has
    v=run(v); assert not CALLS and v["status"]=="done", CALLS
    # scene 2 goes on from scene 1 and stays as it is: a new take of scene 1 ends on its first picture. Both takes fit
    assert [s["meets"] for s in v["scenes"]]==[True,False,False], v; v=run(v,"take",a["id"]); assert not any(s["broken"] for s in v["scenes"]) and ASKED[0][1] and len(clips())==1 and v["scenes"][0]["takes"][1]["leads"]==[b["takes"][0]["clip"],0] and v["scenes"][1]["take"]==0, (v,ASKED)
    s=v["scenes"]; s[0]["take"]=0; v=edit(v,scenes=s); assert v["status"]=="changed" and not v["scenes"][1]["broken"], v
    v=run(v); assert v["status"]=="done" and not clips(), CALLS
    # without a chosen voice, all narration copies the one that was made for the film
    s=v["scenes"]; s[2]["narration"]="Good night."; LIKE.clear(); v=run(edit(v,scenes=s)); assert LIKE==[v["teller"]] and v["teller"], LIKE
    # repairing a shot redoes the scenes that continue it, and no others
    s=v["scenes"]; s[0]["take"]=1; v=run(edit(v,scenes=s),"rest",v["scenes"][1]["id"]); assert len(clips())==1 and not any(x["broken"] for x in v["scenes"]), v
    s=v["scenes"]; s[2]["continues"]=True; v=run(edit(v,scenes=s),"rest",a["id"]); assert len(clips())==3 and not any(x["broken"] for x in v["scenes"]), v
    s=v["scenes"]; s[0]["take"]=s[1]["take"]=s[2]["take"]=0; s[2]["continues"]=False; v=run(edit(v,scenes=s)); assert v["status"]=="done", v

    # edits: narration needs a new mix only; a new description needs a new render; "keep" accepts the take as it is
    s=v["scenes"]; s[2]["narration"]="New words."; v=edit(v,scenes=s); assert states(v)==["ok"]*3 and v["status"]=="changed", v
    s=v["scenes"]; s[2]["visual"]="a tree"; v=edit(v,scenes=s); assert states(v)[2]=="stale" and v["scenes"][2]["image"] is None, v
    s=v["scenes"]; s[2]["keep"]=True; v=edit(v,scenes=s); assert states(v)[2]=="ok", v
    # words that come back (undo) bring the take and its picture back, but not when something else changed too
    old=v["scenes"]; new=[*old[:2],{**old[2],"visual":"a bush","motion":"orbit"}]; w=edit(v,scenes=new); assert states(w)[2]=="stale"; w=edit(w,scenes=[*new[:2],{**new[2],"visual":"a bee"}]); w=edit(w,scenes=old); assert states(w)==["ok"]*3 and w["scenes"]==old, w
    edit(v,scenes=new); edit(v,style="oil",settings={"cw":96}); w=edit(v,scenes=old,style="ink",settings={"cw":64}); assert states(w)==["ok"]*3 and w["scenes"]==old, w
    cast=[{"id":"aaaaaa","name":"Bo","look":"a dog"}]; edit(v,cast=cast); hers=[*old[:2],{**old[2],"cast":["aaaaaa"]}]; edit(v,scenes=hers); edit(v,style="oil"); edit(v,cast=[{**cast[0],"look":"a cat"}]); w=edit(v,style="ink"); assert states(w)[2]=="stale", w
    w=edit(v,scenes=old,cast=[])
    v=edit(v,scenes=[{**s,"keep":True} for s in old])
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
    SCORES[:]=[90,30,90,50,90,20]; v=run(v);  # each take: its picture, then its clip
    t=v["scenes"][2]; assert len(t["takes"])==n+3 and t["take"]==n+1 and t["image"]==t["takes"][n+1]["image"], t

    # a weak picture is redrawn before it is animated, and the best one is used; one that was previewed is left alone
    s=v["scenes"]; s[2]["visual"]="a fish"; v=edit(v,scenes=s); pics=len(list(OUT.glob(f"{fid}_{s[2]['id']}_*.png"))); SCORES[:]=[10,40,30,90]; v=run(v)
    assert CALLS.count("image")==3 and len(clips())==1 and not SCORES and len(list(OUT.glob(f"{fid}_{s[2]['id']}_*.png")))==pics+1, (CALLS,SCORES)
    s=v["scenes"]; s[2]["visual"]="a frog"; v=edit(v,scenes=s); v=run(v,"image",s[2]["id"]); pic=v["scenes"][2]["image"]; SCORES[:]=[90]; v=run(v); assert "image" not in CALLS and not SCORES and v["scenes"][2]["image"]==pic, CALLS

    # stop, then continue: what is finished stays; a failure is reported and does not cost the film
    s=v["scenes"]; s[0]["visual"]="a cat"; v=edit(v,scenes=s); HOLD.clear(); api("POST",f"/film/{fid}/render",{"what":"film"})
    assert api("GET",f"/film/{fid}")["job"]["eta"]>0
    api("POST",f"/film/{fid}",{"title":"x"},fail=409); api("POST",f"/film/{fid}/render",{},fail=409); api("DELETE",f"/item/{fid}",fail=409); api("POST",f"/item/{fid}/name",{"title":"x"},fail=409)
    assert api("POST",f"/cancel/{fid}")["ok"]; v=wait(fid); HOLD.set(); assert v["status"]=="changed" and v["file"] and not v["error"], v
    good=P.comfy_i2v
    def broken(*a): raise RuntimeError("out of memory")
    P.comfy_i2v=broken; api("POST",f"/film/{fid}/render",{"what":"film"}); v=wait(fid,ok=False); P.comfy_i2v=good
    assert "out of memory" in v["error"] and v["failed"]=={"what":"film","scene":None} and (OUT/v["file"]).is_file(), v
    api("POST",f"/film/{fid}",{"settings":{"vidmodel":"gone"}}); api("POST",f"/film/{fid}/render",{"what":"take","scene":v["scenes"][0]["id"]},fail=400); api("POST",f"/film/{fid}",{"settings":{"vidmodel":"auto"}})
    assert edit(v,title="x")["error"] and not api("POST",f"/film/{fid}",{"error":None})["error"] and not api("GET",f"/film/{fid}")["error"]  # it stays until it is closed
    c=film.load(fid); s=c["scenes"][0]; c["settings"].update(vidmodel="ltx-2",fmt="YouTube HD 16:9 (1280×720) — heavy"); assert film.cost(c,s)==s["seconds"]*film.QUICK  # LTX-2 draws at one size, so a larger frame takes no longer
    v=run(v); assert v["status"]=="done" and not v["error"], v

    # a new picture or take that fails before there is one leaves the scene the picture it had
    had=v["scenes"][0]["image"]; good=P.first_frame; P.first_frame=broken
    for what in ("image","take"):
        api("POST",f"/film/{fid}/render",{"what":what,"scene":v["scenes"][0]["id"]}); v=wait(fid,ok=False); assert v["error"] and v["scenes"][0]["image"]==had and film.load(fid)["scenes"][0]["image"]==had and (OUT/had).is_file(), v
    P.first_frame=good; v=run(v); assert v["status"]=="done" and "image" not in CALLS, CALLS

    # the user's own picture is a scene's start image, also when the scene is regenerated
    img=(OUT/v["scenes"][0]["image"]).read_bytes(); sid=v["scenes"][0]["id"]
    v=send(f"/film/{fid}/upload",img,scene=sid); mine=v["scenes"][0]["image"]; assert v["scenes"][0]["own"] and states(v)[0]=="stale", v
    v=run(v,"take",sid); assert v["scenes"][0]["image"]==mine and "image" not in CALLS, CALLS
    send(f"/film/{fid}/upload",b"not a picture",fail=400,scene=sid); send(f"/film/{fid}/upload",img,fail=400,scene=sid,use="music"); send(f"/film/{fid}/upload",img,fail=404,scene="ffffff")
    assert api("GET",f"/film/{fid}")["scenes"][0]["image"]==mine

    # bad input
    api("POST",f"/film/{fid}",{"scenes":[{"seconds":"x"}]},fail=400); api("GET","/film/..%5Cx",fail=404); api("GET","/film/000000000000",fail=404)
    b=api("POST","/film",{"blank":True}); assert len(b["scenes"])==1; api("POST",f"/film/{b['fid']}/render",{},fail=400)
    assert {x["fid"] for x in api("GET","/films")["items"]}=={fid,b["fid"]}
    about={x["fid"]:x["about"] for x in api("GET","/films")["items"]}; assert about[fid] and about[fid]==film.load(fid)["synopsis"][:300] and not about[b["fid"]], about  # the search looks in it
    assert api("DELETE",f"/item/{fid}")["ok"] and not list(OUT.glob(f"{fid}*")), list(OUT.glob(f"{fid}*"))

def test_stills():
    """Pictures are drawn larger than the film and kept like that; the film keeps its size, and what was drawn before stays."""
    HAVE.add("references"); v=api("POST","/film",{"synopsis":"a robot","settings":{"sfx":False,"music":False,"narrate":False}}); pics=lambda v: [P.ff_size(OUT/s["image"]) for s in v["scenes"] if s["image"]]
    was,stills.MP=stills.MP,0; v=run(v,"stills"); old=[s["image"] for s in v["scenes"]]; assert v["size"]==[832,480] and set(pics(v))=={(832,480)}, pics(v)  # the switch: as before
    stills.MP=1.6; v=run(v,"stills"); assert [s["image"] for s in v["scenes"]]==old and "image" not in CALLS and "klein" not in CALLS, CALLS
    s=v["scenes"]; s[0]["visual"]="a cat"; v=run(edit(v,scenes=s),"stills"); assert pics(v)[0]==(1664,960) and v["scenes"][2]["image"]==old[2], pics(v)
    v=edit(v,cast=[{"kind":"person","name":"Ada","look":"red hair"}]); v=run(v,"cast"); c=v["cast"][0]; w,h=P.ff_size(OUT/c["image"]); assert 1e6<w*h<=2e6 and abs(w/h-.75)<.01, (w,h)
    s=v["scenes"]; s[0].update(cast=[c["id"]],ending="she waves"); v=run(edit(v,scenes=s),"take",s[0]["id"]); s=v["scenes"][0]; t=s["takes"][-1]
    assert P.ff_size(OUT/s["image"])==P.ff_size(OUT/s["end"])==(1664,960) and P.ff_size(OUT/t["clip"])==(832,480) and t["image"]==s["image"], (s,CALLS)
    v=run(v,"retouch",s["id"],"at night"); assert P.ff_size(OUT/v["scenes"][0]["image"])==(1664,960); api("DELETE",f"/item/{v['fid']}"); HAVE.discard("references"); stills.MP=was

def test_between():
    """A scene made again between two that stay starts where the one before ends and ends where the next one starts."""
    small={"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False,"narrate":False}; at=[]; frame=P.last_frame_to_input
    P.last_frame_to_input=lambda f,tag,n=None: at.append((Path(f).name,n)) or frame(f,tag,n)
    v=api("POST","/film",{"synopsis":"a robot","settings":small}); s=v["scenes"]; s[2]["continues"]=True; v=run(edit(v,scenes=s)); a,b,c=(x["takes"][0]["clip"] for x in v["scenes"]); mid=v["scenes"][1]["id"]
    broken=lambda v: [x["broken"] for x in v["scenes"]]; assert not any(broken(v)) and all("leads" not in x["takes"][0] for x in v["scenes"]) and not any(e for _,e in ASKED), v
    # an edited scene in the middle: only it is made, from the picture before it to the picture after it
    s=v["scenes"]; s[1]["visual"]="rain"; v=edit(v,scenes=s); assert v["scenes"][1]["meets"]; at.clear(); v=run(v); t=v["scenes"][1]["takes"][-1]
    assert at==[(a,None),(c,0)] and len(clips())==1 and ASKED[0][1] and (t["follows"],t["leads"])==(a,[c,0]) and broken(v)==[False]*3 and v["status"]=="done", (at,v)
    # the copy of the film and the one from a file know it too
    w=api("POST",f"/film/{v['fid']}/copy",{}); assert broken(w)==[False]*3 and w["scenes"][1]["takes"][1]["leads"][0]==w["scenes"][2]["takes"][0]["clip"]!=c, w; api("DELETE",f"/item/{w['fid']}")
    # a low score: it is only animated again, and still fits
    s=v["scenes"]; s[1]["visual"]="snow"; SCORES[:]=[20,90]; v=run(edit(v,scenes=s,settings={"qc_threshold":60,"qc_retries":1})); assert len(clips())==2 and "image" not in CALLS and not SCORES and v["scenes"][1]["continues"] and broken(v)==[False]*3, (CALLS,v)
    # the end of the scene left out, or the start of the next: no longer one movement, until a new take ends at what is shown
    cut=lambda v,i,*ends: edit(v,scenes=[{**x,"trims":[ends if n==x["take"] else [0,0] for n in range(len(x["takes"]))]} if k==i else x for k,x in enumerate(v["scenes"])])
    v=cut(v,1,0,.5); assert broken(v)==[False,False,True]; v=cut(v,1,0,0); assert not any(broken(v))
    v=cut(v,2,.5,0); assert broken(v)==[False,False,True]; at.clear(); v=run(v,"animate",mid); assert at[1]==(c,round(v["scenes"][2]["takes"][0]["fps"]*.5)) and broken(v)==[False]*3, (at,v)
    v=cut(v,2,0,0); assert broken(v)==[False,False,True]
    # the shot from here on: nothing to arrive at, the next scene follows
    v=run(v,"rest",mid); assert len(clips())==2 and not any(e for _,e in ASKED) and broken(v)==[False]*3 and "leads" not in v["scenes"][1]["takes"][-1], (ASKED,v)
    # how the scene ends was changed: that comes first. Made once, the next take fits the scene after it again
    has=models.has; models.has=lambda sid: sid=="references" or has(sid); s=v["scenes"]; s[1]["ending"]="The door is open"; v=edit(v,scenes=s); assert not v["scenes"][1]["meets"]
    v=run(v); assert [e for p,e in ASKED if "door is open" in p] and "klein" in CALLS and "leads" not in v["scenes"][1]["takes"][-1] and broken(v)==[False,False,True] and v["scenes"][1]["meets"], v; v=run(v,"animate",mid); assert v["scenes"][1]["takes"][-1]["leads"] and not any(broken(v)), v
    models.has=has
    # a next scene that is a cut, or is made again itself, is nothing to arrive at
    s=v["scenes"]; s[2]["visual"]="fog"; v=edit(v,scenes=s); assert not v["scenes"][1]["meets"]; s=v["scenes"]; s[2]["keep"]=True; s[2]["continues"]=False; v=edit(v,scenes=s); assert not v["scenes"][1]["meets"], v
    P.last_frame_to_input=frame; assert api("DELETE",f"/item/{v['fid']}")["ok"] and not list(OUT.glob(f"{v['fid']}*"))

def swap(v,part,n,key,name):
    """Takes a file of the user's own out of a scene or a person, and undoes it: by the name it had. Names that nothing was taken out under do nothing."""
    x=v[part]; x[n][key]=False; gone=edit(v,**{part:x}); x=json.loads(json.dumps(gone[part])); x[n][key]="other.png"; assert states(edit(v,**{part:x}))==states(gone)
    x[n][key]=name; return gone[part][n],edit(v,**{part:x})

def test_uploads():
    """A film made from the user's own video, picture, narration, voice and music."""
    v=api("POST","/film",{"blank":True,"settings":{"fmt":"Custom","cw":64,"ch":64,"music":False}}); fid=v["fid"]; up=f"/film/{fid}/upload"
    video=media("own.mp4","-f","lavfi","-i","testsrc=s=160x90:d=3:r=25","-f","lavfi","-i","sine=d=3","-pix_fmt","yuv420p","-shortest"); photo=media("own.jpg","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1")
    v=send(up,video); s=v["scenes"][0]; t=s["takes"][0]; assert len(v["scenes"])==1 and (s["state"],t["size"],v["estimate"])==("ok",[64,64],0) and 2.9<t["sec"]<3.1, v  # the empty scene is used
    v=run(v); assert v["status"]=="done" and not CALLS and loud(v["file"],0,3)>-30, (v,CALLS)      # no AI at all, and its sound is kept
    s=v["scenes"]; s[0]["mute"]=True; v=edit(v,scenes=s); assert v["status"]=="changed"; v=run(v); assert " Audio:" not in subprocess.run([P.FFMPEG,"-i",str(OUT/v["file"])],capture_output=True,text=True).stderr
    # somebody speaks in it: it goes where the narrator is, also when both speak
    real=P.master_mix; got=[]; P.master_mix=lambda video,voice,music,sfx,*more: got.append([x and loud(x,0,3)>-30 for x in (voice,sfx)]) or real(video,voice,music,sfx,*more)
    s[0]["mute"]=False; v=run(edit(v,scenes=s)); s[0]["speech"]=True; v=edit(v,scenes=s); assert v["status"]=="changed"; v=run(v); assert got==[[None,True],[True,None]] and v["status"]=="done", got
    s=v["scenes"]; s[0]["narration"]="Look."; v=run(edit(v,scenes=s)); assert got[-1]==[True,None] and loud(v["file"],2,3)>-30, got
    P.master_mix=real; s=v["scenes"]; s[0].update(speech=False,narration=""); v=edit(v,scenes=s)
    s=v["scenes"]; s[0]["mute"]=False; s[0]["visual"]="my dog"; v=edit(v,scenes=s,style="ink"); assert states(v)==["ok"] and v["status"]=="changed", v   # a description does not change the user's video
    SCORES[:]=[1]; v=run(v); assert SCORES==[1] and len(v["scenes"][0]["takes"])==1 and v["status"]=="done", v; SCORES.clear()      # it is not scored or redone

    # a scene that continues it survives another format and longer narration, without a new render of the video
    s=v["scenes"]+[{"visual":"the dog flies","seconds":2,"continues":True}]; v=run(edit(v,scenes=s)); assert len(clips())==1 and v["scenes"][1]["takes"][0]["follows"]==v["scenes"][0]["takes"][0]["clip"], v
    rec=media("own.mp3","-f","lavfi","-i","sine=f=200:d=5"); v=send(up,rec,use="recording",scene=v["scenes"][0]["id"]); assert v["scenes"][0]["recording"]=="mine" and v["status"]=="changed", v
    gone,v=swap(v,"scenes",0,"recording",v["scenes"][0]["line"]["wav"]); assert gone["recording"] is None and v["scenes"][0]["recording"]=="mine", v
    v=run(v); t=v["scenes"][0]["takes"][0]; assert not CALLS and 5.4<t["sec"]<5.6 and v["status"]=="done" and not v["scenes"][1]["broken"] and loud(v["file"],3.5,5)>-30, (v,CALLS)
    s=v["scenes"]; s[0]["recording"]=False; v=run(edit(v,scenes=s)); assert v["scenes"][0]["recording"] is None and 2.9<v["scenes"][0]["takes"][0]["sec"]<3.1, v     # and back to its own length
    v=edit(v,settings={"cw":96}); v=run(v); assert v["scenes"][0]["takes"][0]["size"]==[96,64] and len(v["scenes"][0]["takes"])==1 and len(clips())==1 and v["status"]=="done", v
    v=run(v,"take",v["scenes"][0]["id"]); assert "image" not in CALLS and len(clips())==1 and not v["scenes"][0]["takes"][1].get("source"), v   # an AI version, from its first picture
    s=v["scenes"]; s[0]["take"]=0; v=run(edit(v,scenes=s)); assert v["status"]=="done" and not clips(), v
    v=send(up,photo); assert len(v["scenes"])==3 and v["scenes"][2]["own"] and v["scenes"][2]["state"]=="new", v; v=run(v); assert len(clips())==1 and "image" not in CALLS and v["status"]=="done", v
    pic=v["scenes"][2]["image"]; gone,v=swap(v,"scenes",2,"own",pic); assert not gone["own"] and not gone["image"] and v["scenes"][2]["own"] and v["scenes"][2]["image"]==pic and v["status"]=="done", v

    # music: as it is (repeated until the film ends), then remixed; removing it brings the composed music back
    v=send(up,media("song.wav","-f","lavfi","-i","sine=d=2"),use="music"); assert v["song"]=="mine" and v["settings"]["music"] and v["status"]=="changed"
    MUSIC.clear(); v=run(v); n=P.ff_dur(OUT/v["file"]); assert not MUSIC and v["status"]=="done" and loud(v["file"],n-3,n-2)>-30, v
    v=run(edit(v,settings={"remix":0.5})); assert MUSIC==[(round(n),0.5)], (MUSIC,n)
    v=edit(v,title="x"); assert v["song"] and v["status"]=="done"; v=run(edit(v,song=False)); assert v["song"] is None and MUSIC[-1]==(None,None), MUSIC
    assert edit(v,song="other")["song"] is None and edit(v,song="mine")["song"]=="mine"; (OUT/film.load(fid)["song"]["wav"]).unlink(); assert edit(v,song=False)["song"] is None and edit(v,song="mine")["song"] is None  # its file is gone
    # the narrator copies the user's voice, unless a saved voice is chosen
    s=v["scenes"]; s[1]["narration"]="Hi there."; v=edit(v,scenes=s); LIKE.clear(); v=run(send(up,rec,use="voice")); assert v["narrator"]=="mine" and LIKE[0].endswith("_voice.wav") and v["status"]=="done", (v,LIKE)
    v=run(edit(v,settings={"voice":"p1"})); assert LIKE[-1] is None, LIKE
    api("POST",f"/film/{fid}/upload",fail=422); send(up,rec,fail=400); send(up,rec,fail=400,use="x")
    assert api("DELETE",f"/item/{fid}")["ok"] and not list(OUT.glob(f"{fid}*"))

    # Quick create from a file
    def quick(data,fail=None,**f):
        r=send("/generate",data,fail,topic="a dog",fmt="Custom",cw=64,ch=64,**f)
        while r and (j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running" or r and list(OUT.glob(f"{r['job_id']}_*")): time.sleep(0.05)
        return r and (j["error"] or j["result"])
    CALLS.clear(); out=quick(video,kind="video"); assert not CALLS and 2.9<P.ff_dur(OUT/out)<3.1 and loud(out,0,3)>-30, (out,CALLS)
    out=quick(photo,kind="video",seconds=1); assert "image" not in CALLS and len(clips())==1 and out.endswith(".mp4"), (out,CALLS)
    MUSIC.clear(); quick(rec,kind="music",musicseconds=8,change=0.3); assert MUSIC==[(8,0.3)], MUSIC
    sent=[]; P.picture=lambda *a,src=None,change=1: sent.append((src.read_bytes()[:4],change)) or TMP/"own.jpg"
    assert quick(photo,kind="image",change=0.7).endswith(".jpg") and sent==[(b"\x89PNG",0.7)], sent
    quick(video,400,kind="image"); quick(b"nothing",400,kind="video"); quick(photo,400,kind="music"); assert not list(OUT.glob("*_upload")), list(OUT.glob("*_upload"))

def test_back():
    """Undo and redo of what the server changes itself: files, voices, renders."""
    sent=lambda v: {k:v[k] for k in ("scenes","cast","song","logo","narrator","settings","style","sounds","status")}
    def there(v,new):  # and back again
        gone=api("POST",f"/film/{v['fid']}/back",{"to":new["was"]}); again=api("POST",f"/film/{v['fid']}/back",{"to":gone["was"]}); assert sent(again)==sent(new),(again,new)
        assert sent(api("POST",f"/film/{v['fid']}/back",{"to":again["was"]}))==sent(gone); return gone
    v=api("POST","/film",{"blank":True,"settings":{"fmt":"Custom","cw":64,"ch":64,"music":False}}); fid=v["fid"]; up=f"/film/{fid}/upload"
    video=media("own.mp4","-f","lavfi","-i","testsrc=s=160x90:d=1:r=25","-pix_fmt","yuv420p"); photo=media("own.jpg","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1"); rec=media("own.mp3","-f","lavfi","-i","sine=f=200:d=2")
    assert sent(there(v,send(up,video)))==sent(v) and sent(there(v,send(up,photo)))==sent(v)  # the scene is empty again
    s=v["scenes"]; s[0].update(visual="a robot",narration="Hello."); v=edit(v,scenes=s,cast=[{"name":"Mara","look":"red coat"}]); one,mara=v["scenes"][0]["id"],v["cast"][0]["id"]
    for f,use,to in ((photo,"logo",""),(rec,"music",""),(rec,"voice",""),(rec,"voice",mara),(photo,"cast",mara),(rec,"recording",one),(rec,"sound","")): assert sent(there(v,send(up,f,use=use,scene=to)))==sent(v),use
    # what was made stays: the first take is still there, and an older one comes back beside the newer
    CALLS.clear(); start=api("POST",f"/film/{fid}/render",{})["was"]; v=wait(fid); first=v["scenes"][0]["takes"]; assert len(first)==1 and v["status"]=="done"
    v=api("POST",f"/film/{fid}/back",{"to":start}); assert v["scenes"][0]["takes"]==first and v["status"]=="done",v
    s=v["scenes"]; s[0]["visual"]="a red robot"; new=edit(v,scenes=s); assert states(new)==["stale"]; to=api("POST",f"/film/{fid}/render",{})["was"]; done=wait(fid); assert done["scenes"][0]["take"]==1
    v=api("POST",f"/film/{fid}/back",{"to":to}); s=v["scenes"]; assert states(v)==["stale"] and s[0]["take"]==0 and len(s[0]["takes"])==2,v
    s[0]["visual"]="a robot"; v=edit(v,scenes=s); assert states(v)==["ok"] and v["scenes"][0]["take"]==0,v
    api("POST",f"/film/{fid}/back",{"to":"0"*12},410); other=api("POST","/film",{"blank":True})["fid"]; api("POST",f"/film/{other}/back",{"to":to},410)

def probe(name): return subprocess.run([P.FFMPEG,"-i",str(OUT/name)],capture_output=True,text=True).stderr

def test_media():
    """Files that are not as they should be, and films with very many clips."""
    long=TMP/"long.mp4"; P.ff("-f","lavfi","-i","testsrc=s=64x64:d=2:r=24","-f","lavfi","-i","sine=d=5","-pix_fmt","yuv420p",long)
    assert abs(P.ff_dur(long)-5)<.1 and abs(P.ff_dur(long,seen=True)-2)<.15, (P.ff_dur(long),P.ff_dur(long,seen=True))
    live=TMP/"live.webm"; P.ff("-i",long,"-an","-c:v","libvpx","-live","1",live); assert P.told_dur(live) is None and abs(P.ff_dur(live)-2)<.15, P.ff_dur(live)
    # what a phone films in HDR: its white (.75 of HLG, .58 of PQ) becomes nearly white, not the grey of the number; and red stays red
    for curve,level in (("arib-std-b67",.75),("smpte2084",.58)):
        def shot(name,cr): P.ff("-f","lavfi","-i",f"color=black:s=96x64:d=1:r=24,format=yuv420p10le,geq=lum={64+876*level:.0f}:cb=512:cr={cr}","-c:v","libx265","-x265-params",f"log-level=error:colorprim=bt2020:transfer={curve}:colormatrix=bt2020nc",f:=TMP/name); return f
        rgb=lambda f: list(P.frame_at(f,.5,TMP/"g.ppm").read_bytes()[-3:]); white=shot("white.mov",512); seen=rgb(white); assert all(abs(x-228)<7 for x in seen), (curve,seen)
        for whole in (False,True): own=P.own_clip(white,64,64,TMP/"own.mp4",1.5,24,1,whole); assert not P.sdr(own) and abs(P.ff_dur(own)-1.5)<.1 and P.ff_size(own)==(64,64), whole
        own=P.own_clip(white,64,64,TMP/"own.mp4",0,24); assert all(abs(x-228)<7 for x in rgb(own)), rgb(own)
        r,g,b=rgb(shot("red.mov",620)); assert r-g>85, (curve,r,g,b)
    assert P.sdr(long)==P.even(long)==""
    # a camcorder's video: two half pictures in one, and saved narrower than it is. A white square that moves fast has whole edges again, and is square
    cam=TMP/"cam.mts"; P.ff("-f","lavfi","-i","color=black:s=360x240:d=1:r=50,format=yuv420p","-f","lavfi","-i","color=white:s=60x80:d=1:r=50","-filter_complex","overlay=x='40+t*200':y=80,interlace=lowpass=off,setsar=4/3","-c:v","libx264","-flags","+ilme+ildct","-x264opts","tff=1","-crf","8",cam)
    assert "bwdif" in P.even(cam) and "sar" in P.even(cam) and P.ff_size(cam)==(480,240), (P.even(cam),P.ff_size(cam))
    def edges(f): w,h=P.ff_size(f); b=f.read_bytes()[-w*h*3::3]; lines=[[x for x in range(w) if b[y*w+x]>128] for y in range(100,140)]; return {(l[0],l[-1]-l[0]+1) for l in lines}
    combed=TMP/"combed.ppm"; P.ff("-i",cam,"-ss","0.5","-frames:v","1",combed); spread=lambda f: max(x for x,_ in edges(f))-min(x for x,_ in edges(f)); assert spread(combed)>=3, edges(combed)
    for f in (P.frame_at(cam,.5,TMP/"clean.ppm"),P.frame_at(P.own_clip(cam,480,240,TMP/"own.mp4",0,25),.5,TMP/"own.ppm")): assert spread(f)<=1 and all(78<=n<=82 for _,n in edges(f)), edges(f)
    text=TMP/"x.txt"; text.write_text("x")
    try: P.ff_dur(text); assert False
    except RuntimeError as e: assert "cannot read" in str(e)
    bit=TMP/"bit.mp4"; P.ff("-f","lavfi","-i","testsrc=s=64x64:d=0.5:r=32","-pix_fmt","yuv420p",bit); given=[]; real=subprocess.run
    def watched(cmd,*a,**k): given.append(len(subprocess.list2cmdline(map(str,cmd)))); return real(cmd,*a,**k)
    subprocess.run=watched
    try: P.concat_clips([bit]*150,TMP/"all.mp4",32,cuts=[(.1,.1)]*150,gains=[(1.01,.99,1)]*150)
    finally: subprocess.run=real
    assert max(given)<32000 and P.ff_dur(TMP/"all.mp4")>40, given
    for look,voice in {"a young woman in an 80s jacket":"female","a man in his late 80s":"male, elderly","a woman, 70s, grey hair":"female, elderly","a girl":"female, child","an old man in a blue coat":"male, elderly",
        "70 years old, weathered face, thick grey beard":"male, elderly","a 16-year-old with a skateboard, she smiles":"female, teenager","9 years old, freckles, his cap too large":"male, child","black moustache, leather jacket":"male","an old fisherman, yellow raincoat":"male, elderly",
        "a policewoman, 41 years old":"female","a German tourist, human":"","a small rusty robot":"a robot, clear and even, small and bright","a huge brown bear":"large and deep","a tiny grey mouse":"small and bright","a lamp":""}.items(): assert film.first_voice(look)==voice,(look,film.first_voice(look))

def heic(tiles, w, h, side, turn=0):
    """A photo as phones save it: tiles of one size that together are larger than the picture, and how the phone was held. ffmpeg cannot write one."""
    n=lambda x,size=4: int(x).to_bytes(size,"big"); box=lambda kind,*parts: n(8+sum(map(len,parts)))+kind+b"".join(parts); full=lambda kind,*parts: box(kind,bytes(4),*parts)
    data=[]
    for color in tiles:
        P.ff("-f","lavfi","-i",f"color={color}:s={side}x{side}:d=1:r=1","-frames:v","1","-pix_fmt","yuv420p","-c:v","libx265","-x265-params","log-level=error","-tag:v","hvc1",TMP/"tile.mp4")
        top=dict(P._boxes((TMP/"tile.mp4").read_bytes())); at=top[b"moov"].find(b"hvcC"); setup=top[b"moov"][at+4:at-4+int.from_bytes(top[b"moov"][at-4:at],"big")]; data.append(top[b"mdat"])
    m=len(tiles); cols=-(-w//side); data.append(bytes([0,0,m//cols-1,cols-1])+n(w,2)+n(h,2)); main=m+1
    def meta(start):
        where=b"".join(n(i+1,2)+n(0,2)+n(1,2)+n(start+sum(map(len,data[:i])))+n(len(d)) for i,d in enumerate(data))
        return full(b"meta",full(b"hdlr",bytes(4),b"pict",bytes(13)),full(b"pitm",n(main,2)),full(b"iloc",b"\x44\0",n(main,2),where),
            full(b"iinf",n(main,2),*(box(b"infe",b"\2\0\0\0",n(i+1,2),n(0,2),b"hvc1" if i<m else b"grid",b"\0") for i in range(main))),
            full(b"iref",box(b"dimg",n(main,2),n(m,2),*(n(i+1,2) for i in range(m)))),
            box(b"iprp",box(b"ipco",box(b"hvcC",setup),full(b"ispe",n(side),n(side)),full(b"ispe",n(w),n(h)),box(b"irot",n(turn,1))),
                full(b"ipma",n(main),*(n(i+1,2)+b"\2\x81\2" for i in range(m)),n(main,2)+b"\2\3\x84")))
    head=box(b"ftyp",b"heic",bytes(4),b"mif1heic"); f=TMP/"phone_upload"; f.write_bytes(head+meta(len(head)+len(meta(0))+8)+box(b"mdat",*data)); return f

def test_photos():
    """What phones save: HEIC in tiles, and colours a screen does not have."""
    looks=lambda f: cv2.cvtColor(cv2.imdecode(np.frombuffer(f.read_bytes(),np.uint8),cv2.IMREAD_COLOR),cv2.COLOR_BGR2RGB)
    near=lambda got,want: abs(got.astype(int)-want).max()<12
    red,green,blue,white=(255,0,0),(0,255,0),(0,0,255),(255,255,255)
    for turn,corners in enumerate(((red,green,blue,white),(green,white,red,blue),(white,blue,green,red),(blue,red,white,green))):  # by quarters to the left
        f=heic(("red","lime","blue","white"),200,150,128,turn)
        try: P.probe(f); assert False,"one tile is not the picture"
        except RuntimeError: pass
        assert P.open_heic(f)==f and P.probe(f)==("image",False); pic=looks(f); h,w=pic.shape[:2]
        assert (w,h)==((150,200) if turn%2 else (200,150)) and all(near(pic[y,x],c) for (y,x),c in zip(((3,3),(3,w-4),(h-4,3),(h-4,w-4)),corners)), (turn,pic.shape,pic[3,3],pic[3,-4],pic[-4,3],pic[-4,-4])
    whole=heic(("red","lime"),200,100,128).read_bytes()
    for broken in (whole[:300],whole[:len(whole)-200],whole.replace(b"pitm",b"xxxx"),whole.replace(b"ipma",b"xxxx")): f.write_bytes(broken); P.open_heic(f); assert f.read_bytes()==broken or P.probe(f)[0]=="image"
    f.write_bytes(b"ab"); assert P.open_heic(f).read_bytes()==b"ab" and not list(TMP.glob("phone_upload.*"))
    P.ff("-f","lavfi","-i","color=0xc83c32:s=64x64","-frames:v","1","-q:v","1","-pix_fmt","yuvj444p",TMP/"wide.jpg"); plain=(TMP/"wide.jpg").read_bytes(); name="Display P3".encode("utf-16-be")
    assert near(looks(P.own_photo(TMP/"wide.jpg",TMP/"wide.png"))[9,9],(200,60,50))
    (TMP/"wide.jpg").write_bytes(plain[:2]+b"\xff\xfe"+(len(name)+2).to_bytes(2,"big")+name+plain[2:]); got=looks(P.own_photo(TMP/"wide.jpg",TMP/"wide.png"))[9,9]; assert near(got,(219,41,39)) and got[1]<50, got
    P.ff("-f","lavfi","-i","color=0xc83c32:s=64x64,format=rgba,colorchannelmixer=aa=0.5","-frames:v","1",TMP/"shot.png"); plain=(TMP/"shot.png").read_bytes(); packed=b"iCCPICC Profile\0\0"+zlib.compress(name)  # as a phone's screenshot
    for chunk,want in ((packed,(219,41,39)),(b"iCCPx\0\0"+zlib.compress(b"sRGB"),(200,60,50))):
        (TMP/"shot.png").write_bytes(plain[:33]+(len(chunk)-4).to_bytes(4,"big")+chunk+zlib.crc32(chunk).to_bytes(4,"big")+plain[33:]); got=cv2.imread(str(P.own_photo(TMP/"shot.png",TMP/"wide.png",True)),cv2.IMREAD_UNCHANGED)[9,9]; assert near(got[2::-1],want) and abs(int(got[3])-128)<3, (got,want)
    f.write_bytes(b"\x89PNG iCCPx\0\0not packed"); assert P._phone_colours(f)==[]

def test_direction():
    """Cast, references, lip sync, frame rate, end pictures, transitions, voices and versions of the music."""
    assert [film.voice_start(*x) for x in ((3,5,False),(3,5,True),(3,3.3,True),(5,5,True),(0,5,True))]==[0.3,0.9,0.1,0,0]
    HAVE.update(("references","lips")); real=planner.plan_film; got=[]
    plan={"title":"Two","style":"ink","cast":[{"name":"Mara","kind":"person","look":"an old woman in a red coat"},{"name":"Attic","kind":"place","look":"a dusty attic"}],"scenes":[
        {"visual":"Mara opens a box","seconds":2,"narration":"What is this?","cast":["Mara","Attic"],"speaker":"Mara","shot":"Close-up"},{"visual":"dust in the light","seconds":2,"narration":"Nobody knew.","cast":["Attic"]}]}
    planner.plan_film=lambda *a,**k: got.append(a) or planner.normalize_plan({**plan,"lang":"Turkish"})
    v=api("POST","/film",{"synopsis":"a box","settings":{"fmt":"Custom","cw":64,"ch":64,"dialogue":True,"qc_check":False}}); planner.plan_film=real; fid=v["fid"]; assert got[0][2]==planner.SAME and v["settings"]["lang"]==v["settings"]["lyrics_lang"]=="tr"  # the language of the synopsis
    mara,attic=v["cast"]; assert got[0][-1] is True and v["references"] and v["settings"]["fps"]==24 and v["scenes"][0]["cast"]==[mara["id"],attic["id"]] and v["scenes"][0]["talks"] and not v["scenes"][1]["talks"], v
    v=run(v); a,b=v["scenes"]; mara,attic=v["cast"]
    assert CALLS.count("klein")==4 and "image" not in CALLS and [c[0] for c in CALLS if len(c)==2]==["talk","clip"] and v["status"]=="done" and "24 fps" in probe(v["file"]), (CALLS,v)
    said=[x for x in ASKED if isinstance(x[1],dict)]; assert said[0][1]=={"instruct":film.STORYTELLER,"steady":False} and said[1:3]==[("What is this?",{"instruct":"female, elderly"}),("Nobody knew.",{"steady":False,"words":said[0][0]})], said  # the narrator is copied from the first recording, whose words go along
    drawn=[x for x in ASKED if isinstance(x[1],list) and x[1]]; assert drawn[0][1]==[mara["image"],attic["image"]] and drawn[0][0].startswith("Mara is the person from image 1. Attic is the place from image 2. ") and drawn[1][1]==[attic["image"]], drawn
    assert a["line"]["fresh"] and a["takes"][0]["lead"]==P.LEAD and [x[0] for x in ASKED if '"What is this?"' in x[0]]==['an old woman in a red coat. This person speaks, the lips clearly forming the words: "What is this?"'], (a,ASKED)

    # the lips follow the words: another line makes that take out of date, but not the narrator's; "keep" accepts it
    s=v["scenes"]; s[0]["narration"]="Look at this!"; s[1]["narration"]="Nobody."; v=edit(v,scenes=s); assert states(v)==["stale","ok"] and not v["scenes"][0]["line"]["fresh"], v
    s=v["scenes"]; s[0]["keep"]=True; v=edit(v,scenes=s); assert states(v)==["ok","ok"], v
    s=v["scenes"]; s[0]["narration"]="What is this?"; v=edit(v,scenes=s); assert states(v)==["ok","ok"], v
    s=v["scenes"]; s[0]["lips"]=False; v=edit(v,scenes=s); assert states(v)==["stale","ok"], v
    s=v["scenes"]; s[0]["lips"]=True; s[0]["narration"]="Look at that!"; v=run(edit(v,scenes=s),"voice",a["id"]); assert CALLS==["voice"] and LIKE[-1]==a["line"]["wav"] and v["scenes"][0]["line"]["fresh"], (CALLS,LIKE)
    v=run(v); assert len(CALLS)>1 and "klein" not in CALLS and v["status"]=="done" and len(v["scenes"][0]["takes"])==2, CALLS
    # a voice that was tried out, for her: only her line is said again, in that voice
    def heard(**e):
        j=api("POST","/voice/try",{"text":"Hello there",**e})["job_id"]
        while (x:=api("GET",f"/status/{j}"))["status"]=="running": time.sleep(0.02)
        return x["result"]
    api("POST","/voice/try",{"text":"x","effect":"evil"},fail=400); f=heard(instruct="an old sailor",how="tired",effect=next(iter(config.VOICE_EFFECTS)))
    api("POST",f"/film/{fid}/voice",{"file":"..\\x.wav"},fail=404); api("POST",f"/film/{fid}/voice",{"file":f,"member":"ffffff"},fail=404)
    v=api("POST",f"/film/{fid}/voice",{"file":f,"member":mara["id"]}); assert states(v)==["stale","ok"] and v["cast"][0]["sample"]["name"], v
    LIKE.clear(); v=run(v); assert LIKE==[film.load(fid)["cast"][0]["sample"]["wav"]] and v["status"]=="done", LIKE
    # how a line is said: only that line is said again, and the next ones copy a normal one instead of the whisper
    s=v["scenes"]; s[1]["how"]="whispering"; v=edit(v,scenes=s); assert states(v)==["ok","ok"] and [x["line"]["fresh"] for x in v["scenes"]]==[True,False], v
    v=run(v,"voice",b["id"]); assert ASKED==[("Nobody.",{"how":"whispering","steady":False,"words":said[0][0]})] and v["scenes"][1]["line"]["fresh"], ASKED
    ctx=film.load(fid); who=film.narr_key(ctx,ctx["scenes"][1])[1:3]; clear=lambda x,**more: {"wav":f"{x}.wav","key":["x",*who,more]}
    ctx["scenes"]=[{"narr":clear("a",how="whispering")},{"narr":{**clear("b"),"plain":"b.plain.wav"}}]; [(OUT/x).write_bytes(b"") for x in ("a.wav","b.plain.wav")]
    key=clear("c")["key"]; assert film.first_said(ctx,key)["wav"]=="b.plain.wav"; (OUT/"b.plain.wav").unlink(); assert film.first_said(ctx,key)["wav"]=="a.wav"; (OUT/"a.wav").unlink(); assert not film.first_said(ctx,key)
    # an effect stays out of the voice that is copied, and goes with its recording
    v=run(edit(v,settings={"voice_effect":"telephone"})); n=film.load(fid)["scenes"][1]["narr"]; assert (OUT/n["plain"]).is_file() and v["status"]=="done", n
    v=edit(v,settings={"voice_effect":"raw"}); assert v["settings"]["voice_effect"]==""; s=v["scenes"]; s[1]["how"]=""; v=run(edit(v,scenes=s)); assert not (OUT/n["plain"]).exists() and v["status"]=="done", v

    # frame rate: every scene is made again; going back brings the film back
    v=edit(v,settings={"fps":60}); assert states(v)==["stale"]*2; v=edit(v,settings={"fps":24}); assert v["status"]=="done"
    api("POST",f"/film/{fid}",{"settings":{"fps":23}},fail=400); v=run(edit(v,settings={"fps":60})); assert "60 fps" in probe(v["file"]) and 4<P.ff_dur(OUT/v["file"])<4.6, v

    # somebody looks different: only the scenes that show them change; their own picture is kept when the words change
    c=v["cast"]; c[0]["look"]="a young woman"; v=edit(v,cast=c); assert states(v)==["stale","ok"] and v["cast"][0]["image"] is None and v["scenes"][0]["image"] is None and v["cast"][1]["image"], v
    pic=(OUT/attic["image"]).read_bytes(); v=send(f"/film/{fid}/upload",pic,use="cast",scene=mara["id"]); assert v["cast"][0]["own"], v
    mine=v["cast"][0]["image"]; gone,v=swap(v,"cast",0,"own",mine); assert not gone["own"] and not gone["image"] and v["cast"][0]["own"] and v["cast"][0]["image"]==mine, v
    c=v["cast"]; c[0]["look"]="a girl"; v=edit(v,cast=c); mine=v["cast"][0]["image"]; assert mine; v=run(v); assert CALLS.count("klein")==1 and ASKED[0][1][0]==mine and v["status"]=="done", (CALLS,ASKED)
    v=run(v,"retouch",mara["id"],"make the coat blue"); assert v["cast"][0]["image"]!=mine and ASKED==[("make the coat blue. Keep everything else exactly as it is in image 1.",[mine])] and states(v)==["stale","ok"], (v,ASKED)
    api("POST",f"/film/{fid}/render",{"what":"retouch","scene":mara["id"]},fail=400); v=run(v); old=v["scenes"][1]["image"]
    v=run(v,"retouch",b["id"],"more dust"); assert v["scenes"][1]["image"]!=old and ASKED[0][1]==[old] and states(v)==["ok","stale"], v
    v=run(v,"cast",attic["id"]); assert states(v)==["stale"]*2 and CALLS==["klein"], v
    # removing somebody, and undo
    full=v["cast"]; sc=v["scenes"]; v=edit(v,cast=full[1:]); assert v["scenes"][0]["cast"]==[attic["id"]] and v["scenes"][0]["speaker"]=="", v
    v=edit(v,cast=full,scenes=sc); assert v["cast"][0]["image"]==full[0]["image"] and v["scenes"][0]["speaker"]==mara["id"], v; v=run(v)

    # the picture a scene arrives at: drawn from its first one, or the user's own
    s=v["scenes"]; s[1]["ending"]="the box is empty"; v=edit(v,scenes=s); assert states(v)==["ok","stale"] and v["scenes"][1]["image"]; v=run(v,"end",b["id"]); assert v["scenes"][1]["end"] and CALLS==["klein"], v
    v=run(v); assert "klein" not in CALLS and [x[1] for x in ASKED if "box is empty" in x[0]][0].startswith("film_"), (CALLS,ASKED)
    v=send(f"/film/{fid}/upload",pic,use="end",scene=b["id"]); assert v["scenes"][1]["end_own"] and states(v)==["ok","stale"]
    v=run(v); mine=v["scenes"][1]["end"]; gone,v=swap(v,"scenes",1,"end_own",mine); assert gone["state"]=="stale" and not gone["end"] and v["scenes"][1]["end"]==mine and v["scenes"][1]["end_own"] and states(v)==["ok"]*2, v
    s=v["scenes"]; s[1]["end_own"]=False; s[1]["ending"]=""; v=edit(v,scenes=s); assert v["scenes"][1]["end"] is None; v=run(v); assert v["status"]=="done"

    # a stage: the picture model gets the mannequins first, then who they are; the end pose gets its own picture; nothing of it stays on the disk
    s=v["scenes"]; s[1]["stage"]=[{"id":"a","who":mara["id"],"pose":"sit","gaze":"camera"}]; s[1]["blocking"]="Mara stands"; v=edit(v,scenes=s); assert mara["id"] in v["scenes"][1]["cast"] and states(v)==["ok","stale"] and not v["scenes"][1]["image"], v
    v=run(v,"image",b["id"]); text,refs=ASKED[0]; assert text.startswith("Replace the blue figure in image 1 with Mara, the person from image 2. ") and "Mara sits" in text and "Mara stands" not in text and "Attic is the place from image 3. " in text, text
    assert refs[0].endswith("_stage.png") and refs[1:]==[c["image"] for c in v["cast"]] and not list(OUT.glob("*_stage.png")), refs
    s=v["scenes"]; s[1]["stage_end"]=[{"id":"a","who":mara["id"],"pose":"kneel"}]; v=run(edit(v,scenes=s)); assert any(len(x[1])==3 and x[1][0].endswith("_stage.png") and x[1][1].startswith("film_") for x in ASKED) and any("in the end: Mara kneels" in x[0] for x in ASKED), ASKED
    s=v["scenes"]; s[1]["stage"].append({"id":"b","pose":"stand","x":1}); s[1]["stage_end"].append({"id":"b","pose":"stand","x":1}); v=run(edit(v,scenes=s)); alone=[x for x in ASKED if isinstance(x[1],list) and x[0].startswith(("Remove all people","Put "))]
    assert v["status"]=="done" and [len(x[1]) for x in alone]==[1,3] and alone[1][0].startswith("Put Mara, the person from image 3, into image 2") and alone[1][1][2]==v["cast"][0]["image"] and v["scenes"][1]["end"] and not list(OUT.glob("*_stage.png")), (v,ASKED)
    was=v["scenes"][1]["end"]; v=run(v,"end",v["scenes"][1]["id"]); assert v["scenes"][1]["end"] not in (None,was)  # placed people are an end too, without words
    c=film.load(fid); one=c["scenes"][1]; ASKED.clear(); P.render_one_scene(film.prompt(c,one),113,P.to_input(OUT/one["image"],"film_two"),64,64,"two",end="last.png",before=film.prompt(c,one,before=True)).unlink()
    assert ["in the end: Mara kneels" in x[0] for x in ASKED]==[False,True] and [x[1] for x in ASKED]==[None,"last.png"], ASKED  # two pieces: they kneel once, in the last one
    seen=api("POST","/stage",{"scene":v["scenes"][1],"w":480,"h":832}); assert seen["start"]["image"].startswith("data:image/jpeg") and set(seen)=={"stage","stage_end","start","end"} and api("POST","/stage",{"scene":{}})=={"stage":[],"stage_end":[]}
    # a hand pulled in the picture of the camera, and a pose from a photo; neither is saved by asking
    ask={"scene":v["scenes"][1],"w":480,"h":832,"id":"a"}; x,y=seen["start"]["camera"]["grips"]["a"]["lwri"]; got=api("POST","/stage/pull",{**ask,"grip":"lwri","x":x,"y":y-.1}); assert set(got["limbs"])=={"larm","lfore"} and got["image"].startswith("data:image/jpeg"), got
    at=got["camera"]["grips"]["a"]["lwri"]; assert abs(at[0]-x)<.02 and abs(at[1]-y+.1)<.02 and "limbs" not in api("GET",f"/film/{fid}")["scenes"][1]["stage"][0], (x,y,at)
    for wrong in ({"grip":"nose"},{"grip":"lwri","id":"z"},{"grip":"lwri","x":.5},{"grip":"lwri","near":1e9}): api("POST","/stage/pull",{**ask,**wrong},fail=400)
    jpg=base64.b64decode(seen["start"]["image"].split(",")[1]); read=posed.read; HAVE.discard("pose"); send("/stage/photo",jpg,400); HAVE.add("pose")
    posed.read=lambda im: None; send("/stage/photo",jpg,422); send("/stage/photo",b"no picture",400)
    posed.read=lambda im: {"pose":"wave","limbs":{"larm":[0,2,0],"tail":[1,0,0]},"turn":30}; got=send("/stage/photo",jpg); assert got["pose"]=="wave" and got["turn"]==30 and got["limbs"]=={"larm":[0,1,0]}, got
    posed.read=read; HAVE.discard("pose"); assert not list(OUT.glob("pose_*")), list(OUT.glob("pose_*"))
    # the movement of people in the user's video: instead of the end pose and the lips, and only the movement of that video is kept
    HAVE.add("follow"); was=v["scenes"][1]; send(f"/film/{fid}/upload",pic,400,use="follow",scene=b["id"]); lead=media("lead.mp4","-f","lavfi","-i","testsrc=s=321x240:d=3:r=25","-f","lavfi","-i","sine=d=3","-shortest"); send(f"/film/{fid}/upload",lead,404,use="follow",scene="ffffff")
    v=send(f"/film/{fid}/upload",lead,use="follow",scene=b["id"]); one=v["scenes"][1]; f=one["follow"]; assert one["seconds"]==3 and one["image"]==was["image"] and states(v)==["ok","stale"] and f["name"]=="mine" and P.probe(OUT/f["clip"])==("video",False) and (OUT/f["thumb"]).is_file(), one
    v=run(v); assert v["status"]=="done" and ("follow",f["clip"]) in CALLS and not any(isinstance(c,tuple) and c[0] in ("clip","talk") for c in CALLS) and "in the end" not in ASKED[-1][0], (CALLS,ASKED)
    gone,v=swap(v,"scenes",1,"follow",f["clip"]); assert gone["state"]=="stale" and not gone["follow"] and v["scenes"][1]["follow"]==f and states(v)==["ok"]*2, v
    s=v["scenes"]; s[1]["follow"]=False; v=edit(v,scenes=s); assert v["scenes"][1]["follow"] is None and states(v)==["ok","stale"]; HAVE.discard("follow")
    s=v["scenes"]; s[1].update(stage=[],stage_end=[],blocking="",cast=[attic["id"]]); v=edit(v,scenes=s); assert v["scenes"][1]["end"] is None; v=run(v); assert v["status"]=="done"

    # how scenes join, how loud the parts are and how the film ends need a new mix only
    n=P.ff_dur(OUT/v["file"]); s=v["scenes"]; s[1]["enter"]=next(iter(config.TRANSITIONS)); v=edit(v,scenes=s,settings={"fade":True,"vol_music":0}); assert v["scenes"][1]["enter"] and v["status"]=="changed" and states(v)==["ok"]*2
    v=run(v); assert not CALLS and v["status"]=="done" and abs(P.ff_dur(OUT/v["file"])-n)<0.1, (CALLS,n)
    # versions of the music
    had=len(v["tunes"]); first=v["tunes"][-1]["wav"]; v=run(v,"score"); assert len(v["tunes"])==had+1 and v["tunes"][-1]["used"] and CALLS==["music"] and v["status"]=="changed", v
    v=edit(v,tune=first); assert v["tunes"][-2]["used"]; v=run(v); assert not CALLS and v["status"]=="done", CALLS; api("POST",f"/film/{fid}",{"tune":"x"},fail=400)
    v=run(edit(v,settings={"tempo":90,"key":config.KEYS[0],"lyrics":"la la"})); assert CALLS==["music"] and ASKED[0][1]=={"tempo":90,"key":config.KEYS[0],"lyrics":"la la","language":"tr"} and len(v["tunes"])==had+2, ASKED
    # without the models: words only, no lip sync, and the finished film stays finished
    # with the face check: a close-up of the face as another reference, except in wide shots, and a word about who came out wrong
    HAVE.add("faces"); up=TMP/"up.png"; shutil.copy(OUT/v["cast"][0]["image"],up); real=(faces.cv2,faces.close_up,faces.likest); faces.cv2=True; faces.close_up=lambda pic: up
    faces.likest=lambda draw,people: (draw(),{p:0.05 for p in people}); draft=[dict(s) for s in v["scenes"]]
    for shot,refs in (("medium",3),("wide",2)):
        v=edit(v,scenes=[{**v["scenes"][0],"shot":shot},v["scenes"][1]]); v=run(v,"image",v["scenes"][0]["id"]); a=v["scenes"][0]
        assert len(ASKED[0][1])==refs and ("Image 3 shows the face of Mara up close. " in ASKED[0][0])==(shot=="medium") and a["strangers"]==["Mara"] and "likeness" not in a, (ASKED,a)
    faces.cv2,faces.close_up,faces.likest=real; HAVE.discard("faces"); v=run(edit(v,scenes=draft))
    # a speaker too small for lip sync gets a clip like any other, and the film goes on
    CALLS.clear(); s=v["scenes"]; s[0]["narration"]="TINY"; v=run(edit(v,scenes=s)); t=v["scenes"][0]["takes"][-1]; assert t["small"] and not t["lead"] and v["status"]=="done" and v["scenes"][0]["state"]=="ok" and ("talk" not in [c[0] for c in CALLS]), v
    s=v["scenes"]; s[0]["narration"]="What is this?"; v=run(edit(v,scenes=s)); assert not v["scenes"][0]["takes"][-1]["small"]
    # enlarged with fine detail: every clip once, also when the film changes afterwards
    v=edit(v,settings={"upscale":"1080p","detail":True}); more=v["estimate"]; assert v["status"]=="changed" and more>20, v; api("POST",f"/film/{fid}/render",{"what":"film"},400); HAVE.add("detail")
    CALLS.clear(); v=run(v); assert CALLS.count("large")==len(v["scenes"]) and min(P.ff_size(OUT/v["file"]))==1080 and v["status"]=="done", CALLS
    CALLS.clear(); v=run(edit(v,settings={"upscale":"4K","fade":True})); assert "large" not in CALLS and min(P.ff_size(OUT/v["file"]))==2160 and not list(OUT.glob("*_part.mp4")), CALLS
    v=run(edit(v,settings={"upscale":"None","fade":False})); assert v["status"]=="done"
    # a take changed in words: only what the film shows of it, with its sound, next to the take from before; it is never redone by itself
    b=v["scenes"][1]; wish={"what":"change","scene":b["id"],"text":"make it night"}; path=f"/film/{fid}/render"; api("POST",path,wish,400); HAVE.add("change")
    api("POST",path,{**wish,"text":" "},400); api("POST",path,{**wish,"who":["nobody"]},400); api("POST",path,{**wish,"scene":""},400)
    old=b["takes"][b["take"]]; s=v["scenes"]; s[1]["trims"]=[None]*b["take"]+[[0.5,0.25]]; v=edit(v,scenes=s); mara=v["cast"][0]; v=run(v,"change",b["id"],"make it night"); b=v["scenes"][1]; t=b["takes"][b["take"]]
    assert CALLS.count("change")==1 and not clips() and ASKED[0]==("make it night",[]) and len(b["takes"])>1 and abs(t["sec"]-(old["sec"]-0.75))<0.1 and t["changed"]=="make it night" and v["status"]=="done" and b["state"]=="ok", (v,CALLS,ASKED)
    v=run(v,"change",b["id"],who=[mara["id"]]); assert ASKED[0]==(f"Replace the main person with image 1. Image 1 shows a person: {mara['look']}",[mara["image"]]), ASKED
    v=run(v,"change",b["id"],f"put {mara['name']} on the stairs",[mara["id"]]); assert ASKED[0][0].startswith("put image 1 on the stairs. Image 1 shows"), ASKED
    look=v["style"]; assert states(edit(v,style="oil"))[1]=="ok"; v=edit(v,style=look)
    HAVE.clear(); v=api("GET",f"/film/{fid}"); assert not v["references"] and states(v)==["ok"]*2 and v["status"]=="done", v
    api("POST",f"/film/{fid}/render",{"what":"cast"},fail=400); assert api("DELETE",f"/item/{fid}")["ok"] and not list(OUT.glob(f"{fid}*"))

def test_trim():
    """The start and the end of a take are left out without a render: length, voice, captions, sound and what continues it."""
    v=api("POST","/film",{"blank":True,"settings":{"fmt":"Custom","cw":64,"ch":64,"music":False}}); fid=v["fid"]; up=f"/film/{fid}/upload"
    # every frame is a little brighter than the one before, and the sound starts after one second
    video=media("grey.mp4","-f","lavfi","-i","nullsrc=s=64x64:d=3:r=24,geq=lum='16+2*N':cb=128:cr=128","-f","lavfi","-i","sine=f=500:d=2,adelay=1000|1000","-pix_fmt","yuv420p","-c:a","pcm_s16le","-f","matroska")
    grey=lambda pic: P.ff("-i",pic,"-frames:v","1","-pix_fmt","gray",TMP/"g.pgm") and (TMP/"g.pgm").read_bytes()[-2000]*219/255/2
    v=send(up,video); s=v["scenes"]+[{"visual":"on","seconds":2,"continues":True}]; v=run(edit(v,scenes=s)); assert abs(grey(config.COMFY_IN/clips()[0][1])-71)<2 and "trim" not in v["scenes"][0]["takes"][0]
    whole=P.ff_dur(OUT/v["file"]); old=v["file"]; same=edit(v,scenes=v["scenes"]); assert same["status"]=="done"      # nothing trimmed, nothing changed
    def cut(v,i,*ends): s=v["scenes"]; s[i]["trims"]=[None]*s[i]["take"]+[list(ends)]; return edit(v,scenes=s)
    v=cut(v,0,1.01,0.5); assert v["scenes"][0]["takes"][0]["trim"]==[1,0.5] and v["status"]=="changed" and states(v)==["ok","ok"] and v["scenes"][1]["broken"], v     # whole frames; the next scene no longer fits
    v=cut(v,0,0,0); assert "trim" not in v["scenes"][0]["takes"][0] and v["status"]=="done" and not v["scenes"][1]["broken"], v      # and back again
    v=run(cut(v,0,1,0.5)); assert not CALLS and v["status"]=="done" and abs(P.ff_dur(OUT/v["file"])-(whole-1.5))<0.05 and loud(v["file"],0,0.5)>-30, (v,CALLS)      # its own sound moves along
    v=run(v,"rest",v["scenes"][1]["id"]); assert len(clips())==1 and abs(grey(config.COMFY_IN/clips()[0][1])-59)<2 and not v["scenes"][1]["broken"], (v,CALLS)      # from the last frame that is shown
    assert cut(v,0,1,0)["scenes"][1]["broken"]; v=cut(v,1,0.5,0); assert v["scenes"][1]["broken"]; v=cut(v,1,0,0); v=cut(v,0,1,0.5); assert not v["scenes"][1]["broken"]
    # nothing is ever cut to less than half a second, and only numbers get in
    v=cut(v,0,99,99); a,b=v["scenes"][0]["takes"][0]["trim"]; assert abs(3-a-b-film.KEEP)<0.05, (a,b)
    for bad in ([1],[1,2,3],["x",1],[float("nan"),0],3): s=v["scenes"]; s[0]["trims"]=[bad]; api("POST",f"/film/{fid}",{"scenes":s},fail=400); del s[0]["trims"]
    # the narrator: moved to where there is room, with a word about what does not fit
    v=cut(v,0,0,0); s=v["scenes"]; s[0]["narration"]="x"*30; v=run(edit(v,scenes=s)); assert v["scenes"][0]["line"]["sec"]==2 and v["scenes"][0]["lost"]==0      # 15 letters a second
    v=cut(v,0,0,0.8); assert v["scenes"][0]["lost"]==0; v=cut(v,0,0,1.5); assert v["scenes"][0]["lost"]==0.5, v
    v=run(v); assert not CALLS and abs(film.load(fid)["said"][0][1]-1.5)<0.05, film.load(fid)["said"]
    # the words of the captions come with the voice: the silence around it does not count, nor a click
    f=TMP/"late.wav"; P.ff("-f","lavfi","-i","aevalsrc='if(between(t,1,2.5),sin(2000*t)/3,if(between(t,.3,.32),.3*sin(3000*t),0))':d=4:s=16000",f)
    for at,sec,want in ((0,4,(1,2.5)),(1.2,2,(1.2,2.5)),(2.8,1,(2.8,3.8))): assert all(abs(x-y)<.03 for x,y in zip(P.voiced(f,at,sec),want)),(at,P.voiced(f,at,sec))
    # moving lips keep their voice: it starts earlier, or loses its start
    t={"lead":0.3,"sec":4,"trim":[0.2,0]}; assert film.placed(t,2,3.8,False)==(0.1,0) and film.placed({**t,"trim":[1,0]},2,3,False)==(0,0.7)
    assert api("DELETE",f"/item/{fid}")["ok"]

def test_leftovers():
    """When a job ends, what it left in ComfyUI's folders goes, whether it worked or not. And the size of what is kept."""
    fid=api("POST","/film",{"blank":True})["fid"]; made=config.COMFY_OUT/"slate_still_00001_.png"; real=P.g_voice
    def ended(voice):
        engines.tidy(); made.write_bytes(b"x"); P.g_voice=voice; engines.watching.set(); jid=api("POST","/voice/try",{"text":"Hello"})["job_id"]
        while (j:=api("GET",f"/status/{jid}"))["status"]=="running" or j["active"]: time.sleep(0.05)
        engines.watching.clear(); P.g_voice=real; return j["status"]
    def fails(*a,**k): raise RuntimeError("no voice")
    assert ended(real)=="done" and not made.exists() and ended(fails)=="error" and not made.exists()
    a=api("GET","/disk"); (OUT/f"{fid}_x.mp4").write_bytes(b"x"*5000); (OUT/"try_x.wav").write_bytes(b"x"*300); b=api("GET","/disk")
    assert b["films"]-a["films"]==5000 and b["other"]-a["other"]==300 and b["count"]==len(api("GET","/films")["items"]) and b["free"]>0, (a,b)
    (OUT/"try_x.wav").unlink()
    # what is deleted can be brought back, all of it or nothing; for good only when the user says so, or after a month
    api("DELETE","/deleted"); files=lambda d: {f.name:f.read_bytes() for f in d.glob(f"{fid}*")}; was=files(OUT); bin=OUT.with_name("deleted"); api("POST",f"/deleted/{fid}/restore",{},fail=404); assert len(was)==2
    if os.name=="nt":  # elsewhere a file that is open can be moved
        with (OUT/f"{fid}_x.mp4").open("rb"): api("DELETE",f"/item/{fid}",fail=409)
        assert files(OUT)==was and api("GET","/deleted")["items"]==[]
    assert api("DELETE",f"/item/{fid}")["ok"] and not files(OUT) and fid not in [f["fid"] for f in api("GET","/films")["items"]]
    x,=api("GET","/deleted")["items"]; assert (x["id"],x["kind"],x["mode"])==(fid,"film","film") and x["size"]==sum(map(len,was.values()))==api("GET","/disk")["deleted"], x
    api("POST",f"/deleted/{fid}/restore",{}); assert files(OUT)==was and api("GET",f"/film/{fid}")["fid"]==fid and not list(bin.iterdir())
    api("POST","/deleted/..%5Cout/restore",{},fail=404); assert api("DELETE",f"/item/{fid}")["ok"]; trash.empty(trash.KEEP); assert (bin/fid).is_dir()
    for x in ("0"*12,"..%5Cout"): api("DELETE",f"/deleted/{x}",fail=404)
    other=bin/("1"*12); other.mkdir(); (other/"x.mp4").write_bytes(b"x"); assert api("DELETE","/deleted/"+"1"*12)["ok"] and not other.exists() and (bin/fid).is_dir()  # one thing for good, the others stay
    if os.name=="nt":
        with next((bin/fid).iterdir()).open("rb"): api("DELETE",f"/deleted/{fid}",fail=409)
    os.utime(bin/fid,(0,time.time()-31*86400)); trash.empty(trash.KEEP); assert not (bin/fid).exists() and api("DELETE","/deleted")["ok"] and api("GET","/disk")["deleted"]==0

def test_motion():
    """What moves goes to the video model alone; the picture is drawn from the description, and stays when only the movement changes."""
    v=api("POST","/film",{"synopsis":"robot","settings":{"fmt":"Custom","cw":64,"ch":64,"music":False,"narrate":False,"sfx":False}}); v=run(wait(v["fid"])); first=[x[0] for x in ASKED]; assert len(first)==3 and all("ink" in x and x.endswith("highly detailed") for x in first), ASKED
    s=v["scenes"]; s[2]["action"]="The petals open"; pic=s[2]["image"]; v=edit(v,scenes=s); assert states(v)==["ok","ok","stale"] and v["scenes"][2]["image"]==pic, v
    v=run(v); assert [x[0] for x in ASKED]==[config.MOTION_EN["static"]+" The petals open."] and "image" not in CALLS and states(v)==["ok"]*3, (ASKED,CALLS)
    # another description: the words are kept and not used; the user says they fit, or takes the description back
    s=v["scenes"]; s[2]["visual"]="a tree"; v=edit(v,scenes=s); assert v["scenes"][2]["acted"]=="a flower" and v["scenes"][2]["action"]=="The petals open"
    s=v["scenes"]; s[2]["visual"]="a flower"; v=edit(v,scenes=s); assert states(v)==["ok"]*3 and v["scenes"][2]["image"]==pic, v
    s=v["scenes"]; s[2]["visual"]="a tree"; v=run(edit(v,scenes=s)); assert "a tree" in ASKED[0][0] and "petals" not in ASKED[0][0], ASKED
    s=v["scenes"]; s[2]["fits"]=True; v=edit(v,scenes=s); assert states(v)[2]=="stale" and "acted" not in v["scenes"][2]; v=run(v); assert "The petals open" in ASKED[0][0] and "a tree" not in ASKED[0][0], ASKED
    assert api("DELETE",f"/item/{v['fid']}")["ok"]

def test_match():
    """Colours are matched in new films, and films from before stay as they were."""
    v=api("POST","/film",{"blank":True,"settings":{"fmt":"Custom","cw":64,"ch":64,"music":False,"narrate":False}}); fid=v["fid"]; up=f"/film/{fid}/upload"; assert v["settings"]["match"]
    grey=lambda y: media(f"m{y}.mp4","-f","lavfi","-i",f"nullsrc=s=64x64:d=2:r=24,geq=lum={y}:cb=128:cr=128","-pix_fmt","yuv420p")
    send(up,grey(90)); v=run(send(up,grey(110))); at=lambda v,t: P.frame_at(OUT/v["file"],t,TMP/"g.ppm").read_bytes()[-1]; step=lambda v: at(v,3)-at(v,1)
    long=sum(s["takes"][0]["sec"] for s in v["scenes"])-1/24
    assert v["status"]=="done" and 2<step(v)<18 and abs(P.ff_dur(OUT/v["file"])-long)<0.03, (step(v),P.ff_dur(OUT/v["file"]),v)
    assert edit(v,settings={"match_by":999})["settings"]["match_by"]==100; api("POST",f"/film/{fid}",{"settings":{"match_by":"x"}},fail=400)
    v=run(edit(v,settings={"match":False})); assert v["status"]=="done" and step(v)>20, step(v)
    rgb=lambda v: list(P.frame_at(OUT/v["file"],1,TMP/"g.ppm").read_bytes()[-3:]); a,_,b=rgb(v); assert abs(a-b)<6 and v["settings"]["finish"]=="natural"      # the look of the whole film: nothing is rendered for it, and text is not needed
    v=edit(v,settings={"finish":"vintage"}); assert v["status"]=="changed" and states(v)==["ok"]*2; v=run(v); a,_,b=rgb(v); assert v["status"]=="done" and a-b>12 and not clips(), (a,b)
    v=run(edit(v,settings={"finish":"none","title_text":"Hello"})); a,_,b=rgb(v); assert v["status"]=="done" and abs(a-b)<6, (a,b); v=run(edit(v,settings={"title_text":""}))
    v=edit(v,settings={"match":True}); assert v["status"]=="changed"; s=v["scenes"]; s[0]["light"],s[1]["light"]="moonlight","overcast"; v=run(edit(v,scenes=s)); assert step(v)>20, step(v)      # two lights
    v=edit(v,settings={"match":False}); v=run(v); p=OUT/f"{fid}.job.json"; m=json.loads(p.read_text()); del m["settings"]["match"],m["settings"]["match_by"]; p.write_text(json.dumps(m))
    v=api("GET",f"/film/{fid}"); assert v["status"]=="done" and v["settings"]["match"] is False, v
    assert api("DELETE",f"/item/{fid}")["ok"]

def test_same():
    """Who and what is seen in several scenes is compared after a render, or when asked; the user decides what happens."""
    HAVE.add("references"); looked=[]; given=[]; answer=[None]; real=reviewer.notes,reviewer.compare
    reviewer.notes=lambda pic,more=False: looked.append(Path(pic).name) or [{"kind":"object","what":"robot","looks":"tin","clear":True}]
    reviewer.compare=lambda scenes,cast=(),more=False: given.append((scenes,cast)) or answer[0]
    thing=lambda *states: [{"name":"the robot","kind":"object","look":"a tin robot","scenes":[{"scene":i,"noted":f"robot: tin {i}","clash":"red instead of blue" if s=="other" else "","state":s} for i,s in enumerate(states)]}]
    flags=lambda v: [q["state"] for q in v["same"]["things"][0]["scenes"]]
    try:
        v=api("POST","/film",{"synopsis":"robot","settings":{"fmt":"Custom","cw":64,"ch":64,"music":False,"narrate":False,"sfx":False}}); v=wait(v["fid"]) if v["status"]=="running" else v; fid=v["fid"]; assert v["same"] is None, v
        api("POST",f"/film/{fid}/render",{"what":"same"},fail=400); api("POST",f"/film/{fid}/render",{"what":"alike","text":"the robot"},fail=400)
        v=run(v); assert v["status"]=="done" and v["same"] is None and len(looked)==3 and len(given)==1, (v["same"],looked,given)    # nobody answered after a render: no error, no answer
        answer[0]=thing("same","same","other"); v=run(v,"same"); assert flags(v)==["same","same","other"] and v["same"]["fresh"] and len(looked)==3 and v["status"]=="done" and not clips(), (v["same"],looked)   # the notes were kept, nothing is rendered
        assert given[-1][0][0][2]==str(OUT/v["scenes"][0]["takes"][0]["thumb"]) and v["same"]["things"][0]["scenes"][2]["clash"]=="red instead of blue", given[-1]
        n=len(given); v=run(v); assert len(given)==n, given                                                          # nothing new to compare
        s=v["scenes"]; s[2]["fine"]=True; v=edit(v,scenes=s); assert flags(v)==["same","same","fine"] and v["status"]=="done", v["same"]
        # a new take: what was said about the old one is gone, it is compared again and only it is looked at
        v=run(v,"take",v["scenes"][2]["id"]); assert flags(v)==["same","same","other"] and len(looked)==4 and len(given)==n+1 and v["same"]["fresh"], (v["same"],looked)
        # one look: into the cast with a picture from the scene that is right, and only the other one is made again
        a,b,c=(s["id"] for s in v["scenes"]); api("POST",f"/film/{fid}/render",{"what":"alike","scene":c,"text":"the robot"},fail=400); v=run(v,"alike",a,"the robot"); m,=v["cast"]
        assert (m["name"],m["kind"],m["look"])==("the robot","object","tin 0") and m["image"] and states(v)==["ok","ok","stale"] and all(s["cast"]==[m["id"]] for s in v["scenes"]) and v["same"]["things"][0]["id"]==m["id"] and not v["same"]["fresh"], v
        answer[0]=thing("same","same","same"); v=run(v); assert len(clips())==1 and flags(v)==["same"]*3 and given[-1][1]==[("the robot","object","tin 0")] and v["status"]=="done", (CALLS,v["same"])
        # already in the cast: nothing is drawn, it is only made again
        answer[0]=thing("same","same","other"); v=run(v,"same"); v=run(v,"alike",a,"the robot"); assert len(v["cast"])==1 and states(v)==["ok","ok","stale"] and not CALLS, (CALLS,states(v))
        # the picture in the library counts: a film that has another one takes it, and every scene that shows it is made again
        answer[0]=thing("other","same","other"); v=run(v); render={"what":"alike","text":"the robot"}; api("POST",f"/film/{fid}/render",render,fail=404); ctx=film.load(fid); library.from_film(ctx,m["id"]); film.save(ctx)
        api("POST",f"/film/{fid}/render",render); v=wait(fid); assert states(v)==["stale","ok","stale"] and v["cast"][0]["base"]==v["cast"][0]["image"], states(v)
        answer[0]=thing("same","same","other"); v=run(v); (OUT/v["cast"][0]["image"]).write_bytes(b"retouched"); api("POST",f"/film/{fid}/render",render); v=wait(fid); assert states(v)==["stale"]*3 and (OUT/v["cast"][0]["image"]).read_bytes()!=b"retouched", states(v)
        v=run(v); v=run(v,"alike",a,"the robot"); assert states(v)==["ok","ok","stale"], states(v)
        # off, or by hand without an answer; a scene that is removed leaves the rows
        answer[0]=None; n=len(given); v=run(edit(v,settings={"qc_check":False})); assert len(given)==n, given
        api("POST",f"/film/{fid}/render",{"what":"same"}); v=wait(fid,ok=False); assert "Ollama" in v["error"] and flags(v)==["same","same"], v
        v=edit(v,scenes=v["scenes"][1:]); assert v["same"]["things"]==[], v["same"]
        assert api("DELETE",f"/item/{fid}")["ok"]
    finally: reviewer.notes,reviewer.compare=real; HAVE.discard("references")

def test_quick():
    """Quick create with more to choose: a voice, a talking photo, a picture from pictures."""
    HAVE.update(("references","lips")); photo=media("own.jpg","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1")
    def quick(data,fail=None,topic="a dog",**f):
        CALLS.clear(); ASKED.clear(); r=send("/generate",data,fail,topic=topic,fmt="Custom",cw=64,ch=64,**f)
        while r and ((j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running" or list(OUT.glob(f"{r['job_id']}_*"))): time.sleep(0.05)
        return r and (j["error"] or j["result"])
    HOW={"instruct":"female, low pitch","speed":0.8,"effect_preset":"","seed":0}
    out=quick(None,kind="voice",instruct="female, low pitch",speed=0.8,how=" sad "); assert out.endswith(".wav") and ASKED==[("a dog",{**HOW,"how":"sad"})], (out,ASKED)
    # the result knows what was asked for, so that the page can ask again, and a sound can be drawn
    g=api("GET","/gallery")["items"][0]; assert g["file"]==out and g["kind"]=="voice" and g["title"]=="a dog" and g["at"]>0, g
    assert {k:g["asked"][k] for k in ("topic","how","speed","cw","files")}=={"topic":"a dog","how":" sad ","speed":0.8,"cw":64,"files":False} and "voicetext" not in g["asked"], g
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/wave/{out}") as r: drawn=r.read().decode(); assert r.headers["Content-Type"]=="image/svg+xml" and drawn.count("M")==90, drawn[:300]
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/wave/{out}?n=30&c=7ed491") as r: drawn=r.read().decode(); assert drawn.count("M")==30 and "#7ed491" in drawn, drawn[:300]
    api("GET",f"/wave/{out}?c=x%22",fail=422)
    note=OUT/(out[:12]+".json"); note.unlink(); g=api("GET","/gallery")["items"][0]; assert (g["kind"],g["title"],g["asked"])==("voice","",None), g  # made before notes were kept
    # a name of the user's own: also for what has no note, and it keeps its place in the list
    name=lambda id,title,fail=None: api("POST",f"/item/{id}/name",{"title":title},fail=fail); item=lambda f: next(g for g in api("GET","/gallery")["items"] if g["file"]==f)
    assert name(out[:12],"  My \n dog ")=={"title":"My dog"}; h=item(out); assert (h["title"],h["named"],h["asked"],h["kind"],h["at"])==("My dog",True,None,"voice",g["at"]), h
    long="a dog that runs along the beach in the evening while the sun goes down behind the hills"; two=quick(None,topic=long,kind="voice"); g=item(two); assert g["title"]=="a dog that runs along the beach in the evening while the…" and g["asked"]["topic"]==long, g
    g=item(quick(None,topic=long,kind="voice",take=2)); assert g["title"].endswith("while the… (2)") and "take" not in g["asked"], g
    name(two[:12],"Beach"); g=item(two); assert g["title"]=="Beach" and g["asked"]["topic"]==long; (OUT/(two[:12]+".json")).write_text(json.dumps({"title":long})); name(two[:12],"Beach"); assert item(two)["asked"]=={"topic":long}, item(two)
    # favourites, several things in one zip, and what has no copy
    fav=lambda ids,on=True,fail=None: api("POST","/favourites",{"ids":ids,"on":on},fail=fail); assert not item(out)["starred"]; fav([out[:12],two[:12]]); fav([two[:12]],False); assert item(out)["starred"] and not item(two)["starred"]; fav(["../x"],True,400)
    (config.DATA/"favourites.json").write_text("{"); assert not item(out)["starred"]; name(two[:12],"My dog")
    # projects: a name that things share. Another case is the same project, a copy goes along, and it is gone with the last thing in it
    into=lambda ids,name,fail=None: api("POST","/projects",{"ids":ids,"name":name},fail=fail); assert item(out)["project"]=="" and into([out[:12],two[:12]]," Spring \n 2027 ")=={"name":"Spring 2027"}==into([two[:12]],"spring 2027"); assert item(two)["project"]=="Spring 2027"
    into([two[:12]],"Demirci"); api("POST","/projects/name",{"was":"Spring 2027","name":"İlkbahar"}); assert (item(out)["project"],item(two)["project"])==("İlkbahar","Demirci"); into([out[:12]],""); assert item(out)["project"]=="" and [*projects.all_().values()]==["Demirci"]
    into([out[:12]],"Demirci"); gone=api("DELETE","/projects?name=Demirci")["ids"]; assert sorted(gone)==sorted([out[:12],two[:12]]) and projects.all_()=={} and item(out)["project"]=="" and api("DELETE","/projects?name=Demirci")=={"ids":[],"was":None}; into([two[:12]],"Demirci")
    into(["../x"],"a",400); api("POST","/projects/name",{"was":"Demirci","name":" "},fail=400); projects.follow(two[:12],"f"*12); projects.follow("a"*12,"b"*12); assert projects.all_()=={two[:12]:"Demirci","f"*12:"Demirci"}; (config.DATA/"projects.json").write_text("["); assert item(two)["project"]==""
    side=OUT/f"{out[:12]}.cut.png"; side.write_bytes(b"x")  # what lies beside a result is not the result
    zipped=lambda ids: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/works.zip?ids={ids}"); z=zipfile.ZipFile(io.BytesIO(zipped(f"{out[:12]},{two[:12]},{'0'*12}").read())); n=z.namelist(); assert len(n)==2 and n[0]=="My dog.wav" and n[1]!=n[0] and z.read(n[0])==(OUT/out).read_bytes(), n; side.unlink()
    for ids,code in (("0"*12,404),("../x",400),("",400)):
        try: zipped(ids); assert False, ids
        except urllib.error.HTTPError as e: assert e.code==code, (ids,e.code)
    api("POST",f"/item/{out[:12]}/copy",{},fail=400); api("POST",f"/item/{'0'*12}/copy",{},fail=404); name(two[:12],"Beach")
    name(out[:12]," ",400); name("../x","a",404); name("xyz","a",400); name("0"*12,"a",404)
    f=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64}})["fid"]; m=film.manifest(f); os.utime(m,(1e9,1e9)); name(f,"Robot"); v=api("GET","/film/"+f); assert v["title"]=="Robot" and v["scenes"] and m.stat().st_mtime==1e9, v
    out=quick(photo,kind="video",voicetext="Hello you.",lips=True,seconds=2,fps=60,shot="Close-up"); assert CALLS[1][0]=="talk" and "60 fps" in probe(out) and " Audio:" in probe(out), (out,CALLS)
    look,words=next(iter(config.LOOKS.items())); out=quick(None,kind="image",refs=[photo,photo],look=look); assert CALLS==["klein"] and len(ASKED[0][1])==2 and ASKED[0][0].startswith(words) and out.endswith(".png"), (out,CALLS,ASKED)
    assert next(g for g in api("GET","/gallery")["items"] if g["file"]==out)["asked"]["files"] is True; api("GET",f"/wave/{out}",fail=404); api("GET","/wave/none.flac",fail=404)
    quick(None,400,kind="video",upscale="4K",detail=True); HAVE.add("detail"); CALLS.clear(); s=quick(None,kind="video",seconds=1,upscale="1080p",detail=True); assert "large" in CALLS and min(P.ff_size(OUT/s))==1080, s
    movie=media("quick.mp4","-f","lavfi","-i","testsrc=s=64x64:d=1:r=24","-pix_fmt","yuv420p"); quick(movie,400,kind="video",restyle=True); HAVE.add("change"); quick(photo,400,kind="video",restyle=True); quick(None,400,kind="video",restyle=True)
    out=quick(movie,kind="video",restyle=True,refs=[photo],look=look); assert CALLS==["change"] and ASKED[0][0]==f"a dog. Give the whole video this look: {words}" and len(ASKED[0][1])==1 and out.endswith(".mp4"), (out,CALLS,ASKED)
    # a picture without its background: a new one, or the user's own as it is. The old background does not stay in the soft edge.
    a=np.clip((np.arange(200)-60)/20,0,1)[None,:,None].repeat(200,0); red,green=np.array([0,0,255]),np.array([0,255,0])
    img=np.dstack([a*red+(1-a)*green,a*255]).round().astype(np.uint8); c=P.own_colours(img); assert (c[...,3]==img[...,3]).all() and not c[:,:60].any() and c[:,61:,1].max()<40 and c[:,61:,2].min()>200, c[100,60:80]
    quick(photo,400,kind="image",cutout=True); HAVE.add("cutout"); real=P.comfy_run; graphs=[]
    def cut(g): graphs.append(g); f=TMP/"cut.png"; cv2.imencode(".png",img)[1].tofile(f); return f
    P.comfy_run=cut; out=quick(photo,topic=" ",kind="image",cutout=True); assert not CALLS and len(graphs)==1 and out.endswith(".png") and cv2.imread(str(OUT/out),cv2.IMREAD_UNCHANGED).shape==(200,200,4), (out,CALLS)
    g=next(g for g in api("GET","/gallery")["items"] if g["file"]==out); assert g["title"]=="mine" and g["asked"]["cutout"] is True, g
    out=quick(None,kind="image",refs=[photo],cutout=True); assert CALLS==["klein"] and len(graphs)==2 and next(g for g in api("GET","/gallery")["items"] if g["file"]==out)["title"]=="a dog", (out,CALLS)
    for seen in ({"a":.9,"b":.1},{"a":.2,"b":.8}):  # one model keeps only the print on the cup, the other the cup
        see=lambda k: seen[k] if k in seen else min(1,max(0,see(n["destination"][0])+{"add":1,"subtract":-1}[n["operation"]]*see(n["source"][0]))) if (n:=graphs[0][k]["inputs"]) else 0
        assert abs(see(graphs[0]["n"]["inputs"]["mask"][0])-max(seen.values()))<1e-9, seen
    for bad in ({"kind":"image"},{"kind":"image","cutout":True},{"kind":"video","cutout":True},{"kind":"voice"}): quick(None,422,topic=" ",**bad)
    quick(photo,422,topic="",kind="image"); img[...,3]=9; assert "found nothing" in quick(photo,topic="",kind="image",cutout=True); P.comfy_run=real
    # what lies hidden under clear ground is never shown to a model; a logo keeps its clear ground
    hid=TMP/"hid.png"; cv2.imencode(".png",np.full((40,40,4),(0,0,255,0),np.uint8))[1].tofile(hid)
    assert cv2.imread(str(P.own_photo(hid,TMP/"w.png")),cv2.IMREAD_UNCHANGED).min()>250 and cv2.imread(str(P.own_photo(hid,TMP/"w.png",clear=True)),cv2.IMREAD_UNCHANGED).shape[2]==4
    # said now, not after a wait; and what fails in the middle leaves nothing behind that a list could show
    quick(None,400,kind="film"); have=P.image_models
    def none(lora=""): raise RuntimeError("No picture model is installed yet.")
    P.image_models=none; quick(None,400,kind="image"); quick(None,400,kind="video"); quick(photo,kind="video",seconds=1); P.image_models=have
    big=P.upscale_video; before={f.name for f in OUT.iterdir()}
    def half(src,out,short): out.write_bytes(b"half a film"); raise RuntimeError("The disk is full.")
    P.upscale_video=half; assert "disk is full" in quick(photo,kind="video",seconds=1,upscale="1080p"); P.upscale_video=big; assert {f.name for f in OUT.iterdir()}==before, {f.name for f in OUT.iterdir()}-before
    quick(None,400,kind="image",refs=[b"nothing"]); quick(None,400,kind="video",fps=7); quick(None,400,kind="voice",effect="evil"); assert not list(OUT.glob("*_upload")); HAVE.clear()

def test_migrate():
    """A manifest from before film projects, with a scene that was redone but never reached the film."""
    fid="0123456789ab"; mk=lambda name: P.ff("-f","lavfi","-i","testsrc=s=64x64:d=2","-pix_fmt","yuv420p",OUT/name)
    for name in ("scene0","scene1"): mk(f"{fid}_{name}.mp4")
    mk(f"{fid}.mp4"); time.sleep(0.1); mk(f"{fid}_scene1r1.mp4")
    sc=lambda i,clip: {"visual":f"v{i}","prompt":f"ink, v{i}, {film.OLD_MOTION['orbit']}","planned_sec":4,"narration":"","clip":clip}
    (OUT/f"{fid}.job.json").write_text(json.dumps({"fid":fid,"synopsis":"old film","w":64,"h":64,"scenes":[sc(0,f"{fid}_scene0.mp4"),sc(1,f"{fid}_scene1r1.mp4"),sc(2,None)],
        "qc":[{"scene":1,"match":80,"depicts":"d","issues":"none"},{"scene":2,"match":None}]}))
    v=api("GET",f"/film/{fid}"); a,b,c=v["scenes"]
    assert v["status"]=="changed" and v["file"] and v["style"]=="ink" and (a["visual"],a["motion"],a["takes"][0]["qc"]["match"])==("v0","orbit",80), v
    assert [len(x["takes"]) for x in v["scenes"]]==[1,2,0] and b["take"]==1 and not b["broken"] and c["state"]=="new", v

def test_called(): assert [film.called(x) for x in (" A  child ","word "*13,"x"*70,"")]==["A child"," ".join(["word"]*12)+"…","x"*60+"…",""]
def test_cut_title():
    """A film from before keeps its title, unless that was cut inside a word."""
    s="A young child on a midnight harbor pier witnesses a cosmic opera of light."; t=lambda title,text=s: film.complete({"title":title,"synopsis":text,"settings":{},"scenes":[]})["title"]
    assert t(s[:60])=="A young child on a midnight harbor pier witnesses a cosmic…" and t("My film")=="My film" and t(s[:60],s[:60])==s[:60] and t(s[:60],"Another story")==s[:60]

def test_talk():
    """People who answer each other in one scene: every line in the voice of who says it, recorded once, under the picture while it is heard."""
    HAVE.update(("references","lips")); real=planner.plan_film
    plan={"style":"ink","cast":[{"name":"Mara","look":"an old woman"},{"name":"Tom","look":"a young man"}],"scenes":[
        {"visual":"They sit at a table","seconds":4,"cast":["Mara"],"speaker":"Mara","narration":"Where were you?","replies":[{"speaker":"tom","narration":"At the harbour.","how":"whispering"},{"speaker":"Mara","narration":"  "},{"speaker":"Mara","narration":"All the night?"},"junk"]},
        {"visual":"dust","seconds":2,"narration":"Nobody knew."}]}
    planner.plan_film=lambda *a,**k: planner.normalize_plan(plan); v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64,"dialogue":True,"qc_check":False}}); planner.plan_film=real
    mara,tom=(c["id"] for c in v["cast"]); s=v["scenes"][0]; said=lambda: [x[0] for x in ASKED if isinstance(x[1],dict) and x[0].endswith((".","?")) and len(x[0])<20]; narr=lambda: film.load(v["fid"])["scenes"][0]["narr"]
    assert sorted(s["cast"])==sorted((mara,tom)) and [(r["speaker"],r["narration"],r["how"]) for r in s["replies"]]==[(tom,"At the harbour.","whispering"),(mara,"All the night?","")] and not s["talks"], s
    LIKE.clear(); v=run(v); assert v["status"]=="done" and "talk" not in [c[0] for c in CALLS] and said()==["Nobody knew.","Where were you?","All the night?","At the harbour."], (CALLS,ASKED)
    n=narr(); a,b,c=n["parts"]; assert LIKE==[None,v["teller"],None,a["wav"],None], LIKE  # first a voice is made for the narrator; her second line copies her first one; Tom has not spoken yet
    assert [p["at"] for p in n["parts"]]==[0,round(a["sec"]+film.ANSWER,3),round(a["sec"]+b["sec"]+2*film.ANSWER,3)] and abs(n["sec"]-c["at"]-c["sec"])<.05 and v["scenes"][0]["line"]["parts"][1]=={"at":b["at"],"sec":b["sec"],"wav":b["wav"]}, n
    assert loud(n["wav"],b["at"]-.25,b["at"]-.1)<-60<-30<loud(n["wav"],b["at"]+.1,b["at"]+b["sec"]-.1), n
    lines=film.load(v["fid"])["said"]; at=lines[0][0]; assert [x[2] for x in lines]==["Where were you?","At the harbour.","All the night?","Nobody knew."] and all(abs(x[0]-at-p["at"])<.03 and abs(x[1]-p["sec"])<.03 for x,p in zip(lines,n["parts"])), lines
    # only the line that changed is said again
    s=v["scenes"]; s[0]["replies"][1]["narration"]="The whole night?"; v=edit(v,scenes=s); assert v["status"]=="changed" and states(v)==["ok","ok"] and not v["scenes"][0]["line"]["fresh"], v
    v=run(v); assert said()==["The whole night?"] and v["status"]=="done" and not any((OUT/f).exists() for f in (n["wav"],c["wav"])) and all((OUT/f).is_file() for f in (a["wav"],b["wav"],b["plain"],narr()["wav"])), ASKED
    # without the answers the first line is still there, and her lips move again
    s=v["scenes"]; s[0]["replies"]=[]; v=run(edit(v,scenes=s,settings={"captions":"","sfx":False})); assert not said() and narr()["wav"]==a["wav"] and v["scenes"][0]["talks"] and "talk" in [c[0] for c in CALLS] and not (OUT/b["wav"]).exists(), (ASKED,narr())
    # a copy has files of its own; who leaves the cast leaves the answers
    s=v["scenes"]; s[0]["replies"]=[{"speaker":tom,"narration":"No.","how":""}]; v=run(edit(v,scenes=s),"voice",s[0]["id"]); s=v["scenes"]; v=edit(v,scenes=[*s,{**s[0],"id":"abc123","like":s[0]["id"]}])
    x,_,y=film.load(v["fid"])["scenes"]; files=lambda s: {n["wav"] for n in film.recorded(s)}; assert len(files(x))==len(files(y))==3 and not files(x)&files(y) and all((OUT/f).is_file() for f in files(y)), (x,y)
    v=edit(v,cast=[c for c in v["cast"] if c["id"]!=tom]); assert v["scenes"][0]["replies"][0]["speaker"]=="" and not v["scenes"][0]["line"]["fresh"], v

def test_again():
    """"Say it again" says it again: the same words, another recording, and nothing else is made anew, however long the new one is."""
    v=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False,"qc_check":False}}); fid=v["fid"]; v=run(wait(fid)); a=v["scenes"][0]; assert v["status"]=="done"
    v=run(v,"voice",a["id"]); b=v["scenes"][0]; assert CALLS==["voice"] and b["line"]["wav"]!=a["line"]["wav"] and b["line"]["fresh"] and LIKE[-1]==v["teller"] and v["status"]=="changed", (CALLS,LIKE,v["status"])
    v=run(v); assert not CALLS and v["status"]=="done" and v["scenes"][0]["takes"]==a["takes"], CALLS
    # one that comes out longer than the clip is said a little faster: the picture is not made again for it
    say=P.g_voice; sec=v["scenes"][0]["takes"][0]["sec"]
    def slowly(*x, **k): f=say(*x,**k); g=f.with_suffix(".slow.wav"); P.ff("-f","lavfi","-i",f"sine=duration={sec+.6}",g); os.replace(g,f); return f
    P.g_voice=slowly; v=run(v,"voice",a["id"]); P.g_voice=say; assert sec-.1<v["scenes"][0]["line"]["sec"]<=sec, v["scenes"][0]["line"]
    v=run(v); assert not clips() and "image" not in CALLS and v["status"]=="done" and len(v["scenes"][0]["takes"])==1, CALLS
    # people who answer each other: all of them
    s=v["scenes"]; s[0]["replies"]=[{"speaker":"","narration":"Who is there?","how":""}]; v=run(edit(v,scenes=s),"voice",a["id"]); assert CALLS==["voice"], CALLS  # the line that is new
    was={n["wav"] for n in film.recorded(film.load(fid)["scenes"][0])}; v=run(v,"voice",a["id"]); now=film.recorded(film.load(fid)["scenes"][0]); assert CALLS==["voice"]*2 and len(now)==3 and not was&{n["wav"] for n in now} and v["scenes"][0]["line"]["fresh"], CALLS
    # a character without a voice of their own keeps the first one: said again and again it is no copy of a copy
    s=v["scenes"]; s[0].update(replies=[],speaker="abcabc",lips=False); v=run(edit(v,cast=[{"id":"abcabc","kind":"person","name":"Mara","look":"an old woman"}],scenes=s),"voice",a["id"]); one=v["scenes"][0]["line"]["wav"]; LIKE.clear()
    for _ in range(3): v=run(v,"voice",a["id"])
    assert LIKE==[one]*3 and (OUT/one).is_file() and v["scenes"][0]["line"]["wav"]!=one, (one,LIKE)
    # that first one may be another line's: its words go with it, also when that line is deleted
    s=v["scenes"]; s[0].update(narration="Come in.",replies=[{"speaker":"abcabc","narration":"Sit down.","how":""}]); v=run(edit(v,scenes=s),"voice",a["id"]); one=v["scenes"][0]["line"]["parts"][0]["wav"]; v=run(v,"voice",a["id"]); x,y=film.load(fid)["scenes"][0]["narr"]["parts"]
    assert x["plain"]==y["plain"]==one and x["said"]==y["said"]=="Come in.", (one,x,y)
    s=v["scenes"]; s[0].update(narration="Sit down.",replies=[]); v=run(edit(v,scenes=s),"voice",a["id"]); assert not CALLS, "that line has its recording"
    LIKE.clear(); v=run(v,"voice",a["id"]); n=film.load(fid)["scenes"][0]["narr"]; assert LIKE==[one] and n["said"]==x["said"] and all(m.get("words",x["said"])==x["said"] for _,m in ASKED), (LIKE,n,ASKED)
    # stopped or failed: the recording from before stays
    P.g_voice=lambda *x,**k: 1/0; api("POST",f"/film/{fid}/render",{"what":"voice","scene":a["id"]}); w=wait(fid,ok=False); P.g_voice=say; assert w["error"] and w["scenes"][0]["line"]==v["scenes"][0]["line"] and (OUT/w["scenes"][0]["line"]["wav"]).is_file(), w

def test_versions():
    """What was said before stays: each line can go back to an earlier recording, alone, and nothing is made for it."""
    v=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False,"qc_check":False}}); fid=v["fid"]; v=wait(fid); s=v["scenes"][:1]
    s[0].update(narration="Hello.",replies=[{"speaker":"","narration":"Who is there?","how":""}]); v=run(edit(v,scenes=s)); one=s[0]["id"]; takes=v["scenes"][0]["takes"]
    line=lambda: v["scenes"][0]["line"]; now=lambda: [p["wav"] for p in line()["parts"]]; has=lambda: [[x["wav"] for x in l] for l in line()["versions"]]
    use=lambda v,wavs: edit(v,scenes=[{**v["scenes"][0],"spoken":wavs}]); a,b=now(); assert has()==[[a],[b]] and "voices" not in v["scenes"][0], line()
    # one line of a conversation, said again alone
    say=lambda n: run(v,"voice",one,text=n); v=say("1"); c=now()[1]; assert CALLS==["voice"] and now()==[a,c]!=[a,b] and has()==[[a],[b,c]] and v["status"]=="changed", (CALLS,line())
    for bad in ("2","-1","x"): api("POST",f"/film/{fid}/render",{"what":"voice","scene":one,"text":bad},400)
    CALLS.clear(); v=use(v,[a,b]); assert now()==[a,b] and has()==[[a],[b,c]] and not CALLS and v["status"]=="done" and (OUT/line()["wav"]).is_file(), v["status"]  # the film has just this
    v=use(v,[a,c]); mix=line()["wav"]; assert v["status"]=="changed" and v["scenes"][0]["takes"]==takes
    for bad in ([a],[b,c],[a,"other.wav"],[a,None],[a,c]): v=use(v,bad); assert line()["wav"]==mix, bad
    v=run(v); assert not CALLS and v["status"]=="done"; v=use(use(v,[a,b]),[a,c]); assert v["status"]=="done", "the same recordings in another file are the same film"
    # undo brings the choice back, and no version is lost
    was=api("POST",f"/film/{fid}/render",{"what":"voice","scene":one})["was"]; v=wait(fid); d=now(); assert has()==[[a,d[0]],[b,c,d[1]]] and not {a,c}&set(d), line()
    v=api("POST",f"/film/{fid}/back",{"to":was}); assert now()==[a,c] and has()==[[a,d[0]],[b,c,d[1]]] and (OUT/line()["wav"]).is_file(), line()
    # a line too long for the picture is not offered; only the last ones stay; other words begin anew, and the other line keeps its own
    x=film.load(fid); x["scenes"][0]["voices"].append({**x["scenes"][0]["voices"][0],"wav":f"{fid}_long_voice.wav","sec":60}); P.ff("-f","lavfi","-i","sine=duration=60",OUT/f"{fid}_long_voice.wav"); film.save(x); v=api("GET",f"/film/{fid}"); assert len(has()[0])==2, has()
    for _ in range(film.VERSIONS): v=say("1")
    assert len(has()[1])==film.VERSIONS and not (OUT/b).exists() and not (OUT/c).exists() and has()[0]==[a,d[0]], has()
    old=has()[1]; s=v["scenes"]; s[0]["replies"][0]["narration"]="Who are you?"; v=edit(v,scenes=s); assert not line()["fresh"] and not line()["versions"]; v=run(v,"voice",one); assert has()[0]==[a,d[0]] and len(has()[1])==1 and not any((OUT/x).exists() for x in old), has()
    # a copy of the scene has files of its own
    v=edit(v,scenes=[v["scenes"][0],{**v["scenes"][0],"id":"","like":one}]); x=film.load(fid)["scenes"]; files=[{n["wav"] for n in film.recorded(k)} for k in x]; assert not files[0]&files[1] and "voices" not in x[1]
    # and so has a copy of the film: every version goes with it
    v=api("POST",f"/film/{fid}/copy",{}); new=[w for l in has() for w in l]; assert [len(l) for l in has()]==[2,1] and all(w.startswith(v["fid"]) and (OUT/w).is_file() for w in new), new

def test_small():
    """A film with a voice and music is made with nothing but what "For my first film" on the Setup page gets."""
    real=models.hardware; made=[]
    def stop(graph,**k): made.append(graph); raise InterruptedError
    for gb in (6,16):
        models.hardware=lambda: {"gpu":"card","vram":gb*models.GB,"ram":32*models.GB}; sets={s["id"]:s for s in models.installed()["sets"] if s["first"]}
        assert {"video","speech","picture" if gb==16 else "references"}<=set(sets) and ("music" in sets)==(gb==16) and len(sets)==(4 if gb==16 else 3), (gb,set(sets))
    models.hardware=real; has,run_,at=models.has,P.comfy_run,P.MODELS; models.has=lambda sid: sid in sets; files={f["file"] for s in sets.values() for f in s["files"]}
    try:
        v=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64}}); s=v["scenes"]; s[0]["ending"]="It waves"
        v=run(edit(v,scenes=s,cast=[{"name":"Rob","kind":"person","look":"a robot"}])); s=v["scenes"]
        v=run(edit(v,scenes=[{**s[0],"cast":[v["cast"][0]["id"]],"speaker":v["cast"][0]["id"],"lips":True,"visual":"a robot, near"},*s[1:]]))
        assert v["status"]=="done" and v["file"] and {c if isinstance(c,str) else c[0] for c in CALLS}<={"image","clip","voice","music"}, CALLS
        P.comfy_run=stop; P.MODELS=TMP/"small"; (P.MODELS/"frame_interpolation").mkdir(parents=True); (P.MODELS/"frame_interpolation"/config.SMOOTH).write_bytes(b"x")
        for make in (lambda: REAL[0]("a.png","it walks",17,64,64,24),lambda: REAL[1]("calm",10)):
            try: make()
            except InterruptedError: pass
        used={x for g in made for n in g.values() for x in n["inputs"].values() if isinstance(x,str) and x.endswith(".safetensors")}
        assert len(made)==2 and len(used)>6 and used<=files, used-files
    finally: models.has,P.comfy_run,P.MODELS=has,run_,at

def test_disk_full():
    """A full disk is said as that, not as a file that cannot be read."""
    fid=api("POST","/film",{"blank":True})["fid"]; photo=media("full.jpg","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1")
    def raising(e):
        def f(*a,**k): raise e
        return f
    for e in (OSError(errno.ENOSPC,"No space left on device"),RuntimeError("ffmpeg: "+P.FULL)):
        real=P.own_photo,film.prepare; P.own_photo=film.prepare=raising(e)
        try:
            send(f"/film/{fid}/upload",photo,507); send("/film/pictures",None,507,refs=[photo]); send("/library",photo,507,_field="photo",name="Ada")
        finally: P.own_photo,film.prepare=real

def test_fitting_voice():
    """A character's first voice fits who they are, it can be described, and a character can be the narrator."""
    real=planner.plan_film,planner.voice_for; asked=[]; told=lambda text: next(m for t,m in ASKED if t==text and isinstance(m,dict)); small={"fmt":"Custom","cw":64,"ch":64,"dialogue":True,"qc_check":False,"music":False}
    plan={"style":"ink","cast":[{"name":"Keeper","look":"weathered face","manner":"male, elderly, deep and hoarse"},{"name":"Hasan","look":"ya\u015fl\u0131, sakall\u0131"},{"name":"Lamp","kind":"object","look":"brass","manner":"male"}],"scenes":[
        {"visual":"the sea","seconds":2,"cast":["Keeper"],"speaker":"Keeper","narration":"The light is out."},{"visual":"the pier","seconds":2,"cast":["Hasan"],"speaker":"Hasan","narration":"Who goes there?"},{"visual":"fog","seconds":2,"narration":"Nobody answered."}]}
    planner.plan_film=lambda *a,**k: planner.normalize_plan(plan); planner.voice_for=lambda *a: asked.append(a) or "male, elderly, rough"
    try:
        v=api("POST","/film",{"synopsis":"x","settings":small}); keeper,hasan,lamp=v["cast"]; assert [c["manner"] for c in v["cast"]]==["male, elderly, deep and hoarse","",""],v["cast"]
        v=run(v); assert told("The light is out.")=={"instruct":"male, elderly, deep and hoarse"} and told("Who goes there?")=={"instruct":"male, elderly, rough"},ASKED
        assert asked==[("Hasan",hasan["look"],"Who goes there?")] and v["cast"][1]["manner"]=="male, elderly, rough" and v["status"]=="done",(asked,v["cast"])  # the writer is asked once, and only when the look does not say it
        # other words: another voice for their lines, and only for theirs
        cast=v["cast"]; was=[s["line"]["wav"] for s in v["scenes"]]; cast[0]["manner"]="male,  elderly, high"; v=edit(v,cast=cast); assert v["cast"][0]["manner"]=="male, elderly, high" and [s["line"]["fresh"] for s in v["scenes"]]==[False,True,True],v
        LIKE.clear(); v=run(v); assert CALLS==["voice"] and LIKE==[None] and told("The light is out.")=={"instruct":"male, elderly, high"} and v["status"]=="done",(CALLS,LIKE,ASKED)
        assert edit(v,cast=[{k:x for k,x in c.items() if k!="manner"} for c in cast])["cast"][0]["manner"]=="male, elderly, high"  # who does not know the field leaves it alone
        # the keeper tells the film: the voice of his own lines
        LIKE.clear(); v=run(edit(v,settings={"told_by":keeper["id"]})); assert CALLS==["voice"] and LIKE==[v["scenes"][0]["line"]["wav"]] and told("Nobody answered.")=={"words":"The light is out."} and v["status"]=="done",(CALLS,LIKE,ASKED)
        v=run(edit(v,cast=v["cast"][1:])); assert v["teller"] and v["status"]=="done",v  # he left the film: it has a narrator of its own
    finally: planner.plan_film,planner.voice_for=real

def test_interrupted():
    """A crash or a power cut in the middle of a job: the film says what was broken off and where, and how to go on. A job that ended in any other way leaves nothing."""
    def starts(v, path, body, until):
        """Begin a job, and take what the disk has when until(film) is true. The job is stopped then: the engines are held."""
        api("POST",f"/film/{v['fid']}/{path}",body); end=time.time()+90
        while not until(w:=api("GET",f"/film/{v['fid']}")): assert time.time()<end and w["status"]=="running",w; time.sleep(.02)
        assert w["interrupted"] is None,w; note=film.manifest(v["fid"]).read_bytes(); api("POST",f"/cancel/{v['fid']}"); w=wait(v["fid"]); assert w["interrupted"] is None,w  # stopped: a normal end
        return note
    def crash(v, *a): note=starts(v,*a); film.put(film.manifest(v["fid"]),note); return api("GET",f"/film/{v['fid']}")
    at=lambda sid: lambda w: (w["job"] or {}).get("scene")==sid and w["job"]["step"].startswith("Animating")
    v=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64,"narrate":False,"music":False,"qc_check":False}}); a,b,c=(s["id"] for s in v["scenes"]); f=f"/film/{v['fid']}"; assert v["interrupted"] is None,v
    film_=["render",{"what":"film","scene":"","text":"","who":[]}]
    try:
        # the film, at its first scene. Nothing begins by itself, and it goes on with what the film says
        HOLD.clear(); v=crash(v,*film_,at(a)); assert v["interrupted"]=={"what":"film","scene":a,"again":film_} and v["status"]!="running" and not v["error"],v
        api("GET","/films"); copy=api("POST",f+"/copy",{}); assert copy["interrupted"] is None,copy  # nobody works on the copy
        HOLD.set(); v=run(v); assert v["status"]=="done" and v["interrupted"] is None and "began" not in film.load(v["fid"]),v
        # at a later scene, and closed by the user
        s=v["scenes"]; s[2]["visual"]="a tree"; v=edit(v,scenes=s); HOLD.clear(); v=crash(v,*film_,at(c)); assert v["interrupted"]["scene"]==c,v
        assert edit(v,title="x")["interrupted"] and edit(v,error=None)["interrupted"] is None and api("GET",f)["interrupted"] is None
        HOLD.set(); v=run(v); assert v["status"]=="done",v
        # one scene: the same once more. When its take was finished, only putting the film together is left: no second take
        one=["render",{"what":"take","scene":b,"text":"","who":[]}]; HOLD.clear(); v=crash(v,*one,at(b)); assert v["interrupted"]=={"what":"take","scene":b,"again":one},v
        real=film.mix; film.mix=lambda j,ctx: [(P.check_stop(),time.sleep(.02)) for _ in iter(int,1)]; HOLD.set()
        try: v=crash(v,*one,lambda w: len(w["scenes"][1]["takes"])==2)
        finally: film.mix=real
        assert v["interrupted"]=={"what":"film","scene":None,"again":film_} and states(v)==["ok"]*3,v
        n=len(v["scenes"][1]["takes"]); v=run(v); assert v["status"]=="done" and len(v["scenes"][1]["takes"])==n and not clips(),v
        # a shot of several scenes goes on at the one that is missing
        go=P.comfy_i2v; made=[]
        def second(*x,**k):
            if made:
                while True: P.check_stop(); time.sleep(.02)
            made.append(1); return go(*x,**k)
        P.comfy_i2v=second
        try: v=crash(v,"render",{"what":"rest","scene":a},at(b))
        finally: P.comfy_i2v=go
        assert v["interrupted"]=={"what":"rest","scene":b,"again":["render",{"what":"rest","scene":b,"text":"","who":[]}]},v
        assert (w:=edit(v,scenes=[s for s in v["scenes"] if s["id"]!=a]))["interrupted"] is None,w  # what it was about is gone
        v=run(edit(v,scenes=v["scenes"])); assert v["status"]=="done",v
        # an export
        real=film.lay; film.lay=lambda j,ctx: [(P.check_stop(),time.sleep(.02)) for _ in iter(int,1)]; to=["export",{"to":["editor"],"look":"fit"}]
        try: v=crash(v,*to,lambda w: w["status"]=="running")
        finally: film.lay=real
        assert v["interrupted"]=={"what":"export","scene":None,"again":to},v
        # an error is a normal end, and so is a job that is refused
        good=P.comfy_i2v; P.comfy_i2v=lambda *x,**k: 1/0
        try: api("POST",f+"/render",{"what":"take","scene":c}); v=wait(v["fid"],ok=False)
        finally: P.comfy_i2v=good
        assert v["error"] and v["interrupted"] is None and "began" not in film.load(v["fid"]),v
        models.leaving=True
        try: api("POST",f+"/render",{"what":"film"},409)
        finally: models.leaving=False
        assert api("GET",f)["interrupted"] is None
    finally: HOLD.set()

if __name__ == "__main__":
    stills.MP=0  # the films here are 64 pixels wide, and large pictures for them only take time; test_stills() has them
    test_film(); test_stills(); test_small(); test_later(); test_media(); test_photos(); test_between(); test_uploads(); test_back(); test_direction(); test_talk(); test_again(); test_versions(); test_called(); test_cut_title(); test_trim(); test_motion(); test_match(); test_same(); test_leftovers(); test_quick(); test_migrate(); test_disk_full(); test_interrupted(); test_fitting_voice(); shutil.rmtree(TMP,ignore_errors=True); print("film self-check OK")
