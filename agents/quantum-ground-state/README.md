# Quantum Ground-State Reference

## Overview

Gives the exact answer for a small qubit Hamiltonian (1 to 10 qubits) so you can judge an approximate one. Use it to check a VQE run, a quantum-hardware estimate or a classical approximation: it returns the exact ground energy, degeneracy, the gap to the next level and, if you supply one, how far your candidate energy is from exact, including whether it is within chemical accuracy (1.6 mHa) or impossibly below the exact value.

For molecular Hamiltonians you can restrict the answer to a fixed number of alpha and beta electrons. That matters: under Jordan-Wigner the global minimum can belong to a different particle number from the molecule you meant, and the agent reports when it does.

## Architecture

The tool parses one line of OpenFermion/HamLib Pauli text, builds the sparse matrix directly from bit operations (index 0 is the most significant qubit), and diagonalizes it: dense for up to 1,024 states, sparse Lanczos above that. With a sector it diagonalizes only that block and reports whether the operator couples it to other sectors. Only NumPy and SciPy are used.

## Prerequisites

A Discovery project with a CPU node pool and this tool image built from [the Dockerfile](tools/quantum-ground-state/Dockerfile). Every Python wheel is pinned by hash. No GPU, credentials or files.

## Configuration

| Field | Meaning |
|---|---|
| `n_qubits` | 1 to 10 |
| `energy_unit` | `hartree`, `eV`, `dimensionless` or `rad/s`; never converted |
| `terms_text` | One line of OpenFermion/HamLib text, for example `-0.5 [] + 0.25 [Z0 Z1]` |
| `electrons` | `any`, or `n_alpha,n_beta` under the Jordan-Wigner layout alpha0, beta0, alpha1, ... |
| `candidate_energy` | An energy to check in the same unit, or `none` |

## Usage

```text
Find the exact ground-state energy of this 4-qubit H2 Hamiltonian in hartree, in the sector with 1 alpha and 1 beta electron, and check my VQE energy of -1.1372 hartree against it: -0.09886396933545788 [] + 0.17119774903432966 [Z0] + 0.17119774903432963 [Z1] + -0.2227859304041848 [Z2] + -0.22278593040418482 [Z3] + 0.1686221915892095 [Z0 Z1] + 0.12054482205301803 [Z0 Z2] + 0.16586702410589205 [Z0 Z3] + 0.16586702410589205 [Z1 Z2] + 0.12054482205301803 [Z1 Z3] + 0.17434844185575687 [Z2 Z3] + -0.04532220205287401 [X0 X1 Y2 Y3] + 0.04532220205287401 [X0 Y1 Y2 X3] + 0.04532220205287401 [Y0 X1 X2 Y3] + -0.04532220205287401 [Y0 Y1 X2 X3]
```

Expected: -1.13727017 hartree, non-degenerate, sector of dimension 4; the candidate is 7.0e-5 hartree above exact and within chemical accuracy. More cases, including stretched H2 and a candidate below the exact energy, are in [test-case.json](test-case.json). Hamiltonians from the Quantum Molecule Hamiltonian Builder can be passed unchanged.

## Tools

[quantumGroundState](tools/quantum-ground-state/tool.yaml) exposes `solve`. For local tests, run `python -m unittest test_action` from the tool folder (NumPy, SciPy and PyYAML required). They check results against an independent Kronecker-product construction.

## Known Limitations

- At most 10 qubits and 2,048 distinct terms; real coefficients only.
- Exact for the supplied finite Hamiltonian, not the exact energy of a molecule beyond its basis and active space.
- The sector option assumes the Jordan-Wigner alpha/beta interleaved layout; for other mappings use `any`.
- The chemical-accuracy check applies only to hartree.

## Contributing

See [the catalog contribution guide](../../CONTRIBUTING.md). Add a labeled case for every behavior change and keep the rejection cases.
