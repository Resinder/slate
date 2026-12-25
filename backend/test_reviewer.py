"""reviewer._parse_verdict için self-check (VLM gerekmez). Çalıştır: python test_reviewer.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reviewer

def test_parse():
    v = reviewer._parse_verdict('reasoning... {"match":"150","depicts":"a robot","issues":"none"} end')
    assert v["match"] == 100, v           # 150 -> 100'e kırpılır, string->int
    assert v["depicts"] == "a robot", v
    v2 = reviewer._parse_verdict('{"match":-5,"depicts":"x","issues":"wrong subject"}')
    assert v2["match"] == 0, v2           # negatif -> 0
    assert v2["issues"] == "wrong subject", v2
    print("reviewer self-check OK")

def test_improve():
    def run(start, scores, threshold=55, retries=3):
        calls=[]
        def attempt(n):
            calls.append(n); s=scores[n-1]
            if s=="boom": raise RuntimeError("render failed")
            return f"clip{n}", None if s is None else {"match":s}
        return (*reviewer.improve({"match":start}, threshold, retries, attempt), calls)
    assert run(60,[90])==(None,{"match":60},[])                                        # good enough: untouched
    assert run(30,[80,90])==("clip1",{"match":80,"regenerated":True},[1])              # stops once above the bar
    assert run(30,[50,20,40])==("clip1",{"match":50,"regenerated":True},[1,2,3])       # keeps the best, not the last
    assert run(30,["boom",None,20])==(None,{"match":30},[1,2,3])                       # failures keep the original
    assert run(None,[90])==(None,{"match":None},[])                                    # VLM unavailable: no blind retries
    print("improve self-check OK")

def test_same():
    assert not reviewer._apart("shape","rectangular","Rectangular ") and reviewer._apart("shape","rectangular","round")
    a=reviewer._apart
    assert a("hair","long brown hair","blonde hair") and not a("clothes","beige coat","cream jacket") and not a("clothes","grey hoodie","dark coat")   # neighbours in warm light or shadow are no difference
    assert a("sex","a girl of eight","boy") and not a("sex","woman","young girl") and a("age","child","elderly man") and not a("age","teenager","man") and not a("colour","rusty","blue") and a("shape","round","square")
    note=lambda kind,what,looks,clear=True: {"kind":kind,"what":what,"looks":looks,"clear":clear}
    girl=note("person","girl","black hair, beige coat"); red=note("person","girl","black hair, red coat"); far=note("person","girl","tiny",False); man=note("person","man","bald, grey shirt"); pier=note("place","pier","stone")
    said={}; asked=[]
    def ask(content,form,pics=(),more=False,**o):
        asked.append((content,list(pics)))
        if "You check the continuity" in content: return said["people"] if "about the people" in content else {"things":[]}
        if pics: return {"looks":"a girl in a red coat"}
        return {"differences":said["differences"]}
    was=reviewer._ask,reviewer.unload; gone=[]; reviewer._ask=ask; reviewer.unload=lambda: gone.append(1); see=lambda *verdicts: {"things":[{"name":"Mina","look":"a girl, black hair, beige coat","scenes":[{"note":i+1,"clash":c,"verdict":v} for i,(v,c) in enumerate(verdicts)]}]}
    try:
        scenes=[("a","girl",girl),("b","girl",red),("c","girl",far),("d","man",man)]; scenes=[(m,[n,pier] if m=="a" else [n],f"{m}.jpg") for m,_,n in scenes]
        said.update(people=see(("same",""),("other","red coat"),("other","tiny"),("same","")),differences=[{"about":"clothes","usual":"beige coat","here":"red coat"},{"about":"hair","usual":"black hair","here":"dark hair"}])
        x,=reviewer.compare(scenes,[("Mina","person","a girl")]); assert [q["state"] for q in x["scenes"]]==["same","other","unclear","other"] and gone==[1], x
        assert x["scenes"][1]["clash"]=="red coat instead of beige coat" and x["scenes"][3]["clash"]=="man instead of girl" and all("sure" not in q for q in x["scenes"]), x
        assert [p for _,p in asked if p]==[["b.jpg"]] and not any("about the places" in c for c,_ in asked), asked   # one second look, and nothing asked about what is seen in one scene only
        said["differences"]=[{"about":"clothes","usual":"beige coat","here":"cream coat"}]; x,=reviewer.compare(scenes,more=True); assert x["scenes"][1]["state"]=="same" and gone==[1], x   # the model said "other", the code does not
        coat=[("a",[note("object","hoodie","grey")],"a.jpg"),("b",[note("object","hoodie","grey")],"b.jpg")]; named=lambda n: lambda c,f,p=(),more=False,**o: {"things":[{"name":n,"look":"grey","scenes":[{"note":1,"clash":"","verdict":"same"},{"note":2,"clash":"","verdict":"same"}]}]}
        reviewer._ask=named("young child"); assert reviewer.compare(coat,more=True)==[]; reviewer._ask=named("grey hoodie"); assert len(reviewer.compare(coat,more=True))==1; reviewer._ask=ask
        said["people"]=None; assert reviewer.compare(scenes) is None and len(gone)==2          # nobody answered
        said["people"]={"things":[{"name":"x"}]}; assert reviewer.compare(scenes) is None      # nonsense
    finally: reviewer._ask,reviewer.unload=was
    print("same self-check OK")

if __name__ == "__main__":
    test_parse(); test_improve(); test_same()
