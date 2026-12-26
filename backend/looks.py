"""Slate Studio — looks: the same person in other clothes, with other hair, ill, heavier or older. Every look is drawn from the base picture of the library's entry,
never from another look: a copy of a copy drifts away from the face. How much the face still looks like the base is measured (faces.py), never promised."""
import re
import faces, film, library, planner
import pipeline as P

TRIES = 3
STILL = 0.88  # from a trial with 36 looks: what came back unchanged scored 0.886 at least, what had changed nearly always under 0.83
IDEAS = {"Short hair":{"hair":"hair cut very short"}, "Long hair":{"hair":"long hair that falls over the shoulders"},
    "Ill":{"state":"pale, tired face, dark circles under half closed eyes, slightly sweaty, dull untidy hair","how":"weak and slow"},
    "Tired":{"state":"dark circles under half closed eyes, untidy hair","how":"slow, flat"},
    "Thinner":{"build":"much thinner: hollow cheeks, sharp cheekbones, thin neck, narrow shoulders, the clothes hang loosely"},
    "Heavier":{"build":"much heavier: round full cheeks, double chin, thick neck, broad waist, the clothes sit tightly"},
    "Older":{"age":"about 20 years older than in image 1, greying hair, fine lines round the eyes","how":"deeper and slower"},
    "Winter coat":{"clothes":"a thick dark winter coat and a scarf"}, "Work clothes":{"clothes":"worn work clothes"}, "Festive":{"clothes":"elegant evening clothes"}}

def older(facts):
    """20 years more, told by the age itself: asked for "20 years older", the model makes everybody 70."""
    n=re.search(r"\d{1,3}",facts.get("age","")); n=int(n[0])+20 if n else 0
    return f"at {n}, "+("a few first grey hairs, fine lines round the eyes" if n<50 else "greying hair, lines round the eyes and the mouth" if n<65 else "white hair, deep wrinkles, thin skin") if n>=30 else IDEAS["Older"]["age"]

def changes(e, ideas, words):
    """-> ({what: how it looks then}, how they speak then) from ready ideas and the user's own words."""
    out={}; how=[]
    for k in ideas:
        if k not in IDEAS: raise ValueError("unknown choice")
        for f,v in IDEAS[k].items():
            if f=="how": how.append(v)
            else: out[f]=", ".join(x for x in (out.get(f),older(e["facts"]) if k=="Older" else v) if x)
    if words:
        got,said=planner.look_change(words,e["facts"].get("who") or "person") or ({"state":words},"")  # without the writer their own words have to do
        for f,v in got.items(): out[f]=", ".join(x for x in (out.get(f),v) if x)
        if said: how.append(said)
    return {f:v[:200] for f,v in out.items()},", ".join(how)[:120]

def asked(e, new, strong=False, close=False):
    """The words for the picture model. What stays is only named: the looks of image 1 in words would bring the old hair and the old coat back."""
    who=e["facts"].get("who") or "person"; same=[x for x,k in (("hair","hair"),("clothes","clothes")) if k not in new and not (k=="hair" and {"state","age"}&set(new))]
    return (film.POSES["person"][0].format(f"The {who} from image 1")+". Recognisably the same person, with the same eyes, nose and mouth"+(" as in the close-up in image 2" if close else "")
        +(f", the same {' and '.join(same)}" if same else "")+f". {'The change is large and easy to see' if strong else 'Different now'}: {'; '.join(new.values())}.")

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

def checked(eid, lid=""):
    """The entry, when a look can be drawn for it."""
    e=library.get(eid); lid and one(e,lid)
    if e["kind"]!="person": raise ValueError("Only people have looks.")
    if not e["image"]: raise ValueError("Give them a picture first. Every look is drawn from it.")
    if not lid and len(e["looks"])>=library.LISTS["looks"][1]: raise ValueError(f"There is room for {library.LISTS['looks'][1]} looks.")
    return e
def make(j, eid, ideas=(), words="", name="", lid=""):
    """Draw a look and keep it -> the entry. lid: this look again, from what is different in it, unless ideas or words say it anew."""
    e=checked(eid,lid); old=one(e,lid) if lid else {}; new,how=old.get("changes"),old.get("how","")
    if ideas or words or not new: j["step"]="Reading what is different"; new,how=changes(e,ideas,words if ideas or words else old.get("words",""))
    if not new: raise RuntimeError("Say first what is different.")
    P.check_stop(); base=library.file(eid,e["image"]); pic,like,still=draw(j,base,e,new); said=", ".join(x for x in (*ideas,words) if x) or old.get("words","")
    return keep(eid,lid,changes=new,how=how,file=pic,of=e["image"],alike=like,still=still,agreed=False,words=said,name=(name or old.get("name") or said)[:60])
def photo(eid, lid, pic):
    """The user's own picture of a look."""
    e=library.get(eid); one(e,lid); base=e["image"] and library.file(eid,e["image"]); return keep(eid,lid,file=pic,of="",alike=likeness(base,pic) if base else None,still=False,agreed=True)
