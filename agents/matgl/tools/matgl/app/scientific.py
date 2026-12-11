import json
from importlib.metadata import version
from pathlib import Path

import dgl
import matgl
import torch
from matgl.ext.pymatgen import Structure2Graph
from pymatgen.core import Lattice, Structure

from runtime_utils import check_finite, check_sha256

MODEL_CHECKSUMS = {
    "model.pt": "d4922ab730f066764d461886903756533841264a4ea633fc2e7d47b0eede4e21",
    "state.pt": "a9aa723705bd1a242ec8749332f137811c4a94e17995a564f8f94a9aca68061b",
    "model.json": "0408617094914af6ad42419ec5a5a61c1940a9326191a660989871c824c857f0",
}


def validate_backend_versions(dgl_version: str, torch_version: str, cuda_version: str, matgl_version: str) -> None:
    if (dgl_version, torch_version.split("+")[0], cuda_version, matgl_version) != (
        "1.1.3+cu121", "2.2.0", "12.1", "1.0.0"
    ):
        raise RuntimeError("Expected MatGL1.0.0/DGL1.1.3+cu121/Torch2.2.0 CUDA12.1, never CPU-only DGL")


def verify_backend() -> None:
    validate_backend_versions(version("dgl"), torch.__version__, torch.version.cuda, version("matgl"))
    if dgl.backend.backend_name != "pytorch":
        raise RuntimeError("MatGL requires the genuine DGL PyTorch backend")


def calculate(device: str) -> dict:
    verify_backend()
    model_path = Path("/opt/models/M3GNet-MP-2021.2.8-PES")
    for name in ("model.pt", "state.pt", "model.json"):
        path = model_path / name
        if not path.is_file() or not path.stat().st_size:
            raise FileNotFoundError(f"Provisioned MatGL model missing: {path}")
        check_sha256(str(path), MODEL_CHECKSUMS[name])
    model_info = json.loads((model_path / "model.json").read_text())
    if model_info["@model_version"] != 2 or model_info["kwargs"]["model"]["@model_version"] != 2:
        raise ValueError("MatGL1.0.0 requires its matching version-2 Potential/M3GNet checkpoint")
    potential = matgl.load_model(str(model_path)).to(device).eval()
    if next(potential.parameters()).device.type != device:
        raise RuntimeError("MatGL PES backend did not move to selected device")
    structure = Structure(Lattice.cubic(3.2), ["Mo", "Mo"], [[0, 0, 0], [.5, .5, .5]])
    structure.translate_sites([1], [.01, 0, 0], frac_coords=False)
    graph, lattice, state = Structure2Graph(
        element_types=potential.model.element_types, cutoff=potential.model.cutoff
    ).get_graph(structure)
    graph = graph.to(device)
    lattice = lattice.to(device)
    state = torch.as_tensor(state, device=device, dtype=lattice.dtype)
    result = potential(graph, lattice, state)
    energy, forces, stress = result[:3]
    if any(item.device.type != device for item in (graph, energy, forces, stress)):
        raise RuntimeError("MatGL/DGL graph/energy/force/stress computation fell back to CPU")
    e = float(energy.detach().cpu().item())
    f = forces.detach().cpu().tolist()
    s = stress.detach().cpu().tolist()
    check_finite([e, f, s], "MatGL predictions")
    if forces.shape != (2, 3) or stress.shape != (3, 3) or not -100 < e / 2 < 10:
        raise ValueError("Invalid MatGL energy/force units or shape")
    return {"tool": "matgl", "device": device, "model": "M3GNet-MP-2021.2.8-PES",
            "implementation": "PyTorch/DGL MatGL, not legacy TensorFlow",
            "matgl_version": version("matgl"), "dgl_version": version("dgl"),
            "torch_version": torch.__version__, "cuda_version": torch.version.cuda,
            "energy_eV": e, "forces_eV_per_angstrom": f, "stress_GPa": s}
