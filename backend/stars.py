"""The user's favourites among everything that was made: their ids, in DATA/favourites.json. What is deleted keeps its star, so it still has it when it is brought back."""
import json, threading
import config

lock=threading.RLock()

def all_():
    try: return set(json.loads((config.DATA/"favourites.json").read_text(encoding="utf-8")))
    except (OSError,ValueError): return set()
def put(ids, on):
    with lock:
        new=all_()|{*ids} if on else all_()-{*ids}
        config.DATA.mkdir(parents=True,exist_ok=True); config.put(config.DATA/"favourites.json",json.dumps(sorted(new)).encode())
