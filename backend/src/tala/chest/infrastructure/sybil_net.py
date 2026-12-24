"""Sybil's network, for its published checkpoints: a 3-D ResNet-18, attention over the scan, then a risk that can only
grow with the years.

Rewritten from https://github.com/reginabarzilaygroup/Sybil (MIT, commit d9fc81b; packaging/NOTICE.txt) and
torchvision's r3d_18 (BSD 3-Clause), because Sybil's package needs Python 3.10 and PyTorch 1.13, and downloads weights
that its checkpoints then replace. Names of the layers are those of the checkpoints: do not change them.
"""
from __future__ import annotations

import torch
from torch import nn

CHANNELS = 512
YEARS = 6


def _conv(inputs: int, outputs: int, stride: int) -> list[nn.Module]:
    return [nn.Conv3d(inputs, outputs, 3, stride, padding=1, bias=False), nn.BatchNorm3d(outputs)]


class _Block(nn.Module):
    def __init__(self, inputs: int, outputs: int, stride: int):
        super().__init__()
        self.conv1 = nn.Sequential(*_conv(inputs, outputs, stride), nn.ReLU(inplace=True))
        self.conv2 = nn.Sequential(*_conv(outputs, outputs, 1))
        self.downsample = None
        if stride != 1 or inputs != outputs:
            self.downsample = nn.Sequential(nn.Conv3d(inputs, outputs, 1, stride, bias=False), nn.BatchNorm3d(outputs))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        shortcut = x if self.downsample is None else self.downsample(x)
        return torch.relu(self.conv2(self.conv1(x)) + shortcut)


def _encoder() -> nn.Sequential:
    stem = nn.Sequential(nn.Conv3d(3, 64, (3, 7, 7), (1, 2, 2), (1, 3, 3), bias=False), nn.BatchNorm3d(64),
                         nn.ReLU(inplace=True))
    sizes = [(64, 64, 1), (64, 128, 2), (128, 256, 2), (256, CHANNELS, 2)]
    return nn.Sequential(stem, *(nn.Sequential(_Block(i, o, s), _Block(o, o, 1)) for i, o, s in sizes))


class _Attention(nn.Module):
    """Weighted mean over the last dimension: (batch, channels, n) -> (batch, channels)."""

    def __init__(self):
        super().__init__()
        self.attention_fc = nn.Linear(CHANNELS, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        weights = torch.softmax(self.attention_fc(x.transpose(1, 2)).transpose(1, 2), dim=-1)
        return (x * weights).sum(-1)


class _ConvAttention(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1d = nn.Conv1d(CHANNELS, CHANNELS, 11, padding=5, bias=False)
        self.aggregate = _Attention()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.aggregate(self.conv1d(x))


class _Pool(nn.Module):
    def __init__(self):
        super().__init__()
        self.image_pool1 = _Attention()
        self.volume_pool1 = _Attention()
        self.volume_pool2 = _ConvAttention()
        self.multi_img_hidden_fc = nn.Linear(2 * CHANNELS, CHANNELS)  # in the checkpoints, but not used for the risk
        self.hidden_fc = nn.Linear(3 * CHANNELS, CHANNELS)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        batch, channels, slices = x.shape[:3]
        by_slice = x.transpose(1, 2).reshape(batch * slices, channels, -1)
        attended = self.image_pool1(by_slice).view(batch, slices, channels).transpose(1, 2)
        strongest = x.flatten(3).amax(-1)
        return self.hidden_fc(torch.cat(
            [self.volume_pool1(attended), self.volume_pool2(strongest), x.flatten(2).amax(-1)], dim=-1))


class _RiskByYear(nn.Module):
    """Each year adds something to the year before, never less than nothing."""

    def __init__(self):
        super().__init__()
        self.hazard_fc = nn.Linear(CHANNELS, YEARS)
        self.base_hazard_fc = nn.Linear(CHANNELS, 1)
        self.upper_triagular_mask = nn.Parameter(torch.ones(YEARS, YEARS).triu(), requires_grad=False)  # their spelling

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.relu(self.hazard_fc(x)) @ self.upper_triagular_mask + self.base_hazard_fc(x)


class SybilNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.image_encoder = _encoder()
        self.pool = _Pool()
        self.prob_of_failure_layer = _RiskByYear()

    def forward(self, volume: torch.Tensor) -> torch.Tensor:
        """(batch, 3, slices, rows, columns) -> (batch, years), before calibration."""
        return torch.sigmoid(self.prob_of_failure_layer(torch.relu(self.pool(self.image_encoder(volume)))))
