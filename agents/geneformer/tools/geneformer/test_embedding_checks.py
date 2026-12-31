"""Offline device-contract tests. No torch, model, dataset or GPU is used."""

from contextlib import contextmanager
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace

import numpy as np
import pytest


check = run_path(str(Path(__file__).parent / "app" / "embedding_checks.py"))["checked_embedding_values"]


def tensor(device):
    kind, _, index = device.partition(":")
    return SimpleNamespace(device=SimpleNamespace(type=kind, index=index or None))


class HookedModule:
    def __init__(self, device="cuda"):
        self.parameter = tensor(device)
        self.hook = None

    def parameters(self):
        return iter([self.parameter])

    @contextmanager
    def register_forward_hook(self, hook, *, with_kwargs):
        assert with_kwargs and self.hook is None
        self.hook = hook
        try:
            yield
        finally:
            self.hook = None

    def forward_event(self, input_device="cuda", output_device="cuda", *, rows=2, positional=False, hidden_rows=None):
        inputs, hidden = tensor(input_device), tensor(output_device)
        inputs.shape = (rows, 5)
        hidden.shape = (rows if hidden_rows is None else hidden_rows, 5, 32)
        args, kwargs = ((inputs,), {}) if positional else ((), {"input_ids": inputs})
        self.hook(self, args, kwargs, SimpleNamespace(hidden_states=(hidden,)))


def result(array, device="cpu"):
    host = SimpleNamespace(numpy=lambda: array)
    return SimpleNamespace(device=device, shape=array.shape, detach=lambda: SimpleNamespace(cpu=lambda: host))


@pytest.mark.parametrize("storage", ["cpu", "cuda:0"])
def test_result_storage_is_independent_of_observed_forwards(storage):
    array = np.arange(128).reshape(4, 32)
    model = HookedModule()

    def extract(module, unused, **options):
        module.forward_event(rows=3, positional=True)
        module.forward_event(rows=1)
        return result(array, storage)

    values, evidence = check(model, extract, None, layer_to_quant=-1)
    np.testing.assert_array_equal(values, array)
    assert evidence == {"embedding_cuda_forwards": 2, "embedding_return_device": storage}
    assert model.hook is None


@pytest.mark.parametrize("param,inputs,hidden", [("cpu", "cuda", "cuda"), ("cuda", "cpu", "cuda"),
                                                  ("cuda", "cuda", "cpu"), ("cuda:0", "cuda:1", "cuda:0"),
                                                  ("cuda:0", "cuda:0", "cuda:1")])
def test_cpu_forward_rejected_regardless_of_result_device(param, inputs, hidden):
    model = HookedModule(param)

    def extract(module, unused, **options):
        if param == "cuda":
            module.forward_event()  # One good batch cannot excuse a later fallback.
        module.forward_event(inputs, hidden)
        return result(np.arange(128).reshape(4, 32), "cuda:0")

    with pytest.raises(RuntimeError, match="same CUDA device"):
        check(model, extract, None, layer_to_quant=-1)
    assert model.hook is None


def test_cpu_parameter_after_first_cuda_parameter_is_rejected():
    model = HookedModule()
    model.parameters = lambda: iter([tensor("cuda"), tensor("cpu")])

    def extract(module, unused, **options):
        module.forward_event(rows=4)
        return result(np.arange(128).reshape(4, 32))

    with pytest.raises(RuntimeError, match="same CUDA device"):
        check(model, extract, None, layer_to_quant=-1)
    assert model.hook is None


@pytest.mark.parametrize("inputs,hidden,reason", [(2, 2, "cover"), (4, 2, "batch sizes"), (0, 0, "batch sizes")])
def test_return_shape_alone_does_not_prove_all_rows_went_through_cuda(inputs, hidden, reason):
    model = HookedModule()

    def extract(module, unused, **options):
        module.forward_event(rows=inputs, hidden_rows=hidden)
        return result(np.arange(128).reshape(4, 32), "cuda:0")

    with pytest.raises(RuntimeError, match=reason):
        check(model, extract, None, layer_to_quant=-1)
    assert model.hook is None


def test_no_forward_or_extractor_failure_does_not_leave_a_hook():
    model = HookedModule()
    with pytest.raises(RuntimeError, match="No model forward"):
        check(model, lambda *a, **k: result(np.ones((4, 32)), "cuda:0"), None, layer_to_quant=-1)
    assert model.hook is None

    def fail(*args, **kwargs):
        raise ValueError("extract failed")

    with pytest.raises(ValueError, match="extract failed"):
        check(model, fail, None, layer_to_quant=-1)
    assert model.hook is None


@pytest.mark.parametrize("array,reason", [(np.ones((32, 4)), "shape"), (np.ones((4, 32)), "Invalid"),
                                         (np.full((4, 32), np.nan), "Invalid")])
def test_observed_forward_does_not_excuse_invalid_result(array, reason):
    def extract(module, unused, **options):
        module.forward_event(rows=4)
        return result(array)

    with pytest.raises(RuntimeError, match=reason):
        check(HookedModule(), extract, None, layer_to_quant=-1)