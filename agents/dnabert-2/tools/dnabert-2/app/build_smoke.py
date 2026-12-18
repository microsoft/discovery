import torch
import dnabert_2_utils
from attention_smoke import check_attention_equivalence
from scientific import load_model

model, tokenizer = load_model()
tokens = tokenizer("ACGT" * 16, return_tensors="pt")
with torch.no_grad():
    embeddings = model(**tokens)[0]
assert embeddings.shape[-1] == 768 and torch.isfinite(embeddings).all()
assert model.config.attention_probs_dropout_prob == 0.0
equivalence = check_attention_equivalence(model, "cpu")
print(f"CPU strict pretrained encoder forward and native masked/ALiBi attention equivalence passed: {equivalence}; GPU not tested.")
