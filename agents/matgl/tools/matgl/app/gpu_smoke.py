import torch

from backend_checks import verify_message_passing
from runtime_utils import begin, finish, require_torch_gpu
from scientific import calculate

if __name__ == "__main__":
    output = begin()
    gpu = require_torch_gpu(torch)
    verify_message_passing("cuda")
    summary = calculate("cuda")
    torch.cuda.synchronize()
    summary["gpu"] = gpu
    finish(output, "matgl", summary)
