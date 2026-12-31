import importlib.metadata

import anndata
import numpy as np
import pandas as pd
import scanpy as sc
import scib
import scgpt_utils
import scvi
import torch
import torchtext
from scientific import create_model

assert importlib.metadata.version("scgpt") == "0.2.4"
assert torch.__version__.split("+")[0] == "2.3.0"
assert torchtext.__version__.split("+")[0] == "0.18.0"
assert pd.__version__ == "2.0.3"
assert np.__version__ == "1.26.4"
assert importlib.metadata.version("scib") == "1.1.5"
counts = (np.arange(64).reshape(4, 16) % 5 + 1).astype(np.float32)
data = anndata.AnnData(
    counts.copy(),
    obs=pd.DataFrame({"batch": pd.Categorical(["a", "a", "b", "b"])},
                     index=[f"synthetic_cell_{i}" for i in range(4)]),
    var=pd.DataFrame(index=[f"synthetic_gene_{i}" for i in range(16)]),
)
data.layers["counts"] = counts.copy()
sc.pp.normalize_total(data, target_sum=10000)
sc.pp.log1p(data)
assert data.shape == (4, 16) and np.isfinite(data.X).all()
scvi.model.SCVI.setup_anndata(data, layer="counts", batch_key="batch")
assert data.obs["_scvi_batch"].nunique() == 2
model = create_model().eval()
tokens = torch.tensor([[1, 2, 3]], dtype=torch.long)
with torch.no_grad():
    result = model(tokens, torch.ones_like(tokens, dtype=torch.float32),
                   src_key_padding_mask=tokens.eq(0))
assert result["mlm_output"].shape == (1, 3)
assert torch.isfinite(result["cell_emb"]).all()
print("CPU pandas/AnnData/Scanpy/scvi compatibility, torchtext ABI and native expression forward passed; GPU not tested.")
