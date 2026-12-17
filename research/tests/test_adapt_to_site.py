"""Retraining on a hospital's images, with a made-up detector: no weights, no patient."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pydicom
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "finetune"))
import adapt_to_site as adapt  # noqa: E402
import site_data  # noqa: E402
from site_data import BadSite  # noqa: E402

from tala.breast.domain.model import Findings, Probability  # noqa: E402
from tala.breast.infrastructure.model_card import load_alert_policy  # noqa: E402

HEADER = "file,hospital,exam,side,view,conclusion,basis,doctor_agrees,model,score,flagged"


def picture(path, seed):
    Image.fromarray(np.random.default_rng(seed).integers(0, 255, (1520, 912), dtype=np.uint8), "L").save(path)


def exported(folder, *lines):
    for seed, line in enumerate(lines):
        picture(folder / line.split(",")[0], seed)
    (folder / "labels.csv").write_text("\n".join([HEADER, *lines]) + "\n")
    return folder


def test_only_confirmed_diagnoses_of_tala_central_are_used(tmp_path):
    images = site_data.read_site(exported(
        tmp_path, "a.png,h,e1,L,CC,cancer,biopsy,true,m,0.8,true",
        "b.png,h,e1,R,CC,no_cancer,radiologist,true,m,0.1,false",
        "c.png,h,e2,L,CC,no_cancer,biopsy,true,m,0.1,false", "d.png,h,e3,L,CC,cancer,radiologist,true,m,0.8,true",
        "e.png,h,e4,L,CC,no_cancer,none,true,m,0.1,false", "f.png,h,e5,L,CC,unknown,none,,m,0.1,false",
        "g.png,h,e6,L,CC,,,,m,0.1,false"))
    assert list(zip(images["patient"], images["side"], images["label"], images["y"], strict=True)) == [
        ("e1", "L", "cancer", 1), ("e1", "R", "normal", 0), ("e2", "L", "benign", 0)]


def test_an_image_given_for_two_patients_is_refused(tmp_path):
    exported(tmp_path, "a.png,h,e1,L,CC,cancer,biopsy,true,m,0.8,true", "b.png,h,e2,L,CC,cancer,biopsy,true,m,0.8,true")
    (tmp_path / "b.png").write_bytes((tmp_path / "a.png").read_bytes())
    with pytest.raises(BadSite, match="several patients"):
        site_data.read_site(tmp_path)


def test_two_diagnoses_for_one_breast_are_refused(tmp_path):
    with pytest.raises(BadSite, match="Two diagnoses"):
        site_data.read_site(exported(tmp_path, "a.png,h,e1,L,CC,cancer,biopsy,true,m,0.8,true",
                                     "b.png,h,e1,L,MLO,no_cancer,biopsy,true,m,0.8,true"))


def test_the_files_of_a_hospital_are_read_too(tmp_path):
    for number, side in enumerate("LR"):
        file = pydicom.Dataset()
        file.ImageLaterality, file.InstanceNumber = side, number
        (tmp_path / "dicom" / "p1").mkdir(parents=True, exist_ok=True)
        file.save_as(tmp_path / "dicom" / "p1" / f"{side}.dcm", implicit_vr=False, little_endian=True,
                     enforce_file_format=False)
    (tmp_path / "labels.csv").write_text("patient,side,label\np1,L,Malignant\np1,R,normal\n")
    images = site_data.read_site(tmp_path)  # also without the usual start of a DICOM file, as in the app
    assert dict(zip(images["side"], images["label"], strict=True)) == {"L": "cancer", "R": "normal"}


class Detector:
    asked = 0

    def assess_with_embedding(self, mammogram):
        self.asked += 1
        p = Probability(0.4)
        return Findings(p, p, p, mammogram.pixels[:2, :2]), mammogram.pixels[0, :8].astype(np.float32)


def test_an_image_is_analysed_once_as_it_is_and_again_if_it_changes(tmp_path):
    exported(tmp_path, "a.png,h,e1,L,CC,cancer,biopsy,true,m,0.8,true")
    detector = Detector()
    for _ in range(2):
        images = site_data.add_features(site_data.read_site(tmp_path), tmp_path / "features", detector)
    assert detector.asked == 1
    assert list(images["embedding"][0]) == list(np.asarray(Image.open(tmp_path / "a.png"))[0, :8])
    picture(tmp_path / "a.png", 99)
    site_data.add_features(site_data.read_site(tmp_path), tmp_path / "features", detector)
    assert detector.asked == 2


def made_up(patients, signal, seed=0):
    """One breast and two views per patient, one patient in three with cancer. `signal`: how well the embedding shows
    it, when the current detector hardly does."""
    rng = np.random.default_rng(seed)
    rows = []
    for n in range(patients):
        y = int(n % 3 == 0)
        for _ in range(2):
            embedding = rng.normal(size=16).astype(np.float32)
            embedding[0] += signal * y
            label = "cancer" if y else ("normal", "benign")[n % 2]
            rows.append({"patient": f"p{n}", "side": "L", "y": y, "label": label,
                         "current": float(np.clip(0.4 + 0.05 * y + rng.normal(0, 0.1), 0, 1)), "embedding": embedding})
    return pd.DataFrame(rows)


def judged(images):
    breasts, c = adapt.cross_validate(images)
    result = adapt.compare(breasts, draws=200)
    return breasts, c, result, *adapt.decide(breasts, result)


def test_a_real_gain_gives_a_model_that_the_app_accepts_only_as_a_pair(tmp_path):
    images = made_up(180, signal=2.5)
    breasts, c, result, use, decision = judged(images)
    assert use, decision
    head, card = adapt.write_model("goma", images, c, breasts, result, decision, root=tmp_path)
    policy = load_alert_policy(card, head)
    assert policy.threshold == result["adapted"]["threshold"]
    assert policy.performance.counts == {"Malignant": 60, "Benign": 60, "Normal": 60}
    assert json.loads(card.read_text())["model"]["licence"].startswith("CC BY-NC-SA")


def test_chance_is_not_taken_for_a_gain():
    for seed in range(3):
        *_, use, decision = judged(made_up(120, signal=0, seed=seed))
        assert not use, decision


def test_too_few_cancers_never_give_a_model():
    *_, use, decision = judged(made_up(60, signal=4))
    assert not use and "20 breasts with cancer" in decision
    with pytest.raises(BadSite, match="at least 10"):
        adapt.cross_validate(made_up(20, signal=4))


def test_a_better_ranking_that_finds_fewer_cancers_is_refused():
    breasts = pd.DataFrame({"y": [1] * 40 + [0] * 40, "patient": range(80)})
    result = {"auc_gain": 0.1, "sensitivity_gain": -0.02, "margins_95": {"auc_gain": [0.05, 0.15]}}
    use, decision = adapt.decide(breasts, result)
    assert not use and "fewer cancers" in decision
