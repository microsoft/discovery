# Quantum Molecule Hamiltonian Builder

## Overview

Turns a small molecule into the qubit Hamiltonian that quantum algorithms such as VQE and quantum phase estimation take as input. Give a geometry, basis, charge, spin and active space; the agent returns the operator as OpenFermion/HamLib text, the active-space integrals as FCIDUMP, and reference energies. Every Hamiltonian is checked before it is returned: its lowest eigenvalue in the requested electron sector must equal the PySCF CASCI energy to within 1e-8 hartree, or nothing is emitted.

The catalog's PySCF and Psi4 agents compute energies. This agent produces the *qubit operator* that a quantum computer would need, and works with the [Quantum Hamiltonian Verifier](../quantum-hamiltonian/README.md) and the Quantum Ground-State Reference agent.

## Architecture

1. [PySCF](https://pyscf.org) runs RHF (closed shell) or ROHF (open shell) and fixes each orbital's sign deterministically.
2. PySCF CASCI computes the reference energy in the chosen active space, with lower orbitals frozen.
3. The active-space one- and two-electron integrals become a fermionic operator, mapped to qubits by [OpenFermion](https://quantumai.google/openfermion) with Jordan-Wigner or Bravyi-Kitaev. Terms below 1e-12 hartree are dropped and counted.
4. Self-check: the Jordan-Wigner operator is diagonalized within the requested (alpha, beta) electron sector and must reproduce CASCI. For Bravyi-Kitaev, the emitted operator must also be isospectral with Jordan-Wigner.

## Prerequisites

A Discovery project with a CPU node pool and this tool image built from [the Dockerfile](tools/quantum-molecule-hamiltonian/Dockerfile). Every Python wheel is pinned by hash. No GPU, credentials or input files are needed.

## Configuration

| Field | Meaning |
|---|---|
| `geometry` | `Symbol x y z` entries in angstrom separated by semicolons |
| `basis` | `sto-3g`, `6-31g` or `cc-pvdz` |
| `charge`, `multiplicity` | Total charge and 2S+1; the high-spin Ms = S sector is built |
| `active_electrons`, `active_orbitals` | Active space, or `all`; at most 6 orbitals (12 qubits) |
| `mapping` | `jordan_wigner` or `bravyi_kitaev` |

Qubit order follows OpenFermion: index `2k` is the alpha spin orbital of active orbital `k`, index `2k+1` its beta partner, and index 0 is the leftmost qubit.

## Usage

```text
Build the qubit Hamiltonian for H2 at a bond length of 0.7414 angstrom (geometry: H 0 0 0; H 0 0 0.7414) in the STO-3G basis, neutral singlet, all electrons and orbitals active, Jordan-Wigner mapping. Report the number of qubits and terms, the Hartree-Fock and CASCI energies, and whether the self-check passed.
```

Expected: 4 qubits, 15 terms, Hartree-Fock -1.11668439 and CASCI -1.13727017 hartree, self-check passed. More cases, including frozen-core LiH, triplet O2 and an over-sized request, are in [test-case.json](test-case.json).

## Tools

[quantumMolHamiltonian](tools/quantum-molecule-hamiltonian/tool.yaml) exposes `build`. Outputs are `result.json`, `hamiltonian.txt` and `FCIDUMP`. To run the tests, build the image and execute `python -m unittest test_action` inside it; they compare against OpenFermion's bundled Psi4-generated H2 and LiH data.

## Known Limitations

- At most 12 qubits (6 active orbitals), 20 atoms, the listed bases, and charges from -2 to +2.
- CASCI is exact only within the chosen basis and active space, not the exact energy of the molecule. No orbital optimization (CASSCF), no geometry optimization and no point-group symmetry.
- Active orbitals are taken by orbital energy directly above the frozen core. When that boundary splits a degenerate shell, `degenerate_orbitals` is reported and the result depends on an arbitrary choice.
- Open shells use ROHF and only the Ms = S sector.

## Contributing

See [the catalog contribution guide](../../CONTRIBUTING.md). Add a labeled case for every behavior change and keep the rejection cases.
