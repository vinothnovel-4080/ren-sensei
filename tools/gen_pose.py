# usage: gen.py <kontext|qwen> <input.png> <output.png> <seed> <prompt>
import sys, time
from huggingface_hub import get_token
TOK = get_token()
from gradio_client import Client, handle_file
model, inp, out, seed, prompt = sys.argv[1:6]
seed = int(seed)
t = time.time()
if model == "kontext":
    c = Client("black-forest-labs/FLUX.1-Kontext-Dev", verbose=False, token=TOK)
    res, s = c.predict(handle_file(inp), prompt, seed, False, 2.5, 28, api_name="/infer")
else:
    c = Client("Qwen/Qwen-Image-Edit", verbose=False, token=TOK)
    res, s = c.predict(handle_file(inp), prompt, seed, False, 4.0, 30, False, api_name="/infer")
path = res["path"] if isinstance(res, dict) else res
from PIL import Image
Image.open(path).convert("RGB").save(out, "PNG")
print("saved", out, "seed", s, "secs", round(time.time()-t))
