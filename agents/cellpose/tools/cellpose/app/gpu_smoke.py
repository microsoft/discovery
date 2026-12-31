import json

import numpy as np
import tifffile
import torch
from cellpose_utils import quick_setup, save_final_results
from scientific import load_model


def main():
    if not torch.cuda.is_available():
        raise RuntimeError("Cellpose requires backend CUDA")
    workspace = quick_setup()
    directory = workspace.work_dir / "cellpose_smoke"
    directory.mkdir(exist_ok=False)
    y, x = np.mgrid[:128, :128]
    image = np.random.default_rng(42).normal(0.1, 0.02, (128, 128))
    for cy, cx in [(32, 32), (96, 96), (32, 96), (96, 32)]:
        image += np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / 128)
    image = image.astype(np.float32)
    model = load_model("cuda")
    if next(model.net.parameters()).device.type != "cuda" or not model.gpu:
        raise RuntimeError("CPSAM native model is not on CUDA")
    masks, flows, styles = model.eval(image, batch_size=1, normalize=True,
                                     diameter=30, bsize=256, do_3D=False)
    torch.cuda.synchronize()
    probability, vectors = np.asarray(flows[2]), np.asarray(flows[1])
    if masks.shape != image.shape or not np.issubdtype(masks.dtype, np.integer) or (masks < 0).any():
        raise RuntimeError("Invalid native integer instance masks")
    if probability.shape != image.shape or vectors.shape != (2, *image.shape):
        raise RuntimeError("Native segmentation fields lost image geometry")
    if not np.isfinite(probability).all() or not np.isfinite(vectors).all() or probability.std() <= 0:
        raise RuntimeError("Invalid native segmentation fields")
    image_path, mask_path, field_path = directory / "synthetic.tif", directory / "masks.tif", directory / "fields.npz"
    tifffile.imwrite(image_path, image)
    tifffile.imwrite(mask_path, masks.astype(np.uint32))
    np.savez(field_path, flow=vectors, cell_probability=probability)
    summary = {"backend": torch.cuda.get_device_name(0), "model": "verified pretrained cpsam",
               "image_shape": list(image.shape), "mask_objects": int(len(np.unique(masks[masks > 0]))),
               "cell_probability_std": float(probability.std()), "compatibility_only": True}
    save_final_results(summary, {"image": image_path, "masks": mask_path, "fields": field_path},
                       {"image": "Synthetic microscopy fixture",
                        "masks": "Native integer instance masks; accuracy is not asserted",
                        "fields": "Native CUDA flow and cell-probability fields"},
                       workspace=workspace)
    print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + json.dumps(summary, allow_nan=False))


if __name__ == "__main__":
    main()
