"""CancerDetector adapter: the Mammo-CLIP fine-tuned classifiers (EfficientNet-B5, fold 0, trained on RSNA).

LICENCE: Mammo-CLIP code and weights are CC BY-NC-SA 4.0 (non-commercial). Internal evaluation only until
BatmanLab grants permission; see docs/licences.md.

Anti-corruption layer: Mammo-CLIP's `breastclip` package imports a whole training stack. We load only the two
plain-PyTorch files that define the encoder, and rebuild the network the way its loader does for this checkpoint
(`tf_efficientnet_b5_ns-detect`: EfficientNet.from_name("efficientnet-b5", num_classes=1), out_dim 2048),
without downloading ImageNet weights, since the checkpoint replaces them all.

Preprocessing copies Mammo-CLIP's training code (Datasets/dataset_concepts.py): RGB, min-max to [0, 1], then
(x - 0.3089) / 0.2505. The heatmap is a class activation map: the encoder averages its last feature map before
one linear layer, so applying that layer at every position shows exactly which regions raise the score.
"""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

import numpy as np
import torch

from tala.breast.domain.model import Findings, Mammogram, Probability

MEAN, STD = 0.3089279, 0.25053555408335154
TASKS = ("cancer", "mass", "calcification")
_PKG = "_tala_mammo_clip_effnet"


def _load_efficientnet_class(mammo_clip_src: Path):
    modules_dir = mammo_clip_src / "codebase" / "breastclip" / "model" / "modules"
    if _PKG not in sys.modules:
        pkg = types.ModuleType(_PKG)
        pkg.__path__ = [str(modules_dir)]  # a package without running breastclip/__init__.py
        sys.modules[_PKG] = pkg
    return importlib.import_module(f"{_PKG}.efficientnet_custom").EfficientNet


def _device(name: str | None) -> torch.device:
    return torch.device(name or ("mps" if torch.backends.mps.is_available() else "cpu"))


class _Classifier(torch.nn.Module):
    def __init__(self, efficientnet_cls, checkpoint: Path):
        super().__init__()
        self.encoder = efficientnet_cls.from_name("efficientnet-b5", num_classes=1)
        self.head = torch.nn.Linear(2048, 1)
        # Checkpoints are pickles: load only the official Hugging Face copies (see docs/models.md).
        state = torch.load(checkpoint, map_location="cpu", weights_only=False)["model"]
        self.encoder.load_state_dict(
            {k.split(".", 1)[1]: v for k, v in state.items() if k.startswith("image_encoder.")}, strict=True)
        self.head.weight.data = state["classifier.classification_head.weight"]
        self.head.bias.data = state["classifier.classification_head.bias"]
        self.eval()

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        pooled, feature_map = self.encoder({"image": x, "breast_clip_train_mode": True})
        logit = self.head(pooled)[:, 0]
        cam = torch.einsum("bchw,c->bhw", feature_map, self.head.weight[0]) + self.head.bias[0]
        return logit, cam


class MammoClipDetector:
    """Mammo-CLIP's three classifiers. `cancer_head` optionally replaces the cancer classifier's final linear layer
    with one re-trained on local data (research/finetune): same shape, so the heatmap still works."""

    def __init__(self, weights_dir: Path, mammo_clip_src: Path, cancer_head: Path | None = None,
                 device: str | None = None):
        efficientnet = _load_efficientnet_class(mammo_clip_src)
        self._device = _device(device)
        self._models = {}
        for task in TASKS:
            checkpoint = next((weights_dir / task).glob("*.pth"))
            self._models[task] = _Classifier(efficientnet, checkpoint).to(self._device)
        self.model_name = "Mammo-CLIP EfficientNet-B5, fine-tuned on RSNA (fold 0)"
        if cancer_head is not None:
            head = torch.load(cancer_head, map_location="cpu", weights_only=True)
            cancer = self._models["cancer"]
            cancer.head.weight.data = head["weight"].reshape(1, -1).float().to(self._device)
            cancer.head.bias.data = head["bias"].reshape(1).float().to(self._device)
            self.model_name += f" + tête adaptée ({cancer_head.stem})"

    @staticmethod
    def _to_tensor(pixels: np.ndarray) -> torch.Tensor:
        arr = np.repeat(pixels.astype(np.float32)[..., None], 3, axis=2)
        arr -= arr.min()
        arr /= max(float(arr.max()), 1e-6)
        arr = (arr - MEAN) / STD
        return torch.from_numpy(arr).permute(2, 0, 1)[None]

    @torch.no_grad()
    def assess(self, mammogram: Mammogram) -> Findings:
        return self.assess_with_embedding(mammogram)[0]

    @torch.no_grad()
    def assess_with_embedding(self, mammogram: Mammogram) -> tuple[Findings, np.ndarray]:
        """Findings plus the 2048-d pooled features the cancer head reads (used to re-train that head)."""
        x = self._to_tensor(mammogram.pixels).to(self._device)
        probs, heatmap, embedding = {}, None, None
        for task, model in self._models.items():
            if task == "cancer":
                pooled, feature_map = model.encoder({"image": x, "breast_clip_train_mode": True})
                logit = model.head(pooled)[:, 0]
                cam = torch.einsum("bchw,c->bhw", feature_map, model.head.weight[0]) + model.head.bias[0]
                c = torch.relu(cam[0])
                heatmap = (c / c.max() if c.max() > 0 else c).float().cpu().numpy()
                embedding = pooled[0].float().cpu().numpy()
            else:
                logit, _ = model(x)
            probs[task] = float(torch.sigmoid(logit)[0])
        findings = Findings(
            cancer=Probability(probs["cancer"]),
            mass=Probability(probs["mass"]),
            calcification=Probability(probs["calcification"]),
            heatmap=heatmap,
        )
        return findings, embedding
