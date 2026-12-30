# DFTB+ Agent for Microsoft Discovery

> Density-functional tight-binding: fast approximate quantum simulations of large molecular and periodic systems on CPU.

**Domain:** Quantum Chemistry  
**Upstream project:** [https://dftbplus.org](https://dftbplus.org)  
**License:** LGPL-3.0  
**Compute:** CPU-only (no GPU required)

## Overview

This agent packages the upstream project referenced above as a set of Discovery
tool actions. You describe your task in natural language and the agent selects and
runs the appropriate action, returning a structured summary of the results. See the
**Capabilities** and **Tools** sections below for the specific operations it supports.

## Capabilities

- DFTB total-energy and geometry calculations
- Supports molecular and periodic systems

## Architecture

The chat model interprets your request and invokes one of the containerized tool
actions listed under **Tools**. Each action reads files from the input directory,
runs the requested operation inside an isolated container, and writes
`final_results.json` plus any detailed artifacts to the output directory. Runs are
stateless — no data is retained between invocations.

## Tools

| Action | Description |
|---|---|
| `run_dftb` | Run DFTB+ using an hsd input file placed in the input directory. |

## Container Dependencies

- **conda-forge:** dftbplus

## Notes

DFTB+ requires Slater-Koster parameter files for the elements in your system; supply them in the input directory.

## Usage

This agent is invoked through Microsoft Discovery. Provide an input
directory with your data files and an output directory for results.
Each action writes `final_results.json` plus detailed artifacts.

## Prerequisites

- Access to a Microsoft Discovery workspace with permission to deploy and run agents.
- A compute nodepool that satisfies the **Compute** requirement listed at the top of this document.
- A chat model deployment whose name is substituted for `{{CHAT-MODEL}}` at publish time.

## Configuration

| Parameter | Description | Example |
|---|---|---|
| `{{CHAT-MODEL}}` | Chat model deployment used to plan and drive the tool actions. | `gpt-5-deployment` |
| `input_directory` | Directory containing the input files for a run. | `/data/in` |
| `output_directory` | Directory where `final_results.json` and artifacts are written. | `/data/out` |

## Known Limitations

No known limitations at this time. Please report any issues through the repository's issue tracker.

## Contributing

See the repository [`CONTRIBUTING.md`](../../CONTRIBUTING.md) for the catalog's contribution workflow.

## Test case

The runnable case in `test-case.json` sends this prompt:

```text
Make exactly one call to your own tool with this input and report the tool's own diagnostic; do not answer from documentation or inspect the file instead. Check whether run_dftb accepts the directory containing only water.xyz as supplied. Use that directory as input_directory and an empty output_directory. Do not write an HSD deck, obtain parameter files or run the solver.
```
