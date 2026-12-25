"""Slate Studio — posters and social pictures: a picture, words in a real font and a logo, laid out anew for every size.
A design is what `bound` returns, kept in the note of the result; `draw` lays it out in one size, `kit` in all of them.
A post to swipe through is one design with `pages`: each further picture has words, a layout and a place of its own (LEAF), and shares colours, lettering and logo.
Lengths are pixels of the size that is drawn; letters are measured by the height of a capital."""
import io, re, zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
import cv2, numpy as np
import logo
from titles import LETTERING

SIZES = {  # name, width, height, what lies over it in the apps: parts of the height at the top and at the bottom
    "square":("Square post",1080,1080,0,0), "portrait":("Portrait post",1080,1350,0,0), "story":("Story",1080,1920,.11,.15),
    "wide":("Wide screen",1920,1080,0,0), "link":("Link preview",1200,630,0,0), "print":("Print, A4",2480,3508,0,0)}
SWIPED = ("square","portrait","story")  # the sizes a post to swipe through is put online in
PAPER = {"print":(595.28,841.89), "portrait":(810,1012.5)}  # the sizes that are also a PDF, in points; as one, LinkedIn swipes through the pictures
PAGES = 10  # pictures of a post, the first one counted
STYLES = {"photo":"Full picture", "cut":"Cut out", "split":"Half and half", "frame":"Framed", "words":"Words only"}
SIDES = {"":"By itself", "start":"Top or left", "end":"Bottom or right"}  # where the words stand
TEXTS = {"head":160, "text":400, "call":40, "small":160}  # the words, and how many letters each may have
COLOURS = ("ground","ink","accent")
DEFAULTS = {**dict.fromkeys(TEXTS,""),"style":"photo","font":"Heavy","upper":False,"side":"","at":None,"zoom":1.0,"logo":True,"ground":"#101012","ink":"#f6f2ea","accent":"#ffcb3d","pages":[]}
LEAF = (*TEXTS,"style","side","at","zoom")
QUIET = {"Elegant","Geometric","Soft","Classic","Typewriter"}  # letterings that can also be read when they are small; the others go with Modern

# ---------------- colours ----------------
def bgr(c): return np.float32([int(c[i:i+2],16) for i in (5,3,1)])
def code(c): b,g,r=(int(round(max(0,min(255,float(x))))) for x in c); return f"#{r:02x}{g:02x}{b:02x}"
def shine(c): v=bgr(c)/255; v=np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4); return float(v@[.0722,.7152,.2126])
def contrast(a, b): x,y=sorted((shine(a),shine(b))); return (y+.05)/(x+.05)
def on(c): return max(("#101012","#ffffff"),key=lambda x: contrast(x,c))
def mixed(a, b, t): return code(bgr(a)*(1-t)+bgr(b)*t)
def tone(c, l, s=1.0):
    """The same hue, l (0-1) light, s: how much of its colour stays."""
    h,_,sat=cv2.cvtColor((bgr(c)/255).reshape(1,1,3),cv2.COLOR_BGR2HLS)[0,0]; return code(cv2.cvtColor(np.float32([[[h,l,min(1,sat*s)]]]),cv2.COLOR_HLS2BGR)[0,0]*255)
def readable(c, ground, least=3.0):
    """c, moved towards black or white until it can be read on the ground."""
    for t in np.linspace(0,1,11):
        if contrast(got:=mixed(c,on(ground),t),ground)>=least: return got
    return on(ground)
def strongest(img):
    """The colour a picture has most of, and the one that strikes the eye or None. A clear ground does not count."""
    p=cv2.resize(img[...,:3],(64,64),interpolation=cv2.INTER_AREA).reshape(-1,3)
    if img.shape[2]==4: seen=cv2.resize(img[...,3],(64,64),interpolation=cv2.INTER_AREA).ravel()>200; p=p[seen] if seen.sum()>50 else p
    n=min(6,len(np.unique(p,axis=0))); cv2.setRNGSeed(7); _,which,mid=cv2.kmeans(np.float32(p),n,None,(3,20,1.0),3,cv2.KMEANS_PP_CENTERS)
    share=np.bincount(which.ravel(),minlength=n)/len(p); strong=(mid.max(1)-mid.min(1))/255; best=int((strong*np.sqrt(share)).argmax()); return code(mid[int(share.argmax())]),code(mid[best]) if strong[best]>.12 else None
def palettes(img=None, sign=None):
    """Sets of ground, ink and accent that go with a picture and with a logo -> [{ground,ink,accent}], the best first."""
    main,vivid=strongest(img) if img is not None else ("#33475b",None); brand=strongest(sign)[1] if sign is not None else None
    lead=brand or vivid or "#ffcb3d"; bold=tone(lead,.42,1.15); deep=tone(main,.09,.7); pale=tone(lead,.93,.6); out=[]
    for g,a in ((deep,tone(lead,.62,1.2)),(pale,tone(lead,.4,1.1)),(bold,tone(lead,.93,1) if on(bold)=="#ffffff" else tone(lead,.13,1)),("#f4f1ea",tone(lead,.45,1.1)),("#0d0d0e","#ffcb3d")):
        out.append({"ground":g,"ink":readable(mixed(on(g),g,.06),g,4.5),"accent":readable(a,g,2.2)})
    return [out[1],out[0],*out[2:]] if brand else out

# ---------------- the logo ----------------
def cleared(img, side=1000):
    """The user's logo as it is put on a design: without the plain ground it came on, cropped, not larger than it can be drawn."""
    if img.shape[2]==3: img=np.dstack([img,np.full(img.shape[:2],255,np.uint8)])
    if img[...,3].min()>250:
        p=img[...,:3].copy(); H,W=p.shape[:2]; edge=np.concatenate([p[0],p[-1],p[:,0],p[:,-1]]).astype(int); plain=np.median(edge,0)
        if (np.abs(edge-plain).max(1)<14).mean()>.95:  # else it is a picture up to its edge, and stays one
            p=np.pad(p,((1,1),(1,1),(0,0)),mode="edge"); seen=np.zeros((H+4,W+4),np.uint8); p[[0,-1]]=plain; p[:,[0,-1]]=plain
            cv2.floodFill(p,seen,(0,0),0,(16,)*3,(16,)*3,4|(255<<8)|cv2.FLOODFILL_MASK_ONLY|cv2.FLOODFILL_FIXED_RANGE); img=img.copy(); img[...,3]=255-cv2.GaussianBlur(seen[2:-2,2:-2],(3,3),0)
    x,y,w,h=cv2.boundingRect(np.uint8(img[...,3]>24))
    if not w: raise RuntimeError("This logo is empty.")
    img=img[y:y+h,x:x+w]; k=side/max(w,h); return cv2.resize(img,None,fx=k,fy=k,interpolation=cv2.INTER_AREA) if k<1 else img
def lights(px): v=px/255; return np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)@[.0722,.7152,.2126]
def lost(px, ground):
    """Which pixels go under in the ground: as light as it, and not of a colour that shows all the same (yellow on white)."""
    light,g=lights(px),shine(ground); return ((np.maximum(light,g)+.05)/(np.minimum(light,g)+.05)<1.7)&(np.abs(px.astype(int)-bgr(ground)).max(-1)<110)
def letters(img, ground):
    """A logo whose letters go under in the ground, with those in the colour that can be read there and the rest as it was. What touches
    the rest (the dark stripes on a yellow board) stays. None when that is much: there the ground would eat into the drawing."""
    solid=img[...,3]>24; gone=solid&lost(img[...,:3],ground); read=on(ground)
    broad=lambda m: cv2.morphologyEx(np.uint8(m),cv2.MORPH_OPEN,np.ones((5,5),np.uint8)); rest=broad(solid&~gone)  # broad: without the soft rim of the letters
    n,part,size,_=cv2.connectedComponentsWithStats(np.uint8(gone)); beside=lambda m: np.isin(np.arange(n),part[(cv2.dilate(np.uint8(m),np.ones((7,7),np.uint8))>0)&gone])
    held=beside(rest)
    if size[held,-1].sum()>.25*rest.sum() or beside(broad(solid&~gone&lost(img[...,:3],read))).any(): return None  # the second: white paper inside a letter that would turn white
    out=img.copy(); free=cv2.dilate(np.uint8(gone&~held[part]),np.ones((5,5),np.uint8))>0; out[free&(rest==0),:3]=bgr(read); return out
def mark(img):
    """A logo -> what draws it for a ground: as it is where it can be seen; else in one colour, with other letters, or on a plate when that would fill in its drawing."""
    seen=img[img[...,3]>200][:,:3]; seen=seen[::max(1,len(seen)//4000)] if len(seen) else np.zeros((1,3),np.uint8); light=lights(seen)
    def put(ground):
        if lost(seen,ground).mean()<.12: return img
        if light.std()<.12: return np.dstack([np.full((*img.shape[:2],3),bgr(on(ground)),np.uint8),img[...,3]])
        if (own:=letters(img,ground)) is not None: return own
        plate=min(("#ffffff","#101012"),key=lambda c: lost(seen,c).mean()); h,w=img.shape[:2]; m=round(.16*min(w,h)); out=logo.drawn([([pill(w+2*m,h+2*m,m)],plate)],w+2*m,h+2*m,1); over(out[...,:3],img,m,m); return out
    return put

# ---------------- words ----------------
def split(words, wide, most):
    """Words with their widths in as few lines as fit a width -> [[word,...],...], or None when more than `most` are needed."""
    out=[[]]; at=0; gap=.32
    for w in words:
        if w is None: out.append([]); at=0; continue  # a new line of the user's own
        if out[-1] and at+gap+w[1]>wide: out.append([]); at=0
        at+=(gap if out[-1] else 0)+w[1]; out[-1].append(w[0])
        if at>wide+1e-6 or len(out)>most: return None
    return [l for l in out if l]
@lru_cache(4000)
def row(text, font): return logo.line(text,font,1,0)
@lru_cache(400)
def widths(text, font):
    out=[]
    for i,l in enumerate(text.split("\n")):
        out+=[None]*(i>0)+[(w,(lambda s: s[3]-s[1])(row(w,font))) for w in l.split()]
    return out
@lru_cache(400)
def fitted(text, font, wide, high, big, most):
    """A text set as large as a box lets it be, a capital at most `big` high -> (size, [(paths, x0, width, foot)], width, height)."""
    words=widths(text,font); tries=[]; most=max(most,words.count(None)+1)  # lines of the user's own are never too many
    for n in range(1,most+1):
        lo,hi=0,sum(w[1]+.32 for w in words if w)+.01
        if not split(words,hi,n): continue
        for _ in range(18):
            mid=(lo+hi)/2
            if split(words,mid,n): hi=mid
            else: lo=mid
        rows=[row(" ".join(l),font) for l in split(words,hi,n)]; foot=[-rows[0][2]]
        for a,b in zip(rows,rows[1:]): foot.append(foot[-1]+max(1.34,a[4]-b[2]+.2))  # as close as the letters allow
        w=max(r[3]-r[1] for r in rows); h=foot[-1]+rows[-1][4]; tries.append((min(big,wide/w,high/h)*(1-.002*n),rows,foot,w,h))
    k,rows,foot,w,h=max(tries,key=lambda t:t[0]); return k,[(r[0],r[1],r[3]-r[1],y) for r,y in zip(rows,foot)],w*k,h*k

def pill(w, h, r):
    """A box with round corners as a path."""
    q=r*.5523; return f"M{r} 0L{w-r} 0C{w-r+q} 0 {w} {r-q} {w} {r}L{w} {h-r}C{w} {h-r+q} {w-r+q} {h} {w-r} {h}L{r} {h}C{r-q} {h} 0 {h-r+q} 0 {h-r}L0 {r}C0 {r-q} {r-q} 0 {r} 0Z"

@lru_cache(40)
def kept(out, w, h): return logo.drawn(out,w,h,1)
def drawn(out, w, h):
    """Letters and shapes as a picture. Small ones are kept: while the picture is dragged about, the words stay the same."""
    return (kept if w*h<1e6 else kept.__wrapped__)(tuple((tuple(ps),c) for ps,c in out),w,h)

def pieces(d, what, wide, high, u, ground, middle=False):
    """The words of a design as pictures, one below the other, small enough for the box -> [(BGRA, room above it)], height. The headline gets what the others leave."""
    quiet=d["font"] if d["font"] in QUIET else "Modern"; s=1.0; upper=lambda t: logo.big({"name":d["head"]+d["text"],"tagline":d["call"]},t); what=[k for k in what if (d.get("mark") if k=="logo" else d[k].strip())]
    put=lambda paths,k,dx,dy: [logo.moved(p,k,dx,dy) for p in paths]
    def text(t, font, size, ink, most, tall):
        k,rows,w,h=fitted(t,font,round(wide),max(1,round(tall)),round(size,1),most)
        return w,h,lambda: drawn([(put(ps,k,-x*k+(w-l*k)/2*middle,y*k),ink) for ps,x,l,y in rows],max(1,w),max(1,h))
    def button(t, size):
        k,rows,w,h=fitted(t,quiet,round(wide-3.4*size),10**6,round(size,1),2); W,H=w+3.4*size,h+2.3*size
        return W,H,lambda: drawn([([pill(W,H,min(H/2,1.7*size))],d["accent"])]+[(put(ps,k,1.7*size-x*k+(w-l*k)/2,1.15*size+y*k),on(d["accent"])) for ps,x,l,y in rows],W,H)
    def sign(l):
        f=min(wide*.5/l.shape[1],.062*u*s/l.shape[0]*(1.5 if l.shape[0]>.7*l.shape[1] else 1)); w,h=(max(1,round(v*f)) for v in l.shape[1::-1]); return w,h,lambda: cv2.resize(l,(w,h),interpolation=cv2.INTER_AREA)
    for _ in range(14):
        got={k:(text(d[k],quiet,.025*u*s,d["ink"],9,10**6),.046) if k=="text" else (text(d[k],quiet,.019*u*s,mixed(d["ink"],ground,.22),5,10**6),.038) if k=="small" else
            (button(d[k],.023*u*s),.05) if k=="call" else (sign(d["mark"](ground)),.05) for k in what if k!="head"}
        used=sum(o[1]+g*u*s for o,g in got.values())-(0 if "head" in what or not got else next(iter(got.values()))[1]*u*s)
        if used<=high*(.58 if "head" in what else 1): break
        s*=.92
    if "head" in what: t=d["head"]; got={"head":(text(upper(t) if d["upper"] else t,d["font"],(.3 if d["style"]=="words" else .15)*u,d["ink"],7,high-used),0),**got}
    out=[(o[2](),g*u*s) for o,g in got.values()]; return out,sum(p.shape[0]+(g if i else 0) for i,(p,g) in enumerate(out))

# ---------------- putting it together ----------------
def over(c, p, x, y):
    """Lay a picture with a clear ground on another one."""
    x,y=round(x),round(y); h,w=p.shape[:2]; x0,y0,x1,y1=max(0,x),max(0,y),min(c.shape[1],x+w),min(c.shape[0],y+h)
    if x1<=x0 or y1<=y0: return
    q=p[y0-y:y1-y,x0-x:x1-x]; a=q[...,3:].astype(np.float32)/255; at=c[y0:y1,x0:x1]; at[:]=(at*(1-a)+q[...,:3]*a+.5).astype(np.uint8)
def pile(c, out, x, y, wide, middle=False):
    for i,(p,g) in enumerate(out): y+=g if i else 0; over(c,p,x+(wide-p.shape[1])/2 if middle else x,y); y+=p.shape[0]
    return y
def cover(img, w, h, at, box, zoom=1.0):
    """Fill a box with a picture, the point `at` of it in the middle as far as the picture reaches. Without one: the subject, `box`, and rather its feet cut off than its head."""
    w,h=round(w),round(h); H,W=img.shape[:2]; k=max(w/W,h/H)*max(1,zoom); cw,ch=w/k,h/k
    fx,fy=at or ((box[0]+box[2])/2,(box[1]+box[3])/2); tall=(box[3]-box[1])*H
    if not at and ch<tall*1.06: fy=(max(0,box[1]-.03)*H+ch/2)/H if ch>.5*tall else box[1]+.38*tall/H
    x=min(max(0,fx*W-cw/2),W-cw); y=min(max(0,fy*H-ch/2),H-ch)
    return cv2.warpAffine(cv2.GaussianBlur(img,(0,0),.45/k) if k<.6 else img,np.float32([[k,0,-x*k+(k-1)/2],[0,k,-y*k+(k-1)/2]]),(w,h),flags=cv2.INTER_CUBIC if k>1 else cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
def subject(cut):
    """Where the subject of a cut-out is -> box (x0,y0,x1,y1) in parts of the picture, and the edges of the picture that cut it off."""
    m=cut[...,3]>100; H,W=m.shape; cols,rows=np.flatnonzero(m.sum(0)>H*.004),np.flatnonzero(m.sum(1)>W*.004)
    if not len(cols) or not len(rows): return (0,0,1,1),set()
    n=max(2,W//200); ends={"left":m[:,:n].any(1).mean(),"right":m[:,-n:].any(1).mean(),"top":m[:n].any(0).mean(),"bottom":m[-n:].any(0).mean()}
    return (cols[0]/W,rows[0]/H,(cols[-1]+1)/W,(rows[-1]+1)/H),{k for k,v in ends.items() if v>.06}

def draw(d, size, pic=None, cut=None, scale=1.0):
    """One size of a design -> BGR. pic: BGR, cut: BGRA of the same picture; d["mark"]: ground -> the logo as BGRA, for that ground."""
    _,W,H,top,foot=SIZES[size]; W,H=round(W*scale),round(H*scale); wide=W>1.25*H; u=.6*min(W,H)+.4*max(W,H); m=round(.07*min(W,H)); top=max(m,round(top*H)); foot=max(m,round(foot*H)); g=d["ground"]
    style=d["style"] if pic is not None else "words"; style="photo" if style=="cut" and cut is None else style
    box,ends=subject(cut) if cut is not None else ((.25,.2,.75,.8),set()); at,zoom=d["at"],d["zoom"]
    c=np.empty((H,W,3),np.uint8); c[:]=np.round(bgr(g)); every=("head","text","call","small","logo"); inner=W-2*m; tall=H-top-foot
    if style=="photo":
        w=(.44 if wide else 1)*W-(m if wide else 2*m); out,h=pieces(d,every,w,tall*(1 if wide else .55),u,g); start=d["side"]=="start"
        if not d["side"]: start=wide and (at[0] if at else (box[0]+box[2])/2)>=.45  # below the subject, whose upper part is what one looks at; beside it on the side with more room
        if not out: c[:]=cover(pic,W,H,at,box,zoom)
        else:  # the picture goes on under the edge of the words and fades out there into the ground
            full=W if wide else H; part=w+1.4*m if wide else h+(top if start else foot)+.5*m; under=round(min(part,.2*full if wide else .24*full)); n=round(full-part+under); p=cover(pic,*((n,H) if wide else (W,n)),at,box,zoom)
            a=np.clip(np.arange(n,dtype=np.float32)/(under*2.1),0,1); a=a*a*(3-2*a); a=a if start else a[::-1]; a=a[None,:,None] if wide else a[:,None,None]; into=c[:,full-n:] if wide and start else c[:,:n] if wide else c[full-n:] if start else c[:n]
            into[:]=(p*a+bgr(g)*(1-a)+.5).astype(np.uint8)
            pile(c,out,(m if start else W-m-w) if wide else m,top+(tall-h)/2 if wide else top if start else H-foot-h,w)
    elif style=="words":
        out,h=pieces(d,every,inner*(.86 if wide else 1),tall*.94,u,g); r=.56*min(W,H); over(c,drawn([([pill(2*r,2*r,r)],tint(d))],2*r,2*r),W-r*.95,H-r*.95); pile(c,out,m,top+(tall-h)*(.5 if wide else .42),inner)
    elif style in ("split","frame"):
        gap=m if style=="frame" else 0; start=d["side"]!="end"
        if wide:
            w=.42*W; out,h=pieces(d,every,w,tall,u,g); pw,ph=W-w-2*m-gap,H-2*gap; over(c,clear(cover(pic,pw,ph,at,box,zoom)),W-gap-pw if start else gap,gap); pile(c,out,m if start else W-m-w,(H-h)/2,w)
        elif style=="split":
            out,h=pieces(d,every,inner,tall*.56,u,g); start=d["side"]=="start"; ph=H-h-m-(top if start else foot); over(c,clear(cover(pic,W,ph,at,box,zoom)),0,H-ph if start else 0); pile(c,out,m,top if start else ph+m,inner)
        else:
            a,ah=pieces(d,("head",),inner,tall*.28,u,g); b,bh=pieces(d,every[1:],inner,tall*.24,u,g); y0=round(top+(ah+.6*m if a else 0)); y1=round(H-foot-(bh+.6*m if b else 0)); pile(c,a,m,top,inner); over(c,clear(cover(pic,inner,y1-y0,at,box,zoom)),m,y0); pile(c,b,m,H-foot-bh,inner)
    else:
        n=cut.shape; s=cut[round(box[1]*n[0]):round(box[3]*n[0]),round(box[0]*n[1]):round(box[2]*n[1])]; sh,sw=s.shape[:2]; low="bottom" in ends
        if wide:
            left="left" in ends and "right" not in ends or d["side"]=="end"; w=.43*W; out,h=pieces(d,every,w,tall,u,g); x0,x1=(m,W-w-1.6*m) if left else (w+1.6*m,W-m); y0,y1=m,H if low else H-m
            if "right" in ends and not left: x1=W
            if "left" in ends and left: x0=0
            a=None
        else:
            a,ah=pieces(d,every if low else ("head",),inner,tall*(.5 if low else .3),u,g,True); b,bh=([],0) if low else pieces(d,every[1:],inner,tall*.27,u,g,True); y0=top+(ah+.35*m if a else 0); y1=H if low else H-foot-(bh+.6*m if b else 0); x0,x1=(0 if "left" in ends else m),(W if "right" in ends else W-m)
        k=min((x1-x0)/sw,(y1-y0)/sh)*max(.4,zoom); pw,ph=max(1,round(sw*k)),max(1,round(sh*k)); to=at or (.5,.5)
        x=x1-pw if "right" in ends and x1==W else x0 if "left" in ends and x0==0 else (x0+x1-pw)/2+(to[0]-.5)*W; y=y1-ph if low else (y0+y1-ph)/2+(to[1]-.5)*H
        r=.5*min(max(pw,ph)*1.02,1.25*min(x1-x0,y1-y0)); over(c,drawn([([pill(2*r,2*r,r)],tint(d))],2*r,2*r),x+pw/2-r,y+ph/2-r)
        if a: pile(c,a,m,top,inner,True)
        p=cv2.resize(s,(pw,ph),interpolation=cv2.INTER_AREA if k<1 else cv2.INTER_CUBIC); e=round(.03*u); dark=cv2.GaussianBlur(cv2.copyMakeBorder(p[...,3],e*2,e*2,e*2,e*2,cv2.BORDER_CONSTANT),(0,0),e*.6)
        over(c,np.dstack([np.zeros((*dark.shape,3),np.uint8),np.uint8(dark*.32)]),x-2*e,y-2*e+e*.7); over(c,p,x,y)
        if wide: pile(c,out,W-m-w if left else m,(H-h)/2,w)
        else: pile(c,b,m,H-foot-bh,inner,True)
    return c
def clear(p): return np.dstack([p,np.full(p.shape[:2],255,np.uint8)])
def tint(d):
    """The accent, as strong as a large shape under the words may be."""
    return next((c for t in (.9,.7,.5,.35,.2,.1) if contrast(c:=mixed(d["ground"],d["accent"],t),d["ink"])>=4),d["ground"])

# ---------------- the design ----------------
def bound(d):
    """Bring what a page sent within bounds; ValueError for a choice that does not exist."""
    d={**DEFAULTS,**{k:v for k,v in d.items() if k in DEFAULTS}}
    if d["style"] not in STYLES or d["font"] not in LETTERING or d["side"] not in SIDES: raise ValueError("unknown choice")
    if not all(re.fullmatch("#[0-9a-fA-F]{6}",str(d[k])) for k in COLOURS): raise ValueError("a colour is #rrggbb")
    for k,n in TEXTS.items(): d[k]="\n".join(" ".join(l.split()) for l in str(d[k])[:n].strip().splitlines()); d[k].strip() and [logo.letters(l,f) for l in d[k].splitlines() for f in {d["font"] if k=="head" or d["font"] in QUIET else "Modern"}]  # what a lettering lacks shows now
    d["zoom"]=max(.4,min(3,float(d["zoom"]))); d["upper"],d["logo"]=bool(d["upper"]),bool(d["logo"]); d["at"]=d["at"] and [max(0,min(1,float(v))) for v in d["at"]][:2]
    if d["at"] and len(d["at"])<2: raise ValueError("a place is two numbers")
    keys=[isinstance(p,dict) and str(p.get("p")) for p in d["pages"]]
    if len(keys)>=PAGES: raise ValueError(f"A post has at most {PAGES} pictures.")
    if len({*keys})<len(keys) or not all(k and re.fullmatch("[0-9a-f]{6}",k) for k in keys): raise ValueError("unknown choice")
    d["pages"]=[{"p":k,**{n:v for n,v in bound({**DEFAULTS,"style":"words",**{n:p[n] for n in LEAF if n in p},"font":d["font"]}).items() if n in LEAF}} for k,p in zip(keys,d["pages"])]
    return d
def page(d, n):
    """The design of one picture of a post, 0: the first."""
    return {**d,**d["pages"][n-1]} if n else d

def jpg(img): return cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,95])[1].tobytes()
def pdf(size, pics):
    """Pictures of one size, as `jpg` gives them, each as a page: what a print shop takes, and what LinkedIn swipes through."""
    W,H=SIZES[size][1:3]; w,h=PAPER[size]; show=f"q {w} 0 0 {h} 0 0 cm /I Do Q".encode(); stream=lambda head,b: b"<<"+head.encode()+b"/Length %d>>stream\n"%len(b)+b+b"\nendstream"
    parts=[b"<</Type/Catalog/Pages 2 0 R>>",f"<</Type/Pages/Kids[{' '.join(f'{3+3*i} 0 R' for i in range(len(pics)))}]/Count {len(pics)}>>".encode()]
    for i,p in enumerate(pics): n=3+3*i; parts+=[f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {w} {h}]/Contents {n+1} 0 R/Resources<</XObject<</I {n+2} 0 R>>>>>>".encode(),stream("",show),
        stream(f"/Type/XObject/Subtype/Image/Width {W}/Height {H}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode",p)]
    out=b"%PDF-1.4\n"; at=[]
    for i,o in enumerate(parts,1): at.append(len(out)); out+=b"%d 0 obj\n"%i+o+b"\nendobj\n"
    n=len(parts)+1; return out+b"xref\n0 %d\n0000000000 65535 f \n"%n+b"".join(b"%010d 00000 n \n"%a for a in at)+b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF"%(n,len(out))
def kit(pages):
    """files(pages) as the bytes of a zip."""
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_STORED) as z:
        for name,data in files(pages): z.writestr(name,data)
    return out.getvalue()
def files(pages):
    """Every size, one after the other: (name, bytes). pages: (design, pic, cut) of each picture; when there are several, the sizes to swipe through have a folder with all of them."""
    many=len(pages)>1; papers={k:[] for k in PAPER if many or k=="print"}
    def one(job): k,n=job; img=draw(pages[n][0],k,*pages[n][1:]); return logo.coded(img) if not n or k in SWIPED else None,jpg(img) if k in papers else None
    jobs=[(k,n) for k in SIZES for n in range(len(pages)) if not n or k in SWIPED or k in papers]
    with ThreadPoolExecutor(3) as pool:
        for (k,n),(png,leaf) in zip(jobs,pool.map(one,jobs)):
            if png: yield f"{SIZES[k][0]} {SIZES[k][1]}x{SIZES[k][2]}{f'/{n+1:02}' if many and k in SWIPED else ''}.png",png
            if leaf: papers[k].append(leaf)
    for k,pics in papers.items(): yield f"{SIZES[k][0]}.pdf",pdf(k,pics)
