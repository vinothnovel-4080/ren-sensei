# Reel cover (1080x1920) from an episode's "cover" block. Key content stays inside the centre
# 1080x1440 area so it survives Instagram's profile-grid crop.
# usage: make_cover.py <episode.json> <out.png>
import json, math, os, sys
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from render_episode import F_title, F_black, F_bold, YELLOW, WHITE, BLACK, INK, RED, background_neon  # noqa: E402

W, H = 1080, 1920


def cut(name):
    return Image.open(os.path.join(ROOT, "characters", "cut", name + ".png")).convert("RGBA")


def fit_h(im, h):
    return im.resize((int(im.width * h / im.height), h), Image.LANCZOS)


def outline(im, px, col):
    a = im.getchannel("A").filter(ImageFilter.MaxFilter(px * 2 + 1))
    o = Image.new("RGBA", im.size, (*col, 0)); o.putalpha(a)
    o.alpha_composite(im); return o


def burst(d, cx, cy, r0, r1, n, fill):
    pts = []
    for i in range(n * 2):
        a = i * math.pi / n
        r = r1 if i % 2 == 0 else r0
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(pts, fill=fill, outline=BLACK, width=6)


def text_rot(img, xy, s, font, fill, stroke, rot):
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = tmp.textbbox((0, 0), s, font=font, stroke_width=stroke)
    im = Image.new("RGBA", (r - l + 20, b - t + 20), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10 - l, 10 - t), s, font=font, fill=fill, stroke_width=stroke, stroke_fill=BLACK)
    im = im.rotate(rot, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(im, (int(xy[0] - im.width / 2), int(xy[1] - im.height / 2)))


def fit_font(maker, s, size, maxw, stroke):
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    while size > 30:
        l, t, r, b = tmp.textbbox((0, 0), s, font=maker(size), stroke_width=stroke)
        if r - l <= maxw: break
        size -= 6
    return maker(size)


def make(ep_path, out):
    ep = json.load(open(ep_path, encoding="utf-8")); c = ep["cover"]
    img = Image.new("RGBA", (W, H), (20, 10, 50, 255)); d = ImageDraw.Draw(img, "RGBA")
    # radial rays behind the hero
    cx, cy = c.get("hero_x", 470), 1000
    for i in range(24):
        a = i * 2 * math.pi / 24
        col = (255, 70, 90, 255) if i % 2 == 0 else (255, 150, 40, 255)
        d.polygon([(cx, cy), (cx + 2600 * math.cos(a), cy + 2600 * math.sin(a)),
                   (cx + 2600 * math.cos(a + .13), cy + 2600 * math.sin(a + .13))], fill=col)
    vign = Image.new("L", (W, H), 0); ImageDraw.Draw(vign).ellipse((-500, -250, W + 500, H + 250), fill=255)
    vign = vign.filter(ImageFilter.GaussianBlur(160))
    dark = Image.new("RGBA", (W, H), (20, 10, 50, 255)); img = Image.composite(img, dark, vign)
    if ep.get("bg") == "neon":
        img = background_neon()
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(0, H, 40):
        for x in range((y // 40) % 2 * 20, W, 40):
            d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(255, 255, 255, 28))
    # side character (smaller, right) then hero (big, left/centre)
    side = outline(fit_h(cut(c["side"]), c.get("side_h", 820)), 8, WHITE)
    img.alpha_composite(side, (W - side.width + 120, 1640 - side.height + 60))
    hero = outline(fit_h(cut(c["hero"]), c.get("hero_h", 1080)), 10, WHITE)
    img.alpha_composite(hero, (cx - hero.width // 2, 1660 - hero.height + 40))
    fade = Image.new("RGBA", (W, H), (0, 0, 0, 0)); fd = ImageDraw.Draw(fade)
    for y in range(1560, H):
        fd.line([(0, y), (W, y)], fill=(16, 8, 40, int(255 * min(1, (y - 1560) / 160))))
    img.alpha_composite(fade)
    d = ImageDraw.Draw(img, "RGBA")
    # speech burst near the hero's head
    bx, by = c.get("bubble_xy", (800, 760)); br = c.get("bubble_r", 200)
    burst(d, bx, by, br * .7, br, 12, YELLOW)
    lines = c["bubble"].split("\n"); fs = int(44 * br / 200)
    for k, line in enumerate(lines):
        d.text((bx, by - (len(lines) - 1) * fs * .6 + k * fs * 1.2), line, font=F_black(fs), fill=INK, anchor="mm")
    # brand chip + title
    d.rounded_rectangle((W / 2 - 170, 300, W / 2 + 170, 360), 30, fill=YELLOW, outline=BLACK, width=5)
    d.text((W / 2, 331), "REN SENSEI", font=F_title(48), fill=INK, anchor="mm")
    text_rot(img, (W / 2, 470), c["main"], fit_font(F_title, c["main"], 210, 960, 14), YELLOW, 14, 4)
    text_rot(img, (W / 2, 600), c["sub"], fit_font(F_black, c["sub"], 54, 960, 9), WHITE, 9, 4)
    # bottom banner
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(30, 1460), (W - 30, 1430), (W - 50, 1590), (50, 1610)], fill=RED, outline=BLACK)
    d.line([(30, 1460), (W - 30, 1430), (W - 50, 1590), (50, 1610), (30, 1460)], fill=BLACK, width=8)
    text_rot(img, (W / 2, 1522), c["banner"], fit_font(F_title, c["banner"], 98, 940, 8), WHITE, 8, 1.5)
    if c.get("footer"):
        d = ImageDraw.Draw(img, "RGBA")
        d.text((W / 2, 1770), c["footer"], font=F_black(46), fill=YELLOW, anchor="mm", stroke_width=4, stroke_fill=BLACK)
    img.convert("RGB").save(out, quality=95)
    print("wrote", out)


if __name__ == "__main__":
    make(sys.argv[1], sys.argv[2])
