import torch

from runtime_utils import begin, finish, require_torch_gpu
from scientific import calculate

if __name__ == "__main__":
    output = begin()
    gpu = require_torch_gpu(torch)
    summary = calculate("cuda")
    torch.cuda.synchronize()
    summary["gpu"] = gpu
    finish(output, "chgnet", summary)
