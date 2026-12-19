"""Generate slate.ico — the Slate Studio mark (blue diagonal gradient rounded square + white 'S'),
matching the in-app logo. Run: python tools/make_icon.py"""
import os
from PIL import Image, ImageDraw, ImageFont

W = 256
c1 = (47, 107, 246)   # --acc2
c2 = (124, 179, 255)  # --acc
base = Image.new("RGB", (W, W))
px = base.load()
for y in range(W):
    for x in range(W):
        t = (x + y) / (2 * (W - 1))
        px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))

mask = Image.new("L", (W, W), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=56, fill=255)
icon = Image.new("RGBA", (W, W), (0, 0, 0, 0))
icon.paste(base, (0, 0), mask)

dr = ImageDraw.Draw(icon)
font = ImageFont.truetype(r"C:/Windows/Fonts/arialbd.ttf", 185)
b = dr.textbbox((0, 0), "S", font=font)
dr.text(((W - (b[2] - b[0])) / 2 - b[0], (W - (b[3] - b[1])) / 2 - b[1]), "S", font=font, fill=(255, 255, 255, 255))

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "slate.ico")
icon.save(out, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("wrote", out)
