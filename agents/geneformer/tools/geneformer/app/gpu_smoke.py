import json

import numpy as np
import torch
from datasets import Dataset
from geneformer import get_embs
from geneformer_utils import quick_setup, save_final_results
from scientific import create_model


def main():
    if not torch.cuda.is_available():
        raise RuntimeError("Geneformer requires backend CUDA")
    workspace = quick_setup()
    directory = workspace.work_dir / "geneformer_smoke"
    directory.mkdir(exist_ok=False)
    torch.manual_seed(42)
    sequences = [[2, 3, 4, 5], [6, 2, 4], [7, 5, 3, 2, 8], [4, 6, 2, 9]]
    data = Dataset.from_dict({"input_ids": sequences, "length": [len(s) for s in sequences]})
    tokens = torch.zeros((4, 5), device="cuda", dtype=torch.long)
    for i, sequence in enumerate(sequences):
        tokens[i, :len(sequence)] = torch.tensor(sequence, device="cuda")
    attention = tokens.ne(0).long()
    labels = tokens.clone()
    labels[:, 1:] = -100
    masked = tokens.clone()
    masked[:, 0] = 1
    model = create_model().cuda().train()
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    initial = model.bert.embeddings.word_embeddings.weight.detach().clone()
    losses = []
    for _ in range(2):
        optimizer.zero_grad()
        loss = model(input_ids=masked, attention_mask=attention, labels=labels).loss
        if loss.device.type != "cuda" or not torch.isfinite(loss):
            raise RuntimeError("Invalid CUDA masked-gene modeling loss")
        loss.backward()
        for parameter in model.parameters():
            if parameter.grad is not None and not torch.isfinite(parameter.grad).all():
                raise RuntimeError("Nonfinite trained Geneformer-compatible gradient")
        optimizer.step()
        losses.append(float(loss.detach().cpu()))
    if torch.equal(initial, model.bert.embeddings.word_embeddings.weight.detach()):
        raise RuntimeError("Native gene token embeddings did not train")
    model.eval()
    embeddings = get_embs(model, data, emb_mode="cell", layer_to_quant=-1,
                          pad_token_id=0, forward_batch_size=2,
                          token_gene_dict={i: f"synthetic_gene_{i}" for i in range(2, 64)},
                          special_token=False, silent=True)
    if embeddings.device.type != "cuda" or tuple(embeddings.shape) != (4, 32):
        raise RuntimeError("Official Geneformer embedding device/shape mismatch")
    values = embeddings.cpu().numpy()
    if not np.isfinite(values).all() or values.std() <= 0:
        raise RuntimeError("Invalid official Geneformer cell embeddings")
    embeddings_path = directory / "cell_embeddings.npy"
    model_path = directory / "synthetic_model.pt"
    np.save(embeddings_path, values)
    torch.save(model.state_dict(), model_path)
    summary = {"backend": torch.cuda.get_device_name(0), "embedding_shape": list(values.shape),
               "masked_gene_losses": losses, "initialization": "scratch tiny BERT",
               "embedding_implementation": "official geneformer.get_embs", "compatibility_only": True}
    save_final_results(summary, {"embeddings": embeddings_path, "checkpoint": model_path},
                       {"embeddings": "Official get_embs nonpadding means for synthetic ranked gene tokens",
                        "checkpoint": "Scratch compatibility-trained state; not a pretrained Geneformer model"},
                       workspace=workspace)
    print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
