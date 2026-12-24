"""Self-check of how a finished script is read, and that its words come through the writer unchanged. Needs no model. Run: python test_screenplay.py"""
import io, json, os, re, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner, screenplay as S

def said(text): return [[(l["speaker"],l["narration"]) for l in s["lines"]] for s in S.read(text)["scenes"]]
def seen(text): return [s["seen"] for s in S.read(text)["scenes"]]
def same(text, got): assert re.sub(r"\W+"," ",text).split()==re.sub(r"\W+"," "," ".join(t for s in got for _,t in s)).split(), got

FILM="""Title: The Last Lamp
Author: Somebody

FADE IN:

INT. LIGHTHOUSE - NIGHT

Rain on the window. ADA (70) lights a lamp.

ADA (CONT'D)
(whispering)
Nobody is out there.
(louder)
Or is somebody?

BO (V.O.)
I am.

EXT. BEACH - DAWN

The sea is calm.

CUT TO:

INT. KITCHEN - DAY

ADA
Tea?

BO
Please.
"""
def test_screenplay():
    r=S.read(FILM); a,b,c=r["scenes"]; assert r["title"]=="The Last Lamp"
    assert a["seen"]=="INT. LIGHTHOUSE - NIGHT. Rain on the window. ADA (70) lights a lamp." and a["cut"],a
    assert a["lines"]==[{"speaker":"Ada","off":False,"how":"whispering","narration":"Nobody is out there."},{"speaker":"Ada","off":False,"how":"louder","narration":"Or is somebody?"},{"speaker":"Bo","off":True,"how":"","narration":"I am."}],a["lines"]
    assert b["seen"]=="EXT. BEACH - DAWN. The sea is calm." and not b["lines"] and b["seconds"]==0 and [l["speaker"] for l in c["lines"]]==["Ada","Bo"],(b,c)

def test_names():
    assert said("Ada: Hello.\nBo (tired): Go away.\n\nShe leaves.\n\nNarrator: The end.")==[[("Ada","Hello."),("Bo","Go away.")],[("","The end.")]]
    assert seen("Ada: Hello.\nShe leaves.\nBo: Wait!")==["","She leaves."]
    assert said("ADA:\nI went there\nand came back.\n\nBO:\nGood.")==[[("Ada","I went there and came back."),("Bo","Good.")]]
    assert said("Ada: Come in. [laughing] Or stay there.\nBo: No.")[0][:2]==[("Ada","Come in."),("Ada","Or stay there.")]
    assert said("ALİ: Selam.\nAyşe: Merhaba.\nDış ses: Son.")[0]==[("Ali","Selam."),("Ayşe","Merhaba."),("","Son.")]
    assert said("小明：你好。\n旁白：他走了。")==[[("小明","你好。"),("","他走了。")]]

    # capitals become a name, in Turkish too, and in the spelling that the script itself has
    assert [S.called(n) for n in ("ALİ YILMAZ","IŞIK","JEAN-LUC","O'BRIEN","DR. ADA")]==["Ali Yılmaz","Işık","Jean-Luc","O'Brien","Dr. Ada"]
    assert (S.called("ILGAZ","Bir sabah Ilgaz geldi"),S.called("MCKAY","Then McKay left"),S.called("LIAM","only English"))==("Ilgaz","McKay","Liam")
    assert {w for s in said("IŞIK: Merhaba.\nAYŞE: Selam.\nIşık: Nasılsın?\nAyşe: İyiyim.") for w,_ in s}=={"Işık","Ayşe"}

def test_sentences():
    """A date or a time at the beginning of a sentence begins no shot and loses nothing."""
    for t in ("2. Dünya Savaşı 1945 yılında bitti.","Der Tag begann ruhig.\n3. Oktober 1990 war ein Feiertag.","We met at night.\n12:30 was too late for the train."): same(t,said(t))
    assert seen("0:00 A house\n0:05 A dog runs")==seen("1. A house\n2. A dog runs")==seen("[0:00] A house\n[0:05] A dog runs") and len(said("0:00 A house\n0:05 A dog runs"))==2

def test_numbered():
    t="Scene 1: A net\nNarrator: One.\n\nScene 2:\nNarrator: Two.\n\nScene 3:\nThe sea.\n\nScene 4: Remember: it is cold"
    assert seen(t)==["A net","","The sea.","Remember: it is cold"] and said(t)==[[("","One.")],[("","Two.")],[],[]],(seen(t),said(t))

def test_plain():
    """Text without any names is read by the narrator, and a sentence with a colon in it is no name."""
    t="Remember: every drop counts. Water is life.\n\nWe carry it to you, from the mountain to your table, every day of the year.\n\n[A child drinks]\nTaste it."
    assert said(t)[-1]==[("","Taste it.")] and seen(t)[-1]=="A child drinks"; same(re.sub(r"\[.*\]","",t),said(t))
    long=" ".join(f"Sentence number {i} has a few more words, and it goes on." for i in range(20)); got=said(long); same(long,got); assert all(sum(S.words(x) for _,x in s)<=S.ROOM+4 for s in got) and len(got)>8,got
    one="word "*70+"end."; assert said(one)==[[("",one)]]  # no place to part it
    short="Yes. No. "*60; got=said(short); same(short,got); assert all(sum(S.words(x) for _,x in s)<=S.ROOM*1.6 for s in got),got
    assert said("1. Did you know?\n2. Nobody does.")==[[("","Did you know?")],[("","Nobody does.")]]
    assert said("See https://example.com today.")==[[("","See https://example.com today.")]]

def test_table():
    r=S.read("| Time | Video | Audio |\n|---|---|---|\n| 0:00 | A cup on a table | SFX: rain<br>VO: Cold? |\n| 0:05 | Steam | Ada: Not any more. |")["scenes"]
    assert [(s["seen"],s["sound"],[(l["speaker"],l["narration"]) for l in s["lines"]]) for s in r]==[("A cup on a table","rain",[("","Cold?")]),("Steam","",[("Ada","Not any more.")])],r
    assert said("A cup\tCold?\nSteam\tNot any more.")==[[("","Cold?")],[("","Not any more.")]]
    for t in ("| Video | Audio |\n| A cup | |\n| Steam | VO: Hot. |","Video\tAudio\nA cup\t\nSteam\tVO: Hot."): assert seen(t)==["A cup","Steam"] and said(t)==[[],[("","Hot.")]],S.read(t)  # nothing is said at first

def test_document():
    def word(body):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z: z.writestr("word/document.xml",f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
        return b.getvalue()
    p=lambda *t: "".join(f'<w:p><w:r><w:t>{x}</w:t></w:r></w:p>' for x in t); row=lambda *c: "<w:tr>"+"".join(f"<w:tc>{x}</w:tc>" for x in c)+"</w:tr>"
    t=S.document(word(p("Title: Tea")+"<w:tbl>"+row(p("Video"),p("Audio"))+row(p("A cup"),p("SFX: rain","VO: Cold?"))+row(p("Steam"),p(""))+"</w:tbl>")); r=S.read(t)
    assert r["title"]=="Tea" and [(s["seen"],s["sound"],len(s["lines"])) for s in r["scenes"]]==[("A cup","rain",1),("Steam","",0)],(t,r)
    t=S.document(word(p("INT. KITCHEN - DAY","Rain.","ADA","(tired)","Tea?","BO","Please."))); assert said(t)==[[("Ada","Tea?"),("Bo","Please.")]] and seen(t)==["INT. KITCHEN - DAY. Rain."],t
    for code in ("utf-8","utf-8-sig","utf-16","cp1254"): assert S.document("Ayşe: Günaydın.".encode(code))=="Ayşe: Günaydın."
    for bad in (b"%PDF-1.7 x",b"PK\3\4 broken",b"\0\1\2",word("<w:p>"),word("<!DOCTYPE a>")):
        try: S.document(bad)
        except S.Problem: pass
        else: raise AssertionError(bad)

def test_ad():
    s,=S.read("Visual: A shoe on a rock\nMusic: fast drums\nSuper: “50% OFF”\nVoice over: Run.")["scenes"]
    assert (s["seen"],s["music"],s["text"],s["lines"][0]["narration"],s["seconds"])==("A shoe on a rock","fast drums","50% OFF","Run.",2),s

def test_limits():
    for bad in (""," \n ","FADE IN:","a"*(S.LETTERS_MAX+1),"\n".join(f"Scene {i}: a place" for i in range(1,S.SCENES_MAX+2))):
        try: S.read(bad)
        except S.Problem as e: assert str(e)
        else: raise AssertionError(bad[:40])
    many="\n\n".join(f"This is paragraph {i} of a very long text, and it says a little." for i in range(80)); got=said(many); same(many,got); assert len(got)<=S.SCENES_MAX
    import time; t0=time.time()
    for bad in ("("*20000,"*"*20000,"[a"*10000,"a:"*10000,"| "*10000,"_a "*9000,"A\n"*15000,"0:00 "*7000,"“"*20000):
        try: S.read(bad)
        except S.Problem: pass
    assert time.time()-t0<20,time.time()-t0

def test_writer():
    """The writer finds only the pictures: whatever it says about the words is not used, and a scene it forgets still has its lines."""
    asked=[]; real=planner._llm_chat
    def answer(messages, as_json=False):
        asked.append(messages[1]["content"]); a,b=map(int,re.search(r"for shots (\d+) to (\d+)",asked[-1]).groups())
        return json.dumps({"lang":"English","title":"Wrong","style":"warm" if a==1 else "cold","cast":[{"name":"ada","kind":"person","look":"an old woman"}],
            "scenes":[{"scene":i,"visual":f"picture {i}","cast":["Ada"],"narration":"invented","replies":[{"narration":"more"}],"text":"no","shot":"wide"} for i in range(a,b+1) if i!=2]})
    planner._llm_chat=answer
    try:
        r=S.read(FILM); p=planner.plan_script(r["scenes"])
        assert p["style"]=="warm" and [c["name"] for c in p["cast"]]==["Ada","Bo"] and len(asked)==2,(p,asked)  # the second time for the missing one
        ada,bo=[c["id"] for c in p["cast"]]; a,b,c=p["scenes"]
        assert (a["narration"],a["speaker"],a["how"],[(x["narration"],x["speaker"]) for x in a["replies"]])==("Nobody is out there.",ada,"whispering",[("Or is somebody?",ada),("I am.",bo)]),a
        assert a["cast"]==[ada] and b["visual"]=="EXT. BEACH - DAWN. The sea is calm." and not b["narration"] and not b["replies"] and not b["text"] and c["narration"]=="Tea?" and c["cast"]==[bo,ada],(a,b,c)
        asked.clear(); many=S.read("\n".join(f"Scene {i}: place {i}\nNarrator: Line {i}." for i in range(1,31)))["scenes"]; p=planner.plan_script(many)
        assert p["style"]=="warm" and [s["narration"] for s in p["scenes"]]==[f"Line {i}." for i in range(1,31)] and p["scenes"][29]["visual"]=="picture 30" and "ada, person: an old woman" in asked[-1] and "Line 30." in asked[-1] and "Line 1." not in asked[-1],asked[-1]
        planner._llm_chat=answer; p=planner.plan_script(S.read("ışık (VO): Merhaba.\nayşe (VO): Selam.\nışık (VO): Nasılsın?\nayşe (VO): İyi.")["scenes"]); assert len(p["cast"])==3 and p["scenes"][0]["speaker"],p  # small letters, a Turkish i, and only heard
        planner._llm_chat=lambda *a,**k: "no"; assert planner.plan_script(many) is None
    finally: planner._llm_chat=real

if __name__=="__main__":
    for t in (test_screenplay,test_names,test_sentences,test_numbered,test_plain,test_table,test_document,test_ad,test_limits,test_writer): t(); print(t.__name__)
    print("ok: a finished script keeps its words")
