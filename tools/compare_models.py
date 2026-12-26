"""The same eight pictures from several picture models, on your own graphics card: how a new family of families.py is judged before Slate Studio offers it.
Run it while Slate Studio does nothing: python -X utf8 tools/compare_models.py [folder, else models_compared] [seed, else 7] [names of models, else all that can draw]
It prints the seconds of each picture, without those for loading the model, and saves every picture and one sheet: a row for each picture, a column for each model."""
import sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import cv2, numpy as np
import draw, faces, pipeline as P

W,H=1216,832
WORDS={"person":"photo of a woman in her 60s with short grey hair and laughing eyes, portrait by a window, soft daylight",
       "hands":"close-up photo of two hands tying the laces of a leather boot, every finger visible, workshop bench",
       "two":"photo of a tall man in a yellow raincoat and a small girl in a red dress who shake hands, city square, both seen from head to foot",
       "place":"a narrow street in an old harbour town at dusk, wet cobblestones, lit windows, a bicycle at a wall, nobody there",
       "sign":'photo of a wooden shop sign that says "FRESH BREAD" in white letters, above a green door',
       "drawing":"children's book illustration in watercolour of a fox who reads a letter under a mushroom, white background",
       "product":"product photo of a matte black coffee grinder on a pale stone, plain beige background, soft shadow",
       "many":"wide photo of a street market at noon, dozens of people, fruit stalls with striped awnings, a dog in the foreground"}

def main(to, seed, names):
    to.mkdir(parents=True,exist_ok=True); can=draw.usable(); names=names or can
    if odd:=[n for n in names if n not in can]: sys.exit(f"Cannot draw with {', '.join(odd)}. These can: {', '.join(can)}")
    columns=[]
    for name in names:
        P.picture("a wall",name,W,H,seed=seed); col=[]  # loads the model, which is not the picture's time
        for word,text in WORDS.items():
            t0=time.monotonic(); made=P.picture(text,name,W,H,seed=seed); sec=time.monotonic()-t0; f=to/f"{word}_{name.replace('/','_')}.png"; f.write_bytes(made.read_bytes()); print(f"{name:44}{word:9}{sec:6.1f} s",flush=True)
            col.append(cv2.resize(faces.read(f),(W//2,H//2),interpolation=cv2.INTER_AREA))
        columns.append(np.vstack(col))
    cv2.imencode(".jpg",np.hstack(columns))[1].tofile(to/"sheet.jpg"); print("columns:",", ".join(names)); print("saved in",to.resolve())

if __name__=="__main__":
    a=sys.argv[1:]; main(Path(a[0] if a else "models_compared"),int(a[1]) if len(a)>1 else 7,a[2:])
