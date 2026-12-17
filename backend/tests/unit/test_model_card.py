import hashlib
import json

import pytest

from tala.breast.infrastructure.model_card import WrongModelCard, load_alert_policy
from tala.shared.config import REPO_ROOT

OURS = REPO_ROOT / "backend" / "config" / "models" / "mammo_clip_cancer.json"


def test_a_threshold_only_goes_with_the_model_it_was_measured_on(tmp_path):
    head, other = tmp_path / "goma.pt", tmp_path / "other.pt"
    head.write_bytes(b"goma")
    other.write_bytes(b"other")
    card = json.loads(OURS.read_text())
    card["model"].update(adapted_head="goma.pt", adapted_head_sha256=hashlib.sha256(b"goma").hexdigest())
    theirs = tmp_path / "goma.json"
    theirs.write_text(json.dumps(card))

    load_alert_policy(OURS)
    load_alert_policy(theirs, head)
    for path, layer in ((OURS, head), (theirs, None), (theirs, other)):
        with pytest.raises(WrongModelCard, match="same training"):
            load_alert_policy(path, layer)
