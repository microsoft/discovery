from pathlib import Path

import chgnet
import numpy as np
from chgnet.model.model import CHGNet
from pymatgen.core import Lattice, Structure

from runtime_utils import check_finite, check_sha256


def calculate(device: str) -> dict:
    checkpoint = Path(chgnet.__file__).parent / "pretrained" / "0.3.0" / "chgnet_0.3.0_e29f68s314m37.pth.tar"
    check_sha256(str(checkpoint), "d14ab7c0f093efe64b60a7bcd540bca10e74fb7f46c86108a079af60524659d1")
    model = CHGNet.load(model_name="0.3.0", use_device=device, check_cuda_mem=False)
    if next(model.parameters()).device.type != device:
        raise RuntimeError("CHGNet did not select requested scientific backend")
    structure = Structure(Lattice.cubic(5.43), ["Si"] * 8,
                          [[0, 0, 0], [0, .5, .5], [.5, 0, .5], [.5, .5, 0],
                           [.25, .25, .25], [.25, .75, .75], [.75, .25, .75], [.75, .75, .25]])
    structure.translate_sites([0], [0.01, 0, 0], frac_coords=False)
    prediction = model.predict_structure(structure, task="efs")
    energy = float(np.asarray(prediction["e"]).item())
    forces = np.asarray(prediction["f"])
    stress = np.asarray(prediction["s"])
    check_finite([energy, forces.tolist(), stress.tolist()], "CHGNet prediction")
    if not -100 < energy < 10 or forces.shape != (8, 3) or stress.shape != (3, 3):
        raise ValueError("Invalid CHGNet energy/forces/stress units or shapes")
    if np.linalg.norm(forces) <= 1e-8:
        raise ValueError("Perturbed silicon returned no CHGNet forces")
    return {"tool": "chgnet", "device": device, "model": "CHGNet-0.3.0", "atoms": 8,
            "energy_eV_per_atom": energy, "forces_eV_per_angstrom": forces.tolist(),
            "stress_GPa": stress.tolist()}
