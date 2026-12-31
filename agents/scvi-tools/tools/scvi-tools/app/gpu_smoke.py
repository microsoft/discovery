import json
import logging
from pathlib import Path

import anndata
import numpy as np
import pandas as pd
import scvi
import torch

from scvi_tools_utils import quick_finish, quick_setup, require_gpu, save_final_results


def main():
    workspace = quick_setup()
    artifacts = {}
    try:
        require_gpu()
        if not torch.cuda.is_available():
            raise RuntimeError("SCVI PyTorch CUDA backend is unavailable; CPU fallback is prohibited")
        scvi.settings.seed = 42
        counts = np.random.default_rng(42).poisson(2.0, size=(32, 64)).astype(np.float32)
        data = anndata.AnnData(counts)
        data.obs_names = [f"synthetic_cell_{index}" for index in range(32)]
        data.var_names = [f"synthetic_gene_{index}" for index in range(64)]
        scvi.model.SCVI.setup_anndata(data)
        model = scvi.model.SCVI(data, n_hidden=16, n_latent=3, n_layers=1, gene_likelihood="nb")
        model.train(
            max_epochs=2, accelerator="gpu", devices=1, batch_size=16,
            train_size=1.0, enable_checkpointing=False, logger=False,
            enable_progress_bar=False,
        )
        if not model.is_trained:
            raise RuntimeError("SCVI did not mark the model trained")
        model.to_device("cuda:0")
        if next(model.module.parameters()).device.type != "cuda":
            raise RuntimeError("SCVI inference model is not resident on CUDA")
        latent = model.get_latent_representation()
        if latent.shape != (32, 3) or not np.isfinite(latent).all():
            raise RuntimeError(f"Invalid SCVI latent output shape/values: {latent.shape}")
        latent_path = workspace.output_dir / "latent_embeddings.csv"
        pd.DataFrame(latent, index=data.obs_names).to_csv(latent_path)
        checkpoint_dir = workspace.output_dir / "model"
        model.save(checkpoint_dir, overwrite=False, save_anndata=False)
        checkpoint = checkpoint_dir / "model.pt"
        if not checkpoint.is_file() or checkpoint.stat().st_size == 0:
            raise RuntimeError("SCVI checkpoint is missing or empty")
        artifacts = {"latent_embeddings": latent_path, "trained_model": checkpoint}
        summary = {
            "scientific_workflow": "SCVI synthetic-count variational training and latent inference",
            "data_kind": "synthetic; not biological or clinical validation",
            "cells": 32, "genes": 64, "latent_shape": list(latent.shape), "epochs": 2,
            "seed": 42, "device": str(next(model.module.parameters()).device),
            "gpu": torch.cuda.get_device_name(0),
            "scvi_tools_version": scvi.__version__, "torch_version": torch.__version__,
        }
        save_final_results(summary, artifacts, workspace=workspace)
        quick_finish(workspace=workspace)
        print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(summary))
    except Exception as error:
        logging.exception("SCVI scientific GPU smoke failed")
        save_final_results({"error": str(error)}, artifacts, workspace=workspace, status="failed")
        raise


if __name__ == "__main__":
    main()
