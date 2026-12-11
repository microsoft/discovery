import hashlib
from pathlib import Path
from urllib.request import urlopen

REVISION = "7c61431b5fbb078f3296754bd15d9f51b320f837"
SHA256 = "e1440429eb384f95afe32bcba6510f90d518eaedc917ede549bed6804004abe2"
ROOT = Path("/opt/models/cellpose")


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name in ["README.md", "cpsam"]:
        url = f"https://huggingface.co/mouseland/cellpose-sam/resolve/{REVISION}/{name}"
        with urlopen(url, timeout=180) as response, (ROOT / name).open("wb") as stream:
            for block in iter(lambda: response.read(1024 * 1024), b""):
                stream.write(block)
    if ROOT.joinpath("README.md").read_text().replace("\r\n", "\n") != "---\nlicense: bsd-3-clause\n---\n":
        raise RuntimeError("Cellpose immutable model-card license mismatch")
    digest = hashlib.sha256()
    with (ROOT / "cpsam").open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != SHA256 or (ROOT / "cpsam").stat().st_size != 1233587898:
        raise RuntimeError("Cellpose CPSAM artifact identity mismatch")
    # Retain the redistribution license with the separately licensed model artifact.
    (ROOT / "LICENSE").write_bytes(Path("/opt/src/cellpose/LICENSE").read_bytes())


if __name__ == "__main__":
    main()
