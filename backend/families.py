"""Slate Studio — families: the kinds of picture models Slate can draw with, as data. A new kind is one entry in FAMILIES, and its text encoder and VAE in PARTS when they are new;
draw.py, suits.py, models.py and the page read everything they know about it from here. Add a file of it to test_draw.py.

file      how a model file is told: tensors it has, each with the second number of its shape, or None when any will do. Without "text" the file also has to bring its own text encoder and VAE
lora      how an add-on is told, by its tensors: (words in their names, a number in the shape of one of those or None), any of them
blocks    or by how many double and single blocks the model has: the smallest model that has all blocks of the add-on. Those stand here from small to large
text, vae the parts it needs, names in PARTS; type: what ComfyUI calls its text encoder
latent    the node that makes the empty picture; by_size: True when the steps depend on the size of the picture (Flux2Scheduler)
through   a node between the model and the sampler: (its class, its settings); without: the words about what not to draw, when they are not those of draw.py
mp        the megapixels it was taught on: it draws at that size and the picture is scaled. The others draw at any size
size      the bytes of a model file in full quality
quick     (words in a file name, how to draw then): made for few steps
bases     the models of this kind, as Civitai names them; the first one counts when nobody knows which it is.
          how: steps, cfg, sampler, scheduler and guidance, where that is not euler, simple and none; hf: its name on Hugging Face; named: words in a file name that tell it; good: what it is good at, for the page"""

_ZIT = "Comfy-Org/Z-Image-Turbo"
_KLEIN, _KLEIN_BASE = {"steps":4,"cfg":1}, {"steps":25,"cfg":4}  # base: the one that was not taught to be fast
_SDXL = {"steps":28,"cfg":6,"sampler":"dpmpp_2m","scheduler":"karras"}

FAMILIES = {
    "zimage": {"file":{"cap_embedder.1.weight":2560,"cap_pad_token":None},"lora":[(r"(?:^|_)layers_\d+_(?:attention|adaLN_modulation|feed_forward)",3840)],
        "text":("qwen_3_4b",),"type":"lumina2","vae":"ae","latent":"EmptySD3LatentImage","size":12.3e9,"bases":{
            "ZImageTurbo":{"how":{"steps":8,"cfg":1,"sampler":"res_multistep"},"hf":r"z-?_?image-?_?turbo","good":"lifelike and quick"},
            "ZImageBase":{"how":{"steps":30,"cfg":4},"named":r"^(?!.*turbo).*base"}}},
    "klein4": {"file":{"img_in.weight":128,"txt_in.weight":7680},"blocks":(5,20),
        "text":("qwen_3_4b",),"type":"flux2","vae":"flux2-vae","latent":"EmptyFlux2LatentImage","by_size":True,"size":7.75e9,"bases":{
            "Flux.2 Klein 4B":{"how":_KLEIN,"hf":r"flux\.?2-klein-(base-)?4b","good":"quick, for smaller cards"},
            "Flux.2 Klein 4B-base":{"how":_KLEIN_BASE,"named":"base"}}},
    "klein9": {"file":{"img_in.weight":128,"txt_in.weight":12288},"blocks":(8,24),
        "text":("qwen_3_8b",),"type":"flux2","vae":"flux2-vae","latent":"EmptyFlux2LatentImage","by_size":True,"size":18.2e9,"bases":{
            "Flux.2 Klein 9B":{"how":_KLEIN,"hf":r"flux\.?2-klein-(base-)?9b","good":"lifelike"},
            "Flux.2 Klein 9B-base":{"how":_KLEIN_BASE,"named":"base"}}},
    "flux": {"file":{"img_in.weight":64,"txt_in.weight":4096,"vector_in.in_layer.weight":None},"blocks":(19,38),
        "text":("t5xxl","clip_l"),"type":"flux","vae":"ae","latent":"EmptySD3LatentImage","size":23.8e9,"bases":{
            "Flux.1 D":{"how":{"steps":20,"cfg":1,"guidance":3.5},"hf":r"flux\.?1-dev","good":"lifelike, slower"},
            "Flux.1 S":{"how":{"steps":4,"cfg":1},"hf":r"flux\.?1-schnell","named":"schnell"}}},
    "sdxl": {"file":{"input_blocks.0.0.weight":4,"input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight":2048},  # 9 instead of 4: for retouching only
        "lora":[(r"(?:input|output|middle|down|up|mid)_block.*attn2_to_k_(?:lora_down|lora_A)",2048),(r"^lora_te2_",None)],
        "latent":"EmptyLatentImage","mp":1.05,"size":6.9e9,"quick":("lightning|hyper|turbo|dmd|lcm",{"steps":8,"cfg":2}),"bases":{
            "SDXL 1.0":{"how":_SDXL,"hf":r"^(?!.*(illustrious|pony|noobai)).*(stable-diffusion-xl|sdxl)","good":"all styles"},
            "Illustrious":{"how":_SDXL,"hf":"illustrious","good":"anime"},"Pony":{"how":_SDXL,"hf":"pony","good":"cartoon and anime"},"NoobAI":{"how":_SDXL,"hf":"noobai","good":"anime"}}},
    "sd15": {"file":{"input_blocks.0.0.weight":4,"input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight":768},
        "lora":[(r"(?:input|output|middle|down|up|mid)_block.*attn2_to_k_(?:lora_down|lora_A)",768)],
        "latent":"EmptyLatentImage","mp":0.4,"size":2.1e9,"bases":{
            "SD 1.5":{"how":{**_SDXL,"steps":25,"cfg":7},"hf":"stable-diffusion-v1-5","good":"older, for small cards"}}},
    "moss": {"file":{"shared_block_modulation.weight":None,"layers.0.proj.ffn_up_gate.weight":None},"lora":[(r"(?:^|_)layers_\d+_proj_",None)],
        "text":("qwen3.5_9b",),"type":"moss_image","vae":"flux2-vae","latent":"EmptyFlux2LatentImage","through":("SkipLayerGuidanceDiTSimple",{"double_layers":"","single_layers":"22","start_percent":0,"end_percent":0.5}),"without":"","size":10.2e9,"bases":{
            "MOSS Image":{"how":{"steps":25,"cfg":2.5,"sampler":"er_sde"},"hf":r"moss-?_?image","good":"anime, manga and ink drawings, slower"}}},
}
PARTS = {  # text encoders and VAEs that picture models share: repository, path in it, model folder, bytes
    "qwen_3_4b": (_ZIT,"split_files/text_encoders/qwen_3_4b.safetensors","text_encoders",8044982048),
    "qwen_3_8b": ("Comfy-Org/flux2-klein-9B","split_files/text_encoders/qwen_3_8b_fp8mixed.safetensors","text_encoders",8664848742),
    "t5xxl": ("comfyanonymous/flux_text_encoders","t5xxl_fp8_e4m3fn_scaled.safetensors","text_encoders",5157348688),
    "clip_l": ("comfyanonymous/flux_text_encoders","clip_l.safetensors","text_encoders",246144152),
    "qwen3.5_9b": ("Comfy-Org/MOSS-Image","text_encoders/qwen3.5_9b_w4a8_gptq.safetensors","text_encoders",7343591088),
    "ae": (_ZIT,"split_files/vae/ae.safetensors","vae",335304388),
    "flux2-vae": ("Comfy-Org/flux2-dev","split_files/vae/flux2-vae.safetensors","vae",336213556),
}

# ---------------- the same, as the others ask for it ----------------
OF_BASE = {b:f for f,x in FAMILIES.items() for b in x["bases"]}  # base model -> family
BASES = {b:i["how"] for x in FAMILIES.values() for b,i in x["bases"].items()}
HF_BASES = tuple((i["hf"],b) for x in FAMILIES.values() for b,i in x["bases"].items() if "hf" in i)
GOOD = {b:i["good"] for x in FAMILIES.values() for b,i in x["bases"].items() if "good" in i}
