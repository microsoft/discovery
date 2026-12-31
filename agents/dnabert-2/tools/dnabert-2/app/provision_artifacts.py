import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


def verify(path, identity):
    if "sha256" in identity:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        actual, expected = digest.hexdigest(), identity["sha256"]
    else:
        contents = path.read_bytes()
        actual = hashlib.sha1(f"blob {len(contents)}\0".encode() + contents).hexdigest()
        expected = identity["git_blob"]
    if actual != expected or ("size" in identity and path.stat().st_size != identity["size"]):
        raise RuntimeError(f"Artifact identity mismatch: {path.name}")


def main():
    manifest = json.loads(Path(__file__).with_name("artifacts.json").read_text())
    destination = Path(manifest["destination"])
    destination.mkdir(parents=True, exist_ok=True)
    for name, identity in manifest["files"].items():
        if Path(name).name != name:
            raise ValueError("Artifact paths must be simple filenames")
        path = destination / name
        url = f"https://huggingface.co/{manifest['repository']}/resolve/{manifest['revision']}/{name}"
        with urlopen(url, timeout=180) as response, path.open("wb") as stream:
            for block in iter(lambda: response.read(1024 * 1024), b""):
                stream.write(block)
        verify(path, identity)
    print("Immutable model artifacts and source verified.")


if __name__ == "__main__":
    main()
