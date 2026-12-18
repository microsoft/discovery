import json

import numpy as np
import torch
from dnabert_2_utils import quick_setup, save_final_results
from scientific import load_model
from attention_smoke import check_attention_equivalence


def main():
    if not torch.cuda.is_available():
        raise RuntimeError("DNABERT-2 requires backend CUDA")
    workspace = quick_setup()
    directory = workspace.work_dir / "dnabert_smoke"
    directory.mkdir(exist_ok=False)
    model, tokenizer = load_model()
    model = model.cuda()
    equivalence = check_attention_equivalence(model, "cuda")
    sequences = ["ACGT" * 64, "AAAACCCCGGGGTTTT" * 16]
    tokens = tokenizer(sequences, return_tensors="pt", padding=True, truncation=True, max_length=128)
    inputs = {key: value.cuda() for key, value in tokens.items()}
    inputs.setdefault("token_type_ids", torch.zeros_like(inputs["input_ids"]))
    with torch.no_grad():
        embeddings = model(**inputs)[0]
        mask = inputs["attention_mask"].unsqueeze(-1)
        pooled = (embeddings * mask).sum(1) / mask.sum(1)
    if embeddings.device.type != "cuda" or tuple(pooled.shape) != (2, 768):
        raise RuntimeError("Native DNA embedding device/shape mismatch")
    if not torch.isfinite(embeddings).all() or not torch.isfinite(pooled).all():
        raise RuntimeError("Nonfinite pretrained DNA embeddings")
    if torch.allclose(pooled[0], pooled[1]):
        raise RuntimeError("Distinct synthetic sequences produced identical embeddings")
    token_path, sequence_path = directory / "token_embeddings.npy", directory / "sequence_embeddings.npy"
    fasta_path = directory / "synthetic.fasta"
    np.save(token_path, embeddings.cpu().numpy())
    np.save(sequence_path, pooled.cpu().numpy())
    fasta_path.write_text("".join(f">synthetic_{i}\n{s}\n" for i, s in enumerate(sequences)))
    summary = {"backend": torch.cuda.get_device_name(0), "token_shape": list(embeddings.shape),
               "sequence_shape": [2, 768], "pretrained_model": "DNABERT-2-117M",
               "attention_backend": "official PyTorch CUDA", "attention_equivalence": equivalence,
               "compatibility_only": True}
    save_final_results(summary, {"tokens": token_path, "sequences": sequence_path, "fasta": fasta_path},
                       {"tokens": "Native pretrained DNA token embeddings",
                        "sequences": "Attention-mask mean sequence embeddings",
                        "fasta": "Synthetic DNA fixture; not a biological prediction benchmark"},
                       workspace=workspace)
    print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
