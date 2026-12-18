import math
import sys

import torch


def check_attention_equivalence(model, device):
    """Compare native packed attention against dense, valid-token reference math."""
    attention = model.encoder.layer[0].attention.self
    module = sys.modules[type(attention).__module__]
    if module.flash_attn_qkvpacked_func is not None:
        raise RuntimeError("The explicit native PyTorch attention backend is not selected")
    if attention.p_dropout != model.config.attention_probs_dropout_prob:
        raise RuntimeError("The checkpoint's configured attention dropout was changed")
    attention.eval()
    heads = attention.num_attention_heads
    dim = attention.attention_head_size
    hidden = torch.linspace(-0.2, 0.3, 8 * heads * dim, device=device).reshape(8, heads * dim)
    hidden.requires_grad_(True)
    mask = torch.tensor([[1, 1, 1, 1, 1], [1, 1, 1, 0, 0]], device=device)
    indices = mask.flatten().nonzero().flatten()
    offsets = torch.tensor([0, 5, 8], device=device, dtype=torch.int32)
    positions = torch.arange(5, device=device)
    distances = (positions[:, None] - positions[None, :]).abs().float()
    slopes = torch.arange(1, heads + 1, device=device).float() / heads
    bias = (-slopes[:, None, None] * distances).unsqueeze(0).repeat(2, 1, 1, 1)
    bias = bias.masked_fill(mask[:, None, None, :].eq(0), -10000)
    native = attention(hidden, offsets, 5, indices, mask, bias)
    projected = attention.Wqkv(hidden).reshape(8, 3, heads, dim)
    reference_parts = []
    start = 0
    for batch, length in enumerate((5, 3)):
        qkv = projected[start:start + length]
        q, k, v = (qkv[:, i].transpose(0, 1) for i in range(3))
        scores = torch.einsum("hid,hjd->hij", q, k) / math.sqrt(dim)
        probabilities = torch.softmax(scores + bias[batch, :, :length, :length], dim=-1)
        reference_parts.append(torch.einsum("hij,hjd->hid", probabilities, v)
                               .transpose(0, 1).reshape(length, heads * dim))
        start += length
    reference = torch.cat(reference_parts)
    torch.testing.assert_close(native, reference, rtol=1e-4, atol=1e-5)
    native_gradient = torch.autograd.grad(native.square().sum(), hidden)[0]
    reference_gradient = torch.autograd.grad(reference.square().sum(), hidden)[0]
    torch.testing.assert_close(native_gradient, reference_gradient, rtol=2e-4, atol=2e-5)
    if native.device.type != torch.device(device).type or not torch.isfinite(native).all():
        raise RuntimeError("Invalid native attention device or finite output")
    return {"forward_max_error": float((native - reference).abs().max().detach().cpu()),
            "gradient_max_error": float((native_gradient - reference_gradient).abs().max().detach().cpu())}
