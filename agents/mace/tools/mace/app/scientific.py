from __future__ import annotations

import numpy as np
from ase.build import bulk
from mace.calculators import MACECalculator

from runtime_utils import check_finite, check_sha256

MODEL = "/opt/models/mace-mp0-small.model"
SHA256 = "2ddb079cee0e131eaaf6912ba581b394551ead283e95c99cfe78c605d10b5736"


def calculate(device: str, finite_difference: bool = False) -> dict:
    check_sha256(MODEL, SHA256)
    atoms = bulk("Si", "diamond", a=5.43)
    atoms.positions[0, 0] += 0.03
    calculator = MACECalculator(model_paths=MODEL, device=device, default_dtype="float64")
    if next(calculator.models[0].parameters()).device.type != device:
        raise RuntimeError("MACE model is on the wrong backend device")
    atoms.calc = calculator
    energy = float(atoms.get_potential_energy())
    forces = atoms.get_forces()
    check_finite(energy, "energy")
    check_finite(forces.tolist(), "forces")
    if forces.shape != (len(atoms), 3) or not -100 < energy / len(atoms) < 10:
        raise ValueError("Invalid MACE energy/force units or shape")
    if np.linalg.norm(forces) <= 1e-8:
        raise ValueError("Perturbed silicon unexpectedly has zero forces")
    summary = {
        "tool": "mace", "device": device, "model": "MACE-MP-0a-small",
        "atoms": len(atoms), "energy_eV": energy, "forces_eV_per_angstrom": forces.tolist(),
    }
    if finite_difference:
        x = atoms.positions[0, 0]
        delta = 1e-4
        atoms.positions[0, 0] = x + delta
        plus = atoms.get_potential_energy()
        atoms.positions[0, 0] = x - delta
        minus = atoms.get_potential_energy()
        numerical_force = -(plus - minus) / (2 * delta)
        error = abs(float(numerical_force) - forces[0, 0])
        check_finite(error, "finite-difference force error")
        if error > 2e-3:
            raise ValueError(f"MACE finite-difference force mismatch: {error} eV/angstrom")
        summary["force_finite_difference_error_eV_per_angstrom"] = float(error)
    return summary
