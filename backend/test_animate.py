"""Self-check for animate.py: the user's own Wan 2.2 video models, two files each, and how the Models page shows, completes and deletes them (more on that in test_room.py). No engine and no internet needed."""
import os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.MODELS=TMP/"models"; config.DATA=TMP/"data"
import animate, models
from web import store

WAN={"patch_embedding.weight":[5120,36,1,2,2],"blocks.0.a":[1]}
FILES={
    "diffusion_models/wan2.2_fine_high_noise.safetensors": WAN, "diffusion_models/wan2.2_fine_low_noise.safetensors": WAN,
    "diffusion_models/sub/wan22_lightning_HIGH.safetensors": {"model.diffusion_model."+k:v for k,v in WAN.items()}, "diffusion_models/sub/wan22_lightning_LOW.safetensors": WAN,
    "diffusion_models/wan2.2_i2v_H_nvfp4.safetensors": WAN,
    "diffusion_models/wan2.2_lonely_low.safetensors": WAN,
    "diffusion_models/wan2.2_t2v_high.safetensors": {**WAN,"patch_embedding.weight":[5120,16,1,2,2]}, "diffusion_models/wan2.2_t2v_low.safetensors": {**WAN,"patch_embedding.weight":[5120,16,1,2,2]},  # starts from words only
    "diffusion_models/wan2.1_i2v.safetensors": {**WAN,"img_emb.proj.0.weight":[1]},
    "diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors": WAN, "diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors": WAN,  # Slate's own
}
models.header=lambda path: (FILES.get(Path(path).relative_to(config.MODELS).as_posix(),{"lora":[1]}),{})
WHOLE=(lambda h: len(h).to_bytes(8,"little")+h+b"\0"*2_000_000)(b'{"a":{"dtype":"U8","shape":[2000000],"data_offsets":[0,2000000]}}')
def put(path): f=config.MODELS/path; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(WHOLE)
def refused(words, fn, *a):
    try: fn(*a)
    except (RuntimeError,models.Problem,store.HTTPException) as e: assert words in str(getattr(e,"detail",e)),e
    else: raise AssertionError(f"nobody said: {words}")

if __name__=="__main__":
    for f in FILES: put(f)
    fine,quick,alone,low="wan2.2_fine_high_noise","sub/wan22_lightning_HIGH","wan2.2_i2v_H_nvfp4","wan2.2_lonely_high"
    all_=animate.all_models(); assert set(all_)=={fine,quick,alone,low},all_
    assert animate.halves(all_[fine])==["diffusion_models/wan2.2_fine_high_noise.safetensors","diffusion_models/wan2.2_fine_low_noise.safetensors"]
    assert not all_[low]["high"] and all_[alone]["other"].lower()=="wan2.2_i2v_l_nvfp4.safetensors" and animate.of("diffusion_models/sub/wan22_lightning_LOW.safetensors")==quick
    # the speed-up: from the name, until the user says otherwise. Only a model without it needs the add-ons that bring it
    lack=lambda n: [Path(f[1]).name for f in animate.missing(n,all_[n])]; loras=[Path(f[1]).name for f in animate.SET["files"] if f[2]=="loras"]
    assert not animate.usable() and set(lack(fine))-set(lack(quick))==set(loras) and lack(quick); refused("still needs",animate.pick,fine)
    for f in animate.SET["files"]:
        if f[2] not in (*models.MAIN,"loras"): put(f"{f[2]}/{Path(f[1]).name}")
    assert animate.usable()==[quick] and animate.pick(quick)=={"high":"sub/wan22_lightning_HIGH.safetensors","low":"sub/wan22_lightning_LOW.safetensors","fast":True}
    for f in loras: put(f"loras/{f}")
    assert sorted(animate.usable())==sorted([fine,quick]) and not animate.pick(fine)["fast"]
    refused("wan2.2_i2v_L_nvfp4",lambda: animate.pick(alone)); refused("not installed",animate.pick,"nobody")
    # Auto is Slate's own model while it is there
    assert animate.pick() is None and models.has("video"); (config.MODELS/"diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors").unlink(); assert animate.pick()["high"]; put("diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors")

    # LTX-2 is one of them once its files are here, and the last that Auto takes
    assert animate.auto()=="Wan 2.2" and animate.QUICK not in animate.usable(); refused("LTX-2 video is not installed",animate.pick,animate.QUICK); real=models.has
    models.has=lambda sid: sid=="quick" or real(sid)
    assert animate.usable()[-1]==animate.QUICK==animate.pick(animate.QUICK) and animate.pick() is None and animate.titles()[animate.QUICK]==animate.told()[animate.QUICK]["base"]=="LTX-2"
    models.has=lambda sid: sid=="quick"; own=animate.usable; animate.usable=lambda: [animate.QUICK]; assert animate.pick()==animate.QUICK and animate.auto()=="LTX-2"; models.has,animate.usable=real,own

    # on the Models page both files are one model
    models.start_scan=lambda *a: None; models.has_keys=lambda: {}; asked=[]
    models.remember("diffusion_models/wan2.2_fine_low_noise.safetensors",{"name":"Fine motion","words":[],"images":[],"base":models.ANIMATES,"site":"civitai","url":"u"})
    seen={i["pair"]:i for i in store.models_installed()["items"] if i.get("pair")}
    assert set(seen)==set(all_) and seen[fine]["name"]=="Fine motion" and seen[fine]["size"]==2*len(WHOLE) and len(seen[fine]["halves"])==2 and not seen[fine]["other"] and not seen[fine]["needs"]
    assert seen[alone]["other"].lower()=="wan2.2_i2v_l_nvfp4.safetensors" and animate.titles()[fine]=="Fine motion"
    assert set(animate.told())==set(animate.titles()) and set(animate.told()[fine])=={"base","image"}
    assert not any(i["path"]=="diffusion_models/wan2.2_fine_low_noise.safetensors" for i in store.models_installed()["items"])
    put("diffusion_models/krea2_x.safetensors"); vae="diffusion_models/minimax_h3_video_vae.safetensors"; FILES[vae]={"decoder.a":[1]}; put(vae); at={i["path"]:i for i in store.models_installed()["items"]}  # what Slate cannot use says why, and a VAE is no video model wherever it lies
    odd=at["diffusion_models/krea2_x.safetensors"]; assert odd["base"]=="Krea 2" and odd["unused"]["title"]=="Other kinds of picture models" and at[vae]["kind"]=="part" and not at[vae].get("unused") and not any(i.get("unused") for i in at.values() if i["works"]),at
    store.models_fast(fine,True); assert animate.pick(fine)["fast"]; store.models_fast(fine,False); assert not animate.pick(fine)["fast"]; refused("not installed",store.models_fast,"nobody",True)
    # one that lost its other half and came from nowhere we know: say what to look for
    models.fetch=lambda name,files: asked.append(files); refused("wan2.2_i2v_L_nvfp4",store.models_download,"parts","diffusion_models/wan2.2_i2v_H_nvfp4.safetensors",""); assert asked==[[]]
    # deleting takes both, and nothing else
    store.models_delete(["diffusion_models/wan2.2_fine_high_noise.safetensors"]); left={f.relative_to(config.MODELS).as_posix() for f in config.MODELS.rglob("*.safetensors")}
    assert not any("fine" in f for f in left) and set(FILES)-left=={f for f in FILES if "fine" in f}
    refused("not here any more",store.models_delete,["diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors"])  # it goes with its set
    print("ok: pairs, what they need, the speed-up, the Models page")
