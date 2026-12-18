from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import torch
from allegro.nn import Allegro_Module
from allegro.nn._strided._contract import contracter_paths
from ase import Atoms
from nequip.data import AtomicData, AtomicDataDict
from nequip.data.transforms import TypeMapper
from nequip.model import model_from_config
from nequip.utils.torch_geometric import Batch

from runtime_utils import check_finite


def validate_initialization_config(config: dict, neighbor_counts: list[int]) -> float:
    """Check actual graph statistics and the pinned Allegro environment normalization."""
    if config["model_builders"] != ["allegro.model.Allegro", "ForceOutput"]:
        raise ValueError("The scientific model must use the actual Allegro energy/force builders")
    if not neighbor_counts or any(count < 0 for count in neighbor_counts):
        raise ValueError("Neighbor counts must include every atom")
    average = math.fsum(neighbor_counts) / len(neighbor_counts)
    if not math.isclose(config["avg_num_neighbors"], average, rel_tol=0, abs_tol=1e-12):
        raise ValueError("avg_num_neighbors does not match the actual atomistic graphs")
    # This is the current directed bond, not a zero-distance atomic self-loop.
    include_current_edge = config.get("self_edge_tensor_product", False)
    excluded = 0 if include_current_edge else 1
    if any(count - excluded <= 0 for count in neighbor_counts):
        raise ValueError("Allegro would have an empty per-edge environment")
    if config["parity"] != "o3_full" or config["l_max"] < 1:
        raise ValueError("The smoke requires scalar and angular O(3) tensor channels")
    if config["num_layers"] < 2 or config["num_tensor_features"] < 1:
        raise ValueError("The smoke requires a nonempty hidden tensor-product layer")
    coefficients = config["latent_resnet_coefficients"]
    if len(coefficients) != config["num_layers"] + 1 or any(
        not math.isfinite(value) or value <= 0 for value in coefficients
    ):
        raise ValueError("Allegro requires one positive residual coefficient per latent update")
    return 1.0 / math.sqrt(average - excluded)


def validate_tensor_product_paths(layer_paths: list, expected_layers: int) -> None:
    if len(layer_paths) != expected_layers or any(not paths for paths in layer_paths):
        raise ValueError("The initialized Allegro tensor-product layers have no paths")
    for paths in layer_paths:
        for (l1, p1), (l2, p2), (lout, pout) in paths:
            if p1 * p2 != pout or not abs(l1 - l2) <= lout <= l1 + l2:
                raise ValueError("Allegro tensor-product path violates O(3) selection rules")
    if not any(output[0] >= 1 for _, _, output in layer_paths[0]):
        raise ValueError("Allegro hidden tensor channels have been pruned to scalars only")
    if any(output != (0, 1) for _, _, output in layer_paths[-1]):
        raise ValueError("The final Allegro tensor product must produce even scalars")
    if not any(a[0] >= 1 and b[0] >= 1 for a, b, _ in layer_paths[-1]):
        raise ValueError("Allegro has no angular tensor-product path to the energy scalars")


def make_model(device: str):
    torch.set_default_dtype(torch.float64)
    torch.manual_seed(17)
    config = json.loads((Path(__file__).parent / "model_config.json").read_text())
    sample = graph([1.0, 1.4], "cpu")
    counts = torch.bincount(
        sample[AtomicDataDict.EDGE_INDEX_KEY][0],
        minlength=len(sample[AtomicDataDict.POSITIONS_KEY]),
    ).tolist()
    expected_normalization = validate_initialization_config(config, counts)
    model = model_from_config(config, initialize=True).to(device)
    cores = [module for module in model.modules() if isinstance(module, Allegro_Module)]
    if len(cores) != 1:
        raise RuntimeError("Exactly one genuine Allegro_Module is required")
    core = cores[0]
    if core.self_edge_tensor_product != config["self_edge_tensor_product"]:
        raise RuntimeError("Allegro did not apply the per-edge environment configuration")
    if not math.isclose(core._env_weighter.alpha, expected_normalization, rel_tol=0, abs_tol=1e-12):
        raise RuntimeError("Allegro environment normalization does not match measured neighbors")
    paths = [
        [tuple((irrep.l, irrep.p) for irrep in path) for path in contracter_paths(tp)]
        for tp in core.tps
    ]
    validate_tensor_product_paths(paths, config["num_layers"])
    if any(count <= 0 for count in core._n_scalar_outs):
        raise RuntimeError("Allegro tensor products produced no energy scalar paths")
    return model, config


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
