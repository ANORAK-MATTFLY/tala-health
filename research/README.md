# Research

Evaluation and experiments. Nothing here ships in the app. Every script runs from the repository root.

## `cmmd/`: how good is the breast cancer detector?

| Step | Command | Output |
|---|---|---|
| 1. Download all of CMMD (~23 GB) and score every image once (~1.5 h) | `make cmmd-data` | `data/cmmd/` |
| 2. Score it and write the model card | `make evaluate` | `data/cmmd/eval_report.json`, `backend/config/models/mammo_clip_cancer.json` |
| 3. Rebuild the app's demo cases | `make demo-cases` | `artifacts/demo_cases/` |

Step 2 uses the backend's own decoder and detector, so the numbers describe exactly what the app runs. The model
card it writes holds the alert threshold the app uses. Review its diff like code.

## Left/right comparison and fine-tuning (full CMMD, 1,775 patients, 2026-12-14)

| Step | Command |
|---|---|
| Download all of CMMD (~23 GB) | `backend/.venv/bin/python research/cmmd/fetch_extended.py` |
| Score every image once, cache embeddings (~1.5 h) | `backend/.venv/bin/python research/cmmd/extract_features.py` |
| Run the experiments | `backend/.venv/bin/python research/cmmd/experiments.py` |

Patient-level 5-fold cross-validation. Differences come from a paired patient bootstrap.

| Approach | AUC | Cancers caught at 90% specificity | vs current detector |
|---|---|---|---|
| Current detector (all 2,601 breasts) | 0.748 (0.729–0.765) | 49% | |
| **Re-trained head (all breasts)** | **0.871 (0.858–0.884)** | **67%** | **+0.124 (+0.107 to +0.140): clear gain** |
| Left/right comparison, current detector (both sides imaged) | 0.739 | 51% | −0.011 (−0.041 to +0.019): no gain |
| Left/right on top of the re-trained head | 0.875 | 72% | +0.021 over the head alone (−0.002 to +0.045): not clear |

Learning curve (AUC of the re-trained head, by number of training patients): 25 → 0.78, 50 → 0.81, 100 → 0.81,
200 → 0.84, 400 → 0.86, ~1,400 → 0.87. Even a few dozen local patients beat the current detector (0.75).

Decisions: left/right comparison is **not** in the app (no measurable gain). Fine-tuning is ready for hospital data
through `research/finetune/adapt_to_site.py`. The CMMD-trained head (`artifacts/weights/heads/cmmd.pt`) is **not**
enabled: it fits Chinese patients and machines, and the app's demo cases come from CMMD, so they were in its
training data.

## `finetune/`: adapt the detector to a hospital

`backend/.venv/bin/python research/finetune/adapt_to_site.py <site>` on `data/sites/<site>/` (`labels.csv` +
de-identified DICOMs). It cross-validates current vs re-trained, says whether to deploy, and writes the head and its
model card. Enable with `TALA_CANCER_HEAD=... TALA_MODEL_CARD=... make run`.

## `smoke/`: checks for the other models set up on this machine

| Script | Environment | Model |
|---|---|---|
| `prep_image.py in.dcm out.png` | `backend/.venv` | Mammo-FM preprocessor (no weights) |
| `test_medsam.py img.png mask.png x0 y0 x1 y1` | `.venvs/medgemma`, which has `transformers` (`backend/.venv` does not) | MedSAM outlining |
| `test_medgemma.py img.png [--adapter]` | `.venvs/medgemma` | MedGemma 1.5 + mammogram LoRA (gated base model) |
| `run_mri_demo.py` | `.venvs/tf` | Breast MRI classifier (Hirsch et al.) |

Figures go to `research/outputs/`.
