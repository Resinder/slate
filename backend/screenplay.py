"""A finished script -> its scenes, word for word. No model works here: what is said is copied, never written.
Reads text, or a Word document, with screenplays (also Fountain), “Name: line”, tables with a column for the picture and one for the sound, and plain text for a narrator."""
import io, re, zipfile, zlib
import xml.etree.ElementTree as ET
from collections import Counter
from planner import REPLIES_MAX, called as shortened, known_as

SCENES_MAX = 48     # the writer finds the pictures for a dozen at a time, see planner.plan_script
LETTERS_MAX = 40000
FILE_MAX = 20*2**20  # a Word document can hold pictures too
ROOM = 20           # words of one voice in a scene, about 9 seconds; people who answer each other get half of it

class Problem(ValueError): pass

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

def events(text):
    """The script as a list of (kind, ...): cut, see, say (who, unseen, how, words), plain (words, whether a paragraph begins), text, sound and music."""
    text=re.sub(r"/\*.*?\*/|\[\[.*?\]\]","",text.replace("\r\n","\n").replace("\r","\n"),flags=re.S)
    text=re.sub(r"(\*{1,3}|(?<!\w)_)(\S(?:[^\n]*?\S)?)\1",r"\2",text)
    lines=[l.strip(" \t\u00a0\u3000\ufeff") for l in text.split("\n")]; title=""
    while lines and (not lines[0] or FRONT.fullmatch(lines[0].strip())):
        if m:=FRONT.fullmatch(lines.pop(0).strip()): title=title or (m[2].strip() if m[1].lower() in ("title","başlık") else "")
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
        bars=line.count("|")>1 or " | " in line; cells=[c.strip() for c in (line.removeprefix("|").removesuffix("|").split("|") if bars else line.split("\t"))]
        if len(cells)>1 and any(cells) and not cells[0].endswith((":","：")):
            if all(re.fullmatch(r"[:\s-]*",c) for c in cells): continue
            head=[COLUMNS.get(c.casefold()) for c in cells]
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

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
def _typed(e):
    """The words of a paragraph or a table cell in Word."""
    if e.tag in (W+"tab",W+"br",W+"cr"): return " " if e.tag==W+"tab" else "\n"
    if e.tag==W+"t": return e.text or ""
    if e.tag.endswith("}Fallback"): return ""  # the same text box again, for old programs
    return "".join(map(_typed,e))+("\n" if e.tag==W+"p" else "")
def document(data):
    """The text of a file somebody has their script in: Word (.docx) or plain text."""
    if data[:4]!=b"PK\3\4":
        if data[:4] in (b"%PDF",b"\xd0\xcf\x11\xe0",b"{\\rt"): raise Problem("Slate Studio reads .docx and plain text. Save the script as one of these, or copy its words and paste them here.")
        for code in ("utf-16",) if data[:2] in (b"\xff\xfe",b"\xfe\xff") else ("utf-8-sig","cp1254","latin-1"):  # cp1254: Turkish, and nearly all of Western Europe
            try: text=data.decode(code); break
            except UnicodeDecodeError: pass
        else: text="\0"
        if "\0" in text: raise Problem("This is not a text file.")
        return text
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size>FILE_MAX: raise Problem("This document is too long for one film.")
            xml=z.read("word/document.xml")
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml: raise ValueError("Word writes none")  # a stranger's file may hold a trap
        body=ET.fromstring(xml).find(W+"body")
        parts=[]
        for e in body if body is not None else ():
            if e.tag==W+"tbl":
                for row in e.iter(W+"tr"):
                    cells=[re.sub(r"\s*\n\s*","<br>",_typed(c).strip()).replace("|","/") for c in row.iter(W+"tc")]
                    parts.append("| "+" | ".join(cells)+" |" if len(cells)>1 else "".join(cells).replace("<br>","\n"))
            else: parts.append(_typed(e).rstrip("\n"))
    except Problem: raise
    except (KeyError,ValueError,RuntimeError,NotImplementedError,zipfile.BadZipFile,zlib.error,ET.ParseError): raise Problem("This Word document cannot be read. Copy its words and paste them here.")
    if sum(not p.strip() for p in parts)*10>=len(parts): return "\n".join(parts)
    out=""  # Word shows a gap between paragraphs without an empty line: here only a name stays with the words below it
    for p in parts: name=re.sub(r"\([^)]*\)","",p).strip(); out+=p+("\n" if p.startswith("|") or not name or name.isupper() and len(name.split())<=4 and not PLACE.match(p) else "\n\n")
    return out

def read(text):
    """-> {title, scenes: [{seen, cut, text, sound, music, seconds, lines: [{speaker, off, how, narration}]}]}. speaker: "" for the narrator; off: heard, but not seen; seconds: 0 when nobody speaks."""
    if len(text)>LETTERS_MAX: raise Problem(f"This script is too long for one film. Use at most {LETTERS_MAX:,} letters, about {LETTERS_MAX//5000*5} minutes.")
    title,found,marked=events(text)
    for room in (ROOM,ROOM*3//2,ROOM*9//4):  # a long script gets longer scenes before it is refused
        scenes=cut(found,marked,room)
        if len(scenes)<=SCENES_MAX: break
    else: raise Problem(f"This script needs {len(scenes)} scenes, and a film can start with {SCENES_MAX}. Make two films of it, or put more into one scene.")
    if not scenes: raise Problem("There is nothing in this script to see or to say.")
    for s in scenes: n=sum(words(x["narration"]) for x in s["lines"]); s["seconds"]=max(2,min(30,round(n/2.3+.6))) if n else 0
    return {"title":shortened(title,80),"scenes":scenes}
