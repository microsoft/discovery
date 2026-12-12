# TM-align / US-align Agent for Microsoft Discovery

> Sequence-order-independent protein structural superposition returning TM-score and RMSD for pairwise structure comparison.

**Domain:** Structural Biology  
**Upstream project:** [https://zhanggroup.org/TM-align/](https://zhanggroup.org/TM-align/)  
**License:** Free for academic use  
**Compute:** CPU-only (no GPU required)

## Overview

This agent packages the upstream project referenced above as a set of Discovery
tool actions. You describe your task in natural language and the agent selects and
runs the appropriate action, returning a structured summary of the results. See the
**Capabilities** and **Tools** sections below for the specific operations it supports.

## Capabilities

- Pairwise structural superposition
- TM-score and RMSD reporting

## Architecture

The chat model interprets your request and invokes one of the containerized tool
actions listed under **Tools**. Each action reads files from the input directory,
runs the requested operation inside an isolated container, and writes
`final_results.json` plus any detailed artifacts to the output directory. Runs are
stateless — no data is retained between invocations.

## Tools

| Action | Description |
|---|---|
| `align_structures` | Structurally align a query PDB against one or more reference PDBs with TM-align. |

## Container Dependencies

- **conda-forge:** tmalign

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
Use align_structures once with ubq-copy.pdb as query and 1UBQ.pdb as the explicit reference. Return both length-normalized TM-scores and the RMSD from the actual alignment. Do not fetch other structures.
```
