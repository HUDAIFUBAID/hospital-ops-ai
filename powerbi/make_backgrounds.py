"""
Draws the page background images for the Power BI dashboard (1920 x 1080):
blue frame + sidebar, white header, white KPI tiles with icon badges.
Visuals are placed on top of these in Power BI (Format page -> Canvas background).

Run:  python powerbi/make_backgrounds.py   ->  powerbi/backgrounds/*.png
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, S = 1920, 1080, 2            # draw at 2x, then shrink (smooth edges)
BLUE, BLUE_DARK, LIGHT, WHITE = "#1f5fd0", "#174bb0", "#eef3fb", "#ffffff"
INK2 = "#5b6475"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
OUT = Path(__file__).parent / "backgrounds"
OUT.mkdir(exist_ok=True)

# layout (canvas units) - visuals in Power BI use the same numbers
KPI_X, KPI_Y, KPI_W, KPI_H = 320, 140, 1560, 140


def f(size, bold=True):
    return ImageFont.truetype(FONT if bold else FONT_R, size * S)


def R(*v):
    return [x * S for x in v]


# ---------------------------------------------------------------- icons (drawn in white inside a blue circle)
def ic_calendar_x(d, cx, cy, r):
    d.rounded_rectangle(R(cx - r * .55, cy - r * .45, cx + r * .55, cy + r * .55), radius=4 * S, outline=WHITE, width=3 * S)
    d.line(R(cx - r * .55, cy - r * .2, cx + r * .55, cy - r * .2), fill=WHITE, width=3 * S)
    for dx in (-.3, .3):
        d.line(R(cx + r * dx, cy - r * .6, cx + r * dx, cy - r * .35), fill=WHITE, width=3 * S)
    d.line(R(cx - r * .2, cy + .0 * r, cx + r * .2, cy + r * .4), fill=WHITE, width=3 * S)
    d.line(R(cx + r * .2, cy + .0 * r, cx - r * .2, cy + r * .4), fill=WHITE, width=3 * S)


def ic_return(d, cx, cy, r):
    d.arc(R(cx - r * .5, cy - r * .5, cx + r * .5, cy + r * .5), 40, 320, fill=WHITE, width=3 * S)
    a = math.radians(40)
    x, y = cx + r * .5 * math.cos(a), cy + r * .5 * math.sin(a)
    d.polygon(R(x - 9, y - 2, x + 7, y - 4, x + 1, y + 12), fill=WHITE)


def ic_bed(d, cx, cy, r):
    d.rectangle(R(cx - r * .6, cy - r * .1, cx + r * .6, cy + r * .2), fill=WHITE)
    d.rectangle(R(cx - r * .6, cy - r * .45, cx - r * .48, cy + r * .5), fill=WHITE)
    d.rectangle(R(cx + r * .48, cy + r * .0, cx + r * .6, cy + r * .5), fill=WHITE)
    d.ellipse(R(cx - r * .42, cy - r * .42, cx - r * .14, cy - r * .14), fill=WHITE)
    d.rounded_rectangle(R(cx - r * .08, cy - r * .35, cx + r * .55, cy - r * .12), radius=3 * S, fill=WHITE)


def ic_document_x(d, cx, cy, r):
    d.rounded_rectangle(R(cx - r * .42, cy - r * .55, cx + r * .42, cy + r * .55), radius=4 * S, outline=WHITE, width=3 * S)
    for k in (-.25, -.05):
        d.line(R(cx - r * .22, cy + r * k, cx + r * .22, cy + r * k), fill=WHITE, width=3 * S)
    d.line(R(cx - r * .15, cy + r * .12, cx + r * .15, cy + r * .4), fill=WHITE, width=3 * S)
    d.line(R(cx + r * .15, cy + r * .12, cx - r * .15, cy + r * .4), fill=WHITE, width=3 * S)


def ic_text(txt, size=17):
    def draw(d, cx, cy, r):
        d.text(R(cx, cy), txt, font=f(size), fill=WHITE, anchor="mm")
    return draw


def ic_person(d, cx, cy, r):
    d.ellipse(R(cx - r * .2, cy - r * .55, cx + r * .2, cy - r * .15), fill=WHITE)
    d.pieslice(R(cx - r * .45, cy - r * .05, cx + r * .45, cy + r * .85), 180, 360, fill=WHITE)


def ic_message(slash=False):
    def draw(d, cx, cy, r):
        d.rounded_rectangle(R(cx - r * .55, cy - r * .4, cx + r * .55, cy + r * .3), radius=6 * S, outline=WHITE, width=3 * S)
        d.polygon(R(cx - r * .25, cy + r * .28, cx - r * .05, cy + r * .28, cx - r * .3, cy + r * .55), fill=WHITE)
        if slash:
            d.line(R(cx - r * .6, cy + r * .55, cx + r * .6, cy - r * .6), fill=WHITE, width=4 * S)
    return draw


def ic_peak(d, cx, cy, r):
    pts = [(-.6, .4), (-.25, 0), (0, .2), (.55, -.45)]
    d.line(R(*[v for p in pts for v in (cx + r * p[0], cy + r * p[1])]), fill=WHITE, width=4 * S, joint="curve")
    d.polygon(R(cx + r * .6, cy - r * .55, cx + r * .25, cy - r * .5, cx + r * .55, cy - r * .2), fill=WHITE)


def ic_alert(d, cx, cy, r):
    d.polygon(R(cx, cy - r * .6, cx + r * .6, cy + r * .45, cx - r * .6, cy + r * .45), outline=WHITE, width=3 * S)
    d.line(R(cx, cy - r * .2, cx, cy + r * .12), fill=WHITE, width=4 * S)
    d.ellipse(R(cx - 3, cy + r * .22, cx + 3, cy + r * .22 + 6), fill=WHITE)


def ic_cross(d, cx, cy, r):
    d.rectangle(R(cx - r * .15, cy - r * .5, cx + r * .15, cy + r * .5), fill=WHITE)
    d.rectangle(R(cx - r * .5, cy - r * .15, cx + r * .5, cy + r * .15), fill=WHITE)


def ic_clock(d, cx, cy, r):
    d.ellipse(R(cx - r * .55, cy - r * .55, cx + r * .55, cy + r * .55), outline=WHITE, width=3 * S)
    d.line(R(cx, cy, cx, cy - r * .35), fill=WHITE, width=3 * S)
    d.line(R(cx, cy, cx + r * .28, cy + r * .1), fill=WHITE, width=3 * S)


def ic_check(d, cx, cy, r):
    d.line(R(cx - r * .45, cy, cx - r * .1, cy + r * .35, cx + r * .5, cy - r * .35), fill=WHITE, width=5 * S, joint="curve")


PAGES = {
    "1_overview": [ic_calendar_x, ic_return, ic_bed, ic_document_x, ic_text("AED", 14)],
    "2_no_shows": [ic_text("%", 22), ic_person, ic_text("AED", 14), ic_message(True), ic_message(False)],
    "3_beds_emergency": [ic_bed, ic_peak, ic_alert, ic_cross, ic_clock],
    "4_claims": [ic_text("%", 22), ic_document_x, ic_check, ic_text("AED", 14)],
}

for name, icons in PAGES.items():
    img = Image.new("RGB", (W * S, H * S), BLUE)
    d = ImageDraw.Draw(img)
    # header bar
    d.rounded_rectangle(R(20, 14, 1900, 110), radius=34 * S, fill=WHITE)
    # logo: blue cross
    d.rounded_rectangle(R(58, 34, 82, 92), radius=4 * S, fill=BLUE)
    d.rounded_rectangle(R(41, 51, 99, 75), radius=4 * S, fill=BLUE)
    d.text(R(1880, 62), "Synthetic data | 2024-2025", font=f(15, False), fill=INK2, anchor="rm")
    # content area
    d.rounded_rectangle(R(300, 124, 1900, 1066), radius=34 * S, fill=LIGHT)
    # sidebar labels
    d.rounded_rectangle(R(40, 140, 280, 188), radius=24 * S, fill=WHITE)
    d.text(R(160, 164), "Filters", font=f(18), fill=BLUE, anchor="mm")
    # KPI tiles with icon badges
    n = len(icons)
    cw = KPI_W / n
    for i, icon in enumerate(icons):
        x0 = KPI_X + i * cw + 6
        d.rounded_rectangle(R(x0, KPI_Y, x0 + cw - 12, KPI_Y + KPI_H), radius=18 * S, fill=WHITE)
        cx, cy, r = x0 + cw - 12 - 52, KPI_Y + 52, 30
        d.ellipse(R(cx - r, cy - r, cx + r, cy + r), fill=BLUE)
        icon(d, cx, cy, r)
    img.resize((W, H), Image.LANCZOS).save(OUT / f"bg_{name}.png")
    print("saved", OUT / f"bg_{name}.png")
