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
| Query it | `call_data_api` | The data API's JSON answer, unchanged |

The tool builds its router with `use_environment=False`, so provider keys that happen to be set in the
container environment are never read or billed. `call_data_api` accepts only keyless endpoints in the
science and health categories and only read operations.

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

Every action also writes `final_results.json` with a short summary and a `run.log`, including when
the input is invalid. On failure, `final_results.json` holds the error message and the tool exits
non-zero; for `call_data_api` that includes a non-2xx answer from the API, whose body stays in
`data_api_response.json`.

Free-text inputs never reach the shell as raw text: `query` and `include_domains` are limited to
shell-safe characters by the input schema, and URLs and data API parameters travel base64-encoded.

`test_webrouter_tool.py` covers the actions offline with a fake router (no network, no keys):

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
  restrict the worker's network egress to the public internet.
- The agent summarises sources for research purposes; it does not give medical advice.

## Support

For issues or questions, open an issue at
[github.com/Nimbleway/webrouter/issues](https://github.com/Nimbleway/webrouter/issues) or contact
<support@nimbleway.com>.

## Contributing

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for the catalog's contribution workflow.
