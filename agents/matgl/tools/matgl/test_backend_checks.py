"""Offline DGL packaging and smoke-entrypoint contracts; devices and operators are doubles."""

import importlib.metadata
import sys
from pathlib import Path
from runpy import run_path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest


APP = Path(__file__).parent / "app"


@pytest.fixture
def backend(monkeypatch):
    versions = {"dgl": "1.1.3", "matgl": "1.0.0"}
    torch = SimpleNamespace(__version__="2.2.0", version=SimpleNamespace(cuda="12.1"))
    dgl = SimpleNamespace(backend=SimpleNamespace(backend_name="pytorch"), get_global_func=Mock())
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "dgl", dgl)
    monkeypatch.setattr(importlib.metadata, "version", versions.__getitem__)
    checks = SimpleNamespace(**run_path(str(APP / "backend_checks.py")))
    return checks, versions, dgl, torch


@pytest.mark.parametrize("metadata", ["1.1.3", "1.1.3+cu121"])
def test_supported_metadata_still_requires_native_cuda(backend, metadata):
    checks, versions, dgl, torch = backend
    versions["dgl"] = metadata
    torch.__version__ = "2.2.0+cu121"
    checks.verify_backend()  # No torch.cuda/device allocation on the build host.
    dgl.get_global_func.assert_called_once_with("device_api.cuda", allow_missing=True)
    dgl.get_global_func.return_value = None
    with pytest.raises(RuntimeError, match="no native CUDA"):
        checks.verify_backend()


@pytest.mark.parametrize("dgl,torch,cuda,matgl", [
    ("1.1.3+cpu", "2.2.0", "12.1", "1.0.0"), ("1.1.3+cu118", "2.2.0", "12.1", "1.0.0"),
    ("1.1.4", "2.2.0", "12.1", "1.0.0"), ("1.1.3", "2.2.0+cpu", "12.1", "1.0.0"),
    ("1.1.3", "2.2.1", "12.1", "1.0.0"), ("1.1.3", "2.2.0", None, "1.0.0"),
    ("1.1.3", "2.2.0", "12.4", "1.0.0"), ("1.1.3", "2.2.0", "12.1", "1.1.0"),
    ("1.1.3+cu121.extra", "2.2.0", "12.1", "1.0.0"), ("1.1.3", "2.2.0+cu118", "12.1", "1.0.0"),
])
def test_conflicting_versions_fail(dgl, torch, cuda, matgl):
    # This pure version check must also be importable without DGL or Torch.
    validate = run_path(str(APP / "backend_checks.py"))["validate_backend_versions"]
    with pytest.raises(RuntimeError, match="Expected MatGL"):
        validate(dgl, torch, cuda, matgl)


def test_non_pytorch_backend_fails(backend):
    checks, _, dgl, _ = backend
    dgl.backend.backend_name = "mxnet"
    with pytest.raises(RuntimeError, match="PyTorch backend"):
        checks.verify_backend()


@pytest.mark.parametrize("requested,graph_device,result_device,correct,valid", [
    ("cpu", "cpu", "cpu", True, True), ("cuda", "cuda:0", "cuda:0", True, True),
    ("cuda", "cpu", "cpu", True, False), ("cuda", "cuda:0", "cpu", True, False),
    ("cuda", "cuda:0", "cuda:1", True, False), ("cuda", "cuda:0", "cuda:0", False, False),
])
def test_message_passing_requires_device_and_correct_values(backend, requested, graph_device, result_device, correct, valid):
    checks, _, dgl, torch = backend

    def device_info(name):
        kind, _, index = name.partition(":")
        return SimpleNamespace(type=kind, index=index or ("0" if kind == "cuda" else None))

    def tensor(values, *, device):
        return SimpleNamespace(values=values, device=device_info(device))

    graph = SimpleNamespace(device=device_info(graph_device), ndata={})

    def update_all(message, reduction):
        assert message == ("x", "message") and reduction == ("message", "y")
        values = graph.ndata["x"].values
        graph.ndata["y"] = tensor(values[::-1] if correct else values, device=result_device)

    graph.update_all = update_all
    dgl.graph = Mock(return_value=graph)
    dgl.function = SimpleNamespace(copy_u=lambda *args: args, sum=lambda *args: args)
    torch.tensor = tensor
    torch.equal = lambda a, b: a == b
    if valid:
        checks.verify_message_passing(requested)
    else:
        with pytest.raises(RuntimeError, match="message passing"):
            checks.verify_message_passing(requested)
    dgl.graph.assert_called_once_with(([0, 1], [1, 0]), num_nodes=2, device=requested)


@pytest.mark.parametrize("entry,device", [("build_smoke.py", "cpu"), ("gpu_smoke.py", "cuda")])
def test_entrypoints_do_not_publish_success_after_graph_failure(monkeypatch, entry, device):
    probe = Mock(side_effect=RuntimeError("graph failed"))
    finish = Mock()
    calculate = Mock()
    for name, module in {
        "backend_checks": SimpleNamespace(verify_backend=Mock(), verify_message_passing=probe),
        "runtime_utils": SimpleNamespace(begin=Mock(), require_torch_gpu=Mock(), finish=finish),
        "scientific": SimpleNamespace(calculate=calculate), "torch": SimpleNamespace(),
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    with pytest.raises(RuntimeError, match="graph failed"):
        run_path(str(APP / entry), run_name="__main__")
    probe.assert_called_once_with(device)
    calculate.assert_not_called()
    finish.assert_not_called()


@pytest.mark.parametrize("installed,broken_class", [
    ("2.6.6", None), ("2.0.9", None), ("2.6.6", "ModelLightningModule"),
    ("2.6.6", "PotentialLightningModule"),
])
def test_build_keeps_lightning_version_and_both_module_contracts(monkeypatch, installed, broken_class):
    lightning = ModuleType("pytorch_lightning")
    lightning.LightningModule = type("LightningModule", (), {})
    training = ModuleType("matgl.utils.training")
    for name in ("ModelLightningModule", "PotentialLightningModule"):
        base = object if name == broken_class else lightning.LightningModule
        setattr(training, name, type(name, (base,), {}))

    check_backend, probe, calculate = Mock(), Mock(), Mock()
    for name, module in {
        "pytorch_lightning": lightning, "matgl": ModuleType("matgl"), "matgl.utils": ModuleType("matgl.utils"),
        "matgl.utils.training": training, "scientific": SimpleNamespace(calculate=calculate),
        "backend_checks": SimpleNamespace(verify_backend=check_backend, verify_message_passing=probe),
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(importlib.metadata, "version", {"pytorch-lightning": installed}.__getitem__)
    if installed == "2.6.6" and broken_class is None:
        run_path(str(APP / "build_smoke.py"), run_name="__main__")
        calculate.assert_called_once_with("cpu")
    else:
        with pytest.raises(RuntimeError, match="Expected Lightning"):
            run_path(str(APP / "build_smoke.py"), run_name="__main__")
        calculate.assert_not_called()
    check_backend.assert_called_once_with()
    probe.assert_called_once_with("cpu")