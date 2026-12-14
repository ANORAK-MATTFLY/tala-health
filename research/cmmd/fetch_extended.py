"""Download the full CMMD collection (1,775 patients, ~23 GB) for the left/right and fine-tuning experiments.

Every patient is assigned one group, from their clinical rows and how many images were taken:
  malignant_unilateral        cancer in one breast, both breasts imaged (4): cancer breast + "no finding" breast
  malignant_unilateral_single cancer in one breast, only that breast imaged (2)
  malignant_bilateral         cancer in both breasts (4)
  mixed_bilateral             cancer in one breast, benign lesion in the other (4)
  benign_unilateral           benign lesion, only that breast imaged (2)
  benign_bilateral            benign findings in both breasts (4): the only CMMD women with no cancer on either side
                              AND both sides imaged, so the fair negative group for a left/right comparison
  other                       anything else (kept, labelled from the clinical rows)

Resumable: a patient is skipped when all its files are present and readable.
Output: data/cmmd/dicom/<PatientID>/<n>.dcm and data/cmmd/breasts_all.csv (one row per imaged breast).
Usage: backend/.venv/bin/python research/cmmd/fetch_extended.py
"""

from __future__ import annotations

import io
import json
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import pydicom

DATA = Path(__file__).resolve().parents[2] / "data" / "cmmd"
API = "https://services.cancerimagingarchive.net/nbia-api/services/v1"


def fetch(url: str, timeout: int = 300, tries: int = 4) -> bytes:
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return r.read()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def group_of(rows: pd.DataFrame, n_img: int) -> str:
    labels = list(rows["classification"])
    if len(rows) == 1 and labels == ["Malignant"]:
        return "malignant_unilateral" if n_img == 4 else "malignant_unilateral_single"
    if len(rows) == 1 and labels == ["Benign"] and n_img == 2:
        return "benign_unilateral"
    if len(rows) == 2 and n_img == 4:
        kinds = set(labels)
        return {
            frozenset({"Malignant"}): "malignant_bilateral",
            frozenset({"Benign"}): "benign_bilateral",
            frozenset({"Malignant", "Benign"}): "mixed_bilateral",
        }.get(frozenset(kinds), "other")
    return "other"


def complete(out: Path, n_img: int) -> bool:
    files = list(out.glob("*.dcm"))
    if len(files) != n_img:
        return False
    try:
        for f in files:
            pydicom.dcmread(f, stop_before_pixels=True)
        return True
    except Exception:
        return False


def main() -> None:
    clin = pd.read_excel(DATA / "clinical.xlsx")
    series = {s["PatientID"]: s for s in json.loads(fetch(f"{API}/getSeries?Collection=CMMD&format=json"))}
    patients = sorted(p for p in clin["ID1"].unique() if p in series)

    def download(pid: str) -> str:
        out = DATA / "dicom" / pid
        n_img = int(series[pid]["ImageCount"])
        if out.exists() and complete(out, n_img):
            return pid
        data = fetch(f"{API}/getImage?SeriesInstanceUID={series[pid]['SeriesInstanceUID']}")
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("*.dcm"):
            old.unlink()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for i, name in enumerate(n for n in z.namelist() if n.lower().endswith(".dcm")):
                (out / f"{i}.dcm").write_bytes(z.read(name))
        return pid

    print(f"{len(patients)} patients", flush=True)
    with ThreadPoolExecutor(6) as ex:
        for k, _ in enumerate(ex.map(download, patients), 1):
            if k % 100 == 0:
                print(f"  {k}/{len(patients)} downloaded", flush=True)

    out_rows = []
    for pid in patients:
        r = clin[clin["ID1"] == pid]
        group = group_of(r, int(series[pid]["ImageCount"]))
        by_side = {row.LeftRight: row for row in r.itertuples()}
        sides = {
            pydicom.dcmread(p, stop_before_pixels=True).get("ImageLaterality")
            for p in (DATA / "dicom" / pid).glob("*.dcm")
        }
        for side in sorted(s for s in sides if s in ("L", "R")):
            row = by_side.get(side)
            out_rows.append(
                {
                    "patient": pid,
                    "side": side,
                    "group": group,
                    "age": int(r["Age"].iloc[0]),
                    "label": row.classification if row is not None else "Normal",
                    "abnormality": row.abnormality if row is not None else "",
                }
            )
    df = pd.DataFrame(out_rows)
    df.to_csv(DATA / "breasts_all.csv", index=False)
    print(df.groupby(["group", "label"]).size().to_string())


if __name__ == "__main__":
    main()
