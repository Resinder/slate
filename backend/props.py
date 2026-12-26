"""Slate Studio — props: does a thing stay the same while somebody handles it? A video model lets a diary open, close and get another cover within seconds, and the
check of one picture from the middle cannot see that. A vision model notes how the thing looks at the start, in the middle and at the end, each picture alone and
without being told what was noted before; what counts as a change is decided here."""
import re, uuid
from pathlib import Path
import reviewer, pipeline as P

ALIKE = [re.compile(rf"\b(?:{w})",re.I) for w in ("dark|black|navy|charcoal","white|cream|ivory|light gr[ea]y")]  # colours that light makes look like each other
MOMENTS = (.08,.5,.92)  # of the clip; not the very ends, which can be blurred
TOLD = {"open":re.compile(r"\b(?:open|unfold|unwrap|lift\w* the lid)",re.I),"closed":re.compile(r"\b(?:clos|shut|fold)",re.I)}  # words that let a thing become this, once
STAYS = re.compile(r"\b(?:stay|remain|keep)\w*\b[^.;]{0,30}\b(?:open|closed|shut)\b|\bstill (?:open|closed|shut)\b",re.I)

def look(clip, sec, things, words, more=False, show=None):
    """What changes in this clip and should not, in words, or "". things: their names. words: what the scene says about its movement. more: see reviewer.verify_scene. show: gets every note."""
    seen=[]; pics=[]
    try:
        for t in MOMENTS: pics.append(Path(clip).with_name(f"{uuid.uuid4().hex}.jpg")); P.frame_at(clip,sec*t,pics[-1])
        for i,pic in enumerate(pics):
            P.check_stop(); got=reviewer._ask(f"""Look for these things in the picture: {", ".join(things)}. Note for each one, only from what can really be seen:
seen: whether it is in the picture. clear: false when it is too small, blurred or mostly hidden. state: "open" or "closed" for something that can be opened, such as a book, a box, a letter or an umbrella; "neither" for everything else and when it cannot be told.
colour: the one or two main colours of its outside (of a book: its cover), or "" when the outside cannot be seen. In plain English words, also when the name of the thing is in another language.
shines: true for what gives light itself, such as a lamp, a lantern, a torch, a screen or a fire.""",
                reviewer._form(things=reviewer._list(len(things),name={"type":"string","enum":things},seen={"type":"boolean"},clear={"type":"boolean"},state={"type":"string","enum":["open","closed","neither"]},colour={"type":"string"},shines={"type":"boolean"})),[pic],more or i+1<len(pics))
            if show: show(i,got)
            seen.append({x["name"]:x for x in (got or {}).get("things",[]) if x.get("name")})
    finally:
        for p in pics: p.unlink(missing_ok=True)
    return ". ".join(x for n in things if (x:=changed(n,[s.get(n) for s in seen],words)))

def changed(name, notes, words):
    """notes: what was seen at each moment, or None. A thing may open or close once when the words say so; never there and back, and never change its colour."""
    good=[n for n in notes if n and n.get("seen") and n.get("clear")]
    states=[n["state"] for n in good if n.get("state") in ("open","closed")]; states=[x for i,x in enumerate(states) if not i or states[i-1]!=x]
    if len(states)>2 or len(states)==2 and (STAYS.search(words) or not TOLD[states[1]].search(words)): return f"The {name} changes: {', then '.join(states)}"
    a,b,c=hues=[n["colour"].strip().lower() for n in good]+[""]*(3-len(good))
    if not all(hues) or any(n.get("shines") for n in good) or not _apart(a,c) or _apart(a,b)==_apart(b,c): return ""  # not one clean change: three answers mean that nobody could tell
    return f"The {name} changes its colour: {a}, then {c}"

def _apart(a, b): return not any(tone.search(a) and tone.search(b) for tone in ALIKE) and reviewer._apart("colour",a,b)

if __name__=="__main__":  # ask about clips that are there: python -X utf8 backend/props.py "diary, lamp" "She holds the closed diary" clip.mp4 [clip.mp4 ...]
    import sys
    things,words,*clips=sys.argv[1:]
    for c in clips:
        notes=[]; odd=look(c,P.ff_dur(c),[t.strip() for t in things.split(",")],words,more=c!=clips[-1],show=lambda i,got: (notes.append(got),print(f"  picture {i+1}:",got)))
        print(c,"->",odd or ("nothing changes" if all(notes) else "no answer from the vision model for every picture, so this says nothing"))
