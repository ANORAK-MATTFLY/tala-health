"""The scan as Sybil was trained to see it: 200 slices of 256 x 256, at fixed distances.

Sybil does this with torchio 0.18.74. Later versions of torchio round the size of the grid differently, which moves the
image slightly: on Sybil's example scan, the score before calibration goes from 0.290 to 0.327, without any error. So
the original rule is written here, with PyTorch alone, and tests/unit/test_chest_volume.py holds it in place.
"""
from __future__ import annotations

import math

import torch

from tala.chest.domain.model import ChestScan

SIZE = (256, 256, 200)  # rows, columns, slices
SPACING_MM = (0.703125, 0.703125, 2.5)


def volume(scan: ChestScan) -> torch.Tensor:
    """(1, 3, slices, rows, columns)."""
    x = torch.stack([torch.from_numpy(s.pixels) for s in scan.slices], dim=-1).double()
    first = scan.slices[0]
    # As Sybil does, and therefore as it was trained: the distance between pixels is the one before the slices were
    # reduced to 256 x 256, and the distance between slices is their thickness.
    # Rounded to 32 bits as it does: 125 slices of 1.2 mm then make 61 slices of 2.5 mm, not 60.
    spacing = torch.tensor((*first.pixel_spacing, first.thickness), dtype=torch.float32).tolist()
    for dim in range(3):
        x = resample(x, dim, spacing[dim], SPACING_MM[dim])
    for dim in range(3):
        x = fit(x, dim, SIZE[dim])
    return x.float().permute(2, 0, 1)[None, None].expand(1, 3, -1, -1, -1).contiguous()


def resample(x: torch.Tensor, dim: int, old: float, new: float) -> torch.Tensor:
    """Linear, along one dimension. The first and last points may fall outside the image: 0 there."""
    n = x.shape[dim]
    points = (torch.arange(math.ceil(n * old / new), dtype=torch.float64) * new + 0.5 * (new - old)) / old
    inside = (points >= -0.5) & (points < n - 0.5)
    points = points.clamp(0, n - 1)
    before = points.floor().long()
    after = (before + 1).clamp(max=n - 1)
    shape = [1, 1, 1]
    shape[dim] = -1
    weight = (points - before).view(shape)
    return (x.index_select(dim, before) * (1 - weight) + x.index_select(dim, after) * weight) * inside.view(shape)


def fit(x: torch.Tensor, dim: int, size: int) -> torch.Tensor:
    """Cut or fill with 0 on both sides, to this size."""
    missing = size - x.shape[dim]
    if missing <= 0:
        return x.narrow(dim, math.ceil(-missing / 2), size)
    before = math.ceil(missing / 2)
    padding = [0] * 6  # last dimension first
    padding[2 * (2 - dim):2 * (2 - dim) + 2] = [before, missing - before]
    return torch.nn.functional.pad(x, padding)
