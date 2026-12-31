import hashlib

import torch
from cellpose import models
from provision_model import ROOT, SHA256


def load_model(device):
    checkpoint = ROOT / "cpsam"
    digest = hashlib.sha256()
    with checkpoint.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != SHA256:
        raise RuntimeError("CPSAM model identity mismatch")
    return models.CellposeModel(device=torch.device(device), pretrained_model=str(checkpoint),
                                use_bfloat16=False)
