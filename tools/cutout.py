# Cut Ren out of the plain background of each pose (rembg, isnet-anime model) -> characters/cut/<name>.png (RGBA)
import sys, os, glob
from PIL import Image
from rembg import remove, new_session
src = sys.argv[1] if len(sys.argv) > 1 else "characters"
dst = os.path.join(src, "cut"); os.makedirs(dst, exist_ok=True)
sess = new_session("isnet-anime")
for f in sorted(glob.glob(os.path.join(src, "*_*.png"))):
    name = os.path.basename(f)
    if name.endswith("_reference.png") or name.startswith("mika_design"):
        continue
    out = remove(Image.open(f).convert("RGB"), session=sess, post_process_mask=True)
    bbox = out.getbbox(); out = out.crop(bbox)
    out.save(os.path.join(dst, name)); print("cut", name, out.size)
