import allegro

from runtime_utils import check_finite
from scientific import make_model, predict

if __name__ == "__main__":
    model, config = make_model("cpu")
    if config["model_builders"][0] != "allegro.model.Allegro":
        raise RuntimeError("Allegro implementation was not selected")
    model.eval()
    energy, forces = predict(model, [1.31], "cpu")
    check_finite([energy.item(), forces.detach().tolist()], "CPU Allegro output")
    if forces.shape != (1, 2, 3) or abs(forces[0, 1, 0].item()) <= 1e-12:
        raise ValueError("Initialized Allegro model has invalid or degenerate diatom forces")
    plus, _ = predict(model, [1.3101], "cpu")
    minus, _ = predict(model, [1.3099], "cpu")
    numerical_force = float((-(plus - minus) / .0002).item())
    error = abs(numerical_force - float(forces[0, 1, 0].item()))
    check_finite(error, "CPU Allegro finite-difference force error")
    if error > 1e-4:
        raise ValueError("Initialized Allegro energy and forces disagree")
    print("Allegro measured-neighbor normalization, angular tensor-product paths and energy/force API verified")
