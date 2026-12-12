"""Dependency-free, fail-closed Discovery scientific result helpers."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


def begin(output_dir: str = "/output") -> Path:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    if (output / "final_results.json").exists():
        raise FileExistsError("A fresh /output directory is required")
    return output


def check_finite(values, label: str) -> None:
    if isinstance(values, (list, tuple)):
        if not values:
            raise ValueError(f"{label} is empty")
        for value in values:
            check_finite(value, label)
    elif not math.isfinite(float(values)):
        raise ValueError(f"{label} contains a nonfinite value")


def check_sha256(path: str, expected: str) -> None:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"Artifact checksum mismatch: {path}")


def require_torch_gpu(torch) -> str:
    if not torch.cuda.is_available() or torch.cuda.device_count() < 1:
        raise RuntimeError("The scientific PyTorch backend requires CUDA; CPU fallback is forbidden")
    torch.cuda.set_device(0)
    return torch.cuda.get_device_name(0)


def finish(output: Path, tool: str, summary: dict, artifacts: dict | None = None) -> None:
    serialized = json.dumps(summary, allow_nan=False)
    result = output / "scientific_results.json"
    result.write_text(serialized + "\n", encoding="utf-8")
    files = {"scientific_results": str(result)}
    descriptions = {"scientific_results": f"Verified {tool} scientific smoke values and units"}
    for name, (path, description) in (artifacts or {}).items():
        path = Path(path)
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"Missing or empty artifact: {path}")
        files[name] = str(path)
        descriptions[name] = description
    payload = {
        "status": "completed",
        "summary": summary,
        "output_files": files,
        "file_descriptions": descriptions,
    }
    (output / "final_results.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print("DISCOVERY_GPU_SMOKE_SUCCEEDED " + serialized, flush=True)
