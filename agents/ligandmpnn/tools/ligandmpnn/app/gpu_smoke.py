import json
import sys
from pathlib import Path

import torch
import prody

from ligandmpnn_utils import Workspace, run_command, save_final_results
from scientific import fasta_metrics, write_backbone

if not torch.cuda.is_available() or torch.version.cuda != "12.1":
    raise RuntimeError("CUDA 12.1 PyTorch GPU is required; CPU fallback is prohibited")
torch.cuda.set_device(0)
torch.cuda.synchronize()
root = Path("/opt/LigandMPNN")
work = Path("/workdir/ligandmpnn-smoke")
work.mkdir(parents=True, exist_ok=False)
output = Path("/output")
output.mkdir(parents=True, exist_ok=True)
if (output / "final_results.json").exists():
    raise FileExistsError("Use a fresh /output")
fixture = work / "synthetic.pdb"
write_backbone(fixture, zinc=True)
atoms = prody.parsePDB(str(fixture))
if atoms is None or not any(str(element).upper() == "ZN" for element in atoms.getElements()):
    raise ValueError("Synthetic ligand/metal context was not parsed")
workspace = Workspace(work, output, work)
fasta = work / "design/seqs/synthetic.fa"
execution = run_command(
    [
        sys.executable, str(root / "run.py"),
        "--model_type", "ligand_mpnn", "--checkpoint_ligand_mpnn",
        str(root / "model_params/ligandmpnn_v_32_010_25.pt"),
        "--pdb_path", str(fixture), "--out_folder", str(work / "design"),
        "--batch_size", "1", "--number_of_batches", "2",
        "--seed", "42", "--temperature", "0.1", "--pack_side_chains", "0",
    ],
    workspace=workspace, expected_output_files=[fasta],
)
metrics = fasta_metrics(fasta, "overall_confidence")
ligand_metrics = fasta_metrics(fasta, "ligand_confidence")
for key, values in (
    ("overall_confidence", metrics["overall_confidence"]),
    ("ligand_confidence", ligand_metrics["ligand_confidence"]),
):
    if any(not 0 <= value <= 1 for value in values):
        raise ValueError(f"{key} is not a valid probability")
metrics.update(ligand_metrics)
metrics.update(gpu=torch.cuda.get_device_name(0), execution=execution, context_atom="synthetic Zn")
save_final_results(
    metrics, {"sequences": fasta, "synthetic_input": fixture},
    {"sequences": "LigandMPNN designs and finite ligand-conditioned sequence confidences.",
     "synthetic_input": "Synthetic backbone and zinc context; not an experimental complex."},
    workspace=workspace,
)
print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(metrics, allow_nan=False))
