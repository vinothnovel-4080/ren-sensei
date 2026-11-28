# Make a perfectly aligned "open" image: copy only the mouth area from the AI's open-mouth image onto the
# closed image with a soft-edged mask, so the rest of the character never jitters during lip flaps.
# usage: mouth_patch.py <closed.png> <open_raw.png> <out_open.png> [x0 y0 x1 y1 window as fractions]
import sys
import numpy as np
from PIL import Image, ImageFilter

closed, raw, out = sys.argv[1:4]
win = [float(v) for v in sys.argv[4:8]] if len(sys.argv) >= 8 else [.44, .26, .60, .42]
a = Image.open(closed).convert("RGB"); b = Image.open(raw).convert("RGB").resize(a.size)
A = np.asarray(a, float); B = np.asarray(b, float)
H, W = A.shape[:2]
x0, y0, x1, y1 = int(win[0] * W), int(win[1] * H), int(win[2] * W), int(win[3] * H)
d = np.abs(A - B).mean(axis=2)[y0:y1, x0:x1] > 55
ys, xs = np.nonzero(d)
if len(xs) < 30:
    sys.exit("no mouth change found in window")
# keep the dense core of the change (the mouth), ignore scattered noise
cx, cy = np.median(xs), np.median(ys)
keep = (np.abs(xs - cx) < 45) & (np.abs(ys - cy) < 30)
xs, ys = xs[keep], ys[keep]
bx0, bx1, by0, by1 = max(x0, xs.min() + x0 - 8), min(x1, xs.max() + x0 + 8), max(y0, ys.min() + y0 - 6), min(y1, ys.max() + y0 + 6)
mask = Image.new("L", a.size, 0)
from PIL import ImageDraw
ImageDraw.Draw(mask).ellipse((bx0, by0, bx1, by1), fill=255)
mask = mask.filter(ImageFilter.GaussianBlur(4))
Image.composite(b, a, mask).save(out)
print("patched", out, "mouth box", (bx0, by0, bx1, by1))
