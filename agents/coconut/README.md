# COCONUT - direct REST

[coconut.agent.md](./coconut.agent.md) replaces the natural-products container
and `coconut_utils` with search and Bioschemas HTTP requests.

## Setup and use

The [agent profile](./coconut.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `coconut.naturalproducts.net` over HTTPS. No credentials, pandas or
scientific SDKs are required.

> Search COCONUT for five caffeine records. Save returned identifiers,
> structures, source information and the detailed Bioschemas record for the
> selected caffeine entry.

The profile includes a public POST example. Verify the nested
`data.data` record list and pagination fields; the detail endpoint instead
returns JSON-LD. Both routes were exercised with public caffeine data during
authoring.

## Behavior and limitations

The profile distinguishes text, exact, similarity, substructure and tag
searches. It retains source/organism/citation information without interpreting
database membership as experimental confirmation.

Simple JSON/CSV exports and `final_results.json` follow the shared
[output contract](../README.md#execution-and-output-contract).
Local cheminformatics, new property calculations and custom analysis are
not part of this edition.

## Sources

- [COCONUT](https://coconut.naturalproducts.net)
- [Original HTTP mapping](https://github.com/microsoft/discovery/blob/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/coconut/tools/coconut/coconut_utils.py)
- [Catalog metadata](./metadata.yaml)
