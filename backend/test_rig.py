"""Self-check for a workflow as a picture or video model: finding its fields, filling them for a scene, places outside ComfyUI's folders, and the trial through the HTTP API with fake engines. Run: python test_rig.py"""
from test_flow import *  # first: it gives the films and the workflows folders of their own
import rig, draw

INT=lambda **more: ["INT",{"min":1,"max":4096,**more}]
SPOTS={"positive":["CONDITIONING"],"negative":["CONDITIONING"],"width":INT(min=16,step=16),"height":INT(min=16,step=16),"length":INT(step=4)}
ENDS={"start_image":["IMAGE"],"end_image":["IMAGE"]}; TEXT=["STRING",{"multiline":True}]
MODEL={**NODES,
  "Sampler":{"input":{"required":{"positive":["CONDITIONING"],"negative":["CONDITIONING"],"latent_image":["LATENT"],"seed":INT(),"steps":INT(max=100)}}},
  "Animate":{"input":{"required":SPOTS,"optional":ENDS}},"Both":{"input":{"required":{**SPOTS,**ENDS}}},
  "Scale":{"input":{"required":{"image":["IMAGE"],"width":INT(),"height":INT()}}},"Guide":{"input":{"required":{"image":["IMAGE"],"positive":["CONDITIONING"]}}},
  "Decode":{"input":{"required":{"samples":["LATENT"]}}},"Make":{"input":{"required":{"images":["IMAGE"],"fps":["FLOAT",{"min":1,"max":120}]}}},
  "Clip":{"input":{"required":{"video":["VIDEO"],"filename_prefix":["STRING",{}]}},"output_node":True},
  "Folder":{"input":{"required":{"folder_name":["STRING",{}],"note":["STRING",{}]}}},"Words":{"input":{"required":{"value":TEXT}}},"Double":{"input":{"required":{"clip_l":TEXT,"t5xxl":TEXT}}},"Math":{"input":{"required":{"a":["INT"]}}}}

def moving(**more): return {
  "1":node("Encode",text="a boat",clip=["9",0]),"2":node("Encode",text="ugly",clip=["9",0]),"3":node("LoadImage",image="a.png"),"4":node("LoadImage",image="b.png"),
  "5":node("Scale",image=["3",0],width=640,height=640),"15":node("Scale",image=["4",0],width=640,height=640),
  "6":node("Animate",positive=["1",0],negative=["2",0],width=640,height=640,length=81,start_image=["5",0],end_image=["15",0]),"7":node("Sampler",positive=["6",0],negative=["6",1],latent_image=["6",2],seed=1,steps=20),
  "8":node("Decode",samples=["7",0]),"10":node("Make",images=["8",0],fps=16),"11":node("Clip",video=["10",0],filename_prefix="x"),**more}
def parsed(d): g=flow.read(raw(d)); return g,flow.specs(g)
AT={"words":"1.text","first":"3.image","last":"4.image","width":"6.width","height":"6.height","length":"6.length"}

def test_fill():
    g,said=parsed(moving()); found=rig.find(g,said); assert found=={"video":AT},found
    at=rig.checked(g,said,"video",AT); use={"as":"video","at":at,"values":{"7.steps":8,"7.seed":5}}
    # the shape of the film at the workflow's own number of pixels, also where the picture is brought to size; frames in the node's steps; no last picture: its nodes are gone
    a,asked=rig.filled(g,said,use,"a red boat",{"first":"f.png"},(1280,720),2); i=a["6"]["inputs"]; assert asked=={"width":848,"height":480,"length":49} and (i["width"],i["height"],i["length"])==(848,480,49),(asked,i)
    assert (a["5"]["inputs"]["width"],a["5"]["inputs"]["height"])==(848,480) and "end_image" not in i and not {"4","15"}&set(a) and a["3"]["inputs"]["image"]=="f.png"
    assert a["1"]["inputs"]["text"]=="a red boat" and a["2"]["inputs"]["text"]=="ugly" and a["7"]["inputs"]["steps"]==8 and a["7"]["inputs"]["seed"]!=5
    b,asked=rig.filled(g,said,use,"x",{"first":"f.png","last":"l.png"},(1280,720),60); assert asked["length"]==81 and b["4"]["inputs"]["image"]=="l.png" and b["6"]["inputs"]["end_image"]==["15",0] and b["15"]["inputs"]["width"]==848 and g["6"]["inputs"]["length"]==81
    assert [rig.stepped(n,4,81,True) for n in (48,49,50)]==[49,49,53] and [rig.stepped(n,8,97,True) for n in (48,49,50)]==[49,49,57] and not rig.needs_last(g,said,at)

def test_nodes_that_hold_a_value():
    """Words, a size and the seconds that stand in nodes of their own; one text for two encoders."""
    d=moving(**{"5":node("Fit",image=["3",0],**{"how.width":["50",0],"how.height":["51",0]}),"50":node("PrimitiveInt",value=1280),"51":node("PrimitiveInt",value=720)}); a=d["6"]["inputs"]; a["width"]=["52",0]; a["height"]=["52",1]; d["52"]=node("Math",a=["50",0])
    MODEL["Fit"]={"input":{"required":{"image":["IMAGE"],"how":["COMFY_DYNAMICCOMBO_V3",{"options":[{"key":"size","inputs":{"required":{"width":INT(),"height":INT()}}}]}]}}}; del d["15"],d["4"],a["end_image"]; d["5"]["inputs"]["how"]="size"
    g,said=parsed(d); at=rig.find(g,said)["video"]; assert (at["width"],at["height"])==("50.value","51.value"),at
    d=moving(**{"1":node("Double",clip_l="x",t5xxl=["20",0]),"20":node("Words",value="a boat"),"21":node("PrimitiveInt","Duration",value=5),"22":node("PrimitiveInt",value=640),"23":node("Math",a=["21",0]),
        "5":node("Scale",image=["3",0],width=["22",0],height=360),
        "6":node("Animate",positive=["1",0],negative=["2",0],width=["22",0],height=360,length=["23",0],start_image=["5",0])}); del d["4"],d["15"]
    g,said=parsed(d); found=rig.find(g,said)["video"]; words=found.pop("words"); assert found=={"first":"3.image","width":"22.value","height":"6.height","length":"21.value"} and words in ("20.value","1.clip_l"),(words,found)
    c,asked=rig.filled(g,said,{"as":"video","at":{**found,"words":"1.clip_l"},"values":{}},"W",{"first":"f.png"},(720,1280),2)
    assert asked["length"]==2==c["21"]["inputs"]["value"] and c["22"]["inputs"]["value"]==asked["width"]<asked["height"]==c["6"]["inputs"]["height"]==c["5"]["inputs"]["height"] and c["1"]["inputs"]["clip_l"]=="W",asked

def test_words():
    """A formula, a pattern and the orders for a language model are text too, but not the words of a scene."""
    more={"Calc":{"input":{"required":{"expression":TEXT}}},"Join":{"input":{"required":{"string_a":TEXT,"string_b":TEXT,"find":TEXT}}}}; MODEL.update(more)
    d=moving(**{"1":node("Encode",text=["20",0],clip=["9",0]),"20":node("Join",string_a=["21",0],string_b=["22",0],find="{prompt}"),"21":node("Words","System Prompt",value="Write a prompt."),"22":node("Words",value=""),"23":node("Calc",expression="a * b + 1")}); d["6"]["inputs"]["length"]=["23",0]
    g,said=parsed(d); assert rig.find(g,said)["video"]["words"]=="22.value"; d["21"]=node("Words",value="You are an artist."); g,said=parsed(d); assert rig.find(g,said)["video"]["words"]=="22.value"

def test_picture():
    """A picture that no scene could give is left out where that is possible; else the workflow is refused by the name of the field."""
    g,said=parsed(drawing(**{"1":node("Loader",ckpt_name="toon.safetensors"),"4":node("Sampler",positive=["2",0],negative=["3",0],latent_image=["5",0],seed=7,steps=20)})); at=rig.find(g,said)["picture"]
    assert at=={"words":"2.text","width":"12:6.value","height":"5.height"} and "7" not in rig.filled(g,said,{"as":"picture","at":at,"values":{}},"W",{},(1280,720))[0],at
    d=moving(**{"30":node("LoadImage","A pose",image="c.png"),"31":node("Guide",image=["30",0],positive=["6",0])}); d["7"]["inputs"]["positive"]=["31",0]; g,said=parsed(d); assert "A pose" in wrong(rig.checked,g,said,"video",{"words":"1.text","first":"3.image"})
    d=moving(**{"40":node("LoadImage",image="s.png"),"41":node("Count",image=["40",0],duration=5)}); d["6"]["inputs"]["end_image"]=["41",0]; MODEL["Count"]={"input":{"required":{"image":["IMAGE"],"duration":INT()}}}
    g,said=parsed(d); assert "Duration" in wrong(rig.checked,g,said,"video",{"words":"1.text","first":"3.image","length":"41.duration"})
    d=moving(); d["6"]["class_type"]="Both"; g,said=parsed(d); at=rig.checked(g,said,"video",rig.find(g,said)["video"]); assert rig.needs_last(g,said,at)

def with_loader(**more):
    """A workflow that draws, with an add-on of its own on the way from the model to the sampler."""
    return drawing(**{"1":node("Unet",unet_name="krea-2-turbo.safetensors"),"14":node("Lora",model=["1",0],clip=["1",1],lora_name="quick.safetensors",strength_model=1.0,strength_clip=1.0),
        "4":node("Mixer",model=["14",0],positive=["2",0],negative=["3",0],latent_image=["5",0],seed=7,steps=8),"2":node("Encode",text="a fox",clip=["14",1]),**more})
WEIGHT=["FLOAT",{"min":-20,"max":20}]; NAMED=lambda *names: ["COMBO",{"options":[*names]}]
MODEL|={"Unet":{"input":{"required":{"unet_name":NAMED("krea-2-turbo.safetensors")}},"output":["MODEL","CLIP"]},"Mixer":{"input":{"required":{"model":["MODEL"],**MODEL["Sampler"]["input"]["required"]}},"output":["LATENT"]},
    "Lora":{"input":{"required":{"model":["MODEL"],"clip":["CLIP"],"lora_name":NAMED("quick.safetensors","sub"+chr(92)+"ink.safetensors"),"strength_model":WEIGHT,"strength_clip":WEIGHT}},"output":["MODEL","CLIP"]}}
def test_addon():
    """A style add-on goes behind the one the workflow has, with that one still there; only one that ComfyUI lists, and only into such a node."""
    g,said=parsed(with_loader()); at=rig.find(g,said)["picture"]; assert at["addon"]=="14.lora_name" and rig.base(g)=="Krea 2",at
    f=config.MODELS/"loras"/"sub"/"ink.safetensors"; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(b"x"); rig.addons=lambda: {"sub/ink":{"file":"sub/ink.safetensors","base":"Krea 2","family":"Krea 2"},"new":{"file":"new.safetensors","base":"Krea 2","family":"Krea 2"}}
    use={"as":"picture","at":rig.checked(g,said,"picture",at),"values":{}}; put=lambda name: rig.filled(g,said,use,"W",{},(1280,720),addon=(name,.6))[0]; a=put("sub/ink"); n=a["slate_addon"]
    assert n["class_type"]=="Lora" and n["inputs"]=={"model":["14",0],"clip":["14",1],"lora_name":"sub"+chr(92)+"ink.safetensors","strength_model":.6,"strength_clip":.6},n
    assert a["4"]["inputs"]["model"]==["slate_addon",0] and a["2"]["inputs"]["clip"]==["slate_addon",1] and a["14"]["inputs"]["lora_name"]=="quick.safetensors" and a["14"]["inputs"]["model"]==["1",0] and "slate_addon" not in rig.filled(g,said,use,"W",{})[0]
    assert "not installed" in wrong(put,"new") and "not installed" in wrong(put,"../x")  # ComfyUI does not list it; nobody knows it
    assert "style add-on" in wrong(rig.checked,g,said,"picture",{**at,"addon":"1.unet_name"}); g,said=parsed(drawing()); assert "addon" not in rig.find(g,said)["picture"]
    use["base"]="Krea 2"; assert rig.clean(use)==use and not rig.clean({**use,"base":3}) and not rig.clean({**use,"base":"x"*61})

def test_checked():
    g,said=parsed(moving()); ok={"words":"1.text","first":"3.image"}; assert rig.checked(g,said,"video",{**ok,"last":""})==ok
    for bad in ({},{"words":"1.text"},{"first":"3.image"},{"words":"3.image","first":"3.image"},{**ok,"first":"99.image"},{**ok,"width":"6.width"},{**ok,"last":"3.image"},{**ok,"x":"1.text"}): wrong(rig.checked,g,said,"video",bad)
    wrong(rig.checked,g,said,"picture",{"words":"1.text"}); wrong(rig.checked,g,said,"music",{})
    use={"as":"video","at":ok,"values":{"7.steps":8}}; assert rig.clean({**use,"tried":{"file":"x"}})==use and not any(rig.clean(x) for x in (None,[],{"as":"video"},{**use,"as":"x"},{**use,"at":{"words":3}},{**use,"values":{"a":[1]}},{**use,"values":[1]}))

def test_places():
    """A workflow is a stranger's file: nothing in it leads out of ComfyUI's own folders."""
    put=lambda v,**more: moving(**{"40":node("Folder",folder_name=v,note="../fine"),**more}); B=chr(92); parsed(put("mine/today"))
    for bad in ("../x","a/../../x",".."+B+"x","/etc","C:"+B+"x","c:x","~/x",B*2+"pc"+B+"x",".."): assert "folder_name" in wrong(parsed,put(bad)),bad
    assert "folder_name" in wrong(parsed,put(["41",0],**{"41":node("Words",value="../x")})) and "image" in wrong(parsed,moving(**{"3":node("LoadImage",image=["41",0]),"41":node("Words",value="../x")}))
    g,said=parsed(put("mine")); assert "folder_name" in wrong(flow.fill,g,said,{"40.folder_name":"../x"},{"3.image":"a.png","4.image":"b.png"})

def test_trial():
    """Through the page's own calls: found, tried in the queue, kept, stopped, taken back."""
    sent=[]; make={"size":"848:480","fail":None,"wait":False}; to_input=P.to_input
    def run(g,timeout,every=False):
        sent.append(g)
        if make["fail"]: raise RuntimeError(make["fail"])
        while make["wait"]: P.check_stop(); time.sleep(.02)
        f=OUT/f"slate_flowx{len(sent)}.mp4"; P.ff("-loop","1","-i",config.COMFY_IN/g["3"]["inputs"]["image"],"-f","lavfi","-i","sine","-vf",f"scale={make['size']},setsar=1","-r",16,"-t",49/16,"-pix_fmt","yuv420p",f); return [f]
    fake_engines(); P.comfy_run=run; P.to_input=to_input; P.only=lambda family: None
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/flows"); break
        except OSError: time.sleep(.2)
    id=post("/flows",file=[("file","Boat.json",raw(moving()))])["id"]; w=api("GET","/flows/"+id); assert w["found"]=={"video":AT} and w["use"] is None
    ask={"as":"video","at":AT,"values":{"7.steps":8,"7.seed":3}}; go=lambda fail=None,**k: api("POST",f"/flows/{id}/try",{**ask,**k},fail); kept=lambda: api("GET","/flows/"+id)["use"]
    before=set(OUT.iterdir()); go(400,at={"words":"1.text"}); go(400,values={"7.steps":"many"}); go(400,**{"as":"picture"}); api("POST","/flows/"+"0"*12+"/try",ask,404); assert set(OUT.iterdir())==before and not sent
    r=over(go()["job_id"]); assert r["status"]=="done",r; u=kept(); t=u["tried"]
    assert u["as"]=="video" and u["at"]==AT and u["values"]=={"7.steps":8} and t["size"]==[848,480] and t["shaped"] and t["starts"] and t["sound"] and t["fps"]==16 and abs(t["sec"]-49/16)<.1 and t["file"]==r["result"] and (OUT/t["file"]).is_file(),u
    assert api("GET","/gallery")["items"]==[] and not list(OUT.glob("try_*_*.png"))
    # one that fails or is stopped leaves what worked; one that works takes its place
    make["fail"]="no room"; assert over(go()["job_id"])["error"]=="no room" and kept()==u; make["fail"]=None
    make["wait"]=True; j=go()["job_id"]; time.sleep(.3); api("POST","/cancel/"+j,{}); assert over(j)["status"]=="cancelled" and kept()==u; make["wait"]=False
    make["size"]="640:640"; over(go()["job_id"]); n=kept()["tried"]; assert not n["shaped"] and not (OUT/t["file"]).exists() and (OUT/n["file"]).is_file()
    api("POST","/flows/"+id,{"name":"Ship"}); assert kept()["tried"]==n
    api("DELETE","/flows/"+id); assert not (OUT/n["file"]).exists(); api("POST",f"/deleted/{id}/restore",{}); assert kept()["tried"]=={**n,"file":""}; over(go()["job_id"]); n=kept()["tried"]; assert (OUT/n["file"]).is_file()
    api("DELETE",f"/flows/{id}/use"); assert kept() is None and not (OUT/n["file"]).exists(); api("DELETE","/flows/"+id); api("DELETE",f"/flows/{id}/use",None,404)

if __name__=="__main__":
    config.MODELS=draw.MODELS=TMP/"models"
    P.jget=lambda url,*a: {k:MODEL[k]} if (k:=url.rsplit("/",1)[1]) in MODEL else {}
    test_fill(); test_nodes_that_hold_a_value(); test_words(); test_picture(); own=rig.addons; test_addon(); rig.addons=own; shutil.rmtree(config.MODELS/"loras"/"sub"); test_checked(); test_places(); test_trial()
    print("ok: workflows as models",flush=True); P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
