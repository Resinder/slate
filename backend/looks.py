"""Slate Studio — looks: the same person in other clothes, with other hair, ill, heavier or older. Every look is drawn from the base picture of the library's entry,
never from another look: a copy of a copy drifts away from the face. How much the face still looks like the base is measured (faces.py), never promised.
Places and things have looks too. The light of a place is drawn from its picture: same walls. Another side is made up, once, and then kept: its own light is drawn from
that side (after). A thing is turned as a 3D model when there is TRELLIS.2, so that its back is the same every time; else its views are made up as well. And a place has a sound (ambience)."""
import os, re, shutil, tempfile
from pathlib import Path
import cv2, numpy as np
import faces, film, library, planner, reviewer, solid
import models as M
import pipeline as P

TRIES = 3
STILL = 0.88  # from a trial with 36 looks: what came back unchanged scored 0.886 at least, what had changed nearly always under 0.83
OTHER = "the opposite side, with the camera turned round"
IDEAS = {"person":{"Short hair":{"hair":"hair cut very short"}, "Long hair":{"hair":"long hair that falls over the shoulders"},
    "Ill":{"state":"pale, tired face, dark circles under half closed eyes, slightly sweaty, dull untidy hair","how":"weak and slow"},
    "Tired":{"state":"dark circles under half closed eyes, untidy hair","how":"slow, flat"},
    "Thinner":{"build":"much thinner: hollow cheeks, sharp cheekbones, thin neck, narrow shoulders, the clothes hang loosely"},
    "Heavier":{"build":"much heavier: round full cheeks, double chin, thick neck, broad waist, the clothes sit tightly"},
    "Older":{"age":"about 20 years older than in image 1, greying hair, fine lines round the eyes","how":"deeper and slower"},
    "Winter coat":{"clothes":"a thick dark winter coat and a scarf"}, "Work clothes":{"clothes":"worn work clothes"}, "Festive":{"clothes":"elegant evening clothes"}},
  "place":{"Day":{"light":"bright daylight"}, "Evening":{"light":"low warm evening sun, long soft shadows"}, "Night":{"light":"night, a dark sky, only lamps and a little moonlight"},
    "Rain":{"state":"it rains, a grey sky, wet ground"}, "Snow":{"state":"snow lies on the ground and the roofs, snow is falling, cold pale light"},
    "The other side":{"view":OTHER}},
  "object":{"Back":{"view":"seen from behind"}, "Side":{"view":"seen from the side"}, "Opened":{"view":"opened, so that the inside can be seen"}}}
INSIDE = {"Evening":{"light":"low warm evening light, long soft shadows, the lamps are on"}, "Night":{"light":"night, behind the window panes it is dark, the lamps in the room are on"}, "Rain":{"state":"it rains outside, grey sky, raindrops run down the outside of the glass"},
    "Snow":{"state":"it snows outside, snow lies out there on the ground and the roofs, cold pale light"}}  # the same in a room, where the picture model else lets it rain on the tables; in the open air, words like lamps and walls make it build a ceiling
ROOM = re.compile(r"\b(room|kitchen|bedroom|bathroom|hallway|corridor|office|attic|cellar|basement|classroom|interior|indoors|inside)\b",re.I)  # only words that leave no doubt; else the writer looks at the picture
OPEN = re.compile(r"\b(street|harbou?r|port|quay|beach|forest|field|garden|park|mountain|sea|square|road|rooftop|courtyard|bridge|alley|coast|river|lake|desert|building|facade|exterior|outdoors|outside)\b",re.I)
YAW = {"seen from behind":155, "seen from the side":90}  # degrees from the front of the 3D model
AMBIENCE = 47  # seconds that are recorded; two of them go into the seam of the loop

def older(facts):
    """20 years more, told by the age itself: asked for "20 years older", the model makes everybody 70."""
    n=re.search(r"\d{1,3}",facts.get("age","")); n=int(n[0])+20 if n else 0
    return f"at {n}, "+("a few first grey hairs, fine lines round the eyes" if n<50 else "greying hair, lines round the eyes and the mouth" if n<65 else "white hair, deep wrinkles, thin skin") if n>=30 else IDEAS["person"]["Older"]["age"]

def sight(j, e, whole=False):
    """What is known about the picture of a place: {inside, and with whole also far, seen, opposite}. The writer looks at it once, and the answer is kept with the entry until it has another picture. {}: nobody can tell."""
    told=e["facts"].get("what") or e["look"]; room,out=bool(ROOM.search(told)),bool(OPEN.search(told)); got=e["sight"] if (e["sight"] or {}).get("of")==e["image"] else None
    if not got and (whole or room==out):
        j["step"]="Looking at the place"; P.release("comfy")
        if got:=reviewer.place(str(library.file(e["id"],e["image"])),", ".join(x for x in (e["name"],e["look"]) if x)): got=library.put(e["id"],sight={**got,"of":e["image"]})["sight"]
    return {**(got or {}),**({"inside":room} if room!=out else {})}
def changes(e, ideas, words, inside=False):
    """-> ({what: how it looks then}, how they speak then) from ready ideas and the user's own words."""
    out={}; how=[]
    for k in ideas:
        for f,v in (inside and INSIDE.get(k) or IDEAS[e["kind"]][k]).items():
            if f=="how": how.append(v)
            else: out[f]=", ".join(x for x in (out.get(f),older(e["facts"]) if k=="Older" else v) if x)
    if words:
        got,said=planner.look_change(words,e["facts"].get("who") or e["facts"].get("what") or {"object":"thing"}.get(e["kind"],e["kind"]),e["kind"]) or ({"state":words},"")  # without the writer their own words have to do
        for f,v in got.items(): out[f]=", ".join(x for x in (out.get(f),v) if x)
        if said: how.append(said)
    return {f:v[:200] for f,v in out.items()},", ".join(how)[:120]

def asked(e, new, strong=False, close=False):
    """The words for the picture model. What stays is only named: the looks of image 1 in words would bring the old hair and the old coat back."""
    who=e["facts"].get("who") or "person"; same=[x for x,k in (("hair","hair"),("clothes","clothes")) if k not in new and not (k=="hair" and {"state","age"}&set(new))]
    return (film.POSES["person"][0].format(f"The {who} from image 1")+". Recognisably the same person, with the same eyes, nose and mouth"+(" as in the close-up in image 2" if close else "")
        +(f", the same {' and '.join(same)}" if same else "")+f". {'The change is large and easy to see' if strong and 'state' not in new else 'Different now'}: {'; '.join(new.values())}.")

def likeness(base, pic):
    """How much the largest face looks like the one in the base picture, or None when that cannot be told."""
    if not faces.ready() or not (a:=faces.known(base)): return None
    b=faces.known(pic); return round(faces.alike(a[0],b[0]),2) if b else 0.

def draw(j, base, e, new):
    """Up to TRIES pictures -> (the best file, likeness, hardly changed). One that is somebody else gets the close-up of the face the next time, one that has not changed stronger words."""
    _,w,h=film.POSES["person"]; got=[]; strong=False; near=not {"build","age"}&set(new)  # the close-up holds the weight and the years too
    for n in range(TRIES):
        P.check_stop(); j["step"]="Drawing the look" if not n else f"Drawing it again, try {n+1} of {TRIES}"
        up=faces.close_up(base) if near and faces.ready() else None
        pic=film._retry(lambda: P.klein(asked(e,new,strong,bool(up)),[base,*([up] if up else [])],w,h)); like=likeness(base,pic)
        still=like is not None and like>=STILL and set(new)!={"clothes"}; got.append((pic,like,still))
        if like is None or like>=faces.SAME and not still: return got[-1]
        strong,near=(True,False) if still else (strong,True)
    return max(got,key=lambda x:(x[1]>=faces.STRANGER,not x[2],-x[1] if x[2] else x[1]))  # of those that hardly changed, the one that changed most

WEATHER = re.compile(r"\b(rain|snow|storm|fog|hail)",re.I)
def place_words(e, new, sight, after=""):
    """What the picture model is told about a place; the words come from a trial with real pictures."""
    what=e["facts"].get("what") or "place"; side=new.get("view"); change="; ".join(v for k,v in new.items() if k!="view"); inside=sight.get("inside"); weather=WEATHER.search(change)
    if side:
        turn=side.startswith(OTHER) and sight.get("opposite")
        if not turn: return f"Another view of the place in image 1, the {what}: {side}. It shows what image 1 does not show, in the same building, with the same materials, colours, floor and style, and things that belong there. {change or 'The same light'}. Wide view, empty, no people"
        return (f"Another view of the {what} in image 1: the camera stands at {sight['far'] or 'the far end'} of image 1 and looks the opposite way{', into the back of the room' if inside else ''}: none of these things of image 1 are in the picture: {sight['seen'] or 'what stands at its far end'}. "
            f"{sight['opposite']}. The same materials, colours, {'ground' if inside is False else 'floor'} and style. {'It is in the open air. ' if inside is False else ''}The light comes from behind the camera. {change+'. ' if change else ''}Wide view, empty, no people")
    fixed={True:"camera, walls, windows, furniture and things, the same floor pattern",False:"camera, ground, water, buildings and things"}.get(inside,"camera and things")  # None: nobody knows whether it is a room
    same=f"The {'room' if inside else 'place'} in image 1, exactly the same: the same {fixed}, nothing moved, added or taken away. "
    if not inside: return same+("It is in the open air. " if inside is False else "")+f"Only {'the light is' if set(new)=={'light'} else 'the light and the weather are' if weather else 'this is'} different now: {change}. No people"
    if weather: return (same+f"Only {'the light and ' if 'light' in new else ''}the weather behind the window panes {'are' if 'light' in new else 'is'} different: {change}. {'No window is added. ' if after else ''}"
        "The room itself is dry: dry floor, dry tables, no drops, no rain and no snow in the air of the room. No people")
    return same+f"Only this is different: {change}{', a clear dry night' if 'night' in change else ''}. No people"
def view(j, base, e, new, sight=None, after=""):
    """One picture of a place or a thing in another light or from another side, in the shape of the picture it is drawn from."""
    j["step"]="Drawing it"; what=e["facts"].get("what") or e["name"]; change="; ".join(v for k,v in new.items() if k!="view"); side=new.get("view"); pose,w,h=film.POSES[e["kind"]]
    if e["kind"]=="place":
        a,b=P.ff_size(base); k=(w*h/a/b)**.5; w,h=(max(256,round(x*k/16)*16) for x in (a,b))
        words=place_words(e,new,sight or {},after)
    else: words=pose.format(f"The {what} from image 1, exactly the same thing with the same material, colours and marks, "+", ".join(x for x in (side,change) if x))
    return film.drawn(lambda w,h: P.klein(words+".",[base],w,h),w,h)
def turned(j, e, yaw, tmp):
    """The thing from another side, seen on its 3D model -> a picture, or None when the model does not look like its picture. The model stays beside the small pictures, so that the next side is of the same one."""
    src=library.file(e["id"],e["image"]); glb=library.folder(e["id"])/"small"/(src.stem+".glb"); say=lambda s: j.update(step=s)
    if not glb.is_file():
        say("Cutting it out"); cut=P.cutout(src,tmp/"cut.png"); say("Making it solid. This takes a few minutes, once"); made=tmp/"made.glb"; solid.make(cut,made)
        if solid.dress(cut,made,step=say) is None: return None
        glb.parent.mkdir(exist_ok=True); shutil.copy(made,tmp/"whole.glb"); shutil.move(tmp/"whole.glb",part:=glb.with_suffix(".tmp")); os.replace(part,glb)
    P.check_stop(); say("Turning it"); pic=tmp/"look.png"; solid.look(glb,pic,yaw,zoom=.5); img=solid.read(pic)
    if (box:=solid.outline(img)) is None: return None
    P.check_stop(); half=max(abs(x/img.shape[0]-.5) for x in box); solid.look(glb,pic,yaw,zoom=.5*.42/half); img=solid.read(pic); a=img[...,3:]/255.  # once more, as large as it can be with a margin
    return solid.write(tmp/"side.png",(img[...,:3]*a+200*(1-a)).round().astype(np.uint8))

def keep(eid, lid, **more):
    """Change one look, or add it when there is none with this id. The list is read anew: another look may have come while this one was drawn."""
    with library.lock:
        e=library.get(eid); old=next((x for x in e["looks"] if x["id"]==lid),None); new={"name":"","words":"","file":None,**(old or {}),**more}
        return library.put(eid,looks=[new if x is old else x for x in e["looks"]] if old else [*e["looks"],new])
def one(e, lid):
    if not (x:=next((x for x in e["looks"] if x["id"]==lid),None)): raise KeyError(lid)
    return x
def drop(eid, lid):
    with library.lock: e=library.get(eid); one(e,lid); return library.put(eid,looks=[x for x in e["looks"] if x["id"]!=lid])

def checked(eid, lid="", ideas=(), after=""):
    """The entry, when a look can be drawn for it. after: the side of a place whose light it is."""
    e=library.get(eid); lid and one(e,lid)
    if e["kind"] not in IDEAS: raise ValueError("A voice has no looks.")
    if any(i not in IDEAS[e["kind"]] for i in ideas): raise ValueError("unknown choice")
    if not e["image"]: raise ValueError("Add a picture first. Every look is drawn from it.")
    if after and not any(l["id"]==after for l in e["looks"]): raise ValueError("The side it was drawn from is not there any more.")
    if after and not (e["kind"]=="place" and (x:=one(e,after))["file"] and "view" in x["changes"]): raise ValueError("unknown choice")
    sides=[i for i in ideas if "view" in IDEAS[e["kind"]][i]]
    if len(sides)>1 or sides and (after or len(ideas)>1): raise ValueError("Draw the other side by itself first. Its light comes after that, so that its walls stay the same.")
    if not lid and len(e["looks"])>=library.LISTS["looks"][1]: raise ValueError(f"There is room for {library.LISTS['looks'][1]} looks.")
    return e
def make(j, eid, ideas=(), words="", name="", lid="", after=""):
    """Draw a look and keep it -> the entry. lid: this look again, from what is different in it, unless ideas or words say it anew. after: see checked()."""
    old=one(library.get(eid),lid) if lid else {}; after=after or old.get("after",""); e=checked(eid,lid,ideas,after); new,how=old.get("changes"),old.get("how","")
    turn=new["view"].startswith(OTHER) if new and "view" in new and not ideas and not words else "The other side" in ideas
    here=sight(j,e,turn) if e["kind"]=="place" else {}
    if ideas or words or not new: j["step"]="Reading what is different"; new,how=changes(e,ideas,words if ideas or words else old.get("words",""),here.get("inside"))
    if not new: raise RuntimeError("Say first what is different.")
    if after: new={k:v for k,v in new.items() if k!="view"} or new  # its side is said already
    if turn: new={**new,"view":": ".join(x for x in (OTHER,here.get("opposite")) if x)[:200]}
    P.check_stop(); of=one(e,after)["file"] if after else e["image"]; base=library.file(eid,of); said=", ".join(x for x in (*ideas,words) if x) or old.get("words",""); like=None; still=made=False
    name=(name or old.get("name") or (f"{one(e,after)['name']}, {said}" if after else said))[:60]
    with tempfile.TemporaryDirectory(prefix="slate_",ignore_cleanup_errors=True) as tmp:
        if e["kind"]=="person": pic,like,still=draw(j,base,e,new)
        else:
            pic=turned(j,e,YAW[new["view"]],Path(tmp)) if set(new)=={"view"} and new["view"] in YAW and e["kind"]=="object" and M.has("solid") else None
            made=not pic and "view" in new; pic=pic or view(j,base,e,new,here,after)
        return keep(eid,lid,changes=new,how=how,file=Path(pic),of=of,after=after,made=made,alike=like,still=still,agreed=False,words=said,name=name)
def photo(eid, lid, pic, painted=False):
    """The user's own picture of a look. painted: it is the picture of the look with a part drawn anew, so what is known about that one stays, and only the face is compared again."""
    e=library.get(eid); old=one(e,lid); base=e["image"] and library.file(eid,e["image"]); like=likeness(base,pic) if base and e["kind"]=="person" else None
    return keep(eid,lid,file=pic,alike=old["alike"] if like is None else like) if painted else keep(eid,lid,file=pic,of="",alike=like,still=False,made=False,agreed=True)

def heard(eid):
    """The entry, when it can have an ambience."""
    if (e:=library.get(eid))["kind"]!="place": raise ValueError("Only a place has a sound of its own.")
    return e
def sound(eid, src, name):
    """Keep this recording as the ambience of a place. Its end runs into its beginning, so that it can go on for as long as a film stays there."""
    heard(eid)
    with tempfile.TemporaryDirectory(prefix="slate_",ignore_cleanup_errors=True) as tmp: wav=P.looped(src,Path(tmp)/"air.flac"); return library.put(eid,sample={"wav":wav,"name":name[:200],"sec":P.ff_dur(wav),"air":True})
def ambience(j, eid, words=""):
    e=heard(eid); words=words or e["look"] or e["name"]; j["step"]="Recording the place"; return sound(eid,P.g_sfx(f"Quiet steady background sound of a place, no voices, no music: {words}",AMBIENCE-2),words)
