# PDB Search - direct REST

[pdb-search.agent.md](./pdb-search.agent.md) replaces the PDBSearch container
and helper modules with RCSB Search, Data and coordinate downloads.

## Setup and use

The [agent profile](./pdb-search.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `search.rcsb.org`, `data.rcsb.org` and `files.rcsb.org` over HTTPS.
No key or scientific Python packages are needed.

> Find five hemoglobin structures, retrieve their methods, resolution and
> ligand metadata, then download mmCIF files for the two selected entries.

The profile supplies a minimal search JSON body and submission command.
Verify `result_set`/`total_count`, then fetch detail from the separate Data
API. Test a valid zero-match/HTTP 204 response separately from an error.

## Behavior and limitations

The profile retains complete entry/entity identifiers, pages search results
and uses actual polymer/nonpolymer entity IDs. It prefers mmCIF when legacy
PDB format is unavailable, with an explicit warning.

Custom plots, RDKit work, PDB Insights ranking/preparation, protonation and
geometric analysis are not included. Outputs use the shared
[output contract](../README.md#execution-and-output-contract), with actual
downloaded files rather than claimed or fabricated artifacts.

## Sources

- [RCSB Search API](https://search.rcsb.org)
- [RCSB Data API](https://data.rcsb.org)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/pdb-search)
- [Catalog metadata](./metadata.yaml)
