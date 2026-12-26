"""Text and logo on the film: captions, the opening title and the end card. The text is one ASS script that ffmpeg (libass) draws
in the last pass, after enlarging, so that letters are sharp in every size. film.py says what is spoken when."""
import re, uuid
from pathlib import Path
import finish as finishing, pipeline as P
from config import rid

FONTS = Path(__file__).parent/"fonts"  # scripts they lack (Cyrillic, Arabic, Japanese, ...) are drawn with the fonts of the system
LETTERING = {  # the font as libass names it, its size beside the others, its file: also the lettering of logo.py
    "Elegant":("Instrument Serif",1.25,"InstrumentSerif-Regular.ttf"), "Modern":("Barlow SemiBold",1.0,"Barlow-SemiBold.ttf"), "Heavy":("Archivo Black",.8,"ArchivoBlack-Regular.ttf"), "Poster":("Anton",1.15,"Anton-Regular.ttf"),
    "Geometric":("Poppins SemiBold",.9,"Poppins-SemiBold.ttf"), "Soft":("Varela Round",.95,"VarelaRound-Regular.ttf"), "Classic":("Marcellus",1.05,"Marcellus-Regular.ttf"), "Fashion":("Abril Fatface",1.0,"AbrilFatface-Regular.ttf"),
    "Fine":("Poiret One",1.1,"PoiretOne-Regular.ttf"), "Retro":("Righteous",1.0,"Righteous-Regular.ttf"), "Wide":("Michroma",.7,"Michroma-Regular.ttf"), "Typewriter":("Space Mono",.85,"SpaceMono-Bold.ttf"),
    "Slab":("Alfa Slab One",.85,"AlfaSlabOne-Regular.ttf"), "Handwritten":("Pacifico",.95,"Pacifico-Regular.ttf")}
# size, outline, shadow: parts of the short side of the picture. wide: a letter beside the size. words: that many at a time, else as many as fit in two lines
CAPTIONS = {
    "Clean": {"font":"Barlow SemiBold","size":.085,"wide":.41,"outline":.002,"shadow":.005,"about":"White with a soft shadow. Fits everything."},
    "Box": {"font":"Barlow SemiBold","size":.078,"wide":.41,"box":.016,"about":"On a dark plate. Readable on any picture."},
    "Cinema": {"font":"Instrument Serif","size":.1,"wide":.34,"italic":True,"outline":.0015,"shadow":.005,"colour":"#fff4d6","about":"Slim italics, like a subtitled film."},
    "Pop": {"font":"Archivo Black","size":.125,"wide":.56,"outline":.012,"shadow":.004,"words":3,"upper":True,"about":"A few big words at a time. The spoken one lights up."},
    "Sing-along": {"font":"Archivo Black","size":.08,"wide":.52,"outline":.007,"shadow":.004,"sweep":True,"about":"Colour runs through the line with the voice."},
}
PLACES = ("bottom","middle","top"); CORNERS = ("","top left","top right","bottom left","bottom right")
DEFAULTS = {"captions":"","captions_at":"bottom","captions_size":100,"captions_lang":"","accent":"#ffcb3d","title_text":"","lettering":"Elegant",
    "logo_at":"","logo_size":16,"card":False,"card_sec":3,"card_text":"","card_color":"#101012"}
TEXTS = {"small":.05,"medium":.085,"large":.15}  # words on one scene: their size, as a part of the short side
TITLE = (0.4,3.6)  # seconds: from, to

def bound(st):
    """Bring a film's settings within bounds; ValueError for a choice that does not exist."""
    if st["captions"] not in ("",*CAPTIONS) or st["captions_at"] not in PLACES or st["logo_at"] not in CORNERS or st["lettering"] not in LETTERING: raise ValueError("unknown choice")
    if not all(re.fullmatch("#[0-9a-fA-F]{6}",st[k]) for k in ("accent","card_color")): raise ValueError("a colour is #rrggbb")
    for k,lo,hi in (("captions_size",60,160),("logo_size",5,50),("card_sec",1,10)): st[k]=max(lo,min(hi,st[k]))
    for k in ("title_text","card_text"): st[k]=st[k][:300]
def card_sec(st): return st["card_sec"] if st["card"] else 0
def key(st, logo, written=()):
    """Everything that is to be seen, or None: then the film needs none of this."""
    k={}
    if st["captions"]: k|={x:st[x] for x in ("captions","captions_at","captions_size","captions_lang","accent")}
    if st["title_text"].strip(): k|={x:st[x] for x in ("title_text","lettering")}
    if st["card"]: k|={x:st[x] for x in ("card_sec","card_text","card_color","lettering")}|{"logo":logo}
    if logo and st["logo_at"]: k|={x:st[x] for x in ("logo_at","logo_size")}|{"logo":logo}
    if any(w[0] for w in written): k|={"words":written,"lettering":st["lettering"]}
    return k or None

# ---------------- words in time ----------------
NO_SPACES = "[฀-๿぀-ヿ一-鿿]"  # Thai, Japanese, Chinese
def words(text):
    """The words of a text, each with the space after it. Where a script writes no spaces, every character is one."""
    out=[]
    for part in text.split():
        p=re.findall(r".[ะ-ฺ็-๎\W]*",part) if re.search(NO_SPACES,part) else [part]
        out+=p[:-1]+[p[-1]+" "]
    return out
def timed(text, start, sec, letters, most=0, times=None):
    """A spoken text as cues, each a list of (word, from, to). letters, most: how much fits in a cue, in letters and words.
    times: [(from, to)] of each word, from captions.py; without them a word takes as long as it is written, with pauses at the punctuation."""
    ws=words(text)
    if not ws: return []
    long=[len(w)+(6 if re.search(r"[.!?…。！？]\W*$",w) else 3 if re.search(r"[,;:–—、，]\W*$",w) else 0) for w in ws]; long[-1]=len(ws[-1])
    at=start; timing=[]
    for w,l in zip(ws,long): d=sec*l/sum(long); timing.append((w,at,at+d)); at+=d
    if times and len(times)==len(ws): timing=[(w,a,b) for w,(a,b) in zip(ws,times)]
    parts=[[]]  # sentences; short ones stay together
    for t in timing:
        if parts[-1] and re.search(r"[.!?…。！？]\W*$",parts[-1][-1][0]) and sum(len(x[0]) for x in parts[-1])+len(t[0])>letters/2: parts.append([])
        parts[-1].append(t)
    cues=[]
    for p in parts:  # cut into pieces of about the same length
        total=sum(len(t[0]) for t in p); n=max(-(-total//letters), -(-len(p)//most) if most else 1); done=0; pieces=[[] for _ in range(n)]
        for i,t in enumerate(p): pieces[int(i*n/len(p)) if most else min(n-1,int((done+len(t[0])/2)*n/total))].append(t); done+=len(t[0])
        cues+=[x for x in pieces if x]
    return cues
HOLD = .3  # seconds that words stay after they are spoken, when no others come
def srt(said):
    """said: [(start, seconds, text) and perhaps the times of its words] of the film, as a subtitle file."""
    def clock(t): ms=round(t*1000); return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
    cues=[c for at,sec,text,*times in said for c in timed(text,at,sec,80,0,*times)]
    ends=[min(c[-1][2]+HOLD,max(c[-1][2],nxt[0][1])) for c,nxt in zip(cues,cues[1:])]+[c[-1][2]+HOLD for c in cues[-1:]]
    return "\n".join(f"{n}\n{clock(c[0][1])} --> {clock(end)}\n{''.join(w for w,_,_ in c).strip()}\n" for n,(c,end) in enumerate(zip(cues,ends),1))

# ---------------- the script ----------------
def plain(text): return text.translate({123:"(",125:")",92:"/"})  # { } \ are commands in ASS
def capitals(text, lang): return (text.replace("i","İ") if lang in ("tr","az") else text).upper()
def colour(c, alpha=0): return f"&H{alpha:02X}{c[5:7]}{c[3:5]}{c[1:3]}".upper()
def dark(c): return sum(k*int(c[i:i+2],16) for k,i in ((.299,1),(.587,3),(.114,5)))<140
SAFE = {"top":.125,"bottom":.2,"side":.115}  # parts of an upright picture. The apps cover up to .11, .17 and .11 of it: ZONES in frontend/captions.js has each of them
def room(w, h, at):
    """(the part of the width that stays free on each side of a caption, the part of the height under or over it). In an upright film the apps have their buttons there."""
    return (SAFE["side"],SAFE.get(at,0)) if h>1.6*w else (.07,.2 if h>w and at=="bottom" else .1 if h>w else .07)
def sweep(q):
    """A cue in which the colour runs through each word while it is said, and waits in the rests."""
    out=""; now=q[0][1]
    for x,a,b in q: out+=(rf"{{\k{wait}}}" if (wait:=round((a-now)*100))>0 else "")+rf"{{\kf{round((b-a)*100)}}}{x}"; now=max(now,b)
    return out.strip()
def script(w, h, dur, st, lang, said, logo=False, words=()):
    """The ASS script for a film of dur seconds, end card included. words: [(start, seconds, text, place, size)] of single scenes."""
    u=min(w,h); end=dur-card_sec(st); font,scale,_=LETTERING[st["lettering"]]; styles=[]; events=[]
    def clock(t): cs=max(0,round(t*100)); return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"
    def style(name, font, size, main, *, second="#ffffff", outline=0, shadow=0, italic=False, box=0, align=5, margin=0, side=.07):
        styles.append(f"Style: {name},{font},{size*u:.1f},{colour(main)},{colour(second)},&H30000000,{'&H48000000' if box else '&H60000000'},0,{-int(italic)},0,0,100,100,0,0,{4 if box else 1},{outline*u:.1f},{(box or shadow)*u:.1f},{align},{w*side:.0f},{w*side:.0f},{margin:.0f},1")
    def event(name, a, b, text, layer=0): events.append(f"Dialogue: {layer},{clock(a)},{clock(b)},{name},,0,0,0,,{text}")
    def lines(text, big, small):  # the first line large, the others small
        first,*more=[plain(x.strip()) for x in text.strip().splitlines()] or [""]
        return rf"{{\fs{big*u*scale:.1f}}}{first}"+"".join(rf"\N{{\fs{small*u*scale:.1f}}}{x}" for x in more)
    if st["captions"] and said:
        c=CAPTIONS[st["captions"]]; size=c["size"]*st["captions_size"]/100; most=c.get("words",0); accent=colour(st["accent"]); side,low=room(w,h,st["captions_at"])
        letters=max(8,min(80,int((1 if most else 2)*(1-2*side)*w/(c["wide"]*size*u))))
        style("Caption",c["font"],size,c.get("colour","#ffffff") if not c.get("sweep") else st["accent"],outline=c.get("outline",0),shadow=c.get("shadow",0),italic=c.get("italic",False),
              box=c.get("box",0),align={"bottom":2,"middle":5,"top":8}[st["captions_at"]],margin=h*low,side=side)
        cues=[q for at,sec,text,*times in said for q in timed(plain(capitals(text,lang) if c.get("upper") else text),at,sec,letters,most,*times)]
        for n,q in enumerate(cues):
            stop=min(q[-1][2]+HOLD, end, cues[n+1][0][1] if n+1<len(cues) else end); joined="".join(x for x,_,_ in q).strip()
            if re.search("[֐-ࣿ]",joined): event("Caption",q[0][1],stop,joined)  # right to left: colours inside a line would break it up
            elif c.get("sweep"): event("Caption",q[0][1],stop,sweep(q))
            elif most:
                for i,(_,a,_) in enumerate(q):
                    grow=r"{\fscx86\fscy86\t(0,90,\fscx100\fscy100)}" if not i else ""
                    event("Caption",a,q[i+1][1] if i+1<len(q) else stop,grow+"".join(rf"{{\c{accent}&}}{x.strip()}{{\r}} " if k==i else x for k,(x,_,_) in enumerate(q)).strip())
            else: event("Caption",q[0][1],stop,joined)
    if words: style("Words",font,.085,"#ffffff",shadow=.004,outline=.0025,margin=h*.08)
    for at,sec,text,place,size in words:  # on the layer of the captions: libass moves one of them when they would meet
        put={"bottom":2,"middle":5,"top":8}[place]
        event("Words",at,min(at+sec,end),rf"{{\an{put}\fs{TEXTS[size]*u*scale:.1f}\fad(300,300)}}"+r"\N".join(plain(x.strip()) for x in text.splitlines()))
    if st["title_text"].strip():
        style("Title",font,.16,"#ffffff",shadow=.004,outline=.0015); event("Title",TITLE[0],min(TITLE[1],end),r"{\fad(600,500)}"+lines(st["title_text"],.17,.075),2)
    if st["card"]:
        ink="#ffffff" if dark(st["card_color"]) else "#111111"; style("Card",font,.14,ink)
        event("Card",end,dur+1,rf"{{\an7\pos(0,0)\fad(350,0)\c{colour(st['card_color'])}&\p1}}m 0 0 l {w} 0 {w} {h} 0 {h}",5)
        if st["card_text"].strip(): event("Card",end+.25,dur+1,r"{\fad(450,0)"+(rf"\an8\pos({w/2:.0f},{h*.56:.0f})" if logo else "")+"}"+lines(st["card_text"],.13,.065),6)
    return "\n".join(["[Script Info]","ScriptType: v4.00+",f"PlayResX: {w}",f"PlayResY: {h}","WrapStyle: 0","ScaledBorderAndShadow: yes","","[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        *styles,"","[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",*events,""])

# ---------------- drawing ----------------
def quoted(path): return re.sub(r"([\\'\[\],;])",r"\\\1",re.sub(r"([\\':])",r"\\\1",Path(path).as_posix()))  # for a filter inside a filter graph
def draw(source, out, before, encode, w, h, dur, st, lang, said, logo, fps=25, fade=False, words=()):
    """source: ffmpeg's input arguments. before: filters that bring it to w x h. logo: a picture file, or None."""
    f=Path(out).with_name(f"{Path(out).stem}_{uuid.uuid4().hex[:6]}.ass"); f.write_text(script(w,h,dur,st,lang,said,bool(logo),words),encoding="utf-8")
    u=min(w,h); end=dur-card_sec(st); gap=round(u*.05); parts=[]; now="[t]"
    parts.append(f"[0:v]{before},ass=filename={quoted(f)}:fontsdir={quoted(FONTS)}[t]")
    if logo and st["logo_at"]:
        side=round(u*st["logo_size"]/100/2)*2; y,x=st["logo_at"].split(); low=round(h*.08) if h>w else gap
        parts.append(f"[1:v]scale={side*2}:{side}:force_original_aspect_ratio=decrease,format=rgba[l];{now}[l]overlay=x={gap if x=='left' else f'W-w-{gap}'}:y={low if y=='top' else f'H-h-{low}'}:enable='lt(t,{end:.3f})'[a]"); now="[a]"
    if logo and st["card"]:
        mid=.36 if st["card_text"].strip() else .5
        parts.append(f"[1:v]scale={round(w*.5)}:{round(h*(.26 if mid<.5 else .4))}:force_original_aspect_ratio=decrease,format=rgba,loop=loop=-1:size=1,setpts=N/{fps}/TB,fade=t=in:st={end+.15:.3f}:d=0.45:alpha=1[c];{now}[c]overlay=x=(W-w)/2:y=H*{mid}-h/2:shortest=1:enable='gte(t,{end:.3f})'[b]"); now="[b]"
    if fade and st["card"]: parts.append(f"{now}fade=t=out:st={max(0,dur-1):.3f}:d=1[z]"); now="[z]"
    try: P.ff(*source,*(["-i",logo] if logo else []),"-filter_complex",";".join(parts),"-map",now,*encode,out)
    finally: rid(f)
    return out

def finish(video, out, short, st, lang, said, logo, fps, fade, words=()):
    """The last pass: enlarge the film until its short side has that many lines (0: leave it), then draw on it. Its last card_sec(st) seconds become the end card."""
    w,h=P.ff_size(video); up=short/min(w,h) if short else 1; w,h=(round(x*up/2)*2 for x in (w,h))
    return draw(["-i",video],out,f"scale={w}:{h}:flags=lanczos,setsar=1",["-map","0:a?","-c:a","copy",*finishing.encode(was=17)],w,h,P.ff_dur(video),st,lang,said,logo,fps,fade,words)

SAMPLE = "This is how your words look on the film."
def sample(part, picture, out, w, h, st, lang, text, logo):
    """What a part (caption, title, card) looks like, on a picture of the film (or None)."""
    st={**st,"captions":st["captions"] if part=="caption" else "","title_text":st["title_text"] if part=="title" else "","card":part=="card","logo_at":st["logo_at"] if part!="card" else ""}
    at,dur={"caption":(1.2,9),"title":(1.8,9),"card":(8.5,8.6)}[part]; dur=max(dur,card_sec(st)+.1); at=dur-.1 if part=="card" else at
    source=["-i",picture] if picture else ["-f","lavfi","-i",f"color=c=0x3a3d42:s={w}x{h}"]
    return draw(source,out,P.fill(w,h)+f",setpts=PTS+{at}/TB",["-frames:v","1","-q:v","3"],w,h,dur,st,lang,[(0,3,text or SAMPLE)],logo)
