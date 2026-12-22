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

if __name__ == "__main__":
    test_parse(); test_improve()
