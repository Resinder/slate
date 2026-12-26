"""The language of the pages: every text that is asked for has a translation, and none is left over. Run: python test_words.py"""
import json, re
from types import SimpleNamespace
import words
from config import FRONTEND, INDEX_HTML

# ---- the texts the pages ask for ----
asked=set()
for f in FRONTEND.glob("*.html"): asked|=set(re.findall(r"\{\{(.+?)\}\}",f.read_text(encoding="utf-8")))
for f in FRONTEND.glob("*.js"):
    code=re.sub(r"(?m)^\s*//.*$","",f.read_text(encoding="utf-8"))
    for call in re.finditer(r"(?<![\w.$-])tr\((?!text,v)",code):
        text=re.compile(r'"(?:[^"\\\n]|\\.)*"').match(code,call.end())
        assert text and code[text.end()] in ",)", f"{f.name}: tr() takes one whole text in double quotes, so that this test finds it: {code[call.start():call.start()+70]}"
        asked.add(json.loads(text[0]))
assert len(asked)>15, "the texts were not found"

# ---- each language has them all, and nothing else ----
def parts(s): return sorted(re.findall(r"\{\w+\}|</?\w+",s))  # what is filled in, and the tags
def once(pairs):
    keys=[k for k,_ in pairs]; twice={k for k in keys if keys.count(k)>1}; assert not twice, f"twice: {twice}"
    return dict(pairs)
for lang in words.languages()[1:]:
    have=json.loads((FRONTEND/"lang"/f"{lang}.json").read_text(encoding="utf-8"),object_pairs_hook=once)
    lost=asked-set(have); old=set(have)-asked
    assert not lost, f"{lang}.json lacks: "+json.dumps(sorted(lost),ensure_ascii=False,indent=0)
    assert not old, f"{lang}.json: no page asks for "+json.dumps(sorted(old),ensure_ascii=False,indent=0)
    for k,v in have.items():
        assert v.strip(), f"{lang}.json: “{k}” is empty"
        assert parts(k)==parts(v), f"{lang}.json: “{k}” and its translation differ in what is filled in, or in a tag"
        assert '"' in k or '"' not in v, f"{lang}.json: a straight quote in “{v}” would end an attribute; use “ ”"

# ---- whose language ----
def ask(accept="", cookie=None): return SimpleNamespace(headers={"accept-language":accept},cookies={words.COOKIE:cookie} if cookie else {})
for accept,cookie,lang in [("tr-TR,tr;q=0.9,en;q=0.8",None,"tr"),("de-DE,de;q=0.9,tr;q=0.8,en;q=0.7",None,"tr"),("en-US,en;q=0.9,tr;q=0.8",None,"en"),("tr","en","en"),("en","tr","tr"),("ja",None,"en"),("",None,"en"),("tr","../x","tr")]:
    assert words.chosen(ask(accept,cookie))==lang, (accept,cookie)

# ---- the page ----
en=words.page(INDEX_HTML,ask("en")); tr=words.page(INDEX_HTML,ask("tr"))
assert '<html lang="en">' in en and "Skip to the page" in en and "{{" not in en and '"words": {}' in en
assert '<html lang="tr">' in tr and "Sayfaya geç" in tr and "{{" not in tr and '"own": false' in tr
assert '"own": true' in words.page(INDEX_HTML,ask("en","tr"))
assert tr.count("</script>")==en.count("</script>"), "a translation ended the script"
print("ok: words")
