"""Which project (a client, a campaign) something that was made belongs to: {its id: the project's name}, in DATA/projects.json.
A project is only this name: it begins with the first thing in it and is gone with the last. What is deleted keeps its place for when it is brought back."""
import json, threading
import config

lock=threading.RLock()

def all_():
    try: return dict(json.loads((config.DATA/"projects.json").read_text(encoding="utf-8")))
    except (OSError,ValueError,TypeError): return {}
def save(new):
    config.DATA.mkdir(parents=True,exist_ok=True); config.put(config.DATA/"projects.json",json.dumps(new,ensure_ascii=False).encode())
def put(ids, name):
    """Into this project, which is a new one when there is none of this name; "" takes them out."""
    with lock:
        old=all_(); name=next((n for n in old.values() if n.casefold()==name.casefold()),name)
        save({**{i:n for i,n in old.items() if i not in ids},**({i:name for i in ids} if name else {})}); return name
def rename(was, name):
    with lock: save({i:name if n==was else n for i,n in all_().items()})
def drop(name):
    """No project of this name any more. Returns what was in it."""
    with lock: old=all_(); save({i:n for i,n in old.items() if n!=name}); return [i for i,n in old.items() if n==name]
def follow(old, new):
    """A copy belongs where the first one does."""
    with lock:
        if name:=all_().get(old): put([new],name)
