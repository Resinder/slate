"""Self-check for draw.py: which models can draw, what they still need, and graphs whose links all lead somewhere. No engine needed."""
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.MODELS=TMP/"models"; config.DATA=TMP/"data"
import draw, families, models, suits

# tensors that tell the families apart, with the shapes of the real files
OWN={"text_encoders.a":[1],"vae.a":[1]}
SD=lambda text: {"model.diffusion_model.input_blocks.0.0.weight":[320,4,3,3],"model.diffusion_model.input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight":[640,text],"conditioner.a":[1],"first_stage_model.a":[1]}
FILES={
    "diffusion_models/z.safetensors": {"cap_embedder.1.weight":[3840,2560],"cap_pad_token":[1,3840]},
    "diffusion_models/sub/klein.safetensors": {"img_in.weight":[3072,128],"txt_in.weight":[3072,7680]},
    "checkpoints/klein9.safetensors": {"img_in.weight":[4096,128],"txt_in.weight":[4096,12288]},
    "checkpoints/fluxwhole.safetensors": {**OWN,"model.diffusion_model.img_in.weight":[3072,64],"model.diffusion_model.txt_in.weight":[3072,4096],"model.diffusion_model.vector_in.in_layer.weight":[3072,768]},
    "checkpoints/xl.safetensors": SD(2048), "checkpoints/xl-lightning.safetensors": SD(2048), "checkpoints/old.safetensors": SD(768),
    "checkpoints/retouch.safetensors": {**SD(768),"model.diffusion_model.input_blocks.0.0.weight":[320,9,3,3]},
    "diffusion_models/wan2.safetensors": {"blocks.0.a":[1]},
    "loras/zstyle.safetensors": {"diffusion_model.layers.0.attention.to_q.lora_A.weight":[16,3840]},
    "loras/xlstyle.safetensors": {"lora_unet_input_blocks_4_1_transformer_blocks_0_attn2_to_k.lora_down.weight":[16,2048]},
    "loras/kstyle.safetensors": {"diffusion_model.double_blocks.0.a":[1],"diffusion_model.single_blocks.19.a":[1]},
    "loras/wanstyle.safetensors": {"diffusion_model.blocks.0.cross_attn.k.lora_A.weight":[16,5120]},
}
models.header=lambda path: (FILES[Path(path).relative_to(config.MODELS).as_posix()],{})
WHOLE=b"\2"+b"\0"*7+b"{}"  # a file without tensors
def put(path): f=config.MODELS/path; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(WHOLE)

def check(g):
    for k,n in g.items():
        for v in n["inputs"].values(): assert not(isinstance(v,list) and len(v)==2 and isinstance(v[1],int)) or v[0] in g,(k,v)
    return g

# what every family draws with, written out: a change in families.py must not change a picture unnoticed. Of its first base model: the node of its model file, what encodes its text, its VAE, the empty picture, the steps
GRAPHS = {
    "zimage":("UNETLoader","lumina2","ae","EmptySD3LatentImage","KSampler",8,1,"res_multistep","simple",0), "klein4":("UNETLoader","flux2","flux2-vae","EmptyFlux2LatentImage","Flux2Scheduler",4,1,"euler",None,0),
    "klein9":("UNETLoader","flux2","flux2-vae","EmptyFlux2LatentImage","Flux2Scheduler",4,1,"euler",None,0), "flux":("UNETLoader","flux","ae","EmptySD3LatentImage","KSampler",20,1,"euler","simple",3.5),
    "sdxl":("CheckpointLoaderSimple",None,None,"EmptyLatentImage","KSampler",28,6,"dpmpp_2m","karras",0), "sd15":("CheckpointLoaderSimple",None,None,"EmptyLatentImage","KSampler",25,7,"dpmpp_2m","karras",0),
    "moss":("UNETLoader","moss_image","flux2-vae","EmptyFlux2LatentImage","KSampler",25,2.5,"er_sde","simple",0)}
def test_families():
    """Every family of families.py: complete, told apart from the others by its files, and drawn with as GRAPHS says."""
    real=draw.all_models,draw.missing,draw.part; got={}
    draw.missing=lambda m: []; draw.part=lambda p: p+".safetensors"
    for n,f in draw.FAMILIES.items():
        shapes={k:[1,wide or 1] for k,wide in f["file"].items()}; full={**shapes,"text_encoders.a":[1],"vae.a":[1]}
        assert draw.recognise(full)==(n,True) and draw.recognise(shapes)==((n,False) if "text" in f else (None,False)), n
        assert set(f.get("text",()))|{f["vae"]}<=set(families.PARTS) if "text" in f else "vae" not in f, n
        assert "blocks" in f or f["lora"], n
        assert all(suits.full_size(b)==f["size"] and (b in suits.WHOLE)==("text" not in f) for b in f["bases"]), n
        if "blocks" in f: assert draw.recognise_lora({f"x.double_blocks.{f['blocks'][0]-1}.a":[1],f"x.single_blocks.{f['blocks'][1]-1}.a":[1]})==n, n
        draw.all_models=lambda: {"m":{"family":n,"whole":"text" not in f,"folder":"unet" if "text" in f else "checkpoints","file":"m.safetensors"}}; g=check(draw.graph("m","a dog",1024,1024)); i=lambda k: g[k]["inputs"] if k in g else {}
        steps=g["s"] if "s" in g else g["a"]; said=i("a") if "s" not in g else {**i("cg"),**i("k")}
        got[n]=(g["m"]["class_type"],i("c").get("type"),i("v").get("vae_name","").removesuffix(".safetensors") or None,g["l"]["class_type"],steps["class_type"],steps["inputs"]["steps"],said["cfg"],said["sampler_name"],said.get("scheduler"),i("fg").get("guidance",0))
    assert got==GRAPHS, {n:(got.get(n),GRAPHS.get(n)) for n in got|GRAPHS if got.get(n)!=GRAPHS.get(n)}
    assert draw.recognise_lora({"x.double_blocks.7.a":[1],"x.single_blocks.47.a":[1]}) is None  # FLUX.2 dev: larger than all that Slate draws with
    for rx,b in families.HF_BASES: assert b in families.BASES
    # MOSS Image: a node on the way of the model, after the add-on, and no words of ours about what not to draw
    draw.all_models=lambda: {"m":{"family":"moss","whole":False,"folder":"unet","file":"m.safetensors"}}; loras=draw.all_loras; draw.all_loras=lambda: {"l":{"family":"moss","file":"l.safetensors"}}
    g=check(draw.graph("m","a sign that says OPEN",1024,1024,"l")); assert g["a"]["inputs"]["model"]==["x",0] and g["x"]["inputs"]["model"]==["lo",0] and g["x"]["inputs"]["single_layers"]=="22" and g["n"]["inputs"]["text"]=="", g
    draw.all_loras=loras
    assert draw.recognise_lora({"layers.0.proj.ffn_down.lora_A":[64,8192]})=="moss" and draw.recognise_lora({"diffusion_model.layers.3.proj.qkv.lora_B.weight":[9216,16]})=="moss"
    draw.all_models,draw.missing,draw.part=real

if __name__=="__main__":
    test_families()
    for f in FILES: put(f)
    assert {n:m["family"] for n,m in draw.all_models().items()}=={"z":"zimage","sub/klein":"klein4","klein9":"klein9","fluxwhole":"flux","xl":"sdxl","xl-lightning":"sdxl","old":"sd15"}
    assert {n:l["family"] for n,l in draw.all_loras().items()}=={"zstyle":"zimage","xlstyle":"sdxl","kstyle":"klein4"}
    # what brings its own parts can draw; the others say what they need, and can when it is there
    assert sorted(draw.usable())==["fluxwhole","old","xl","xl-lightning"] and draw.missing(draw.all_models()["z"])==["qwen_3_4b","ae"]
    known=draw.models.known; draw.models.known=lambda n: {"name":"Twin"} if n.startswith("xl") else {"name":"Old one"} if n=="old" else {}
    assert draw.titles()=={"fluxwhole":"fluxwhole","xl":"xl","xl-lightning":"xl-lightning","old":"Old one"}; draw.models.known=known
    # what the page shows of each: its base model when that fits what is in the file, and its first picture
    draw.models.known=lambda n,folders=(): {"xl":{"base":"Pony","images":["https://x/1.jpeg","https://x/2.jpeg"]},"old":{"base":"Pony"},"xlstyle":{"base":"Illustrious"}}.get(n,{})
    t=draw.told(draw.all_models()); assert t["xl"]=={"family":"sdxl","base":"Pony","image":"https://x/1.jpeg"} and t["old"]=={"family":"sd15","base":"SD 1.5","image":""} and t["z"]["base"]=="ZImageTurbo", t
    assert {n:(l["family"],l["base"]) for n,l in draw.told(draw.all_loras(),("loras",)).items()}=={"zstyle":("zimage","ZImageTurbo"),"xlstyle":("sdxl","Illustrious"),"kstyle":("klein4","Flux.2 Klein 4B")}; draw.models.known=known
    try: draw.graph("z","a dog",832,480); assert False
    except RuntimeError as e: assert "qwen_3_4b.safetensors, ae.safetensors" in str(e),e
    put("text_encoders/qwen_3_4b_fp8.safetensors"); put("vae/ae.safetensors"); put("vae/flux2-vae.safetensors")  # any precision will do
    assert {"z","sub/klein"}<=set(draw.usable()) and "klein9" not in draw.usable() and draw.usable("zstyle")==["z"] and draw.usable("wanstyle")==[]
    own="x/z_image_turbo_bf16"; assert draw.best(["xl",own,"z","sub/klein"])==[own] and draw.best(["old","xl","sub/klein","z"])==["sub/klein","z"] and draw.best(["old","xl"])==["old","xl"]
    for name in draw.usable():
        for src in (None,"a.png"): check(draw.graph(name,"a dog",832,480,src=src,change=0.4))
    g=check(draw.graph("z","a dog",832,480,"zstyle",0.6)); assert g["lo"]["inputs"]["strength_model"]==0.6 and g["a"]["inputs"]["steps"]==8 and (g["l"]["inputs"]["width"],g["l"]["inputs"]["height"])==(832,480) and "fit" not in g
    g=draw.graph("xl","a dog",832,480); w,h=g["l"]["inputs"]["width"],g["l"]["inputs"]["height"]; assert 0.9e6<w*h<1.2e6 and abs(w/h-832/480)<0.05 and g["fit"]["inputs"]["width"]==832 and g["a"]["inputs"]["cfg"]==6
    assert draw.graph("xl-lightning","a dog",832,480)["a"]["inputs"]["steps"]==8 and draw.graph("sub/klein.safetensors","a dog",64,64,src="a.png",change=0.5)["s"]["inputs"]["steps"]==8
    for bad in (lambda: draw.graph("gone","x",64,64), lambda: draw.graph("z","x",64,64,"gone")):
        try: bad(); assert False
        except RuntimeError as e: assert "not installed" in str(e)
    print("ok: families, missing parts, style add-ons, graphs")
