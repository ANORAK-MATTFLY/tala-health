"""Turn domain results into HTTP responses: images become PNG data URLs, the heatmap an overlay."""
from __future__ import annotations

import base64
import io

import numpy as np
from django.utils import timezone
from PIL import Image

from tala.accounts.models import Account, Event
from tala.api import schemas
from tala.breast.application.analyze import AnalysisReport, Inspection
from tala.breast.domain.model import DemoCase, Mammogram, SourceFormat
from tala.chest.application.assess import ChestReport


def login(account: Account, token: str, warning: str = "") -> schemas.LoginOut:
    signed_in = schemas.SignedIn(name=account.name, role=account.role)
    if warning:
        signed_in["warning"] = warning
    return schemas.LoginOut(token=token, account=signed_in)


def account(a: Account) -> schemas.AccountOut:
    return schemas.AccountOut(id=a.pk, name=a.name, role=a.role, active=a.is_active,
                              locked=a.locked_until is not None and a.locked_until > timezone.now())


def event(e: Event) -> schemas.EventOut:
    return schemas.EventOut(at=e.at.isoformat(), action=e.get_action_display(), who=e.who, about=e.about,
                            computer=e.computer)


def _data_url(img: Image.Image, max_side: int = 760) -> str:
    img = img.copy()
    img.thumbnail((max_side, max_side), Image.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def overlay(pixels: np.ndarray, heatmap: np.ndarray, alpha: float = 0.45) -> Image.Image:
    """Grayscale mammogram with a yellow-to-red heatmap, shown only above 30% of its peak."""
    h, w = pixels.shape
    heat = np.asarray(Image.fromarray((heatmap * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC),
                      dtype=np.float32) / 255.0
    g = pixels.astype(np.float32) / 255.0
    a = np.clip((heat - 0.3) / 0.7, 0, 1) * alpha
    green = np.clip(1.0 - heat, 0, 1) * 0.85
    rgb = np.stack([g * (1 - a) + a, g * (1 - a) + green * a, g * (1 - a)], axis=-1)
    return Image.fromarray((rgb * 255).astype(np.uint8))


def _view_label(m: Mammogram) -> str:
    return " ".join(x for x in ((m.laterality.value if m.laterality else ""), (m.view.value if m.view else "")) if x)


def inspection(i: Inspection) -> schemas.InspectedImage:
    m = i.mammogram
    if m is None:
        return schemas.InspectedImage(name=i.name, side="", view="", kind="", preview="", problem=i.problem)
    return schemas.InspectedImage(
        name=i.name, side=m.laterality.value if m.laterality else "", view=m.view.value if m.view else "",
        kind="dicom" if m.source_format is SourceFormat.DICOM else "image",
        preview=_data_url(Image.fromarray(m.pixels), max_side=480), problem="")


def image_to_label(position: int, m: Mammogram) -> schemas.ImageToLabel:
    return schemas.ImageToLabel(position=position, name=m.name, side=m.laterality.value if m.laterality else "",
                                preview=_data_url(Image.fromarray(m.pixels), max_side=320))


def demo_case(case: DemoCase) -> schemas.DemoCaseOut:
    return schemas.DemoCaseOut(id=case.id, title=case.title, subtitle=case.subtitle,
                               source=case.source, selection=case.selection)


def analysis(report: AnalysisReport) -> schemas.AnalysisOut:
    perf = report.policy.performance
    results = [
        schemas.ViewResult(
            name=a.mammogram.name,
            view=_view_label(a.mammogram),
            side=a.mammogram.laterality.value if a.mammogram.laterality else "",
            kind="dicom" if a.mammogram.source_format is SourceFormat.DICOM else "image",
            warnings=list(a.mammogram.warnings),
            cancer=a.findings.cancer.value,
            mass=a.findings.mass.value,
            calcification=a.findings.calcification.value,
            cancer_rate_in_study=report.policy.view_cancer_rate(a),
            image=_data_url(Image.fromarray(a.mammogram.pixels).convert("RGB")),
            overlay=_data_url(overlay(a.mammogram.pixels, a.findings.heatmap)),
        )
        for a in report.assessments
    ]
    breasts = [
        schemas.BreastResult(
            side=v.laterality.value if v.laterality else "",
            views=len(v.assessments), score=v.score, flagged=v.suspicious,
            outcome=v.outcome.value,
            names=[a.mammogram.name for a in v.assessments], cancer_rate_in_study=v.cancer_rate_in_study,
        )
        for v in report.verdicts
    ]
    case = None
    if report.demo_case:
        c, t = report.demo_case, report.demo_case.truth
        case = schemas.DemoCaseResult(
            **demo_case(c),
            truth=schemas.Truth(label=t.result.value, side=t.laterality.value, age=t.age, abnormality=t.abnormality),
        )
    return schemas.AnalysisOut(
        results=results,
        breasts=breasts,
        problems=[schemas.Problem(name=n, problem=p) for n, p in report.problems],
        evaluation=schemas.Evaluation(
            threshold=report.policy.threshold, sensitivity=perf.sensitivity, specificity=perf.specificity,
            flagged_benign=perf.benign_flagged, auc_malignant_vs_normal=perf.auc_cancer_vs_normal,
            auc_malignant_vs_benign=perf.auc_cancer_vs_benign, dataset=perf.dataset, n=perf.counts,
            patients=perf.patients, african_patients=perf.african_patients,
            views_disagree=perf.views_disagree,
            study_prevalence=report.policy.calibration.prevalence if report.policy.calibration else None,
        ),
        model=report.model_name,
        case=case,
        patient=schemas.PatientOut(**vars(report.patient)) if report.patient else None,
    )


def chest_analysis(report: ChestReport) -> schemas.ChestAnalysisOut:
    patient = report.scan.patient
    return schemas.ChestAnalysisOut(
        patient=schemas.ChestPatient(**vars(patient)) if patient else None,
        slices=len(report.scan.slices),
        risks=[schemas.RiskInYears(years=year, risk=risk) for year, risk in enumerate(report.risk.by_year, 1)],
        warnings=list(report.scan.warnings),
        problems=[schemas.Problem(name=n, problem=p) for n, p in report.problems],
        model=report.model_name,
        population=report.population,
    )
