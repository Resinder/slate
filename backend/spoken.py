"""Slate Studio — spoken: a text as it is said aloud. Names are said as the user wrote down, for every film, voice and dub, in DATA/names.json;
Turkish numbers become words, because the speech models read other languages' numbers better."""
import json, os, re, threading
import config

# ---------------- names ----------------
MOST = 200
lock = threading.RLock(); _read = {}  # the list, and which file from when it is

def names():
    """[{write: the name as it stands in a text, say: as it sounds, lang: a key of LANG_NAMES, or "" for every language}]"""
    f=config.DATA/"names.json"
    with lock:
        try: s=f.stat(); at=(str(f),s.st_mtime_ns,s.st_size)
        except OSError: return []
        if _read.get("at")!=at:
            try: _read.update(names=json.loads(f.read_text(encoding="utf-8")),at=at)
            except ValueError: raise ValueError(f"Slate Studio cannot read how names are said. Repair or delete {f}.")
        return _read["names"]

def keep(items):
    """The whole list anew. A row with nothing in it is left out."""
    new=[]
    for n in items:
        write,say=(" ".join(str(n.get(k) or "").split())[:most] for k,most in (("write",60),("say",120))); lang=n.get("lang") or ""
        if not (write or say): continue
        if not write: raise ValueError(f"Which name is said like “{say}”?")
        if not say: raise ValueError(f"Write how “{write}” sounds.")
        if lang and lang not in config.LANG_NAMES: raise ValueError("unknown language")
        if any((x["write"],x["lang"])==(write,lang) for x in new): raise ValueError(f"“{write}” is in the list twice.")
        new.append({"write":write,"say":say,"lang":lang})
    if len(new)>MOST: raise ValueError(f"The list holds {MOST} names.")
    with lock:
        _read.clear(); names()  # a list that cannot be read is never written over; two changes within one tick of the clock have the same time
        config.DATA.mkdir(parents=True,exist_ok=True); tmp=config.DATA/"names.tmp"; tmp.write_text(json.dumps(new,ensure_ascii=False),encoding="utf-8"); os.replace(tmp,config.DATA/"names.json"); _read.clear()

LETTER = r"[^\W\u3040-\u9fff]"  # Chinese and Japanese write no spaces between words
def as_said(text, lang=""):
    """The text with the names as they sound. lang: its language; "" is unknown, and then every row counts. A name in small letters
    is found however it is written, one with a capital only so or all in capitals: Ada is a name, ada an island."""
    try: own=sorted((n for n in names() if not (lang and n["lang"]) or n["lang"]==lang),key=lambda n:(-len(n["write"]),bool(n["lang"])!=bool(lang)))
    except ValueError as e: print("names:",e); return text
    if not own: return text
    def ways(w): return "|".join(re.escape(x).replace("\\ ",r"\s+") for x in dict.fromkeys((w,w.upper(),w.replace("i","İ").upper())))
    each="|".join(f"((?i:{ways(w)}))" if w==w.lower() else f"({ways(w)})" for w in (n["write"] for n in own))
    return re.sub(rf"(?<!{LETTER})(?:{each})(?!{LETTER})",lambda m: own[m.lastindex-1]["say"],text)  # one pass: what was put in is not looked at again

# ---------------- Turkish numbers ----------------

ONES = "sıfır bir iki üç dört beş altı yedi sekiz dokuz".split()
TENS = "on yirmi otuz kırk elli altmış yetmiş seksen doksan".split()
ORDINAL = dict(zip([*ONES,*TENS,"yüz","bin","milyon","milyar"],"sıfırıncı birinci ikinci üçüncü dördüncü beşinci altıncı yedinci sekizinci dokuzuncu onuncu yirminci otuzuncu kırkıncı ellinci altmışıncı yetmişinci sekseninci doksanıncı yüzüncü bininci milyonuncu milyarıncı".split()))
MONTHS = "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split()
SIGNS = {"TL":"lira","₺":"lira","$":"dolar","€":"avro","£":"sterlin"}
NUMBER = r"\d{1,3}(?:\.\d{3})+(?!\d)|\d+"

def digits(s): return " ".join(ONES[int(c)] for c in s)
def whole(n):
    """1923 -> bin dokuz yüz yirmi üç; below 10^12."""
    out=[]
    for size,name in ((10**9,"milyar"),(10**6,"milyon"),(1000,"bin"),(1,"")):
        k,n=divmod(n,size); h,t,o=k//100,k//10%10,k%10
        if k==1 and name=="bin": out.append(name)
        elif k: out+=[ONES[h] if h>1 else "","yüz" if h else "",TENS[t-1] if t else "",ONES[o] if o else "",name]
    return " ".join(x for x in out if x) or ONES[0]
def number(s):
    s=s.replace(".",""); return digits(s) if len(s)>12 or len(s)>1 and s[0]=="0" else whole(int(s))  # a telephone number is read digit by digit

def turkish(text):
    """The text with its numbers written as words: %15 -> yüzde on beş, 19. yüzyıl -> on dokuzuncu yüzyıl, 15:30 -> on beş otuz."""
    if not re.search(r"\d",text): return text
    text=re.sub(r"\b(\d{1,2})[./](0?[1-9]|1[0-2])[./](\d{4})\b",lambda m: f"{int(m[1])} {MONTHS[int(m[2])-1]} {m[3]}",text)
    signs="|".join(map(re.escape,SIGNS))
    text=re.sub(rf"([₺$€£])\s?((?:{NUMBER})(?:,\d+)?)",r"\2 \1",text)
    text=re.sub(rf"%\s?((?:{NUMBER})(?:,\d+)?)|((?:{NUMBER})(?:,\d+)?)\s?%",lambda m: "yüzde "+(m[1] or m[2]),text)
    text=re.sub(rf"(?<=\d)\s?({signs})(?!\w)",lambda m: " "+SIGNS[m[1]],text)
    text=re.sub(r"\b(\d{1,2}):(\d\d)\b",lambda m: whole(int(m[1]))+("" if m[2]=="00" else " "+number(m[2])),text)
    def ordinal(m): *a,b=number(m[1] or m[2]).split(); return " ".join([*a,ORDINAL[b]])
    text=re.sub(r"\b(\d{1,4})\.(?=\s[a-zçğıöşü])|^\s*(\d{1,4})\.(?=\s)",ordinal,text)  # before a capital it may be the end of the sentence
    text=re.sub(r"(?<=\d)\s?[-–]\s?(?=\d)"," ",text); text=re.sub(r"(?<![\w.,])-(?=\d)","eksi ",text)
    def plain(m): return number(m[1])+(f" virgül {number(m[2])}" if m[2] else f" nokta {number(m[3])}" if m[3] else "")
    text=re.sub(rf"({NUMBER})(?:,(\d+)|\.(\d+))?",lambda m: f" {plain(m)} ",text)
    return re.sub(r"\s+([.,;:!?…)'’])",r"\1"," ".join(text.split())).replace("( ","(")
