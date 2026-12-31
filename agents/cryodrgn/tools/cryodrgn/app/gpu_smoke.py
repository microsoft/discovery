import argparse
import json
import pickle
import re

import numpy as np
import torch
from cryodrgn import mrcfile
from cryodrgn.commands import train_vae
from cryodrgn_utils import quick_setup, save_final_results


def main():
    if not torch.cuda.is_available():
        raise RuntimeError("cryoDRGN requires backend CUDA, not CPU fallback")
    workspace = quick_setup()
    directory = workspace.work_dir / "cryodrgn_smoke"
    directory.mkdir(exist_ok=False)
    rng = np.random.default_rng(42)
    y, x = np.mgrid[-8:8, -8:8]
    particles = np.stack([
        np.exp(-((x - (i % 3 - 1)) ** 2 + y ** 2) / 8)
        + rng.normal(0, 0.1, (16, 16))
        for i in range(8)
    ]).astype(np.float32)
    stack = directory / "particles.mrcs"
    mrcfile.write_mrc(str(stack), particles, is_vol=False)
    poses = directory / "poses.pkl"
    with poses.open("wb") as stream:
        pickle.dump((np.tile(np.eye(3, dtype=np.float32), (8, 1, 1)),
                     np.zeros((8, 2), dtype=np.float32)), stream)
    output = directory / "trained"
    parser = argparse.ArgumentParser()
    train_vae.add_args(parser)
    args = parser.parse_args([
        str(stack), "--poses", str(poses), "-o", str(output), "--zdim", "2",
        "-n", "1", "--batch-size", "4", "--enc-layers", "1", "--enc-dim", "16",
        "--dec-layers", "1", "--dec-dim", "16", "--pe-dim", "8",
        "--no-analysis", "--seed", "42", "--max-threads", "1", "--no-amp",
        "--log-interval", "4",
    ])
    native_cuda_outputs = []

    def observe_native_forward(module, inputs, result):
        if not type(module).__module__.startswith("cryodrgn"):
            return
        outputs = result if isinstance(result, (tuple, list)) else [result]
        native_cuda_outputs.extend(value.shape for value in outputs
                                   if isinstance(value, torch.Tensor) and value.device.type == "cuda")

    # Observe native scientific tensors without requiring CUPTI in the runtime.
    hook = torch.nn.modules.module.register_module_forward_hook(observe_native_forward)
    try:
        train_vae.main(args)
        torch.cuda.synchronize()
    finally:
        hook.remove()
    if not native_cuda_outputs:
        raise RuntimeError("Native VAE did not produce scientific tensors on CUDA")
    latent_path = output / "z.pkl"
    checkpoint_path = output / "weights.pkl"
    with latent_path.open("rb") as stream:
        latent = pickle.load(stream)
    if latent.shape != (8, 2) or not np.isfinite(latent).all():
        raise RuntimeError("Invalid native latent embeddings")
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    if not checkpoint.get("model_state_dict"):
        raise RuntimeError("Missing native trained VAE state")
    log = output / "run.log"
    losses = [float(value) for value in re.findall(r"(?<![a-z])loss=([^\s,]+)", log.read_text())]
    if not losses or not np.isfinite(losses).all():
        raise RuntimeError("Finite native training loss was not recorded")
    summary = {"backend": torch.cuda.get_device_name(0), "particles": 8,
               "latent_shape": list(latent.shape), "epochs": 1, "final_loss": losses[-1],
               "compatibility_only": True, "external_data": False}
    save_final_results(summary, {"latents": latent_path, "checkpoint": checkpoint_path, "training_log": log},
                       {"latents": "Synthetic particle latent embeddings",
                        "checkpoint": "Native one-epoch cryoDRGN model, not a validated scientific reconstruction",
                        "training_log": "Native scientific training log"}, workspace=workspace)
    print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
