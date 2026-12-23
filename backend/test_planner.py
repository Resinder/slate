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
    # the cast is known by id: names in any spelling lead to it, someone without a look does not
    plan = planner.normalize_plan({"cast":[{"name":"robot","look":"small, rusty.","kind":"thing"},{"name":"Pier","look":"old","kind":"place"},{"name":"Ghost"},"junk"],
        "scenes":[{"visual":"The sea.","cast":[],"shot":"Wide","angle":"sideways","light":None},{"visual":"It wakes up.","cast":["ROBOT","robot","Nobody"]},{"visual":"It talks.","cast":["Pier"],"speaker":"Robot"}]})
    robot, pier = plan["cast"]; sc = plan["scenes"]
    assert (robot["name"],robot["look"],robot["kind"],pier["kind"]) == ("Robot","small, rusty","person","place"), plan["cast"]
    assert [s["cast"] for s in sc] == [[],[robot["id"]],[robot["id"],pier["id"]]] and [s["speaker"] for s in sc] == ["","",robot["id"]], sc
    assert (sc[0]["shot"],sc[0]["angle"],sc[0]["light"]) == ("wide","",""), sc[0]
    lang=lambda x: planner.normalize_plan({"lang":x,"scenes":[{"visual":"The sea."}]})["lang"]; assert [lang(x) for x in ("tr","Turkish ","Klingon","",None)]==["tr","tr","","",""]
    for write in (planner.plan_film, planner.plan_ad):  # both ways of asking can be put together
        for dialogue in (False, True):
            asked = []; planner._plan = lambda s,u: asked.append(u); write("A tale", 3, "Turkish", dialogue=dialogue)
            assert ('"speaker"' in asked[0]) == dialogue and "Turkish" in asked[0] and "over the shoulder" in asked[0] and "{" in asked[0], asked
    print("planner self-check OK")

if __name__ == "__main__":
    test_parse()
