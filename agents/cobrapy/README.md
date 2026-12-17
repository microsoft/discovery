# COBRApy Agent for Microsoft Discovery

> Constraint-based reconstruction and analysis of genome-scale metabolic models: flux-balance analysis, FVA, and gene knockouts.

**Domain:** Systems Biology  
**Upstream project:** [https://opencobra.github.io/cobrapy/](https://opencobra.github.io/cobrapy/)  
**License:** LGPL-2.0/GPL-2.0  
**Compute:** CPU-only (no GPU required)

## Overview

This agent packages the upstream project referenced above as a set of Discovery
tool actions. You describe your task in natural language and the agent selects and
runs the appropriate action, returning a structured summary of the results. See the
**Capabilities** and **Tools** sections below for the specific operations it supports.

## Capabilities

- Flux-balance analysis (FBA)
- Flux variability analysis and single-gene knockouts

## Architecture

The chat model interprets your request and invokes one of the containerized tool
actions listed under **Tools**. Each action reads files from the input directory,
runs the requested operation inside an isolated container, and writes
`final_results.json` plus any detailed artifacts to the output directory. Runs are
stateless — no data is retained between invocations.

## Tools

| Action | Description |
|---|---|
| `flux_balance_analysis` | Load SBML metabolic models and run flux-balance analysis, reporting the objective value. |

## Container Dependencies

- **pip:** cobra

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
Use flux_balance_analysis on unit-flow.json as supplied. Report the solver status, objective value, reaction count and metabolite count from its fba.json row. Do not alter bounds, add reactions or load a biological model.
```
