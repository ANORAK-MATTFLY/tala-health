import pytest

from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.breast.domain.errors import LabelsNeeded, MixedPatients, NothingToAnalyse, TooManyImages, UnknownDemoCase
from tala.breast.domain.model import BiopsyResult, Laterality, Outcome, PatientDetails, View, ViewLabel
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


def test_the_same_image_twice_is_not_two_views(analyze):
    report = analyze.execute([("L1.dcm", b""), ("copy of L1.dcm", b"")])
    assert [n for n, _ in report.problems] == ["copy of L1.dcm"]
    assert report.verdicts[0].outcome is Outcome.INCOMPLETE


def test_pictures_must_be_named_before_anything_is_analysed(analyze, detector, monkeypatch):
    monkeypatch.setattr(detector, "assess", lambda m: pytest.fail("ran the model"))
    with pytest.raises(LabelsNeeded) as err:
        analyze.execute([("L1.dcm", b""), ("a.png", b""), ("bad.txt", b""), ("b.png", b"")])
    assert [(i, m.name) for i, m in err.value.images] == [(1, "a.png"), (3, "b.png")]


def test_named_pictures_of_one_breast_give_one_verdict(analyze):
    labels = {0: ViewLabel(Laterality.RIGHT, View.CC), 1: ViewLabel(Laterality.RIGHT, View.MLO)}
    [verdict] = analyze.execute([("a.png", b""), ("b.png", b"")], labels).verdicts
    assert (verdict.laterality, verdict.outcome) == (Laterality.RIGHT, Outcome.NO_SIGN)


def test_a_dicom_file_that_does_not_name_its_view_is_asked_about(analyze):
    with pytest.raises(LabelsNeeded) as err:
        analyze.execute([("L1.dcm", b""), ("L.dcm", b"")])
    assert [(i, m.name, m.laterality) for i, m in err.value.images] == [(1, "L.dcm", Laterality.LEFT)]
    for view, outcome in ((View.MLO, Outcome.NO_SIGN), (View.CC, Outcome.INCOMPLETE)):
        # The breast written in the file wins over the one chosen.
        [verdict] = analyze.execute([("L1.dcm", b""), ("L.dcm", b"")], {1: ViewLabel(Laterality.RIGHT, view)}).verdicts
        assert (verdict.laterality, verdict.outcome) == (Laterality.LEFT, outcome)


def test_what_a_dicom_file_says_wins_over_a_label(analyze):
    report = analyze.execute([("L1.dcm", b"")], {0: ViewLabel(Laterality.RIGHT, View.CC)})
    assert report.verdicts[0].laterality is Laterality.LEFT


def test_images_of_two_patients_are_never_one_exam(analyze, detector):
    with pytest.raises(MixedPatients, match="pas de la même patiente"):
        analyze.execute([("L1#12.dcm", b""), ("L2#13.dcm", b"")])
    assert analyze.execute([("L1#12.dcm", b""), ("L2#12.dcm", b""), ("R1.dcm", b"")]).patient.number == "12"
    assert analyze.execute([("L1.dcm", b"")]).patient is None


def test_the_same_patient_by_name_when_there_is_no_number():
    one, other = PatientDetails("MBUYI  Espérance"), PatientDetails("mbuyi espérance", birth_date="1971-03-02")
    assert one.same_person(other) and not one.same_person(PatientDetails("Kabila Marie"))
    assert PatientDetails(number="1").same_person(PatientDetails(name="X"))  # nothing to compare

