"""Run MedGemma 1.5 4B on one image, optionally with the mammogram LoRA adapter.

Needs Hugging Face access to google/medgemma-1.5-4b-it (gated: accept the Health AI
Developer Foundations terms on its model page, then run `hf auth login`).
Run with .venvs/medgemma (peft>=0.18 is required to read the adapter correctly).

Usage: python test_medgemma.py <image.png> [--adapter] [--prompt "..."]
"""
import argparse
import os
import time

import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = "google/medgemma-1.5-4b-it"
ADAPTER = os.path.join(ROOT, "artifacts/weights/medgemma-1.5-mammogram-lora")

ap = argparse.ArgumentParser()
ap.add_argument("image")
ap.add_argument("--adapter", action="store_true", help="apply the mammogram LoRA adapter")
ap.add_argument("--prompt", default="Describe this mammogram: view, laterality, breast density "
                "(BI-RADS A-D), and any masses or calcifications.")
ap.add_argument("--max-new-tokens", type=int, default=300)
a = ap.parse_args()

dev = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
model = AutoModelForImageTextToText.from_pretrained(BASE, torch_dtype=torch.bfloat16).to(dev).eval()
processor = AutoProcessor.from_pretrained(BASE)
if a.adapter:
    from peft import PeftModel
    model = PeftModel.from_pretrained(model, ADAPTER).eval()

messages = [
    {"role": "system", "content": [{"type": "text", "text": "You are an expert radiologist specializing in breast imaging."}]},
    {"role": "user", "content": [{"type": "text", "text": a.prompt},
                                 {"type": "image", "image": Image.open(a.image).convert("RGB")}]},
]
inputs = processor.apply_chat_template(messages, add_generation_prompt=True, tokenize=True,
                                       return_dict=True, return_tensors="pt").to(dev, dtype=torch.bfloat16)
n = inputs["input_ids"].shape[-1]
t = time.time()
with torch.inference_mode():
    out = model.generate(**inputs, max_new_tokens=a.max_new_tokens, do_sample=False)
print(f"--- MedGemma ({'with' if a.adapter else 'no'} adapter, {dev}, {time.time()-t:.1f}s) ---")
print(processor.decode(out[0][n:], skip_special_tokens=True))
