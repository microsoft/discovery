# Protocol Design Intelligence (PDI) Agent

Connect protocols, trials, and scientific evidence to guide evidence-based clinical study design.

Published by [Expert.ai S.p.A.](https://www.expert.ai/).

## Overview

The Protocol Design Intelligence (PDI) Agent discovers and analyzes historical clinical trials and related scientific publications to identify the most relevant precedents for a proposed study.

The agent combines protocol similarity analysis, clinical outcomes assessment, and scientific evidence retrieval to evaluate protocol characteristics, patient populations, biomarkers, investigational therapies, endpoints, operational design, and clinical outcomes. By incorporating evidence from peer-reviewed publications, the agent explains similarities and differences, surfaces supporting evidence, and generates actionable insights to help optimize study design, assess feasibility, and improve the likelihood of success.

The PDI Agent uses the PDI repository to perform protocol benchmarking, similarity analysis, publication retrieval, and evidence-based study design recommendations.

### Why this agent?

Clinical trial teams often spend significant time reviewing protocols, trial registries, and scientific publications to identify relevant precedent studies and supporting evidence.

The PDI Agent accelerates this process by combining protocol similarity analysis, clinical outcomes assessment, and scientific evidence retrieval into a single explainable workflow. By connecting protocol design decisions with historical trial experience and published evidence, the agent helps study teams make more informed, evidence-based decisions during clinical trial planning and optimization.

### Key differentiators

- Combines clinical trial protocols, outcomes, and scientific publications in a single workflow
- Uses multidimensional similarity assessment rather than keyword matching
- Provides explainable similarity reasoning and supporting evidence
- Connects protocol design decisions with historical trial outcomes
- Designed for Microsoft Discovery and MCP-based scientific workflows
- Extensible to additional therapeutic areas through ontology and data expansion

### What the agent returns

Given a proposed clinical trial protocol, the agent returns:

- Similar historical studies
- Supporting scientific publications
- Similarity explanations
- Relevant clinical outcomes
- Evidence-based protocol design insights

### Data sources

The current dataset includes:

- Global clinical trial registry data
- Peer-reviewed scientific publications
- Life Sciences ontologies and controlled vocabularies
- Expert.ai S.p.A. normalized protocol and clinical concept models

The dataset is updated continuously. New trials and publications are acquired as their sources publish them, and existing records are updated when the source changes them, for example when a trial changes its recruitment status or reports results. As a result, counts, search results and similarity results for the same question can change over time.

## Architecture

The PDI Agent leverages:

- Curated clinical trial data from major registries
- Peer-reviewed scientific publications
- Expert.ai S.p.A. normalized clinical concepts, protocol attributes, and ontology-driven data harmonization
- Protocol similarity services across disease, biomarker, therapy, endpoint, population, operational, and outcome dimensions
- Similarity and evidence-analysis services exposed through MCP interfaces

This is a prompt agent wired to the hosted PDI MCP server. Data and search run on Expert.ai S.p.A. infrastructure; Discovery only holds the catalog metadata and this definition. The tools are read-only.

```text
User prompt
  → get_trial / get_medline             (exact lookup by registry id or PMID)
  → describe_search_fields              (field names, types, vocabulary)
  → search_documents                    (structured Elasticsearch query, counts, aggregations)
  → find_similar_documents              (similar trials/publications to an id or a draft protocol)
  → compare_documents                   (per-dimension similarity of 2–5 studies)
  → find_drugs_for_disease              (drugs used for a condition)
  → find_combination_drugs_for_drug     (drugs combined with a drug, phase/status breakdown)
```

Similarity is scored by two models, and the agent reports their per-category scores as the evidence for each match:

- **Protocol Similarity** compares study design: disease, biomarker, drug/class, endpoint, population, phase/design, inclusion and exclusion criteria, geography.
- **Clinical Evidence Similarity** compares reported results: efficacy, safety, and success/failure. It is available only when both documents have reported results.

Authentication to the MCP endpoint uses a static PDI access token sent as an `Authorization` Bearer header.

## Prerequisites

- A Microsoft Discovery workspace (cloud) with a chat model deployment for `{{CHAT-MODEL}}`.
- Permission to add a tool in the Microsoft Foundry project behind your Discovery workspace.
- A PDI access token. Request one from Expert.ai S.p.A. at CRN@expert.ai.
- Network access from the Discovery runtime to `https://pdi.expertcustomers.ai/mcp/pdi` (HTTPS, port 443).

## Configuration

| Parameter | Description | Example |
|---|---|---|
| `{{CHAT-MODEL}}` | Azure AI Foundry / Discovery chat model deployment name | `gpt-4o-deployment` |

No container image, ACR, or Discovery-managed `tools/` package is required for this agent.

### Connecting the PDI MCP server

Deploying the agent from the catalog does not connect the PDI MCP server. Without the connection the agent has its instructions but no PDI tools, so it cannot retrieve any data. Discovery Studio does not currently expose MCP tool registration, so the connection is created in the Microsoft Foundry project behind your Discovery workspace. Register it once per project, then attach it to each agent that needs it.

1. **Save the agent in Discovery Studio.** Deploy the agent to your project, or create it in Discovery Studio from `agent.yaml`, and save it. The *Open in Foundry* button appears only on a saved agent.
2. **Open it in Foundry.** In Discovery Studio, open the agent under **Resources → Agents** and select **Open in Foundry**.
3. **Create the MCP connection.** In Foundry, select **Tools → Connect a tool**, switch to the **Custom** tab, choose **Model Context Protocol (MCP)** and select **Create**. Enter:

   | Field | Value |
   |---|---|
   | Name | `pdi-expertai-mcp` |
   | Remote MCP Server endpoint | `https://pdi.expertcustomers.ai/mcp/pdi` |
   | Authentication | Key-based |
   | Credential | Key `Authorization`, value `Bearer YOUR_PDI_TOKEN` |

   Select **Connect**. The value must include the `Bearer ` prefix. A missing or wrong token makes the server answer `401`; the PDI server does not support OAuth sign-in.
4. **Attach the connection to the agent.** Open the `pdi-expertai-mcp` tool, select **Use in an agent** and pick the PDI agent.
5. **Configure the allowed tools and approval.** In the agent, open the configuration of `pdi-expertai-mcp` in the **Tools** list and set:

   | Setting | Value |
   |---|---|
   | Allowed tools | `get_trial`, `get_medline`, `describe_search_fields`, `search_documents`, `find_similar_documents`, `compare_documents`, `find_drugs_for_disease`, `find_combination_drugs_for_drug` |
   | Approval setting | **Always auto-approve all tools** |

   All eight tools are read-only. Auto-approval is required: with the default setting every tool call waits for a confirmation, and in an autonomous task run nobody is there to give it, so the agent stalls. Select **Apply**.
6. **Save the agent** in Foundry. Back in Discovery Studio, the agent now lists `pdi-expertai-mcp` among its tools.

**The credential is shared at project level.** It is stored in the Foundry project connection, and every user and agent in that project uses the same PDI token. There is no per-user sign-in, so PDI access and usage are attributed to the token, not to individual users. If you need separate access per team, use separate Foundry projects with separate tokens.

Keep the token only in the Foundry connection. Never put it in an agent definition, a task description, or a source repository.

## Usage

1. Deploy the agent and connect the PDI MCP server as described in [Connecting the PDI MCP server](#connecting-the-pdi-mcp-server).
2. In a Discovery Studio session, address the agent and ask a question.

### Example questions

- What completed breast cancer trials are most similar to my proposed protocol?
- Which studies evaluated comparable patient populations and biomarkers?
- What endpoints were used in similar Phase II and Phase III trials?
- Which publications reported outcomes from these studies?
- What protocol design choices were associated with successful clinical outcomes?
- How does this protocol compare with historical studies in terms of efficacy, safety, and operational feasibility?
- Which published studies provide evidence supporting the use of these biomarkers and endpoints?
- What historical evidence suggests that this protocol design is likely to succeed or face enrollment and operational challenges?

Prompts on specific studies, with the tools they use:

| Prompt | Tools used |
|---|---|
| Find trials and publications similar to NCT02000622. | `find_similar_documents` |
| Compare NCT01740427 and NCT02422615  | `compare_documents` |
| What does PMID 28578601 report? | `get_medline` |
| Which drugs are most used in HER2-positive breast cancer trials? | `find_drugs_for_disease` |
| How many phase II trials of pembrolizumab exist, by recruitment status? | `describe_search_fields`, `search_documents` |

Trials are cited by registry id and publications by PMID, linked to their registry record or PubMed page, so every result can be verified at the source. Answers state how many documents matched and how many were examined.

### Service availability

The PDI MCP server is available 24 hours a day from Monday to Friday (24/5), Eastern Time (ET — covering both EST and EDT, the local time on the US East Coast, including daylight saving time). It is switched off on weekends.

Outside these hours the server cannot be reached: tool calls fail with a connection error or an HTTP 5xx error, and the agent cannot retrieve any data. Nothing needs to be reconfigured; the connection works again when the service is back on.

### Maintenance mode

The PDI data is refreshed from time to time, for example when the trial and publication indices are rebuilt. During these windows the server is put into maintenance mode, so that it doesn't return incomplete or inconsistent results.

While maintenance mode is on:

- **Your connection stays up.** Clients can still connect and list the tools; you don't need to reconfigure or reconnect anything.
- **Every tool call returns an error** instead of data, with a message explaining the maintenance and, when known, when it is expected to end. For example: *"PDI data is being updated until 14:00 UTC; retry later."*
- **Nothing is partially served.** A call either runs normally or returns the maintenance message; you never get results from a half-rebuilt index.

Once maintenance ends, tool calls work again without any action on your side.

A connection failure or an HTTP 5xx error is a different problem: it means the server is unreachable, not that it is in maintenance.

If you build your own integration on this server, treat the maintenance error as temporary: show the message to the user and retry after the time it gives, if any, rather than in a tight loop.

### Deployment options

The Protocol Design Intelligence (PDI) Agent can be deployed:

- As a standalone agent for protocol benchmarking and evidence analysis.
- As part of Microsoft Discovery scientific workflows.
- As a composable component within larger clinical research and trial design solutions.

## Known Limitations

The initial implementation focuses on breast cancer clinical research and leverages clinical trial registry data and scientific publications in oncology. The architecture is designed to support additional therapeutic areas through extension of the underlying data, ontologies, and evidence sources.

- Questions about other diseases return no results, apart from incidental matches such as basket trials that also enrol breast cancer patients.
- `find_similar_documents` ranks by design fields only and has no overall score; `compare_documents` provides an overall 0–1 score per similarity model.
- Clinical Evidence Similarity is unavailable for draft protocols and for trials that have not reported results.
- Structured searches use controlled vocabulary (e.g. phases, patient segments, mechanisms of action); a value not used in the data matches nothing rather than erroring.
- For Medline publications, inclusion and exclusion criteria are LLM-derived from the abstract, not taken from a real eligibility section.
- The tools are read-only.
- The endpoint uses a static bearer token; OAuth will be supported in the near future. The token is stored in a shared Foundry project connection, so there is no per-user sign-in.
- The MCP connection is not created by the catalog deployment; it must be set up manually in Foundry (see [Connecting the PDI MCP server](#connecting-the-pdi-mcp-server)).
- The service is available Monday to Friday only (Eastern Time, ET) and is switched off on weekends; see [Service availability](#service-availability).
- During data refreshes the server is in [maintenance mode](#maintenance-mode): tool calls return a maintenance error until the refresh ends.

## Disclaimer

This agent is intended to support clinical research, protocol development, and study planning activities. Results and recommendations are derived from historical clinical trial data and scientific publications and should be reviewed by qualified teams before making study design decisions.

## Terms and data handling

Use of the PDI service is governed by Expert.ai S.p.A.'s terms:

- [Terms of service](https://pdi.expertcustomers.ai/terms)
- [Privacy policy](https://pdi.expertcustomers.ai/privacy)


### What is sent to the PDI server

The PDI server receives only the arguments of the tool calls the agent makes, not the whole conversation:

- registry ids, PMIDs, drug and disease names, and structured search queries;
- protocol drafts, when you ask the agent to find studies similar to a planned study (`find_similar_documents` with `protocol_draft`) or to compare a draft with existing studies (`compare_documents`). A draft can include conditions, drugs, phase, endpoints, countries and free-text eligibility criteria.

The rest of the conversation is processed by the chat model deployment in your own Discovery workspace, under your Azure terms.

### How the data is handled

- **Not retained.** Tool-call arguments, including protocol drafts, are used to run the query against the indexed PDI data and return the results. They are not retained in identifiable form after the response is returned.
- **No user-specific training.** The data you send is not used to train models specific to you or your organization.
- **Aggregated, anonymized use.** As permitted by section 19.3 of the [Terms of service](https://pdi.expertcustomers.ai/terms), Expert.ai S.p.A. may use data in aggregated and anonymized form to improve the service and its models. You can opt out at any time by contacting CRN@expert.ai.
- **Location.** Requests are processed in the United States (Azure East US region).

Do not include confidential information in protocol drafts unless this is permitted by your organization and by the terms above.

## Support

This agent is published and supported by [Expert.ai S.p.A.](https://www.expert.ai/).

For access details, endpoint information, authentication requirements, and support contacts, see the [Support Page](https://pdi.expertcustomers.ai/support).

- Contact, including access token requests: CRN@expert.ai

## Contributing

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for the Discovery Catalog contribution workflow.
