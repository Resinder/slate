"""Slate planlama beyni: sinopsis -> yapısal sahne planı.
OpenAI-uyumlu sohbet API'si; backend değiştirilebilir (yerel Ollama varsayılan, Magnitude/Claude için sadece env).
Sadece stdlib kullanır (ComfyUI gömülü python -I -s altında çalışır)."""
import os, re, json, urllib.request

LLM_BASE  = os.getenv("SLATE_LLM_BASE", "http://127.0.0.1:11434/v1")
LLM_MODEL = os.getenv("SLATE_LLM_MODEL", "huihui_ai/qwen2.5-abliterate:14b")
LLM_KEY   = os.getenv("SLATE_LLM_KEY", "")

# a scene that continues starts from the previous scene's last frame; any other scene gets a first frame of its own
CONTINUES=('"continues":"true ONLY if this is the same uninterrupted shot as the previous scene (same place, same subject already in view), '
           'false when the place, time, subject or framing changes"')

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
    """Bir plan sözlüğünü doğrula+normalize et (LLM veya UI'dan düzenlenmiş). {style, scenes} veya boşsa None."""
    out=[s for s in map(normalize_scene, plan.get("scenes") or []) if s["visual"]]
    if not out: return None
    out[0]["continues"]=False
    return {"title":str(plan.get("title","")).strip()[:80], "style":str(plan.get("style","")).strip(), "scenes":out}

def _parse_plan(content):
    """LLM metninden planı çıkar+normalize et (markdown fence/çevre metne dayanıklı)."""
    return normalize_plan(json.loads(re.search(r'\{.*\}', content, re.S).group(0)))

def _plan(sysmsg, usr):
    for _ in range(2):  # a local model now and then returns broken JSON
        try: return _parse_plan(_llm_chat([{"role":"system","content":sysmsg},{"role":"user","content":usr}]))
        except Exception as e: print("planner:", repr(e)[:200])

def plan_film(synopsis, n_scenes, lang="English"):
    """Synopsis -> {style, scenes:[{visual,motion,seconds,narration,music_mood}]}. None if the LLM is unreachable.
    style = one visual style + recurring main character/world, kept identical across scenes (prepended to every scene prompt).
    lang = language for the narration lines (visual prompts stay English for the image/video model)."""
    sysmsg="You are a film director. Output ONLY valid JSON, no prose, no markdown fences."
    usr=(f"Synopsis: {synopsis}\nBreak into exactly {n_scenes} scenes. "
         "First define ONE consistent visual STYLE plus the recurring main CHARACTER/world description that must stay identical across every scene. "
         'Return a JSON object: {"title":"short film title, 2-5 words","style":"consistent visual style + main character/world description, English, reused in all scenes",'
         '"scenes":[{"visual":"English cinematic video prompt for THIS scene only (do NOT repeat the style text, it is added automatically)",'
         '"motion":"one of: static, dolly in, dolly out, orbit, crane up, slow zoom, handheld",'
         f'"seconds":5,"narration":"narration line for this scene in {lang}","music_mood":"short English music style/mood",{CONTINUES}}}]}}')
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
         "First define ONE consistent visual STYLE plus the product/brand look that stays identical across every scene. "
         'Return a JSON object: {"title":"short ad title, 2-5 words","style":"consistent visual style + product/brand look, English, reused in all scenes",'
         '"scenes":[{"visual":"English cinematic ad-shot prompt for THIS scene only (do NOT repeat the style text)",'
         '"motion":"one of: static, dolly in, dolly out, orbit, crane up, slow zoom, handheld",'
         f'"seconds":3,"narration":"short punchy voiceover for this scene in {lang}","music_mood":"short English music style/mood",{CONTINUES}}}]}}')
    return _plan(sysmsg, usr)
