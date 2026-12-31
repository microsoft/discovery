# KEGG - direct REST

[kegg.agent.md](./kegg.agent.md) replaces the container's `query_kegg`
action with direct find/get and documented relationship/artifact requests.

## Setup and use

The [agent profile](./kegg.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `rest.kegg.jp` over HTTPS. Confirm applicable KEGG academic/commercial
access terms before use; no credential is embedded or provisioned here.

> Retrieve KEGG compound C00031 and its available pathway/reaction links.
> Save the raw record and preserve all identifier namespaces.

The example in the profile should return a KEGG flat file, not JSON.
Check continuation lines and `///` record boundaries before structured
extraction. Observe operation-specific batching and rate limits.

## Behavior and limitations

The profile does not invent pagination for flat find/list responses.
Database relationships are not causal or experimental conclusions, and
PubChem SIDs must not be relabeled as CIDs.

Raw records, supported artifacts and `final_results.json` follow the shared
[output contract](../README.md#execution-and-output-contract). This edition
does not run pathway simulations or local biochemical computations.

## Sources

- [KEGG REST API manual](https://www.kegg.jp/kegg/rest/keggapi.html)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/kegg)
- [Catalog metadata](./metadata.yaml)
