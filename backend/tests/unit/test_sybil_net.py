"""Working on a scan in parts, to save memory, must give what working on all of it at once gives."""
import pytest
import torch
from torch import nn

from tala.chest.infrastructure.sybil_net import SybilNet, _Conv3d


@pytest.mark.parametrize("slices", [1, 4, 9, 14])
@pytest.mark.parametrize(("kernel", "stride", "padding"), [
    (3, 1, 1), (3, 2, 1), (1, 2, 0), ((3, 7, 7), (1, 2, 2), (1, 3, 3))])
def test_a_convolution_in_parts(slices, kernel, stride, padding):
    torch.manual_seed(0)
    parts = _Conv3d(2, 3, kernel, stride, padding, bias=False)
    x = torch.randn(1, 2, slices, 16, 16)
    whole = nn.functional.conv3d(x, parts.weight, None, parts.stride, parts.padding)
    assert torch.allclose(parts(x), whole, atol=1e-5)


@pytest.mark.parametrize("slices", [7, 20, 47])
@torch.inference_mode()
def test_the_first_layers_in_parts(slices):
    torch.manual_seed(0)
    network = SybilNet().eval()
    x = torch.randn(1, 3, slices, 16, 16)
    assert torch.allclose(network._first_layers(x), network.image_encoder[:2](x), atol=1e-4)
