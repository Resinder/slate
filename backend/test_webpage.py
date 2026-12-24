"""Self-check for reading the page of a product and of a company, against a small site on this computer. Run: python test_webpage.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base64, ipaddress, json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import config, cv2, numpy as np
import webpage as W

def drawn(w=400, h=300, kind=".jpg", clear=False):
    img=np.full((h,w,4 if clear else 3),(40,60,200,0) if clear else (40,60,200),np.uint8); return cv2.imencode(kind,img)[1].tobytes()
SITE={}; ASKED=[]
class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        ASKED.append(self.path); code,kind,body,more=SITE.get(self.path,(404,"text/html",b"",{}))
        self.send_response(code); self.send_header("Content-Type",kind); [self.send_header(k,v) for k,v in more.items()]; self.end_headers()
        try: self.wfile.write(body)
        except OSError: pass  # we hung up, because it was too large
    def log_message(self, *a): pass
def page(path, body, kind="text/html; charset=utf-8", code=200, **more): SITE[path]=(code,kind,body if isinstance(body,bytes) else body.encode(),more)
def refused(url, words):
    try: got=W.read(url)
    except ValueError as e: assert words in str(e) and type(e) is ValueError,repr(e)
    else: raise AssertionError(got)
data=lambda x: f'<script type="application/ld+json">{x if isinstance(x,str) else json.dumps(x)}</script>'

def test_short():
    for long,name in (('LACK Side table - white 21 5/8" | IKEA',"LACK Side table"),("Cup, blue","Cup"),("T-shirt","T-shirt"),("A | B","A | B"),("",""),("x"*90,"x"*60)): assert W.short(long)==name,(W.short(long),name)

def test_doors():
    for a in ("127.0.0.1","10.0.0.4","192.168.1.1","172.16.0.1","169.254.169.254","100.64.0.1","0.0.0.0","224.0.0.1","::1","fe80::1","fd00::1","::ffff:127.0.0.1","::ffff:10.0.0.1"): assert not W.public(ipaddress.ip_address(a)),a
    for a in ("1.1.1.1","2606:4700::1111","::ffff:8.8.8.8"): assert W.public(ipaddress.ip_address(a)),a
    for url in (HOME+"/cup",f"localhost:{PORT}/cup","http://[::1]/","https://127.0.0.1/"): refused(url,"not in your own network")
    for url in ("file:///C:/x","ftp://example.com/x","http://","javascript://x"): refused(url,"whole address")
    assert not ASKED

def test_page():
    real=W.public; W.public=lambda ip: True
    try:
        product={"@context":"https://schema.org","@graph":[{"@type":"WebSite","name":"Shop"},{"@type":["Product","Thing"],"name":"Eco &amp; Brew","description":"<p>Keeps coffee hot.</p><p>Six hours.</p>","brand":{"@type":"Brand","name":"Eco"},
            "image":["/a.jpg",{"@type":"ImageObject","url":"b.png"},"/a.jpg","/small.jpg","/no.jpg","/not.jpg","/film.svg"],"offers":{"@type":"AggregateOffer","offers":[{"price":24.9,"priceCurrency":"EUR"}]}}]}
        page("/cup",data("{broken")+data(product)+'<title>Shop</title><meta property="og:title" content="Other">'); page("/a.jpg",drawn(3000,2000),"image/jpeg"); page("/b.png",drawn(kind=".png",clear=True),"image/png")
        page("/small.jpg",drawn(100,100),"image/jpeg"); page("/not.jpg","<html>","image/jpeg"); page("/film.svg","<svg/>","image/svg+xml")
        r=W.read(HOME+"/cup"); assert (r["name"],r["brand"],r["about"],r["price"],r["url"])==("Eco & Brew","Eco","Keeps coffee hot.\nSix hours.","24.9 EUR",HOME+"/cup"),r
        a,b=[cv2.imdecode(np.frombuffer(base64.b64decode(p.split(",")[1]),np.uint8),1) for p in r["pictures"]]; assert a.shape==(1067,1600,3) and b.shape==(300,400,3) and b.min()>250,(a.shape,b.min())  # smaller; clear is white

        # without schema.org: what it shows when it is shared, else its title and its pictures; the letters of other countries
        page("/og",'<meta property="og:title" content="Çaydanlık"><meta name="description" content="Bakır &#231;aydanlık"><meta property="og:image" content="/b.png"><meta property="og:price:amount" content="12">'.encode("cp1254"),"text/html; charset=windows-1254")
        r=W.read(HOME+"/og#top"); assert (r["name"],r["about"],r["price"],len(r["pictures"]))==("Çaydanlık","Bakır çaydanlık","12",1),r
        page("/plain",'<meta charset="iso-8859-9"><title> Şişe </title><img src="b.png"><img src="data:image/gif;base64,x">'.encode("iso-8859-9"),"text/html"); r=W.read(HOME+"/plain"); assert (r["name"],r["about"],r["price"],len(r["pictures"]))==("Şişe","","",1),r
        page("/%C5%9Fi%C5%9Fe?a=b%20c","<title>x</title>","text/html; charset=nonsense"); assert W.read(HOME+"/şişe?a=b c")["name"]=="x"
        for odd in ("[[1,null]]",'{"@type":"Product","name":{"@value":3},"image":{"url":{"x":1}},"offers":"x","brand":[null]}',"["*5000): page("/odd",data(odd)+"<title>odd</title>"); assert W.read(HOME+"/odd")["name"]=="odd",odd

        # what cannot be read says why
        page("/empty","<html></html>"); page("/pdf","x","application/pdf"); page("/shut","",code=403); page("/large",b"x"*(W.PAGE_MAX+1))
        for path,words in (("/empty","finds nothing"),("/pdf","a file"),("/gone","no page"),("/shut","answered 403"),("/large","too large")): refused(HOME+path,words)
        page("/loop","",code=302,Location="/loop"); refused(HOME+"/loop","302"); page("/away","",code=302,Location="file:///C:/x"); refused(HOME+"/away","302"); refused("http://127.0.0.1:1/","did not answer")
        page("/move","",code=301,Location="/plain"); assert W.read(HOME+"/move")["url"]==HOME+"/plain"

        # a page of the internet may not lead to this computer: neither by sending us there nor by its pictures
        W.public=lambda ip: str(ip)=="127.0.0.1" or real(ip); page("/trap","",code=302,Location=f"http://127.0.0.2:{PORT}/a.jpg"); refused(HOME+"/trap","own network")
        ASKED.clear(); page("/pictures",f'<title>t</title><img src="http://127.0.0.2:{PORT}/a.jpg"><img src="b.png">'); assert len(W.read(HOME+"/pictures")["pictures"])==1 and ASKED==["/pictures","/b.png"],ASKED
        was=W.PAGE_SEC; W.PAGE_SEC=-1; refused(HOME+"/plain","did not answer"); W.PAGE_SEC=was
    finally: W.public=real

def test_owner():
    real=W.public; W.public=lambda ip: True; svg='<svg viewBox="0 0 9 9"><title>A & B</title><path d="M0 0h9v9z"/></svg>'; read=lambda path: W.owner(HOME+path)
    try:
        page("/img/logo.png",drawn(2000,500,".png",clear=True),"image/png"); page("/tiny.png",drawn(20,20,".png"),"image/png"); page("/icon.svg",'<?xml version="1.0"?>\n'+svg.replace("9z","8z"),"image/svg+xml"); page("/team.jpg",drawn(),"image/jpeg")
        page("/shop",f'''<title>Good shoes | Acme</title><meta property="og:site_name" content="Acme &amp; Co"><meta name="theme-color" content="#0A5"><meta name="description" content="Shoes  for long walks"><link rel="icon" href="/icon.svg"><link rel="apple-touch-icon" href="/tiny.png">
            <a href="/men"><svg viewBox="0 0 1 1"><path d="menu"/></svg></a><img src="/team.jpg" alt="Our whole team in front of the new building, with the logo"><a href="/"><span>{svg}</span></a>
            <div class="site-logo"><img src="data:image/gif;base64,x" data-src="img/logo.png"></div>'''+data({"@type":"Organization","name":"Acme Ltd","slogan":"Walk on","logo":{"@type":"ImageObject","url":"/img/logo.png"}}))
        r=read("/shop"); assert (r["name"],r["line"],r["about"],r["hue"],len(r["logos"]))==("Acme & Co","Walk on","Shoes for long walks","#00aa55",3),r
        a,b,c=r["logos"]; assert a.startswith("<svg") and "A &amp; B" in a and a.endswith("</svg>") and "menu" not in a and c.startswith("<svg") and "8z" in c,(a,c)  # what leads home first, the icon last
        b=cv2.imdecode(np.frombuffer(base64.b64decode(b.split(",")[1]),np.uint8),-1); assert b.shape==(250,1000,4) and not b[...,3].any(),b.shape  # smaller, and what is clear stays clear

        # a page that says little: the name from its address; and nothing of it breaks the reading
        page("/bare","<title>127.0.0.1</title><svg class=logo><path>"); r=read("/bare"); assert r["line"]=="127.0.0.1" and r["about"]=="" and r["name"] and r["logos"]==[] and r["hue"]=="",r
        page("/odd",'<meta name="theme-color" content="red"><title>Odd</title><a href="http://["><img src="x"></a><img class="logo" src="http://["><img class="logo" src="/gone.png">'+data({"logo":[{"url":3},None],"name":["x"]})); assert read("/odd")["logos"]==[]
        page("/shut2","",code=403)
        try: read("/shut2")
        except ValueError as e: assert "add its logo" in str(e),e
        else: raise AssertionError
        W.public=lambda ip: str(ip)=="127.0.0.1" or real(ip); ASKED.clear(); page("/trap2",f'<title>t</title><img class="logo" src="http://127.0.0.2:{PORT}/img/logo.png">'); assert read("/trap2")["logos"]==[] and ASKED==["/trap2"],ASKED
    finally: W.public=real
    assert W.sign(b"<svg>"+b" "*W.SVG_MAX) is None and W.sign(b"GIF89a") is None and W.sign(b"\x89PNG broken") is None

def test_pictures():
    big=np.zeros((17000,17000),np.uint8); raw=cv2.imencode(".png",big)[1].tobytes(); assert len(raw)<2<<20 and W.picture(raw) is None  # 289 million pixels in a small file
    assert W.picture(cv2.imencode(".png",np.full((300,300,3),900,np.uint16))[1].tobytes()) and W.picture(b"\x89PNG broken") is None and W.picture(drawn(300,300,".webp")) and W.picture(cv2.imencode(".png",np.zeros((300,300),np.uint8))[1].tobytes())

if __name__ == "__main__":
    s=ThreadingHTTPServer(("127.0.0.1",0),Site); PORT=s.server_port; HOME=f"http://127.0.0.1:{PORT}"; threading.Thread(target=s.serve_forever,daemon=True).start()
    for t in (test_short,test_doors,test_page,test_owner,test_pictures): t(); print("ok:",t.__name__,flush=True)
