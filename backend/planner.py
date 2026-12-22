"""Writes the storyboard: synopsis -> scenes.
Any OpenAI-compatible chat API works (local Ollama by default, others through SLATE_LLM_*).
Standard library only, because it runs in ComfyUI's embedded Python."""
import os, re, json, uuid, urllib.request
from config import MOTION_EN, SHOTS, ANGLES, LENSES, LIGHTS, TRANSITIONS

LLM_BASE  = os.getenv("SLATE_LLM_BASE", "http://127.0.0.1:11434/v1")
LLM_MODEL = os.getenv("SLATE_LLM_MODEL", "huihui_ai/qwen2.5-abliterate:14b")
LLM_KEY   = os.getenv("SLATE_LLM_KEY", "")

# a scene that continues starts from the previous scene's last frame; any other scene gets a first frame of its own
CONTINUES=('"continues":"true ONLY if this is the same uninterrupted shot as the previous scene (same place, same subject already in view), '
           'false when the place, time, subject or framing changes"')

# The picture model draws whatever the text names, so a character described in the style turns up in every scene, also instead of another one.
LOOK=('"style":"the visual style only, such as: 35 mm film, soft morning light, muted greens, 1930s. Name NO person, animal, object or place here, it is added to every scene",'
      '"cast":[{"name":"short name as the scenes use it","kind":"person, place or object (an animal counts as person)","look":"what it looks like in every scene: age, build, hair, clothes, material, colours; under 20 words"}]')
_one=lambda table: ", ".join(k for k in table)
SCENE=('"visual":"what the camera sees in THIS scene, English, present tense: who is there, one clear action, the place, the time of day. Do NOT repeat the style or the looks, they are added automatically",'
       '"cast":["names from the cast above that are visible in this scene; whatever is named here must have an entry with a look above"],'
       '"blocking":"where each one is in the frame and which way they face, under 15 words",'
       f'"shot":"one of: {_one(SHOTS)}","angle":"one of: {_one(ANGLES)}","light":"one of: {_one(LIGHTS)}","motion":"one of: {_one(MOTION_EN)}"')

def _line(dialogue, narration, lang):
    if not dialogue: return f'"narration":"{narration}"'
    return ('"speaker":"the name from the cast of the one person who speaks in this scene, seen from the front in a medium shot or close-up; empty when a narrator tells it",'
            f'"narration":"what the speaker says in this scene in {lang}, 5-14 spoken words in the first person, without quotation marks or name; or the narrator\'s line when there is no speaker"')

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
    pick=lambda k,table,none="": v if (v:=str(s.get(k) or "").lower().strip()) in table else none
    return {"visual":str(s.get("visual","")).strip(),"motion":pick("motion",MOTION_EN,"static"),"shot":pick("shot",SHOTS),"angle":pick("angle",ANGLES),
        "lens":pick("lens",LENSES),"light":pick("light",LIGHTS),"enter":pick("enter",TRANSITIONS),"blocking":str(s.get("blocking") or "").strip()[:500],"ending":str(s.get("ending") or "").strip()[:1000],
        "cast":list(dict.fromkeys(str(c) for c in s.get("cast") or [] if isinstance(c,str)))[:8],"speaker":str(s.get("speaker") or ""),"lips":s.get("lips") is not False,
        "seconds":max(2,min(30,int(float(s.get("seconds") or 5)))),
        "narration":str(s.get("narration","")).strip(),"music_mood":str(s.get("music_mood","")).strip(),
        "continues":str(s.get("continues","")).lower()=="true"}

KINDS = ("person","place","object")
def normalize_plan(plan):
    """Check and complete what the writer made: {title, style, cast, scenes}, or None when there is no scene in it.
    Scenes name the cast members they show by id. Someone without a look is only a name in the scene's text."""
    cast={}; out=[]
    for c in plan.get("cast") or []:
        c=c if isinstance(c,dict) else {}; name=str(c.get("name") or "").strip()[:60]; look=str(c.get("look") or "").strip(" .")
        if name and look: cast.setdefault(name.lower(),{"id":uuid.uuid4().hex[:6],"kind":c["kind"] if c.get("kind") in KINDS else "person","name":name[:1].upper()+name[1:],"look":look})
    who=lambda name: cast.get(str(name or "").strip().lower(),{}).get("id","")
    for raw in plan.get("scenes") or []:
        s=normalize_scene(raw)
        if not s["visual"]: continue
        s["cast"]=[c for c in dict.fromkeys(who(n) for n in raw.get("cast") or []) if c]; s["speaker"]=who(raw.get("speaker"))
        if s["speaker"] and s["speaker"] not in s["cast"]: s["cast"].insert(0,s["speaker"])
        out.append(s)
    if not out: return None
    out[0]["continues"]=False
    return {"title":str(plan.get("title","")).strip()[:80], "style":str(plan.get("style","")).strip(), "cast":list(cast.values()), "scenes":out}

def _parse_plan(content):
    """The plan in the model's answer, also when there is other text or a code fence around it."""
    return normalize_plan(json.loads(re.search(r'\{.*\}', content, re.S).group(0)))

def _plan(sysmsg, usr):
    for _ in range(2):  # a local model now and then returns broken JSON
        try: return _parse_plan(_llm_chat([{"role":"system","content":sysmsg},{"role":"user","content":usr}]))
        except Exception as e: print("planner:", repr(e)[:200])

def plan_film(synopsis, n_scenes, lang="English", dialogue=False):
    """Synopsis -> a plan (see normalize_plan). None if the LLM is unreachable.
    style = the visual style, put in front of every scene's prompt. dialogue: the characters speak, instead of a narrator.
    lang = language for the narration lines (visual prompts stay English for the image/video model)."""
    sysmsg="You are a film director. Output ONLY valid JSON, no prose, no markdown fences."
    usr=(f"Synopsis: {synopsis}\nBreak into exactly {n_scenes} scenes. "
         "First define ONE visual style and the CAST: one entry for EACH character, creature, important object or place that appears in more than one scene, not only the hero. Vary the shots and angles as a real director does. "
         f'Return a JSON object: {{"title":"short film title, 2-5 words",{LOOK},'
         f'"scenes":[{{{SCENE},'
         f'"seconds":5,{_line(dialogue,"narration line for this scene in "+lang+", 8-14 words, telling the story instead of describing the picture, never repeating an earlier line",lang)},"music_mood":"short English music style/mood",{CONTINUES}}}]}}')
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

def plan_ad(brief, n_scenes, lang="English", cta="", dialogue=False):
    """Product/brief -> {style, scenes} tuned for a short commercial. Same shape as plan_film (reuses the render pipeline).
    Scene 1 is a hook; the last scene delivers the call to action."""
    sysmsg="You are a creative director for short video ads. Output ONLY valid JSON, no prose, no markdown fences."
    cta_txt=f' The call to action is: "{cta}".' if cta.strip() else ""
    usr=(f"Product / brief: {brief}\nCreate a punchy {n_scenes}-scene commercial. "
         f"Scene 1 must be a strong hook; the final scene delivers the call to action.{cta_txt} "
         "Keep it energetic and product-focused, short beats. "
         "First define ONE visual style and the CAST: the product, and every person or place that appears in more than one scene. "
         f'Return a JSON object: {{"title":"short ad title, 2-5 words",{LOOK},'
         f'"scenes":[{{{SCENE},'
         f'"seconds":3,{_line(dialogue,"punchy voiceover for this scene in "+lang+", 4-9 words, never repeating an earlier line",lang)},"music_mood":"short English music style/mood",{CONTINUES}}}]}}')
    return _plan(sysmsg, usr)
