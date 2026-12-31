# AlphaFold DB Agent for Microsoft Discovery

> Retrieve precomputed protein structure predictions and confidence scores from the AlphaFold Protein Structure Database (no inference).

**Domain:** Data Source  
**Upstream project:** [https://alphafold.ebi.ac.uk](https://alphafold.ebi.ac.uk)  
**License:** CC-BY-4.0 (data)  
**Compute:** CPU-only (no GPU required)

## Overview

This agent packages the upstream project referenced above as a set of Discovery
tool actions. You describe your task in natural language and the agent selects and
runs the appropriate action, returning a structured summary of the results. See the
**Capabilities** and **Tools** sections below for the specific operations it supports.

## Capabilities

- Fetch predicted structures (PDB/mmCIF) by UniProt accession
- Retrieve per-residue pLDDT confidence

## Architecture

The chat model interprets your request and invokes one of the containerized tool
actions listed under **Tools**. Each action reads files from the input directory,
runs the requested operation inside an isolated container, and writes
`final_results.json` plus any detailed artifacts to the output directory. Runs are
stateless — no data is retained between invocations.

## Tools

| Action | Description |
|---|---|
| `fetch_structure` | Fetch AlphaFold predicted structures by UniProt accession (one per line or via parameter). |

## Container Dependencies

- **pip:** requests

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
Make exactly one call to your own tool with this input and report the tool's own diagnostic; do not answer from documentation or inspect the file instead. Exercise only the missing-accession input check of fetch_structure. Supply an input directory containing just hydrogen-pair.xyz and omit accession. Do not infer an accession, contact a database, fetch a structure, design or run inference.
```
