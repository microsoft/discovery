import importlib.metadata
import json
from pathlib import Path

import anndata
import jax
import numpy
import scvi
import torch


assert torch.__version__.split("+")[0] == "2.6.0", torch.__version__
assert torch.version.cuda == "12.4", torch.version.cuda
assert scvi.__version__ == "1.3.3", scvi.__version__
assert hasattr(scvi.model, "SCVI")
assert anndata.AnnData(numpy.ones((2, 3))).shape == (2, 3)
assert jax.default_backend() == "cpu"
versions = {distribution.metadata["Name"]: distribution.version for distribution in importlib.metadata.distributions()}
Path("/app/package-versions.json").write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8")
print("SCVI_BUILD_SMOKE_SUCCEEDED", scvi.__version__, torch.__version__)
