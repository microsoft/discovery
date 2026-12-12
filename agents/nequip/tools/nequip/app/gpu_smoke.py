import torch

from runtime_utils import begin, finish, require_torch_gpu
from scientific import train_and_validate

if __name__ == "__main__":
    output = begin()
    gpu = require_torch_gpu(torch)
    summary, artifacts = train_and_validate(output, "nequip")
    torch.cuda.synchronize()
    summary["gpu"] = gpu
    finish(output, "nequip", summary, artifacts)
