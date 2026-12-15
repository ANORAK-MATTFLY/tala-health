"""The real model on a confirmed demo case. Slow (loads ~350 MB of weights); run with `make test-model`."""
import pytest

from tala.api.container import build_use_cases
from tala.shared.config import Settings

pytestmark = pytest.mark.model


@pytest.fixture(scope="module")
def use_cases():
    settings = Settings.from_env()
    if not settings.mammo_clip_weights.exists() or not (settings.demo_cases_dir / "cases.json").exists():
        pytest.skip("Model weights or demo cases missing; see docs/setup.md")
    return build_use_cases(settings)


def test_case_a_cancer_is_flagged_with_the_score_measured_in_evaluation(use_cases):
    report = use_cases.demo_cases.execute("A")
    [verdict] = report.verdicts
    assert verdict.suspicious
    assert verdict.score == pytest.approx(0.783, abs=0.01)  # research/cmmd evaluation: 0.783


def test_case_c_benign_is_not_flagged(use_cases):
    [verdict] = use_cases.demo_cases.execute("C").verdicts
    assert not verdict.suspicious
    assert verdict.score == pytest.approx(0.138, abs=0.01)  # research/cmmd evaluation: 0.138
