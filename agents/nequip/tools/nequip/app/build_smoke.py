import shutil

from runtime_utils import check_finite
from scientific import make_model, predict

if __name__ == "__main__":
    if not shutil.which("nequip-train") or not shutil.which("nequip-deploy"):
        raise RuntimeError("Scientific NequIP CLI is absent")
    model, _ = make_model("cpu")
    model.eval()
    energy, forces = predict(model, [1.31], "cpu")
    check_finite([energy.item(), forces.detach().tolist()], "CPU model outputs")
    print("NequIP graph/model/force API available; no pretrained model required")
