"""Slate Studio — the language of the pages. The English text is the key; frontend/lang/<language>.json holds the translation, and what is not in it stays English.
The server chooses the language when it sends the page and puts the words into it, so that no English flashes up first. The scripts ask with tr("…") (frontend/lang.js)."""
import json, re
from config import FRONTEND

COOKIE="slate_lang"  # what was chosen on the Setup page, for this browser only
def languages(): return ["en",*sorted(f.stem for f in (FRONTEND/"lang").glob("*.json"))]
def chosen(request):
    """The language of the one who asks: chosen, or else the first one of the browser that Slate Studio speaks."""
    have=languages(); own=request.cookies.get(COOKIE,"")
    # browsers send the languages in their order, so the weights say nothing new
    asked=[x.split(";")[0].split("-")[0].strip().lower() for x in request.headers.get("accept-language","").split(",")]
    return next((x for x in (own,*asked) if x in have),"en")
def of(lang): return {} if lang=="en" else json.loads((FRONTEND/"lang"/f"{lang}.json").read_text(encoding="utf-8"))
def page(file, request):
    """A page in that language. Its own texts stand in it as {{English}}."""
    lang=chosen(request); words=of(lang)
    html=re.sub(r"\{\{(.+?)\}\}",lambda m:words.get(m[1],m[1]),file.read_text(encoding="utf-8")).replace('<html lang="en">',f'<html lang="{lang}">',1)
    told=json.dumps({"lang":lang,"own":lang==request.cookies.get(COOKIE),"all":languages(),"words":words},ensure_ascii=False).replace("<","\\u003c")
    return html.replace("<!--words-->",f"<script>const SPEAKS={told};</script>",1)
