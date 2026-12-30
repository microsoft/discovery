# Quantum Hamiltonian Verifier

## Overview

Checks whether two small qubit Hamiltonians are the same operator once their physical wires are aligned, and lists every term that differs. It catches silent conversion errors between quantum software formats, such as a dropped constant, flipped signs or a reversed qubit order, before they reach a simulation or quantum hardware. It also inspects a single Hamiltonian. The calculation is exact for 1 to 6 qubits on CPU.

Why this matters: HamLib, a widely cited Hamiltonian benchmark library, publishes a snippet that converts its data to Qiskit. On HamLib's 4-qubit H2 parity Hamiltonian it silently drops the constant term and all minus signs and writes qubits in the opposite order from Qiskit's convention. This agent reports those differences term by term.

## Architecture

The agent fills typed fields; the tool inserts them into a fixed JSON request, so the model never writes JSON. Each Hamiltonian is one line of [OpenFermion](https://quantumai.google/reference/python/openfermion/ops/QubitOperator)/HamLib text. The CPU tool parses it strictly, builds the matrix, compares coefficients exactly after wire alignment and writes `result.json`. A compact summary with the verdict and the listed differences returns to the agent.

## Prerequisites

A Discovery project with a CPU node pool and this tool image built from [the Dockerfile](tools/quantum-hamiltonian/Dockerfile). No GPU, quantum hardware, credentials or input files.

## Configuration

| Field | Meaning |
|---|---|
| `n_qubits` | 1 to 6 |
| `energy_unit` | `eV`, `hartree`, `rad/s` or `dimensionless`; one unit for both models, never converted |
| `terms_text`, `left_terms_text`, `right_terms_text` | One-line OpenFermion/HamLib text, for example `-0.5 [] + 0.25 [Z0 Z1]`. Index k is position k of that model's wire order; `[]` is the constant |
| `left_wires`, `right_wires` | Physical wire labels in index order, comma-separated (`A,B,C`), or `unknown` |

Qiskit labels put qubit 0 in the rightmost character, so give the wire order reversed for them.

## Usage

```text
Compare two 3-qubit Hamiltonians in hartree. The original is on wires A, B, C (index 0 = A, 1 = B, 2 = C): -0.5 [] + 0.3 [Z0] + -0.12 [Z0 Z1] + 0.08 [X0 X2] + 0.05 [Y1 Y2]. The converted version uses the same wires A, B, C in the same index order: 0.3 [Z0] + 0.12 [Z0 Z1] + 0.08 [X0 X2] + 0.05 [Y1 Y2]. Use the compare action once and tell me whether the conversion preserved the operator. List every difference it finds.
```

The tool returns `different` with two differences: the constant (-0.5 vs 0 hartree) and a sign flip on ZZI (-0.12 vs +0.12 hartree). See [test-case.json](test-case.json) for this and two further cases.

## Tools

[quantumHamiltonian](tools/quantum-hamiltonian/tool.yaml) exposes `inspect` and `compare`. The [container recipe](tools/quantum-hamiltonian/Dockerfile) pins a Python base image by digest and NumPy wheels by hash. For local tests run `python -B -m unittest test_action test_comparison_receipt test_agent_contract` from the tool folder (the last test needs PyYAML).

## Known Limitations

At most six qubits; real coefficients; no molecular integrals or inferred unit conversions. At most 256 terms per model. `result.json` lists every differing term; for very long lists the summary returned to the chat shows the first ones and says how many. Coefficients are compared exactly as the decimals written, so `0.1 [X0] + 0.2 [X0]` equals `0.3 [X0]`. Comparisons show that operators differ, not how much an energy changes. The agent does not generate Hamiltonians from molecules; produce them with a chemistry package such as OpenFermion with PySCF.

## Contributing

See [the catalog contribution guide](../../CONTRIBUTING.md). Add a labeled failing case with every behavior change and keep the negative cases.
