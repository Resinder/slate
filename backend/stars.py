"""The user's favourites among everything that was made: their ids, in DATA/favourites.json. What is deleted keeps its star, so it still has it when it is brought back."""
import json, os, threading
import config

lock=threading.RLock()

def all_():
    try: return set(json.loads((config.DATA/"favourites.json").read_text(encoding="utf-8")))
    except (OSError,ValueError): return set()
def put(ids, on):
    with lock:
        new=all_()|{*ids} if on else all_()-{*ids}
        config.DATA.mkdir(parents=True,exist_ok=True); tmp=config.DATA/"favourites.tmp"; tmp.write_text(json.dumps(sorted(new)),encoding="utf-8"); os.replace(tmp,config.DATA/"favourites.json")
