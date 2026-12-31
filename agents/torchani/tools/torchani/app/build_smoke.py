import torch

from scientific import calculate

if __name__ == "__main__":
    if torch.__version__.split("+")[0] != "2.2.2" or torch.version.cuda != "12.1":
        raise RuntimeError("Unexpected PyTorch CUDA build")
    print(calculate("cpu"))
