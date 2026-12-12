import subprocess
import sys
from pathlib import Path

import prody
import torch
from model_utils import ProteinMPNN

ROOT = Path("/opt/LigandMPNN")
if torch.__version__.split("+")[0] != "2.2.1" or prody.__version__ != "2.4.1":
    raise RuntimeError("Pinned PyTorch and ProDy are required")
checkpoint = torch.load(
    ROOT / "model_params/ligandmpnn_v_32_010_25.pt",
    map_location="cpu", weights_only=True,
)
model = ProteinMPNN(
    node_features=128, edge_features=128, hidden_dim=128,
    num_encoder_layers=3, num_decoder_layers=3,
    k_neighbors=checkpoint["num_edges"], device=torch.device("cpu"),
    atom_context_num=checkpoint["atom_context_num"], model_type="ligand_mpnn",
    ligand_mpnn_use_side_chain_context=0,
)
model.load_state_dict(checkpoint["model_state_dict"], strict=True)
subprocess.run([sys.executable, str(ROOT / "run.py"), "--help"], check=True)
print("CPU scientific imports, strict pretrained model load and CLI passed; GPU not tested.")
