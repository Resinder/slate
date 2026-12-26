"""Self-check for workflows as the picture and video models of films, scenes, Picture and Video (rig.py), with fake engines and real ffmpeg clips. Run: python test_rig_film.py"""
from test_rig import *
import animate, draw, models

SENT=[]; MAKE={"most":None,"sound":True}
def picture_flow(): return {"1":node("Loader",ckpt_name="toon.safetensors"),"2":node("Encode","CLIP Text Encode (Positive Prompt)",text="a fox",clip=["1",1]),"3":node("Encode",text="blurry",clip=["1",1]),
    "4":node("Sampler",positive=["2",0],negative=["3",0],latent_image=["5",0],seed=7,steps=20),"5":node("Empty",width=512,height=512),"9":node("SaveImage",images=["4",0],filename_prefix="x")}
def fake_comfy(g, timeout, every=False):
    """Makes what the graph asks for: a picture in its size, or a clip of its length with a sound."""
    P.check_stop(); SENT.append(g); f=TMP/"back"; f.mkdir(exist_ok=True); f=f/f"slate_flow{len(SENT)}"
    if "fi" in g: src=config.COMFY_IN/g["v"]["inputs"]["file"]; f=f.with_suffix(".mp4"); P.ff("-i",src,"-vf",f"fps={g['cv']['inputs']['fps']}","-an",f); return f
    if "9" in g: a=g["5"]["inputs"]; f=f.with_suffix(".png"); P.ff("-f","lavfi","-i",f"testsrc=s={a['width']}x{a['height']}:d=1","-frames:v","1",f); return [f]
    a=g["6"]["inputs"]; f=f.with_suffix(".mp4"); n=min(a["length"],MAKE["most"] or 999)
    P.ff("-loop","1","-i",config.COMFY_IN/g["3"]["inputs"]["image"],*(["-f","lavfi","-i","sine=frequency=440"] if MAKE["sound"] else []),"-vf",f"scale={a['width']//8}:{a['height']//8},setsar=1","-r",16,"-t",n/16,"-pix_fmt","yuv420p",f); return [f]
def bring(graph, name, as_, **more):
    """A workflow that was tried, as the page leaves it."""
    id=flow.add(raw(graph),name); d=flow.get(id); g=d["graph"]; said=flow.specs(g); at=rig.checked(g,said,as_,rig.find(g,said)[as_])
    rig.keep(id,{"as":as_,"at":at,"values":{},**more,"tried":{"took":6,"size":[848,480],"file":"x","at":1,**({"fps":16.0,"sec":3.06,"sound":True,"most":5.0,"pair":rig.needs_last(g,said,at)} if as_=="video" else {})}}); return rig.MARK+id
def scenes(v, *change): return [{**s,**c} for s,c in zip(v["scenes"],change)]
def bad(fn, *args):
    try: fn(*args)
    except RuntimeError as e: return str(e)
    raise AssertionError(args)

def test_names():
    p,m=bring(picture_flow(),"Fox maker","picture"),bring(moving(),"Boat","video"); other=rig.MARK+flow.add(raw(picture_flow()),"Never tried")
    assert rig.named()==[{"id":m,"name":"Boat","as":"video","family":""},{"id":p,"name":"Fox maker","as":"picture","family":""}] and rig.title(p)=="Fox maker" and rig.arrives("auto") and rig.arrives(m)
    assert not {p,m,other}&{*draw.usable(),*animate.usable()}  # never in Auto
    assert "Never tried" in bad(rig.ready,other,"picture") and "Fox maker" in bad(rig.ready,p,"video") and "not on this computer" in bad(rig.ready,rig.MARK+"0"*12,"video") and "not on this computer" in bad(rig.ready,rig.MARK+"../x","video")
    have=MODEL["Loader"]; MODEL["Loader"]={"input":{"required":{"ckpt_name":[["real.safetensors"],{}]}}}; assert "toon.safetensors" in bad(rig.ready,p,"picture"); MODEL["Loader"]=None; e=bad(rig.ready,p,"picture"); assert "Loader" in e and "Fox maker" in e; MODEL["Loader"]=have; rig.ready(p,"picture")
    return p,m

def test_clip(m):
    """Parts of the workflow's own length, each from the last picture before it; the film's size, rate and length; its sound from beginning to end."""
    start=P.to_input(rig.SAMPLE,"t"); start=P.to_input(P.own_photo(config.COMFY_IN/start,TMP/"s.png"),"t"); said=[]; SENT.clear()
    out=rig.clip("the end",12,start,64,48,"abc",said.append,24,end="last.png",before="first",model=m); a=[g["6"]["inputs"] for g in SENT]; d=P.ff_dur(out)
    assert len(SENT)==3 and said==["part 1 of 3","part 2 of 3","part 3 of 3"] and [g["1"]["inputs"]["text"] for g in SENT]==["first","first","the end"] and SENT[0]["3"]["inputs"]["image"]==start!=SENT[1]["3"]["inputs"]["image"]
    assert ["end_image" in x for x in a]==[False,False,True] and SENT[2]["4"]["inputs"]["image"]=="last.png" and all((x["length"]-1)%4==0 and x["length"]<=81 for x in a) and 11.9<d<12.6,(a,d)
    assert P.ff_size(out)==(64,48) and P.frames_in(out)==round(d*24) and abs(P.ff_dur(OUT/"abc_sound.wav")-d)<.05 and not list(OUT.glob("abc_c*")); assert loud("abc_sound.wav",d-1,d-.2)>-40
    # one that does not make as much as it was asked for goes on; without sound there is no file; what is too long is cut
    MAKE.update(most=33,sound=False); SENT.clear(); out=rig.clip("x",4,start,64,48,"abc",said.append,24,model=m); assert len(SENT)>=2 and 3.9<P.ff_dur(out)<4.6 and not (OUT/"abc_sound.wav").exists(); MAKE.update(most=None,sound=True)
    # with the file for it the pictures in between are drawn: 16 to 48, and every second of them
    f=config.MODELS/"frame_interpolation"/config.SMOOTH; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(b"x"); SENT.clear(); out=rig.clip("x",2,start,64,48,"abc",said.append,24,model=m); f.unlink()
    assert SENT[1]["fi"]["inputs"]["multiplier"]==3 and SENT[1]["cv"]["inputs"]["fps"]==48 and 1.9<P.ff_dur(out)<2.6
    both=moving(); both["6"]["class_type"]="Both"; x=bring(both,"From one to the other","video"); assert rig.tried(x)["pair"] and "from one picture to another" in bad(rig.clip,"x",2,start,64,48,"abc",said.append,24,None,None,x); rig.clip("x",2,start,64,48,"abc",said.append,24,"last.png",None,x)
    wide=rig.picture("a hill",[r["id"] for r in rig.named() if r["as"]=="picture"][0],64,36); w,h=P.ff_size(wide); assert abs(w/h-64/36)<.02 and w*h>200000,(w,h)

def test_film(p, m):
    """Two scenes through workflows, one between them as always."""
    planner.plan_film=lambda *a,**k: planner.normalize_plan({"title":"Three","style":"ink","scenes":[{"visual":x,"seconds":2,"narration":""} for x in ("a robot","a flower","a lake")]})
    v=api("POST","/film",{"synopsis":"three things","settings":{"fmt":"Custom","cw":64,"ch":64,"music":False,"narrate":False,"qc_check":False,"match":False,"finish":"none"}})
    SENT.clear(); v=run(v); assert v["status"]=="done" and len(clips())==3 and not SENT
    # a film from before has no such fields: nothing in it is out of date, and what it is made from is told the same
    file=film.manifest(v["fid"]); old=json.loads(file.read_text(encoding="utf-8")); mark=old["built"]
    for s in old["scenes"]: assert (s.pop("imgmodel"),s.pop("vidmodel"))==("","")
    file.write_text(json.dumps(old),encoding="utf-8"); ctx=film.load(v["fid"]); assert film.signature(ctx)==mark and film.told(ctx,ctx["scenes"][0])==film.told(ctx,{**ctx["scenes"][0]}) and len(film.told(ctx,ctx["scenes"][0]))==2+len(film.DRAWN)+len(film.MOVED)+3
    v=api("GET","/film/"+v["fid"]); assert v["status"]=="done" and states(v)==["ok"]*3; v=run(v); assert not clips() and v["status"]=="done"
    # the first and the last scene get workflows of their own; undo brings the takes back
    was=v; v=edit(v,scenes=scenes(v,{"imgmodel":p,"vidmodel":m},{},{"vidmodel":m})); assert states(v)==["stale","ok","stale"] and v["scenes"][0]["image"] is None and v["scenes"][2]["image"] and v["scenes"][0]["films"]==["Boat","you chose this workflow"]
    v=edit(v,scenes=scenes(v,{"imgmodel":"","vidmodel":""},{},{"vidmodel":""})); assert states(v)==["ok"]*3 and v["scenes"][0]["image"]==was["scenes"][0]["image"] and v["status"]=="done"
    v=edit(v,scenes=scenes(v,{"imgmodel":p,"vidmodel":m},{},{"vidmodel":m})); SENT.clear(); v=run(v); assert v["status"]=="done" and len(SENT)==3 and not clips(),(len(SENT),CALLS)
    t=[s["takes"][s["take"]] for s in v["scenes"]]; assert t[0]["sound"] and t[2]["sound"] and not t[1].get("sound") and "a robot" in SENT[0]["2"]["inputs"]["text"] and loud(v["file"],.3,1.5)>-50>loud(v["file"],2.3,3.5)
    v=edit(v,scenes=scenes(v,{"mute":True},{},{})); v=run(v); assert not clips() and loud(v["file"],.3,1.5)<-50<loud(v["file"],4.3,5.5)
    # what is missing is said by name before anything is made
    have=MODEL["Animate"]; MODEL["Animate"]=None; v=edit(v,scenes=scenes(v,{"visual":"a tin robot"},{"visual":"a tulip"},{})); SENT.clear(); CALLS.clear(); api("POST",f"/film/{v['fid']}/render",{"what":"film"}); e=wait(v["fid"],ok=False)
    assert e["error"].startswith("Scene 1: ") and "Boat" in e["error"] and "Animate" in e["error"] and not SENT and "image" not in CALLS,e["error"]; MODEL["Animate"]=have
    # for the whole film; in a copy and in a film file the choice stays, and one that is not here is said
    v=edit(v,error="",settings={"imgmodel":p,"vidmodel":m}); SENT.clear(); v=run(v); assert v["status"]=="done" and len(SENT)==4 and not clips(),len(SENT)
    api("DELETE","/flows/"+m.removeprefix(rig.MARK)); v=api("GET","/film/"+v["fid"]); assert v["status"]=="done" and v["scenes"][0]["films"][0]=="a workflow that is not here"
    v=edit(v,scenes=scenes(v,{"visual":"a wooden robot"},{},{})); api("POST",f"/film/{v['fid']}/render",{"what":"film"}); assert "not on this computer" in wait(v["fid"],ok=False)["error"]

def test_addons(p):
    """An add-on for the model inside a workflow: offered with it, sent with it, left out in a scene that draws with something else, and said by name when it is gone."""
    f=config.MODELS/"loras"/"sub"/"krea2 ink.safetensors"; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes((h:=b'{"a":{"dtype":"U8","shape":[2000000],"data_offsets":[0,2000000]}}').__len__().to_bytes(8,"little")+h+b"\0"*2_000_000); models.start_scan=lambda *a: None; lora="sub/krea2 ink"; lists=MODEL["Lora"]["input"]["required"]; lists["lora_name"]=NAMED("quick.safetensors","sub"+chr(92)+"krea2 ink.safetensors")
    assert not [l for l in api("GET","/models")["loras"] if l["id"]==lora]; k=bring({**with_loader(),"9":node("SaveImage",images=["4",0],filename_prefix="x"),"5":node("Empty",width=512,height=512)},"Krea","picture",base="Krea 2")
    all_=api("GET","/models"); assert [(l["family"],l["only"]) for l in all_["loras"] if l["id"]==lora]==[("Krea 2",True)] and next(x["family"] for x in all_["flows"] if x["id"]==k)=="Krea 2" and rig.takes(k,lora) and not rig.takes(p,lora) and not rig.takes("auto",lora)
    i=next(i for i in api("GET","/models/installed")["items"] if i["path"].endswith("ink.safetensors")); assert i["works"] and i["use"]==["lora",lora],i
    v=api("POST","/film",{"synopsis":"three things","settings":{"fmt":"Custom","cw":64,"ch":64,"music":False,"narrate":False,"qc_check":False,"match":False,"finish":"none","imgmodel":k,"lora":lora,"lora_weight":.5}}); v=edit(v,scenes=scenes(v,{},{"imgmodel":p,"continues":False},{"imgmodel":"auto"}))
    SENT.clear(); v=run(v); assert v["status"]=="done" and [("slate_addon" in g,"14" in g) for g in SENT]==[(True,True),(False,False)] and SENT[0]["slate_addon"]["inputs"]["strength_model"]==.5,[list(g) for g in SENT]
    # deleted: said by its name and the scene, before anything is made
    f.unlink(); v=edit(v,scenes=scenes(v,{"visual":"a tin robot"},{},{})); SENT.clear(); api("POST",f"/film/{v['fid']}/render",{"what":"film"}); e=wait(v["fid"],ok=False)["error"]; assert e.startswith("Scene 1: ") and "krea2 ink" in e and not SENT,e
    r=send("/generate",None,topic="a dog",fmt="Custom",cw=64,ch=64,kind="image",imgmodel=k,lora=lora); assert "krea2 ink" in over(r["job_id"])["error"]

def test_first_scene(p):
    """A scene that went on from one that is deleted draws a picture of its own: another model for that puts it out of date."""
    v=api("POST","/film",{"synopsis":"three things","settings":{"fmt":"Custom","cw":64,"ch":64,"music":False,"narrate":False,"qc_check":False,"match":False,"finish":"none"}}); v=edit(v,scenes=scenes(v,{},{"continues":True},{})); v=run(v)
    v=edit(v,scenes=v["scenes"][1:]); v=run(v); assert states(v)==["ok","ok"] and v["scenes"][0]["continues"]; v=edit(v,scenes=scenes(v,{"imgmodel":p},{})); assert states(v)==["stale","ok"]; SENT.clear(); v=run(v); assert len(SENT)==1 and v["status"]=="done"

def test_quick(p, m):
    def quick(data, fail=None, **f): r=send("/generate",data,fail,topic="a dog",fmt="Custom",cw=64,ch=64,**f); return r and over(r["job_id"])
    SENT.clear(); r=quick(None,kind="image",imgmodel=p); assert r["status"]=="done" and r["result"].endswith(".png") and len(SENT)==1 and "a dog" in SENT[0]["2"]["inputs"]["text"],r
    r=quick(None,kind="video",imgmodel=p,vidmodel=m,seconds=2); assert r["status"]=="done" and P.probe(OUT/r["result"])[1],r
    photo=media("own.jpg","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1"); quick(photo,400,kind="image",imgmodel=p)
    r=quick(None,kind="video",vidmodel=rig.MARK+"0"*12,seconds=2); assert "not on this computer" in r["error"]
    assert [x["id"] for x in api("GET","/models")["flows"]]==[x["id"] for x in rig.named()]

if __name__=="__main__":
    stills.MP=0; config.MODELS=P.MODELS=draw.MODELS=models.MODELS=TMP/"models"; first=P.first_frame; one=P.render_one_scene; P.jget=lambda url,*a: {k:MODEL[k]} if (k:=url.rsplit("/",1)[1]) in MODEL and MODEL[k] else {}
    fake_engines(); fake=P.first_frame; P.comfy_run=fake_comfy; P.only=lambda family: None
    P.first_frame=lambda prompt,model,*a: (first if model.startswith(rig.MARK) else fake)(prompt,model,*a)
    p,m=test_names(); test_clip(m)
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/flows"); break
        except OSError: time.sleep(.2)
    test_quick(p,m); test_film(p,m); test_first_scene(p); test_addons(p)
    print("ok: workflows as models in films",flush=True); P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
