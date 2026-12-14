"""Convert one DICOM mammogram to the 1520x912 PNG used by Mammo-CLIP and Mammo-FM.

Uses Mammo-FM's preprocessor, which runs on CPU and downloads no weights.
Usage: python prep_demo_image.py <in.dcm> <out.png>
"""
import sys

import mammofm as mf

img = mf.preprocess(sys.argv[1])
img.save(sys.argv[2])
print(f"Mammo-FM preprocess: {sys.argv[1]} -> {sys.argv[2]} size={img.size} mode={img.mode}")
