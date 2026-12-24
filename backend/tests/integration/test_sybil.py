"""The real model on Sybil's own example scan: a new version of a library must not move its results unnoticed. Run with
`make test-model`; about 20 s with an Apple GPU, several minutes without."""
import pytest

from tala.api.container import build_chest, chest_is_installed
from tala.shared.config import Settings

pytestmark = pytest.mark.model
# Sybil's tests/regression_test.py, at commit d9fc81b.
PUBLISHED = (0.021628819563619374, 0.03857256315036462, 0.07191945816622261, 0.07926975188037134, 0.09584583525781108,
             0.13568094038444453)
# Before calibration, with the library versions its authors used. The calibration is a staircase: it hides small moves.
SCORES = (0.290147, 0.290147, 0.291910, 0.291910, 0.291910, 0.291910)


def test_gives_the_published_risks():
    settings = Settings.from_env()
    files = sorted((settings.artifacts_dir / "chest_example").glob("*.dcm"))
    if not chest_is_installed(settings) or not files:
        pytest.skip("Sybil's weights or example scan missing; see docs/setup.md")
    use_case = build_chest(settings)
    report = use_case.execute([(file.name, file.read_bytes()) for file in files])
    assert report.risk.by_year == pytest.approx(PUBLISHED, rel=1e-6)
    assert use_case._model.scores(report.scan) == pytest.approx(SCORES, abs=1e-4)
