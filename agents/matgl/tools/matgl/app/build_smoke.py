from importlib.metadata import version

from backend_checks import verify_backend, verify_message_passing
from scientific import calculate


def verify_lightning():
    from matgl.utils.training import ModelLightningModule, PotentialLightningModule
    from pytorch_lightning import LightningModule

    if version("pytorch-lightning") != "2.6.6" or not all(
        issubclass(cls, LightningModule) for cls in (ModelLightningModule, PotentialLightningModule)
    ):
        raise RuntimeError("Expected Lightning 2.6.6 and compatible MatGL Lightning modules")


if __name__ == "__main__":
    verify_backend()
    verify_message_passing("cpu")
    verify_lightning()
    print(calculate("cpu"))
