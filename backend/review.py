"""Slate Studio — review: a finished film as one web page for whoever has to approve it, and what they answer.
The page (review.html) holds the film, needs no server and no account, and gives the notes back as text. The same text can be typed by
hand: read() also understands an e-mail with times in it. Notes hang on a scene, so they stay in place when the film gets longer or shorter."""
import base64, datetime, html, json, re, uuid
from pathlib import Path
import film
import pipeline as P
from config import FRONTEND, OUTDIR

NOTES_MAX, TEXT_MAX, SENT_MAX = 500, 1000, 10
MEGABYTES = 80  # of the film in the page; in the page it takes a third more

# ---------------- the page ----------------
def page(j, ctx, tmp):
    """The film as one .html file. What was sent is remembered: an answer is about the film as it was then."""
    src=OUTDIR/ctx["file"]; sec=P.ff_dur(src); w,h=P.ff_size(src); by=min(1,720/min(w,h)); w,h=(max(2,round(x*by/2)*2) for x in (w,h)); j["step"]="Making a small copy of the film"
    most=int(max(200,min(4000,MEGABYTES*8000/sec-128)))  # kbit/s. shortcut: 200 is the least that can be watched, so films over 50 minutes get bigger than MEGABYTES
    P.ff("-i",src,"-vf",f"scale={w}:{h}:flags=lanczos,setsar=1","-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf",25,"-maxrate",f"{most}k","-bufsize",f"{2*most}k","-c:a","aac","-b:a","128k","-movflags","+faststart",tmp/"small.mp4")
    P.check_stop(); j["step"]="Writing the page"; spans=[[k,round(a,3),round(b,3)] for k,(a,b) in film.spans(ctx).items()]
    with film.lock:
        r=of(ctx["fid"]); no=max((x["no"] for x in r["sent"]),default=0)+1; r["sent"]=[*r["sent"],{"no":no,"film":ctx["file"],"sec":round(sec,3),"spans":spans}][-SENT_MAX:]; film.beside(ctx["fid"],review=r)
    facts={"id":ctx["fid"],"no":no,"title":ctx["title"],"brand":(ctx.get("brand") or {}).get("name") or "","sec":round(sec,3),"size":[w,h],"scenes":[a for _,a,_ in spans]}
    b64=lambda f: base64.b64encode(f.read_bytes()).decode()
    fill={"TITLE":html.escape(ctx["title"]),"FACTS":json.dumps(facts).replace("<","\\u003c"),"FONT":b64(FRONTEND/"fonts"/"instrument-sans.woff2"),"FONTEXT":b64(FRONTEND/"fonts"/"instrument-sans-ext.woff2"),"FILM":b64(tmp/"small.mp4")}
    out=tmp/"review.html"; out.write_text(re.sub(r"\{\{(\w+)\}\}",lambda m:fill[m[1]],Path(__file__).with_name("review.html").read_text(encoding="utf-8")),encoding="utf-8"); return out

# ---------------- the answer ----------------
TIME = r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)(?:[.,](\d{1,3}))?(?!\d|:\d)"
FIRST = re.compile(rf"[\s*•·(\[–—-]*{TIME}(?:\s*(?:-|–|—|to)\s*{TIME})?[)\]:.,;]*(?:\s+[–—-](?=\s))?\s*")
def seconds(m): h,mi,s,part=m.groups()[:4]; return int(h or 0)*3600+int(mi)*60+int(s)+float(f"0.{part or 0}")

def read(text, sec):
    """What somebody wrote about a film of sec seconds: {no, by, ok, notes: [{at, text}]}. ok: True approved, False wants changes, None did not say. at: None when it is about the whole film.
    A line that begins with a time is a note, and the lines right below it go on with it. A time after the end of the film is none ("call me at 15:30")."""
    out={"no":None,"by":"","ok":None,"notes":[]}; last=None
    for line in text.replace("\r","").split("\n"):
        line=re.sub(r"^\s*(?:>\s?)+","",line).strip()
        if not line or re.match(r"Notes on [“\"]",line): last=None; continue
        if m:=re.match(r"(From|Answer|Version):\s*(.*)",line,re.I):
            what,said=m[1].lower(),m[2].strip(); last=None
            if what=="from": out["by"]=said[:60]
            elif what=="answer": out["ok"]=True if re.match("approved",said,re.I) else False if re.match("changes",said,re.I) else None
            elif said.isdecimal(): out["no"]=int(said[:6])
            continue
        at=None; m=FIRST.match(line)
        if m and (t:=seconds(m))<=sec+.1: at=t; line=line[m.end():]
        elif last is not None: last["text"]=f"{last['text']} {line}".strip()[:TEXT_MAX]; continue
        else: at=next((t for x in re.finditer(TIME,line) if (t:=seconds(x))<=sec+.1),None)
        note={"at":at,"text":line[:TEXT_MAX]}; out["notes"].append(note); last=note if m and at is not None else None
    out["notes"]=[n for n in out["notes"] if n["text"]][:NOTES_MAX]; return out

# ---------------- what is kept with the film (film.beside) ----------------
def of(fid): return film.beside(fid)["review"]
def place(at, spans):
    """Where a second of the film is: the scene, and how far into it."""
    return next(({"scene":k,"into":round(at-a,3)} for k,a,b in spans if a<=at<b),{"scene":"","into":0}) if at is not None else {"scene":"","into":0}

def add(ctx, notes, spans, by=""):
    """New notes with the ones that are there. The same one twice is one: people send their list again when it has grown."""
    r=of(ctx["fid"]); have={(n["at"],n["text"],n["by"]) for n in r["notes"]}; new=[n for n in notes if (n["at"],n["text"],by) not in have]
    if len(r["notes"])+len(new)>NOTES_MAX: raise ValueError(f"A film keeps up to {NOTES_MAX} notes. Delete some first.")
    r["notes"]+=[{"id":uuid.uuid4().hex[:8],**n,**place(n["at"],spans),"by":by,"done":False} for n in new]; film.beside(ctx["fid"],review=r); return len(new)

def note(ctx, text, at):
    """A note of the user's own, at a second of the film as it is now."""
    return add(ctx,[{"at":at,"text":" ".join(text.split())[:TEXT_MAX]}],[[k,a,b] for k,(a,b) in film.spans(ctx).items()])
def answer(ctx, text):
    """The answer to a review page, or any text with times in it. Returns how many notes are new."""
    sent=of(ctx["fid"])["sent"]; now={"no":None,"film":ctx.get("file"),"spans":[[k,a,b] for k,(a,b) in film.spans(ctx).items()]}
    now["sec"]=P.ff_dur(OUTDIR/now["film"]) if now["film"] and (OUTDIR/now["film"]).is_file() else max((b for *_,b in now["spans"]),default=0)
    about=sent[-1] if sent else now; got=read(text,about["sec"])
    if got["no"] and (x:=next((x for x in sent if x["no"]==got["no"]),None)) and x is not about: about=x; got=read(text,about["sec"])
    if not got["notes"] and got["ok"] is None: raise ValueError("There is no note in this text.")
    new=add(ctx,got["notes"],about["spans"],got["by"])
    if got["ok"] is not None: r=of(ctx["fid"]); r["answer"]={"ok":got["ok"],"by":got["by"],"on":datetime.date.today().isoformat(),"film":about["film"],"no":about["no"]}; film.beside(ctx["fid"],review=r)
    return new
