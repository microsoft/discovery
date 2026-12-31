from pathlib import Path
from urllib.request import urlopen

from huggingface_hub import snapshot_download

REVISION = "1f7fbae4e469a5f4f1af8c111a529cfe1b3829f5"
snapshot_download(repo_id="ctheodoris/Geneformer", revision=REVISION,
                  local_dir="/opt/src/geneformer",
                  allow_patterns=["geneformer/*.py", "geneformer/**/*.py",
                                  "setup.py", "MANIFEST.in", "README.md"])
# The model card licenses this repository Apache-2.0 but has no standalone LICENSE.
with urlopen("https://www.apache.org/licenses/LICENSE-2.0.txt", timeout=60) as response:
    license_text = response.read()
if b"Apache License" not in license_text or b"Version 2.0" not in license_text:
    raise RuntimeError("Unexpected Apache license response")
Path("/opt/src/geneformer/LICENSE").write_bytes(license_text)
