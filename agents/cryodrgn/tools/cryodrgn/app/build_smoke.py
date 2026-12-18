import argparse
import importlib.metadata
import subprocess
import sys

import cryodrgn_utils
import healpy
import numpy as np
import torch
from cryodrgn import mrcfile
from cryodrgn.commands import train_vae

assert importlib.metadata.version("cryodrgn") == "4.3.1"
parser = argparse.ArgumentParser()
train_vae.add_args(parser)
header = mrcfile.MRCHeader.make_default_header(
    data=np.zeros((8, 16, 16), dtype=np.float32), is_vol=False
)
assert header is not None
subprocess.run(["cryodrgn", "train_vae", "--help"], check=True)
print("CPU imports, native MRC header and VAE CLI verified; GPU not tested.")
