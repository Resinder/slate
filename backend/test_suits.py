"""Self-check for suits.py: which version and which file somebody gets who knows nothing about either. python test_suits.py"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent)); import suits as S

def pc(gpu, vram, ram=32): return {"gpu":gpu,"vram":vram*S.GB,"ram":ram*S.GB}
RTX50,RTX30,NONE=pc("NVIDIA GeForce RTX 5070 Ti",16),pc("NVIDIA GeForce RTX 3060",12),pc("",0,0)
def files(base, hw, *all_): return S.rank([{"name":n,"size":round(gb*1e9),"part":part,"grade":S.grade(n,"",gb*1e9,base),"fit":S.fit(S.load(n,gb*1e9,base),hw)} for n,gb,part in all_],hw)
def best(base, hw, *all_): f=files(base,hw,*[(*a,"")[:3] for a in all_])[0]; return f["name"],f["why"]

def test_grades():
    for name,fp,gb,base,want in (("zit_nvfp4.safetensors","",4.5,"ZImageTurbo","nvfp4"),("zit-fp8_e4m3fn.safetensors","fp16",6.2,"ZImageTurbo","fp8"),("zit_int8_convrot.safetensors","",6.2,"ZImageTurbo","int8"),
        ("zit.safetensors","fp8",6.2,"ZImageTurbo","fp8"),("zit.safetensors","",6.2,"ZImageTurbo","fp8"),("zit.safetensors","",12.3,"ZImageTurbo","full"),("zit_fp32.safetensors","",24.6,"ZImageTurbo","fp32"),
        ("zit_fp32.safetensors","",12.3,"ZImageTurbo","full"),("svdq-int4_r32-zit.safetensors","",3.6,"ZImageTurbo","nf4"),("own.safetensors","",3,"","full")): assert S.grade(name,fp,gb*1e9,base)==want,(name,gb,S.grade(name,fp,gb*1e9,base))
    assert [S.cardage(g) for g in ("NVIDIA GeForce RTX 5070 Ti","NVIDIA GeForce RTX 4060 Laptop GPU","NVIDIA GeForce RTX 3090","AMD Radeon RX 9070","")]==[50,40,0,0,0]

def test_files():
    zit=(("zit_nvfp4.safetensors",4.5),("zit_fp8.safetensors",6.2),("zit_bf16.safetensors",12.3),("ae.safetensors",.3,"VAE"))
    name,why=best("ZImageTurbo",RTX50,*zit); assert name=="zit_bf16.safetensors" and why.startswith("Full quality"),(name,why)
    name,why=best("ZImageTurbo",RTX30,*zit); assert name=="zit_fp8.safetensors" and "almost the same" in why,(name,why)
    name,why=best("ZImageTurbo",pc("NVIDIA GeForce RTX 4050",7),*zit); assert name=="zit_nvfp4.safetensors" and "loses some detail" in why,(name,why)
    # two of one size: the one that the card counts with
    two=("flux_int8.safetensors",12),("flux_fp8.safetensors",12); assert best("Flux.1 D",RTX50,*two)[0]=="flux_fp8.safetensors" and best("Flux.1 D",pc("NVIDIA GeForce RTX 3090",24),*two)[0]=="flux_int8.safetensors"
    assert best("SDXL 1.0",pc("NVIDIA GeForce RTX 4060",8),("sdxl.safetensors",6.9))[1].startswith("Full quality")  # its text encoder leaves the card before it draws
    name,why=best("Flux.1 D",pc("NVIDIA GeForce RTX 4060",8),("flux.safetensors",23.8),("flux_fp8.safetensors",12)); assert name=="flux_fp8.safetensors" and "slowly" in why,(name,why)
    assert "too large" in best("Flux.1 D",pc("NVIDIA GeForce RTX 3050",4,8),("flux_fp8.safetensors",12))[1]
    name,why=best("ZImageTurbo",NONE,*zit); assert name=="zit_bf16.safetensors" and "cannot tell" in why
    assert best("ZImageTurbo",RTX50,("zit_inpainting.safetensors",12.3),("zit_fp8.safetensors",6.2))[0]=="zit_fp8.safetensors"  # for a special job

def test_versions():
    def v(name, at, gb=12.3, base="ZImageTurbo", sold=""): return {"name":name,"at":at,"base":base,"paid":sold,"files":files(base,RTX50,(f"{name}.safetensors",gb,""))}
    def pick(*versions, **more): return S.pick(list(versions),RTX50,**more)
    old=v("v1","2026-01"); assert pick(v("v2","2026-02"),old)==(0,"")
    n,why=pick(v("v3","2026-03",sold="always"),v("v2","2026-02",sold="2099-01-01"),old); assert n==2 and why.startswith("The newer versions are not free"),(n,why)
    assert pick(v("v2","2026-02",sold="always"),v("v1","2026-01",sold="always"))[0]==0
    n,why=pick(v("v2","2026-02",23.8,"Flux.1 D"),v("v1","2026-01",12,"Flux.1 D")); assert n==1 and "fits your card" in why,(n,why)
    n,why=pick(v("other","2026-02",base="Krea 2 Turbo"),old); assert n==1 and "Z-Image Turbo, which Slate Studio can work with" in why,(n,why)
    n,why=pick(v("v2 NVFP4","2026-02",4.5),v("v2 FP8","2026-02",6.2),v("v2 BF16","2026-02")); assert n==2 and "alike" in why,(n,why)  # one version in three sizes
    assert pick(v("v2","2026-02",6.2),old)[0]==0  # a new one that fits goes before an old one in full quality
    assert pick(v("v2 inpainting","2026-02"),old)[0]==1
    two=v("a","2026-02",.1,"Pony"),v("b","2026-01",.1); n,why=pick(*two,lora=True,own=["ZImageTurbo"]); assert n==1 and "which you have" in why,(n,why)
    n,why=pick(*two,lora=True,own=["Pony"],asked=["ZImageTurbo"]); assert n==1 and "searched for" in why,(n,why)

def test_paid():
    until=lambda at: {"paidAccess":{"permanent":False,"endsAt":at}}
    assert [S.paid(v) for v in ({},{"paidAccess":None},{"paidAccess":{"permanent":True,"endsAt":None}},until("2099-01-01T06:29:02.348Z"),until("2020-01-01T06:29:02.348Z"))]==["","","always","2099-01-01T06:29:02.348Z",""]
    assert S.day("2027-01-01T06:29:02.348Z")=="1 January 2027" and S.day("soon")==""

def test_unused():
    """Why Slate cannot use a model, for somebody who knows no model names."""
    for kind,base,name,want in (("video","MiniMax H3","any","MiniMax H3"),("video","","dasiwa_minimax_h3_ref2va_int4.safetensors","MiniMax H3"),("lora","MiniMax H3","camera","MiniMax H3"),("video","MiniMaxAI/MiniMax-H3","x","MiniMax H3"),("video","Hunyuan Video","any","Hunyuan Video"),("video","","hunyuan_video_t2v_720p.safetensors","Hunyuan Video"),("lora","Hunyuan Video","4 steps","Hunyuan Video"),
        ("picture","Krea 2","Krea 2 Turbo","Other kinds of picture models"),("picture","","anima_v1.safetensors","Other kinds of picture models"),("picture","","mystery.safetensors","Nobody says what these are"),
        ("video","Wan Video 2.2 T2V-A14B","x","Videos from words alone"),("video","","wan2.2_t2v_high_noise.safetensors","Videos from words alone"),("video","Wan Video 2.2 TI2V-5B","x","Other kinds of video models"),("video","LTXV 2.3","x","Other kinds of video models"),
        ("video","Wan Video 2.2 I2V-A14B","x","Half a model"),("music","","ace_step_v1_3.5b.safetensors","Slate Studio has its own"),("picture","","stable-audio-open-1.0.safetensors","Slate Studio has its own"),("picture","","seedvr2_3b_fp16.safetensors","Slate Studio has its own"),
        ("lora","Wan Video 2.2 I2V-A14B","lightx2v 4 steps","Add-ons for speed"),("lora","Wan Video 14B t2v","film grain","Add-ons for videos"),("lora","","wan22-orbit.safetensors","Add-ons for videos"),("lora","Pony","ink","Add-ons that wait for a model"),
        ("lora","Krea 2","ink","Add-ons for other kinds of models"),("lora","","ink","Nobody says what these are"),("picture","ZImageTurbo","x","The kind is right, the file is not")):
        got=S.unused(kind,base,name); assert got["title"]==want and got["text"].endswith("."),(kind,base,name,got)
    assert all(S.unused("video",b,"")["url"].endswith("/LICENSE") for b in ("MiniMax H3","Hunyuan Video")) and "url" not in S.unused("picture","Krea 2","")
    through=lambda *a: S.unused(*a).get("flow",False); assert through("picture","Krea 2","") and through("lora","Krea 2","") and through("video","CogVideoX","") and not any(through(*a) for a in (("video","MiniMax H3",""),("video","Hunyuan Video",""),("picture","MiniMax H3",""),("lora","Wan Video 2.2 I2V-A14B","lightning"),("video","Wan Video 2.2 T2V-A14B",""),("picture","","who knows")))
    assert [S.base_of(b,n) for b,n in (("Pony","anima"),("","anima_v1"),("","panorama"),("","dasiwa_minimax_h3_x"),("","my_krea2_fp8"),("","wan2.2_t2v_low"),("","thing"))]==["Pony","Anima","","MiniMax H3","Krea 2","Wan Video 2.2 T2V-A14B",""]

test_grades(); test_files(); test_versions(); test_paid(); test_unused(); print("ok: grades, the best file, the best version, what is sold, why something cannot be used")
