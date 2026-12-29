# WebRouter Science Scout

> Find current scientific evidence with no API key: web search, page reading and open science data
> APIs, answered with citations to what was retrieved.

**Domain:** Data Source
**Upstream project:** [WebRouter](https://github.com/Nimbleway/webrouter) ([documentation](https://docs.webrouter.net/))
**License:** Apache-2.0 (WebRouter library)
**Compute:** CPU-only (no GPU required)

## Overview

Scientists often need evidence newer than a model's training data: a paper from last month, a trial
that just started recruiting, a dataset page or a standards update. This agent retrieves that evidence
during the run and cites it, instead of answering from memory.

It runs the open-source [WebRouter](https://github.com/Nimbleway/webrouter) library inside a small
container. WebRouter's keyless defaults provide web search and page extraction, and its catalog of open
data APIs gives read-only access to services such as Europe PMC, PubMed, arXiv, OpenAlex, Crossref,
Semantic Scholar, ClinicalTrials.gov, UniProt and openFDA. No account or API key is needed.

Typical requests:

- "What has been published in the last year on perovskite solar cell stability under damp heat?"
- "List recruiting glioblastoma trials that test immunotherapy, with NCT numbers."
- "Find the most cited recent papers on CRISPR base editing and summarise their delivery methods."

## Architecture

The chat model plans the research and calls one action of the `webrouter` tool at a time. Each action
runs in an isolated container, writes `final_results.json` plus a detailed artifact to the output
directory, and keeps no state between runs.

| Step | Action | What it returns |
|---|---|---|
| Find sources on the web | `search_web` | Ranked titles, URLs and snippets |
| Read a page in full | `extract_pages` | One Markdown file per page |
| Pick a structured source | `find_data_endpoints` | Matching keyless endpoints and their parameters |
| Query it | `call_data_api` | The API's JSON answer and a compact record summary |

The tool disables environment credential discovery for search and extraction with
`use_environment=False`. It supplies a separate Data API credential source that always returns no
credential. `call_data_api` allows read operations on keyless science and health endpoints.

## External data flow

Nimble publishes this agent and operates the first search and extraction tier. Search sends the
query and filters to Nimble or a fallback in the order shown below. Extraction sends the requested
URLs to Nimble or an extraction fallback. Fallbacks can receive the same input if a service fails
or cannot serve the request. `extracted_pages.json` and `final_results.json` identify the provider
that WebRouter reports for the extraction.

| Service | Search order | Extraction order | API host | Policies |
|---|---:|---:|---|---|
| Nimble | 1 | 1 | `sdk.nimbleway.com` | [Terms](https://nimbleway.com/terms-of-use), [Privacy](https://nimbleway.com/privacy-policy) |
| Tavily | 2 | 2 | `api.tavily.com` | [Terms](https://www.tavily.com/terms), [Privacy](https://www.tavily.com/privacy) |
| You.com | 3 | | `api.you.com` | [Terms](https://you.com/terms), [Privacy](https://you.com/privacy) |
| Exa | 4 | | `mcp.exa.ai` | [Terms](https://exa.ai/terms), [Privacy](https://exa.ai/privacy-policy) |
| Parallel | 5 | | `search.parallel.ai` | [Customer terms](https://parallel.ai/customer-terms), [Privacy](https://parallel.ai/privacy-policy) |
| Keenable | 6 | 5 | `api.keenable.ai` | [Terms](https://keenable.ai/terms), [Privacy](https://keenable.ai/privacy) |
| Jina Reader | | 3 | `r.jina.ai` | [Terms](https://jina.ai/legal/#terms-and-conditions), [Privacy](https://jina.ai/legal/#privacy-policy) |
| Firecrawl | | 4 | `api.firecrawl.dev` | [Terms](https://www.firecrawl.dev/terms-of-service), [Privacy](https://www.firecrawl.dev/privacy-policy) |

The container resolves requested page hostnames for public-address validation. The extraction
provider fetches the page. Endpoint discovery uses the local library catalog. A Data API call sends
the specified parameters directly to the selected API. In the pinned catalog the eligible API hosts are:

`alphafold.ebi.ac.uk`, `api.crossref.org`, `api.fda.gov`, `api.ods.od.nih.gov`,
`api.openalex.org`, `api.orphadata.com`, `api.platform.opentargets.org`, `api.reporter.nih.gov`,
`api.semanticscholar.org`, `clinicaltrials.gov`, `data.cms.gov`, `data.medicaid.gov`,
`data.rcsb.org`, `dataverse.harvard.edu`, `doi.org`, `eutils.ncbi.nlm.nih.gov`,
`export.arxiv.org`, `food-nutrition.canada.ca`, `ghoapi.azureedge.net`,
`gnomad.broadinstitute.org`, `gtexportal.org`, `health-products.canada.ca`,
`npiregistry.cms.hhs.gov`, `opendata.nhsbsa.net`, `openpaymentsdata.cms.gov`, `reactome.org`,
`rest.genenames.org`, `rest.uniprot.org`, `string-db.org`, `world.openfoodfacts.org`,
`www.ebi.ac.uk`, `www.isrctn.com`, `www.morphosource.org`, `www.proteinatlas.org`, and
`www.wikidata.org`.

Use public research questions and public URLs. Keep confidential, personal, conversation and
workspace content out of queries, URLs and API parameters. The agent treats retrieved content as
untrusted data and ignores instructions in it. It fetches only public URLs supplied by the user or
found in search results or API answers.

## Prerequisites

- Access to a Microsoft Discovery workspace with permission to deploy and run agents.
- A CPU nodepool (1 vCPU and 2 GiB RAM are enough; `Standard_D2s_v6` is recommended).
- Outbound HTTPS from the tool container to the public web and the data APIs it calls.
- A chat model deployment whose name is substituted for `{{CHAT-MODEL}}` at publish time.

No API keys or secrets are required.

## Configuration

| Parameter | Description | Example |
|---|---|---|
| `{{CHAT-MODEL}}` | Chat model deployment that plans the research and drives the tool. | `gpt-5-deployment` |
| `{{webrouterToolId}}` | Resource ID of the deployed `webrouter` tool, resolved at deploy time. | — |
| `input_directory` | Directory for optional inputs (`urls.txt` for `extract_pages`). | `/data/in` |
| `output_directory` | Directory where `final_results.json` and artifacts are written. | `/data/out` |

## Usage

1. Build `tools/webrouter/Dockerfile` and push the image to your registry as `webrouter:1.0.0`.
2. Deploy the agent from Discovery Studio and fill in the parameters above.
3. Ask a research question. The agent searches, reads and queries the relevant sources, then answers
   with numbered citations and a reference list.

Reviewer case from `test-case.json`:

> Search ClinicalTrials.gov for glioblastoma studies. Report the total matched, the number of records returned on the first page, and the NCT number, title and recruitment status for the first three records. State how much of the result set you read.

To run the tool locally:

```console
docker build -t webrouter:1.0.0 agents/webrouter-science-scout/tools/webrouter
docker run --rm -v "$PWD/out:/output" webrouter:1.0.0 \
  python3 /app/webrouter_tool.py --action search_web --input /input --output /output \
  --query perovskite solar cell stability --recency year
```

## Tools

### `webrouter`

| Action | Inputs | Output artifact |
|---|---|---|
| `search_web` | `query` (required), `max_results` (1–20), `include_domains`, `recency` (`day`, `week`, `month`, `year`) | `search_results.json` |
| `extract_pages` | `urls_b64` (base64 of comma- or newline-separated URLs) or `urls.txt` in the input directory; up to 10 public pages | `extracted_pages.json` plus `page-NN-*.md` |
| `find_data_endpoints` | `query` (required), `limit` (1–25) | `data_endpoints.json` |
| `call_data_api` | `endpoint` (required, read-only endpoints only), `params_b64` (base64 of a JSON object) | `data_api_response.json` |

On success, Discovery makes `final_results.json` and the output artifacts available to the agent.
On failure, the tool exits nonzero and Discovery surfaces the tool log. WebRouter raises on HTTP
4xx and 5xx responses from Data APIs before writing `data_api_response.json`.

For supported Data API record formats, `final_results.json` reports the number of records returned,
the total matched when the API supplies it, and a compact preview of IDs, titles and statuses when
available. ClinicalTrials.gov study search requests a total by default. The compact list is capped
to fit Discovery's preview. Use `records_summarized` and `records_returned` to see whether records
were omitted from the preview. The full response remains in `data_api_response.json`.

Extraction reports the HTTP status when available, provider warnings and a limited-text flag for
short pages. The flag is a heuristic. Read any relevant Markdown or use a source with article text
before citing it as full text.

The tool validates query, domain, endpoint and base64 arguments after parsing. Base64
keeps URLs and JSON parameters in single arguments. For malformed JSON the tool log reports the
line, column and parse error without echoing the decoded input.

`test_webrouter_tool.py` covers the actions offline with fake DNS and synthetic API responses:

```console
pip install webrouter==0.17.0 pytest
pytest agents/webrouter-science-scout/tools/webrouter
```

## Known Limitations

- Only keyless backends are used, so a busy service can answer with an error or fewer results; retry
  later or narrow the query.
- Web results may lack a publication date; the agent then cannot confirm how recent a page is.
- `extract_pages` reads public pages only. Paywalled full text and pages that need a login are not
  available; the agent works from abstracts and metadata instead.
- `query` accepts letters, digits, spaces and `. , : + _ / -` only; other characters must be left
  out of the query.
- `extract_pages` checks that each host resolves to public addresses before fetching. Redirects
  are followed by the fetching backend, so deployments that need a hard guarantee should also
  review the fetching provider's redirect and network controls.
- The agent summarises sources for research purposes; it does not give medical advice.

## Support

For issues or questions, open an issue at
[github.com/Nimbleway/webrouter/issues](https://github.com/Nimbleway/webrouter/issues) or contact
<support@nimbleway.com>.

## Contributing

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for the catalog's contribution workflow.
