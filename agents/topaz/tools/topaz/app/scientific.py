import hashlib
import importlib.resources
import json
from pathlib import Path

from topaz.model.factory import load_model

WEIGHT_SHA256 = "d8de1df60ce9f18c62b24a936ef8c45e06a06e3e67fc14709d329245985c16f5"


def verify_bundled_models():
    manifest = json.loads(Path(__file__).with_name("artifacts.json").read_text())
    for name, identity in manifest.items():
        contents = importlib.resources.files("topaz").joinpath(name).read_bytes()
        if len(contents) != identity["size"] or hashlib.sha256(contents).hexdigest() != identity["sha256"]:
            raise RuntimeError(f"Topaz bundled checkpoint mismatch: {name}")


def load_detector():
    path = importlib.resources.files("topaz").joinpath("pretrained/detector/resnet8_u64.sav")
    if hashlib.sha256(path.read_bytes()).hexdigest() != WEIGHT_SHA256:
        raise RuntimeError("Topaz checkpoint identity mismatch")
    return load_model("resnet8").eval()
