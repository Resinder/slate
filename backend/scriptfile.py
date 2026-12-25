"""The words of a script that somebody has in a file, as text that screenplay.py reads: PDF, Word (.docx), Final Draft (.fdx) or plain text."""
import io, re, unicodedata, zipfile, zlib
import xml.etree.ElementTree as ET
from collections import Counter
from screenplay import COLUMNS, LEAVES, NUMBERED, PLACE, TIMED, Problem, label

FILE_MAX = 20*2**20  # a document can hold pictures too

def tree(xml):
    if re.search(b"<!(DOCTYPE|ENTITY)",xml.replace(bytes(1),b"")): raise ValueError("Word and Final Draft write none")  # a stranger's file may hold a trap, in two-byte letters too
    return ET.fromstring(xml)

# ---- PDF: words at places on a page. pypdf gives every page as lines with spaces, so that things stand where they stood.
PAGE_NO = re.compile(r"(?:page|seite|sayfa|página|pagina)?\s*[-–—(]?\s*\d{1,4}[a-z]?\s*[-–—.)]?(?:\s*(?:/|of|von|de|di|sur)\s*\d{1,4})?",re.I)
BY = re.compile(r"\s*(?:(?:written|screenplay|teleplay|story|script|created)\s+)?by\b|\s*(?:yazan|senaryo|von|par|de|di|по|作者)\b",re.I)
PRINTED = re.compile(r"(?:https?|file)://\S+(?:\s+\d+\s*/\s*\d+)?|\d{1,4}[./-]\d{1,2}[./-]\d{1,4},?\s+\d{1,2}[:.]\d{2}(?:\s?[AP]M)?(?:\s{2,}.*)?",re.I)  # what a browser puts at the edges
CONTINUED = re.compile(r"\(?(?:\d+[A-Z]?\s+)?CONTINUED\b[:.]?\)?(?:\s*\(\d+\))?(?:\s+\d+[A-Z]?)?")
NUMBER = r"[A-Z]{0,2}\d+[A-Z]{0,2}"
SPLIT = re.compile(r"\S+(?: \S+)*")  # what stands together: two spaces are a gap
def indent(l): return len(l)-len(l.lstrip())
def parts(l): return [(m.start(),m.end(),m[0]) for m in SPLIT.finditer(l)]
def headed(l):
    """“Time   Video   Audio” -> its cells."""
    p=parts(l); return p if len(p)>1 and sum(c.casefold() in COLUMNS for _,_,c in p)>1 else None
def named(t): n=re.sub(r"\([^)]*\)","",t).strip(); return len(n)>1 and n.isupper() and len(n.split())<=4 and n[-1] not in "!?:." and not PLACE.match(t)
def wrapped(a, b, room):
    """Whether line b goes on with the sentence of line a: its first word had no place there any more. shortcut: a tenth of the width is allowed for letters of different widths."""
    a=a.rstrip(); b=b.strip()
    if not a or not b or named(a) or label(b) or PLACE.match(b) or NUMBERED.fullmatch(b) or TIMED.fullmatch(b): return False
    return b[0].islower() and a[-1] not in ".!?…:" or len(a)+1+len(b.split()[0])>room*.9
def onto(a, b): return a+("" if re.search(r"\w-$",a) and b[:1].islower() or a.endswith(" -") and b[:1]=="-" else " ")+b
def edges(rows, starts):
    """Where the columns of a table begin: the last place before the next head that has words at both sides in most rows, and runs through few of them. A head can stand in the middle above its column."""
    spans=[(r,parts(r)) for r in rows]
    def cost(p, a): return sum(2+2*(r[p-1]!=" ") if s<p<e else 0 for r,row in spans for s,e,_ in row)-sum(any(a<=s<p for s,_,_ in row) and any(s>=p for s,_,_ in row) for _,row in spans)
    return [min(range(b,a,-1),key=lambda p: cost(p,a)) for a,b in zip(starts,starts[1:])]
def cells(l, cuts):
    """The line in its columns, or None when it runs across them: then it stands below the table."""
    if any(s<p<e and l[p-1]!=" " for s,e,_ in parts(l) for p in cuts): return None
    return [re.sub(r" {2,}"," ",l[a:b].strip()) for a,b in zip((0,*cuts),(*cuts,None))]

def pages(data):
    """The lines of every page, without what belongs to the paper: page numbers, a line that every page has, (CONTINUED)."""
    from pypdf import PdfReader
    from pypdf.errors import DependencyError, FileNotDecryptedError
    try:
        out=[p.extract_text(extraction_mode="layout",layout_mode_font_height_weight=.8).split("\n") for p in PdfReader(io.BytesIO(data)).pages]
    except (DependencyError,FileNotDecryptedError): raise Problem("This PDF is locked. Save it without a password, or copy its words and paste them here.")
    except Exception as e: print("pdf:",repr(e)[:300]); raise Problem("This PDF cannot be read. Copy its words and paste them here.")  # whatever a broken file does to the reader
    clean=lambda l: re.sub("[\ufb00-\ufb06]",lambda m: unicodedata.normalize("NFKC",m[0]),unicodedata.normalize("NFC",l)).replace("\u00ad","").replace("\u00a0"," ").replace("\0","").rstrip()
    out=[[re.sub(r"\s{2,}\*+$","",clean(l)) for l in p] for p in out]  # a star at the edge marks what is new in this draft
    if not any(l for p in out for l in p): raise Problem("This PDF holds pictures of its pages and no words. Use the file it was made from, or type or paste the words here.")
    same=lambda l: re.sub(r"\d+","#"," ".join(l.split()))
    def ends(p): f=[i for i,l in enumerate(p) if l]; return {f[0],f[-1]} if f else set()
    often=Counter(k for p in out for k in {same(p[i]) for i in ends(p)})
    for p in out:
        for _ in range(2):
            for i in ends(p):
                l=p[i].strip()
                if PAGE_NO.fullmatch(l) or PRINTED.fullmatch(l) or CONTINUED.fullmatch(l) or often[same(l)]>max(2,len(out)*.6) and not headed(l): p[i]=""
        while p and not p[0]: p.pop(0)
        while p and not p[-1]: p.pop()
    return [p for p in out if p]

def pdf(data):
    sheets=pages(data)
    place=lambda l: PLACE.match(m[2]) and m if (m:=re.fullmatch(rf"\s*({NUMBER}\s+)?(\S.*?)(?:\s{{2,}}{NUMBER})?",l)) else None
    for p in sheets: p[:]=[" "*m.start(2)+m[2] if (m:=place(l)) else l for l in p if not re.fullmatch(rf"\s*{NUMBER}\s+OMITTED\b.*",l)]
    out=[]; places=[indent(l) for p in sheets for l in p if PLACE.match(l.strip())]
    if len(sheets)>1 and places and not any(PLACE.match(l.strip()) for l in sheets[0]) and sum(map(bool,sheets[0]))<=15 and (indent(sheets[0][0])>min(places)+4 or any(BY.match(l) for l in sheets[0])):
        first=sheets.pop(0); out=["Title: "+" ".join(" ".join(first[:first.index("")] if "" in first else first[:1]).split()),""]  # who wrote it and where they live is not part of the film
    for p in sheets:
        last=out[-1] if out else ""
        if last.strip().strip("()").upper()=="MORE":  # a speech goes on at the next page, below the name again
            out.pop()
            if p and named(p[0]): p=p[1:]
        elif last and p and not (last[-1]=="," or p[0].strip()[:1].islower() and last[-1] not in ".!?…:"): out.append("")
        out+=p
    # lines that stand far apart: what begins with a small letter was only wrapped, so the gap before it is no gap
    full=[i for i,l in enumerate(out) if l]; gaps=[b-a-1 for a,b in zip(full,full[1:]) if out[b].strip()[0].islower()]; far=min(gaps,default=0)
    if far: out=[l for a,b in zip([-1-far,*full],full) for l in [""]*(b-a-1-far)+[out[b]]]
    return re.sub(r"\n{3,}","\n\n","\n".join(flow(out)).strip())+"\n"

def flow(lines):
    """The lines as they were before they were laid on pages: tables with bars, people who speak at once after each other, and sentences whole."""
    out=[]; i=0; room=Counter()
    for l in lines:
        if l: room[indent(l)]=max(room[indent(l)],len(l))
    while i<len(lines):
        l=lines[i]; i+=1
        if head:=headed(l):
            end=next((n for n in range(i,len(lines)) if PLACE.match(lines[n].strip())),len(lines)); cuts=edges([l,*lines[i:end]],[s for s,_,_ in head]); names=cells(l,cuts)
            if names: i,rows=table(lines,i,end,cuts,names); out+=["",*rows,""]; continue
        two=parts(l)
        if len(two)==2 and all(named(t) for _,_,t in two) and i<len(lines) and lines[i]:
            end=next((n for n in range(i,len(lines)) if not lines[n]),len(lines)); block=[l,*lines[i:end]]; cut=edges(block,[0,two[1][0]]); both=[cells(b,cut) for b in block]
            if all(both): out+=[c for c,_ in both if c]+[""]+[c for _,c in both if c]; i=end; continue
        l=" "*indent(l)+re.sub(r" {2,}"," ",l.strip()); before=lines[i-2] if i>1 else ""
        if out and out[-1] and l and before and abs(indent(before)-indent(l))<2 and wrapped(before,l,max(room[indent(l)+d] for d in (-1,0,1))): out[-1]=onto(out[-1],l.strip())
        else: out.append(l.strip())
    return out

def table(lines, i, end, cuts, names):
    """The rows of a table from line i on -> (the line after it, the rows with bars)."""
    grid=[]; rows=[]; stop=i
    for n in range(i,end):
        c=cells(lines[n],cuts); p=parts(lines[n])
        if c is None or len(p)==1 and p[0][0]<cuts[0] and p[0][1]>cuts[-1] and not lines[n-1]: break  # a sentence below the table
        stop=n+1
        if c!=names: grid.append(c)
    wide=[max((len(c[k]) for c in grid),default=0) for k in range(len(names))]
    see=next((k for k,c in enumerate(names) if COLUMNS.get(c.casefold())=="see"),0)
    counted=names[0].casefold() not in COLUMNS and any(c[0] for c in grid); before=[""]*len(names); gap=True
    for c in grid:
        if not any(c): gap=True; continue
        k=0 if counted else see  # a time or a number begins a row; without them something new to see does
        goes_on=before[k] and not gap and (before[k][-1] in "-–—" or c[k][:1].islower()) if counted else not gap and before[k] and (c[k][:1].islower() or wrapped(before[k],c[k],wide[k]))
        if not rows or c[k] and not goes_on: rows.append([""]*len(names))
        for n,t in enumerate(c):
            if t: rows[-1][n]=(rows[-1][n]+"<br>"+t if label(t) or gap else onto(rows[-1][n],t)) if rows[-1][n] else t
        before=c; gap=False
    return stop,["| "+" | ".join(x.replace("|","/") for x in r)+" |" for r in (names,*rows)]

# ---- Final Draft: every paragraph says what it is
def final_draft(data):
    try: root=tree(data)
    except (ValueError,ET.ParseError): raise Problem("This Final Draft file cannot be read. Save the script as PDF and open that.")
    said=lambda p, end=" ": end.join(filter(None,(" ".join(l.split()) for l in "".join(t.text or "" for t in p.findall("Text")).splitlines())))
    out=[t for p in root.findall("TitlePage/Content/Paragraph") if (t:=said(p))][:1]; out=["Title: "+out[0]] if out else []; front=len(out)
    for p in root.findall("Content/Paragraph"):
        for q in p.findall("DualDialogue/Paragraph") or [p]:
            t=said(q); kind=q.get("Type","")
            if not t or kind=="Cast List": continue
            if kind in ("Dialogue","Parenthetical","Singing","Lyrics"): out.append(t); continue  # right below the name
            if kind=="Scene Heading": t=t if PLACE.match(t) else "."+t
            elif kind=="Character": t=t if named(t) else "@"+t
            elif kind in ("Transition","New Act","End of Act"): t=t if LEAVES.fullmatch(t) else ">"+t
            elif label(t) or t[0] in ".@>": t="!"+t  # “Radio: static” is something to see here
            else: t=said(q,"\n")
            out+=["",t]
    if len(out)==front: raise Problem("There is nothing in this script to see or to say.")
    return "\n".join(out).strip()+"\n"

# ---- Word
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
def _typed(e):
    """The words of a paragraph or a table cell in Word."""
    if e.tag in (W+"tab",W+"br",W+"cr"): return " " if e.tag==W+"tab" else "\n"
    if e.tag==W+"t": return e.text or ""
    if e.tag.endswith("}Fallback"): return ""  # the same text box again, for old programs
    return "".join(map(_typed,e))+("\n" if e.tag==W+"p" else "")
def word(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size>FILE_MAX: raise Problem("This document is too long for one film.")
            xml=z.read("word/document.xml")
        body=tree(xml).find(W+"body")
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

def document(data):
    """The text of a file somebody has their script in."""
    if b"%PDF-" in data[:1024]: return pdf(data)
    if data[:4]==b"PK\3\4": return word(data)
    if b"<FinalDraft" in data[:2000].replace(bytes(1),b""):  # also in two-byte letters
        return final_draft(data)
    if data[:4] in (b"\xd0\xcf\x11\xe0",b"{\\rt"): raise Problem("Slate Studio reads PDF, Word (.docx), Final Draft (.fdx) and plain text. Save the script as one of these, or copy its words and paste them here.")
    for code in ("utf-16",) if data[:2] in (b"\xff\xfe",b"\xfe\xff") else ("utf-8-sig","cp1254","latin-1"):  # cp1254: Turkish, and nearly all of Western Europe
        try: text=data.decode(code); break
        except UnicodeDecodeError: pass
    else: text="\0"
    if "\0" in text: raise Problem("This is not a text file.")
    return text
