"""A finished script -> its scenes, word for word. No model works here: what is said is copied, never written.
Reads screenplays (also Fountain), “Name: line”, tables with a column for the picture and one for the sound, and plain text for a narrator. The text of a file: see scriptfile.py."""
import re
from collections import Counter
from planner import REPLIES_MAX, called as shortened, known_as

SCENES_MAX = 48     # the writer finds the pictures for a dozen at a time, see planner.plan_script
LETTERS_MAX = 40000
ROOM = 20           # words of one voice in a scene, about 9 seconds; people who answer each other get half of it
ROOMS = ROOM,ROOM*3//2,ROOM*9//4

class Problem(ValueError): pass
class TooLong(Problem): pass

NARRATOR = set("narrator|narration|vo|v.o.|v/o|voice over|voice-over|voiceover|off|voice|anlatıcı|anlatici|dış ses|dis ses|sprecher|sprecherin|erzähler|erzählerin|narrateur|narratrice|voix off|narrador|narradora|voz en off|narratore|voce fuori campo|рассказчик|голос за кадром|ナレーター|ナレーション|旁白|내레이션|الراوي".split("|"))
FIELDS = {w:k for k,words in {
    "sound":"sfx|fx|sound|sounds|sound effect|sound effects|efekt|ses efekti|geräusch|geräusche|bruitage|efectos|effetti",
    "music":"music|müzik|musik|musique|música|musica|музыка|音楽|音乐",
    "text":"super|supers|on screen|on-screen|on screen text|on-screen text|text on screen|caption|lower third|ekran yazısı|ekranda|yazı|einblendung|texte à l'écran|texto en pantalla",
    "see":"visual|visuals|video|picture|image|shot|action|scene|görüntü|görsel|sahne|bild|szene|plan|imagen|immagine"}.items() for w in words.split("|")}
COLUMNS = {**{w:"see" for w in "video|visual|visuals|picture|image|action|description|görüntü|görsel|bild|imagen|immagine".split("|")},
    **{w:"say" for w in "audio|sound|voice over|voice-over|voiceover|vo|v.o.|narration|script|dialogue|ses|metin|ton|text|son|texte|sonido|texto".split("|")},
    **{w:"text" for w in "super|supers|on screen|on-screen|on screen text|on-screen text|ekran yazısı".split("|")}}
FRONT = re.compile(r"(title|credit|author|authors|written by|source|draft|draft date|date|contact|copyright|client|product|length|duration|başlık|yazan|müşteri|süre)\s*:\s*(.*)",re.I)
PLACE = re.compile(r"(?:(?i:int|ext|est|i/e|iç|dış)|İÇ|İç|DIŞ)\s*[./]\s*\S|(?:INT|EXT)\s+\S")
SCENE = re.compile(r"(?:#+\s*)?(?:scene|shot|sahne|szene|scène|escena|scena|cena|plan|сцена)\s*#?\d+[a-z]?\b\s*[:.)–—-]*\s*(.*)",re.I)
CLOCK = r"\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?"
TIMED = re.compile(rf"([\[(]?)({CLOCK})(\s*(?:-->|-|–|—|to)\s*{CLOCK})?[\])]?\s*[:–—-]?\s*(.*)")
NUMBERED = re.compile(r"(\d{1,3})[.)]\s+(.*)")
LABEL = re.compile(r"([^\W\d_][^:：]{0,38}?)\s*(\([^)]*\))?\s*[:：]\s*(?!//)(.*)")
LEAVES = re.compile(r">.*|(?:FADE|CUT|SMASH CUT|MATCH CUT|DISSOLVE)\b[^a-z]*|THE END\.?|=.*|-{3,}")  # how one shot becomes the next, and Fountain's notes
UNSEEN = re.compile(r"\W*(?:v\W?o|o\W?s|o\W?c|off|off.?screen|voice.?over|dış ses)\W*",re.I)

def words(t): return len(re.findall(r"\w+",t))+len(re.findall(r"[฀-๿぀-ヿ㐀-鿿]",t))//2  # Chinese, Japanese and Thai are written without spaces
def called(n, text=""):
    """ADA (CONT'D) is Ada, and MCKAY is McKay when the script says so somewhere."""
    n=n.strip(" @^")
    if not n.isupper(): return n
    as_is="".join("[Iİiı]" if c in "Iİ" else re.escape(c) for c in n)
    for m in re.finditer(rf"(?<!\w){as_is}(?!\w)",text,re.I):
        if not m[0].isupper() and all(w[0].isupper() for w in m[0].split()): return m[0]
    low=(lambda t: t.replace("I","ı").replace("İ","i").lower()) if re.search("[İıĞğŞş]",n+text) else str.lower  # Turkish has two letters i
    return re.sub(r"[^\W\d_]+",lambda m: m[0][0]+low(m[0][1:]),n).replace("'S","'s")
def begun(lines):
    """Which lines begin a shot with a number or a time. “3. Köprü” and “12:30 was too late” are sentences: numbers have to count from one, and times without brackets or an end have to go on."""
    out=set(); count=[]; bare=[]
    for i,l in enumerate(lines):
        if m:=NUMBERED.fullmatch(l):
            if int(m[1])==len(count)+1: count.append(i)
        elif m:=TIMED.fullmatch(l):
            if m[1] or m[3] or not m[4]: out.add(i)
            else: bare.append((i,sum(float(x)*60**n for n,x in enumerate(reversed(m[2].replace(",",".").split(":"))))))
    if len(count)>1: out.update(count)
    if len(bare)>1 and all(a[1]<b[1] for a,b in zip(bare,bare[1:])): out.update(i for i,_ in bare)
    return out
def bare(t):
    t=t.strip(); return t[1:-1].strip() if len(t)>2 and (t[0],t[-1]) in (('"','"'),("“","”"),("„","“"),("«","»")) and t[0] not in t[1:-1] else t
def label(line):
    m=LABEL.fullmatch(line); return m if m and len(m[1].split())<=4 and not re.search(r"[.!?,;]\s",m[1]) else None
def cue(lines, i):
    """The name above what somebody says, as screenplays have it: in capitals after an empty line, with words below."""
    line=lines[i]; n=re.sub(r"\([^)]*\)","",line).strip(" ^"); forced=n.startswith("@")
    if i and lines[i-1] or i+1>=len(lines) or not lines[i+1] or PLACE.match(line) or LEAVES.fullmatch(line): return ""
    return n.strip("@ ") if forced or n.isupper() and len(n)>1 and len(n.split())<=4 and n[-1] not in "!?:." else ""
def performed(notes):
    """What stands in brackets at a name -> (how it is said, whether the speaker is only heard)."""
    notes=[x.strip(" ()[]") for x in notes]; said=[x for x in notes if x and not UNSEEN.fullmatch(x) and not re.fullmatch(r"(?i)cont\W?d\.?|continued|devam",x)]
    return ", ".join(said),any(UNSEEN.fullmatch(x) for x in notes if x)

def opened(text):
    """-> (its title, its lines without comments, emphasis and what stands before the script)."""
    text=re.sub(r"/\*.*?\*/|\[\[.*?\]\]","",text.replace("\r\n","\n").replace("\r","\n"),flags=re.S)
    text=re.sub(r"(\*{1,3}|(?<!\w)_)(\S(?:[^\n]*?\S)?)\1",r"\2",text)
    lines=[l.strip(" \t\u00a0\u3000\ufeff") for l in text.split("\n")]; title=""
    while lines and (not lines[0] or FRONT.fullmatch(lines[0].strip())):
        if m:=FRONT.fullmatch(lines.pop(0).strip()): title=title or (m[2].strip() if m[1].lower() in ("title","başlık") else "")
    return title,lines
def row(line):
    """The cells of a line of a table, or one."""
    bars=line.count("|")>1 or " | " in line; return [c.strip() for c in (line.removeprefix("|").removesuffix("|").split("|") if bars else line.split("\t"))]
def headed(cells): return [COLUMNS.get(c.casefold()) for c in cells]

def events(text):
    """The script as a list of (kind, ...): cut, see, say (who, unseen, how, words), plain (words, whether a paragraph begins), text, sound and music."""
    title,lines=opened(text)
    names=Counter(k for i,l in enumerate(lines) if not SCENE.fullmatch(l) and (k:=known_as(m[1] if (m:=label(l)) else cue(lines,i)))); stage=any(PLACE.match(l) for l in lines)
    marked=sum(1 for l in lines if l and label(l))
    def speaks(n):  # “Remember: every drop counts” is a sentence, “Ada: I remember” is somebody
        k=n.casefold(); return k in NARRATOR or k in FIELDS or (names[known_as(n)]>1 or not any(w[0].islower() for w in n.split()) and (stage or len(names)>1 or marked==sum(map(bool,lines))))
    out=[]; columns=None; i=0; shots=begun(lines); spelled={}
    def say(who, notes, t, unseen=False):
        name="" if who.casefold() in NARRATOR else spelled.get(who) or spelled.setdefault(who,called(who,text)); how,off=performed(notes)
        if m:=re.match(r"\(([^)]*)\)\s*",t): how=", ".join(filter(None,(how,m[1].strip()))); t=t[m.end():]
        parts=re.split(r"\[([^\]]*)\]",t)  # Ada: Come in. [laughing] Or stay there.
        for n,p in zip([how,*parts[1::2]],parts[::2]):
            if bare(p): out.append(("say",name,off or unseen,n.strip(),bare(p)))
    def plain(t, begins):
        for n,p in enumerate(re.split(r"\[([^\]]*)\]",t)):
            if p.strip(" .") if n%2 else p.strip(): out.append(("see",p.strip()) if n%2 else ("plain",p.strip(),begins)); begins=begins and n%2==1
    def one(line, begins, shot):
        if line.startswith("!"): return out.append(("see",line[1:].strip()))
        if m:=re.fullmatch(r"\((.+)\)",line): return out.append(("see",m[1]))
        for start in (TIMED,NUMBERED) if shot else ():
            if m:=start.fullmatch(line):
                out.append(("cut","")); line=m[m.lastindex]; begins=True
                if not line: return
        if PLACE.match(line) or re.match(r"\.[^\W\d_]",line): return out.append(("cut",re.sub(r"\s*#.*#$","",line).lstrip(".")))
        if m:=SCENE.fullmatch(line) or re.fullmatch(r"#+\s+(.*)",line): return out.append(("cut",m[1].strip()))
        m=label(line)
        if m and speaks(m[1]):
            k=FIELDS.get(m[1].casefold()); return out.append((k,m[3].strip())) if k else say(m[1],[m[2] or ""],m[3])
        if bare(line)!=line: return say("narrator",[],line)
        plain(line,begins)
    while i<len(lines):
        line=lines[i]; begins=not i or not lines[i-1]; shot=i in shots; i+=1
        if not line or LEAVES.fullmatch(line) or re.fullmatch(r"\d+",line): continue
        cells=row(line)
        if len(cells)>1 and any(cells) and not cells[0].endswith((":","：")):
            if all(re.fullmatch(r"[:\s-]*",c) for c in cells): continue
            head=headed(cells)
            if sum(map(bool,head))>1: columns=head; continue
            kinds=columns if columns and len(columns)==len(cells) else ["see","say"] if len(cells)==2 else [None,"see","say"]
            out.append(("cut",""))
            for kind,c in sorted(((k,c) for k,c in zip(kinds,cells) if k and c),key=lambda x: x[0]!="see"):  # the picture first: a new one after the words would be a new scene
                for part in re.split(r"\s*<br\s*/?>\s*",c):
                    m=label(part) if kind=="say" else None; k=m and FIELDS.get(m[1].casefold())
                    if kind!="say": out.append((kind,part))
                    elif k: out.append((k,m[3].strip()))
                    elif m: say(m[1],[m[2] or ""],m[3])
                    else: say("narrator",[],part)
            continue
        line=re.sub(r"\s*\t\s*"," ",line)
        n=cue(lines,i-1)
        if n and (speaks(n) or lines[i-1].startswith("@")) and n.casefold() not in FIELDS:
            notes=re.findall(r"\(([^)]*)\)",line); _,off=performed(notes); block=[]; how=[x for x in notes if performed([x])[0]]
            while i<len(lines) and lines[i]:
                if m:=re.fullmatch(r"\((.*)\)",lines[i]):
                    if block: say(n,how,re.sub(r"\s+"," "," ".join(block)),off); block=[]
                    how=[m[1]]
                else: block.append(lines[i])
                i+=1
            if block: say(n,how,re.sub(r"\s+"," "," ".join(block)),off)
            continue
        m=label(line)
        while i<len(lines) and lines[i] and lines[i][0].islower() and line[-1] not in ".!?…:": line+=" "+lines[i]; i+=1  # a line that was only wrapped
        if m and not m[3] and speaks(m[1]) and m[1].casefold() not in FIELDS and not SCENE.fullmatch(line):  # “Ada:” with the words below
            block=[]
            while i<len(lines) and lines[i] and not label(lines[i]): block.append(lines[i]); i+=1
            say(m[1],[m[2] or ""]," ".join(block)); continue
        one(line,begins,shot)
    return title,out,stage or any(e[0]=="say" for e in out)

def pieces(t, room):
    """A long speech in parts of whole sentences; a sentence that is much too long is parted at a comma. Together they are the same words."""
    out=[]
    for s in re.split(r"(?<=[.!?…])[\"”»’)]*\s+(?=\S)|(?<=[。！？])",re.sub(r"\s+"," ",t).strip()) if words(t)>room else [t]:
        for p in re.split(r"(?<=[,;:–—、，])\s*",s) if words(s)>room*1.6 else [s]:
            if not p: continue
            if out and ((n:=words(out[-1])+words(p))<=room or words(p)<4 and n<=room*1.6): out[-1]+=("" if re.search(r"[。！？、，]$",out[-1]) else " ")+p
            else: out.append(p)
    return out

def cut(found, marked, room):
    """What the events tell, in scenes: a new one for a new place, for something else to see, and when there is too much to say."""
    out=[]
    def new(seen="",place=False): out.append({"seen":seen,"cut":place,"text":"","sound":"","music":"","lines":[]}); return out[-1]
    for kind,*e in found:
        if kind=="plain": kind,e=("see",[e[0]]) if marked else ("say",["",False,"",e[0],e[1]])
        now=out[-1] if out else None; blank=now and not any(now[k] for k in ("seen","text","sound","music","lines"))
        if kind=="cut":
            if blank: now.update(seen=e[0],cut=True)
            else: new(e[0],True)
        elif kind=="see":
            if not now or now["lines"] or now["seen"] and words(now["seen"])+words(e[0])>40: new(e[0])
            else: now["seen"]=(now["seen"].rstrip(" .")+". "+e[0]) if now["seen"] else e[0]
        elif kind=="say":
            who,off,how,t=e[:4]
            for n,p in enumerate(pieces(t,room)):
                now=out[-1] if out else new(); said=now["lines"]; total=sum(words(x["narration"]) for x in said)+words(p)
                alone=all((x["speaker"],x["off"])==(who,off) for x in said)
                if said and (n or total>(room if alone else room//2) or len(said)>REPLIES_MAX or len(e)>4 and e[4] and total-words(p)>room//3): now=new(); said=now["lines"]
                if said and alone and said[-1]["how"]==how: said[-1]["narration"]+=" "+p
                else: said.append({"speaker":who,"off":off,"how":how,"narration":p})
        else:
            now=now or new(); now[kind]="\n".join(filter(None,(now[kind],bare(e[0])))) if kind=="text" else "; ".join(filter(None,(now[kind],e[0])))
    return [s for s in out if any(s[k] for k in ("seen","text","sound","music","lines"))]

def read(text):
    """-> {title, scenes: [{seen, cut, text, sound, music, seconds, lines: [{speaker, off, how, narration}]}]}. speaker: "" for the narrator; off: heard, but not seen; seconds: 0 when nobody speaks."""
    if len(text)>LETTERS_MAX: raise TooLong(f"This script is too long for one film. Use at most {LETTERS_MAX:,} letters, about {LETTERS_MAX//5000*5} minutes.")
    title,found,marked=events(text)
    for room in ROOMS:  # a long script gets longer scenes before it is refused
        scenes=cut(found,marked,room)
        if len(scenes)<=SCENES_MAX: break
    else: raise TooLong(f"This script needs {len(scenes)} scenes, and a film can start with {SCENES_MAX}. Make two films of it, or put more into one scene.")
    if not scenes: raise Problem("There is nothing in this script to see or to say.")
    for s in scenes: n=sum(words(x["narration"]) for x in s["lines"]); s["seconds"]=max(2,min(30,round(n/2.3+.6))) if n else 0
    return {"title":shortened(title,80),"scenes":scenes}

def parts(text):
    """A script that is too long for one film, as several that each fit -> [{text, seen, scenes, seconds}]; [] when that cannot be. A part begins at a new place, shot or row of a table; within one that is too long alone, at a new paragraph."""
    if len(text)>LETTERS_MAX*25: return []
    title,lines=opened(text); title=shortened(title,60); shots=begun(lines); end=len(lines); heads=[]; head=""
    for l in lines:
        if len(c:=row(l))>1: head=l if sum(map(bool,headed(c)))>1 else head
        elif l: head=""
        heads.append(head)
    def begins(i): l=lines[i]; return i in shots or PLACE.match(l) or re.match(r"\.[^\W\d_]|#+\s",l) or SCENE.fullmatch(l) or heads[i] and l and l!=heads[i]
    strong=[i for i in range(1,end) if begins(i)]; weak=[i for i in range(1,end) if lines[i] and not lines[i-1]]
    def put(a, b):  # shots are counted from one, which a later part does not do
        now=[f"Scene {m[1]}\n\n{m[2]}" if i in shots and (m:=NUMBERED.fullmatch(lines[i])) else lines[i] for i in range(a,b)]
        return "\n".join(filter(None,[heads[a] if lines[a]!=heads[a] else "","\n".join(now).strip()]))
    def fits(a, b):
        t=put(a,b)
        if len(t)>LETTERS_MAX-100: return False
        _,found,marked=events(t); return len(cut(found,marked,ROOMS[-1]))<=SCENES_MAX
    a=0; out=[]
    while a<end:
        for places in (strong,weak):
            ends=[i for i in places if i>a]+[end]; good=0; step=1
            while good<len(ends) and fits(a,ends[min(good+step,len(ends))-1]): good=min(good+step,len(ends)); step*=2
            while step>1:
                step//=2
                if good+step<=len(ends) and fits(a,ends[good+step-1]): good+=step
            if good: break
        else: return []
        t=put(a,ends[good-1]); a=ends[good-1]
        try: scenes=read(t)["scenes"]
        except Problem: continue  # nothing but FADE IN
        out.append({"text":f"Title: {f'{title}, part' if title else 'Part'} {len(out)+1}\n\n{t}\n","seen":shortened(scenes[0]["seen"] or "".join(l["narration"] for l in scenes[0]["lines"][:1]),120),"scenes":len(scenes),"seconds":sum(s["seconds"] or 4 for s in scenes)})
    return out
