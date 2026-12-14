import numpy as np
import pytest

from tala.breast.domain.model import Findings, Laterality, Mammogram, Probability, SourceFormat, ViewAssessment
from tests.fakes import mammogram, policy


def assessment(score: float, side: Laterality | None) -> ViewAssessment:
    return ViewAssessment(mammogram(side=side), Findings(Probability(score), Probability(0), Probability(0),
                                                         np.zeros((2, 2))))


def test_views_of_one_breast_are_averaged_against_the_threshold():
    [verdict] = policy(0.5).verdicts([assessment(0.8, Laterality.LEFT), assessment(0.3, Laterality.LEFT)])
    assert verdict.score == pytest.approx(0.55)
    assert verdict.suspicious
    assert len(verdict.assessments) == 2


def test_each_breast_gets_its_own_verdict():
    verdicts = policy(0.5).verdicts([assessment(0.9, Laterality.LEFT), assessment(0.1, Laterality.RIGHT)])
    assert {(v.laterality, v.suspicious) for v in verdicts} == {(Laterality.LEFT, True), (Laterality.RIGHT, False)}


def test_views_of_unknown_side_are_never_merged():
    verdicts = policy(0.5).verdicts([assessment(0.9, None), assessment(0.1, None)])
    assert [v.suspicious for v in verdicts] == [True, False]


def test_a_score_equal_to_the_threshold_is_not_suspicious():
    [verdict] = policy(0.5).verdicts([assessment(0.5, Laterality.LEFT)])
    assert not verdict.suspicious


def test_probability_must_be_between_zero_and_one():
    with pytest.raises(ValueError):
        Probability(1.2)


def test_mammogram_must_be_grayscale():
    with pytest.raises(ValueError):
        Mammogram("x", np.zeros((4, 4, 3), dtype=np.uint8), SourceFormat.PICTURE)


def test_study_calibration_interpolates_and_clips():
    from tala.breast.domain.model import StudyCalibration

    cal = StudyCalibration(((0.1, 0.2), (0.5, 0.6), (0.5, 0.7), (0.9, 0.9)), prevalence=0.5)
    assert cal.cancer_rate(0.0) == 0.2
    assert cal.cancer_rate(0.3) == pytest.approx(0.4)
    assert cal.cancer_rate(0.7) == pytest.approx(0.8)
    assert cal.cancer_rate(1.0) == 0.9


def test_verdict_carries_the_study_cancer_rate():
    from tala.breast.domain.model import AlertPolicy, StudyCalibration
    from tests.fakes import PERFORMANCE

    policy = AlertPolicy(0.5, PERFORMANCE, StudyCalibration(((0.0, 0.0), (1.0, 1.0)), prevalence=0.5))
    [verdict] = policy.verdicts([assessment(0.8, Laterality.LEFT)])
    assert verdict.cancer_rate_in_study == pytest.approx(0.8)
