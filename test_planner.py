"""planner._parse_plan için self-check (LLM gerektirmez). Çalıştır: python test_planner.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner

def test_parse():
    sample = '''Here is the plan:
```json
{"scenes":[
  {"visual":"A cat on a roof","motion":"Dolly In","seconds":"7","narration":"Kedi","music_mood":"jazz"},
  {"visual":"","motion":"orbit","seconds":5},
  {"visual":"A dog running","seconds":99}
]}
```
hope this helps!'''
    out = planner._parse_plan(sample)
    assert out is not None and len(out) == 2, out          # boş-visual sahne atılır
    assert out[0]["motion"] == "dolly in", out[0]           # küçük harfe çevrilir
    assert out[0]["seconds"] == 7, out[0]                   # "7" -> 7
    assert out[1]["visual"] == "A dog running", out[1]
    assert out[1]["seconds"] == 10, out[1]                  # 99 -> 10'a kırpılır
    assert out[1]["motion"] == "static", out[1]            # eksik -> varsayılan
    print("planner self-check OK")

if __name__ == "__main__":
    test_parse()
