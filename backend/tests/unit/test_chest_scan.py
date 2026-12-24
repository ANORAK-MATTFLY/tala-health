"""Which files make a chest CT scan that can be analysed."""
import pytest

from tala.chest.domain.errors import UnsuitableScan
from tala.chest.domain.model import ChestScan, LungCancerRisk, Patient
from tests.chest import ct_slice, ct_slices


def refused(slices) -> str:
    with pytest.raises(UnsuitableScan) as refusal:
        ChestScan.from_slices(slices)
    return str(refusal.value)


def test_puts_the_slices_in_order_and_counts_a_file_sent_twice_once():
    slices = ct_slices()
    scan = ChestScan.from_slices([*reversed(slices), slices[3]])
    assert [s.position for s in scan.slices] == [n * 2.0 for n in range(100)]
    assert scan.patient == Patient("Mbuyi", "12")
    assert scan.warnings == ()


def test_refuses_what_is_not_one_complete_scan():
    slices = ct_slices()
    assert "Aucune coupe" in refused([])
    assert "même personne" in refused([*slices[:-1], ct_slice(99, patient=Patient("Mbuyi", "13"))])
    assert "2 séries" in refused([*slices[:-1], ct_slice(99, series="2")])
    assert "mêmes dimensions" in refused([*slices[:-1], ct_slice(99, pixel_spacing=(0.8, 0.8))])
    assert "Il manque des coupes" in refused(slices[:50] + slices[51:])
    assert "même hauteur" in refused([*slices, ct_slice(200, position=10.0)])
    assert "que 10 cm" in refused(slices[:50])


def test_thickness_limit():
    def thick(mm):
        return [ct_slice(n, position=n * mm, thickness=mm) for n in range(60)]

    assert ChestScan.from_slices(thick(5.0))
    assert "trop épaisses (6 mm)" in refused(thick(6.0))
    assert "trop épaisses (0 mm)" in refused([ct_slice(n, thickness=0.0) for n in range(100)])


def test_warns_about_another_part_of_the_body_and_contrast():
    def warnings(**changes):
        return ChestScan.from_slices([ct_slice(n, **changes) for n in range(100)]).warnings

    assert warnings(body_part="CHEST_TO_PELVIS") == ()
    [part] = warnings(body_part="ABDOMEN")
    assert "ABDOMEN" in part
    [contrast] = warnings(contrast=True)
    assert "produit de contraste" in contrast


def test_a_risk_is_between_0_and_1():
    for wrong in ((), (0.1, 1.2), (float("nan"),)):
        with pytest.raises(ValueError):
            LungCancerRisk(wrong)
