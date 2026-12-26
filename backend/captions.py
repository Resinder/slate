"""Slate Studio — when each word is said, for the captions. whisper.cpp hears it (dub.listen) when the Dubbing models are here: in the film's recordings, whose words are known, so that only
the times come from it; and in videos of the user's own, whose words come from it too and can be corrected. Without the models, or where something else was heard, titles.timed guesses.
ctx["heard"]: [{wav: the sound of a video as it was brought, lang, words: [[word, from, to]]}], in seconds of that sound: every clip cut from it shares them."""
import bisect, difflib, hashlib, json, re, uuid, wave
import numpy as np
import dub, enhance, film, models, titles
import pipeline as P
from config import LANG_NAMES, OUTDIR

REST = .7      # seconds: after this much quiet a new line begins
LONG = 160     # letters in a line, when nobody ends a sentence
SURE = .5      # this part of a line's words must be heard as they are written, or it was something else
APART = 1.0    # seconds of quiet between recordings that are listened to in one go

# ---------------- words and their times ----------------
def bare(w): return enhance.plain(w).replace("'","")
def spread(ws, lo, hi):
    """Times for these words between two seconds, each as long as it is written."""
    long=[len(w) for w in ws]; edge=[lo+(hi-lo)*sum(long[:n])/sum(long) for n in range(len(ws)+1)]; return list(zip(edge,edge[1:]))
def align(text, heard, force=False):
    """[(from, to)] of each of titles.words(text), out of heard [(word, from, to)]; None when too little of the text was heard. force: the text is a correction of heard, whatever it says."""
    ws=titles.words(text); out=[None]*len(ws); same=0
    if not ws or not heard: return None
    for op,i,k,m,n in difflib.SequenceMatcher(None,[bare(w) for w in ws],[bare(x[0]) for x in heard],False).get_opcodes():
        if op=="equal" or op=="replace" and k-i==n-m: out[i:k]=[(x[1],x[2]) for x in heard[m:n]]; same+=(k-i)*(op=="equal")
        elif op=="replace": out[i:k]=spread(ws[i:k],heard[m][1],heard[n-1][2])
    if not force and same<SURE*len(ws): return None
    i=0
    while i<len(ws):  # words that were not heard lie between the others; where there is no room, they share the time of the word beside them
        if out[i]: i+=1; continue
        k=next((k for k in range(i,len(ws)) if out[k]),len(ws)); lo=out[i-1][1] if i else heard[0][1]; hi=out[k][0] if k<len(ws) else heard[-1][2]
        if hi-lo<.08*(k-i):
            if i: i-=1; lo=out[i][0]
            else: k+=1; hi=out[k-1][1]
        out[i:k]=spread(ws[i:k],lo,max(hi,lo)); i=k
    return out
def mend(words, talk):
    """whisper counts a rest to the word after it: a word lasts only while somebody speaks. talk: [(from, to)]. What was heard where nobody speaks is left out."""
    if not talk: return []
    out=[]; ends=[y for _,y in talk]
    for w,a,b in words:
        n=bisect.bisect_right(ends,a-.3); near=[]
        while n<len(talk) and talk[n][0]<b+.3: near.append(talk[n]); n+=1
        if not near: continue
        over=lambda t:min(b,t[1])-max(a,t[0])
        x,y=next((t for t in reversed(near) if over(t)>.06),None) or max(near,key=over)  # the last one: before it are the end of the word before and the rest
        if min(b,y)-max(a,x)>.03: a,b=max(a,x),min(b,y)
        out.append([w,round(a,3),round(max(a,b),3)])
    return out
def heard_in(sound, tag, lang, tell):
    """(language, [[word, from, to]]) of a sound as enhance.read gives it."""
    f=OUTDIR/f"{tag}_{uuid.uuid4().hex[:6]}_16.wav"
    try:
        with wave.open(str(f),"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(enhance.RATE); w.writeframes((np.clip(sound,-1,1)*32767).astype("<i2").tobytes())
        lang,words=dub.listen(f,lang,tell); return lang,mend(words,enhance.hear(sound)[0])
    finally:
        for x in (f,f.with_suffix(".words.json")): x.unlink(missing_ok=True)

# ---------------- videos of the user's own ----------------
def source(t):
    """The sound at the speed it came with, and before improve.py mended it: that is as long, to the sample."""
    return t and (((t.get("better") or {}).get("of") or {}).get("sound") or t.get("sound0") or t.get("sound"))
def entry(ctx, s):
    """What was heard in the video that this scene shows, or None."""
    t=film.take(ctx,s); return next((x for x in ctx.get("heard") or [] if x["wav"]==source(t)),None) if film.clip_sound(t,s) else None
def can_hear(ctx, s): t=film.take(ctx,s); return bool(t and t.get("source") and film.clip_sound(t,s))
def seen(ctx, s):
    """(entry, the numbers of its words that this clip shows)"""
    x=entry(ctx,s); t=film.take(ctx,s)
    if not x: return None,[]
    k=t.get("speed",1); a,b=film.ends(t); lo,hi=a*k,(t["sec"]-b)*k; return x,[n for n,(_,p,q) in enumerate(x["words"]) if lo<=(p+q)/2<hi]
def joined(words, lang): return ("" if lang in dub.LETTERS else " ").join(words)
def lines(ctx, s):
    """What is said in a clip, line by line: [{from, to: the numbers of its words, start, end: seconds of the sound, text}]"""
    x,all_=seen(ctx,s); out=[]
    for n in all_:
        w,a,b=x["words"][n]; l=out[-1] if out else None
        if l and l["to"]==n and a-l["end"]<REST and not re.search(r"[.!?…。！？][\"”’»')]*$",l["words"][-1]) and sum(map(len,l["words"]))<LONG: l["words"].append(w); l.update(to=n+1,end=b)
        else: out.append({"from":n,"to":n+1,"start":a,"end":b,"words":[w]})
    return [{**{k:v for k,v in l.items() if k!="words"},"text":joined(l["words"],x["lang"])} for l in out]
def hear(j, ctx, sid, lang):
    """Write down what is said in this clip, or in every video that nobody listened to yet, and show it as captions."""
    found=False; done=set()
    for s in ctx["scenes"]:
        if not can_hear(ctx,s) or (s["id"]!=sid if sid else entry(ctx,s)) or (wav:=source(film.take(ctx,s))) in done: continue
        done.add(wav); P.check_stop(); j["step"]="Writing down what is said"; j["scene"]=s["id"]
        got,words=heard_in(enhance.read(OUTDIR/wav),ctx["fid"],lang,lambda k: j.__setitem__("step",f"Writing down what is said, {min(99,int(k*100))}%"))
        found=found or bool(words)
        if words: ctx["heard"]=[x for x in ctx.get("heard") or [] if x["wav"]!=wav]+[{"wav":wav,"lang":got,"words":words}]; film.save(ctx)
    if not found: raise RuntimeError("Slate Studio hears nobody speak here.")
    ctx["settings"]["captions"]=ctx["settings"]["captions"] or "Pop"
def correct(ctx, s, changes):
    """Other words for lines of a clip: [{from, to, was, text}]; without text a line goes. The words that stay keep their times. ValueError when a line is not what the user saw."""
    x=entry(ctx,s)
    if not x: raise ValueError("nothing was heard here")
    words=list(x["words"]); last=len(words)
    for c in sorted(changes,key=lambda c:-c["from"]):
        a,b=c["from"],c["to"]
        if not 0<=a<b<=last or joined([w for w,_,_ in words[a:b]],x["lang"])!=c["was"]: raise ValueError("another line")
        text=" ".join(c["text"].split()); words[a:b]=[[w.strip(),round(p,3),round(q,3)] for w,(p,q) in zip(titles.words(text),align(text,words[a:b],True) or [])]; last=a
    x["words"]=words
def checked(heard):
    """What a film file says was heard, in its bounds; an error when it is something else."""
    return [{"wav":str(x["wav"]),"lang":x["lang"] if x["lang"] in LANG_NAMES else "","words":[[str(w)[:200],float(a),float(b)] for w,a,b in x["words"]]} for x in heard]
def mark(ctx):
    """Changes when the film would show other words of the user's videos; None without any."""
    shown={x["wav"]:x for s in ctx["scenes"] if (x:=entry(ctx,s))}; return hashlib.sha1(json.dumps(list(shown.values())).encode()).hexdigest()[:12] if shown else None

# ---------------- the film ----------------
def times(j, ctx, voices):
    """Listen to the recordings of the film that nobody listened to yet, all in one go: starting whisper takes longer than most lines."""
    new=[s["narr"] for s,(_,sec) in zip(ctx["scenes"],voices) if sec and "words" not in s["narr"]]
    if not new or not models.has("dub"): return
    j["step"]="Joining the scenes: when each word is said"; quiet=np.zeros(int(APART*enhance.RATE),np.float32); parts=[]; at=[]; long=0
    for n in new: a=enhance.read(OUTDIR/n["wav"]); at.append((long/enhance.RATE,(long+len(a))/enhance.RATE)); parts+=[a,quiet]; long+=len(a)+len(quiet)
    try: _,words=heard_in(np.concatenate(parts),ctx["fid"],ctx["settings"]["lang"],lambda k:None)
    except RuntimeError as e: print("captions: the times of the words are guessed:",repr(e)[:300]); return  # a film without exact times is better than none
    for n,(lo,hi) in zip(new,at): n["words"]=[[w,round(a-lo,3),round(b-lo,3)] for w,a,b in words if lo-APART/2<=(a+b)/2<hi+APART/2]
    film.save(ctx)
def said(j, ctx, takes, secs, voices, starts):
    """(what the captions show: [(start, seconds, text) and, where they are known, the (from, to) of each word], the same lines as they were spoken: {lang, words}, the language of the captions)"""
    st=ctx["settings"]; into=st["captions"] and st["captions_lang"]; rows=[]; at0=0
    if st["captions"] and into in ("",st["lang"]): times(j,ctx,voices)
    for i,(s,t) in enumerate(zip(ctx["scenes"],takes)):
        wav,sec=voices[i]; at,skip=starts[i]; begin,after=film.ends(t)
        for a,long,text in film.uttered(s) if sec else []:  # a: when the line begins in the scene's recording
            b,e=P.voiced(wav,a,long); words=align(text,[w for w in s["narr"].get("words") or [] if a-.2<=(w[1]+w[2])/2<=a+long+.2]); off=at-skip
            if words:
                keep=[(w,p+off,q+off) for w,(p,q) in zip(titles.words(text),words) if not (begin or after) or skip<=(p+q)/2 and (p+q)/2+off<secs[i]]  # a trim takes words away
                if keep: rows.append((at0+keep[0][1],keep[-1][2]-keep[0][1],"".join(w for w,_,_ in keep).strip(),[(at0+p,at0+q) for _,p,q in keep],st["lang"]))
                continue
            p=at+max(0,b-skip); d=e-b-max(0,skip-b)  # the words come with the voice, not with the silence before it
            if begin or after: d=min(d,secs[i]-p)
            if text and d>0: rows.append((at0+p,d,text,None,st["lang"]))
        x=entry(ctx,s); k=t.get("speed",1); off=at0-begin-(1/st["fps"] if i else 0)  # the join leaves out the first picture of a clip
        for l in lines(ctx,s) if x else []:
            w=align(l["text"],x["words"][l["from"]:l["to"]],True)
            if w: rows.append((max(0,l["start"]/k+off),(l["end"]-l["start"])/k,l["text"],[(max(0,p/k+off),max(0,q/k+off)) for p,q in w],x["lang"] or st["lang"]))
        at0+=secs[i]
    rows=sorted((r for r in rows if r[1]>0),key=lambda r:r[0]); langs=[r[4] for r in rows]; lang=max(langs,key=langs.count) if langs else st["lang"]; shown=[r[2] for r in rows]
    if into and any(x!=into for x in langs):
        known=ctx.setdefault("translated",{}).setdefault(into,{}); known.update({r[2]:r[2] for r in rows if r[4]==into}); shown=film.translated(j,ctx,shown,into); j["step"]="Joining the scenes"
    return [(round(a,3),round(d,3),text,*([[(round(p,3),round(q,3)) for p,q in w]] if w and text==own else [])) for (a,d,own,w,_),text in zip(rows,shown)],{"lang":lang,"words":[r[2] for r in rows]},into or lang
