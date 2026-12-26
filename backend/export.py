"""Slate Studio — export: a finished film for a video editor (clips, sound tracks, subtitles and a timeline in one zip), or in the
shape a platform wants. Nothing is rendered again: both are made from the takes that are in the film, with the film's own timing."""
import math, re, shutil, tempfile, uuid, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
import faces, film, finish, review, titles
import pipeline as P
from config import *

LOOKS_AT = (.1,.5,.9)  # where in a clip faces are looked for

def make(j, ctx, to, look):
    """to: "editor", "review" and any of PLATFORMS, made one after the other; look: fill the frame, or fit into it. A film keeps the last export of each until it changes.
    What is finished stays when a later one fails or is stopped."""
    for n,k in enumerate(to,1): j["part"]=f"{names(k)} ({n} of {len(to)})" if len(to)>1 else ""; version(j,ctx,k,look)
def names(to): return {"editor":"Video editor","review":"Review"}.get(to) or PLATFORMS[to]["name"]
def version(j, ctx, to, look):
    P.check_stop()
    with tempfile.TemporaryDirectory(prefix="slate_",ignore_cleanup_errors=True) as tmp:
        made=for_editor(j,ctx,Path(tmp)) if to=="editor" else review.page(j,ctx,Path(tmp)) if to=="review" else for_platform(j,ctx,Path(tmp),PLATFORMS[to],look)
        dst=OUTDIR/f"{ctx['fid']}_export{uuid.uuid4().hex[:8]}{made.suffix}"; shutil.move(made,dst)
    old=ctx["exports"]; ctx["exports"]=[x for x in old if x["film"]==ctx["file"] and x["to"]!=to]+[{"to":to,"look":look,"file":dst.name,"film":ctx["file"]}]; film.save(ctx)
    for x in old:
        if x not in ctx["exports"]: film.discard(x["file"])

# ---------------- for a video editor ----------------
README = """{title}

1. Unpack this folder to where you want to keep it.
2. DaVinci Resolve: File > Import > Timeline. Premiere Pro: File > Import. Choose film.xml.
3. If the clips are shown as offline, show the program this folder once. It finds all of them by name.

Video 1: the scenes in order. The files are whole: what you trimmed off in Slate Studio is still there when you pull the ends of a clip.
Video 2: what the film does between them: transitions, fades and the end card. Remove a piece to see a plain cut.
Audio: {sound}, not mixed yet: the levels are the original ones, and the music is not lowered under the voice.
Captions are in subtitles.srt{more}. The opening title and the logo are not drawn on the clips.{look}
"""
def for_editor(j, ctx, tmp):
    st=ctx["settings"]; fps=st["fps"]; w,h=film.frame_size(ctx); takes,secs,voices,starts=film.lay(j,ctx); clips=[OUTDIR/t["clip"] for t in takes]; gains=film.even(j,ctx,takes)
    j["step"]="Joining the scenes"; joined=film.join(ctx,takes,clips,gains,tmp/"joined.mp4"); dur=P.ff_dur(joined); total=P.frames(joined,fps)
    whole=[P.frames(c,fps) for c in clips]; first=[round(film.ends(t)[0]*fps)+bool(i) for i,t in enumerate(takes)]  # the first picture of a later scene is the last one of the scene before
    lens=[(round((P.ff_dur(c)-b)*fps) if b else n)-f for c,n,f,b in zip(clips,whole,first,(film.ends(t)[1] for t in takes))]; at=[sum(lens[:i]) for i in range(len(lens))]; end=sum(lens)
    # Transitions, fades and the end card come as finished pictures. Editors have none of ffmpeg's transitions but the dissolve, and
    # that needs pictures after the end of a clip, which a take that is not trimmed does not have: the film holds its last picture meanwhile.
    special=[(0,math.ceil(.8*fps)+1,"fade-in")]*st["fade"]
    special+=[(at[i],at[i]+math.ceil(min(sec,secs[i])*fps)+1,f"scene-{i+1:02}-{m.replace(' ','-')}") for i,(m,sec) in enumerate(film.mixes(ctx)) if m]
    special+=[(end,total,"end-card")] if titles.card_sec(st) else [(max(0,end-fps-1),total,"fade-out")]*st["fade"]
    special.sort(key=lambda x:x[0]); pieces=[]; files=[]
    j["step"]="Cutting the transitions"
    for n,(a,b,name) in enumerate(special):
        P.check_stop(); b=min(b,total,special[n+1][0] if n+1<len(special) else total)
        if a>=b: continue
        source=OUTDIR/ctx["file"] if name=="end-card" else joined  # the card's text is drawn in the film's last pass
        P.ff("-i",source,"-vf",f"trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS,scale={w}:{h}:flags=lanczos,setsar=1","-an","-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","12","-r",fps,tmp/f"{name}.mp4")
        pieces.append((f"{name}.mp4",a,0,b-a,b-a,fps)); files.append(tmp/f"{name}.mp4")
    P.check_stop(); j["step"]="Writing the sound tracks"; voice,sfx=film.tracks(ctx,takes,secs,voices,starts,dur,lambda name:tmp/name.replace("sfx","effects"))
    music=P.build_track([(OUTDIR/ctx["score"]["wav"],dur)],dur,tmp/"music.wav") if st["music"] else None
    sound=[Path(x) for x in (voice,music,sfx) if x]; files+=sound
    scenes=[(f"scene-{i+1:02}.mp4",a,f,n,w,t.get("fps",32)) for i,(t,a,f,n,w) in enumerate(zip(takes,at,first,lens,whole))]
    for i,(c,gain) in enumerate(zip(clips,gains)):  # editors do not read the colours that Slate matched, or the look, from the timeline, so they are in the pictures
        look=finish.graph(st["finish"],*P.ff_size(c)); tint=f"{P.tint(gain)},fps={takes[i].get('fps',32)}" if set(gain)!={1} else "null"  # fps: setpts forgets it, and the look counts with it
        if look or tint!="null": P.check_stop(); clips[i]=tmp/f"even{i}.mp4"; P.ff("-i",c,"-filter_complex",f"[0:v]{tint}[i];{look or '[i]null[o]'}","-map","[o]","-r",takes[i].get("fps",32),"-an","-c:v","libx264","-preset","fast","-crf","12",clips[i])
    timeline(tmp/"film.xml",ctx["title"],fps,(w,h),total,[scenes,pieces],[x.name for x in sound]); files.append(tmp/"film.xml")
    if ctx.get("said"): (tmp/"subtitles.srt").write_text(titles.srt(ctx["said"]),encoding="utf-8"); files.append(tmp/"subtitles.srt")
    more=film.subtitles(ctx); more=more if len(more)>1 else {}
    for lang,said in more.items(): f=tmp/f"subtitles.{lang}.srt"; f.write_text(titles.srt(said),encoding="utf-8"); files.append(f)
    (tmp/"read me.txt").write_text(README.format(title=ctx["title"],look=f"\nThe look of the film ({finish.LOOKS[st['finish']]['title']}) is in the clips. For clips without it, choose None under Finish, update the film and export again." if finish.graph(st["finish"],2,2) else "",more=", and in each language in a file of its own" if more else "",sound=", ".join(x.stem for x in sound) or "none"),encoding="utf-8"); files.append(tmp/"read me.txt")
    j["step"]="Packing"
    with zipfile.ZipFile(tmp/"export.zip","w") as z:  # stored: video does not get smaller
        for (name,*_),c in zip(scenes,clips): P.check_stop(); z.write(c,name)
        for f in files: z.write(f,f.name)
    return tmp/"export.zip"

def node(tag, *inside, **attrs):
    e=ET.Element(tag,attrs)
    for x in inside:
        if isinstance(x,ET.Element): e.append(x)
        else: e.text=str(x)
    return e

def timeline(out, title, fps, size, total, video, sound):
    """The film as Final Cut Pro 7 XML (xmeml), the one format both programs are documented to import. Premiere's list of supported
    files has "FCP XML", which is this one, and neither FCPXML nor OTIO; Resolve's manual names Final Cut Pro 7 and X XML under File >
    Import > Timeline. Checked 2026-12-23: helpx.adobe.com/premiere/desktop/organize-media/import-files/supported-file-formats.html, and
    for the elements Apple's "Final Cut Pro XML Interchange Format". Everything is counted in frames of the film.
    video: tracks of (file, start, first frame used, length, length of the whole file, the file's own rate). sound: files as long as the film."""
    # shortcut: only the file names are written, for nobody knows where the zip is unpacked; a program that does not look beside the xml asks for the folder once
    def rate(n=fps): return node("rate",node("timebase",n),node("ntsc","FALSE"))
    def picture(n=fps): return node("samplecharacteristics",rate(n),node("width",size[0]),node("height",size[1]),node("pixelaspectratio","square"),node("fielddominance","none"))
    def heard(): return node("samplecharacteristics",node("depth",16),node("samplerate",48000))
    def file(name, long, n, media): return node("file",node("name",name),node("pathurl",name),rate(n),node("duration",round(long*n/fps)),node("media",media),id=name)
    def item(name, start, first, n, whole, source, *more, tag=""):
        return node("clipitem",node("name",Path(name).stem),node("enabled","TRUE"),node("duration",whole),rate(),node("start",start),node("end",start+n),node("in",first),node("out",first+n),source,*more,id=name+tag)
    seen=[node("track",*(item(name,start,first,n,whole,file(name,whole,own,node("video",picture(own)))) for name,start,first,n,whole,own in t)) for t in video if t]
    tracks=[]
    for i,name in enumerate(sound):  # left and right on two tracks, as Final Cut had them; the attributes make one stereo track of them in Premiere
        for ch in (1,2):
            links=[node("link",node("linkclipref",f"{name}-{c}"),node("mediatype","audio"),node("trackindex",2*i+c),node("clipindex",1),node("groupindex",1)) for c in (1,2)]
            source=file(name,total,fps,node("audio",heard(),node("channelcount",2))) if ch==1 else node("file",id=name)
            tracks.append(node("track",item(name,0,0,total,total,source,node("sourcetrack",node("mediatype","audio"),node("trackindex",ch)),*links,tag=f"-{ch}"),node("outputchannelindex",ch),
                currentExplodedTrackIndex=str(ch-1),totalExplodedTrackCount="2",premiereTrackType="Stereo"))
    title=re.sub("[\x00-\x1f\x7f\ud800-\udfff\ufffe\uffff]"," ",title)  # XML cannot hold these
    root=node("xmeml",node("sequence",node("name",title),node("duration",total),rate(),
        node("timecode",rate(),node("string","00:00:00:00"),node("frame",0),node("displayformat","NDF")),
        node("media",node("video",node("format",picture()),*seen),node("audio",node("numOutputChannels",2),node("format",heard()),*tracks)),id="film"),version="4")
    ET.indent(root); Path(out).write_bytes(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'+ET.tostring(root,encoding="unicode").encode("utf-8"))

# ---------------- for a platform ----------------
def window(clips, W, H, tmp):
    """clips: (file, first second, seconds). Where the part of the picture sits that fills a W x H frame: 0-1 across and down. It shows as much of the faces as it can.
    shortcut: it stands still for a whole shot; follow the face when people walk out of it."""
    if not faces.ready(): return .5,.5
    boxes=[]; part=(1,1)  # both in parts of the picture
    for c,a,sec in clips:
        for t in LOOKS_AT:
            P.check_stop(); im=faces.read(P.frame_at(c,a+t*sec,tmp/"look.png")); h,w=im.shape[:2]; k=max(W/w,H/h); part=(W/w/k,H/h/k)
            boxes+=[(x/w,y/h,a/w,b/h) for _,(x,y,a,b) in faces.find(im)]
    size=[a*b for _,_,a,b in boxes]; whole=sum(size)
    def best(side):
        room=1-part[side]
        if not boxes or room<.001: return .5
        middle=sum(s*(b[side]+b[side+2]/2) for s,b in zip(size,boxes))/whole
        def shown(p): lo=p*room; return sum(s*max(0,min(lo+part[side],b[side]+b[side+2])-max(lo,b[side]))/b[side+2] for s,b in zip(size,boxes))/whole
        return max((n/50 for n in range(51)),key=lambda p:(round(shown(p),3),-abs(p*room+part[side]/2-middle)))
    return best(0),best(1)

def for_platform(j, ctx, tmp, p, look):
    """The film's clips in the new frame, joined as in the film, with the film's sound; the text is drawn for the new frame."""
    st=ctx["settings"]; W,H=p["w"],p["h"]; scenes=ctx["scenes"]; takes=[film.take(ctx,s) for s in scenes]; clips=[OUTDIR/t["clip"] for t in takes]; new=[]; at=(.5,.5)
    for i,c in enumerate(clips):
        P.check_stop(); j["step"]=f"Framing scene {i+1} of {len(clips)}"
        if look=="fit":
            vf=P.framed(W,H,True)
        else:
            if not (i and scenes[i]["continues"]):  # one shot, one place: a continued scene must not jump
                n=next((n for n in range(i+1,len(scenes)) if not scenes[n]["continues"]),len(scenes))
                shot=[(x,film.ends(t)[0],film.length(t)) for x,t in zip(clips[i:n],takes[i:n])]
                at=window(shot,W,H,tmp)
            vf=f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}:(iw-ow)*{at[0]}:(ih-oh)*{at[1]},setsar=1"
        new.append(tmp/f"{i}.mp4"); P.ff("-i",c,"-filter_complex",f"[0:v]{vf}[o]","-map","[o]",*finish.encode(False,16),new[-1])
    P.check_stop(); gains=film.even(j,ctx,takes); j["step"]="Joining the scenes"; text=titles.key(st,film.logo(ctx),film.written(ctx)); joined=film.join(ctx,takes,new,gains,tmp/"joined.mp4",last=not text); full=tmp/"full.mp4"
    P.ff("-i",joined,"-i",OUTDIR/ctx["file"],"-map","0:v","-map","1:a?","-c","copy",full)
    if not text: return full
    P.check_stop(); j["step"]="Adding the text"; pic=film.logo(ctx); lang=st["captions"] and st["captions_lang"] or film.spoken_words(ctx)[0]
    return titles.finish(full,tmp/"text.mp4",0,st,lang,ctx.get("said") or [],pic and OUTDIR/pic,st["fps"],st["fade"],ctx.get("words") or [])
