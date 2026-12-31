# LigandMPNN Discovery Agent

## Overview

Protein sequence design conditioned on ligands, nucleic acids, and metal environments using LigandMPNN.

**This folder is a source-only catalog template, not a release build context.**
Its Dockerfile intentionally blocks builds until a scientific runtime is
provisioned and reviewed. Actual runtime recipes and current cloud deployment
state are tracked separately in the [deployment workflow](../../deployment/README.md).
Do not infer the live cloud agent's state from this template's scaffold status.

Upstream: <https://github.com/dauparas/LigandMPNN>.

## Architecture

Discovery prompt agent -> associated Python code-environment tool -> future
GPU worker container -> explicitly registered results.

This standalone folder follows the `agents/<name>/tools/<name>/` layout in
[microsoft/discovery](https://github.com/microsoft/discovery/tree/a7d5fef00a8d15e0705c88f2c53a61c02e738526/agents).
Its [agent definition](agent.yaml), [catalog metadata](metadata.yaml), and
[tool definition](tools/ligandmpnn/tool.yaml) use the reference catalog schema.
Copy this folder unchanged to a Discovery catalog's `agents/ligandmpnn/` directory;
`associated_tools` paths are relative to that destination catalog root, not
to the root of this knowledge-base repository.

## Tools

- **ligandmpnn**: [tool configuration](tools/ligandmpnn/tool.yaml).
- [Execution utilities](tools/ligandmpnn/ligandmpnn_utils.py): dependency-free workspace,
  GPU visibility, checked subprocess, and result-manifest helpers.
- [Runtime plan](tools/ligandmpnn/runtime-plan.yaml): upstream interfaces, planned
  dependencies, input/output contracts, and release prerequisites.
- [Dockerfile](tools/ligandmpnn/Dockerfile): deliberately gated source scaffold.
- [Unit tests](tools/ligandmpnn/test_ligandmpnn_utils.py): CPU-only helper contract tests,
  not tests of the scientific model.
- [Input guide](tools/ligandmpnn/example-input-files/README.md).

## Prerequisites

- Microsoft Discovery project access and an Azure Container Registry.
- GPU worker capacity; the initial sizing mirrors the reference agents.
- A pinned compatible upstream runtime, authorized model/data artifacts,
  and tool-specific GPU smoke tests before image publication.
- Code, checkpoint, dependency, and redistribution license review.
- Confirm publisher ownership and contact values inherited from the Microsoft
  catalog templates before publishing this scaffold as a catalog entry.

## Usage

Current use is configuration review and source scaffolding only. After a future
validated release, request a workflow in the scope below:

> Protein sequence design conditioned on ligands, nucleic acids, and metal environments using LigandMPNN. Use my supplied inputs and return the native
> scientific outputs plus an explicit result manifest and provenance.

### Inputs

- Complex PDB files with non-protein atoms retained
- Chain and residue design constraints
- Checkpoint selection

### Outputs

- Designed FASTA sequences
- Sequence scores
- Designed structures when supported

### Local helper tests

From this folder, using the catalog's development requirements:

```powershell
py -m pytest tools\ligandmpnn\test_ligandmpnn_utils.py -q
```

No GPU, scientific packages, image build, or model download is needed.

## Configuration

- Model deployment: `{{CHAT-MODEL}}`; temperature `0`, topP `0`.
- Associated deployed tool ID: `{{ligandmpnnToolId}}`.
- Future ACR image: `{name}.azurecr.io/ligandmpnn:0.1.0`.
- Worker: container, static pool, pool size `1`, InfiniBand `false`.
- Minimum: `4` CPUs, `32Gi` RAM, `1` GPU, `0Gi` explicit scratch request.
- Maximum: `96` CPUs, `1800Gi` RAM, `8` GPUs, `0Gi` explicit scratch request.
- Recommended SKUs: `Standard_NC40ads_H100_v5`,
  `Standard_NC80adis_H100_v5`, `Standard_NC24ads_A100_v4`.
- Paths: `/input` (mounted inputs), `/workdir` (working files),
  `/output` (durable results), `/cache` (future authorized model cache).
- Python launcher retains logs and preserves script failure exit codes, following
  the hardened reference tool rather than the older success-masking launcher.

Resource values are scaffold defaults, not measured requirements or assurances
of multi-GPU support. Revisit RAM, GPU VRAM, CPU preprocessing, disk, quota,
checkpoint size, and GPU/CUDA compatibility when provisioning the cloud project.
The CUDA base tag is borrowed from the reference; it is not a compatibility
claim for this tool. TensorFlow, PyTorch, native CUDA, and plugin tools need
their own version-pinned environment and base-image review.

## Known Limitations

Preserve ligand and metal atoms; verify supported atom types and checkpoint-specific capabilities.

The installed scientific runtime, exact upstream revision, CUDA/framework
versions, model artifacts, CLI signatures, and integration tests are deliberately
deferred. The generic helper does not implement LigandMPNN.
Do not remove the build gate until those release prerequisites are completed.
Some upstream tools also support CPU modes; this configuration targets their
GPU workflows only, and actual GPU use must be independently verified.

License hint from the candidate list: **MIT**.
This is not a verified SPDX assertion or a right to redistribute weights.
See [third-party review notes](THIRD_PARTY_NOTICES.md).

## Contributing

This is generated from the catalog's [candidate manifest](../../scaffolding/candidates.yaml)
and [generator](../../scaffolding/generate.py). Update those sources, then
regenerate; do not hand-edit generated files. Shared helper changes belong in
the [runtime template](../../scaffolding/templates/runtime_utils.py).
The generator references are valid in this knowledge base; after copying an
individual folder to another catalog, maintain it there as a standalone agent.

## Test case

The runnable case in `test-case.json` sends this prompt:

```text
In one call to the registered ligandmpnn worker, exercise only its installed ligandmpnn_utils.require_files(paths) helper. Create a unique, fresh, empty temporary directory for this invocation. Pass the helper a one-element list containing missing-note.txt inside that directory; never create the file. Observe whether that call returns or raises. Catch exceptions only around the helper call, not around worker setup or import. Emit one native JSON document on stdout: its only key is validation, containing code (the actual exception class name, or null on normal return), rejected (boolean: did the helper reject the path?), and scientific_output_generated (boolean: was any scientific output produced?). Use the observed values, not a prediction. Do not read existing inputs, start a scientific operation, load a model, download anything or create any output artifact. Clean up the temporary directory. If the registered worker or helper is unavailable, report that block instead of constructing a validation result.
```
