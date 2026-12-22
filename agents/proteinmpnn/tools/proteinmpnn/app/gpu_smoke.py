from pathlib import Path
import json
import sys

import numpy as np
import torch

from proteinmpnn_utils import Workspace, run_command, save_final_results
from scientific import ROOT, fasta_metrics, write_backbone

if not torch.cuda.is_available() or torch.version.cuda != "12.1":
    raise RuntimeError("CUDA 12.1 PyTorch GPU is required; CPU fallback is prohibited")
torch.cuda.set_device(0)
torch.cuda.synchronize()
work = Path("/workdir/proteinmpnn-smoke")
work.mkdir(parents=True, exist_ok=False)
output = Path("/output")
output.mkdir(parents=True, exist_ok=True)
if (output / "final_results.json").exists():
    raise FileExistsError("Use a fresh /output")
fixture = work / "synthetic.pdb"
write_backbone(fixture)
workspace = Workspace(work, output, work)
fasta = work / "design" / "seqs" / "synthetic.fa"
execution = run_command(
    [
        sys.executable, str(ROOT / "protein_mpnn_run.py"),
        "--pdb_path", str(fixture), "--pdb_path_chains", "A",
        "--out_folder", str(work / "design"), "--model_name", "v_48_020",
        "--num_seq_per_target", "2", "--batch_size", "1", "--seed", "42",
        "--sampling_temp", "0.1", "--save_probs", "1",
    ],
    workspace=workspace, expected_output_files=[fasta],
)
metrics = fasta_metrics(fasta)
probabilities = work / "design" / "probs" / "synthetic.npz"
with np.load(probabilities, allow_pickle=False) as data:
    log_probabilities = data["log_probs"]
    if log_probabilities.shape != (2, 12, 21) or not np.isfinite(log_probabilities).all():
        raise ValueError("Invalid ProteinMPNN scientific log probabilities")
metrics.update(gpu=torch.cuda.get_device_name(0), execution=execution)
save_final_results(
    metrics, {"sequences": fasta, "probabilities": probabilities, "synthetic_input": fixture},
    {"sequences": "Two pretrained fixed-backbone sequence designs and model scores.",
     "probabilities": "Finite per-residue model log probabilities; not experimental affinities.",
     "synthetic_input": "Synthetic 12-residue backbone used only for runtime verification."},
    workspace=workspace,
)
print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(metrics, allow_nan=False))
