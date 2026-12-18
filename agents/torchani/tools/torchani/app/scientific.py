from __future__ import annotations

from pathlib import Path

import torch
import torchani

from runtime_utils import check_finite


def model(device: str):
    resources = Path(torchani.__file__).parent / "resources"
    info = resources / "ani-2x_8x.info"
    if not info.is_file() or info.stat().st_size == 0:
        raise FileNotFoundError("Provisioned immutable ANI-2x model info is missing")
    constants, sae, prefix, count = info.read_text().splitlines()[:4]
    for file in (resources / constants, resources / sae):
        if not file.is_file() or not file.stat().st_size:
            raise FileNotFoundError(file)
    if int(count) != 8:
        raise ValueError("Expected the licensed eight-network ANI-2x ensemble")
    for index in range(8):
        network = resources / f"{prefix}{index}" / "networks"
        if not network.is_dir() or not any(network.glob("*.wparam")):
            raise FileNotFoundError(f"ANI model parameters missing: {network}")
    return torchani.models.ANI2x(periodic_table_index=True).to(device).double()


def calculate(device: str, finite_difference: bool = False) -> dict:
    potential = model(device)
    if next(potential.parameters()).device.type != device:
        raise RuntimeError("ANI model is on the wrong backend device")
    species = torch.tensor([[8, 1, 1]], device=device)
    coordinates = torch.tensor(
        [[[0.0, 0.0, 0.0], [0.9572, 0.0, 0.0], [-0.239, 0.927, 0.0]]],
        dtype=torch.float64, device=device, requires_grad=True,
    )
    energy = potential((species, coordinates)).energies
    forces = -torch.autograd.grad(energy.sum(), coordinates)[0]
    e = float(energy.detach().cpu().item())
    f = forces.detach().cpu().tolist()[0]
    check_finite(e, "ANI energy")
    check_finite(f, "ANI forces")
    if not -100 < e < -50 or forces.shape != (1, 3, 3):
        raise ValueError("Invalid neutral-water ANI energy units or force shape")
    summary = {"tool": "torchani", "device": device, "model": "ANI-2x ensemble",
               "energy_hartree": e, "forces_hartree_per_angstrom": f}
    if finite_difference:
        delta = 1e-4
        plus = coordinates.detach().clone()
        minus = coordinates.detach().clone()
        plus[0, 1, 0] += delta
        minus[0, 1, 0] -= delta
        with torch.no_grad():
            numerical = -(potential((species, plus)).energies - potential((species, minus)).energies) / (2 * delta)
        error = abs(float(numerical.item()) - f[1][0])
        check_finite(error, "ANI force agreement")
        if error > 5e-4:
            raise ValueError("ANI autograd and finite-difference forces disagree")
        summary["force_finite_difference_error_hartree_per_angstrom"] = error
    return summary
