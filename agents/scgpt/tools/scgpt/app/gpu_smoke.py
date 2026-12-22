import json

import numpy as np
import torch
from scgpt.loss import masked_mse_loss
from scgpt_utils import quick_setup, save_final_results
from scientific import create_model


def main():
    if not torch.cuda.is_available():
        raise RuntimeError("scGPT requires backend CUDA")
    workspace = quick_setup()
    directory = workspace.work_dir / "scgpt_smoke"
    directory.mkdir(exist_ok=False)
    torch.manual_seed(42)
    model = create_model().cuda().train()
    tokens = torch.arange(1, 18, device="cuda").repeat(4, 1)
    targets = torch.poisson(torch.full((4, 17), 3.0, device="cuda"))
    mask = torch.zeros_like(tokens, dtype=torch.bool)
    mask[:, 1::2] = True
    values = targets.masked_fill(mask, -1)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    initial = next(model.decoder.parameters()).detach().clone()
    losses = []
    for _ in range(3):
        optimizer.zero_grad()
        result = model(tokens, values, src_key_padding_mask=tokens.eq(0))
        loss = masked_mse_loss(result["mlm_output"], targets, mask)
        if not torch.isfinite(loss) or loss.device.type != "cuda":
            raise RuntimeError("Invalid CUDA expression loss")
        loss.backward()
        if not any(p.grad is not None and torch.isfinite(p.grad).all()
                   and p.grad.abs().sum() > 0 for p in model.parameters()):
            raise RuntimeError("No finite nonzero native model gradient")
        optimizer.step()
        losses.append(float(loss.detach().cpu()))
    if torch.equal(initial, next(model.decoder.parameters()).detach()):
        raise RuntimeError("Native decoder did not train")
    model.eval()
    with torch.no_grad():
        result = model(tokens, targets, src_key_padding_mask=tokens.eq(0))
    predictions = result["mlm_output"].cpu().numpy()
    embeddings = result["cell_emb"].cpu().numpy()
    if predictions.shape != (4, 17) or embeddings.shape != (4, 32):
        raise RuntimeError("Unexpected native scientific output shape")
    if not np.isfinite(predictions).all() or not np.isfinite(embeddings).all():
        raise RuntimeError("Nonfinite native scientific output")
    prediction_path, embedding_path = directory / "expression.npy", directory / "cell_embeddings.npy"
    checkpoint_path = directory / "synthetic_model.pt"
    np.save(prediction_path, predictions)
    np.save(embedding_path, embeddings)
    torch.save(model.state_dict(), checkpoint_path)
    summary = {"backend": torch.cuda.get_device_name(0), "masked_expression_losses": losses,
               "embedding_shape": list(embeddings.shape), "compatibility_only": True,
               "initialization": "scratch; no pretrained weights"}
    save_final_results(summary, {"expression": prediction_path, "embeddings": embedding_path,
                                "checkpoint": checkpoint_path},
                       {"expression": "Native synthetic masked-expression predictions",
                        "embeddings": "Native synthetic cell embeddings",
                        "checkpoint": "Compatibility-trained scGPT state, not a biological foundation model"},
                       workspace=workspace)
    print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
