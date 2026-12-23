"""Slate Studio — spoken: a Turkish text as it is said aloud. The speech models read other languages' numbers better than Turkish ones."""
import re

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
