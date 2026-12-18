"""Slate planlama beyni: sinopsis -> yapısal sahne planı.
OpenAI-uyumlu sohbet API'si; backend değiştirilebilir (yerel Ollama varsayılan, Magnitude/Claude için sadece env).
Sadece stdlib kullanır (ComfyUI gömülü python -I -s altında çalışır)."""
import os, re, json, urllib.request

LLM_BASE  = os.getenv("SLATE_LLM_BASE", "http://127.0.0.1:11434/v1")
LLM_MODEL = os.getenv("SLATE_LLM_MODEL", "huihui_ai/qwen2.5-abliterate:14b")
LLM_KEY   = os.getenv("SLATE_LLM_KEY", "")

def _llm_chat(messages, timeout=300):
    body={"model":LLM_MODEL,"messages":messages,"stream":False,"keep_alive":0,"options":{"temperature":0.7}}
    h={"Content-Type":"application/json"}
    if LLM_KEY: h["Authorization"]="Bearer "+LLM_KEY
    r=json.loads(urllib.request.urlopen(urllib.request.Request(LLM_BASE+"/chat/completions",
        data=json.dumps(body).encode(),headers=h),timeout=timeout).read())
    return r["choices"][0]["message"]["content"]

def _parse_plan(content):
    """LLM metninden sahne planını çıkar+normalize et (markdown fence/çevre metne dayanıklı). Boş -> None."""
    plan=json.loads(re.search(r'\{.*\}', content, re.S).group(0))
    out=[]
    for s in plan.get("scenes",[])[:8]:
        vis=str(s.get("visual","")).strip()
        if not vis: continue
        out.append({"visual":vis,"motion":str(s.get("motion","static")).lower().strip(),
            "seconds":max(2,min(10,int(float(s.get("seconds") or 5)))),
            "narration":str(s.get("narration","")).strip(),"music_mood":str(s.get("music_mood","")).strip()})
    return out or None

def plan_film(synopsis, n_scenes):
    """Sinopsis -> [{visual,motion,seconds,narration,music_mood}]. LLM erişilemezse None (çağıran naive bölmeye düşer)."""
    sysmsg="You are a film director. Output ONLY valid JSON, no prose, no markdown fences."
    usr=(f"Synopsis: {synopsis}\nBreak into exactly {n_scenes} scenes. "
         'Return a JSON object: {"scenes":[{"visual":"English cinematic video prompt",'
         '"motion":"one of: static, dolly in, dolly out, orbit, crane up, slow zoom, handheld",'
         '"seconds":5,"narration":"Turkish narration line for this scene","music_mood":"short English music style/mood"}]}')
    try:
        return _parse_plan(_llm_chat([{"role":"system","content":sysmsg},{"role":"user","content":usr}]))
    except Exception:
        return None
