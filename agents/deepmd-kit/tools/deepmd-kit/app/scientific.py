from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
from deepmd.pt.model.model import get_model
from deepmd.pt.utils import env

from runtime_utils import check_finite


def configuration():
    return json.loads((Path(__file__).parent / "model_config.json").read_text())


def cpu_model_smoke() -> None:
    model = get_model(configuration()).to("cpu")
    coords = torch.tensor([[[0., 0., 0.], [1.31, 0., 0.]]], dtype=torch.float64)
    result = model(coords, torch.zeros((1, 2), dtype=torch.int64))
    check_finite(result["energy"].detach().tolist(), "CPU DeePMD energy")
    check_finite(result["force"].detach().tolist(), "CPU DeePMD forces")


def make_data(path: Path, distances):
    path.mkdir(parents=True)
    (path / "type.raw").write_text("0 0\n", encoding="utf-8")
    (path / "type_map.raw").write_text("H\n", encoding="utf-8")
    data = path / "set.000"
    data.mkdir()
    r = np.asarray(distances, dtype=np.float64)
    coords = np.zeros((len(r), 6))
    coords[:, 3] = r
    energy = (0.5 * (r - 1.2) ** 2).reshape(-1, 1)
    force = np.zeros_like(coords)
    force[:, 0] = r - 1.2
    force[:, 3] = -(r - 1.2)
    boxes = np.tile((10 * np.eye(3)).reshape(1, 9), (len(r), 1))
    for name, values in (("coord", coords), ("energy", energy), ("force", force), ("box", boxes)):
        np.save(data / f"{name}.npy", values)
    return coords, boxes, energy, force.reshape(-1, 2, 3)


def train_and_validate(output: Path):
    if env.DEVICE.type != "cuda":
        raise RuntimeError("DeePMD scientific backend is CPU; CUDA is mandatory")
    work = output / "deepmd_work"
    work.mkdir()
    train = work / "train"
    validation = work / "validation"
    make_data(train, np.linspace(1.0, 1.4, 32))
    coords, boxes, expected_e, expected_f = make_data(validation, np.linspace(1.005, 1.395, 17))
    config = {
        "model": configuration(),
        "learning_rate": {"type": "exp", "start_lr": 0.003, "stop_lr": 0.0003, "decay_steps": 100},
        "loss": {"type": "ener", "start_pref_e": 1, "limit_pref_e": 1,
                 "start_pref_f": 1, "limit_pref_f": 1},
        "training": {"training_data": {"systems": [str(train)], "batch_size": 8},
                     "validation_data": {"systems": [str(validation)], "batch_size": 8, "numb_btch": 2},
                     "numb_steps": 2000, "seed": 17, "disp_file": "lcurve.out", "disp_freq": 100,
                     "save_freq": 2000, "save_ckpt": "model.ckpt"},
    }
    input_path = work / "input.json"
    input_path.write_text(json.dumps(config), encoding="utf-8")
    log = work / "deepmd.log"
    with log.open("w", encoding="utf-8") as handle:
        subprocess.run([sys.executable, "-m", "deepmd", "--pt", "train", str(input_path)],
                       cwd=work, check=True, stdout=handle, stderr=subprocess.STDOUT, timeout=1800)
        subprocess.run([sys.executable, "-m", "deepmd", "--pt", "freeze",
                        "-c", ".", "-o", "frozen_model.pth"],
                       cwd=work, check=True, stdout=handle, stderr=subprocess.STDOUT, timeout=300)
    frozen = work / "frozen_model.pth"
    if not frozen.is_file():
        raise FileNotFoundError("DeePMD did not produce the scientific frozen model")
    model = torch.jit.load(str(frozen), map_location="cuda").eval()
    if next(model.parameters()).device.type != "cuda":
        raise RuntimeError("Frozen DeePMD model is not on CUDA")
    coord = torch.as_tensor(coords.reshape(-1, 2, 3), dtype=torch.float64, device="cuda")
    box = torch.as_tensor(boxes, dtype=torch.float64, device="cuda")
    atype = torch.zeros((len(coord), 2), dtype=torch.int64, device="cuda")
    predicted = model(coord, atype, box)
    e = predicted["energy"].detach().cpu().numpy().reshape(-1, 1)
    f = predicted["force"].detach().cpu().numpy()
    energy_rmse = float(np.sqrt(np.mean((e - expected_e) ** 2)))
    force_rmse = float(np.sqrt(np.mean((f - expected_f) ** 2)))
    check_finite([e.tolist(), f.tolist(), energy_rmse, force_rmse], "DeePMD held-out predictions")
    if f.shape != expected_f.shape or energy_rmse > .01 or force_rmse > .03:
        raise RuntimeError(f"DeePMD fixture training failed convergence: E={energy_rmse}, F={force_rmse}")
    delta = 1e-4
    plus, minus = coord[:1].clone(), coord[:1].clone()
    plus[0, 1, 0] += delta
    minus[0, 1, 0] -= delta
    eplus = model(plus, atype[:1], box[:1])["energy"]
    eminus = model(minus, atype[:1], box[:1])["energy"]
    numerical = float((-(eplus - eminus) / (2 * delta)).item())
    error = abs(numerical - float(f[0, 1, 0]))
    check_finite(error, "DeePMD force agreement")
    if error > 1e-3:
        raise ValueError("Frozen DeePMD force disagrees with finite difference")
    summary = {"tool": "deepmd-kit", "device": "cuda", "fixture": "analytic harmonic diatom, NOT physical H2",
               "steps": 2000, "held_out_energy_rmse_eV": energy_rmse,
               "held_out_force_rmse_eV_per_angstrom": force_rmse,
               "energy_eV": float(e[0, 0]), "forces_eV_per_angstrom": f[0].tolist(),
               "force_finite_difference_error_eV_per_angstrom": error}
    artifacts = {"trained_model": (frozen, "DeePMD CUDA-trained frozen synthetic-fixture model"),
                 "training_log": (log, "Actual dp train/freeze command output"),
                 "training_config": (input_path, "Reproducible analytic-fixture model and training configuration")}
    return summary, artifacts
