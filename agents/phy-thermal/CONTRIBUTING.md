# Contributing to phy-thermal

Keep this new entry self-contained and submit through the current upstream
Discovery contribution/review process. Source metadata does not establish
first-party approval, release publication, scientific validity or production
readiness. Report vulnerabilities privately through
[MSRC](https://msrc.microsoft.com/create-report).

## Scope and provenance

- Preserve the evidence-gated architecture and required MIT attribution.
  Maintain the [component inventory](docs/provenance.json) and retain exact
  source hashes in development validation receipts.
- Do not relabel another implementation's benchmark passes, images, scientific
  campaigns or model receipts as thermal evidence. Reusable infrastructure
  still needs regression coverage for this entry.
- Keep changes inside the approved phy-thermal entry/ownership scope. Do not
  modify unrelated agents, root documentation/workflows, project-wide
  Copilot instructions, active runtime images/venvs, or operator settings as a
  side effect of packaging. Preserve other owners' concurrent work.
- Keep exact independent identities: `phy-thermal`, `discovery-physics-thermal`,
  `discovery_thermal`, `discovery-thermal`, DiscoveryThermal,
  `DISCOVERY_THERMAL_*`, and `localhost/phy-thermal:0.1.0`.
- Preserve license notices in original/adapted code. MIT source licensing and the
  aggregate MIT AND BSD-3-Clause catalog summary do not relicense dependencies
  or certify an image's full license inventory.

Read [architecture](docs/architecture.md), [supported physics](docs/supported-physics.md),
[security](SECURITY.md) and [notices](THIRD_PARTY_NOTICES.md) before changes.

## Documentation and packaging

Retain the landing page's public-catalog level-two headings **Overview**,
**Architecture**, **Prerequisites**, **Configuration**, **Usage**, **Tools**,
**Known Limitations**, and **Contributing**, with **Setup** immediately after
Architecture and the two installation/smoke prompts in that flow. Keep prompts
copyable and distinguish completion headroom from runtime guarantees.

Use explicit LaTeX delimiters for scientific formulas and units in prose.
Keep links relative within the entry or to authoritative upstream HTTPS sources;
do not link public docs to private result folders, native sessions or a
parent-project README. The complete skill is the installation unit, not an
isolated Markdown file. Its two required helpers and prepared companion must
match this entry's CLI, namespace and results/environment policy.

The workspace installer preflights the complete source and selected destinations,
refuses missing helpers/collisions, excludes caches, preserves unrelated
customizations and does not install a runtime. The runtime installer is a
separate explicit action: non-editable package, isolated thermal data root,
tool-directory image-build context, no host/VM/engine repair or automatic campaign.
Keep the tool's license and third-party notices identical to the entry copies.
Test installer behavior only in isolated disposable targets; do not install
into the active workspace as a packaging test.

The tool's public action manifest follows the public Discovery tool schema;
root agent metadata follows the agent metadata schema. The tool's separate
metadata inventory is descriptive, not a second agent registration. Record the
exact schema source revision and hashes. Parsing is not schema acceptance;
schema acceptance is not app visibility or native execution.

## Development and evidence destinations

Development dependency setup is an explicitly approved, isolated action; do not
replace a user's installed runtime merely to run source tests. The default
runtime install stays non-editable. A candidate source import or host solver
unit test is not a production solve or sandbox qualification.

All new generated validation artifacts belong in marked results directly under
the **explicit existing user project**, initialized before authoring/freezing.
Never infer the project from CWD, Git or source staging, and never write caches,
test temp stores, JUnit, logs, reports or scientific output into this entry.
Use explicit results-contained temp/cache/output paths and fresh attempts;
retain prior failures instead of overwriting them. Suppress source bytecode.

The native results wrapper requires `--project-root` and `--results-dir`, sets
only child `DISCOVERY_THERMAL_RUNS`, and invokes the installed CLI. It is not a
generic Python/test runner. Developer test launchers must separately route
temporary files/caches and select candidate imports explicitly without changing
HOME, operator config, keys, resource caps or shared slots. App data and user
results are separate; an environment override alone does not enforce every
test writer's destination.

## Required validation scopes

Follow the [pending-execution validation register](docs/validation.md). Add focused
controls for each scientific/safety change, including the negative case. Check:

- Python AST/imports and lint, TOML/JSON/YAML/PowerShell syntax, identities,
  internal links, exact package dependencies, distribution/license content and
  public manifests against the recorded schema revision.
- Actual numerical reference outputs for all supported dimensions/material/
  boundary/time combinations, plus unsupported/invalid inputs and independently
  tested assembled versus constitutive-gradient energy closures.
- Objective/check and unit binding, mandatory baseline semantics, confirmation,
  frozen hash/budget/code identity, refusals, evidence integrity/recomputation and
  export no-clobber behavior.
- Spatial/time studies, GCI prerequisites and uncertainty-dependent ranking;
  no zero uncertainty substituted for failed/unknown dependencies.
- Results routing, complete-skill collision behavior, no unrelated modifications,
  escaped offline HTML with failure retention and browser-reviewed visuals.
- **Actual solving-child** nonroot/no-network/read-only and CPU/memory/PID
  controls, whole-worker wall timeout, separate host startup and post-run output
  semantics. No host fallback or unenforced-limit exception.
- Real native Discovery/Scientific Researcher and catalog routes separately from
  CLI/unit tests, including actual artifact publication and durable key custody.

Do not state these checks passed until actual receipts exist for the exact
candidate. A synthetic fixture is not live numerical evidence; an image import
is not runtime enforcement; copied Markdown is not application discovery; a
CLI execution is not native Scientific Researcher dispatch. Keep skipped and
unexecuted coverage explicit. Record exact commands, source/dependencies,
route/platform/image, expected/observed results, costs and failed attempts.

## Scientific invariants

Never loosen thresholds, drop objectives, change material ranges, edit evidence
or journals, replace signing keys, or change a frozen budget to obtain acceptance.
Changed contracts **or budgets** require a disclosed new lineage and approval.
Only the seven documented proposal actions are supported; no compatibility
alias or automatic continuation is a valid shortcut. Data-only inputs never
load arbitrary expressions, Python, shell fragments or coded BCs.

Budget for meaningful completion with approved generous headroom, not a fast
demo by default. Separate estimate, whole-worker cap, host startup, horizon,
attempts and total allocation. Output size is post-run assessment, not a live
quota. No finite budget guarantees convergence, and additional time does not
repair hard numerical failures. Do not change runtime/resource/concurrency
policy or host/VM settings to bypass a blocker.

Final delivery is fresh offline HTML in marked results, outside signed stores,
with actual verdict/verification, units, failed/unknown checks, limitations and
IDs. No-run outcomes have no invented native verdict. Status-only questions
remain one read-only snapshot at original recorded paths: no initializer,
logging wrapper, report, reassessment, finalize, retry, timer or polling loop.

## Submission checklist

- [ ] Exact diff/file census respects ownership and leaves existing agents,
  runtime/operator state, active campaigns and unrelated customizations unchanged.
- [ ] Provenance, license and dependency notices are complete for actual contents;
  image publication has a separate SBOM/security/license review.
- [ ] Package/manifests/skill/companion/installers/docs agree on version/identity,
  physics, actions, results routing, budget semantics and authority limits.
- [ ] Source includes no private keys, credentials, capability URLs, native
  transcripts, private operator paths, venvs or generated campaign output.
- [ ] Fresh validation identifies the exact candidate and distinguishes source,
  numerical, installed-runtime, child enforcement, app and cloud scopes.
- [ ] Failed attempts are preserved, pending gates remain pending, and
  [change history](CHANGELOG.md) does not imply publication or production approval.