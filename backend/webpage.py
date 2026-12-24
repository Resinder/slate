"""Slate Studio — what a page on the internet says: about a product, for the brief of an ad (its name, its words and its pictures), and about
whose page it is, for a brand (the name, the line, the colour and what could be the logo).
The address is the user's, but the page is a stranger's. So nothing here connects to this computer or its network, also not when the
page or its pictures send us there, and everything has a limit in size and time."""
import base64, html, http.client, ipaddress, json, re, socket, ssl, time, unicodedata, urllib.error, urllib.request
from collections import deque
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit
import cv2, numpy as np
import models as M

PAGE_MAX, PICTURE_MAX = 4<<20, 15<<20  # bytes
PAGE_SEC, PICTURES_SEC = 25, 30
PICTURES, SMALLEST, LARGEST = 6, 240, 1600  # how many, and their sides in pixels
SIGNS, SIGN_MIN, SIGN_MAX, SVG_MAX = 6, 48, 1000, 500_000  # the same for logos; an SVG has bytes instead

def public(ip):
    """Is this address on the internet, and not this computer or something in its network?"""
    ip=getattr(ip,"ipv4_mapped",None) or ip; return ip.is_global and not ip.is_multicast
def dial(host, port, timeout):
    """Connect to an address that was checked, so that a name cannot lead somewhere else a moment later."""
    found=[a[4][0] for a in socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)]
    if not found or not all(public(ipaddress.ip_address(a.split("%")[0])) for a in found): raise ValueError("Slate Studio reads only pages on the internet, not in your own network.")
    for n,a in enumerate(found,1):
        try: return socket.create_connection((a,port),timeout)
        except OSError:
            if n==len(found): raise
TLS=ssl.create_default_context()
class Plain(http.client.HTTPConnection):
    def connect(self): self.sock=dial(self.host,self.port,self.timeout)
class Safe(http.client.HTTPConnection):
    default_port=443
    def connect(self): self.sock=TLS.wrap_socket(dial(self.host,self.port,self.timeout),server_hostname=self.host)
class Doors(urllib.request.AbstractHTTPHandler):
    http_request=https_request=urllib.request.AbstractHTTPHandler.do_request_
    def http_open(self, r): return self.do_open(Plain,r)
    def https_open(self, r): return self.do_open(Safe,r)
web=urllib.request.OpenerDirector()  # put together by hand: build_opener would also open files and ftp, and ask a proxy
for h in (Doors,urllib.request.HTTPRedirectHandler,urllib.request.HTTPDefaultErrorHandler,urllib.request.HTTPErrorProcessor,urllib.request.UnknownHandler): web.add_handler(h())

def fetch(url, most, until, accept):
    """(the bytes, the headers, the address after redirects). Reads until the time `until`, and nothing larger than `most`."""
    u=urlsplit(url)
    if u.scheme not in ("http","https") or not u.hostname: raise ValueError("Give the whole address of the page. It starts with https://")
    # shortcut: a site that sends its headers byte by byte can hold us longer than `until`; use a socket with a deadline when one does
    url=u._replace(netloc=u.netloc.encode("idna").decode(),path=quote(u.path,safe="/%:@!$&'()*+,;=~"),query=quote(u.query,safe="/%:@!$&'()*+,;=~?[]"),fragment="").geturl()  # as a browser does with ş or a space
    with web.open(urllib.request.Request(url,headers={"User-Agent":"slate-studio","Accept":accept}),timeout=max(1,min(12,until-time.monotonic()))) as r:
        got=bytearray()
        while part:=r.read1(1<<16):
            got+=part
            if len(got)>most: raise ValueError("This page is too large.")
            if time.monotonic()>until: raise TimeoutError("too slow")
        return bytes(got),r.headers,r.url

class Page(HTMLParser):
    def __init__(self): super().__init__(); self.meta={}; self.data=[]; self.images=[]; self.title=""; self.inside=""
    def handle_starttag(self, tag, attrs):
        a={k:v or "" for k,v in attrs}
        if tag=="meta" and (k:=(a.get("property") or a.get("name") or a.get("itemprop") or "").lower()) and a.get("content"): self.meta.setdefault(k,[]).append(a["content"])
        elif tag=="script" and a.get("type","").lower().startswith("application/ld+json"): self.inside="data"; self.data.append("")
        elif tag=="title" and not self.title: self.inside="title"
        elif tag=="img" and a.get("src"): self.images.append(a["src"])
    def handle_endtag(self, tag):
        if tag in ("script","title"): self.inside=""
    def handle_data(self, text):
        if self.inside=="data": self.data[-1]+=text
        elif self.inside=="title": self.title+=text

def every(x):
    """All the objects in some JSON, the outer ones first."""
    left=deque([x])
    while left:
        x=left.popleft()
        if isinstance(x,dict): yield x
        left+=x.values() if isinstance(x,dict) else x if isinstance(x,list) else []
def texts(x, key="name"):
    """Schema.org gives a value as a text, as an object with the text under key, or as a list of both."""
    out=[]
    for v in x if isinstance(x,list) else [x]:
        if isinstance(v,dict): v=v.get(key)
        out+=[str(t) for t in (v if isinstance(v,list) else [v]) if isinstance(t,(str,int,float)) and str(t).strip()]
    return out
first=lambda *lists: next((M.plain(x[0][:20000],1200) for x in lists if x and x[0].strip()),"")
def short(name):
    """“LACK Side table - white 55x55 cm | IKEA” is a “LACK Side table”: the writer has to use the name in its sentences."""
    head=re.split(r"\s+[|–—-]\s+|,\s",name)[0].strip(); return (head if len(head)>2 else name)[:60].strip()
is_product=lambda d: any(re.search(r"(^|/)Product(Group)?$",t) for t in texts(d.get("@type")))

def objects(p):
    """What the page says in the words of schema.org."""
    for d in p.data:
        try: yield from every(json.loads(d,strict=False))
        except (ValueError,RecursionError): pass  # many pages have one that is broken

def told(text, url):
    """What the page says of itself: schema.org first, because shops keep it right for search engines, then what it shows when it is shared."""
    p=Page(); p.feed(text); p.close(); things=[x for x in objects(p) if is_product(x)]; meta=lambda *names: next((p.meta[n] for n in names if n in p.meta),[])
    x=things[0] if things else {}; offer=next((o for o in every(x.get("offers")) if o.get("price") or o.get("lowPrice")),{})
    price=first(texts(offer.get("price")),texts(offer.get("lowPrice")),meta("product:price:amount","og:price:amount"))
    money=first(texts(offer.get("priceCurrency")),meta("product:price:currency","og:price:currency"))
    pictures=(texts(x.get("image"),"url") or texts(x.get("image"),"contentUrl"))+meta("og:image:secure_url","og:image")+meta("twitter:image")
    return {"name":short(first(texts(x.get("name")),meta("og:title","twitter:title"),[p.title])),"brand":first(texts(x.get("brand")),meta("product:brand"))[:60],
            "about":first(texts(x.get("description")),meta("og:description","description","twitter:description")),"price":f"{price} {money}".strip()[:40] if price else "",
            "pictures":[u for u in dict.fromkeys(urljoin(url,s.strip()) for s in pictures or p.images) if u.startswith(("http://","https://"))][:12]}

def picture(raw):
    """A picture of the page as JPG, on white where it is clear, or None when it is no picture or a small one."""
    if not raw.startswith((b"\xff\xd8\xff",b"\x89PNG",b"RIFF")): return None
    try:
        raw=np.frombuffer(raw,np.uint8); img=cv2.imdecode(raw,cv2.IMREAD_UNCHANGED)
        if img is None or min(img.shape[:2])<SMALLEST: return None
        if img.ndim==3 and img.shape[2]==4 and img.dtype==np.uint8: a=img[...,3:]/255; img=(img[...,:3]*a+255*(1-a)).round().astype(np.uint8)
        else: img=cv2.imdecode(raw,cv2.IMREAD_COLOR)  # turned upright, 8 bit
        if (k:=LARGEST/max(img.shape[:2]))<1: img=cv2.resize(img,None,fx=k,fy=k,interpolation=cv2.INTER_AREA)
        return cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,92])[1].tobytes()
    except cv2.error as e: print("page picture:",e)

def opened(url, instead):
    """(the text of a page, its address after redirects). ValueError: why it cannot be read and what to do instead, in words for the user."""
    url=url.strip(); url=url if "://" in url else "https://"+url
    try: raw,head,at=fetch(url,PAGE_MAX,time.monotonic()+PAGE_SEC,"text/html,application/xhtml+xml")
    except urllib.error.HTTPError as e:
        e.close(); raise ValueError("There is no page at this address." if e.code in (404,410) else f"This site does not let other programs read its pages (it answered {e.code}). {instead}")
    except (OSError,http.client.HTTPException,UnicodeError) as e: print("page:",repr(e)); raise ValueError("This page did not answer. Check the address and your internet connection.")
    if head.get_content_type() not in ("text/html","application/xhtml+xml"): raise ValueError("This is a file and not a web page. Give the address of a page.")
    code=head.get_content_charset() or (m[1].decode() if (m:=re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""",raw[:4096],re.I)) else "utf-8")
    try: return raw.decode(code,"replace"),at
    except LookupError: return raw.decode("utf-8","replace"),at

def read(url):
    """{url, name, brand, about, price, pictures: [data addresses]} of a product's page. ValueError: see opened."""
    text,at=opened(url,"Write a few words about the product yourself, and add it to your library with a photo."); out=told(text,at); until=time.monotonic()+PICTURES_SEC; got=[]
    for u in out["pictures"]:
        if len(got)==PICTURES or time.monotonic()>until: break
        try: pic=picture(fetch(u,PICTURE_MAX,until,"image/jpeg,image/png,image/webp")[0])
        except (OSError,ValueError,http.client.HTTPException) as e: print("page picture:",repr(e)); continue
        if pic and pic not in got: got.append(pic)
    if not (out["name"] or out["about"] or got): raise ValueError("Slate Studio finds nothing about a product on this page. Some shops build their pages in a way that only a browser can read.")
    return {**out,"url":at,"pictures":["data:image/jpeg;base64,"+base64.b64encode(p).decode() for p in got]}

# ---------------- whose page it is ----------------
class Front(Page):
    """A page with what could be the logo of its owner: what is called one, and what leads home."""
    def __init__(self, url): super().__init__(); self.url=url; self.icons=[]; self.signs=[]; self.near=0; self.svg=[]; self.deep=0  # near: how many more tags belong to a link home or to something called a logo
    def home(self, href):
        try: a,b=urlsplit(self.url),urlsplit(urljoin(self.url,href))
        except ValueError: return False  # “http://[”
        return not href.startswith("#") and a.hostname==b.hostname and b.path in ("","/",a.path)
    def handle_starttag(self, tag, attrs):
        if self.deep: self.svg.append(self.get_starttag_text()); self.deep+=tag=="svg"; return
        super().handle_starttag(tag,attrs); a={k:v or "" for k,v in attrs}; self.near-=self.near>0
        file=next((a[k] for k in ("data-src","data-lazy-src","src") if a.get(k) and not a[k].startswith("data:")),"") if tag=="img" else ""
        named=any("logo" in a.get(k,"").lower() for k in ("class","id","aria-label")) or "logo" in a.get("alt","")[:40].lower() or "logo" in file.rsplit("/",1)[-1].lower()  # a long alt tells what a photo shows
        if tag=="link" and "icon" in a.get("rel","").lower() and a.get("href"):
            size=re.match(r"\d+",a.get("sizes","")); self.icons.append((1000 if ".svg" in a["href"].lower() else int(size[0][:4]) if size else 180 if "apple" in a["rel"].lower() else 0,a["href"]))
        elif tag=="svg":
            if named or self.near: self.svg=[self.get_starttag_text()]; self.deep=1
        elif tag=="img":
            if file and (named or self.near): self.signs.append(file)
        elif tag=="a" and self.home(a.get("href","#")): self.near=6
        elif named: self.near=max(self.near,3)
    def handle_startendtag(self, tag, attrs):
        if self.deep and tag!="svg": self.svg.append(self.get_starttag_text())
        else: super().handle_startendtag(tag,attrs)
    def handle_endtag(self, tag):
        if not self.deep:
            if tag=="a": self.near=0
            return super().handle_endtag(tag)
        self.svg.append(f"</{tag}>"); self.deep-=tag=="svg"
        if not self.deep: self.signs.append("".join(self.svg))
    def handle_data(self, text): self.svg.append(html.escape(text,quote=False)) if self.deep else super().handle_data(text)

def sign(raw):
    """What could be a logo: an SVG as its text, which only a browser can draw, or a picture as a PNG in a data address. None when it is neither, or too small."""
    if (at:=raw[:1<<16].find(b"<svg"))>=0: return raw[at:].decode("utf-8","replace") if len(raw)<=SVG_MAX else None
    if not raw.startswith((b"\xff\xd8\xff",b"\x89PNG",b"RIFF")): return None
    try:
        img=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_UNCHANGED)
        if img is None or max(img.shape[:2])<SIGN_MIN or img.dtype!=np.uint8: return None
        if (k:=SIGN_MAX/max(img.shape[:2]))<1: img=cv2.resize(img,None,fx=k,fy=k,interpolation=cv2.INTER_AREA)
        return "data:image/png;base64,"+base64.b64encode(cv2.imencode(".png",img)[1]).decode()
    except cv2.error as e: print("page logo:",e)

plain=lambda s: re.sub(r"[^a-z0-9]","",unicodedata.normalize("NFKD",s.casefold().replace("ı","i")).encode("ascii","ignore").decode())
def owner(url):
    """{url, name, line, about, hue, logos: [an SVG as text, or a data address]}: whose page this is. ValueError: see opened."""
    text,at=opened(url,"Give the brand a name yourself and add its logo."); p=Front(at); p.feed(text); p.close()
    meta=lambda *names: next((p.meta[n] for n in names if n in p.meta),[]); us=[x for x in objects(p) if x.get("logo") or x.get("slogan")]; host=re.sub(r"^www\.","",urlsplit(at).hostname)
    parts=[t.strip() for t in re.split(r"\s+[|–—-]\s+|:\s|\s·\s",p.title) if t.strip()]; ours=[t for t in parts if len(plain(t))>1 and plain(t) in plain(host)]  # “Good shoes | Our Name” on ourname.com
    name=first(meta("og:site_name"),meta("application-name"),*(texts(x.get("name")) for x in us),ours,[short(p.title)],[host])
    if name.lower().removeprefix("www.")==host: name=max(host.split("."),key=len).capitalize()
    hue=re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})",first(meta("theme-color")).lower()); hue=hue and "#"+(hue[1] if len(hue[1])==6 else "".join(c*2 for c in hue[1]))
    told=[u for x in us for u in texts(x.get("logo"),"url") or texts(x.get("logo"),"contentUrl")]; icons=[u for _,u in sorted(p.icons,key=lambda i:-i[0])]
    logos=[]; until=time.monotonic()+PICTURES_SEC
    for s in dict.fromkeys([*p.signs[:1],*told[:2],*p.signs[1:4],*icons[:2]]):
        if len(logos)==SIGNS or time.monotonic()>until: break
        if s.startswith("<svg"): got=sign(s.encode())
        else:
            try: got=sign(fetch(urljoin(at,s.strip()),PICTURE_MAX,until,"image/svg+xml,image/png,image/webp,image/jpeg")[0])
            except (OSError,ValueError,http.client.HTTPException) as e: print("page logo:",repr(e)); continue
        if got and got not in logos: logos.append(got)
    return {"url":at,"name":name[:60],"line":first(*(texts(x.get("slogan")) for x in us))[:80] or host[:80],"about":first(meta("og:description","description","twitter:description"),*(texts(x.get("description")) for x in us))[:800],"hue":hue or "","logos":logos}
