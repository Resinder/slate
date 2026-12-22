"""Self-check of what the writer's answer is turned into; needs no model. Run: python test_planner.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner

def test_parse():
    sample = '''Here is the plan:
```json
{"style":"gritty noir, a one-eyed detective",
 "scenes":[
  {"visual":"A cat on a roof","continues":true,"motion":"Dolly In","seconds":"7","narration":"Kedi","music_mood":"jazz"},
  {"visual":"","motion":"orbit","seconds":5},
  {"visual":"A dog running","continues":"True","seconds":99}
]}
```
hope this helps!'''
    out = planner._parse_plan(sample)
    assert out is not None, out
    assert out["style"] == "gritty noir, a one-eyed detective", out
    sc = out["scenes"]
    assert len(sc) == 2, sc                                   # a scene without a picture is dropped
    assert sc[0]["motion"] == "dolly in", sc[0]
    assert sc[0]["seconds"] == 7, sc[0]
    assert sc[1]["visual"] == "A dog running", sc[1]
    assert sc[1]["seconds"] == 30, sc[1]                      # 99 is too long
    assert sc[1]["motion"] == "static", sc[1]
    assert (sc[0]["continues"], sc[1]["continues"]) == (False, True), sc   # the first scene has nothing to continue from
    # a character's look goes into the scenes that show it, and only there
    sc = planner.normalize_plan({"cast":[{"name":"Robot","look":"small, rusty."},"junk"],"scenes":[{"visual":"The sea.","cast":[]},{"visual":"It wakes up.","cast":["robot","robot","Nobody"]}]})["scenes"]
    assert [s["visual"] for s in sc] == ["The sea.", "It wakes up. Robot: small, rusty"], sc
    print("planner self-check OK")

if __name__ == "__main__":
    test_parse()
