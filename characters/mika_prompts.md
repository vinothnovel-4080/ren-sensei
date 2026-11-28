# Mika: Ren's student (original character)

**Role:** energetic, dramatic, a little nervous student; Ren teases her but always backs her up.
**Look:** about 15, short chestnut-brown bob with a small yellow star hair clip, big bright green eyes,
navy school blazer, light-blue shirt, loose red striped tie, one backpack strap on her shoulder.
Same art style as Ren (clean cel shading, bold outlines, plain light-grey background).

## Generation plan (FLUX on Hugging Face, free daily allowance)
1. Design (FLUX.1-schnell, text-to-image), then build every pose from a closed-mouth base with FLUX.1-Kontext,
   exactly like Ren (`tools/gen_pose.py`).
2. Poses needed for the 5-stages skit (file -> description):
   - mika_nervous.png: nervous smile, hands clutching a sheet of paper
   - mika_panic.png: hands on cheeks, eyes wide, screaming open mouth
   - mika_pray.png: hands pressed together, eyes shut, begging
   - mika_happy.png: jumping-for-joy grin, both fists up

**Design prompt:** Original anime-style character, clean cel shading, bold dark outlines, vibrant colours.
Mika: energetic 15-year-old school student girl, short chestnut-brown bob haircut with a small yellow star hair clip,
big bright green eyes, navy school blazer, light-blue shirt, loose red striped tie, one backpack strap on her shoulder.
Half-body shot from head to waist, centred, facing the viewer. Plain solid light-grey background, no text, no watermark.
