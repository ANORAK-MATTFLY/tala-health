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


def held(central, **ask):
    """What TALA Central holds now. `answer=(id, text)`: answer that request for help first, as the team."""
    central.stdin.write(f"{json.dumps(ask) if ask else ''}\n")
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

    # A request for help (#39), with the end of the log: kept once, answered by the team, and the answer comes back.
    asked = service.ask_for_help("Dr Kabila", "L'analyse ne finit pas.", "ligne 1\nligne 2\n")
    service.send_all({})
    [kept] = held(central)["help"]
    assert (kept["author"], kept["message"], kept["logs"], kept["answer"]) == (
        "Dr Kabila", "L'analyse ne finit pas.", "ligne 1\nligne 2\n", "")
    held(central, answer=(kept["_id"], "Redémarrez l'ordinateur."))
    service.send_all({})
    asked.refresh_from_db()
    assert asked.answer == "Redémarrez l'ordinateur." and asked.answered_at is not None

