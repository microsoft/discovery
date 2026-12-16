"""Verify execution during extraction, independently of the result's storage device."""

import numpy as np


def checked_embedding_values(model, extract, data, **options):
    forwards = 0
    rows = 0

    def observe(module, args, kwargs, output):
        nonlocal forwards, rows
        inputs = kwargs.get("input_ids", args[0] if args else None)
        device = getattr(inputs, "device", None)
        parameters = iter(module.parameters())
        first = next(parameters, None)
        hidden = output.hidden_states[options["layer_to_quant"]]
        if (device is None or device.type != "cuda" or first is None or first.device != device
                or hidden.device != device or any(p.device != device for p in parameters)):
            raise RuntimeError("Embedding forward requires model, input and hidden state on the same CUDA device")
        batch_rows = inputs.shape[0]
        if batch_rows <= 0 or hidden.shape[0] != batch_rows:
            raise RuntimeError("Embedding forward input and hidden-state batch sizes must match")
        forwards += 1
        rows += batch_rows

    # Register only around the extraction call: earlier training or a CUDA copy of
    # a cached result must not count. The handle is removed even if extraction fails.
    with model.register_forward_hook(observe, with_kwargs=True):
        embeddings = extract(model, data, **options)
    if not forwards:
        raise RuntimeError("No model forward observed during embedding extraction")
    if tuple(embeddings.shape) != (4, 32):
        raise RuntimeError("Official Geneformer embedding shape mismatch")
    if rows != embeddings.shape[0]:
        raise RuntimeError("Observed CUDA forwards do not cover the returned embedding rows")
    values = embeddings.detach().cpu().numpy()
    if not np.isfinite(values).all() or values.std() <= 0:
        raise RuntimeError("Invalid official Geneformer cell embeddings")
    return values, {"embedding_cuda_forwards": forwards, "embedding_return_device": str(embeddings.device)}