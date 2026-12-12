# MDAnalysis Agent for Microsoft Discovery

> Analyze molecular dynamics trajectories from GROMACS, AMBER, NAMD, LAMMPS and more. Computes RMSD, RMSF, radius of gyration, and structural properties over time.

**Domain:** MD Analysis  
**Upstream project:** [https://www.mdanalysis.org](https://www.mdanalysis.org)  
**License:** GPL-2.0  
**Compute:** CPU-only (no GPU required)

## Overview

This agent packages the upstream project referenced above as a set of Discovery
tool actions. You describe your task in natural language and the agent selects and
runs the appropriate action, returning a structured summary of the results. See the
**Capabilities** and **Tools** sections below for the specific operations it supports.

## Capabilities

- Read trajectories from all major MD engines
- Compute RMSD, RMSF, and radius of gyration
- Selection-based structural analysis

## Architecture

The chat model interprets your request and invokes one of the containerized tool
actions listed under **Tools**. Each action reads files from the input directory,
runs the requested operation inside an isolated container, and writes
`final_results.json` plus any detailed artifacts to the output directory. Runs are
stateless — no data is retained between invocations.

## Tools

| Action | Description |
|---|---|
| `analyze_trajectory` | Compute RMSD, radius of gyration, and RMSF for a trajectory given a topology and coordinate file. |

## Container Dependencies

- **pip:** MDAnalysis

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
Use analyze_trajectory with topology explicitly set to water.xyz, selection all and no separate trajectory. From trajectory_metrics.json report the frame count, mass-weighted radius of gyration and fitted RMSD to the first frame, in angstroms. Do not simulate additional frames.
```
