"""The hospital side against the real TALA Central (../../../central), so that both agree on what they exchange.

Needs Node.js and `pnpm install && pnpm build` in central/: run by .github/workflows/central.yml.
"""
import base64
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from tala.breast.domain.model import Laterality, Mammogram, SourceFormat, View
from tala.breast.infrastructure import training_images
from tala.central import service
from tala.central.models import Outgoing

CENTRAL = Path(__file__).resolve().parents[3] / "central"
pytestmark = pytest.mark.central


@pytest.fixture
def central():
    process = subprocess.Popen(["node", "test/serve.ts"], cwd=CENTRAL, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               text=True)
    process.info = next(json.loads(line) for line in process.stdout if line.startswith("{"))
    yield process
    process.terminate()
    process.wait(timeout=30)


def held(central):
    central.stdin.write("\n")
    central.stdin.flush()
    return json.loads(central.stdout.readline())


class Decoder:
    def decode(self, name, data):
        pixels = np.zeros((1520, 912), np.uint8)
        cv2.ellipse(pixels, (0, 760), (430, 620), 0, -90, 90, 140, -1)
        return Mammogram(name, pixels, SourceFormat.DICOM, Laterality.LEFT, View.CC)


def test_both_sides_agree(central, db, monkeypatch):
    info, announced = central.info, []
    monkeypatch.setattr(service.updates, "announce", announced.append)
    with pytest.raises(service.CentralProblem, match="incorrect"):
        service.connect(info["url"], "FAUX-FAUX-FAUX-FAUX")
    service.connect(info["url"], info["code"].lower())
    state = service.state()
    assert (state["hospital"], state["licence"]["state"], state["images_allowed"]) == ("HGR Goma", "valid", True)

    assert announced[0].startswith("TALAU1.")  # the signed release, as it was given to TALA Central

    service.accept_images(True)
    analysis = {"model": "mammo-clip", "evaluation": {"threshold": 0.42}, "breasts": [
        {"side": "L", "views": 2, "score": 0.8, "flagged": True, "outcome": "suspicious", "names": ["MARIE.dcm"]}]}
    exam = service.add_exam(analysis, 4, 12.34)
    service.add_feedback(exam, "L", True, "cancer", "biopsy")
    images = training_images.prepare(Decoder(), [("MARIE.dcm", b"")], {})
    service.add_images(exam, images)
    service.send_all({"accounts": 3, "last_backup": None, "backup_problem": ""})
    assert (service.state()["problem"], Outgoing.objects.count()) == ("", 0)

    now = held(central)
    [received], [image] = now["exams"], now["images"]
    assert received["_id"].endswith(f":{exam}")
    assert (received["seconds"], received["images"], received["breasts"][0]["score"]) == (12.3, 4, 0.8)
    assert received["feedback"]["L"] == {"agrees": True, "conclusion": "cancer", "basis": "biopsy"}
    assert (image["side"], image["view"], image["state"]) == ("L", "CC", "pending")
    assert image["size"] == len(base64.b64decode(images[0]["png"]))
    assert "MARIE" not in json.dumps(now)

    # Deleted at the hospital: deleted there too, with its opinion and its images.
    service.forget([exam])
    service.send_all({"accounts": 3})
    now = held(central)
    assert (now["exams"], now["images"]) == ([], [])
    deleted_again = []
    monkeypatch.setattr(service, "deleted_elsewhere", [deleted_again.extend])
    service.send_all({"accounts": 3})  # as a server restored from an old backup
    assert deleted_again == [exam]
