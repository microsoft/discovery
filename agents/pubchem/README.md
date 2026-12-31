# PubChem - direct REST

[pubchem.agent.md](./pubchem.agent.md) replaces the container's PubChemPy
environment with PubChem PUG REST requests. It supports compound resolution,
properties, synonyms, stored 2D/3D records and documented structure searches.

## Setup

The [agent profile](./pubchem.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [Copilot installation instructions](../README.md#install-in-copilot).
Allow `pubchem.ncbi.nlm.nih.gov` over HTTPS. No API key, Azure deployment,
Python package or container runtime is required.

## Try it

> Look up aspirin. Save its CID, molecular formula, molecular weight,
> ConnectivitySMILES and SMILES, together with the raw response and provenance.

The profile includes a public CID 2244 HTTP request. A successful response has
`PropertyTable.Properties`, a molecular formula and a molecular weight.
Test a nonexistent identifier separately: a valid PubChem not-found fault is
different from throttling, blocked access or a malformed response.

## Behavior and limitations

Calls are paced, batch scope is bounded, and asynchronous searches preserve
their list key. Name ambiguity and missing conformers are explicit. Retrieved
coordinates are not newly computed structures; descriptor retrieval is not
general RDKit computation. Results follow the shared
[output contract](../README.md#execution-and-output-contract), including
`final_results.json` and actual downloaded artifacts.

## Sources

- [PUG REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/pubchem)
- [Catalog metadata](./metadata.yaml)
