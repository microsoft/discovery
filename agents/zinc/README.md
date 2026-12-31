# ZINC / CartBlanche - direct REST

[zinc.agent.md](./zinc.agent.md) replaces the container and embedded
`zinc_utils` bootstrap with direct compound, bulk and search/job requests.

## Setup and use

The [agent profile](./zinc.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `cartblanche.docking.org` over HTTPS. No credentials or scientific
Python dependencies are required.

> Look up ZINC000000000053 and save its SMILES, formula, database identity,
> returned vendor catalogs and the retrieval timestamp.

The profile's single-record HTTP request was checked with this ID. Preserve
alphanumeric ZINC22 identifier case; legacy numeric padding is not a
universal identifier rule.

## Asynchronous operations and known limitation

Bulk queries and SMILES searches submit a job, save its `task` ID and poll
`/search/result/{task}`. The current provider source uses `database`, not
the old helper's `db` field, and separates `dist` from `adist`. Distances
must not be described as a validated Tanimoto threshold.

During authoring, public aspirin searches returned `SUCCESS` with no hits
and an empty-string missing-input token. A corrected provider-documented
form request showed the same anomaly. The profile explicitly rejects that
as an ambiguous result rather than claiming aspirin is absent. Single-ID
lookup worked; positive-match SMILES search is **not certified**. Do not
blindly retry submissions or rely on success status alone.

There is no compound-name lookup in this profile, no purchase automation
and no guarantee that vendor records reflect live stock. Outputs, pending
job IDs and diagnostics follow the shared
[output contract](../README.md#execution-and-output-contract).

## Sources

- [Provider API routes](https://github.com/docking-org/cartblanche22/blob/30157f860eddd1dae9b98d60db394fa8466fd2c9/backend/cartblanche/main/search.py)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/zinc)
- [Catalog metadata](./metadata.yaml)
