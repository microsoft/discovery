# ChEMBL - direct REST

[chembl.agent.md](./chembl.agent.md) replaces the container and
`chembl_utils` with direct compound, target, activity and assay requests.

## Setup and use

The [agent profile](./chembl.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `www.ebi.ac.uk` over HTTPS for `/chembl/`. No API key or scientific
Python dependencies are needed.

> Retrieve five ChEMBL activity records for CHEMBL203. Preserve assay IDs,
> activity types, relations, values, units and pChEMBL values when available.

The HTTP example in the profile should return an `activities` array and
`page_meta`. Check that a bounded result retains the total and next link.
An empty valid collection is distinct from an access or parsing error.

## Behavior and limitations

Pagination, identifier resolution, bounded enrichment and provenance replace
the helper's orchestration. Raw pages and `final_results.json` follow the
[output contract](../README.md#execution-and-output-contract).

Keep potency inequalities, missing values, species and assay conditions.
Neither identifier cross-references nor model reasoning establish a
co-crystal structure. General statistical analysis, custom plots, QSAR and
byte-for-byte helper output compatibility are outside this REST edition.

## Sources

- [ChEMBL REST documentation](https://www.ebi.ac.uk/chembl/api/data/docs)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/chembl)
- [Catalog metadata](./metadata.yaml)
