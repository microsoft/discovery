# Agent Authoring Guide

> **Audience:** Anyone authoring an agent for the Discovery catalog — Microsoft engineers and external contributors alike. Both use the same submission flow; the only difference is that Microsoft-authored content may set `publisher.party: 1p` while third-party content uses `publisher.party: 3p`.
>
> **Scope:** Defining and submitting **prompt agents** (`kind: prompt`). Only prompt agents are accepted in this repository.

For starter-kit authoring, see [`starter-kit-authoring-guide.md`](./starter-kit-authoring-guide.md).

**Submission minimum:** Include a [runnable case](#required-runnable-case) for every new agent or material behavior change. A usage suggestion alone is not a test. Every container tool must also be deployable as submitted: its Dockerfile builds the image you tested from the tool folder (no scaffold gate, unconditional `exit 1`, or install steps left as comments), and its `tool.yaml` name is 3-24 letters, digits or hyphens, the Azure Discovery limit.

---

## Table of contents

1. [Overview](#1-overview)
2. [Before you start](#2-before-you-start)
3. [Folder layout](#3-folder-layout)
4. [`metadata.yaml`](#4-metadatayaml)
5. [`agent.yaml`](#5-agentyaml)
6. [Tools (optional)](#6-tools-optional)
7. [`README.md`](#7-readmemd)
8. [Submitting a pull request](#8-submitting-a-pull-request)
9. [Schema reference](#9-schema-reference)

---

## 1. Overview

This repository is the canonical metadata catalog that powers Microsoft Discovery. Every agent is validated, reviewed, and published through this repo before it is surfaced to customers in Discovery Studio. Agent code, container images, and model weights live in your own infrastructure; you contribute **metadata + documentation** here.

The catalog uses a single, flat layout: every agent lives under `agents/<agent-name>/` regardless of who authored it. Whether the agent is from a Microsoft team or an external partner is captured by the optional `publisher.party` field inside `metadata.yaml`.

---

## 2. Before you start

- [ ] Confirm your agent is a **prompt agent** (`kind: prompt`). Workflow and hosted-container agents are not currently accepted.
- [ ] You have access to a model deployment your agent will use (typically an Azure AI Foundry deployment).
- [ ] Your proposed agent name is unique across `agents/`.
- [ ] You have a fork of this repository and have signed the Microsoft CLA when prompted (the CLA bot will guide you on your first PR).
- [ ] You have a support URL and contact email ready.

---

## 3. Folder layout

```text
agents/
└── <agent-name>/
    ├── metadata.yaml       ← Required
    ├── agent.yaml          ← Required
    ├── README.md           ← Required
    ├── test-case.json      ← Required for new agents and behavior changes
    └── tools/              ← Optional; only if your agent uses custom containerised tools
        └── <tool-name>/
            ├── tool.yaml
          ├── Dockerfile
          └── test_<tool-name>.py  ← Optional; run in your own isolated CI
```

**Folder-name rules**

- Kebab-case (`a-z`, `0-9`, `-`).
- Maximum 64 characters.
- Must equal the `name:` value inside `metadata.yaml`.
- Must be unique across `agents/`.

### Required runnable case

Place `test-case.json` beside `agent.yaml`. Give a reviewer enough information to repeat a representative task and decide whether it passed without relying on the agent's opinion. Use the submitted agent, satisfy its documented prerequisites, upload the listed files, and send the prompt verbatim. For example, a CSV statistics agent could use:

```json
{
  "inputs": "Attach readings.csv (in test-inputs/): UTF-8 text with a value column of 2, 4 and 6.",
  "files": ["readings.csv"],
  "prompt": "Use the statistics tool on readings.csv. Report the row count and arithmetic mean of value.",
  "expected": "Exactly 3 data rows; arithmetic mean = 4 (absolute tolerance 0.000001).",
  "evidence": "Inspect the statistics tool's result for count=3 and mean=4; compare both with the final answer."
}
```

To cover edge cases, use `{"cases": [ ... ]}` with up to 20 cases in the same shape. Automated test runs use the first case; reviewers may run any of them.

**Input files ship with the agent.** List every file a case needs in `files` and commit it under `agents/<name>/test-inputs/` (plain file names, small redistributable fixtures, no credentials or customer data). Test runners upload that folder before running the case, so a case whose files are missing cannot run. Stable public identifiers (for example a PDB ID) need no file.

**Keep the README in sync.** Use at least one case `prompt`, verbatim, as a usage example in `README.md`, so the documented example is the one that is tested.

Use concrete values or stable public identifiers (pin the version if results depend on it). Describe required setup in `inputs`. In `expected`, state what would fail: values and units, tolerances, required records, or another observable invariant. In `evidence`, name the native output, trace, or artifact and the assertion to make against it. For a response-only task, explain why no native artifact applies and what to inspect in the answer. Never commit credentials, customer data, private links, or raw sensitive traces.

Keep the cases aligned with the changed behavior. The static check (UTF-8 JSON, at most 64 KiB) runs for changes to `agent.yaml`, `metadata.yaml` (for example a dependency binding), non-Markdown files under `tools/`, `test-inputs/`, or the case itself. It requires the four nonempty text fields in every case, every listed file in `test-inputs/`, and one case prompt in the README. Documentation-only edits, removals of entire agents, and untouched agents do not require backfill. For behavior changes elsewhere, the same submission requirement applies at review. Static validation does not invoke the agent or establish that it passed. In the PR, separate the expected result from what you actually observed; if not run, give the blocker. Only run cases separately in an authorized environment.

---

## 4. `metadata.yaml`

`metadata.yaml` is the discovery contract for your agent. It drives the agent's appearance in Discovery Studio and its entry in `.auto-registry/agent-registry.json`.

```yaml
name: clinical-summary-agent          # Required — kebab-case, must match the folder name
type: agent                           # Required — must be 'agent'
version: 1.0.0                        # Required — semantic version: MAJOR.MINOR.PATCH

associated_tools:                     # Optional — list of paths to each tool sub-folder under this agent
  - agents/clinical-summary-agent/tools/clinical-summary

associated_agents:                    # Optional — paths to other agents this one depends on at runtime
  - agents/another-agent

publisher:
  name: Contoso Legal Tech            # Required — display name of the team or company
  contact: support@contoso.com        # Required — valid email
  support_url: https://contoso.com/support       # Required — HTTPS URL
  party: 3p                           # Optional — '1p' for Microsoft, '3p' for third-party (drives PR labelling)

description: >                        # Required — up to 500 characters
  Summarises clinical notes into structured SOAP format. Supports English-language
  input from US hospital systems.

tags:                                 # Required — at least one lowercase kebab-case tag
  - healthcare
  - clinical
  - summarisation

supported_regions:                    # Optional — omit if globally available
  - eastus
  - swedencentral

compliance:                           # Optional — include only if certified
  hipaa: true
  soc2: false
```

**Field reference**

| Field | Required | Notes |
|---|---|---|
| `name` | ✅ | Kebab-case; must equal the folder name. |
| `type` | ✅ | Always `agent`. |
| `version` | ✅ | SemVer (`MAJOR.MINOR.PATCH`). Bump on meaningful change. |
| `publisher.name` | ✅ | Display name of the publishing team or company. |
| `publisher.contact` | ✅ | Valid email address whose domain has usable MX, A, or AAAA DNS records. This does not prove mailbox ownership. |
| `publisher.support_url` | ✅ | Reachable public HTTPS webpage (issue tracker or support page) that returns HTML. |
| `publisher.party` | optional | `1p` (Microsoft) or `3p` (third-party). Used only for the contribution-source PR label; not validated against folder location. |
| `description` | ✅ | Plain-language description, up to 500 characters. |
| `tags` | ✅ | Non-empty array of kebab-case strings. |
| `associated_tools` | optional | Paths to tool sub-folders inside this agent's `tools/` directory. Each path must exist on disk. |
| `associated_agents` | optional | Paths to other agents this one depends on at runtime. |
| `supported_regions` | optional | Azure region aliases (e.g. `eastus`, `uksouth`, `swedencentral`). Omit for global. |
| `compliance` | optional | Boolean flags for `hipaa` and `soc2`. |

> **YAML hygiene:** duplicate mapping keys, hidden / OS-artefact files (`.DS_Store`, `.env`, `*.swp`, …), and binary blobs are rejected by the PR pipeline. Model-weight files must be Git-LFS tracked, ≤ 5 GB each, and in an allowed format — see the validator output for details if these checks fire.

---

## 5. `agent.yaml`

`agent.yaml` defines the agent's behaviour. It must conform to [`docs/schemas/agent-schema-v2.json`](../schemas/agent-schema-v2.json).

**Only `kind: prompt` is accepted in this repo.**

```yaml
kind: prompt                          # Required — must be "prompt"
name: ClinicalSummaryAgent            # Required — PascalCase or camelCase
displayName: Clinical Summary Agent
description: Summarises clinical notes into SOAP format.

model:                                # Required
  id: "{{CHAT-MODEL}}"                # Parameterised — end user supplies their model deployment name
  options:
    temperature: 0.3
    maxOutputTokens: 2048

instructions: |                       # Required — system prompt; YAML block scalar (|); max 32,000 chars
  You are a clinical documentation specialist. Given raw clinical notes,
  produce a structured SOAP note with the following sections:
  - Subjective: patient-reported symptoms
  - Objective: observed findings
  - Assessment: clinical impression
  - Plan: recommended next steps

  Always use formal medical language. Never speculate beyond the provided notes.
  If a section cannot be completed from the input, write "Insufficient information."

discoveryExtensions:                  # Required when the agent has a tools/ directory
  humanInTheLoop: Disabled
  tools:
    - toolId: '{{ehrLookupToolId}}'   # ARM resource ID — resolved at deploy time
      confirmation: Disabled
  disableDataHandlingTools: false
  disableDiscoveryInjectedTools: false
```

**Notes**

- **Parameterised values** use `{PLACEHOLDER}` syntax. They pass schema validation as plain strings; Discovery Studio identifies them as deploy-time inputs.
- **Knowledge-base agents** can omit `tools/` and the `discoveryExtensions.tools` block, and instead use `discoveryExtensions.knowledgeBases`:

  ```yaml
  discoveryExtensions:
    knowledgeBases:
      - knowledgeBaseId: "/bookshelves/{BOOKSHELF}/knowledgeBases/{KB}/versions/{VERSION}"
  ```

- Do **not** use the AgentSchema `tools:` array with `kind: custom` — that type is not recognised by AI Foundry and will cause HTTP 400 errors at deploy time. Only use the top-level `tools:` array for Foundry-native tool kinds (`web_search`, `file_search`, `code_interpreter`, `mcp`, `openapi`, etc.).

---

## 6. Tools (optional)

Only add a `tools/` subfolder if your agent uses **custom containerised tools**. Each tool needs:

```text
tools/
└── ehr-lookup/
    ├── tool.yaml         ← Conforms to docs/schemas/tool-definition-schema.json
    └── Dockerfile
```

**`tool.yaml` example:**

```yaml
name: ehr-lookup
description: Retrieves patient records from the EHR system.
version: 1.0.0
category: healthcare

infra:
  - name: ehr-lookup-container
    infra_type: container
    image:
      acr: "{name}.azurecr.io/ehr-lookup:1.0.0"
    compute:
      min_resources: { cpu: 1, ram: 2 }
      max_resources: { cpu: 4, ram: 8 }

actions:
  - name: get_patient_record
    description: Returns the full record for a given patient ID.
    infra_node: ehr-lookup-container
    command: "python run_action.py --action get_patient_record"
    input_schema:
      type: object
      properties:
        patient_id:
          type: string
          description: The unique patient identifier.
      required:
        - patient_id
```

**Constraints enforced by the PR pipeline**

- A tool can be **infra-only** (no `actions:`) — `actions` is an optional array that defaults to empty. Only `name`, `description`, `version`, `category`, and `infra` are strictly required.
- `infra[].name`, `actions[].name`, `actions[].output_mount_configurations[].output_name`, and `actions[].inline_files[].mount_path` must all be unique within a single `tool.yaml`.
- Every name listed in `actions[].input_schema.required` must appear in `properties`.
- Each `actions[].infra_node` must reference an entry in `infra[].name`.
- Container image references must use the deployer-substituted ACR placeholder format `{name}.azurecr.io/<image>:<tag>`; do not hardcode a registry name such as `myregistry.azurecr.io`.
- Every tool subfolder must contain both `tool.yaml` and `Dockerfile`.
- Podman `Containerfile` names are not accepted. For a guarded conversion, see
  the [Podman-to-Docker migration guide](./podman-to-docker-migration.md) or
  invoke `/migrate-podman-containerfile <path>`.
- If a `tools/` directory exists, `agent.yaml.discoveryExtensions` must declare the corresponding tools so they are wired up at deploy time.
- Optional tool tests must use `test_*.py` or `*_test.py` naming. Their presence is published as `auto:has-tests`, but the repository's privileged PR workflows do not execute submitted code; run these tests in your own isolated environment or CI before submission.

---

## 7. `README.md`

The README is the **primary documentation surface** for your agent — it's what customers see in Discovery Studio and what reviewers evaluate your contribution against. A thin or placeholder README will fail the documentation checks.

### Required sections

Your `README.md` must include all of these section headings:

- `# <Agent display name>` (top-level heading)
- `## Overview` (or `## Description`)
- `## Architecture` (or `## How it works`)
- `## Prerequisites`
- `## Configuration` (or `## Parameters`)
- `## Usage` (or `## Getting Started`)
- `## Known Limitations` (or `## Limitations`)
- `## Tools` — required when `tools/` exists
- `## Contributing` (or a reference to `CONTRIBUTING.md`)

> Avoid placeholder markers (`TODO`, `FIXME`, `XXX`) in the README, `metadata.yaml`, or `agent.yaml` — they are blocked by the validator.

### Images

Documentation may include local **PNG, JPEG, GIF, WebP, or inert SVG** images.
Each image must:

- be no larger than **1 MiB**;
- contain the format claimed by its extension;
- be embedded from a Markdown file within the same agent folder (for example,
  `![Architecture](media/architecture.png)`); and
- for SVG, contain no scripts, event handlers, embedded documents, remote
  resources, animation, or entity declarations.

Unreferenced images and other binary formats are rejected. Compress or resize
larger documentation images, or host them externally over HTTPS.

### Example skeleton

```markdown
# Clinical Summary Agent

A concise one-paragraph description: what the agent does, who it is for,
and what the primary outcome is. This appears as the agent's summary card
in Discovery Studio.

## Overview

Explain the problem this agent solves. Answer:
- What scenario or workflow does it address?
- Who is the intended user?
- What does a successful outcome look like?

## Architecture

Describe how the agent works end-to-end. Include:
- The model being used and why
- External dependencies: APIs, databases, services, knowledge bases
- Data flow: what goes in, what comes out, what state (if any) is maintained

## Prerequisites

List everything a user needs before they can deploy this agent:
- Azure subscription and required role assignments
- Azure AI Foundry project with the required model deployment
- API endpoints / credentials your tools require

## Configuration

| Parameter | Description | Example |
|---|---|---|
| `{{CHAT-MODEL}}` | Azure AI Foundry model deployment name | `gpt-4o-deployment` |

| Variable | Required | Description |
|---|---|---|
| `EHR_API_ENDPOINT` | ✅ | Base URL of the EHR REST API |
| `EHR_API_KEY` | ✅ | API key — store in Azure Key Vault |

## Usage

1. Deploy via Discovery Studio.
2. Fill in the configuration parameters above.
3. Invoke the agent with a sample input.

## Tools

Document each tool the agent uses, with inputs and outputs.

## Known Limitations

List any caveats, unsupported scenarios, or known issues.

## Support

For issues or questions, contact <support@example.com> or open an issue at
https://github.com/<your-org>/<your-repo>/issues.

## Contributing

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for the catalog's contribution
workflow.
```

---

## 8. Submitting a pull request

All contributors submit PRs from a **fork**. Direct pushes to `main` are not permitted; only Microsoft Discovery maintainers can merge.

```bash
# 1. Fork the repo at https://github.com/microsoft/discovery (use the GitHub UI)

# 2. Clone your fork
git clone https://github.com/<your-org>/discovery.git
cd discovery

# 3. Add the upstream remote to stay current
git remote add upstream https://github.com/microsoft/discovery.git

# 4. Sync before starting work
git fetch upstream && git merge upstream/main

# 5. Create a working branch in your fork
git checkout -b add-clinical-summary-agent

# 6. Add your agent folder
mkdir -p agents/clinical-summary-agent
# … create metadata.yaml, agent.yaml, README.md, and (optionally) tools/ …

# 7. Push to your fork and open a PR against microsoft/discovery:main
git add agents/clinical-summary-agent/
git commit -m "feat: add clinical-summary-agent"
git push origin add-clinical-summary-agent
# Open the PR from your fork in the GitHub UI.

# 8. Sign the CLA when prompted (one-time per GitHub account).
```

What happens next:

1. Read-only **PR Review** checks structure, schemas, policy, documentation, and secrets. Independent checks, including **Check Agent Removal Impact**, report separately. Fork runs may require maintainer authorization; resolve merge conflicts before `pull_request` checks can run.
2. **PR Review Report** publishes diagnostic labels and comments asynchronously. Rule findings may appear inline or in a summary with remediation hints. Source check results and run logs remain authoritative if feedback is unavailable; address findings and push a follow-up commit.
3. The `pr-validation-passed` label reflects PR Review, not every required check. GitHub requests CODEOWNERS review independently of this label.
4. All required checks, at least one CODEOWNERS approval, and other configured review requirements must be satisfied. A maintainer then merges the PR or enables GitHub's native auto-merge; workflows do not approve or enroll it automatically.

If you remove or rename an agent, also review
[starter-kit removal impact](starter-kit-authoring-guide.md#agent-removal-impact).
For missing feedback, see the
[workflow troubleshooting guide](../validation-workflow-testing.md#troubleshoot-missing-or-stale-feedback).

---

## 9. Schema reference

| Schema | Validates | Path |
|---|---|---|
| `metadata-schema.json` | `metadata.yaml` in every agent | [`docs/schemas/metadata-schema.json`](../schemas/metadata-schema.json) |
| `agent-schema-v2.json` | `agent.yaml` for every agent | [`docs/schemas/agent-schema-v2.json`](../schemas/agent-schema-v2.json) |
| `tool-definition-schema.json` | `tool.yaml` inside each tool subfolder | [`docs/schemas/tool-definition-schema.json`](../schemas/tool-definition-schema.json) |
| `registry-schema.json` | The auto-generated `.auto-registry/agent-registry.json` | [`docs/schemas/registry-schema.json`](../schemas/registry-schema.json) |
