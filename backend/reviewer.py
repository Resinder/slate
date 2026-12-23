"""Scene check: does a frame of the finished clip show what the scene describes? A vision model answers.
Local Ollama by default, changeable with SLATE_VLM_*. Standard library only."""
import os, re, json, base64, urllib.request

VLM_BASE  = os.getenv("SLATE_VLM_BASE", "http://127.0.0.1:11434")  # Ollama native API
VLM_MODEL = os.getenv("SLATE_VLM_MODEL", "gemma4:12b")

def _parse_verdict(content):
    """The verdict in the model's answer: {match 0-100, depicts, issues}."""
    d=json.loads(re.search(r'\{.*\}', content, re.S).group(0))
    return {"match":max(0,min(100,int(float(d.get("match",0) or 0)))),
            "depicts":str(d.get("depicts","")).strip()[:200],
            "issues":str(d.get("issues","")).strip()[:200]}

def improve(verdict, threshold, retries, attempt):
    """Self-correct one scene: call attempt(n) -> (clip, verdict) until the score reaches threshold or retries run out.
    Returns (best_clip, best_verdict); best_clip is None when no attempt beat the original."""
    best=None
    for n in range(1,retries+1):
        if verdict.get("match") is None or verdict["match"]>=threshold: break
        try: clip,v=attempt(n)
        except Exception: continue  # a failed attempt never costs the scene we already have
        if v and (v.get("match") or 0)>verdict["match"]: best,verdict=clip,{**v,"regenerated":True}
    return best,verdict

def unload():
    try: urllib.request.urlopen(urllib.request.Request(VLM_BASE+"/api/generate",data=json.dumps({"model":VLM_MODEL,"keep_alive":0}).encode()),timeout=30).read()
    except Exception as e: print("unload:", repr(e)[:200])

LOOK = {"person":"the person: age, hair, face, build and clothes. Do not guess who it is", "place":"the place: what it is, its materials, colours, light and weather",
        "object":"the object: what it is, its shape, material, colours and size",
        "scene":"the picture: photo, drawing or painting, the place, the light and weather, then each person or thing in it with age, hair, clothes and colours, and what they do. Do not guess who anyone is"}
def describe(pic, kind, more=False):
    """What is in a picture, in the words a picture model needs to draw it again. A list of pictures: moments of one video. more: see verify_scene."""
    pics=pic if isinstance(pic,list) else [pic]; what=LOOK[kind]+(". The pictures are moments of ONE video, from its start to its end: say once what stays the same, and then what happens, as one action. Never write about frames, pictures or a video" if len(pics)>1 else "")
    body={"model":VLM_MODEL,"stream":False,"keep_alive":60 if more else 0,"think":False,"messages":[{"role":"user","images":[base64.b64encode(open(p,"rb").read()).decode() for p in pics],
        "content":f"Describe {what}. It is for a picture model that has to draw it again. At most {70 if kind=="scene" else 35} English words in one phrase, no introduction, nothing about the camera or mood."}]}
    r=urllib.request.Request(VLM_BASE+"/api/chat",data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
    return json.loads(urllib.request.urlopen(r,timeout=300).read())["message"]["content"].strip().strip('"').rstrip(".")[:1000]

def verify_scene(frame_path, intended_visual, narration="", more=False):
    """Does the frame show what was meant? {match 0-100, depicts, issues}, or None when the model cannot be reached.
    more: another picture follows, so the model stays loaded for it."""
    try:
        img=base64.b64encode(open(frame_path,"rb").read()).decode()
        prompt=("Intended scene: "+intended_visual
                +("\nNarration (context for this scene): "+narration if narration else "")
                +'\nThe image is ONE still frame from the middle of this scene\'s video clip: judge subject, setting, framing and style, '
                 'and do not lower the score for camera movement or action over time, which a still cannot show.'
                 '\nDoes the image match the intended scene and its context? Reply ONLY JSON '
                 '{"match":0-100,"depicts":"what you actually see, short","issues":"mismatch vs intended, or none"}')
        body={"model":VLM_MODEL,"stream":False,"keep_alive":60 if more else 0,
              "messages":[{"role":"user","content":prompt,"images":[img]}]}
        r=json.loads(urllib.request.urlopen(urllib.request.Request(VLM_BASE+"/api/chat",
            data=json.dumps(body).encode(),headers={"Content-Type":"application/json"}),timeout=300).read())
        return _parse_verdict(r["message"]["content"])
    except Exception:
        return None
