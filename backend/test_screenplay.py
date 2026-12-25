"""Self-check of how a finished script is read, and that its words come through the writer unchanged. Needs no model. Run: python test_screenplay.py"""
import io, json, os, re, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner, scriptfile, screenplay as S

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
    t=scriptfile.document(word(p("Title: Tea")+"<w:tbl>"+row(p("Video"),p("Audio"))+row(p("A cup"),p("SFX: rain","VO: Cold?"))+row(p("Steam"),p(""))+"</w:tbl>")); r=S.read(t)
    assert r["title"]=="Tea" and [(s["seen"],s["sound"],len(s["lines"])) for s in r["scenes"]]==[("A cup","rain",1),("Steam","",0)],(t,r)
    t=scriptfile.document(word(p("INT. KITCHEN - DAY","Rain.","ADA","(tired)","Tea?","BO","Please."))); assert said(t)==[[("Ada","Tea?"),("Bo","Please.")]] and seen(t)==["INT. KITCHEN - DAY. Rain."],t
    for code in ("utf-8","utf-8-sig","utf-16","cp1254"): assert scriptfile.document("Ayşe: Günaydın.".encode(code))=="Ayşe: Günaydın."
    for bad in (b"%PDF-1.7 x",b"PK\3\4 broken",b"\0\1\2",word("<w:p>"),word("<!DOCTYPE a>")):
        try: scriptfile.document(bad)
        except S.Problem: pass
        else: raise AssertionError(bad)

def paper(*pages):
    """A PDF as a program for screenplays prints it: lines of (inches from the left, words) in 12 point Courier."""
    out=[b"<</Type/Catalog/Pages 2 0 R>>",b"",b"<</Type/Font/Subtype/Type1/BaseFont/Courier/Encoding/WinAnsiEncoding>>"]; kids=[]
    for p in pages:
        s="".join(f"BT /F 12 Tf {x*72:.0f} {720-12*n} Td ({t.translate({40:'\\(',41:'\\)'})}) Tj ET\n" for n,l in enumerate(p) for x,t in l).encode("cp1252"); kids.append(f"{len(out)+2} 0 R")
        out+=[b"<</Length %d>>stream\n%s\nendstream"%(len(s),s),f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F 3 0 R>>>>/Contents {len(out)+1} 0 R>>".encode()]
    out[1]=f"<</Type/Pages/Count {len(kids)}/Kids[{' '.join(kids)}]>>".encode(); b=b"%PDF-1.4\n"; at=[]
    for n,o in enumerate(out,1): at.append(len(b)); b+=b"%d 0 obj%s endobj\n"%(n,o)
    return b+b"xref\n0 %d\n0000000000 65535 f \n"%(len(out)+1)+b"".join(b"%010d 00000 n \n"%a for a in at)+b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF"%(len(out)+1,len(b))
def test_pdf():
    """What stands on paper: page numbers, scene numbers at both edges, wrapped lines, a speech over two pages, two people at once."""
    A=lambda *t: [[(1.5,x)] for x in t]; D=lambda *t: [[(2.5,x)] for x in t]; N=lambda t: [[(3.7,t)]]; no=lambda n: [[(7.2,f"{n}.")],[],[]]; gap=[[]]
    t=scriptfile.document(paper([[]]*9+[[(3.3,"THE LAST LAMP")],[],[(3.6,"Written by")],[],[(3.4,"Some Body")]],
        A("FADE IN:")+gap+[[(.9,"1"),(1.5,"INT. LIGHTHOUSE - NIGHT"),(7.2,"1")]]+gap+A("Rain on the window. ADA (70) lights a lamp and looks at","The Sea for a long time.")+gap+N("ADA")+[[(3.1,"(whispering)")]]+D("Nobody is out there. I have been","waiting for a year.")+gap+N("BO (V.O.)")+D("I am. And I will be there for")+N("(MORE)"),
        no(2)+N("BO (V.O.) (CONT'D)")+D("as long as the lamp burns.")+gap+[[(.9,"2"),(1.5,"EXT. BEACH - DAWN"),(7.2,"2")]]+gap+A("The sea is calm.")+gap+[[(2,"ADA"),(5,"BO")],[(1.5,"Look at that"),(4.5,"I see it. I")],[(1.5,"light."),(4.5,"really do.")]]))
    r=S.read(t); a,*b=r["scenes"]; assert r["title"]=="THE LAST LAMP" and a["seen"]=="INT. LIGHTHOUSE - NIGHT. Rain on the window. ADA (70) lights a lamp and looks at The Sea for a long time.",(t,r)
    assert [x for s in said(t) for x in s]==[("Ada","Nobody is out there. I have been waiting for a year."),("Bo","I am. And I will be there for as long as the lamp burns."),("Ada","Look at that light."),("Bo","I see it. I really do.")],t
    row=lambda *c: [(x,w) for x,w in zip((1,2,4.6),c) if w]
    t=scriptfile.document(paper([row("Time","Video","Audio"),[],row("0:00","A cup on a table. Outside","SFX: rain"),row("","It rains.","VO: Cold? Then take"),row("","","Something warm."),row("0:05","Steam","ADA: Not any more."),[],[(1,"All music in this film has to be licensed by the agency.")]]))
    assert t=="| Time | Video | Audio |\n| 0:00 | A cup on a table. Outside It rains. | SFX: rain<br>VO: Cold? Then take Something warm. |\n| 0:05 | Steam | ADA: Not any more. |\n\nAll music in this film has to be licensed by the agency.\n",t
    for bad,why in ((paper([]),"pictures"),(b"%PDF-1.7 x","cannot be read")):
        try: scriptfile.document(bad)
        except S.Problem as e: assert why in str(e),e
        else: raise AssertionError(bad)

def test_final_draft():
    draft=lambda *p, more="": f'<?xml version="1.0" encoding="UTF-8"?><FinalDraft DocumentType="Script"><Content>{"".join(f"<Paragraph Type={chr(34)}{k}{chr(34)}><Text>{t[:3]}</Text><Text Style={chr(34)}Bold{chr(34)}>{t[3:]}</Text></Paragraph>" for k,t in p)}{more}</Content><TitlePage><Content><Paragraph><Text> Tea </Text></Paragraph></Content></TitlePage></FinalDraft>'.encode()
    both='<Paragraph><DualDialogue><Paragraph Type="Character"><Text>ADA</Text></Paragraph><Paragraph Type="Dialogue"><Text>Yes.</Text></Paragraph><Paragraph Type="Character"><Text>BO</Text></Paragraph><Paragraph Type="Dialogue"><Text>No.</Text></Paragraph></DualDialogue></Paragraph>'
    t=scriptfile.document(draft(("Scene Heading","ON THE ROOF"),("Action","Radio: static."),("Character","Bo Lee"),("Parenthetical","(tired)"),("Dialogue","It is late."),("Transition","WIPE TO:"),("Scene Heading","INT. HALL - DAY"),more=both)); r=S.read(t)
    assert r["title"]=="Tea" and seen(t)[0]=="ON THE ROOF. Radio: static." and [x for s in said(t) for x in s]==[("Bo Lee","It is late."),("Ada","Yes."),("Bo","No.")] and "WIPE" not in str(r),(t,r)
    for bad in (b"<FinalDraft><Content>",b"<!DOCTYPE a><FinalDraft/>",'<?xml version="1.0"?><!DOCTYPE a><FinalDraft/>'.encode("utf-16"),draft()):
        try: scriptfile.document(bad)
        except S.Problem: pass
        else: raise AssertionError(bad)

def test_ad():
    s,=S.read("Visual: A shoe on a rock\nMusic: fast drums\nSuper: “50% OFF”\nVoice over: Run.")["scenes"]
    assert (s["seen"],s["music"],s["text"],s["lines"][0]["narration"],s["seconds"])==("A shoe on a rock","fast drums","50% OFF","Run.",2),s

def test_parts():
    """A script that is too long for one film: every word is in one of the parts, in its order, and every part can be a film."""
    def tried(text, title=""):
        try: S.read(text); raise AssertionError("not too long")
        except S.TooLong: pass
        got=S.parts(text); films=[S.read(p["text"]) for p in got]; assert len(got)>1 and all(len(f["scenes"])==p["scenes"]<=S.SCENES_MAX for f,p in zip(films,got))
        assert [f["title"] for f in films]==[f"{title}, part {n}" if title else f"Part {n}" for n in range(1,len(got)+1)],films
        return got,films
    whole="Title: Rain\n\n"+"\n\n".join(f"INT. ROOM {i} - DAY\n\nThe door {i} opens.\n\nADA\nWhat is behind door {i}?\n\nBO (V.O.)\nNothing at all, number {i}." for i in range(70)); got,films=tried(whole,"Rain")
    said=[l["narration"] for f in films for s in f["scenes"] for l in s["lines"]]; assert said==[x for i in range(70) for x in (f"What is behind door {i}?",f"Nothing at all, number {i}.")] and all(re.match(r"INT\. ROOM \d+ - DAY",p["seen"]) for p in got),got
    got,films=tried("| Time | Audio | Video |\n|---|---|---|\n"+"\n".join(f"| 0:{i} | ADA: Word {i}. | Picture {i} |" for i in range(110)))
    assert [(s["seen"],s["lines"][0]["narration"]) for f in films for s in f["scenes"]]==[(f"Picture {i}",f"Word {i}.") for i in range(110)] and got[1]["seen"]=="Picture 48",got  # the columns are known in every part
    got,films=tried("\n".join(f"{i}. Ada: Shot {i}, please." for i in range(1,100))); assert [l["narration"] for f in films for s in f["scenes"] for l in s["lines"]]==[f"Shot {i}, please." for i in range(1,100)]
    talk="\n\n".join(f"This is paragraph {i} of a very long text, and it says a little more than it has to say." for i in range(900)); got,films=tried(talk); same(talk,[[("",l["narration"]) for l in s["lines"]] for f in films for s in f["scenes"]])
    assert S.parts("a"*(S.LETTERS_MAX+1))==[]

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
    for t in (test_screenplay,test_names,test_sentences,test_numbered,test_plain,test_table,test_document,test_pdf,test_final_draft,test_ad,test_parts,test_limits,test_writer): t(); print(t.__name__)
    print("ok: a finished script keeps its words")
