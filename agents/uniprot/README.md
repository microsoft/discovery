# UniProt - direct REST

[uniprot.agent.md](./uniprot.agent.md) calls UniProt search, record and
FASTA endpoints instead of the container's `query_uniprot` action.

## Setup and use

The [agent profile](./uniprot.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `rest.uniprot.org` over HTTPS. No key, container or Python package is
needed.

> Retrieve P00520's protein name, organism, reviewed status, sequence and
> cross-references. Save the raw JSON and FASTA with release provenance.

The search example should return `results` containing P00520. For multi-page
queries check the `Link` continuation and total header, not just page length.
Test a nonexistent accession separately from a blocked request.

## Behavior and limitations

The profile preserves reviewed status, evidence, isoforms and release
information. It performs database retrieval, not sequence similarity
inference or structural prediction. Complete records can contain more fields
than a field-limited search; it fetches detail when needed.

Raw responses, sequences and `final_results.json` follow the
[output contract](../README.md#execution-and-output-contract).

## Sources

- [UniProt API query documentation](https://www.uniprot.org/help/api_queries)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/uniprot)
- [Catalog metadata](./metadata.yaml)
