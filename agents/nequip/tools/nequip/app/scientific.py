from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
from ase import Atoms
from nequip.data import AtomicData, AtomicDataDict
from nequip.data.transforms import TypeMapper
from nequip.model import model_from_config
from nequip.utils.torch_geometric import Batch

from runtime_utils import check_finite


def make_model(device: str):
    torch.set_default_dtype(torch.float64)
    torch.manual_seed(17)
    config = json.loads((Path(__file__).parent / "model_config.json").read_text())
    return model_from_config(config, initialize=True).to(device), config


def graph(distances, device: str):
    mapper = TypeMapper(chemical_symbols=["H"])
    examples = [
        mapper(AtomicData.from_ase(Atoms("H2", positions=[[0, 0, 0], [float(r), 0, 0]]), r_max=3.0))
        for r in distances
    ]
    return AtomicData.to_AtomicDataDict(Batch.from_data_list(examples).to(device))


def predict(model, distances, device: str):
    result = model(graph(distances, device))
    return result[AtomicDataDict.TOTAL_ENERGY_KEY].reshape(-1), result[AtomicDataDict.FORCE_KEY].reshape(-1, 2, 3)


def reference(distances, device: str):
    r = torch.as_tensor(distances, device=device, dtype=torch.float64)
    e = 0.5 * (r - 1.2) ** 2
    f = torch.zeros((len(r), 2, 3), device=device, dtype=torch.float64)
    f[:, 0, 0] = r - 1.2
    f[:, 1, 0] = -(r - 1.2)
    return e, f


def train_and_validate(output: Path, tool: str) -> tuple[dict, dict]:
    model, config = make_model("cuda")
    if next(model.parameters()).device.type != "cuda":
        raise RuntimeError("Scientific model did not move to CUDA")
    distances = np.linspace(1.0, 1.4, 32)
    energies, forces = reference(distances, "cuda")
    optimizer = torch.optim.Adam(model.parameters(), lr=0.005)
    model.train()
    for epoch in range(600):
        optimizer.zero_grad(set_to_none=True)
        e, f = predict(model, distances, "cuda")
        loss = (e - energies).square().mean() + (f - forces).square().mean()
        if not torch.isfinite(loss):
            raise ValueError("Scientific training loss became nonfinite")
        loss.backward()
        optimizer.step()
        if float(loss.detach().item()) < 2e-5:
            break
    model.eval()
    held_out = np.linspace(1.005, 1.395, 17)
    e, f = predict(model, held_out, "cuda")
    expected_e, expected_f = reference(held_out, "cuda")
    energy_rmse = float((e - expected_e).square().mean().sqrt().item())
    force_rmse = float((f - expected_f).square().mean().sqrt().item())
    check_finite([energy_rmse, force_rmse], "held-out errors")
    if energy_rmse > 0.005 or force_rmse > 0.025:
        raise RuntimeError(f"{tool} synthetic training did not converge: E={energy_rmse}, F={force_rmse}")
    energy, force = predict(model, [1.31], "cuda")
    plus, _ = predict(model, [1.3101], "cuda")
    minus, _ = predict(model, [1.3099], "cuda")
    numerical_force = -(plus - minus) / 0.0002
    error = abs(float(numerical_force.item()) - float(force[0, 1, 0].item()))
    check_finite([energy.item(), force.detach().cpu().tolist(), error], "trained energy/forces")
    if error > 1e-3:
        raise ValueError("Trained model forces disagree with finite difference")
    checkpoint = output / "trained_model.pth"
    torch.save({"config": config, "state_dict": model.cpu().state_dict(), "fixture": "harmonic-H2-v1"}, checkpoint)
    fixture = output / "training_fixture.json"
    fixture.write_text(json.dumps({"identity": "harmonic-H2-v1", "license": "CC0-1.0",
                                  "distances_angstrom": distances.tolist(), "k_eV_per_angstrom2": 1,
                                  "r0_angstrom": 1.2}, allow_nan=False), encoding="utf-8")
    summary = {"tool": tool, "device": "cuda", "fixture": "analytic harmonic diatom, NOT physical H2",
               "epochs": epoch + 1, "held_out_energy_rmse_eV": energy_rmse,
               "held_out_force_rmse_eV_per_angstrom": force_rmse,
               "energy_eV": float(energy.item()), "forces_eV_per_angstrom": force.detach().cpu().tolist()[0],
               "force_finite_difference_error_eV_per_angstrom": error}
    artifacts = {"trained_model": (checkpoint, "Converged synthetic-fixture model weights and immutable upstream configuration"),
                 "training_fixture": (fixture, "Authored analytic harmonic training fixture identity and units")}
    return summary, artifacts
