import importlib.metadata
import subprocess

import numpy as np
import torch
import topaz_utils
from scientific import load_detector, verify_bundled_models
from topaz.predict import score

assert importlib.metadata.version("topaz-em") == "0.3.20"
verify_bundled_models()
model = load_detector()
model.fill()
logits = score(model, [np.zeros((96, 96), dtype=np.float32)], use_cuda=False)[0]
assert logits.shape == (96, 96) and np.isfinite(logits).all()
subprocess.run(["topaz", "--help"], check=True)
print("CPU imports, verified pretrained detector and native scoring passed; GPU not tested.")
