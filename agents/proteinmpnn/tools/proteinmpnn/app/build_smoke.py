import subprocess
import sys

from scientific import ROOT, load_cpu_model

model = load_cpu_model()
if not sum(parameter.numel() for parameter in model.parameters()):
    raise RuntimeError("Empty ProteinMPNN model")
subprocess.run([sys.executable, str(ROOT / "protein_mpnn_run.py"), "--help"], check=True)
print("CPU import, strict pretrained model load and CLI passed; GPU not tested.")
