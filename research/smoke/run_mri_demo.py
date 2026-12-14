"""Run the CCNY/MSKCC breast MRI demo headless and save its figures.

Runs third_party/BreastCancerDiagnosisMRI/Make_Prediction_on_MRI.py unchanged, on the
Duke public axial MRI bundled with the repo. Figures go to research/outputs/mri_fig*.png.
"""
import os
import runpy

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "research", "outputs")
_n = [0]
def _save(*a, **k):
    _n[0] += 1
    p = os.path.join(OUT, f"mri_fig{_n[0]}.png")
    plt.gcf().savefig(p, dpi=120, bbox_inches="tight"); plt.close("all")
    print("saved", p)
plt.show = _save
runpy.run_path(os.path.join(ROOT, "third_party/BreastCancerDiagnosisMRI/Make_Prediction_on_MRI.py"),
               run_name="__main__")
