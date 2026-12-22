from __future__ import annotations

import math
import re
from pathlib import Path

AMINO_ACIDS = frozenset("ACDEFGHIKLMNPQRSTVWY")
RESIDUES = 12
ROOT = Path("/opt/ProteinMPNN")
CHECKPOINT = ROOT / "vanilla_model_weights" / "v_48_020.pt"


def write_backbone(path: Path, *, zinc: bool = False) -> None:
    """Create an entirely synthetic helical backbone; no external structure data."""
    lines = []
    serial = 0
    for residue in range(1, RESIDUES + 1):
        angle = math.radians(100 * (residue - 1))
        center = (2.3 * math.cos(angle), 2.3 * math.sin(angle), 1.5 * (residue - 1))
        for atom, offset, element in (
            ("N", (-0.55, -0.8, -0.8), "N"),
            ("CA", (0.0, 0.0, 0.0), "C"),
            ("C", (0.7, 0.7, 0.9), "C"),
            ("O", (1.5, 0.8, 1.3), "O"),
        ):
            serial += 1
            x, y, z = (a + b for a, b in zip(center, offset))
            lines.append(
                f"ATOM  {serial:5d} {atom:^4s} ALA A{residue:4d}    "
                f"{x:8.3f}{y:8.3f}{z:8.3f}{1.0:6.2f}{20.0:6.2f}          {element:>2s}\n"
            )
    lines.append("TER\n")
    if zinc:
        lines.append(
            f"HETATM{serial + 1:5d}  ZN   ZN B{1:4d}    "
            f"{0.0:8.3f}{0.0:8.3f}{7.5:8.3f}{1.0:6.2f}{20.0:6.2f}          ZN\n"
        )
    path.write_text("".join(lines) + "END\n", encoding="ascii")


def fasta_metrics(path: Path, score_key: str = "score") -> dict[str, object]:
    text = path.read_text()
    sequences = [line.strip() for line in text.splitlines() if line and not line.startswith(">")]
    if len(sequences) < 3 or any(
        len(seq) != RESIDUES or not set(seq) <= AMINO_ACIDS for seq in sequences
    ):
        raise ValueError("Expected native sequence and two valid 12-residue designed sequences")
    scores = [
        float(value)
        for value in re.findall(rf"(?:^|[,\s]){re.escape(score_key)}=([^,\s]+)", text)
    ]
    if len(scores) < 2 or not all(math.isfinite(score) for score in scores):
        raise ValueError("Missing or nonfinite scientific sequence scores")
    return {"designed_sequences": len(sequences) - 1, "residues": RESIDUES, score_key: scores}


def load_cpu_model():
    import torch
    from protein_mpnn_utils import ProteinMPNN

    if torch.__version__.split("+")[0] != "2.2.1":
        raise RuntimeError("Expected pinned PyTorch 2.2.1")
    checkpoint = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    model = ProteinMPNN(
        num_letters=21, node_features=128, edge_features=128, hidden_dim=128,
        num_encoder_layers=3, num_decoder_layers=3, k_neighbors=checkpoint["num_edges"],
    )
    model.load_state_dict(checkpoint["model_state_dict"], strict=True)
    return model.eval()
