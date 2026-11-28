# Ren Sensei's voice: Kokoro voice (optionally a blend) + pitch shift for a brighter anime feel.
#
# Pitch shift trick (no extra tools): render with Kokoro slightly slower, then resample
# so playback is faster by `k`. That raises pitch by k and restores the target speed.
#
# usage:
#   ren_voice.py <models_dir> <out.wav> "<text>"   speak a line with Ren's saved preset
#   ren_voice.py <models_dir> <out_dir>            render the A-F test variants
import os, sys
from fractions import Fraction
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from kokoro_onnx import Kokoro


def load(models):
    return Kokoro(os.path.join(models, "kokoro-v1.0.onnx"), os.path.join(models, "voices-v1.0.bin"))


def style(kokoro, blend):
    """blend = {"am_puck": 0.7, "am_fenrir": 0.3}"""
    total = sum(blend.values())
    return sum(kokoro.get_voice_style(v) * (w / total) for v, w in blend.items())


def speak(kokoro, text, blend, speed=1.1, semitones=2.0):
    k = 2 ** (semitones / 12)  # pitch factor
    samples, sr = kokoro.create(text, voice=style(kokoro, blend), speed=speed / k, lang="en-us")
    frac = Fraction(k).limit_denominator(100)  # play k times faster = higher pitch, shorter
    out = resample_poly(samples, frac.denominator, frac.numerator)
    out = out / max(1e-6, np.abs(out).max()) * 0.95
    return out.astype(np.float32), sr


PRESET = os.path.join(os.path.dirname(__file__), "..", "characters", "ren_voice.json")


def speak_preset(kokoro, text, preset_path=PRESET, speed=None, factor=1.0):
    """A character's fixed voice (characters/<name>_voice.json); `speed` overrides the preset's pace."""
    import json
    p = json.load(open(preset_path, encoding="utf-8"))
    return speak(kokoro, text, p["blend"], speed or p["speed"] * factor, p["semitones"])


LINE = ("Relax! This one's easy... for me. "
        "So... what even IS matter? "
        "Anything that has mass, and takes up space. That's it! "
        "Class dismissed. Save this before your test!")

VARIANTS = {
    "A_puck_bright":        ({"am_puck": 1.0}, 1.12, 2.0),
    "B_puck_fenrir_hype":   ({"am_puck": 0.6, "am_fenrir": 0.4}, 1.12, 2.0),
    "C_puck_sparkle":       ({"am_puck": 0.8, "af_bella": 0.2}, 1.12, 1.5),
    "D_echo_anime":         ({"am_echo": 1.0}, 1.12, 3.0),
    "E_michael_puck_cool":  ({"am_michael": 0.5, "am_puck": 0.5}, 1.1, 2.0),
    "F_liam_young":         ({"am_liam": 1.0}, 1.1, 2.5),
}

if __name__ == "__main__" and len(sys.argv) == 4:
    # ren_voice.py <models_dir> <out.wav> "<text>"  -> speak with Ren's saved preset
    audio, sr = speak_preset(load(sys.argv[1]), sys.argv[3])
    sf.write(sys.argv[2], audio, sr)
    print("wrote", sys.argv[2], round(len(audio) / sr, 1), "s")
elif __name__ == "__main__":
    models, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    kk = load(models)
    for name, (blend, speed, st) in VARIANTS.items():
        audio, sr = speak(kk, LINE, blend, speed, st)
        sf.write(os.path.join(out_dir, name + ".wav"), audio, sr)
        print("wrote", name, round(len(audio) / sr, 1), "s")
