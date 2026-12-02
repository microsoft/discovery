# Discovery Toolbox

> Your command center for [Microsoft Discovery](https://learn.microsoft.com/en-us/azure/microsoft-discovery/) — an IT DevOps–focused VS Code extension for the setup, management, and operation of the Azure infrastructure required to run the platform.

Microsoft Discovery is the AI for Science platform that enables agentic-driven scientific research and development. Discovery Toolbox provides an end-to-end deployment and management experience — including instantiation of agents, tools, models, knowledge bases (Bookshelves), and the supercomputer compute pool — plus subscription-wide resource inventory with cascade tear-down, declarative validation plans, live agent chat, and a `@discovery` chat participant for natural-language operations.

**Current version:** `v1.11.99`

---

## Install

**Requirements:** Visual Studio Code **1.95+** on Windows, macOS, or Linux.

1. Open the **[`vsix/` folder](https://github.com/microsoft/discovery/tree/main/utilities/discovery-toolbox/vsix)** and download the file with the highest version number — `DiscoveryToolbox-v<version>.vsix`.
2. In VS Code, open the Command Palette (**`Ctrl+Shift+P`** / **`Cmd+Shift+P`**) and run **`Extensions: Install from VSIX…`**, then pick the file you downloaded.
3. Reload VS Code when prompted, then click the **Discovery Toolbox** icon in the Activity Bar to open the **Welcome** page. From there, jump into the **Onboarding Journey** for a guided walk-through.

> **Updating.** The toolbox checks for new releases on activation and shows a banner on the Welcome page. Click **Install Now** to upgrade in place, or repeat the steps above with a newer `.vsix`.

Finish active Toolbox operations before installation/reload. An extension
update does not rewrite existing Azure resources or deployed agent instructions.

---

## What Discovery Toolbox does

- 🔧 **End-to-end deployment** — Provision the full Microsoft Discovery platform from scratch (VNets, supercomputers, workspaces, projects, chat models, storage, managed identities) using a bundled, hardened Bicep template, deployed directly from inside VS Code with live terminal output.
- 🤖 **Agent & tool publishing** — Publish AI agents and containerized tools directly to your Discovery environment. Create from scratch or from the catalog, then build tool images **remotely via ACR Tasks** — no local Docker required — and push them straight to your Azure Container Registry.
- 🛡️ **Prerequisite validation** — Check Azure prerequisites, RBAC roles, resource providers, quotas, policies, **network security perimeter**, and configuration. Supported remediations are actionable; permission or platform blockers are reported explicitly. The full check catalogue is broader than the blocking deployment gate.
- 🗂️ **Inventory & cleanup** — Subscription-wide scan of every Discovery resource group, workspace, project, agent, supercomputer, storage account/container, UAMI, Bookshelf, ACR registry, and orphan MRG. Per-leaf delete and full project / workspace / supercomputer cascade tear-down with type-confirm modals (gated by `mdToolbox.enableCleanup`).
- 📊 **Architecture visualization** — See your entire Discovery deployment topology as an interactive diagram (workspaces, projects, agents, supercomputers, storage, networking) with real-time health status. Export as PNG (2×) or SVG, or browse a built-in example dataset.
- 💰 **Cost analysis** — Track per-resource costs across your Discovery resource groups (daily, weekly, monthly breakdowns). Sortable table with RG and service filters, plus direct links to the Azure Portal cost blade.
- 📋 **Operational monitoring** — 5-signal diagnostics dashboard (Resource Health, Active Alerts, Advisor Recommendations, Service Health, Diagnostic Settings) across main and managed resource groups, with KPI tiles.
- 📜 **Operations History** — Per-resource CRUD audit log of every create and delete the toolbox performs, persisted to global state and filterable by op type, target, RG, region, and status.

## Key capabilities

- **Onboarding Journey** — Guided 6-step path (Discover → Evaluate → Engage → Triage → Onboard → Deploy & Build) with curated links to the Azure announcement, MS Learn docs, and solutions page.
- **Dashboard** — At-a-glance health of every section with colored status tiles, KPI/hybrid metric tiles, and completion tracking.
- **Chat Progress** — Current Discovery tool calls, paged reads and live tracked operations, separate from the latest deployment/validation rail, durable run history and the editable `@discovery` plan. A returned call is not a passed check or verified cleanup; other extensions and Copilot reasoning are not observed.
- **Starter Kits** — One-click deploy of official Microsoft Discovery starter kits (curated domain agent bundles — chemistry, silicon, life sciences, physics) from the public `microsoft/discovery` registry, in a gallery page or in chat.
- **Tenant & Subscription Switcher** — Switch the toolbox's target by picking a tenant, then a subscription under it, or find a subscription's owning tenant from just its id.
- **Guided Quota Requests** — A quota-request builder that pre-checks the required resource providers (a model-quota request stalls until Microsoft.CognitiveServices is registered), offers one-click registration, and drives a semi-automated portal form filler.
- **Chat Capabilities & Help** — `@discovery /help` lists what the participant can do; a Dashboard capabilities card surfaces the same catalog plus a live inventory of the `#discovery_*` tools.
- **Prerequisites** — Azure CLI, Bicep, login, tenant, subscription, region — including approved-region validation against the Azure locations API.
- **Deployment Settings** — Region + resource group selectors that act as both the deployment target for new infrastructure and the management scope used to discover existing deployments.
- **Permission Auditing** — Enumerate 15 RBAC roles with member resolution (users, groups, service principals, managed identities) across subscription, RG, and child-resource scopes.
- **Role Summary** — 3-persona capability matrix (Platform Admin · Scientist · Reader) showing what each persona can and can't do based on current role assignments.
- **Quota Management** — vCPU and AI Foundry TPM quotas per region with one-click quota-form data generation; NetApp Files reported informationally.
- **Region Readiness** — Per-region readiness preflight: vCPU/GPU headroom, node-pool SKU availability (with an allowlisted-alternative recommendation), model TPM, and network/security guardrails side-by-side, with a region picker (home regions by default; add any region to vet a cross-region target).
- **Network Security** — Inspect the Discovery control-plane identity, NSP Perimeter Joiner role, assignment and subscription Reader. Unreadable identity remains unverified; evidence quality and current deployment blocking are separate. Permission-writing actions require a verified assignee.
- **Checklist** — The end-to-end Validation Checklist: one dense, linear table that walks a whole deployment top-to-bottom (every pre-flight check, then every validation stage) with live status, collapsible detail, and an Input column of the resource names each stage will create. Reflects both chat- and UI-driven runs.
- **Pre-flight** — One consolidated page over the whole check catalogue, in a prescriptive run order, with per-check age (a freshly-run check never makes the rest look fresh), a blockers-first report you can export as Markdown or HTML, and **Export to PowerShell** — a standalone bundle generated from the same declarative specs the in-product checkers use, so it cannot drift into a second implementation. Checks that would create Azure resources are opt-in and are named when skipped, because a skipped check is not a passing one.
- **Run Manifest** — Export, hand-edit and re-validate the exact manifest an end-to-end run will execute, so a run can be reviewed before it costs hours.
- **Environment Validator** — Under Operations, select an existing workspace and customize Inspect, Smoke or Deep presets over an explicit checklist. Choose deployed agents and your own grounding fact; review the plan before active tests. Results retain uncertainty, suggested next steps and local history/export.
- **Repair Center** — Separate read-only workspace re-PUT eligibility assessment. Applicable findings link here; execution is not enabled until a supported procedure and safe original configuration are established. Validation is never repair authorization.
- **Bicep Deployment** — Validate, configure, and deploy the bundled template with real-time terminal output and a live Infra Status bar.
- **Inventory** — Subscription-wide scan of every Discovery resource group, workspace, project, agent, supercomputer, storage account, container, UAMI, ACR, MRG, and Bookshelf — with inline per-leaf delete and cascade tear-down (project / workspace / supercomputer) when `mdToolbox.enableCleanup` is on. The scan also sweeps for **orphaned foundations** — Discovery infrastructure that outlived its workspace, which a workspace-rooted scan cannot see at all — and labels every resource group it finds with an ownership verdict. Only genuinely spent foundations are offered for teardown; a group holding a live workspace, or Discovery records beside somebody's running workload, is reported for completeness and never proposed for deletion.
- **Bookshelf Status** — Indexing progress and knowledge-base health for every bookshelf, including the per-KB failures that otherwise surface only as an empty answer.
- **Agents Page** — Combined catalog browser + agent inventory across workspaces and projects with model, tools, KBs, and Studio/Foundry links.
- **Tool Publishing** — End-to-end ACR build & push pipeline via ACR Tasks (no local Docker required), with image verification and ARM deploy.
- **Agent Publishing** — Create agents from scratch or catalog with 8-phase deploy progress events and retry on failure.
- **Architecture Export** — Export your deployment topology as PNG (2×) or SVG; Show Example mode with realistic sample data.
- **Cost Analysis** — Per-RG cost queries with daily/weekly/monthly breakdowns, RG and service filters.
- **Diagnostics** — 5 signals with 6 KPI tiles and 5 collapsible data tables across main + managed resource groups.
- **Cleanup** — Preview per-resource or cascade deletion before confirming. Cleanup is opt-in, partial failures remain visible, and a missing resource group is a no-op, not a completed deletion. Cross-scope chat operations pair `subscriptionId` with `tenantId`.
- **Tracking Log** — Azure Activity Log viewer with date range presets, search, sort, and expandable detail rows.
- **Operations History** — Per-resource CRUD log of every create/delete the toolbox performs (workspace, chat model, project, storage, UAMI, agent, MRG, Bookshelf, ACR registry, ACR image), persisted to global state and filterable by op type, target, RG, region, and status.
- **Activity Log** — Every Azure API call routed through a logged fetch wrapper for full traceability and troubleshooting.
- **Documentation** — Embedded MS Learn docs browser (no git clone required).
- **Sidebar Health Overlays** — Per-section busy and error icons in the Activity Bar tree, gated by `mdToolbox.sidebar.showBusyOverlay` / `showErrorOverlay`.
- **Update Checker** — Automatic version check on startup with a welcome-page banner and VS Code notification when a new version is available.
- **Reset to First-Run** — Clear all local settings and cached state to return the toolbox to a clean first-run experience — handy for demos or escaping stale state. Right-click the **Introduction** sidebar group; your deployed Azure resources are not affected.

## Enabling deployment and cleanup

Select your tenant and subscription in **Azure Scope**, then run **Pre-flight**.
Chat writes require `mdToolbox.advancedDevProxy.allowDeploys`; deletion also
requires `mdToolbox.enableCleanup`. Enable them deliberately in VS Code Settings
or through confirmation-guarded `discovery_applySetting`. These settings do not
grant Azure permissions or bypass per-action approval. Discovery project
administration does not automatically grant Entra tenant administration.
Do not reload VS Code while an operation is running.

### Bounded JANUS validation default

New E2E plans include the complete `janus-smoke-v1` script: fixed seeds, five
generations, population 30, one shard and a simple molecular-weight fitness,
without a drug-like rejection filter. A 300-second isolated-worker deadline
is enforced in code. Five distinct parseable non-seed structures are required;
worker errors, timeouts or insufficient results fail without invented output.

The parent launcher treats platform-supplied command arguments as inert data,
never shell commands or workload overrides. Its private worker arguments stay
strict. `JANUS_SMOKE_RESULT` records the ignored argument count, actual script
SHA-256 and output directory alongside the worker result. Compare the actual
tool call and receipt, not only the agent's final answer.

This is runtime/infrastructure smoke testing, not scientific novelty, drug
quality or safety certification. Scheduling/response budgets remain separate,
and the existing single verifier re-ask may still occur. Single-shard worker
count follows the runtime's visible CPUs; this is not a new CPU cap or a
node-pool change. Saved/custom plans retain their original questions and
assertions. Review a newly generated plan to adopt the default; installing a
build does not rewrite an existing campaign or its historical failures.

### Investigation names

Investigation IDs use 3-24 letters, digits or hyphens. The chat tool and
Interactions page validate that shared rule before authentication or requests;
the REST/MCP service boundaries enforce it too. Invalid explicit names are
not silently shortened. With `discovery_askAgent`, an omitted
`investigationName` defaults to `conversationName`, so a longer conversation
name needs a separate valid investigation ID.

A local name rejection means no prompt was submitted, not a failed JANUS
execution or a successful runtime test. It does not refund a campaign attempt
or authorize a retry. Preserve the recorded allowance and obtain any required
approval before submitting a corrected request.

### Agent response timeouts

An agent still `in_progress` at the polling deadline did not return a verified
empty answer. Toolbox preserves its response/conversation IDs, last observed
status and poll count. Required verification is **NOT RUN**, and the run cannot
pass. A completed empty answer still fails its verifier.

Validation may use one available recovery action for at most two minutes of
read-only polling of that same response, retaining the original timeout.
It does not resend the question or use REST-to-MCP fallback after a polling
failure. Token acquisition and in-flight reads are deadline-bounded.
Local polling timeout/cancellation does not cancel server work: inspect the
identified conversation in Interactions or Studio before resending or cleanup.
Use `discovery_inspectResponse` or **Validation > Interactions > Inspect an
existing response (read-only)** for an exact-ID read. Supply paired tenant and
subscription IDs, workspace ARM ID, project, conversation ID and response ID;
the optional investigation name is checked too. No dropdown selection or
deployment-setting change is required.

Successful REST `discovery_askAgent` replies include the service `responseId`
when available, alongside `conversationName`, so inspection does not require
opening a local conversation log. MCP replies may not expose a response ID.

The inspector uses existing VS Code sign-in silently and has a one-minute
overall deadline. It returns observed state, pending confirmations, provider
errors, output-item summaries and redacted response evidence. Reads are capped
at 2 MiB, text excerpts at 32,000 characters, and summaries at 20 output items;
truncation is explicit. It never sends, approves or cancels a prompt and performs
no deployment, role change or cleanup. A terminal response does not independently
prove every child job stopped. Review copied evidence before sharing; it can
include prompts, generated code and tool outputs.
The response's last status does not establish a backend root cause.

JSON reads are parsed before redaction, so secret-like text does not corrupt
JSON delimiters or turn malformed input into success. Known credential echoes,
including escaped values and property names, are masked without changing the
outgoing request. Environment Validator's workspace, ARM-list and agent-detail
reads, plus exact-response inspection, share their 2 MiB per-body limit with
the Activity Log clone. Exceeding it reports unavailable evidence; the HTTP
status remains the status actually received.

### Testing an existing environment

Use **Operations > Environment Validator** or `discovery_validateEnvironment`.
Inspect is read-only. Smoke adds a selected-agent response assertion; Deep also
selects repeatability and grounding checks. Profiles only set the visible
checkboxes: change them and select up to five deployed agents before previewing.
Grounding needs a known expected fact from your own KB. Passed assertions are
not proof of scientific correctness or independent tool execution.

Active plans require approval and the deployment opt-in. They may execute
agent tools, incur charges and create retained test conversations; no automatic
cleanup, role grants or environment redeployment occur. Review the full impact
and tool-confirmation choice up front. Stop affects local orchestration, not
server-side agent work. Reports are local and are not automatically uploaded.
`discovery_assessEnvironmentRepair` exposes the separate read-only Repair Center
assessment; a recommendation does not authorize or perform workspace re-PUT.
Its workspace detail cards show available lifecycle timestamps, placement,
connections, linked resources, identity, network/encryption settings and
redacted tags. Missing values stay explicit. The public workspace ARM schema
does not expose deployed software versions; API versions and ETags are labeled
separately. Recommendations follow the observed verdict, not a generic repair
checklist.

### Optional AI grading before unattended validation

For advisory response grades, choose **Prerequisites > AI Language Model >
Prepare AI grading** while present. The same action is available through
confirmed `discovery_runAction({ handler: "prepareValidationGrading" })`.
It sends a short Copilot request so VS Code can ask for consent up front.
The grader uses `mdToolbox.scorecard.defaultJudgeModel`, separately from the
description model picker.

Preparation is local to the current editor session/model preference and is
cleared by model-access changes or a failed/timed-out request. Without it,
requested grades are recorded as **Not graded**, not zero, and background
validation does not start a consent-bearing request. An agent's
`scoreResponse: false` opts out entirely. Declared deterministic verifiers
still decide pass/fail; a missing or low advisory grade cannot change them.
Judge selection, request and streaming share a five-minute deadline.

### Catalog instructions and access

Catalog agents retain the complete YAML instruction text, including paragraphs,
line breaks and indentation. If an older deployment received only part of its
instructions, update the instructions or redeploy that agent through an approved
workflow after updating Toolbox. A source change or extension install alone
does not repair the server-side agent.

The known public catalog may recover anonymously after an eligible authenticated
401/403. Access details retain the observed GitHub response and request IDs;
they do not assume an expired token or missing organization consent. This
fallback does not apply to private/custom repositories or explicit backoff.
It covers recursive tool-image build-source downloads as well as registry and
YAML reads. GitHub download failures identify that boundary and do not recommend
Azure reauthentication as a fix. Incomplete source downloads stop before
queuing an image build.

### Review the evidence before acting

The optional internal-only campaign controller is not included in this customer
extension. Its automation reuses the public validation, probe and cleanup
services; it does not bypass their gates or authorize customer telemetry upload.

- `discovery_getConfig.regionPlanning` lists configured region candidates and
	explicit exclusions with `readiness="unverified"`, not a live capacity or
	quota verdict. For new marathon matrices, `crossRegionNonHomeOnly=true`
	excludes every known Discovery home from cross-region compute without
	removing same-region slots. Standalone planning defaults false; approved
	manifests and past cross-region classifications are unchanged.
- An unreadable Graph identity is unverified, not proof of a missing service
	principal or role. Silent diagnostics do not grant permissions or request
	consent. Existing authentication, policy, quota and safety gates still apply.
- Exported manifests can carry explicit node-count bounds and cleanup overlap
	without changing settings. New-workspace execution uses those compute values;
	export, import and offline validation share count checks. Explicit zero and
	legacy omissions remain supported. Overlap does not authorize parallel runs,
	extra cleanup, or weaker capacity checks.
- Large `discovery_exportE2EManifest` replies use `tool-response-page` envelopes.
	Follow each `next` with only `resultId` and `page`, one page at a time, and
	concatenate all `text` fragments before reviewing the complete plan. No host
	file reader is needed. Pages never rewrite the export or reflect later file
	edits; expiry or eviction is explicit, not permission to repeat an action.
	Run Manifest edits live settings, not the saved export; review that file
	and Validation Setup's agent workloads separately. Updating settings or
	Toolbox does not rewrite approved manifests. Discovery and managed resource-
	group records remain in the home region; managed workloads use the compute region.
- For a fresh saved-file read, call `discovery_exportE2EManifest` with only
	`manifestPath` and optional `expectedSha256`, or use **Inspect saved manifest**
	on Run Manifest. Selected UTF-8 v1.0 JSON files may be up to 1 MiB. The result
	carries complete original text, `fileBytes`, `fileSha256`, `readAt` and
	`matchesExpected` (null without an expected hash). Compare the file hash,
	not the page-envelope digest; complete one file's pages before the next.
	An optional UTF-8 BOM is preserved in returned text and the file hash;
	only the parsing copy omits it.
	The read never regenerates files or changes settings. A matching fingerprint
	does not clear policy, prerequisite, quota, capacity or approval gates.
- E2E preflight and Validation Setup check the executable plan's resource group
	and VNet, not an unrelated configured RG. A changed network target needs
	fresh evidence. Existing VNets still block a fresh foundation; unreadable
	lookups are warnings, not absence proof. Workspace reuse is explicitly
	not applicable to this creation-only check. General preflight remains
	settings-scoped.
- Probe readiness and cleanup are different results. A DELETE accepted by Azure
	is not confirmed absence. Subnet-association diagnosis uses observed link
	properties and bounded owner reads; incomplete evidence stays unverified.
	Preserve provider errors and correlation IDs for supported investigation.
	Do not force-delete or patch an association to bypass a cleanup blocker.
- Agent-injection cleanup is tracked separately: it verifies account deletion,
	permanent purge, association release and normal RG deletion. Follow the
	cleanup correlation ID; do not start a competing teardown or reload while
	it runs. For older owned probes, preview with
	`discovery_teardownFoundation(dryRun=true)` in the original tenant/subscription.
	Supply `probeRegion` if the group is absent but its account may be retained.
	Unexpected resources or unreadable state block probe-specific deletion.
	An exact retained-account GET's `404 NotFound` must name the selected
	account to establish that record's absence. Live account, subnet links and
	group are checked separately; ambiguous/mismatched 404s and denied reads
	still block. Preview and Activity Log preserve the provider correlation.
	For failed probes, **Preview remaining cleanup** obtains a fresh plan in
	the saved scope and requires confirmation again. UI and chat use the same
	tracked runner; an account absent from the approved delete phases is never
	purged merely because it appears later.
	Probe previews have one 30-second budget including silent authentication
	and response bodies. Failed previews retain the unfinished read stage,
	per-read timestamps and observed HTTP/correlation IDs, never a false
	zero-delete result. Cleanup progress keeps actual DELETE receipts separate
	from absence verification. No timeout extension or new purge is implied.

The **About** and **Chat Assistant** pages, `@discovery /help` and
`discovery_listCapabilities` use one capability catalogue. It covers pre-flight
export, regional capacity, run manifests, bookshelf indexing, ownership-aware
inventory and scoped cleanup. The proposed hosted management plane is not part
of this VSIX.

## Available features and planned work

The sidebar's breadth is set by a single **View Level** (`mdToolbox.viewLevel`): **Simple** (essentials), **Standard** (everything except the advanced pages — the default for this build), or **Advanced** (everything, including the advanced pages marked `*`). Change it from the **Welcome** page or the **View Level** menu (sidebar **…**). Advanced pages are fully functional — they are hidden below the Advanced level because they are power-user surfaces, not because they are unfinished.

| Status | Feature | What it does |
| --- | --- | --- |
| Advanced | **Plan-Driven Validation** | Review and execute stages 0-9: foundation, chat model, storage account/container, project, agents, interactions, bookshelves, storage assets and knowledge bases. Per-step results and JSONL records preserve failures; cleanup is a separate approved operation. |
| Advanced | **Live Agent Chat** | Talk to deployed Discovery agents from a 3-pane chat UX (investigations · conversations · messages) over REST or MCP, with a four-mode transport selector (`rest-only` · `mcp-only` · `rest-then-mcp` · `mcp-then-rest`) and per-message override. Conversations persist as JSONL under `~/.md-toolbox/conversations/`. |
| Advanced | **Agent Scorecard** | LLM-as-judge per-agent scoring page tied to validation runs, with pass/fail rubrics and per-rubric drill-down. |
| Advanced | **Bookshelves & Knowledge Bases** | Bookshelf enumeration, deploy form, and per-resource delete — wired into the Agent Deploy form's Knowledge Bases multi-select, the Inventory page, and the architecture diagram. |
| Advanced | **Supercomputer Page** | AKS snapshot of the Discovery supercomputer with node pool list, resize/delete/create actions, and a read-only kubectl console. |
| Advanced | **MCP Catalog & Invoke** | Browse MCP servers exposed by your Discovery environment and invoke their tools directly from the toolbox. |
| Simple | **@discovery Chat Participant** | Available at every View Level through Chat Assistant and native Copilot Chat. `/help` and `discovery_listCapabilities` advertise the shared current catalogue. Mutating tools require their applicable safety gates and confirmations; GitHub Copilot Chat is required only for this chat surface. |
| Planned | **Post-Deploy Health Smoke** | Dashboard-level passive health verification, endpoint connectivity tests, and Service Health correlation — complements the active Validation feature. |
| Planned | **Centralized Input Validation** | Shared validation rules driving inline validation across every editable field. |

## Resources

- [Microsoft Learn — Microsoft Discovery docs](https://learn.microsoft.com/en-us/azure/microsoft-discovery/)
- [Azure Blog — Microsoft Discovery: advancing agentic R&D at scale](https://azure.microsoft.com/en-us/blog/microsoft-discovery-advancing-agentic-rd-at-scale/)
- [Azure Solutions page](https://azure.microsoft.com/en-us/solutions/discovery)
- [Privacy & data handling](https://github.com/microsoft/discovery/tree/main/utilities/discovery-toolbox/PRIVACY.md)
- [All available Discovery Toolbox versions](https://github.com/microsoft/discovery/tree/main/utilities/discovery-toolbox/vsix)

## Feedback

Found a bug, want a feature, or have general feedback? Open an issue on the [microsoft/discovery](https://github.com/microsoft/discovery/issues/new) repo and include the page you were on plus your toolbox version (Help → About inside the extension).

---

<sub>Package version **v1.11.99** &middot; built from `6e11e85` on 2026-12-02T00:15:50.416Z.</sub>
