"""Slate Studio — the writer works on a storyboard that exists: changes a scene, adds one, or goes through the whole script.
Nothing here touches the film: rewrite() says what would be different, and the UI puts that in like any other edit.
So undo, saving and what is out of date work as they do for an edit by hand. Only translate() writes into the film it gets: that one becomes a copy."""
import copy, json, re, unicodedata
import dub, film, planner, titles
import pipeline as P
from config import *

TABLES = {"shot":SHOTS,"angle":ANGLES,"lens":LENSES,"light":LIGHTS,"motion":MOTION_EN}
ENGLISH = ("visual","action","blocking","ending","how","music_mood","sound")
FIELDS = ("visual","action","cast","blocking",*TABLES,"ending","seconds","speaker","how","narration","replies","music_mood","sound")  # what the writer may change

# ---------------- what the writer reads ----------------
def shown(ctx, s, only=FIELDS):
    """A scene in the writer's words: only what is filled in, and names instead of ids. An empty sound is shown: else the writer
    takes "write what we hear" for done."""
    names={c["id"]:c["name"] for c in ctx["cast"] if c["name"]}
    s={**s,"cast":[names[i] for i in s["cast"] if i in names],"speaker":names.get(s["speaker"],""),"replies":[{**r,"speaker":names.get(r["speaker"],"")} for r in s["replies"] if r["narration"]]}
    return json.dumps({k:s[k] for k in only if s[k] or k=="sound"},ensure_ascii=False)
def about(ctx):
    cast="; ".join(f"{c['name']} ({c['kind']}): {c['look']}" for c in ctx["cast"] if c["name"])
    return f"{'Brief for an ad' if ctx['mode']=='ad' else 'Synopsis'}: {planner.for_brand(ctx['synopsis'],ctx.get('brand'))}\nVisual style: {ctx['style']}\nCast: {cast or 'nobody has a name'}\n"
def language(ctx): return LANG_NAMES.get(ctx["settings"]["lang"],"English")
def fields(ctx):
    talk=ctx["settings"]["dialogue"] or any(c["kind"]=="person" for c in ctx["cast"])
    return (f'{planner.SCENE},"lens":"one of: {planner._one(LENSES)}","seconds":"2 to 30","ending":"what has changed when the scene ends, under 15 words, mostly empty",'
            f'{planner._line(talk,"what the narrator says in this scene in "+language(ctx)+", telling the story instead of describing the picture",language(ctx))},"music_mood":"short English music style/mood"')
def rules(ctx):
    return ("Change nothing that the instruction does not ask for: a field that can stay as it is must NOT be in your answer. A field you do change gets its complete new text, in which everything that still holds is kept. An empty field that the instruction is about gets filled in. "
            f'"narration" is always in {language(ctx)}, every other field in English, also when the instruction is in another language. "visual", "light", "sound" and the time of day must agree with each other. When "visual" changes, write a new "action" for it too.\n')

# ---------------- what the writer answers ----------------
def understood(ctx, s, said):
    """The scene with what the writer said about it. What is not a choice or not a name is as if it was not said.
    shortcut: the writer brings nobody new into the cast; the user adds a character first."""
    ids={c["name"].strip().lower():c["id"] for c in ctx["cast"] if c["name"]}
    who=lambda n: ids.get(str(n or "").strip().lower(),"")
    new={}
    for k in FIELDS:
        v=said.get(k)
        if k=="cast":
            if isinstance(v,list): new[k]=[i for i in map(who,v) if i]
        elif k=="replies":
            if isinstance(v,list): new[k]=[{**r,"speaker":who(r.get("speaker"))} for r in v if isinstance(r,dict) and r.get("narration")]
        elif not isinstance(v,(str,int,float)): continue
        elif k=="speaker": new[k]=who(v)  # the narrator, when it is nobody from the cast
        elif k in TABLES:
            if str(v).lower().strip() in TABLES[k]: new[k]=v
        elif k!="visual" or str(v).strip(): new[k]=v
    s=planner.normalize_scene({**s,**new})
    for w in [new.get("speaker") and s["speaker"]]+[r["speaker"] for r in new.get("replies") and s["replies"] or []]:
        if w and w not in s["cast"]: s["cast"].insert(0,w)
    return s

def changes(ctx, s, said):
    """{field: new value} of what is really different. A model often repeats a field with another full stop: that must not cost a render."""
    was=planner.normalize_scene(s); new=understood(ctx,s,said)
    bare=lambda k,v: set(v) if k=="cast" else re.sub(r"\W+"," ",v).strip().casefold() if k in ENGLISH else v
    return {k:new[k] for k in FIELDS if bare(k,was[k])!=bare(k,new[k])}

def created(ctx, said):
    s=understood(ctx,{},said)
    if not s["visual"]: raise ValueError("a new scene without a picture")
    return {**s,"continues":str(said.get("continues")).lower()=="true"}

def script(ctx, said):
    """The answer about the whole script as [{id, set}, or only {set} for a new scene], in the order of the film.
    A scene that is not in the list stays where it was: a local writer forgets one now and then. Only "removed" removes."""
    old=ctx["scenes"]; left=dict(enumerate(old,1)); got=[]
    number=lambda x: int(x) if re.fullmatch(r"\d{1,3}",str(x).strip()) else 0
    for x in said["scenes"]:
        if not isinstance(x,dict): continue
        n=number(x.get("scene",""))
        if s:=left.pop(n,None): got.append({"id":s["id"],"set":changes(ctx,s,x)})
        elif not n and str(x.get("scene")).strip().lower()!="new": raise ValueError("a scene without its number")  # often one that exists: taking it as new would show it twice
        elif not 1<=n<=len(old) and len(got)<max(MAX_SCENES,len(old)): got.append({"set":created(ctx,x)})
    gone={number(n) for n in said.get("removed") or []}
    for n,s in left.items():
        if n in gone: continue
        at={g.get("id"):i+1 for i,g in enumerate(got)}; at=next((at[b["id"]] for b in reversed(old[:n-1]) if b["id"] in at),0)
        while at and at<len(got) and "id" not in got[at]: at+=1  # what the writer added there comes first
        got.insert(at,{"id":s["id"],"set":{}})
    if not got: raise ValueError("no scene is left")
    return got

def joined(ctx, got):
    """A scene that continued another one cannot go on from what stands before it now: it becomes a cut."""
    ids=[s["id"] for s in ctx["scenes"]]
    for n,g in enumerate(got):
        if "id" in g and (i:=ids.index(g["id"])) and ctx["scenes"][i]["continues"] and (not n or got[n-1].get("id")!=ids[i-1]): g["set"]["continues"]=False
    return got

# ---------------- asking ----------------
def ask(task, read):
    """The writer's answer to a task as `read` understands it; read raises when it is of no use. A local model gets a second try."""
    for _ in range(2):
        try:
            got=planner._llm_chat([{"role":"system","content":"You are a film director who revises a storyboard. Output ONLY valid JSON, no prose, no markdown fences."},
                                   {"role":"user","content":task}],as_json=True)
            return read(json.loads(re.search(r"\{.*\}",got,re.S).group(0)))
        except OSError as e: print("writer:",repr(e)[:200]); raise RuntimeError("The writer (Ollama) did not answer. Check that it is running. Your film is as it was.")
        except Exception as e: print("writer:",repr(e)[:200])
    raise RuntimeError("The writer had no usable answer. Say it in other words and try again. Your film is as it was.")

def rewrite(ctx, wish, sid="", add=False):
    """What the film's scenes would be: [{id, set: {field: value}}, or only {set} for a new scene].
    sid: change this scene, or with add write a new one after it; without sid the wish is about the whole script.
    shortcut: the whole script has to fit into LLM_CONTEXT, about 40 scenes; a film beyond that needs to be sent in parts."""
    old=ctx["scenes"]; same=[{"id":s["id"],"set":{}} for s in old]; i=next((n for n,s in enumerate(old) if s["id"]==sid),-1)
    near=lambda n,what: f"{what}: {shown(ctx,old[n],('visual','speaker','narration','replies'))}\n" if 0<=n<len(old) else ""
    def really(got):
        if [g.get("id") for g in got]==[s["id"] for s in old] and not any(g["set"] for g in got): raise ValueError("nothing is different")
        return joined(ctx,got)
    if not sid:
        lines="".join(f"{n}: {shown(ctx,s)}\n" for n,s in enumerate(old,1))
        return ask(f"{about(ctx)}The storyboard, scene by scene:\n{lines}Instruction for the whole script: {wish}\n{rules(ctx)}"
            'Return a JSON object {"plan":"in English: what the instruction asks for, which fields of which scenes that touches","scenes":[...],"removed":[]} with ALL the scenes in the order of the film. A scene that stays as it is: {"scene":its number}. A scene that changes: its number and only the fields that change. '
            'A new scene, only if the instruction needs one: "scene":"new" and all the fields. "removed" has the numbers of scenes that must go, only if the instruction asks for it. Go through every scene: change each one that the instruction touches, and no other.\n'
            f"The fields: {{{fields(ctx)}}}", lambda said: really(script(ctx,said)))
    if add:
        return ask(f"{about(ctx)}{near(i-1,'Earlier')}{near(i,'The scene before the new one')}{near(i+1,'The scene after the new one')}"
            f"Write ONE new scene for this place that moves the story on{': '+wish if wish else ''}. It must not repeat what the scenes around it show or say, and the film must still make sense after it. "
            f'"narration" is in {language(ctx)}, every other field in English.\nReturn a JSON object with all the fields: {{{fields(ctx)},{planner.CONTINUES}}}',
            lambda said: joined(ctx,same[:i+1]+[{"set":created(ctx,said)}]+same[i+1:]))
    return ask(f"{about(ctx)}Only to know the story, these stay as they are and nothing of them belongs in your answer:\n{near(i-1,'The scene before')}{near(i+1,'The scene after')}"
        f"The scene to change: {shown(ctx,old[i])}\nInstruction for this scene: {wish}\n{rules(ctx)}"
        "It keeps its own place, people and action unless the instruction is about them. Its line stays word for word unless the instruction is about what is said or the line would be wrong now.\n"
        f'Return a JSON object with "plan" first, then only the fields of this scene that change: {{"plan":"in English: what the instruction asks for, which fields that touches, what stays",{fields(ctx)}}}',
        lambda said: really(same[:i]+[{**same[i],"set":changes(ctx,old[i],said)}]+same[i+1:]))

def openings(ctx):
    """Other first scenes for the same film, to see which one people stay for: [{name: how it begins, set: a whole scene}]."""
    old,*rest=ctx["scenes"]; line=lambda s: re.sub(r"\W+"," ",s["narration"] or s["visual"]).strip().casefold()  # another picture with the same words is no other opening
    def read(said):
        got=[]; seen={line(old)}
        for x in said["openings"]:
            if not (isinstance(x,dict) and str(x.get("visual") or "").strip()): continue
            s=created(ctx,x)
            if line(s) not in seen: seen.add(line(s)); got.append({"name":re.sub(r"\s+"," ",str(x.get("way") or "")).strip(" .")[:40] or f"Opening {len(got)+2}","set":{**s,"continues":False}})
        if len(got)<2: raise ValueError("no choice of openings")
        return got[:3]
    ways=("a question the viewer asks themselves, the problem in the middle of it, the result before anything else, speaking straight to the viewer, the product in use from very close, something nobody expects"
          if ctx["mode"]=="ad" else "in the middle of the action, a question, the end before the beginning, one small detail, somebody's words, something nobody expects")
    return ask(f"{about(ctx)}The first scene as it is now: {shown(ctx,old)}\n"+"".join(f"Scene {n}: {shown(ctx,s,('visual','speaker','narration','replies'))}\n" for n,s in enumerate(rest[:8],2))+
        f"Write THREE other first scenes for this film, about {old['seconds']} seconds each. One of them will take the place of the first scene, everything after it stays, so each must lead into scene 2 and must not say or show what comes later. "
        f"The first two seconds decide whether people keep watching. Each begins in another way and says other words than the first scene as it is now, for example: {ways}. Claim nothing about a product that is not in the brief.\n"
        f'"narration" is in {language(ctx)}, every other field in English.\nReturn a JSON object {{"openings":[three times {{"way":"how it begins, in 2 to 4 English words",{fields(ctx)}}}]}}', read)

def shorter(ctx, sec):
    """The same film in sec seconds, from the scenes it has: {sec, scenes: [{id, narration}]}, for film.shorten."""
    old=ctx["scenes"]; talk=ctx["settings"]["narrate"]; said=[x for s in old if s.get("narr") and not film.recording(s) for x in film.uttered(s)]; spoken=sum(x[1] for x in said)
    pace=sum(len(x[2]) for x in said)/spoken if spoken>4 else dub.LETTERS.get(ctx["settings"]["lang"],14)  # letters a second, by the voices of this film
    room=sec-min(titles.card_sec(ctx["settings"]),max(1,sec//5)); many=max(1,min(len(old),round(room/3))); most=int((room-.6*many)*pace)
    def over(got):  # seconds too many, and the version as a film
        c=film.shorten(copy.deepcopy(ctx),got); return sum(film.least(c,i,film.saying(c,s,pace)) for i,s in enumerate(c["scenes"]))-room, c
    def read(answer):
        want={}
        for x in answer["scenes"]:
            n=int(x["scene"])
            if not 1<=n<=len(old): raise ValueError("a scene that is not there")
            want.setdefault(n,{"id":old[n-1]["id"],**({} if film.said_for_good(ctx,old[n-1]) or not talk else {"narration":re.sub(r"\s+"," ",str(x.get("narration") or "")).strip()})})
        got={"sec":sec,"scenes":[want[n] for n in sorted(want)]}; long,c=over(got)
        if talk and any(map(film.turns,old)) and not any(map(film.turns,c["scenes"])): raise ValueError("nobody says anything")
        if long>max(2,room*.6): raise ValueError(f"{long:.1f} seconds too long")
        return got
    def line(n,s):
        t=film.take(ctx,s); fixed=film.said_for_good(ctx,s)
        return f"Scene {n} ({film.length(t):.0f} s): {shown(ctx,s,('visual','speaker','narration','replies'))}"+(f" Its words cannot be changed; it needs {film.least(ctx,n-1,film.saying(ctx,s,pace)):.1f} seconds." if fixed else "")+"\n"
    ad=ctx["mode"]=="ad"
    got=ask(f"{about(ctx)}"+(f"What the viewer should do: {ctx['cta']}\n" if ctx["cta"] else "")+"".join(line(n,s) for n,s in enumerate(old,1))+
        f"This {'ad' if ad else 'film'} is finished. Make a version of it that is only {sec} seconds long, for people who give it no more time. Nothing new can be filmed: choose the scenes that stay, about {many} of them, and write shorter words for them. They stay in their order. "
        f"The first one must catch somebody within two seconds. {'One thing about the product is enough; the last scene shows it or says what to do.' if ad else 'It must make sense to somebody who never saw the long one.'} "
        +(f"All the words together may have at most {most} letters, which is about {max(2,most//6)} words: whole sentences, but few and short, not cut off. A scene may also stay without words. " if talk else "")+
        f"Say nothing that is not said above.\n\"narration\" is in {language(ctx)}.\n"
        'Return a JSON object {"scenes":[{"scene":its number'+(',"narration":"its new words, or empty"' if talk else "")+"}]} with only the scenes that stay.", read)
    long,c=over(got)
    if long>.1:  # still too many words: every line gets its part of the room
        free=[(x,s) for x,s in zip(got["scenes"],c["scenes"]) if x.get("narration")]; words=sum(len(x["narration"]) for x,_ in free); keep=1-long*pace/words if words else 0
        if keep<.3: raise RuntimeError("The scenes that matter do not fit into this length.")
        names={m["id"]:m["name"] for m in ctx["cast"]}
        for (x,_),new in zip(free,planner.dub([(names.get(s["speaker"]) or "Narrator",x["narration"],max(6,int(len(x["narration"])*keep))) for x,s in free],language(ctx),shorter=True)): x["narration"]=min(new,x["narration"],key=len)
        if over(got)[0]>room*.15: raise RuntimeError("The scenes that matter do not fit into this length.")
    return got

TITLE_MAX, TAGS_MAX = 100, 5  # YouTube takes 100 letters, Instagram 5 tags
def post(ctx):
    """What goes with the film when it is put online: {title, words, tags}, in the language of the film."""
    st=ctx["settings"]; seen=" / ".join(" ".join(x.split()) for x in (st["title_text"],st["card_text"]) if x.strip())
    def read(said):
        title=" ".join(str(said["title"]).split()).strip('"“”')[:TITLE_MAX].strip(); words=re.sub(r"\n{3,}","\n\n",str(said["words"])).strip()[:2000]; tags=[]; got=said.get("tags") or []
        for t in got if isinstance(got,list) else re.split(r"[#,\s]+",str(got)):
            t="".join(c for c in str(t) if c=="_" or unicodedata.category(c)[0] in "LMN")  # a tag ends at any other sign
            if any(map(str.isalpha,t)) and t.casefold() not in map(str.casefold,tags): tags.append(t)
        if not title or not words: raise ValueError("no title or no text")
        return {"title":title,"words":words,"tags":" ".join("#"+t for t in tags[:TAGS_MAX])}
    return ask(f"{about(ctx)}"+(f"Written on the picture: {seen}\n" if seen else "")+(f"What the viewer should do: {ctx['cta']}\n" if ctx["cta"] else "")+
        "".join(f"Scene {n}: {shown(ctx,s,('visual','speaker','narration','replies'))}\n" for n,s in enumerate(ctx["scenes"],1))+
        f"The film is finished and goes on YouTube, TikTok and Instagram. Write what stands beside it there, all of it in {language(ctx)}. "
        f"The title: under 70 letters, makes people want to watch, promises nothing the film does not show. The text: 2 to 4 short sentences, and the first one alone must make people stay, because the rest is folded away. "
        +("It says what the product does for the viewer and ends with what to do next. " if ctx["mode"]=="ad" else "It does not give the ending away. ")+
        "Speak to the viewer, never about the making of the film, its scenes or its camera. Use only facts from above: no price, no address, no number and no award that is not there. No tags inside the text.\n"
        f'Return a JSON object {{"title":"...","words":"the text","tags":["{TAGS_MAX} tags people really search for, without spaces and without #, from the exact subject to the general one"]}}', read)

def poster(ctx, s):
    """The words of the film's poster: {head, text, call}. s: the scene it shows. A film has its own title on it, an ad a headline."""
    ad=ctx["mode"]=="ad"; title=" ".join(ctx["title"].split()); told=" ".join(ctx["synopsis"].split())
    own=not ad and 0<len(title)<=60 and not title.endswith("…") and (title==told or not told.startswith(title))  # the first words of the synopsis are no title
    def read(said):
        got={k:" ".join(str(said.get(k) or "").split()).strip('"“”') for k in ("head","text","call")}
        if own: got["head"]=title
        if not ad: got["call"]=""
        if not got["head"] or not got["text"]: raise ValueError("no headline or no text")
        return got
    return ask(f"{about(ctx)}Title: {title}\n"+(f"What the viewer should do: {ctx['cta']}\n" if ctx["cta"] else "")+
        "".join(f"Scene {n}: {shown(ctx,x,('visual','speaker','narration','replies'))}\n" for n,x in enumerate(ctx["scenes"],1))+
        f"The {'ad' if ad else 'film'} is finished and gets a poster that shows this: {s['visual'] or 'a scene of it'}\nWrite the words on the poster, all of them in {language(ctx)}, as people really speak it. "
        +("It makes the same promise as the ad. The headline: 2 to 6 words, the one thing somebody walking past should keep. The text: one sentence with the reason to care, at most 16 words. The call: what to do now, 2 to 4 words. "
          if ad else "The headline: 2 to 6 words. The text: the line under the title of a film poster, one short sentence that makes people curious and does not give the ending away, at most 12 words. ")+
        "Use only facts from above: no price, no date, no address and no award that is not there.\n"
        'Return a JSON object {"head":"the headline","text":"..."'+(',"call":"..."' if ad else "")+"}", read)

# ---------------- the whole film in another language ----------------
def translate(ctx, lang, tell=lambda t:None):
    """What is said and what is written on the picture, in another language. A line gets the room its take has: one that is longer would have the scene animated again."""
    st=ctx["settings"]; pace=dub.LETTERS.get(st["lang"],14); names={c["id"]:c["name"] for c in ctx["cast"]}; rows=[]  # [the scene or the answer the line is in, who, words, most letters]
    for s in ctx["scenes"]:
        said=[x for x in (s,*s["replies"]) if x["narration"].strip()]; t=film.take(ctx,s); whole=sum(len(x["narration"]) for x in said)
        if film.recording(s): continue  # the user's own voice stays
        sec=(film.length(t) if t else max(s["seconds"],whole/pace+1))-.5-film.ANSWER*(len(said)-1)  # a scene without a take still grows with its words
        rows+=[(x,names.get(x["speaker"]) or "Narrator",x["narration"],max(6,round(sec*dub.LETTERS.get(lang,14)*len(x["narration"])/whole))) for x in said]
    for n in range(0,len(rows),25):
        tell(f"Translating, line {n+1} of {len(rows)}"); P.check_stop(); some=rows[n:n+25]; new=planner.dub([r[1:] for r in some],LANG_NAMES[lang])
        if long:=[i for i,r in enumerate(some) if len(new[i])>r[3]*1.1]:
            for i,x in zip(long,planner.dub([(some[i][1],new[i],some[i][3]) for i in long],LANG_NAMES[lang],shorter=True)): new[i]=min(new[i],x,key=len)
        for r,x in zip(some,new): r[0]["narration"]=x[:1000]
    seen=[(st,k) for k in ("title_text","card_text")]+[(s,"text") for s in ctx["scenes"]]; words=list(dict.fromkeys(x[k] for x,k in seen if x[k].strip()))
    if words:
        tell("Translating the words on the picture"); P.check_stop(); new=planner.translate(words,LANG_NAMES[lang])
        if not new: raise RuntimeError("The writer did not answer. Is Ollama running? Nothing is lost.")
        for x,k in seen: x[k]=(new.get(x[k]) or x[k])[:300]
    st["lang"]=lang
    if st["captions_lang"]==lang: st["captions_lang"]=""
