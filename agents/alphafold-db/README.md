# AlphaFold DB - direct REST

[alphafold-db.agent.md](./alphafold-db.agent.md) replaces `fetch_structure`
and its container with the AlphaFold Database metadata and file services.

## Setup and use

The [agent profile](./alphafold-db.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `alphafold.ebi.ac.uk` over HTTPS. No credentials or GPU are required.

> Retrieve existing AlphaFold DB predictions for P00520. Explain multiple
> returned models, then download the requested mmCIF and confidence files.

The public metadata request in the profile should return an array with
model IDs and available download URLs. During authoring, P00520 returned
multiple entries; it is unsafe to assume exactly one model. Check the
requested model identity and verify that each saved download is real.

## Behavior and limitations

Only existing predictions are retrieved. The profile uses returned download
URLs and current field names, preserves coverage/provider/version metadata
and distinguishes pLDDT from PAE. It does not repair/protonate structures,
predict affinity or run new AlphaFold inference.

Metadata and requested files are persisted with `final_results.json` under
the [output contract](../README.md#execution-and-output-contract). Missing
requested downloads produce explicit incomplete results.

The metadata request passed during authoring, but a returned mmCIF download
URL responded with HTTP 403 from this environment. Successful metadata access
does not certify file access. The profile must retain the metadata, report
the denied artifact and stop rather than bypass the restriction.

## Sources

- [AlphaFold DB API](https://alphafold.ebi.ac.uk/api-docs)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/alphafold-db)
- [Catalog metadata](./metadata.yaml)
