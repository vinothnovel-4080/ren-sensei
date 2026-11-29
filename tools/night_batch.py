# Generate the next character images on the free Hugging Face ZeroGPU allowance, in priority order.
# Skips images that already exist; stops when the daily allowance runs out. Results go to
# characters/incoming/ for review (nothing in characters/ is overwritten).
#
# usage: night_batch.py [--dry-run]
import os, sys, time, datetime, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = os.path.join(ROOT, "characters")
IN = os.path.join(CH, "incoming")
LOG = os.path.join(ROOT, "out", "night_batch.log")
os.makedirs(IN, exist_ok=True); os.makedirs(os.path.dirname(LOG), exist_ok=True)

KEEP_REN = ("Keep exactly the same character, face, messy black hair, amber eyes, thin rectangular black glasses, "
            "stud earring, dark-navy coat with rolled sleeves, white shirt, red fringed scarf, black watch, framing, "
            "anime cel-shaded art style and plain light-grey background.")
KEEP_MIKA = ("Keep exactly the same girl, face, short chestnut-brown bob, yellow star hair clip, green eyes, navy blazer, "
             "light-blue shirt, red striped tie, backpack strap, framing, anime cel-shaded art style and plain light-grey background.")
MIKA = ("Original anime-style character, clean cel shading, bold dark outlines, vibrant colours, modern anime key visual style. "
        "Mika: energetic 15-year-old school student girl, short chestnut-brown bob haircut with a small yellow star hair clip, "
        "big bright green eyes, navy school blazer, light-blue shirt, loose red striped tie, one backpack strap on her shoulder. "
        "Half-body shot from head to waist, centred, facing the viewer, nervous hopeful smile, mouth closed. "
        "Plain solid light-grey background, no text, no watermark.")
OPEN = "Edit only the mouth: open it as if in the middle of saying a word, a clear open talking mouth. Change nothing else in the image."

# (output name, kind, input, seed, prompt) -- in priority order
JOBS = [
    # night 2 (2026-11-29)
    ("ren_shock.png", "kontext", os.path.join(CH, "ren_base_closed.png"), 7,
     "Change his pose: eyebrows raised high, eyes wide, surprised open mouth, one hand raised in mock shock, comedic anime surprise. " + KEEP_REN),
    ("ren_peace.png", "kontext", os.path.join(CH, "ren_base_closed.png"), 7,
     "Change his pose: big confident grin, giving a peace sign with one hand toward the viewer. " + KEEP_REN),
    ("mika_pray.png", "kontext", os.path.join(CH, "mika_reference.png"), 7,
     "Change her pose: hands pressed together in front of her chest, eyes squeezed shut, begging, mouth closed. " + KEEP_MIKA),
    ("mika_nervous_open_raw.png", "kontext", os.path.join(CH, "mika_nervous.png"), 7, OPEN),
    ("ren_glasses_open_raw.png", "kontext", os.path.join(CH, "ren_glasses.png"), 7, OPEN),
    ("ren_smug_open_raw.png", "kontext", os.path.join(CH, "ren_smug.png"), 7, OPEN),
    # game-mode extras (only if allowance is left)
    ("ren_sunglasses.png", "kontext", os.path.join(CH, "ren_base_closed.png"), 7,
     "Change his pose: dark sunglasses pushed up on his head, cool confident grin, one thumb pointing at himself. " + KEEP_REN),
    ("mika_controller.png", "kontext", os.path.join(CH, "mika_reference.png"), 7,
     "Change her pose: holding a generic black game controller with both hands, excited open-mouth grin, leaning forward. " + KEEP_MIKA),
    # night 1 (done 2026-11-28; skipped when the files exist)
    ("ren_explain_open.png", "kontext", os.path.join(CH, "ren_explain_closed.png"), 7, OPEN),
    ("ren_point_open.png", "kontext", os.path.join(CH, "ren_point_closed.png"), 7, OPEN),
    ("mika_design_a.png", "t2i", None, 21, MIKA),
    ("mika_design_b.png", "t2i", None, 42, MIKA),
    ("mika_nervous.png", "kontext", os.path.join(IN, "mika_design_a.png"), 7,
     "Change her pose: nervous smile, both hands clutching a sheet of paper at chest height, mouth closed. " + KEEP_MIKA),
    ("mika_panic.png", "kontext", os.path.join(IN, "mika_design_a.png"), 7,
     "Change her pose: both hands on her cheeks, eyes wide in panic, screaming open mouth, comedic anime panic. " + KEEP_MIKA),
    ("mika_happy.png", "kontext", os.path.join(IN, "mika_design_a.png"), 7,
     "Change her pose: jumping for joy, both fists raised, huge happy open-mouth grin. " + KEEP_MIKA),
]


def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")


def run(kind, inp, out, seed, prompt):
    from huggingface_hub import get_token
    from gradio_client import Client, handle_file
    from PIL import Image
    tok = get_token()
    if kind == "t2i":
        c = Client("black-forest-labs/FLUX.1-schnell", verbose=False, token=tok)
        res, s = c.predict(prompt, seed, False, 1136, 912, 4, api_name="/infer")
    else:
        c = Client("black-forest-labs/FLUX.1-Kontext-Dev", verbose=False, token=tok)
        res, s = c.predict(handle_file(inp), prompt, seed, False, 2.5, 28, api_name="/infer")
    path = res["path"] if isinstance(res, dict) else res
    Image.open(path).convert("RGB").save(out, "PNG")


def main(dry):
    log(f"night batch start (dry_run={dry})")
    for name, kind, inp, seed, prompt in JOBS:
        out = os.path.join(IN, name)
        if os.path.exists(out) or os.path.exists(os.path.join(CH, name)):
            log(f"skip {name} (exists)"); continue
        if inp and not os.path.exists(inp):
            log(f"skip {name} (input missing: {os.path.basename(inp)})"); continue
        if dry:
            log(f"would make {name} via {kind}"); continue
        for attempt in (1, 2):
            t = time.time()
            try:
                run(kind, inp, out, seed, prompt)
                log(f"made {name} in {time.time() - t:.0f}s"); break
            except Exception as e:
                msg = str(e)
                if "quota" in msg.lower() or "runs limit" in msg.lower():
                    log(f"allowance used up at {name}: {msg[:160]}"); log("night batch stop"); return
                log(f"error on {name} (attempt {attempt}): {msg[:200]}")
                if attempt == 2: log(traceback.format_exc()[-400:])
                time.sleep(20)
    log("night batch done")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
