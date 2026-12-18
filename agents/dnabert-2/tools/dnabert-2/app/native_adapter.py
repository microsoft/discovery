"""Select the pinned model's existing PyTorch attention without importing Triton."""

import hashlib
import json
import os
from pathlib import Path

from provision_artifacts import verify

ORIGINAL_ROOT = Path("/opt/models/dnabert-2")
ADAPTER_ROOT = Path("/opt/models/dnabert-2-native")
ORIGINAL_IMPORT = """try:
    from .flash_attn_triton import flash_attn_qkvpacked_func
except ImportError as e:
    flash_attn_qkvpacked_func = None"""
NATIVE_IMPORT = """# Modified for Discovery: explicitly select the existing native PyTorch branch.
# Original licensed/checksummed source is retained in /opt/models/dnabert-2.
flash_attn_qkvpacked_func = None"""


def adapt_source(contents):
    source = contents.decode("utf-8")
    if source.count(ORIGINAL_IMPORT) != 1:
        raise RuntimeError("Unexpected DNABERT-2 kernel import; refusing an unverified adapter")
    return source.replace(ORIGINAL_IMPORT, NATIVE_IMPORT, 1).encode("utf-8")


def load_manifest():
    return json.loads(Path(__file__).with_name("artifacts.json").read_text())


def verify_adapter(original=ORIGINAL_ROOT, adapter=ADAPTER_ROOT, manifest=None):
    manifest = load_manifest() if manifest is None else manifest
    for name, identity in manifest["files"].items():
        verify(original / name, identity)
        if name == "bert_layers.py":
            expected = adapt_source((original / name).read_bytes())
            if (adapter / name).read_bytes() != expected:
                raise RuntimeError("Derived DNABERT-2 source does not match the documented adapter")
        else:
            verify(adapter / name, identity)


def create_adapter(original=ORIGINAL_ROOT, adapter=ADAPTER_ROOT, manifest=None):
    manifest = load_manifest() if manifest is None else manifest
    for name, identity in manifest["files"].items():
        verify(original / name, identity)
    adapter.mkdir(parents=True, exist_ok=False)
    for name in manifest["files"]:
        source = original / name
        target = adapter / name
        if name == "bert_layers.py":
            target.write_bytes(adapt_source(source.read_bytes()))
        elif name == "pytorch_model.bin":
            os.link(source, target)
        else:
            target.write_bytes(source.read_bytes())
    digest = hashlib.sha256((adapter / "bert_layers.py").read_bytes()).hexdigest()
    (adapter / "DISCOVERY_ADAPTER_NOTICE.txt").write_text(
        "Local Apache-2.0 source adapter for the existing native PyTorch attention path.\n"
        f"Original repository: {manifest['repository']} at {manifest['revision']}\n"
        f"Original bert_layers.py Git blob: {manifest['files']['bert_layers.py']['git_blob']}\n"
        f"Derived bert_layers.py SHA256: {digest}\n"
        "Only the eager Triton import is replaced with the upstream None sentinel.\n"
        "Attention equations, ALiBi bias, masking, padding, dropout, config and weights are unchanged.\n",
        encoding="utf-8",
    )
    verify_adapter(original, adapter, manifest)
    print(f"Verified native PyTorch DNABERT-2 source adapter; derived SHA256={digest}")


if __name__ == "__main__":
    create_adapter()
