# Ren Sensei: anime-style teacher reels

A separate project from Puzzle Twister. **Ren Sensei**, an original anime-style teacher, explains
one school concept in 30-45 seconds with clean, exam-ready graphics, ending with
"Save this for your test" and a teaser for the next lesson.

![Ren Sensei](characters/ren_reference.png)

## Ren Sensei
- **Look:** tall young teacher (about 26), jet-black messy hair, sharp amber eyes, thin rectangular
  black glasses, small black stud earring, long dark-navy coat with rolled sleeves, white shirt,
  red fringed scarf, black watch on his left wrist.
- **Personality:** laid-back, cocky and playful. Calls himself "the strongest teacher alive",
  makes hard topics look effortless, teases students but always has their back.
- **Catchphrases (original):** "Relax. This one's easy... for me." · "Class dismissed. Save this before your test."
- **Voice:** a saved Kokoro male voice (to be chosen from samples).

He is an original character: we own him and can build the brand around him. We never use
existing anime characters, names, art, logos or music.

## Format (from the reference style)
1. **Hook (0-3 s):** Ren with a bold question ("What even IS matter?") and anime energy: zoom, flash, speed lines.
2. **Explain (3-30 s):** one concept with 2-3 visual analogies (scales, grids, diagrams) while Ren switches poses.
3. **Exam card:** the definition written the way exams want it.
4. **Close:** "Save this before your test" + teaser for the next class + follow.

## How each reel is made (free, runs on GitHub)
1. **Pose sheet (once):** 8 images of Ren in the same style (prompts in `characters/prompts.md`).
2. **Script:** `episodes/epNN_*.json`: lines, pose per line, graphics per line.
3. **Voice:** saved voice reads the script.
4. **Render:** pose switching on cue, mouth flaps with the voice (open/closed images), bounce,
   zooms, speed lines, flashes, plus the lesson graphics.
5. **Output:** vertical reel + cover + caption, previewed before anything is posted.

## Episode ideas (Class 8-10, exam-friendly)
1. What is Matter? (mass + space, 3 states)
2. Speed vs velocity
3. Photosynthesis in 30 seconds
4. Why is the sky blue?
5. Atoms, molecules, compounds
6. Pythagoras theorem with pizza
7. Mass vs weight
8. Acids and bases

## Status
- [x] Character design: Ren Sensei (`characters/ren_reference.png`)
- [x] Pose sheet: Ren explain/point (+open mouths), smug, glasses; Mika nervous/panic/happy. Night 2 queued: Ren shock/peace, Mika pray, more open mouths (`tools/night_batch.py`)
- [x] Ren's voice: Kokoro blend 60% am_puck + 40% am_fenrir, +2 semitones, speed 1.12 (`characters/ren_voice.json`, `tools/ren_voice.py`)
- [x] Episode 1 "What is Matter?" + skit sk01 "5 Stages of Opening Your Exam Result" (Ren + Mika), cover + post kit
- [ ] Decide where it posts (Puzzle Twister account or a new one)
