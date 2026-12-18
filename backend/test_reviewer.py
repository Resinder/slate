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

if __name__ == "__main__":
    test_parse()
