"""Checks for the pinned DGL/PyTorch build and the requested execution device."""

from importlib.metadata import version


def validate_backend_versions(dgl_version: str, torch_version: str, cuda_version: str, matgl_version: str) -> None:
    # The pinned wheel is cu121; distribution metadata may omit the local suffix.
    # An explicit CPU or different CUDA tag is not interchangeable with cu121.
    if (dgl_version not in ("1.1.3", "1.1.3+cu121")
            or torch_version not in ("2.2.0", "2.2.0+cu121")
            or cuda_version != "12.1" or matgl_version != "1.0.0"):
        raise RuntimeError(f"Expected MatGL 1.0.0, DGL 1.1.3 and Torch 2.2.0 for CUDA 12.1; "
                           f"got {matgl_version}, {dgl_version}, {torch_version}, CUDA {cuda_version}")


def verify_backend() -> None:
    import dgl
    import torch

    validate_backend_versions(version("dgl"), torch.__version__, torch.version.cuda, version("matgl"))
    if dgl.backend.backend_name != "pytorch":
        raise RuntimeError("MatGL requires the genuine DGL PyTorch backend")
    # Registered by DGL's native CUDA build, not the CPU build. Looking it up
    # does not initialize a device or imply that a GPU operation has run.
    if dgl.get_global_func("device_api.cuda", allow_missing=True) is None:
        raise RuntimeError("The loaded DGL library has no native CUDA device API")


def verify_message_passing(device: str) -> None:
    import dgl
    import torch

    graph = dgl.graph(([0, 1], [1, 0]), num_nodes=2, device=device)
    graph.ndata["x"] = torch.tensor([[1.0], [2.0]], device=device)
    graph.update_all(dgl.function.copy_u("x", "message"), dgl.function.sum("message", "y"))
    result = graph.ndata["y"]
    if (graph.device.type != device or result.device != graph.device
            or not torch.equal(result, torch.tensor([[2.0], [1.0]], device=device))):
        raise RuntimeError(f"DGL message passing did not produce the expected result on {device}")