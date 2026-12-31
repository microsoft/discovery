# Ensembl - direct REST

[ensembl.agent.md](./ensembl.agent.md) replaces the container's symbol-lookup
action with direct Ensembl lookup and related retrieval endpoints.

## Setup and use

The [agent profile](./ensembl.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `rest.ensembl.org` over HTTPS. No API key or bioinformatics packages are
required.

> Look up human BRCA2, including transcripts, canonical transcript, stable
> gene ID and assembly. Save the raw response and provenance.

The profile's example should return a gene object with `id`, `species` and
`assembly_name`, plus expanded features. Check that the selected transcript
and translation are not mistaken for the gene itself.

## Behavior and limitations

The human-species default is disclosed. Requested archives/builds must be
verified instead of silently substituted. Cross-references, known variation
records and sequence retrieval use explicit endpoints; this is not de novo
variant analysis or clinical interpretation.

Lookup routes do not necessarily paginate. Batch limits, provider errors,
missing records and release context are retained using the shared
[output contract](../README.md#execution-and-output-contract).

## Sources

- [Ensembl REST documentation](https://rest.ensembl.org)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/ensembl)
- [Catalog metadata](./metadata.yaml)
