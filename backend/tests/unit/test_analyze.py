import pytest

from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.breast.domain.errors import NothingToAnalyse, TooManyImages, UnknownDemoCase
from tala.breast.domain.model import BiopsyResult
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy


@pytest.fixture
def detector():
    return FakeDetector()


@pytest.fixture
def analyze(detector):
    return AnalyzeMammograms(FakeDecoder(), detector, policy(0.5))


def test_scores_each_view_and_decides_per_breast(analyze, detector):
    detector.scores = {"L1.dcm": 0.9, "L2.dcm": 0.5, "R1.dcm": 0.1}
    report = analyze.execute([("L1.dcm", b""), ("L2.dcm", b""), ("R1.dcm", b"")])
    assert len(report.assessments) == 3
    assert sorted((v.laterality.value, v.suspicious) for v in report.verdicts) == [("L", True), ("R", False)]


def test_unreadable_files_are_reported_without_stopping_the_others(analyze):
    report = analyze.execute([("bad.txt", b""), ("L1.dcm", b"")])
    assert report.problems == [("bad.txt", "illisible")]
    assert len(report.assessments) == 1


def test_fails_when_nothing_can_be_read(analyze):
    with pytest.raises(NothingToAnalyse) as err:
        analyze.execute([("bad1", b""), ("bad2", b"")])
    assert len(err.value.problems) == 2


def test_refuses_more_than_four_images(analyze):
    with pytest.raises(TooManyImages):
        analyze.execute([(f"L{i}.dcm", b"") for i in range(5)])


def test_demo_case_report_carries_the_ground_truth(analyze):
    report = RunDemoCase(FakeCatalog(), analyze).execute("A")
    assert report.demo_case.truth.result is BiopsyResult.MALIGNANT
    assert [a.mammogram.name for a in report.assessments] == ["L1.dcm", "L2.dcm"]


def test_unknown_demo_case(analyze):
    with pytest.raises(UnknownDemoCase):
        RunDemoCase(FakeCatalog(), analyze).execute("Z")
