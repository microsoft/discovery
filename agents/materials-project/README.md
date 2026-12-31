# Materials Project - direct REST

[materials-project.agent.md](./materials-project.agent.md) replaces the
container's `MPRester` call with the authenticated materials summary API.

## Setup

The [agent profile](./materials-project.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `api.materialsproject.org` over HTTPS. Configure `MP_API_KEY` in the
target host's secret environment; requests use the `X-API-KEY` header.
Never put the key into the profile, prompt, metadata, saved URL or a
command's visible arguments. The profile describes stdin-based header
delivery for POSIX curl; use an equivalent secure mechanism on other hosts.

## Try it

> Retrieve five Fe2O3 materials with formation energy per atom, band gap and
> energy above hull. Preserve polymorph IDs, units and database provenance.

Verify a parsed `data` array and `meta`, and check `errors` even after an
HTTP 200. Test missing/invalid credentials without printing them.
The public OpenAPI schema was checked for the route, header, filters and
pagination; an authenticated data query requires the user's configured key.

## Behavior and limitations

Formula and chemical-system filters are distinct. Pagination uses `_skip`
and `_limit`, not SDK arguments or invented page tokens. This agent
retrieves precomputed calculations; it does not run DFT or infer missing
measurements. Raw data and `final_results.json` use the shared
[output contract](../README.md#execution-and-output-contract).

## Sources

- [REST schema](https://api.materialsproject.org/docs)
- [Provider setup](https://docs.materialsproject.org/downloading-data/using-the-api/getting-started.md)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/materials-project)
- [Catalog metadata](./metadata.yaml)
