"""Draws the Slate Studio mark, an open clapper, once for the pages and once for Windows, so that both stay the same:
frontend/mark.svg and slate.ico. Run after a change: python tools/make_icon.py (needs Pillow)"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
YELLOW, INK = "#ffcb3d", "#0b0b0c"  # as in app.css; the outline is yellow, to be seen on a black and on a white desktop
LEFT, TOP, SIDE, HIGH, CORNER = 2, 13, 28, 17, 3  # the board, on a field of 32 x 32
OPEN = math.radians(-12)


def arm(*points):  # points on the closed arm -> where they are when it is open; it turns at the upper left corner of the board
    return [(round(LEFT + x * math.cos(OPEN) - y * math.sin(OPEN), 2), round(TOP + x * math.sin(OPEN) + y * math.cos(OPEN), 2)) for x, y in points]


ARM = arm((0, -6.6), (SIDE, -6.6), (SIDE, 0), (0, 0))
STRIPES = [arm((x + 3.4, -6.6), (x + 7.4, -6.6), (x + 4, 0), (x, 0)) for x in (2.4, 10.4, 18.4)]
HINGE = [(LEFT, TOP), (LEFT + CORNER, TOP), (LEFT + CORNER, TOP + CORNER), (LEFT, TOP + CORNER)]

path = lambda shapes: "".join("M" + "L".join(f"{x:g} {y:g}" for x, y in s) + "z" for s in shapes)
(ROOT / "frontend/mark.svg").write_text(
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><g fill="{YELLOW}"><rect x="{LEFT}" y="{TOP}" width="{SIDE}" height="{HIGH}" rx="{CORNER}"/>'
    f'<path d="{path([HINGE, ARM])}"/></g><path d="{path(STRIPES)}" fill="{INK}"/></svg>\n', encoding="utf-8")

S = 64  # drawn large and made smaller, for smooth edges
big = Image.new("RGBA", (32 * S, 32 * S), (255, 203, 61, 0))
d = ImageDraw.Draw(big)
d.rounded_rectangle([LEFT * S, TOP * S, (LEFT + SIDE) * S, (TOP + HIGH) * S], radius=CORNER * S, fill=YELLOW)
for shape, colour in [(HINGE, YELLOW), (ARM, YELLOW)] + [(s, INK) for s in STRIPES]:
    d.polygon([(x * S, y * S) for x, y in shape], fill=colour)
big.save(ROOT / "slate.ico", sizes=[(n, n) for n in (256, 128, 64, 48, 32, 24, 16)])
