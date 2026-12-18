"""Composition root: the only place that knows which adapters are used.

Tests replace `use_cases` with fakes, so they never load the model.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from functools import cache

from tala.breast.application.analyze import AnalyzeMammograms, Inspection, RunDemoCase, inspect
from tala.breast.domain.model import ViewLabel
from tala.breast.infrastructure.demo_cases import FileSystemDemoCaseCatalog
from tala.shared.config import Settings
from tala.updates.installed_model import describe

log = logging.getLogger("tala")


@dataclass(frozen=True)
class UseCases:
    analyze: AnalyzeMammograms
    demo_cases: RunDemoCase


def build_use_cases(settings: Settings) -> UseCases:
    from tala.breast.infrastructure.decoders import MammoFmDecoder
    from tala.breast.infrastructure.mammo_clip import MammoClipDetector
    from tala.breast.infrastructure.model_card import load_alert_policy

    policy = load_alert_policy(settings.model_card, settings.cancer_head)  # first: a mistake here stops at once
    started = time.time()
    detector = MammoClipDetector(settings.mammo_clip_weights, settings.mammo_clip_src, settings.cancer_head,
                                 settings.device)
    if settings.model_dir:  # each exam says which model gave its result
        detector.model_name += f", modèle {describe(settings.model_dir)['version']}"
    log.info("Mammo-CLIP classifiers loaded in %.1fs", time.time() - started)
    analyze = AnalyzeMammograms(MammoFmDecoder(), detector, policy)
    return UseCases(analyze, RunDemoCase(demo_cases(settings), analyze))


def prepare_images(uploads: list[tuple[str, bytes]], labels: dict[int, ViewLabel]) -> list[dict]:
    """Anonymised copies for TALA Central. Does not need the model."""
    from tala.breast.infrastructure import training_images
    from tala.breast.infrastructure.decoders import MammoFmDecoder

    return training_images.prepare(MammoFmDecoder(), uploads, labels)


def inspect_images(uploads: list[tuple[str, bytes]]) -> list[Inspection]:
    """What each file shows, for the app to put it in its place. Does not need the model."""
    from tala.breast.infrastructure.decoders import MammoFmDecoder

    return inspect(MammoFmDecoder(), uploads)


def demo_cases(settings: Settings) -> FileSystemDemoCaseCatalog:
    return FileSystemDemoCaseCatalog(settings.demo_cases_dir)


_loading = threading.Lock()


def use_cases() -> UseCases:
    """Loaded once per process: by asgi.py at start, or on the first request under `manage.py runserver`."""
    with _loading:  # two first requests at once must not load the model twice
        return _load()


@cache
def _load() -> UseCases:
    return build_use_cases(Settings.from_env())
