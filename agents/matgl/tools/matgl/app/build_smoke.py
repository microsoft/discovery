import dgl
import torch

from scientific import calculate, verify_backend

if __name__ == "__main__":
    verify_backend()
    graph = dgl.graph(([0, 1], [1, 0]), num_nodes=2, device="cpu")
    graph.ndata["x"] = torch.tensor([[1.0], [2.0]])
    graph.update_all(dgl.function.copy_u("x", "message"), dgl.function.sum("message", "y"))
    if not torch.equal(graph.ndata["y"], torch.tensor([[2.0], [1.0]])):
        raise RuntimeError("CUDA-capable DGL wheel failed genuine CPU graph message passing")
    print(calculate("cpu"))
