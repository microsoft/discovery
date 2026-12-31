import geneformer
import geneformer_utils
import torch
from geneformer import get_embs
from geneformer import perturber_utils
from scientific import create_model

model = create_model().eval()
assert callable(get_embs) and callable(geneformer.TranscriptomeTokenizer)
assert perturber_utils.get_model_input_size(model) == 32
with torch.no_grad():
    result = model(input_ids=torch.tensor([[2, 3, 4]]))
assert result.hidden_states[-1].shape == (1, 3, 32)
assert torch.isfinite(result.logits).all()
print("CPU official Geneformer imports and compatible native BERT forward passed; GPU not tested.")
