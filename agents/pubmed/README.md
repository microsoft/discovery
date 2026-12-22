# PubMed - direct REST

[pubmed.agent.md](./pubmed.agent.md) replaces pymed/Bio.Entrez and the
container helper with ESearch, ESummary, EFetch and ELink HTTP requests.

## Setup

The [agent profile](./pubmed.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `eutils.ncbi.nlm.nih.gov` over HTTPS. The default NCBI contact is
`discovery-catalog@microsoft.com`; no email configuration is required.
Optionally override it with `NCBI_EMAIL` in the host environment
(`PUBMED_EMAIL` is accepted as a fallback override). Optionally set
`NCBI_API_KEY` or `PUBMED_API_KEY` through secret configuration. Never put
API keys into the profile, prompt, metadata or saved provenance.

## Try it

> Find five recent PubMed articles about AML differentiation. Save citations,
> abstracts, PMIDs and PMC availability with the exact query and retrieval date.

Using the default or overridden contact, a valid search returns `esearchresult.idlist`
and `count`. Test a zero-hit query separately from an HTTP failure, and check
that a missing full-text article remains a citation with an explicit warning.

## Behavior and limitations

Searches are bounded and requests paced. The profile handles E-utilities
errors inside HTTP 200 and the PubMed 10,000-hit ESearch ceiling. PMC links
are not a guarantee of unrestricted programmatic full-text rights. No
publisher paywall bypass or invented abstracts are permitted.

Outputs include raw JSON/XML, permitted downloaded text and
`final_results.json` using the shared [output contract](../README.md#execution-and-output-contract).
Custom plots/statistics from the old environment are not included.

## Sources

- [NCBI E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25501/)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/pubmed)
- [Catalog metadata](./metadata.yaml)
