import json

import numpy as np
import pandas as pd
import torch
from scipy.ndimage import maximum_filter
from scientific import load_detector
from topaz.predict import score
from topaz_utils import quick_setup, save_final_results


def main():
    if not torch.cuda.is_available():
        raise RuntimeError("Topaz requires backend CUDA")
    workspace = quick_setup()
    directory = workspace.work_dir / "topaz_smoke"
    directory.mkdir(exist_ok=False)
    y, x = np.mgrid[:96, :96]
    image = np.random.default_rng(42).normal(0, 0.2, (96, 96))
    for cy, cx in [(24, 24), (72, 72), (24, 72)]:
        image += np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / 32)
    image = ((image - image.mean()) / image.std()).astype(np.float32)
    model = load_detector().cuda()
    model.fill()
    if next(model.parameters()).device.type != "cuda":
        raise RuntimeError("Detector is not on CUDA")
    logits = score(model, [image], use_cuda=True, batch_size=1)[0]
    torch.cuda.synchronize()
    if logits.shape != image.shape or not np.isfinite(logits).all() or logits.std() <= 0:
        raise RuntimeError("Invalid native Topaz micrograph score map")
    ys, xs = np.nonzero((logits == maximum_filter(logits, size=7)) &
                       (logits >= np.quantile(logits, 0.95)))
    if len(xs) == 0:
        raise RuntimeError("No scored local maxima")
    micrograph_path = directory / "synthetic_micrograph.npy"
    score_path = directory / "native_logits.npy"
    coordinates_path = directory / "local_maxima.tsv"
    np.save(micrograph_path, image)
    np.save(score_path, logits)
    pd.DataFrame({"image_name": "synthetic", "x_coord": xs, "y_coord": ys,
                  "score": logits[ys, xs]}).to_csv(coordinates_path, sep="\t", index=False)
    summary = {"backend": torch.cuda.get_device_name(0), "logit_shape": list(logits.shape),
               "logit_std": float(logits.std()), "local_maxima": len(xs),
               "pretrained_model": "resnet8_u64", "compatibility_only": True}
    save_final_results(summary, {"micrograph": micrograph_path, "logits": score_path,
                                "coordinates": coordinates_path},
                       {"micrograph": "Synthetic normalized micrograph",
                        "logits": "Native pretrained Topaz dense logits",
                        "coordinates": "Local maxima in synthetic logits; not validated particle labels"},
                       workspace=workspace)
    print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
