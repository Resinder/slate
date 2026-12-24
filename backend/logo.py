"""Slate Studio — logos: a mark that a model drew (or the user's own picture) as flat shapes, and the name beside it in a real
font, because picture models misspell names. Everything is outlines: an SVG that needs no font, and a PNG drawn from the same shapes.
A logo is what `new` returns, kept in the note of the result; `parts` lays it out, `svg` and `png` draw it."""
import colorsys, io, re, zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import cv2, numpy as np
import uharfbuzz as hb
import vtracer
from titles import capitals, FONTS, LETTERING

SIDE = 1024      # pixels: the picture of a mark is looked at in this size
K = 3            # and traced that many times larger: the soft edge of the picture then says where the line runs, and a circle is round
M = 100          # units: the longer side of the mark in the layout
LAYOUTS = {"beside":"Beside", "above":"Above", "mark":"Mark only", "words":"Name only"}
ON = {"colour":"In colour", "black":"Black", "white":"White"}  # for paper and light grounds, for stamps, for dark grounds
MARKS = {  # what kind of mark -> how it is asked for
    "Symbol":"a simple geometric symbol built from a few basic shapes",
    "Line":"drawn with one thick even line, monoline",
    "Emblem":"a compact round emblem, a badge without any writing",
    "Mascot":"a friendly mascot character, bold simple shapes",
    "Negative space":"clever use of negative space, two meanings in one shape",
    "Abstract":"an abstract shape that suggests the idea without showing it",
}
COLOURS = {1:"one single colour", 2:"two flat colours", 3:"three flat colours", 4:"four flat colours"}
DEFAULTS = {"name":"","tagline":"","font":"Modern","layout":"beside","size":1.0,"spacing":0.0,"upper":False,"ink":"#101012","tagink":"#101012","fills":[]}

def ask(idea, kind, n, hues="", sketch=False):
    """The words for the picture model. sketch: image 1 is the user's own drawing of it."""
    idea=idea.strip(" .,"); what=f"the drawing in image 1, drawn cleanly{f', as {idea}' if idea else ''}" if sketch else idea
    return (f"Flat vector logo mark: {what}. {MARKS[kind].capitalize()}. {COLOURS[n].capitalize()}{f' ({hues.strip()})' if hues.strip() else ''}, crisp edges, solid fills, no gradients, no shading, no shadows. "
            "A single mark, centered with a wide empty margin on a plain pure white background. No text, no letters, no words, no mockup.")

# ---------------- a picture as flat shapes ----------------
def flat(img, n):
    """BGR(A) picture -> (which colour every pixel has, -1 for the ground, K times larger; the colours as #rrggbb, the largest first)."""
    k=SIDE/max(img.shape[:2]); img=cv2.resize(img,None,fx=k,fy=k,interpolation=cv2.INTER_AREA if k<1 else cv2.INTER_CUBIC)
    clear=img[...,3]<128 if img.shape[2]==4 else np.zeros(img.shape[:2],bool); clear=clear if clear.any() else None
    lab=cv2.cvtColor(img[...,:3],cv2.COLOR_BGR2LAB).astype(np.float32); h,w=lab.shape[:2]
    # colours are looked for away from the edges, where they mix
    calm=cv2.morphologyEx(img[...,:3],cv2.MORPH_GRADIENT,np.ones((3,3),np.uint8)).max(2)<24
    if clear is not None: calm&=~clear
    pick=lab[calm] if calm.sum()>500 else lab.reshape(-1,3)
    cv2.setRNGSeed(1); _,_,mid=cv2.kmeans(pick[::max(1,len(pick)//40000)].copy(),n+(clear is None)+2,None,(3,40,.5),4,cv2.KMEANS_PP_CENTERS)
    which=lambda mid: np.argmin(np.stack([((lab-c)**2).sum(2) for c in mid]),0)
    keep=[]; idx=which(mid); size=np.bincount(idx[~clear] if clear is not None else idx.ravel(),minlength=len(mid))
    for i in np.argsort(-size):  # near ones are one colour; small ones are dirt
        if size[i]>.004*h*w and all(np.linalg.norm(mid[i]-mid[j])>22 for j in keep): keep.append(i)
    mid=mid[keep]; idx=which(mid)
    if clear is None:
        rim=np.concatenate([idx[:6].ravel(),idx[-6:].ravel(),idx[:,:6].ravel(),idx[:,-6:].ravel()]); ground=int(np.bincount(rim).argmax())
    else: ground=-1
    use=[i for i in range(len(mid)) if i!=ground][:n]
    if not use: raise RuntimeError("There is no mark in this picture: it has one colour only.")
    big=lambda x: cv2.resize(x,None,fx=K,fy=K,interpolation=cv2.INTER_CUBIC)
    lab=cv2.cvtColor(big(img[...,:3]),cv2.COLOR_BGR2LAB).astype(np.float32); kept=use+([ground] if ground>=0 else []); idx=which(mid[kept]); out=np.where(idx<len(use),idx,-1).astype(np.int16)
    if clear is not None: out[big(img[...,3])<128]=-1
    out=cv2.medianBlur((out+1).astype(np.uint8),4*K+1).astype(np.int16)-1  # where two colours mix, a third one may lie in between
    rgb=cv2.cvtColor(mid[use][None].astype(np.uint8),cv2.COLOR_LAB2RGB)[0]
    return out,["#%02x%02x%02x"%tuple(int(v) for v in c) for c in rgb]

def trace(mask):
    """A mask of `flat` as one SVG path, with its holes, in pixels of the picture."""
    k=K; mask=cv2.GaussianBlur(mask.astype(np.uint8)*255,(0,0),1.2*k)>127
    h,w=mask.shape; img=np.full((h,w,4),255,np.uint8); img[mask,:3]=0
    s=vtracer.Config(clustering="bw",hierarchical="cutout",mode="spline",filter_speckle=8*k,corner_threshold=60,length_threshold=6,splice_threshold=45,simplify=2.0,path_precision=1,optimize=0).convert_pixels(img.tobytes(),w,h)
    out=""
    for tag in re.findall(r"<path[^>]*>",s):
        at=re.search(r'translate\(([-\d.]+)[ ,]+([-\d.]+)\)',tag); dx,dy=map(float,at.groups()) if at else (0,0)
        out+=moved(re.search(r'\bd="([^"]*)"',tag)[1],1/k,dx/k,dy/k)
    return out

def mark(img, n):
    """BGR(A) picture -> {"shapes":[path,...],"fills":[#rrggbb,...],"solo":path,"w","h"}, trimmed. solo: all of it for one colour. Later shapes lie on earlier ones, which
    reach a little under them: no gap between two colours, and no rim of the lower one."""
    idx,fills=flat(img,n); shapes=[]
    for i in range(len(fills)):
        above=(idx>i)&(cv2.dilate((idx<i).astype(np.uint8),np.ones((3,3),np.uint8),iterations=2*K)==0)
        shapes.append(trace((idx==i)|above))
    fills=[f for f,s in zip(fills,shapes) if s]; shapes=[s for s in shapes if s]
    if not shapes: raise RuntimeError("There is no mark in this picture.")
    # in one colour the parts would melt together: leave a gap where two of them touch
    seam=np.zeros(idx.shape,np.uint8)
    for a,b,c,d in ((idx[1:],idx[:-1],seam[1:],seam[:-1]),(idx[:,1:],idx[:,:-1],seam[:,1:],seam[:,:-1])): touch=(a!=b)&(a>=0)&(b>=0); c[touch]=d[touch]=1
    solo=trace((idx>=0)&(cv2.dilate(seam,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(14*K+1,14*K+1)))==0)) if seam.any() else "".join(shapes)
    x0,y0,x1,y1=bounds(shapes); k=M/max(x1-x0,y1-y0)
    return {"shapes":[moved(s,k,-x0*k,-y0*k) for s in shapes],"fills":fills,"solo":moved(solo,k,-x0*k,-y0*k),"w":round((x1-x0)*k,2),"h":round((y1-y0)*k,2)}

# ---------------- paths: absolute M L Q C Z only ----------------
SIZE = {"M":2,"L":2,"Q":4,"C":6,"Z":0}
def steps(d):
    """A path as [(letter, numbers)]. Several groups of numbers after one letter are several steps."""
    out=[]
    for c,rest in re.findall(r"([A-Za-z])([^A-Za-z]*)",d):
        v=[float(x) for x in re.findall(r"-?\d*\.?\d+",rest)]; n=SIZE[c.upper()]
        if c not in SIZE and c!="z": raise ValueError("a path with "+c)
        if not n: out.append(("Z",[])); continue
        for i in range(0,len(v),n): out.append(("L" if c=="M" and i else c,v[i:i+n]))
    return out
def moved(d, k, dx, dy):
    num=lambda x: f"{x:.2f}".rstrip("0").rstrip(".")
    return "".join(c+" ".join(num(x*k+(dy if i%2 else dx)) for i,x in enumerate(v)) for c,v in steps(d))
def outline(d, k=1.0):
    """A path as closed polygons, k: how much larger they will be drawn (for how finely curves are cut)."""
    out=[]; now=[]; at=(0,0)
    for c,v in steps(d):
        if c in "MZ":
            if len(now)>2: out.append(np.array(now))
            now=[tuple(v)] if c=="M" else []
        elif c=="L": now.append(tuple(v))
        else:
            p=np.array([at,*zip(v[::2],v[1::2])]); n=int(min(24,max(3,np.abs(np.diff(p,axis=0)).sum()*k/6))); t=np.linspace(0,1,n+1)[1:,None]; s=1-t
            now+=map(tuple,s*s*p[0]+2*s*t*p[1]+t*t*p[2] if c=="Q" else s**3*p[0]+3*s*s*t*p[1]+3*s*t*t*p[2]+t**3*p[3])
        if v: at=tuple(v[-2:])
    if len(now)>2: out.append(np.array(now))
    return out
def bounds(shapes):
    p=np.concatenate([q for s in shapes for q in outline(s)]); return *p.min(0).tolist(),*p.max(0).tolist()

# ---------------- letters ----------------
@lru_cache(20)
def font(name):
    f=FONTS/LETTERING[name][2]; return hb.Font(hb.Face(hb.Blob.from_file_path(str(f))))
def letters(text, name, spacing=0.0):
    """A line of text -> one path per letter, a capital H being 1 high, its foot at 0. spacing: more room between letters, in heights."""
    f=font(name); unit=height(name); buf=hb.Buffer(); buf.add_str(text); buf.guess_segment_properties(); hb.shape(f,buf,{"kern":True,"liga":not spacing})
    if lost:=[text[i.cluster] for i in buf.glyph_infos if not i.codepoint]: raise ValueError(f"The lettering “{name}” has no “{lost[0]}”. Choose another one.")
    draw=hb.DrawFuncs(); out=[]; x=0
    n=lambda *v: " ".join(f"{(a/unit) if i%2==0 else -a/unit:.4f}" for i,a in enumerate(v))
    draw.set_move_to_func(lambda a,b,o:o.append("M"+n(a,b))); draw.set_line_to_func(lambda a,b,o:o.append("L"+n(a,b))); draw.set_close_path_func(lambda o:o.append("Z"))
    draw.set_quadratic_to_func(lambda a,b,c,d,o:o.append("Q"+n(a,b,c,d))); draw.set_cubic_to_func(lambda a,b,c,d,e,g,o:o.append("C"+n(a,b,c,d,e,g)))
    for i,p in zip(buf.glyph_infos,buf.glyph_positions):
        got=[]; f.draw_glyph(i.codepoint,draw,got)
        if got: out.append(("".join(got),x+p.x_offset/unit,-p.y_offset/unit))
        x+=p.x_advance/unit+spacing
    return out
@lru_cache(20)
def height(name):
    f=font(name); got=[]; d=hb.DrawFuncs(); d.set_move_to_func(lambda a,b,o:o.append(b)); d.set_line_to_func(lambda a,b,o:o.append(b)); d.set_quadratic_to_func(lambda a,b,c,e,o:o.append(e)); d.set_cubic_to_func(lambda a,b,c,e,g,h,o:o.append(h)); d.set_close_path_func(lambda o:None)
    f.draw_glyph(f.get_nominal_glyph(ord("H")),d,got); return max(got)

# ---------------- the layout ----------------
def bound(l):
    """Bring what a page sent within bounds; ValueError for a choice that does not exist."""
    l={**DEFAULTS,**{k:v for k,v in l.items() if k in DEFAULTS or k=="mark"}}
    if l["font"] not in LETTERING or l["layout"] not in LAYOUTS: raise ValueError("unknown choice")
    if len(l["fills"])!=len(l["mark"]["shapes"] if l["mark"] else []) or not all(re.fullmatch("#[0-9a-fA-F]{6}",str(c)) for c in (l["ink"],l["tagink"],*l["fills"])): raise ValueError("a colour is #rrggbb, one for each part of the mark")
    l["name"]=" ".join(l["name"].split())[:60]; l["tagline"]=" ".join(l["tagline"].split())[:90]; l["size"]=max(.4,min(2.5,float(l["size"]))); l["spacing"]=max(-.1,min(1,float(l["spacing"])))
    if not l["name"] or not l["mark"]: l["layout"]="mark" if l["mark"] else "words"
    if not l["mark"] and not l["name"]: raise ValueError("A logo needs a mark or a name.")
    return l

def big(l, text):
    """In capitals. Turkish and Azerbaijani have an İ of their own: known by the letters that only they use.
    shortcut: a name without such a letter gets I, until a logo knows its language; typing İ helps."""
    return capitals(text,"tr" if re.search("[ığşəİĞŞƏ]",l["name"]+l["tagline"]) else "")
def line(text, name, high, spacing):
    """A line of text `high` units high -> (paths, x0, y0, x1, y1) with its foot at 0."""
    s=[moved(d,high,x*high,y*high) for d,x,y in letters(text,name,spacing)]
    if not s: raise ValueError("There is nothing to see in this name.")
    return s,*bounds(s)

def parts(l, on="colour"):
    """The logo laid out -> ([(paths, colour), ...], width, height)."""
    out=[]; m=l["mark"] if l["layout"]!="words" else None; one={"black":"#000000","white":"#ffffff"}.get(on)
    put=lambda paths,dx,dy,colour: out.append(([moved(p,1,dx,dy) for p in paths],one or colour))
    if m and one: put([m["solo"]],0,0,one)
    elif m:
        for s,c in zip(m["shapes"],l["fills"]): put([s],0,0,c)
    if l["layout"]!="mark":
        above=l["layout"]=="above"; high=(24 if above else 40 if l["tagline"] else 48)*l["size"]; text=big(l,l["name"]) if l["upper"] else l["name"]
        name,nx0,ny0,nx1,ny1=line(text,l["font"],high,l["spacing"]); wide=nx1-nx0; blocks=[(name,nx0,wide,l["ink"])]; foot=[0]
        if l["tagline"]:
            t=line(big(l,l["tagline"]),"Modern" if l["font"] in ("Handwritten","Poster","Heavy","Slab") else l["font"],1,.22); k=min(high*.3,wide/(t[3]-t[1])) if wide>high*3 else high*.3
            blocks.append(([moved(p,k,0,0) for p in t[0]],t[1]*k,(t[3]-t[1])*k,l["tagink"])); foot.append(max(ny1,high*.12)+high*.3+k)
        top,bottom=-high,foot[-1]  # what the eye takes as the block: from the capitals to the last foot
        for (paths,x0,w,c),y in zip(blocks,foot):
            if above and m: put(paths,m["w"]/2-w/2-x0,m["h"]+M*.2-top+y,c)
            elif m: put(paths,m["w"]+M*.24-x0,m["h"]/2-(top+bottom)/2+y,c)
            else: put(paths,(max(b[2] for b in blocks)-w)/2-x0 if len(blocks)>1 else -x0,y,c)
    x0,y0,x1,y1=bounds([p for ps,_ in out for p in ps]); edge=M*.08
    return [([moved(p,1,edge-x0,edge-y0) for p in ps],c) for ps,c in out],x1-x0+2*edge,y1-y0+2*edge

def svg(l, on="colour"):
    out,w,h=parts(l,on); title=re.sub("[<>&\"]"," ",l["name"])
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.2f} {h:.2f}" role="img" aria-label="{title}">'+"".join(f'<path fill="{c}" d="{"".join(ps)}"/>' for ps,c in out)+"</svg>"

def png(l, side=2048, on="colour"):
    """The longer side has that many pixels; the ground is clear -> BGRA."""
    out,w,h=parts(l,on); return drawn(out,w,h,side/max(w,h))
def drawn(out, w, h, k):
    """[(paths, colour), ...] on a clear ground of w x h, drawn k times as large -> BGRA."""
    k*=2; W,H=(max(1,round(x*k/2)) for x in (w,h)); pic=np.zeros((H,W,4),np.float32)  # colour times cover, cover
    for paths,c in out:
        bgr=np.float32([int(c[i:i+2],16) for i in (5,3,1)]+[255])
        for p in paths:  # one by one, each in its own corner at twice the size: joined letters lie on each other
            poly=[q*k for q in outline(p,k)]
            if not poly: continue
            lo=np.maximum(np.min([q.min(0) for q in poly],0)//2-1,0).astype(int); hi=np.minimum(np.max([q.max(0) for q in poly],0)//2+2,(W,H)).astype(int); one=np.zeros((*(hi-lo)[::-1]*2,),np.uint8)
            if not one.size: continue
            cv2.fillPoly(one,[np.round((q-lo*2)*16).astype(np.int32) for q in poly],255,cv2.LINE_AA,4)
            a=cv2.resize(one,None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA).astype(np.float32)[...,None]/255; at=pic[lo[1]:hi[1],lo[0]:hi[0]]; at*=1-a; at+=bgr*a
    pic[...,:3]*=255/np.maximum(pic[...,3:],1); return np.clip(pic,0,255).round().astype(np.uint8)
def paper(l, side=1024, on="colour"):
    """The logo in the middle of a white square: a profile picture, and what a picture or video model can work with."""
    p=png(l,round(side*.72),on); h,w=p.shape[:2]; out=np.full((side,side,3),255,np.uint8); y,x=(side-h)//2,(side-w)//2; a=p[...,3:]/255
    out[y:y+h,x:x+w]=(p[...,:3]*a+255*(1-a)).round(); return out
def coded(img): return cv2.imencode(".png",img)[1].tobytes()

def files(l):
    """Everything a printer, a web page and a social network ask for, one after the other: (name, text or bytes)."""
    has=[k for k in LAYOUTS if (l["mark"] or k=="words") and (l["name"] or k=="mark")]; jobs=[(k,on) for k in has for on in ON]
    with ThreadPoolExecutor(6) as pool:
        pics=pool.map(lambda job: coded(png({**l,"layout":job[0]},2048,job[1])),jobs)
        for (k,on),pic in zip(jobs,pics):
            name=f"{LAYOUTS[k]}/{ON[on]}"; yield name+".svg",svg({**l,"layout":k},on); yield name+".png",pic
    yield "Profile picture.png",coded(paper({**l,"layout":"mark" if l["mark"] else "words"}))
def kit(l):
    """files(l) as the bytes of a zip."""
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for name,data in files(l): z.writestr(name,data,zipfile.ZIP_STORED if name.endswith(".png") else None)
    return out.getvalue()

def sample(text, name, colour="#f4f1ea"):
    """A name in one lettering, for choosing: all of them stand on the same line and have the same height."""
    s,x0,_,x1,_=line(" ".join(text.split())[:40] or name,name,1,0); return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0-.05:.2f} -1.45 {x1-x0+.1:.2f} 2">'+f'<path fill="{colour}" d="{"".join(s)}"/></svg>'

def new(img=None, n=2, name="", tagline="", font="Modern", layout="beside"):
    """img: BGR(A) picture of the mark, or None for a name alone."""
    m=mark(img,n) if img is not None else None; dark=[c for c in (m or {"fills":[]})["fills"] if light(c)<.45]
    for t in (name,tagline): t.strip() and letters(t,font)  # what the lettering lacks shows now
    return bound({"mark":m,"name":name,"tagline":tagline,"font":font,"layout":layout,"fills":m["fills"] if m else [],"ink":dark[0] if dark else DEFAULTS["ink"],"tagink":dark[0] if dark else DEFAULTS["ink"]})
def light(c): r,g,b=(int(c[i:i+2],16)/255 for i in (1,3,5)); return colorsys.rgb_to_hls(r,g,b)[1]
