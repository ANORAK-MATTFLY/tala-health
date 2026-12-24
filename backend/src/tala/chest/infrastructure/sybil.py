"""RiskModel adapter: Sybil, five networks whose mean is calibrated (Mikhael et al., Journal of Clinical Oncology 2023).

Code and weights: MIT. See docs/licences.md.
"""
from __future__ import annotations

import argparse
import codecs
import json
from pathlib import Path

import numpy as np
import torch

from tala.chest.domain.errors import ModelNotInstalled
from tala.chest.domain.model import ChestScan, LungCancerRisk
from tala.chest.infrastructure.sybil_net import YEARS, SybilNet
from tala.chest.infrastructure.volume import volume
from tala.chest.infrastructure.weights import CALIBRATION, is_installed


def _load(checkpoint: Path) -> SybilNet:
    # Checkpoints are pickles, which can run code. PyTorch only accepts plain tensors here, and what these ones add: the
    # training options, with one NumPy number.
    allowed = [argparse.Namespace, codecs.encode, np.dtype, type(np.dtype("float64")),
               (np._core.multiarray.scalar, "numpy.core.multiarray.scalar")]
    with torch.serialization.safe_globals(allowed):
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)["state_dict"]
    network = SybilNet()
    network.load_state_dict({name.removeprefix("model."): value for name, value in state.items()}, strict=True)
    return network.eval()


class Calibration:
    """For each year, the mean of five curves that turn a score into a risk. They are staircases: a small change of the
    score can change nothing, or jump a step."""

    def __init__(self, path: Path):
        curves = json.loads(path.read_text(encoding="utf-8"))
        self._curves = [curves[f"Year{year + 1}"] for year in range(YEARS)]

    def risk(self, scores: np.ndarray) -> tuple[float, ...]:
        return tuple(float(np.mean([self._read(curve, score) for curve in curves]))
                     for curves, score in zip(self._curves, scores, strict=True))

    @staticmethod
    def _read(curve: dict, score: float) -> float:
        x = score * np.ravel(curve["coef"])[0] + np.ravel(curve["intercept"])[0]
        return float(np.interp(np.clip(x, curve["x_min"], curve["x_max"]), curve["x0"], curve["y0"]))


class SybilRiskModel:
    model_name = "Sybil 1.5 (5 réseaux)"
    population = ("Modèle mis au point aux États-Unis, avec des scanners faible dose de fumeurs et d'anciens fumeurs "
                  "de 55 à 74 ans. Il n'a pas été évalué sur des patients africains.")

    def __init__(self, weights: Path, device: str | None = None):
        if not is_installed(weights):
            raise ModelNotInstalled
        self._device = torch.device(device or ("mps" if torch.backends.mps.is_available() else "cpu"))
        self._networks = [_load(path).to(self._device) for path in sorted(weights.glob("*.ckpt"))]
        self._calibration = Calibration(weights / CALIBRATION)

    def assess(self, scan: ChestScan) -> LungCancerRisk:
        return LungCancerRisk(self._calibration.risk(self.scores(scan)))

    @torch.inference_mode()
    def scores(self, scan: ChestScan) -> np.ndarray:
        """Before calibration: the mean of the networks, for each year."""
        x = volume(scan).to(self._device)
        return np.mean([network(x)[0].cpu().double().numpy() for network in self._networks], axis=0)
