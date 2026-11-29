# Ren Sensei episode renderer: script JSON -> vertical 1080x1920 reel with voice, captions,
# lesson graphics, pose switching and anime FX.
#
# usage: render_episode.py <episode.json> <out.mp4> [--stills]
# needs: characters/cut/*.png (tools/cutout.py), models/ (Kokoro), assets/fonts/
import json, math, os, random, subprocess, sys
from functools import lru_cache

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import butter, lfilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ren_voice  # noqa: E402

W, H, FPS, SR = 1080, 1920, 30, 24000
FONTS = os.path.join(ROOT, "assets", "fonts")
YELLOW, WHITE, BLACK = (255, 214, 0), (255, 255, 255), (0, 0, 0)
INK = (24, 22, 60)
GREEN, RED, BLUE, TEAL, ORANGE = (46, 204, 113), (235, 64, 52), (52, 152, 219), (26, 188, 156), (243, 156, 18)
PANEL = (60, 150, 1020, 820)          # lesson graphics card
CAP_Y = 905                            # caption centre line
REN_H = 940                            # Ren height on screen

POSE_FILES = {"explain": "ren_explain", "point": "ren_point", "smug": "ren_smug", "glasses": "ren_glasses"}


# ---------------------------------------------------------------- helpers
@lru_cache(maxsize=512)
def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), max(4, int(size)))


def F_title(s): return font("Bangers-Regular.ttf", s)
def F_black(s): return font("Poppins-Black.ttf", s)
def F_bold(s): return font("Poppins-Bold.ttf", s)


def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease_out(p): return 1 - (1 - p) ** 3


def ease_back(p):
    p = clamp(p); c = 1.70158
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


def pop(t, start=0.0, dur=0.35): return ease_back((t - start) / dur) if t > start else 0.0


def text(d, xy, s, f, fill=WHITE, stroke=0, sfill=BLACK, anchor="mm"):
    d.text(xy, s, font=f, fill=fill, stroke_width=stroke, stroke_fill=sfill, anchor=anchor)


def star(d, cx, cy, r, fill, outline):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill, outline=outline, width=5)


def tick(d, cx, cy, r, s=1.0):
    if s <= 0: return
    r = r * s
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GREEN, outline=WHITE, width=5)
    d.line([(cx - r * .45, cy), (cx - r * .1, cy + r * .38), (cx + r * .5, cy - r * .35)], fill=WHITE, width=max(3, int(r * .22)), joint="curve")


def cross(d, cx, cy, r, s=1.0):
    if s <= 0: return
    r = r * s
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=RED, outline=WHITE, width=5)
    k = r * .4; w = max(3, int(r * .22))
    d.line([(cx - k, cy - k), (cx + k, cy + k)], fill=WHITE, width=w)
    d.line([(cx - k, cy + k), (cx + k, cy - k)], fill=WHITE, width=w)


def rrect(d, box, r, fill, outline=None, width=0):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


# ---------------------------------------------------------------- lesson drawings
def draw_scale(d, cx, cy, tilt, alpha=255):
    col = (*INK, alpha)
    d.polygon([(cx - 60, cy + 150), (cx + 60, cy + 150), (cx, cy + 20)], fill=(*INK, alpha))
    d.rectangle((cx - 8, cy - 90, cx + 8, cy + 40), fill=col)
    a = math.radians(tilt); L = 145
    lx, ly = cx - L * math.cos(a), cy - 90 + L * math.sin(a)
    rx, ry = cx + L * math.cos(a), cy - 90 - L * math.sin(a)
    d.line([(lx, ly), (rx, ry)], fill=col, width=12)
    for (px, py), load in (((lx, ly), True), ((rx, ry), False)):
        d.line([(px, py), (px - 50, py + 90)], fill=col, width=4)
        d.line([(px, py), (px + 50, py + 90)], fill=col, width=4)
        d.chord((px - 75, py + 60, px + 75, py + 125), 0, 180, fill=(*BLUE, alpha))
        if load:
            rrect(d, (px - 45, py + 5, px + 45, py + 88), 10, (*RED, alpha))
            text(d, (px, py + 48), "1 kg", F_black(30), fill=(255, 255, 255, alpha))


def draw_cube(d, cx, cy, s, alpha=255):
    if s <= 0: return
    a, o = 150 * s, 70 * s
    front = [(cx - a / 2, cy - a / 2 + o / 2), (cx + a / 2, cy - a / 2 + o / 2), (cx + a / 2, cy + a / 2 + o / 2), (cx - a / 2, cy + a / 2 + o / 2)]
    top = [front[0], (front[0][0] + o, front[0][1] - o), (front[1][0] + o, front[1][1] - o), front[1]]
    side = [front[1], top[2], (front[2][0] + o, front[2][1] - o), front[2]]
    d.polygon(front, fill=(*ORANGE, alpha), outline=(*INK, alpha), width=5)
    d.polygon(top, fill=(255, 200, 90, alpha), outline=(*INK, alpha), width=5)
    d.polygon(side, fill=(200, 110, 10, alpha), outline=(*INK, alpha), width=5)


def icon_phone(d, cx, cy):
    rrect(d, (cx - 50, cy - 85, cx + 50, cy + 85), 18, INK)
    rrect(d, (cx - 40, cy - 68, cx + 40, cy + 62), 8, BLUE)
    d.ellipse((cx - 7, cy + 68, cx + 7, cy + 80), fill=WHITE)


def icon_drop(d, cx, cy):
    d.ellipse((cx - 55, cy - 10, cx + 55, cy + 100), fill=BLUE)
    d.polygon([(cx - 50, cy + 30), (cx + 50, cy + 30), (cx, cy - 85)], fill=BLUE)
    d.ellipse((cx - 30, cy + 25, cx - 10, cy + 55), fill=(200, 230, 255))


def icon_air(d, cx, cy, t):
    for i, yy in enumerate((-45, 0, 45)):
        sh = 15 * math.sin(t * 4 + i)
        d.arc((cx - 80 + sh, cy + yy - 20, cx + 40 + sh, cy + yy + 20), 200, 360, fill=(120, 190, 240), width=10)
        d.arc((cx + 20 + sh, cy + yy - 35, cx + 70 + sh, cy + yy + 5), 270, 120, fill=(120, 190, 240), width=10)


def icon_bulb(d, cx, cy, t):
    for i in range(8):
        a = i * math.pi / 4 + t
        d.line([(cx + 70 * math.cos(a), cy - 10 + 70 * math.sin(a)), (cx + 95 * math.cos(a), cy - 10 + 95 * math.sin(a))], fill=ORANGE, width=8)
    d.ellipse((cx - 50, cy - 60, cx + 50, cy + 40), fill=YELLOW, outline=INK, width=5)
    d.rectangle((cx - 25, cy + 38, cx + 25, cy + 70), fill=(150, 150, 160), outline=INK, width=4)


def icon_sound(d, cx, cy, t):
    d.polygon([(cx - 70, cy - 25), (cx - 40, cy - 25), (cx - 5, cy - 60), (cx - 5, cy + 60), (cx - 40, cy + 25), (cx - 70, cy + 25)], fill=INK)
    for i, r in enumerate((35, 60, 85)):
        al = int(255 * (0.5 + 0.5 * math.sin(t * 6 - i)))
        d.arc((cx - r, cy - r, cx + r, cy + r), -45, 45, fill=(*BLUE, al), width=9)


def icon_stress(d, cx, cy, t):
    d.ellipse((cx - 70, cy - 70, cx + 70, cy + 70), fill=(255, 220, 120), outline=INK, width=5)
    d.ellipse((cx - 35, cy - 25, cx - 15, cy - 5), fill=INK)
    d.ellipse((cx + 15, cy - 25, cx + 35, cy - 5), fill=INK)
    pts = [(cx - 35 + i * 10, cy + 35 + (8 if i % 2 else -8)) for i in range(8)]
    d.line(pts, fill=INK, width=6)
    dy = 10 * math.sin(t * 5)
    d.ellipse((cx + 55, cy - 60 + dy, cx + 80, cy - 25 + dy), fill=(120, 190, 255))


# particles ----------------------------------------------------------------
RNG = random.Random(7)
PH = [(RNG.random() * 6.28, RNG.random() * 6.28, RNG.uniform(0.6, 1.4)) for _ in range(80)]
GAS_V = [(RNG.uniform(-1, 1), RNG.uniform(-1, 1)) for _ in range(14)]


def tri(x, L):  # triangle wave bounce in [0, L]
    x = x % (2 * L)
    return x if x < L else 2 * L - x


def particles(d, box, kind, t, r=20):
    x0, y0, x1, y1 = box
    rrect(d, box, 18, (240, 246, 255), outline=INK, width=6)
    w, h = x1 - x0 - 2 * r - 16, y1 - y0 - 2 * r - 16
    bx, by = x0 + r + 8, y0 + r + 8
    col = {"solid": BLUE, "liquid": TEAL, "gas": ORANGE}[kind]
    pts = []
    if kind == "solid":
        n = 6
        for i in range(n):
            for j in range(n):
                p = PH[i * n + j]
                pts.append((bx + w * (j + .5) / n + 3 * math.sin(t * 25 * p[2] + p[0]),
                            by + h * (i + .5) / n + 3 * math.sin(t * 23 * p[2] + p[1])))
    elif kind == "liquid":
        for k in range(30):
            p = PH[k]; col_i, row_i = k % 6, k // 6
            x = bx + w * (col_i + .5) / 6 + 26 * math.sin(t * 1.6 * p[2] + p[0])
            y = by + h * 0.38 + h * 0.62 * (row_i + .5) / 5 + 8 * math.sin(t * 2.2 * p[2] + p[1])
            pts.append((clamp(x, bx, bx + w), clamp(y, by + h * .3, by + h)))
        d.line([(x0 + 8, by + h * .32 - r), (x1 - 8, by + h * .32 - r)], fill=(*TEAL, 120), width=4)
    else:
        for k, (vx, vy) in enumerate(GAS_V):
            p = PH[k]
            pts.append((bx + tri(p[0] * 60 + vx * 420 * t, w), by + tri(p[1] * 60 + vy * 420 * t, h)))
    for x, y in pts:
        d.ellipse((x - r, y - r, x + r, y + r), fill=col, outline=INK, width=3)


STATE_FACTS = {
    "solid": ("SOLID", BLUE, [("Fixed shape", True), ("Fixed volume", True)], "Ice, stone, wood"),
    "liquid": ("LIQUID", TEAL, [("Fixed shape", False), ("Fixed volume", True)], "Water, milk, oil"),
    "gas": ("GAS", ORANGE, [("Fixed shape", False), ("Fixed volume", False)], "Air, steam, oxygen"),
}


# ---------------------------------------------------------------- scenes
def scene(d, img, name, t, dur, ep, ln=None):
    if name in SKIT_SCENES:
        return SKIT_SCENES[name](d, img, t, dur, ln or {})
    cx = (PANEL[0] + PANEL[2]) // 2
    if name == "hook":
        s = pop(t, 0, .4)
        text(d, (cx, 360), "WHAT EVEN IS", F_title(120 * s), WHITE, 8)
        bob = 10 * math.sin(t * 6)
        text(d, (cx, 560 + bob), "MATTER?", F_title(250 * pop(t, .25, .45)), YELLOW, 12)
    elif name == "hook2":
        text(d, (cx, 300), "DIFFICULTY", F_black(64), INK)
        for i in range(5):
            s = pop(t, .12 * i, .3)
            if s > 0:
                star(d, 240 + 150 * i, 460, 62 * s, YELLOW if i == 0 else (225, 225, 235), INK)
        s = pop(t, .9, .35)
        if s > 0:
            rrect(d, (cx - 230 * s, 600 - 55 * s, cx + 230 * s, 600 + 55 * s), int(50 * s), GREEN, INK, 5)
            text(d, (cx, 600), "EASY MODE", F_title(84 * s), WHITE, 5, INK)
    elif name in ("mass", "space"):
        tilt = -14 * ease_out(clamp(t / .6)) if name == "mass" else -14
        draw_scale(d, 320, 470, tilt)
        text(d, (300, 700), "MASS", F_title(96), RED, 6, WHITE)
        text(d, (300, 768), "how much stuff", F_bold(34), INK)
        if name == "mass":
            text(d, (770, 480), "?", F_title(220), (*INK, 60))
        else:
            draw_cube(d, 740, 470, pop(t, 0, .5))
            text(d, (770, 700), "SPACE", F_title(96 * pop(t, .1, .35)), BLUE, 6, WHITE)
            text(d, (770, 768), "the room it takes", F_bold(34), INK)
            s = pop(t, dur * .55, .35)
            if s > 0:
                rrect(d, (130, 205 - 45 * s, 950, 205 + 45 * s), 40, INK)
                text(d, (cx, 205), "MASS + SPACE = MATTER", F_black(52 * s), YELLOW)
    elif name in ("yes", "no"):
        good = name == "yes"
        tiles = [("Phone", icon_phone), ("Water", icon_drop), ("Air", icon_air)] if good else \
                [("Light", icon_bulb), ("Sound", icon_sound), ("Exam stress", icon_stress)]
        bg = (225, 250, 235) if good else (255, 230, 228)
        for i, (lab, fn) in enumerate(tiles):
            st = dur * (0.04 + 0.27 * i)
            s = pop(t, st, .35)
            if s <= 0: continue
            x = 220 + 320 * i
            rrect(d, (x - 135 * s, 430 - 135 * s, x + 135 * s, 430 + 135 * s), 30, bg, INK, 5)
            if s > .7:
                fn(d, x, 430, t) if fn not in (icon_phone, icon_drop) else fn(d, x, 430)
            text(d, (x, 610), lab, F_black(42), INK)
            (tick if good else cross)(d, x + 110, 310, 42, pop(t, st + .25, .3))
        s = pop(t, dur * .82, .35)
        if s > 0:
            msg = "Mass + space = MATTER" if good else "No mass, no space = NOT matter"
            text(d, (cx, 730), msg, F_black(46 * s), GREEN if good else RED, 4, WHITE)
        text(d, (cx, 215), "MATTER?" if good else "MATTER??", F_title(80), INK)
    elif name == "states":
        text(d, (cx, 230), "3 STATES OF MATTER", F_title(100 * pop(t, 0, .4)), INK, 6, WHITE)
        for i, k in enumerate(("solid", "liquid", "gas")):
            s = pop(t, .35 + .35 * i, .35)
            if s <= 0: continue
            x = 220 + 320 * i
            b = 130 * s
            particles(d, (x - b, 470 - b, x + b, 470 + b), k, t, r=int(11 * s) + 1)
            text(d, (x, 650), STATE_FACTS[k][0], F_title(70), STATE_FACTS[k][1], 5, INK)
    elif name in ("solid", "liquid", "gas"):
        title, col, facts, eg = STATE_FACTS[name]
        particles(d, (100, 210, 560, 700), name, t)
        text(d, (780, 270), title, F_title(120 * pop(t, 0, .4)), col, 7, INK)
        for i, (f, ok) in enumerate(facts):
            s = pop(t, .3 + .35 * i, .3)
            if s <= 0: continue
            (tick if ok else cross)(d, 640, 420 + 110 * i, 30, s)
            text(d, (685, 420 + 110 * i), f, F_bold(40), INK, anchor="lm")
        if t > 1.1:
            text(d, (780, 650), "e.g. " + eg, F_bold(34), (90, 90, 120))
        for i, k in enumerate(("solid", "liquid", "gas")):
            on = k == name
            d.ellipse((470 + 70 * i - (16 if on else 10), 770 - (16 if on else 10), 470 + 70 * i + (16 if on else 10), 770 + (16 if on else 10)),
                      fill=STATE_FACTS[k][1] if on else (200, 200, 210))
    elif name == "exam":
        rrect(d, (100, 190, 980, 790), 24, (255, 251, 236), INK, 6)
        for y in range(300, 790, 70):
            d.line([(110, y), (970, y)], fill=(170, 200, 235), width=3)
        d.line([(190, 195), (190, 785)], fill=(235, 120, 120), width=4)
        lines = [("Q. What is matter?", (40, 60, 140)), ("Ans. Anything that has mass", INK),
                 ("and occupies space.", INK), ("States: solid, liquid, gas", (40, 120, 70))]
        total = sum(len(s) for s, _ in lines)
        shown = int(total * clamp(t / (dur * .7)))
        y = 268
        for s, c in lines:
            k = min(len(s), max(0, shown)); shown -= len(s)
            if k > 0:
                if k == len(s) and ("mass" in s or "occupies" in s):
                    word = "mass" if "mass" in s else "occupies space"
                    fx = F_bold(46)
                    x0 = 215 + d.textlength(s[:s.index(word)], font=fx)
                    d.rectangle((x0 - 4, y - 26, x0 + d.textlength(word, font=fx) + 4, y + 26), fill=(255, 236, 110))
                text(d, (215, y), s[:k], F_bold(46), c, anchor="lm")
            y += 100 if s.startswith("Q.") else (70 if "Anything" in s else 100)
        s = pop(t, dur * .78, .25)
        if s > 0:
            stamp = Image.new("RGBA", (520, 150), (0, 0, 0, 0)); sd = ImageDraw.Draw(stamp)
            sd.rounded_rectangle((6, 6, 514, 144), 20, outline=RED, width=10)
            sd.text((260, 78), "EXAM READY", font=F_title(100), fill=RED, anchor="mm")
            stamp = stamp.rotate(12, expand=True, resample=Image.BICUBIC)
            k = (2.2 - 1.2 * s) * .72
            stamp = stamp.resize((int(stamp.width * k), int(stamp.height * k)))
            img.alpha_composite(stamp, (int(750 - stamp.width / 2), int(700 - stamp.height / 2)))
    elif name == "save":
        s = 1 + 0.08 * math.sin(t * 7)
        b = 110 * pop(t, 0, .45) * s
        if b > 0:
            d.polygon([(cx - b, 330 - b * 1.2), (cx + b, 330 - b * 1.2), (cx + b, 330 + b * 1.3), (cx, 330 + b * .6), (cx - b, 330 + b * 1.3)], fill=YELLOW, outline=INK, width=8)
        text(d, (cx, 640), "SAVE THIS", F_title(150 * pop(t, .2, .4)), WHITE, 9, INK)
        text(d, (cx, 745), "before your test!", F_black(54), INK)
    elif name == "next":
        rrect(d, (cx - 190, 205, cx + 190, 275), 35, GREEN)
        text(d, (cx, 241), "NEXT CLASS", F_black(44), WHITE)
        p1, p2 = ease_out(clamp(t / .4)), ease_out(clamp((t - .25) / .4))
        text(d, (cx - 600 * (1 - p1), 400), "SPEED", F_title(170), BLUE, 9, INK)
        s = pop(t, .5, .3)
        if s > 0:
            d.ellipse((cx - 60 * s, 530 - 60 * s, cx + 60 * s, 530 + 60 * s), fill=RED, outline=INK, width=6)
            text(d, (cx, 530), "VS", F_title(70 * s), WHITE)
        text(d, (cx + 600 * (1 - p2), 660), "VELOCITY", F_title(170), ORANGE, 9, INK)
        if t > 1.2:
            s = 1 + .05 * math.sin(t * 8)
            text(d, (cx, 770), "Follow so you don't miss it!", F_black(40 * s), INK)


# ---------------------------------------------------------------- skit scenes
CX = (PANEL[0] + PANEL[2]) // 2
STAGE_COL = {1: BLUE, 2: RED, 3: ORANGE, 4: TEAL, 5: GREEN}
PINK = (255, 110, 170)


def stamp_img(word, col, size=100, rot=12):
    f = F_title(size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    w = int(tmp.textlength(word, font=f)) + 60
    im = Image.new("RGBA", (w, int(size * 1.5)), (0, 0, 0, 0)); sd = ImageDraw.Draw(im)
    sd.rounded_rectangle((6, 6, w - 6, im.height - 6), 20, outline=col, width=10)
    sd.text((w / 2, im.height / 2 + 4), word, font=f, fill=col, anchor="mm")
    return im.rotate(rot, expand=True, resample=Image.BICUBIC)


def paste_stamp(img, st, cx, cy, s):
    if s <= 0: return
    k = 2.0 - 1.0 * s
    st = st.resize((max(1, int(st.width * k)), max(1, int(st.height * k))))
    img.alpha_composite(st, (int(cx - st.width / 2), int(cy - st.height / 2)))


def confetti(d, cx, cy, t, n=46, seed=3):
    r = random.Random(seed)
    cols = [YELLOW, PINK, BLUE, GREEN, ORANGE, RED]
    for _ in range(n):
        vx, vy = r.uniform(-520, 520), r.uniform(-900, -350)
        x, y = cx + vx * t, cy + vy * t + 900 * t * t
        if y > 820 or y < 150 or not (70 < x < 1010): continue
        a = r.random() * 6.28 + t * 8; s = r.uniform(8, 16)
        pts = [(x + s * math.cos(a + k * math.pi / 2), y + s * .5 * math.sin(a + k * math.pi / 2)) for k in range(4)]
        d.polygon(pts, fill=r.choice(cols))


def sk_title5(d, img, t, dur, ln):
    if ln.get("hold"): t = 5.0
    text(d, (CX, 330), "5 STAGES", F_title(200 * pop(t, 0, .45)), YELLOW, 12, INK)
    text(d, (CX, 480), "of opening your", F_black(54), INK)
    text(d, (CX, 590), "EXAM RESULT", F_title(130 * pop(t, .25, .4)), RED, 8, WHITE)
    for i in range(5):
        s = pop(t, .5 + .15 * i, .3)
        if s <= 0: continue
        x = 300 + 120 * i
        d.ellipse((x - 42 * s, 730 - 42 * s, x + 42 * s, 730 + 42 * s), fill=STAGE_COL[i + 1], outline=INK, width=5)
        text(d, (x, 732), str(i + 1), F_title(56 * s), WHITE)


def stage_header(d, t, ln):
    n, col = ln.get("stage", 1), STAGE_COL.get(ln.get("stage", 1), BLUE)
    rrect(d, (CX - 120, 190, CX + 120, 244), 27, col)
    text(d, (CX, 218), f"STAGE {n}", F_black(36), WHITE)
    text(d, (CX, 315), ln.get("label", ""), F_title(115 * pop(t, 0, .35) if not ln.get("gfx", "").endswith("_hold") else 115), col, 7, INK)
    for i in range(5):
        on = i + 1 <= n
        x = 380 + 80 * i
        d.ellipse((x - 14, 788 - 14, x + 14, 788 + 14), fill=STAGE_COL[i + 1] if on else (210, 210, 220), outline=INK, width=3)


def g_notify(d, img, t, dur, hold):
    px, py = CX, 560
    rrect(d, (px - 150, py - 190, px + 150, py + 190), 36, INK)
    rrect(d, (px - 132, py - 165, px + 132, py + 165), 22, (70, 110, 200))
    text(d, (px, py - 120), "10:45", F_black(48), WHITE)
    slide = 1 if hold else ease_out(clamp((t - .1) / .35))
    by = py - 200 + 170 * slide
    if slide > 0:
        rrect(d, (px - 240, by - 52, px + 240, by + 52), 24, WHITE, INK, 4)
        d.ellipse((px - 220, by - 30, px - 160, by + 30), fill=YELLOW, outline=INK, width=3)
        text(d, (px - 190, by), "!", F_title(46), INK)
        text(d, (px - 145, by - 15), "RESULTS ARE OUT!", F_black(34), INK, anchor="lm")
        text(d, (px - 145, by + 22), "Tap to check your marks", F_bold(24), (90, 90, 120), anchor="lm")
    s = 1.0 if hold else pop(t, dur * .5, .25)
    paste_stamp(img, stamp_img("NOPE", RED, 120, -10), px + 120, py + 120, s)


def g_panic(d, img, t, dur, hold):
    x0, y0, x1, y1 = 120, 390, 960, 600
    rrect(d, (x0, y0, x1, y1), 24, (12, 20, 30), INK, 5)
    pts = []
    for i in range(0, x1 - x0 - 30, 6):
        x = x0 + 15 + i
        ph = (i / 6 + t * 40) % 40
        amp = 25 + 55 * clamp(t / dur * 1.5)
        y = (y0 + y1) / 2 - (amp * math.sin(ph * .8) if ph < 8 else 0)
        pts.append((x, y))
    d.line(pts, fill=(60, 255, 120), width=5)
    bpm = int(80 + 120 * clamp(t / (dur * .8)))
    text(d, (x1 - 30, y0 + 35), f"{bpm} BPM", F_black(38), RED, anchor="rm")
    for i, (msg, xx, yy) in enumerate((("I got 95!", 260, 680), ("98!! lol", 560, 720), ("full marks", 830, 675))):
        s = pop(t, dur * (.25 + .2 * i), .25)
        if s <= 0: continue
        w = d.textlength(msg, font=F_black(34)) / 2 + 26
        rrect(d, (xx - w * s, yy - 36 * s, xx + w * s, yy + 36 * s), 30, (225, 245, 230), INK, 4)
        text(d, (xx, yy), msg, F_black(34 * s), INK)


def g_deal(d, img, t, dur, hold):
    rrect(d, (200, 385, 880, 765), 18, (255, 250, 230), INK, 5)
    lines = ["Please, please!", "Just pass marks!", "I'll study daily.", "  - Mika"]
    total = sum(len(s) for s in lines)
    shown = total if hold else int(total * clamp(t / (dur * .75)))
    y = 440
    for s in lines:
        k = min(len(s), max(0, shown)); shown -= len(s)
        if k: text(d, (240, y), s[:k], F_bold(46), INK, anchor="lm")
        if s.startswith("Just") and k == len(s):
            x = 240 + d.textlength("Just ", font=F_bold(46))
            d.ellipse((x - 14, y - 38, x + d.textlength("pass marks", font=F_bold(46)) + 14, y + 38), outline=RED, width=5)
        y += 90
    if hold:
        paste_stamp(img, stamp_img("REJECTED", RED, 96, 14), 600, 600, pop(t, dur * .35, .25))


def g_loading(d, img, t, dur, hold):
    text(d, (CX, 450), "Opening result...", F_black(50), INK)
    p = min(.99, ease_out(clamp(t / (dur * .8))) * .99)
    rrect(d, (150, 520, 930, 600), 40, (225, 230, 240), INK, 5)
    if p > .02: rrect(d, (158, 528, 158 + (764 * p), 592), 34, TEAL)
    pct = int(p * 100)
    text(d, (CX, 680), f"{pct}%", F_title(110), INK if pct < 99 or int(t * 4) % 2 else RED, 5, WHITE)


def g_reveal(d, img, t, dur, hold, flex=False):
    rrect(d, (230, 380, 850, 765), 26, WHITE, INK, 6)
    d.rounded_rectangle((230, 380, 850, 450), 26, fill=BLUE)
    d.rectangle((236, 420, 844, 450), fill=BLUE)
    text(d, (CX, 415), "REPORT CARD", F_black(40), WHITE)
    v = 92 if (flex or hold) else int(92 * ease_out(clamp(t / .6)))
    text(d, (CX - 30, 590), str(v), F_title(230), GREEN, 8, INK)
    text(d, (CX + 140, 640), "/100", F_black(48), INK)
    if flex:
        cy = 330
        d.polygon([(CX - 90, cy + 40), (CX - 90, cy - 20), (CX - 45, cy + 10), (CX, cy - 45), (CX + 45, cy + 10), (CX + 90, cy - 20), (CX + 90, cy + 40)],
                  fill=YELLOW, outline=INK, width=5)
        s = pop(t, .2, .3)
        if s > 0:
            rrect(d, (CX - 250 * s, 712 - 32 * s, CX + 250 * s, 712 + 32 * s), 30, INK)
            text(d, (CX, 712), "STRONGEST CERTIFIED", F_black(32 * s), YELLOW)
        confetti(d, CX, 450, (t % 1.6) + .05, seed=int(t // 1.6) + 5)
    elif t > .6:
        confetti(d, CX, 520, t - .6)


def sk_stage(d, img, t, dur, ln):
    g = ln.get("gfx", "")
    hold = g.endswith("_hold"); g = g.replace("_hold", "")
    if g == "":   # Ren announces the stage: big title card
        n = ln.get("stage", 1); col = STAGE_COL.get(n, BLUE)
        s = pop(t, 0, .4)
        if s > 0:
            d.ellipse((CX - 115 * s, 420 - 115 * s, CX + 115 * s, 420 + 115 * s), fill=col, outline=INK, width=8)
            text(d, (CX, 428), str(n), F_title(170 * s), WHITE, 6, INK)
        text(d, (CX, 220), "STAGE", F_black(56), INK)
        text(d, (CX, 650), ln.get("label", ""), F_title(150 * pop(t, .2, .4)), col, 9, INK)
        for i in range(5):
            on = i + 1 <= n
            x = 380 + 80 * i
            d.ellipse((x - 14, 788 - 14, x + 14, 788 + 14), fill=STAGE_COL[i + 1] if on else (210, 210, 220), outline=INK, width=3)
        return
    if g not in ("reveal", "flex"):
        stage_header(d, t, ln)
    else:
        n = 5
        rrect(d, (CX - 120, 190, CX + 120, 244), 27, STAGE_COL[n])
        text(d, (CX, 218), ln.get("label", ""), F_black(30), WHITE)
    {"notify": g_notify, "panic": g_panic, "deal": g_deal, "loading": g_loading}.get(g, lambda *a: None)(d, img, t, dur, hold)
    if g == "reveal": g_reveal(d, img, t, dur, hold)
    if g == "flex": g_reveal(d, img, t, dur, hold, flex=True)


def sk_comment5(d, img, t, dur, ln):
    text(d, (CX, 245), "WHICH STAGE ARE YOU?", F_title(88 * pop(t, 0, .35)), INK, 6, WHITE)
    labels = ["Denial", "Panic", "Bargain", "Accept", "Flex"]
    hi = int(t / .35) % 5
    for i in range(5):
        s = pop(t, .2 + .2 * i, .3)
        if s <= 0: continue
        x = 180 + 180 * i
        r = 70 * s * (1.12 if i == hi else 1)
        d.ellipse((x - r, 450 - r, x + r, 450 + r), fill=STAGE_COL[i + 1], outline=INK, width=6)
        text(d, (x, 455), str(i + 1), F_title(90 * s), WHITE, 4, INK)
        text(d, (x, 555), labels[i], F_bold(30), INK)
    s = 1 + .05 * math.sin(t * 8)
    rrect(d, (CX - 300, 640, CX + 300, 720), 40, INK)
    text(d, (CX, 680), "COMMENT YOUR NUMBER", F_black(40 * s), YELLOW)
    ay = 770 + 10 * math.sin(t * 7)
    d.polygon([(CX - 30, ay - 25), (CX + 30, ay - 25), (CX, ay + 15)], fill=RED)


def sk_coldopen(d, img, t, dur, ln):
    px, py = CX, 470
    jx = 9 * math.sin(t * 70) * (1 if t < .9 else 0)          # phone vibrating
    glow = int(120 + 100 * abs(math.sin(t * 9)))
    d.ellipse((px - 260, py - 260, px + 260, py + 260), fill=(255, 80, 80, glow // 3))
    rrect(d, (px - 150 + jx, py - 250, px + 150 + jx, py + 250), 38, INK)
    rrect(d, (px - 132 + jx, py - 225, px + 132 + jx, py + 225), 24, (230, 60, 70))
    text(d, (px + jx, py - 150), "10:45", F_black(54), WHITE)
    s = pop(t, 0, .25)
    if s > 0:
        rrect(d, (px - 250 * s, py - 50 * s, px + 250 * s, py + 50 * s), 26, WHITE, INK, 5)
        text(d, (px, py - 12), "RESULTS ARE OUT!", F_black(40 * s), RED)
        text(d, (px, py + 26), "Tap to check your marks", F_bold(24 * s), (90, 90, 120))
    for i, (bx, by, rot) in enumerate(((210, 300, -1), (870, 330, 1), (230, 690, 1), (850, 660, -1))):
        if (int(t * 8) + i) % 2 == 0:
            text(d, (bx, by), "BZZT!", F_title(70), YELLOW, 6, INK)


# ---------------------------------------------------------------- game-trend scenes (sk02)
NEON_PINK, NEON_CYAN = (255, 60, 170), (60, 230, 255)


def draw_tag(d, t, ln, y=765):
    if not ln.get("tag"): return
    s = pop(t, .15, .3)
    if s <= 0: return
    f = F_black(36 * s)
    w = d.textlength(ln["tag"], font=f) / 2 + 30
    rrect(d, (CX - w, y - 34 * s, CX + w, y + 34 * s), 30, INK)
    text(d, (CX, y), ln["tag"], f, YELLOW)


def controller(d, cx, cy, k=1.0):
    body = (55, 55, 75)
    d.rounded_rectangle((cx - 210 * k, cy - 90 * k, cx + 210 * k, cy + 60 * k), int(70 * k), fill=body, outline=INK, width=6)
    d.ellipse((cx - 250 * k, cy - 40 * k, cx - 110 * k, cy + 140 * k), fill=body, outline=INK, width=6)
    d.ellipse((cx + 110 * k, cy - 40 * k, cx + 250 * k, cy + 140 * k), fill=body, outline=INK, width=6)
    d.rounded_rectangle((cx - 200 * k, cy - 80 * k, cx + 200 * k, cy + 50 * k), int(60 * k), fill=body)
    # d-pad
    x, y = cx - 130 * k, cy - 10 * k
    d.rectangle((x - 14 * k, y - 42 * k, x + 14 * k, y + 42 * k), fill=(20, 20, 30))
    d.rectangle((x - 42 * k, y - 14 * k, x + 42 * k, y + 14 * k), fill=(20, 20, 30))
    # face buttons
    for (dx, dy, col) in ((0, -40, GREEN), (40, 0, RED), (0, 40, BLUE), (-40, 0, YELLOW)):
        d.ellipse((cx + 130 * k + dx * k - 17 * k, cy - 10 * k + dy * k - 17 * k, cx + 130 * k + dx * k + 17 * k, cy - 10 * k + dy * k + 17 * k),
                  fill=col, outline=INK, width=3)
    for dx in (-55, 55):
        d.ellipse((cx + dx * k - 30 * k, cy + 30 * k, cx + dx * k + 30 * k, cy + 90 * k), fill=(30, 30, 40), outline=INK, width=4)


def sk_game_hype(d, img, t, dur, ln):
    hold = ln.get("hold")
    tt = 5.0 if hold else t
    rrect(d, (CX - 170, 195, CX + 170, 250), 28, NEON_PINK)
    text(d, (CX, 223), "NOW PLAYING", F_black(34), WHITE)
    text(d, (CX, 330), "GTA 6 IS OUT!", F_title(130 * pop(tt, 0, .4)), YELLOW, 9, INK)
    bob = 8 * math.sin(t * 5)
    controller(d, CX, 560 + bob, pop(tt, .15, .4))
    if not hold and t < 2.5:
        confetti(d, CX, 500, t + .05, n=36, seed=11)
    if hold:
        paste_stamp(img, stamp_img("STUDY MODE: ON", RED, 84, -8), CX, 600, pop(t, .5, .25))


def sk_speedo(d, img, t, dur, ln):
    hold = ln.get("hold")
    cx, cy, R = CX, 560, 250
    text(d, (CX, 220), "SPEEDOMETER", F_black(44), INK)
    d.pieslice((cx - R, cy - R, cx + R, cy + R), 180, 360, fill=(30, 30, 50), outline=INK, width=8)
    for i in range(0, 161, 20):
        a = math.radians(180 + i / 160 * 180)
        r0 = R - 34
        d.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + (R - 8) * math.cos(a), cy + (R - 8) * math.sin(a))], fill=WHITE, width=5)
        text(d, (cx + (R - 70) * math.cos(a), cy + (R - 70) * math.sin(a)), str(i), F_bold(28), WHITE)
    v = 100 if hold else 100 * ease_back(clamp(t / .9))
    a = math.radians(180 + v / 160 * 180)
    d.line([(cx, cy), (cx + (R - 50) * math.cos(a), cy + (R - 50) * math.sin(a))], fill=RED, width=12)
    d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=RED, outline=INK, width=4)
    rrect(d, (cx - 130, cy + 30, cx + 130, cy + 110), 20, INK)
    text(d, (cx, cy + 70), f"{int(v)} km/h", F_black(52), NEON_CYAN)
    draw_tag(d, t, ln)


def arrow_up(d, cx, cy, s, col):
    d.polygon([(cx, cy - 40 * s), (cx + 30 * s, cy + 25 * s), (cx, cy + 10 * s), (cx - 30 * s, cy + 25 * s)], fill=col, outline=INK)


def sk_minimap(d, img, t, dur, ln):
    x0, y0, x1, y1 = 250, 210, 830, 680
    rrect(d, (x0, y0, x1, y1), 30, (40, 70, 60), INK, 8)
    for rx in (380, 540, 700):
        d.line([(rx, y0 + 10), (rx, y1 - 10)], fill=(120, 130, 140), width=22)
    for ry in (330, 500):
        d.line([(x0 + 10, ry), (x1 - 10, ry)], fill=(120, 130, 140), width=22)
    d.line([(540, y0 + 10), (540, y1 - 10)], fill=(230, 210, 120), width=4)
    cy = 560 - (90 * ease_out(clamp(t / 1.5)) if not ln.get("hold") else 90) + 6 * math.sin(t * 6)
    d.ellipse((540 - 46, cy - 46, 540 + 46, cy + 46), fill=(*NEON_CYAN, 90))
    arrow_up(d, 540, cy, 1.1, NEON_CYAN)
    d.ellipse((x1 - 75, y0 + 15, x1 - 15, y0 + 75), fill=WHITE, outline=INK, width=4)
    text(d, (x1 - 45, y0 + 46), "N", F_black(36), RED)
    rrect(d, (CX - 210, 700, CX + 210, 750), 24, INK)
    text(d, (CX - 30, 725), "100 km/h", F_black(34), NEON_CYAN)
    arrow_up(d, CX + 100, 727, .45, YELLOW)
    text(d, (CX + 160, 725), "N", F_black(34), YELLOW)
    if ln.get("tag"):
        draw_tag(d, t, ln, y=785)


def sk_lap(d, img, t, dur, ln):
    cx, cy, a, b = CX, 470, 330, 190
    d.ellipse((cx - a - 40, cy - b - 40, cx + a + 40, cy + b + 40), fill=(90, 90, 105), outline=INK, width=6)
    d.ellipse((cx - a + 40, cy - b + 40, cx + a - 40, cy + b - 40), fill=(70, 160, 90), outline=INK, width=6)
    sx, sy = cx, cy + b
    for i in range(6):
        col = WHITE if i % 2 == 0 else BLACK
        d.rectangle((sx - 8, sy - 40 + i * 13, sx + 8, sy - 27 + i * 13), fill=col)
    text(d, (sx, sy + 70), "START = FINISH", F_black(30), INK)
    reveal = ln.get("reveal")
    if not reveal:
        ang = math.pi / 2 + (t / 2.6) * 2 * math.pi
        px, py = cx + a * math.cos(ang), cy + b * math.sin(ang)
        d.ellipse((px - 22, py - 22, px + 22, py + 22), fill=RED, outline=WHITE, width=4)
        text(d, (CX, 215), "AVERAGE VELOCITY = ?", F_title(70), INK, 5, WHITE)
    else:
        d.ellipse((sx - 22, sy - 22, sx + 22, sy + 22), fill=RED, outline=WHITE, width=4)
        s = pop(t, 0, .3) if ln.get("speaker") == "ren" else 1.0
        if s > 0:
            d.ellipse((cx - 110 * s, cy - 110 * s, cx + 110 * s, cy + 110 * s), fill=RED, outline=INK, width=8)
            text(d, (cx, cy + 8), "0", F_title(190 * s), WHITE, 6, INK)
        text(d, (CX, 215), "DISPLACEMENT = 0", F_title(70), RED, 5, WHITE)


def sk_examcard(d, img, t, dur, ln):
    rrect(d, (100, 190, 980, 790), 24, (255, 251, 236), INK, 6)
    for y in range(300, 790, 70):
        d.line([(110, y), (970, y)], fill=(170, 200, 235), width=3)
    d.line([(190, 195), (190, 785)], fill=(235, 120, 120), width=4)
    lines = ln.get("exam", [])
    total = sum(len(s) for s in lines)
    shown = int(total * clamp(t / (dur * .7)))
    y = 268
    for s in lines:
        k = min(len(s), max(0, shown)); shown -= len(s)
        sub = s.startswith("(")
        if k: text(d, (215, y), s[:k], F_bold(38 if sub else 44), (90, 90, 130) if sub else INK, anchor="lm")
        y += 70 if sub else 75
        if sub: y += 40
    paste_stamp(img, stamp_img("EXAM READY", RED, 90, 12), 760, 700, pop(t, dur * .78, .25))


def sk_comment_word(d, img, t, dur, ln):
    word = ln.get("word", "YES")
    text(d, (CX, 250), "GOT IT RIGHT?", F_title(100 * pop(t, 0, .35)), INK, 6, WHITE)
    s = pop(t, .3, .35) * (1 + .06 * math.sin(t * 7))
    if s > 0:
        rrect(d, (CX - 260 * s, 480 - 110 * s, CX + 260 * s, 480 + 110 * s), int(60 * s), NEON_PINK, INK, 8)
        text(d, (CX, 485), word, F_title(170 * s), WHITE, 8, INK)
    rrect(d, (CX - 240, 650, CX + 240, 725), 38, INK)
    text(d, (CX, 688), "COMMENT IT BELOW", F_black(38), YELLOW)
    ay = 772 + 10 * math.sin(t * 7)
    d.polygon([(CX - 30, ay - 25), (CX + 30, ay - 25), (CX, ay + 15)], fill=RED)


GAME_SCENES = {"game_hype": sk_game_hype, "speedo": sk_speedo, "minimap": sk_minimap, "lap": sk_lap,
               "examcard": sk_examcard, "comment_word": sk_comment_word}


# ---------------------------------------------------------------- neon "sunset city" background (original art)
def background_neon():
    g = np.linspace(0, 1, 1260)[:, None]
    stops = [(0, (22, 6, 52)), (.55, (120, 24, 120)), (.85, (235, 70, 120)), (1, (255, 150, 70))]
    sky = np.zeros((1260, 3))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = ((g[:, 0] >= p0) & (g[:, 0] <= p1))
        k = ((g[:, 0][m] - p0) / (p1 - p0))[:, None]
        sky[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    arr = np.zeros((H, W, 3)); arr[:1260] = sky[:, None, :]; arr[1260:] = (18, 6, 40)
    bg = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(bg, "RGBA")
    r = random.Random(4)
    for _ in range(90):
        x, y = r.uniform(0, W), r.uniform(0, 700)
        s = r.uniform(1, 3); d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 255, 255, r.randint(80, 200)))
    # retro sun with stripes
    sun = Image.new("RGBA", (640, 640), (0, 0, 0, 0)); sd = ImageDraw.Draw(sun)
    for i in range(320):
        k = i / 320
        col = (255, int(230 - 130 * k), int(80 + 60 * k), 255)
        sd.line([(0, i * 2), (640, i * 2)], fill=col, width=2)
    mask = Image.new("L", (640, 640), 0); md = ImageDraw.Draw(mask); md.ellipse((0, 0, 640, 640), fill=255)
    for j, y in enumerate(range(360, 640, 44)):
        md.rectangle((0, y, 640, y + 6 + j * 3), fill=0)
    sun.putalpha(mask)
    bg.alpha_composite(sun, (W // 2 - 320, 1260 - 560))
    # skyline
    x = -10
    while x < W:
        w = r.randint(50, 120); h = r.randint(90, 330)
        d.rectangle((x, 1260 - h, x + w, 1260), fill=(40, 10, 70))
        for wy in range(1260 - h + 18, 1250, 30):
            for wx in range(x + 10, x + w - 10, 22):
                if r.random() < .35: d.rectangle((wx, wy, wx + 8, wy + 12), fill=r.choice([(60, 230, 255, 200), (255, 90, 190, 200), (255, 220, 120, 180)]))
        x += w + r.randint(4, 18)
    # palm trees
    for base_x, lean in ((90, 1), (990, -1)):
        pts = [(base_x + lean * (i * 2.2) ** 1.25, 1300 - i * 18) for i in range(32)]
        d.line(pts, fill=(25, 5, 45), width=26, joint="curve")
        tx, ty = pts[-1]
        for k in range(7):
            ang = -math.pi / 2 + (k - 3) * .5
            ex, ey = tx + 210 * math.cos(ang) * (1 if k != 3 else .2), ty + 120 * math.sin(ang) + 120
            mx, my = (tx + ex) / 2, min(ty, ey) - 50
            d.polygon([(tx, ty), (mx, my), (ex, ey), (mx, my + 34)], fill=(25, 5, 45))
    # horizon glow line
    d.rectangle((0, 1256, W, 1264), fill=(255, 90, 190, 230))
    return bg


def neon_ground(t):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    hy, vx = 1262, W / 2
    for i in range(-14, 15):
        d.line([(vx, hy), (vx + i * 160, H)], fill=(255, 60, 170, 150), width=3)
    off = (t * .8) % 1
    for k in range(14):
        p = ((k + off) / 14) ** 2
        y = hy + p * (H - hy)
        d.line([(0, y), (W, y)], fill=(255, 60, 170, int(60 + 150 * p)), width=3)
    return ov


SKIT_SCENES = {"title5": sk_title5, "stage": sk_stage, "comment5": sk_comment5, "coldopen": sk_coldopen}
SKIT_SCENES.update(GAME_SCENES)


# ---------------------------------------------------------------- audio
def bandnoise(n, lo, hi, seed=0):
    b, a = butter(2, [lo / (SR / 2), hi / (SR / 2)], btype="band")
    return lfilter(b, a, np.random.default_rng(seed).standard_normal(n))


def sfx(kind):
    t = np.arange(int(SR * {"whoosh": .45, "pop": .1, "ding": .5, "buzz": .25, "thud": .3}[kind])) / SR
    if kind == "whoosh":
        env = np.minimum(t / .12, 1) * np.exp(-np.maximum(t - .12, 0) * 9)
        return 0.5 * bandnoise(len(t), 500, 4000, 1) * env
    if kind == "pop":
        f = 900 - 6000 * t
        return 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 35)
    if kind == "ding":
        return 0.35 * (np.sin(2 * np.pi * 1320 * t) + .4 * np.sin(2 * np.pi * 2640 * t)) * np.exp(-t * 9)
    if kind == "buzz":
        return 0.18 * np.sign(np.sin(2 * np.pi * 140 * t)) * np.exp(-t * 8)
    if kind == "thud":
        return 0.8 * np.sin(2 * np.pi * (90 - 120 * t) * t) * np.exp(-t * 14)


SCENE_SFX = {
    "hook": [(0.0, "whoosh"), (0.25, "pop")], "hook2": [(0.0, "pop"), (0.12, "pop"), (0.24, "pop"), (0.9, "ding")],
    "mass": [(0.0, "pop")], "space": [(0.0, "pop"), ("55%", "ding")],
    "yes": [(f"{4 + 27 * i}%", "pop") for i in range(3)] + [(f"{4 + 27 * i}%+0.25", "ding") for i in range(3)],
    "no": [(f"{4 + 27 * i}%", "pop") for i in range(3)] + [(f"{4 + 27 * i}%+0.25", "buzz") for i in range(3)],
    "states": [(0.0, "whoosh"), (0.35, "pop"), (0.7, "pop"), (1.05, "pop")],
    "solid": [(0.0, "pop")], "liquid": [(0.0, "pop")], "gas": [(0.0, "whoosh")],
    "exam": [("78%", "thud")], "save": [(0.0, "pop"), (0.2, "whoosh")], "next": [(0.0, "whoosh"), (0.5, "thud")],
    # skit graphics (looked up by line "gfx" first, then "scene")
    "coldopen": [(0.0, "buzz"), (0.22, "buzz"), (0.44, "buzz")],
    "title5": [(-0.3, "whoosh")] + [(0.5 + .15 * i, "pop") for i in range(5)], "title5_hold": [],
    "notify": [(0.15, "ding"), ("50%", "thud")], "notify_hold": [(0.0, "pop")],
    "panic": [(0.1, "buzz"), ("30%", "pop"), ("50%", "pop"), ("70%", "pop")],
    "": [(0.0, "whoosh"), (0.12, "pop")], "deal": [(0.0, "pop")], "deal_hold": [("35%", "thud")],
    "loading": [(0.0, "pop"), ("85%", "ding")],
    "reveal": [(0.0, "whoosh"), (0.65, "ding"), (0.7, "pop")], "flex": [(0.0, "ding")],
    "comment5": [(0.2 + .2 * i, "pop") for i in range(5)],
    "game_hype": [(0.0, "ding"), (0.15, "pop")], "game_hype_hold": [(0.5, "thud")],
    "speedo": [(0.0, "whoosh"), (0.9, "ding")], "speedo_hold": [(0.15, "pop")],
    "minimap": [(0.0, "pop")], "minimap_hold": [(0.15, "pop")],
    "lap": [(0.0, "whoosh")], "lap_hold": [], "lap_reveal": [(0.0, "thud")],
    "examcard": [("78%", "thud")], "comment_word": [(0.3, "pop"), (0.5, "ding")],
}


def when(spec, dur):
    if isinstance(spec, (int, float)): return spec
    base, _, add = spec.partition("+")
    v = dur * float(base[:-1]) / 100 if base.endswith("%") else float(base)
    return v + (float(add) if add else 0)


def music(n):
    out = np.zeros(n); beat = 60 / 104
    k = np.arange(int(SR * .2)) / SR
    kick = np.sin(2 * np.pi * (60 - 40 * k) * k) * np.exp(-k * 18)
    hat = bandnoise(int(SR * .04), 6000, 11000, 3) * np.exp(-np.arange(int(SR * .04)) / SR * 90)
    i = 0
    while True:
        s = int(i * beat * SR)
        if s >= n: break
        e = min(n, s + len(kick)); out[s:e] += 0.22 * kick[:e - s]
        h = int((i + .5) * beat * SR)
        if h < n:
            e = min(n, h + len(hat)); out[h:e] += 0.05 * hat[:e - h]
        i += 1
    return out


def build_audio(ep, models):
    kk = ren_voice.load(models)
    lead, gap, tail = ep.get("lead", 0.6), ep.get("gap", 0.28), ep.get("tail", 1.0)
    clips, starts, t = [], [], lead
    presets = {c: os.path.join(ROOT, v["voice"]) for c, v in ep.get("cast", {}).items() if v.get("voice")}
    for ln in ep["lines"]:
        a, _ = ren_voice.speak_preset(kk, ln["say"], presets.get(ln.get("speaker", "ren"), ren_voice.PRESET), ln.get("speed"), ep.get("voice_speed", 1.0))
        clips.append(a); starts.append(t); t += max(len(a) / SR, ep.get("min_line", 0)) + gap
    total = t - gap + tail
    n = int(total * SR)
    voice = np.zeros(n)
    for a, s in zip(clips, starts):
        i = int(s * SR); voice[i:i + len(a)] += a
    fx = np.zeros(n)
    for ln, s, a in zip(ep["lines"], starts, clips):
        dur = len(a) / SR
        for spec, kind in SCENE_SFX.get(ln.get("gfx"), SCENE_SFX.get(ln["scene"] + ("_reveal" if ln.get("reveal") else "_hold" if ln.get("hold") else ""), [])):
            i = max(0, int((s + when(spec, dur)) * SR)); clip = sfx(kind)
            if i < n: fx[i:i + len(clip)] += clip[:n - i]
        if ("speedlines" in ln.get("fx", []) or "punch" in ln.get("fx", [])) and s > 1:
            i = int(s * SR); clip = sfx("thud") * .5
            fx[i:i + len(clip)] += clip[:n - i]
    win = int(SR * .12)
    venv = np.convolve(np.abs(voice), np.ones(win) / win, mode="same")
    duck = 1 - .65 * np.clip(venv / (np.percentile(venv, 90) + 1e-6), 0, 1)
    mix = voice * 0.95 + (fx * 0.5 + music(n) * .8) * duck
    mix = mix / max(1e-6, np.abs(mix).max()) * 0.97
    # per-frame voice loudness (for talking bob / mouth flaps)
    nf = int(total * FPS)
    hop = SR // FPS
    env = np.array([np.sqrt(np.mean(voice[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(nf)])
    env = np.clip(env / (np.percentile(env, 95) + 1e-6), 0, 1)
    durs = [max(len(a) / SR, ep.get("min_line", 0)) for a in clips]
    return mix.astype(np.float32), starts, durs, total, env


# ---------------------------------------------------------------- visuals
POSE_FALLBACK = {"shock": ["glasses", "point"], "peace": ["smug"], "panic": ["nervous"], "pray": ["nervous"],
                 "happy": ["nervous"], "nervous": ["base"]}


def load_cast(ep):
    """{char: {pose: {"closed": img, "open": img?}}} from characters/cut/<char>_<pose>[_closed|_open].png"""
    import glob
    cut = os.path.join(ROOT, "characters", "cut")
    cast = {}
    for ch in cast_of(ep):
        poses = {}
        for f in sorted(glob.glob(os.path.join(cut, f"{ch}_*.png"))):
            name = os.path.basename(f)[len(ch) + 1:-4]
            state = "open" if name.endswith("_open") else "closed"
            pose = name.rsplit("_", 1)[0] if name.endswith(("_open", "_closed")) else name
            im = Image.open(f).convert("RGBA")
            k = REN_H / im.height
            poses.setdefault(pose, {})[state] = im.resize((int(im.width * k), REN_H), Image.LANCZOS)
        cast[ch] = {p: v for p, v in poses.items() if "closed" in v}
    return cast


def get_pose(poses, pose):
    for p in [pose] + POSE_FALLBACK.get(pose, []):
        if p in poses: return poses[p]
    return next(iter(poses.values()))


def listener_pose(ep, li, char):
    lines = ep["lines"]
    for l in reversed(lines[:li]):
        if l.get("speaker", "ren") == char: return l["pose"]
    for l in lines[li:]:
        if l.get("speaker", "ren") == char: return l["pose"]
    return "base"


_DIM = {}


def dimmed(img):
    if id(img) not in _DIM:
        from PIL import ImageEnhance
        rgb = ImageEnhance.Brightness(img.convert("RGB")).enhance(.8)
        rgb.putalpha(img.getchannel("A"))
        _DIM[id(img)] = rgb
    return _DIM[id(img)]


def background():
    g = np.linspace(0, 1, H)[:, None]
    top, bot = np.array([16, 10, 46]), np.array([70, 24, 120])
    arr = (top * (1 - g) + bot * g)[:, None, :].repeat(W, axis=1)
    bg = Image.fromarray(arr.reshape(H, W, 3).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(bg, "RGBA")
    for y in range(0, H, 46):
        for x in range((y // 46) % 2 * 23, W, 46):
            d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(255, 255, 255, 18))
    return bg


def rays(t):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    cx, cy = W / 2, 1450
    for i in range(14):
        a = i * 2 * math.pi / 14 + t * .15
        d.polygon([(cx, cy), (cx + 2600 * math.cos(a), cy + 2600 * math.sin(a)),
                   (cx + 2600 * math.cos(a + .11), cy + 2600 * math.sin(a + .11))], fill=(255, 255, 255, 14))
    return ov


def speedlines(alpha):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    r = random.Random(int(alpha * 1000))
    cx, cy = W / 2, 520
    for _ in range(90):
        a = r.random() * 2 * math.pi; r0 = r.uniform(430, 620); w = r.uniform(.004, .014)
        d.polygon([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)),
                   (cx + 2400 * math.cos(a - w), cy + 2400 * math.sin(a - w)),
                   (cx + 2400 * math.cos(a + w), cy + 2400 * math.sin(a + w))], fill=(255, 255, 255, int(200 * alpha)))
    return ov


def caption_words(cap):
    out, hl = [], False
    for tok in cap.replace("*", " * ").split():
        if tok == "*": hl = not hl; continue
        out.append((tok, hl))
    return out


def draw_caption(d, cap, t, dur, cy=CAP_Y):
    words = caption_words(cap)
    f = F_black(66); space = d.textlength(" ", font=f)
    lines, cur, cw = [], [], 0
    for w, hl in words:
        ww = d.textlength(w, font=f)
        if cur and cw + space + ww > 960:
            lines.append((cur, cw)); cur, cw = [], 0
        cur.append((w, hl, ww)); cw += (space if len(cur) > 1 else 0) + ww
    lines.append((cur, cw))
    nchar = sum(len(w) + 1 for w, _ in words); seen = 0
    y = cy - (len(lines) - 1) * 42
    for ln, lw in lines:
        x = W / 2 - lw / 2
        for w, hl, ww in ln:
            tw = dur * .8 * seen / nchar; seen += len(w) + 1
            if t >= tw:
                p = clamp((t - tw) / .12)
                fs = 66 * (1 + .35 * (1 - p))
                text(d, (x + ww / 2, y), w, F_black(fs), YELLOW if hl else WHITE, 9, BLACK)
            x += ww + space
        y += 84


# ---------------------------------------------------------------- Ren blocking (movement)
# spot = (x centre, bottom y, scale, rotation deg)
SPOTS = {
    "C": (540, 1960, 1.0, 0), "R": (790, 1990, .82, -4), "L": (290, 1990, .82, 4),
    "CU": (540, 2430, 1.62, 0), "CUL": (610, 2300, 1.42, -7), "CUR": (470, 2300, 1.42, 7),
    # two-character shots: S = speaking (forward), L = listening (back, smaller)
    "RS": (750, 1990, .86, -3), "RL": (820, 2040, .70, -2),
    "LS": (330, 1990, .86, 3), "LL": (260, 2040, .70, 2),
}
HOME = {"ren": ("RS", "RL"), "mika": ("LS", "LL")}   # (speaking spot, listening spot)
# scene -> (spot, entrance, action while talking)
BLOCKING = {
    "hook": ("C", "dash", ""), "hook2": ("CU", "zoom", "lean"), "mass": ("R", "hop", ""),
    "space": ("L", "hop", ""), "yes": ("C", "hop", "hops"), "no": ("CUL", "zoom", ""),
    "states": ("C", "jump", ""), "solid": ("R", "hop", "wiggle"), "liquid": ("L", "hop", "sway"),
    "gas": ("C", "hop", "zip"), "exam": ("CUR", "slide", ""), "save": ("C", "jump", "pulse"),
    "next": ("C", "hop", "wave"),
}
ENTER = .42  # seconds an entrance takes


def cast_of(ep):
    return list(ep.get("cast", {"ren": {}}).keys())


def spot_for(ep, i, char):
    """(spot, entrance, action) for `char` on line i, or None when off screen."""
    ln = ep["lines"][i]
    multi = len(cast_of(ep)) > 1
    if ln.get("speaker", "ren") == char:
        if ln.get("move"): return tuple((ln["move"] + ["", "", ""])[:3])
        return (HOME[char][0], "hop", "") if multi else BLOCKING.get(ln["scene"], ("C", "hop", ""))
    if multi and any(l.get("speaker", "ren") == char for l in ep["lines"][:i + 1]):
        return (HOME[char][1], "hop", "")
    return None


def ren_state(ep, li, lt, dur, char="ren"):
    """A character's (x, bottom, scale, rot, squash) on line li at lt seconds into it (None = off screen)."""
    cur = spot_for(ep, li, char)
    if cur is None: return None
    spot, enter, act = cur
    prev = spot_for(ep, li - 1, char) if li else None
    multi = len(cast_of(ep)) > 1
    if multi and prev is not None and prev[0] == spot and enter == "hop":
        enter = "stay"
    if multi and prev is None and li > 0:
        enter = "enter_side"
    x1, b1, s1, r1 = SPOTS[spot]
    x0, b0, s0, r0 = SPOTS[prev[0] if prev else "C"]
    q = clamp(lt / ENTER)
    if enter == "stay":
        x0, b0, s0, r0 = x1, b1, s1, r1
        p = 1.0
    elif enter == "enter_side":
        x0, b0, s0, r0 = (-450 if x1 < W / 2 else W + 450), b1, s1, 0
        p = ease_out(q)
    elif enter == "dash":
        x0, b0, s0, r0 = 1600, b1, s1, -15
        p = ease_out(q)
    elif enter == "jump":
        x0, b0, s0, r0 = x1, 3000, s1, 0
        p = ease_back(q)
    elif enter == "slide":
        x0, b0, s0, r0 = -500, b1, s1, 20
        p = ease_out(q)
    elif enter == "zoom":
        p = ease_out(clamp(lt / .28))
    else:  # hop
        p = ease_out(q)
    x = x0 + (x1 - x0) * p
    b = b0 + (b1 - b0) * p
    s = s0 + (s1 - s0) * p
    r = r0 + (r1 - r0) * p
    sq = 0.0
    if enter == "hop" and q < 1:
        b -= 170 * math.sin(math.pi * q)
    if enter in ("hop", "jump") and ENTER <= lt < ENTER + .16:   # landing squash
        sq = .08 * math.sin(math.pi * (lt - ENTER) / .16)
    # actions while talking
    if act == "hops":
        for i in range(3):
            h = (lt - (dur * (.04 + .27 * i) + .25)) / .3
            if 0 <= h <= 1: b -= 95 * math.sin(math.pi * h)
            if 1 < h <= 1.5: sq = max(sq, .06 * math.sin(math.pi * (h - 1) / .5))
    elif act == "wiggle": r += 3.5 * math.sin(lt * 12)
    elif act == "sway": x += 55 * math.sin(lt * 2.6); r += 4 * math.cos(lt * 2.6)
    elif act == "zip" and lt > ENTER:
        k = lt - ENTER
        x += 190 * math.sin(k * 3.4); r += -8 * math.cos(k * 3.4); s *= .92
    elif act == "pulse" and lt > ENTER: s *= 1 + .04 * math.sin(lt * 8)
    elif act == "wave": r += 5 * math.sin(lt * 5)
    elif act == "lean": r += 4 * math.sin(lt * 2); x += 25 * math.sin(lt * 1.5)
    return x, b, s, r, sq


CHAR_SCALE = {"mika": .85}   # Mika's art is framed tighter than Ren's


def sized(st, ch):
    if st is None: return None
    x, b, s, r, sq = st
    return x, b, s * CHAR_SCALE.get(ch, 1.0), r, sq


def draw_ren(frame, img, st, sm, t, ghost=None):
    x, b, s, r, sq = st
    r += 1.3 * math.sin(t * 1.7)                     # idle sway
    b += 6 * math.sin(t * 2.3) - 12 * sm             # breathing + talking bob
    s *= 1 + .015 * sm
    sx, sy = s * (1 + sq * .7), s * (1 - sq)
    im = img.resize((max(1, int(img.width * sx)), max(1, int(img.height * sy))), Image.BILINEAR)
    if abs(r) > .3:
        im = im.rotate(r, resample=Image.BICUBIC, expand=True)
    if ghost:
        col, a = ghost
        sil = Image.new("RGBA", im.size, (*col, 0))
        sil.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
        im = sil
    hgt = img.height * sy
    frame.alpha_composite(im, (int(x - im.width / 2), int(b - hgt / 2 - im.height / 2)))


def render(ep_path, out_mp4, stills=False):
    ep = json.load(open(ep_path, encoding="utf-8"))
    models = os.path.join(ROOT, "models")
    audio, starts, durs, total, env = build_audio(ep, models)
    wav = os.path.splitext(out_mp4)[0] + ".wav"
    sf.write(wav, audio, SR)
    neon = ep.get("bg") == "neon"
    cast, bg = load_cast(ep), (background_neon() if neon else background())
    nf = len(env)
    if UNTIL: nf = min(nf, int(UNTIL * FPS))
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    proc = None
    if not stills:
        proc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                                 "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                                 "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_mp4], stdin=subprocess.PIPE)
    still_times = {s + d * .85 for s, d in zip(starts, durs)} | {s + .14 for s in starts}
    still_frames = {int(x * FPS) for x in still_times}
    sm, prev_pose, pose_t = 0.0, None, 0.0
    for fi in range(nf):
        if stills and fi not in still_frames: continue
        t = fi / FPS
        li = max([i for i, s in enumerate(starts) if s <= t] or [0])
        ln, lt, dur = ep["lines"][li], t - starts[li], durs[li]
        fxs = ln.get("fx", [])
        sm = .55 * sm + .45 * env[fi] if fi < len(env) else 0
        frame = bg.copy()
        frame.alpha_composite(neon_ground(t) if neon else rays(t))
        if "speedlines" in fxs and lt < .7:
            frame.alpha_composite(speedlines(1 - lt / .7))
        d = ImageDraw.Draw(frame, "RGBA")
        # header + progress
        text(d, (W / 2, 72), "REN SENSEI", F_title(56), YELLOW, 5, BLACK)
        text(d, (W / 2, 118), ep["class"].upper(), F_bold(24), (220, 220, 255))
        d.rectangle((0, 0, W, 14), fill=(255, 255, 255, 50)); d.rectangle((0, 0, int(W * t / total), 14), fill=YELLOW)
        # lesson card
        rrect(d, (PANEL[0] + 10, PANEL[1] + 14, PANEL[2] + 10, PANEL[3] + 14), 40, (0, 0, 0, 90))
        rrect(d, PANEL, 40, (255, 255, 255, 245), (*INK, 255), 6)
        scene(d, frame, ln["scene"], lt, dur, ep, ln)
        # characters: listener(s) first (behind, dimmed), speaker on top
        spk = ln.get("speaker", "ren")
        talking = sm > .28 and lt < dur
        multi = len(cast_of(ep)) > 1
        order = sorted(cast_of(ep), key=lambda c: c == spk)
        for ch in order:
            if not cast.get(ch): continue                    # no art yet for this character
            st = sized(ren_state(ep, li, lt, dur, ch), ch)
            if st is None: continue
            speaking = ch == spk
            imgs = get_pose(cast[ch], ln["pose"] if speaking else listener_pose(ep, li, ch))
            ren = imgs.get("open") if (speaking and talking and "open" in imgs and (fi // 3) % 2 == 0) else imgs["closed"]
            if multi and not speaking: ren = dimmed(ren)
            amp = sm if speaking else 0.0
            tt = t + (0 if ch == "ren" else 1.9)            # de-sync idle sway between characters
            trail = []
            for k in (1, 2, 3):
                pt = lt - .04 * k
                if pt < 0: break
                trail.append(sized(ren_state(ep, li, pt, dur, ch), ch))
            if trail and trail[0] and (abs(trail[0][0] - st[0]) + abs(trail[0][1] - st[1]) > 16 or abs(trail[0][2] - st[2]) > .025):
                for k, gs in reversed(list(enumerate(trail))):
                    if gs: draw_ren(frame, ren, gs, amp, tt, ghost=((90, 230, 255) if k % 2 == 0 else (255, 90, 200), .42 - .12 * k))
            draw_ren(frame, ren, st, amp, tt)
        if multi:   # speaker name tag above the caption
            nm = ep["cast"][spk].get("name", spk.upper())
            colr = {"ren": (YELLOW, INK), "mika": ((255, 110, 170), WHITE)}.get(spk, (WHITE, INK))
            tw = d.textlength(nm, font=F_title(46))
            rrect(d, (W / 2 - tw / 2 - 26, 831, W / 2 + tw / 2 + 26, 879), 24, colr[0], BLACK, 4)
            text(d, (W / 2, 856), nm, F_title(44), colr[1])
        draw_caption(d, ln["caption"], lt, dur, cy=968 if multi else CAP_Y)
        # FX
        if "flash" in fxs and lt < .2:
            frame.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(210 * (1 - lt / .2)))))
        out = frame.convert("RGB")
        if "punch" in fxs and lt < .3:
            z = 1 + .08 * (1 - lt / .3) ** 2
            big = out.resize((int(W * z), int(H * z)), Image.BILINEAR)
            ox, oy = (big.width - W) // 2, (big.height - H) // 3
            out = big.crop((ox, oy, ox + W, oy + H))
        if "shake" in fxs and lt < dur:
            a = 14 * (1 - lt / dur)
            out = out.transform((W, H), Image.AFFINE, (1, 0, random.uniform(-a, a), 0, 1, random.uniform(-a, a)), fillcolor=(16, 10, 46))
        if stills:
            out.save(os.path.join(os.path.dirname(out_mp4), f"still_{fi:04d}_{ln['scene']}.png"))
        else:
            proc.stdin.write(out.tobytes())
        if fi % 150 == 0:
            print(f"frame {fi}/{nf}", flush=True)
    if proc:
        proc.stdin.close(); proc.wait()
        print("wrote", out_mp4, round(total, 1), "s")


UNTIL = next((float(a.split("=")[1]) for a in sys.argv if a.startswith("--until=")), None)

if __name__ == "__main__":
    render(sys.argv[1], sys.argv[2], stills="--stills" in sys.argv)
