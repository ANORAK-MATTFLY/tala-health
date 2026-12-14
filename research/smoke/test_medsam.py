"""Smoke test: segment a region of one image with MedSAM from a box prompt.

Usage: python test_medsam.py <image.png> <out.png> [x0 y0 x1 y1]
"""
import os
import sys

import numpy as np
import torch
from PIL import Image
from transformers import SamModel, SamProcessor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
w = os.path.join(ROOT, "artifacts/weights/medsam-vit-base")
model, proc = SamModel.from_pretrained(w).eval(), SamProcessor.from_pretrained(w)
img = Image.open(sys.argv[1]).convert("RGB")
W, H = img.size
box = [float(v) for v in sys.argv[3:7]] if len(sys.argv) >= 7 else [W*0.1, H*0.3, W*0.6, H*0.7]
inputs = proc(img, input_boxes=[[box]], return_tensors="pt")
with torch.no_grad():
    out = model(**inputs, multimask_output=False)
mask = proc.image_processor.post_process_masks(
    torch.sigmoid(out.pred_masks), inputs["original_sizes"], inputs["reshaped_input_sizes"],
    binarize=False)[0][0, 0].numpy() > 0.5
over = np.asarray(img).copy(); over[mask] = (0.5*over[mask] + [127, 0, 0]).astype(np.uint8)
Image.fromarray(over).save(sys.argv[2])
print(f"MedSAM: box={[round(b) for b in box]} mask_pixels={int(mask.sum())} "
      f"iou_score={out.iou_scores.item():.3f} saved={sys.argv[2]}")
