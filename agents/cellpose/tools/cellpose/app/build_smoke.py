import importlib.metadata
import subprocess
import sys

import cellpose_utils
import torch
from scientific import load_model

assert importlib.metadata.version("cellpose") == "4.2.1.1"
model = load_model("cpu")
assert model.backbone == "sam_vitl"
assert next(model.net.parameters()).device.type == "cpu"
assert all(torch.isfinite(parameter).all() for parameter in model.net.parameters())
subprocess.run([sys.executable, "-m", "cellpose", "--help"], check=True)
print("CPU official CPSAM checkpoint and native model/CLI imports passed; GPU not tested.")
