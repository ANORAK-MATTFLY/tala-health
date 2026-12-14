"""Build the app's confirmed demo cases (artifacts/demo_cases) from the CMMD evaluation.

Each case is the MEDIAN-scoring breast of one outcome group at the model card's threshold, never the best one,
so demos show typical behaviour: A cancer caught, B cancer missed, C benign not flagged, D no finding not flagged.

Run after research/cmmd/evaluate.py:  make demo-cases
"""
from __future__ import annotations

import json
import shutil

import pandas as pd
import pydicom

from tala.shared.config import REPO_ROOT, Settings

DATA = REPO_ROOT / "data" / "cmmd"
GROUPS = {  # id: (biopsy label, flagged by the model?, description)
    "A": ("Malignant", True, "median score among cancers the model caught"),
    "B": ("Malignant", False, "median score among cancers the model missed"),
    "C": ("Benign", False, "median score among benign lesions not flagged"),
    "D": ("Normal", False, "median score among breasts with no finding, not flagged"),
}


def main() -> None:
    settings = Settings.from_env()
    threshold = json.loads(settings.model_card.read_text())["operating_point"]["threshold"]
    breasts = pd.read_csv(DATA / "scores_breasts.csv")
    breasts["flagged"] = breasts["p"] > threshold
    out = settings.demo_cases_dir
    if out.exists():
        shutil.rmtree(out)
    cases = []
    for case_id, (label, flagged, selection) in GROUPS.items():
        group = breasts[(breasts["label"] == label) & (breasts["flagged"] == flagged)].sort_values("p")
        row = group.iloc[(len(group) - 1) // 2]
        (out / case_id).mkdir(parents=True)
        files = []
        for path in sorted((DATA / "dicom" / row.patient).glob("*.dcm")):
            if pydicom.dcmread(path, stop_before_pixels=True).get("ImageLaterality") == row.side:
                name = f"{row.patient}_{row.side}_{path.stem}.dcm"
                shutil.copy(path, out / case_id / name)
                files.append(f"{case_id}/{name}")
        cases.append({
            "id": case_id,
            "title": f"Cas {case_id}",
            "subtitle": f"Sein {'droit' if row.side == 'R' else 'gauche'} · {int(row.age)} ans · {len(files)} vues",
            "files": files,
            "truth": {"label": label, "side": row.side, "age": int(row.age),
                      "abnormality": row.abnormality if isinstance(row.abnormality, str) else ""},
            "source": f"CMMD (The Cancer Imaging Archive, CC BY 4.0), patiente {row.patient}",
            "selection": selection,
        })
        print(case_id, row.patient, row.side, label, f"score {row.p:.3f}")
    (out / "cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
