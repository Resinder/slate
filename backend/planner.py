"""Writes the storyboard: synopsis -> scenes.
Any OpenAI-compatible chat API works (local Ollama by default, others through SLATE_LLM_*).
Standard library only, because it runs in ComfyUI's embedded Python."""
import os, re, json, urllib.request

LLM_BASE  = os.getenv("SLATE_LLM_BASE", "http://127.0.0.1:11434/v1")
LLM_MODEL = os.getenv("SLATE_LLM_MODEL", "huihui_ai/qwen2.5-abliterate:14b")
LLM_KEY   = os.getenv("SLATE_LLM_KEY", "")

# a scene that continues starts from the previous scene's last frame; any other scene gets a first frame of its own
CONTINUES=('"continues":"true ONLY if this is the same uninterrupted shot as the previous scene (same place, same subject already in view), '
           'false when the place, time, subject or framing changes"')

# The picture model draws whatever the text names, so a character described in the style turns up in every scene, also instead of another one.
LOOK=('"style":"the visual style only, such as: 35 mm film, soft morning light, muted greens, 1930s. Name NO person, animal, object or place here, it is added to every scene",'
      '"cast":[{"name":"short name as the scenes use it","look":"what this recurring character or product looks like: age, build, hair, clothes, material, colours; under 20 words"}]')
SCENE=('"visual":"what the camera sees in THIS scene, English, present tense: who is there, one clear action, the place, the time of day. Do NOT repeat the style or the looks, they are added automatically",'
       '"cast":["names from the cast above that are visible in this scene; whoever is named here must have an entry with a look above"],"motion":"one of: static, dolly in, dolly out, orbit, crane up, slow zoom, handheld"')

def _llm_chat(messages, timeout=300):
    body={"model":LLM_MODEL,"messages":messages,"stream":False,"temperature":0.7}
    h={"Content-Type":"application/json"}
    if LLM_KEY: h["Authorization"]="Bearer "+LLM_KEY
    post=lambda url,body,timeout: urllib.request.urlopen(urllib.request.Request(url,data=json.dumps(body).encode(),headers=h),timeout=timeout).read()
    r=json.loads(post(LLM_BASE+"/chat/completions",body,timeout))
    if ":11434" in LLM_BASE:  # Ollama ignores keep_alive on this endpoint, and would keep the model on the GPU for 5 minutes
        try: post(LLM_BASE.removesuffix("/v1")+"/api/generate",{"model":LLM_MODEL,"keep_alive":0},30)
        except Exception as e: print("unload:", repr(e)[:200])
    return r["choices"][0]["message"]["content"]

def normalize_scene(s):
    return {"visual":str(s.get("visual","")).strip(),"motion":str(s.get("motion","static")).lower().strip(),
        "seconds":max(2,min(30,int(float(s.get("seconds") or 5)))),
        "narration":str(s.get("narration","")).strip(),"music_mood":str(s.get("music_mood","")).strip(),
        "continues":str(s.get("continues","")).lower()=="true"}

def normalize_plan(plan):
    """Check and complete what the writer made: {title, style, scenes}, or None when there is no scene in it.
    The look of a cast member goes into the scenes that show it, so it is the same everywhere and can be edited there."""
    looks={str(c.get("name","")).strip().lower():str(c.get("look","")).strip(" .") for c in plan.get("cast") or [] if isinstance(c,dict)}; out=[]
    for raw in plan.get("scenes") or []:
        s=normalize_scene(raw)
        if not s["visual"]: continue
        for name in dict.fromkeys(str(n).strip() for n in raw.get("cast") or []):
            if looks.get(name.lower()): s["visual"]=f"{s['visual'].rstrip(' .')}. {name[:1].upper()+name[1:]}: {looks[name.lower()]}"
        out.append(s)
    if not out: return None
    out[0]["continues"]=False
    return {"title":str(plan.get("title","")).strip()[:80], "style":str(plan.get("style","")).strip(), "scenes":out}

def _parse_plan(content):
    """The plan in the model's answer, also when there is other text or a code fence around it."""
    return normalize_plan(json.loads(re.search(r'\{.*\}', content, re.S).group(0)))

def _plan(sysmsg, usr):
    for _ in range(2):  # a local model now and then returns broken JSON
        try: return _parse_plan(_llm_chat([{"role":"system","content":sysmsg},{"role":"user","content":usr}]))
        except Exception as e: print("planner:", repr(e)[:200])

def plan_film(synopsis, n_scenes, lang="English"):
    """Synopsis -> {style, scenes:[{visual,motion,seconds,narration,music_mood}]}. None if the LLM is unreachable.
    style = the visual style, put in front of every scene's prompt. Characters are described in the scenes that show them.
    lang = language for the narration lines (visual prompts stay English for the image/video model)."""
    sysmsg="You are a film director. Output ONLY valid JSON, no prose, no markdown fences."
    usr=(f"Synopsis: {synopsis}\nBreak into exactly {n_scenes} scenes. "
         "First define ONE visual style and the CAST: one entry for EACH character, creature or important object that appears in more than one scene, not only the hero. "
         f'Return a JSON object: {{"title":"short film title, 2-5 words",{LOOK},'
         f'"scenes":[{{{SCENE},'
         f'"seconds":5,"narration":"narration line for this scene in {lang}, 8-14 words, telling the story instead of describing the picture, never repeating an earlier line","music_mood":"short English music style/mood",{CONTINUES}}}]}}')
    return _plan(sysmsg, usr)

def pick_model(hint, candidates):
    """Pick the best image model for the given style/brief from candidates. Trivial if 0-1; LLM chooses otherwise."""
    cands=[c for c in (candidates or []) if c]
    if not cands: return "z_image_turbo_bf16"
    if len(cands)==1: return cands[0]
    try:
        c=_llm_chat([{"role":"system","content":"You choose the best text-to-image model for a style. Reply with ONLY the exact model name from the list, nothing else."},
                     {"role":"user","content":f"Style/brief: {hint}\nAvailable models: {cands}\nWhich one best fits this style? Reply only the name."}], timeout=120)
        name=c.strip().strip('"').splitlines()[0].strip()
        return name if name in cands else cands[0]
    except Exception:
        return cands[0]

def plan_ad(brief, n_scenes, lang="English", cta=""):
    """Product/brief -> {style, scenes} tuned for a short commercial. Same shape as plan_film (reuses the render pipeline).
    Scene 1 is a hook; the last scene delivers the call to action."""
    sysmsg="You are a creative director for short video ads. Output ONLY valid JSON, no prose, no markdown fences."
    cta_txt=f' The call to action is: "{cta}".' if cta.strip() else ""
    usr=(f"Product / brief: {brief}\nCreate a punchy {n_scenes}-scene commercial. "
         f"Scene 1 must be a strong hook; the final scene delivers the call to action.{cta_txt} "
         "Keep it energetic and product-focused, short beats. "
         "First define ONE visual style and the CAST: the product, and every person who appears in more than one scene. "
         f'Return a JSON object: {{"title":"short ad title, 2-5 words",{LOOK},'
         f'"scenes":[{{{SCENE},'
         f'"seconds":3,"narration":"punchy voiceover for this scene in {lang}, 4-9 words, never repeating an earlier line","music_mood":"short English music style/mood",{CONTINUES}}}]}}')
    return _plan(sysmsg, usr)
