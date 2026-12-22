# OPSIN - direct REST

[opsin.agent.md](./opsin.agent.md) replaces the py2opsin/Java container with
the hosted EMBL-EBI systematic-name parser.

## Setup and use

The [agent profile](./opsin.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `www.ebi.ac.uk` over HTTPS for `/opsin/`. No credentials or Java
installation is needed. Get approval before sending confidential names.

> Convert ethanol and acetone to SMILES, standard InChI and CML. Save each
> original name, provider warnings and raw response.

The profile's ethanol request should return `status`, `smiles`, `stdinchi`
and `cml`. Validate application status, not merely HTTP 200. Test an
unparseable name and a stereochemical name without altering the input.

## Behavior and limitations

Use `/opsin/ws/{encoded-name}`, not the obsolete Cambridge-style `.json`
route. The agent retains name-parse warnings, standard/nonstandard InChI
distinctions and per-input failures. It does not invent a structure, perform
database identity lookup as a hidden fallback, or create 3D coordinates.

Raw and requested structure/image files plus `final_results.json` follow
the [output contract](../README.md#execution-and-output-contract).
The hosted parser's version can differ from the original local JAR.

## Sources

- [OPSIN service](https://www.ebi.ac.uk/opsin/#webservice)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/opsin)
- [Catalog metadata](./metadata.yaml)
