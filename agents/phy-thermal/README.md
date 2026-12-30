# phy-thermal — evidence-gated solid heat transfer

## Overview

Use Discovery's **Scientific Researcher** capability to turn a thermal engineering request into **data-only finite-element
inputs and a pre-registered scientific contract**. Scientific Researcher authors
and diagnoses; deterministic tools freeze inputs, measure native numerical
evidence, and decide `ACCEPT`, `REJECT`, `INCONCLUSIVE`, or `CORRECT_AND_RERUN`.

**This is solid conduction, not a CFD replacement.** The new scikit-fem 12
adapter supports P1 line, triangle, and tetrahedron elements, steady and
backward-Euler transient problems, fitted multiple materials with diagonal
conductivity, uniform material heat sources, prescribed temperatures/heat fluxes,
Robin convection, and nonlinear gray radiation to a prescribed reservoir.
Convection coefficients are inputs, not resolved flow predictions. See
[supported physics](docs/supported-physics.md) for precise limits.

phy-thermal is a self-contained heat-transfer agent. **Version 0.1.0 is a source
candidate with development numerical/lifecycle coverage and locally exercised
Linux non-scientific child isolation and Windows-launcher timeout controls.
Scientific sandbox smoke and native Discovery-route qualification remain pending.** See the
[validation register](docs/validation.md) for precise executed and pending scopes.

### Arbitrary prompts, not a fixed menu of flow families

**phy-thermal does not require a request to match a pre-registered thermal
family.** Scientific Researcher authors the data-only geometry, materials,
boundary conditions, diagnostics and scientific contract for each supported
request; the same deterministic infrastructure freezes and assesses them.
A new supported thermal problem does not need a new family router or
scenario-specific case builder. The editable `slab`, `generated_slab`,
`multilayer`, `convection`, `radiation` and `transient` examples are starting
points, not a closed scenario list.

**Broader authoring, not weaker acceptance.** Here, arbitrary prompts means
free-form solid heat-transfer requests within the installed finite-element,
material, boundary-condition, diagnostic and budget capabilities—not arbitrary
executable input or support for fluid-flow families. Missing inputs, unsupported
physics, unavailable measurements or unaffordable resolution require
clarification, refusal or an inconclusive result. Any supported method/fidelity
substitution needs explicit human confirmation. The model cannot relax frozen
checks, decide acceptance or claim validation from solver completion. See
[supported physics](docs/supported-physics.md) and
[scientific contract rules](docs/architecture.md).

### Two bounded thermal prompts

These are supported **authoring-and-verification workflow examples**, not claims
that the current source, installed package, image or Scientific Researcher route
has executed them. The first is a small steady analytical smoke test; the second
adds backward-Euler transient storage.

Each prompt starts with a proposal and permits **one execution only after
approval**. No hidden pilot, extra grid, automatic retry or study is included.

All new user-generated work belongs in a marked results container directly under
the explicitly selected user project, never under `agents` or acquired source.
The bundled [results helper](skills/phy-thermal/scripts/project_results.py)
initializes it before authoring/freezing; runtime configuration and signing keys
remain in private app data. See [results routing](docs/installation.md).

**Thermal prompt 1 — Full-3D block with an exact analytical reference**

> Use phy-thermal to verify steady three-dimensional conduction in a synthetic
> homogeneous block: length $10\thinspace\mathrm{mm}$ along $x$, width and height
> $20\thinspace\mathrm{mm}$ each, conductivity $10\thinspace\mathrm{W/(m\,K)}$,
> density $2700\thinspace\mathrm{kg/m^3}$ and heat capacity
> $900\thinspace\mathrm{J/(kg\,K)}$. Prescribe $353.15\thinspace\mathrm{K}$ at
> the base and convection at the opposite end with
> $h=100\thinspace\mathrm{W/(m^2\,K)}$ to $293.15\thinspace\mathrm{K}$.
> Insulate all four lateral faces. Model the complete solid: no symmetry,
> radiation, generation, transient storage, fluid flow or contact resistance.
> Treat the properties and convection as supplied assumptions, not experiments.
>
> Start with a proposal only. Use one P1 tensor mesh with $(10,4,4)$ intervals:
> $960$ tetrahedra and $275$ nodes. Independently derive the exact affine solution
> and series-resistance heat rate. Reference heat transfer is approximately
> $2.18181818\thinspace\mathrm{W}$, convective-face temperature
> $347.6954545\thinspace\mathrm{K}$ and mass $10.8\thinspace\mathrm{g}$.
> These are reference calculations, not native measurements. Propose heat-rate
> agreement within $10^{-6}\thinspace\mathrm{W}$ and temperature agreement
> within $10^{-5}\thinspace\mathrm{K}$.
>
> Retain separate maximum independent Fourier and algebraic energy imbalances
> of $0.02$ and $10^{-8}$, respectively, with a frozen
> $1\thinspace\mathrm{W}$ normalization floor. Include finite positive
> temperatures, numerical convergence, signed heat rates, frozen identities,
> actual sandbox controls, confirmed shutdown and saved-native-field comparison.

<details>
<summary>Plain text — copy the block-verification prompt</summary>

Use the code block's Copy button, or
[download the same prompt](examples/prompts/01-block-verification.txt).

```text
Use phy-thermal to verify steady three-dimensional conduction in a synthetic homogeneous block: length 10 millimetres along x, width and height 20 millimetres each, conductivity 10 watts per metre-kelvin, density 2700 kilograms per cubic metre and heat capacity 900 joules per kilogram-kelvin. Prescribe 353.15 kelvin at the base and convection at the opposite end with coefficient 100 watts per square metre-kelvin to a 293.15-kelvin reservoir. Insulate all four lateral faces. Model the complete solid with no symmetry, radiation, generation, transient storage, fluid flow or contact resistance. Treat these properties and convection as supplied assumptions, not experimental data.

Start with a proposal only. Use one P1 tensor mesh with 10 by 4 by 4 intervals: 960 tetrahedra and 275 nodes. Independently derive the exact affine solution and series-resistance heat rate. Reference heat transfer is approximately 2.18181818 watts, convective-face temperature 347.6954545 kelvin and mass 10.8 grams. These are reference calculations, not native measurements. Propose heat-rate agreement within 0.000001 watt and temperature agreement within 0.00001 kelvin.

Retain separate maximum independent Fourier and algebraic energy imbalances of 0.02 and 0.00000001, respectively, with a frozen 1-watt normalization floor. Include finite positive temperatures, numerical convergence, signed heat rates, frozen identities, actual sandbox controls, confirmed shutdown and saved-native-field comparison. 
```

</details>

**Why this is useful:** the exact solution satisfies the full-3D boundary-value
problem and is representable by P1 elements. It exercises convection, signs,
native fields and independent energy checks without substituting an analytical
answer for the numerical solve. A pass qualifies only the frozen smoke-test scope.

**Thermal prompt 2 — Transient slab cooling with stored-energy accounting**

> Use phy-thermal to model one-dimensional transient cooling of a homogeneous
> solid slab, length $0.010\thinspace\mathrm{m}$ and cross-sectional area
> $0.001\thinspace\mathrm{m^2}$. Use constant conductivity
> $10\thinspace\mathrm{W/(m\,K)}$, density
> $1000\thinspace\mathrm{kg/m^3}$ and heat capacity
> $1000\thinspace\mathrm{J/(kg\,K)}$. Initially the entire slab is at
> $400\thinspace\mathrm{K}$. Insulate the left end; at the right end prescribe
> convection with $h=100\thinspace\mathrm{W/(m^2\,K)}$ to a reservoir at
> $300\thinspace\mathrm{K}$. Assume no lateral heat loss, radiation, source,
> fluid flow, contact resistance or phase change. The properties are supplied
> synthetic assumptions. Use P1 line elements and consistent-capacity backward
> Euler, not a lumped-capacitance replacement.
>
> Start with a proposal only. Use $100$ uniform elements, a fixed
> $1\thinspace\mathrm{s}$ step and a $100\thinspace\mathrm{s}$ horizon:
> $100$ steps, one execution. Before freezing, propose boundary and initial-data
> checks, numerical-health and reference tolerances with rationale, actual
> resource controls, and both separate energy closures including storage.
> Retain maximum independent Fourier and algebraic relative imbalances of
> $0.02$ and $10^{-8}$ over every attempted step, with a frozen
> $1\thinspace\mathrm{W}$ floor. Derive an applicable transient plane-wall
> reference, distinguish spatial and backward-Euler error, and do not call a
> lumped approximation exact or claim time-step independence from one run.

<details>
<summary>Plain text — copy the transient-cooling prompt</summary>

Use the code block's Copy button, or
[download the same prompt](examples/prompts/02-transient-cooling.txt).

```text
Use phy-thermal to model one-dimensional transient cooling of a homogeneous solid slab, length 0.010 metre and cross-sectional area 0.001 square metre. Use constant conductivity 10 watts per metre-kelvin, density 1000 kilograms per cubic metre and heat capacity 1000 joules per kilogram-kelvin. Initially the entire slab is at 400 kelvin. Insulate the left end. At the right end prescribe convection with coefficient 100 watts per square metre-kelvin to a 300-kelvin reservoir. Assume no lateral heat loss, radiation, volumetric source, fluid flow, contact resistance or phase change. These properties are supplied synthetic assumptions. Use P1 line elements and consistent-capacity backward Euler, not a lumped-capacitance replacement.

Start with a proposal only. Use 100 uniform elements, a fixed 1-second step and a 100-second horizon: 100 steps and one execution. Before freezing, propose boundary and initial-data checks, numerical-health and reference tolerances with rationale, actual resource controls and both separate energy closures including storage. Retain maximum independent Fourier and algebraic relative imbalances of 0.02 and 0.00000001 over every attempted step, with a frozen 1-watt normalization floor. Derive an applicable transient plane-wall reference, distinguish spatial and backward-Euler error, and do not call a lumped approximation exact or claim time-step independence from one run.
```

</details>

**Why this is useful:** it tests the capacity matrix, prescribed initial state,
time horizon, heat storage and per-step convergence without confusing a physical
transient with a failed steady solve. It is not a mesh/time-refinement study.

### Where to find results

Each investigation is saved in a **results-&lt;slug&gt;-&lt;utc&gt;-&lt;suffix&gt;**
folder at your project root. Open the generated HTML report linked in chat for
the summary, native figures and verdict. The same folder contains detailed
inputs, logs, analyses, native records and exports; see
[results and reporting](docs/installation.md).

## Architecture

**Discovery coordinates the research. The deterministic runtime decides.**
Scientific Researcher prepares the case and interprets the results; the host
CLI controls execution and scientific acceptance, independently of the solver.

![Local architecture: Scientific Researcher in Microsoft Discovery uses the phy-thermal skill directly or with the optional phy-thermal specialist agent. Cases and proposals go to the deterministic host CLI, which exchanges frozen inputs and native measurements with an isolated scikit-fem worker and retains private run records.](media/architecture.svg)

*Local execution path. Requests travel down; evidence and verdicts return up.
Private run records remain on the host, outside the solver container. This is
not a diagram of an already deployed Azure service.*

- **Scientific Researcher** orchestrates the investigation; phy-thermal supplies
  the domain workflow and deterministic tools. The optional
  [phy-thermal agent](skills/phy-thermal/phy-thermal.agent.md) is the thermal specialist;
  both it and Scientific Researcher follow the
  [phy-thermal skill](skills/phy-thermal/SKILL.md).
- The Python distribution is `discovery-physics-thermal`, its import
  module is `discovery_thermal`, and its command is `discovery-thermal`.
- The CLI is JSON-in/JSON-out and makes **no model calls**. It needs no physics
  MCP server, provider key, task graph, or second LLM controller.
- The host owns freezing, verification, and rulings. The container runs
  the data-only thermal solver and native-data extraction.

See [architecture and trust boundaries](docs/architecture.md) for confirmation,
integrity, resource, and cross-run study rules. The reasoning agent's host shell
is not sandboxed merely because the solver runs in a container.

## Setup

Use the two prompts below in the Discovery project where you want to run
phy-thermal. The first acquires and installs it; the second tests the actual
Scientific Researcher workflow. These **setup prompts are separate from the
thermal examples above**. Installation and scientific execution remain separate,
explicitly authorized operations.

## Prerequisites

- **Windows x64** is the initial setup target; Python **3.11 or later** and
  **PowerShell 7+** are required. Linux and macOS host setup are unqualified.
  The worker image is **Python 3.12 slim Linux/AMD64**, not a qualified ARM image.
  See the [validation register](docs/validation.md) for executed setup scopes.
- Install and initialize **Podman or Docker independently**. Registry login,
  virtualization, engine maintenance, and runtime licensing are operator duties.
  No supplied installer starts or repairs an engine, changes a VM or switches
  runtime connections.
- CPU, memory and PID delegation must work in the **actual child container**,
  alongside nonroot/no-network/read-only isolation. An engine version, image
  build, capability listing or service label does not establish enforcement.
  Stop for operator action if controls are unavailable; no host-solve fallback
  or unenforced-limit exception is allowed.
- For agent-led use, enable **Scientific Researcher** in your Discovery
  environment. Copied skill/agent files do not establish application visibility
  or native dispatch. The deterministic CLI can also be used independently;
  distinguish the tested route from an unqualified Scientific Researcher route.
- Allocate resources for the frozen case budget and operator concurrency policy.
  Dependency installation and image builds may need network access; scientific
  execution must have **no network**. Output-size assessment is not a live or
  peak-disk quota.

### Prompt 1 — Acquire and install

Paste this prompt into your project's chat.

> Install **phy-thermal** into the currently open Discovery project.
>
> **Source URL:** https://github.com/microsoft/discovery/tree/main/agents/phy-thermal
>
> Use this URL only after publication. Before merge, request the approved fork/ref
> or complete local entry rather than assuming this candidate is on upstream main.
> Acquire the **complete entry**, preserving its directory structure, into a local
> staging location separate from the target project and runtime data. Resolve
> GitHub folder URLs to actual source files, not saved HTML pages. Record the
> resolved source commit or release and use those same bytes throughout installation.
> If unavailable, stop and request a corrected source rather than substituting.
>
> Read the entry's installation and security instructions and inspect its supplied
> installers before executing them. Keep source staging, target project and runtime
> data distinct. Then complete these steps:
>
> 1. Check Windows x64, Python, PowerShell and the independent container runtime.
>    If runtime installation, startup, authentication, controller delegation or host/VM
>    configuration is needed, explain the required operator action and pause. Do not
>    change the machine, switch connections or enable an unenforced-limit fallback.
> 2. Use the supplied workspace installer with the explicit absolute target project
>    and `-IncludeAgent`. Copy the **complete phy-thermal skill folder**, including
>    both reporting and project-results helpers, into `.github/skills/phy-thermal`
>    and the prepared companion into `.github/agents/phy-thermal.agent.md`. Do not
>    generate a different companion from the cloud manifest. Preserve unrelated
>    customizations and ask before replacing differing selected files.
> 3. Use the separate runtime installer for a normal, non-editable installation of
>    `discovery-physics-thermal` in DiscoveryThermal from this exact source. Build the
>    matching scikit-fem worker image locally. Preserve approved thermal runtime,
>    image, safety and concurrency choices; do not touch another installation.
>    Skip building only if an existing image's source/version identity was independently
>    verified. Do not copy a virtual environment, keys or private evidence.
> 4. Verify installed imports/CLI outside the checkout, dependency consistency,
>    capabilities, schema, image identity and lint on editable health-only input
>    generated inside a marked target-project results folder, without solving.
>    Retain actual bounded non-solver child-resource observations for this exact route
>    before calling it ready. If that qualification is missing or fails, report it as
>    pending/blocked rather than infer it from labels or run an unapproved heat solve.
>    Make required CLI/data-root overrides explicit in Discovery's inherited environment;
>    terminal-only changes do not update an already-running app.
> 5. Check whether Discovery discovers the installed skill and companion. Distinguish
>    copied files from actual application visibility; neither proves Scientific
>    Researcher dispatch. Subsequent investigations initialize marked results directly
>    under the explicitly selected user project, never under agents or acquired source.
>
> You may acquire the approved source, install normal dependencies into a user-local
> runtime, copy selected workspace customizations and build the local image. Do **not**
> publish, deploy, copy credentials/private evidence, disable limits, change concurrency
> or approve scientific assumptions. Installation is not campaign authorization.
>
> Finish with the source revision, installed versions, CLI location, image identity,
> actual skill/agent visibility, completed checks and remaining blockers.
> Do not run a thermal simulation yet.

<details>
<summary>Plain text — copy the installation prompt</summary>

```text
Install phy-thermal into the currently open Discovery project.

Source URL: https://github.com/microsoft/discovery/tree/main/agents/phy-thermal

Use this URL only after publication; before merge, request the approved fork/ref or complete local entry. Acquire the complete entry into a local staging location separate from the target project and runtime data. Resolve actual source files, record the source commit or release, and use those same bytes throughout. If unavailable, stop and request a corrected source rather than substitute another version.

Read the installation and security instructions and inspect the supplied installers. Check Windows x64, PowerShell 7, Python 3.11 or later and the independent container runtime. Pause for operator installation, startup, authentication, controller delegation or host/VM changes; do not change the machine, switch runtime connections or enable an unenforced-limit fallback.

Use the supplied workspace installer with the explicit absolute project and -IncludeAgent. Install the complete phy-thermal skill folder, including project_results.py and render_report.py, into .github/skills/phy-thermal and its prepared companion into .github/agents/phy-thermal.agent.md. Do not generate a different companion from the cloud manifest. Preserve unrelated customizations; ask before replacing differing selected files. Do not edit root instructions. Subsequent investigations initialize marked results directly under the explicitly selected user project, never under agents or acquired source. Installation alone does not start a campaign.

Use the separate runtime installer for a normal non-editable discovery-physics-thermal installation in DiscoveryThermal from this exact source, and build the matching local scikit-fem image. Preserve approved thermal runtime/image selection, safety and concurrency, and leave unrelated installations unchanged. Skip the build only if an existing image's source/version identity was independently verified. Do not copy a virtual environment, keys or private evidence.

Verify installed imports/CLI outside the checkout, dependency consistency, capabilities, schema, image identity and lint on editable health-only input generated in a marked project results folder, without solving. Retain actual bounded non-solver child-resource and isolation observations for this exact route before calling it ready. Missing or failed qualification remains pending/blocked; do not infer it from labels or run an unapproved heat solve. Make CLI/data-root overrides explicit in Discovery's inherited environment; terminal-only changes do not update a running app.

Check actual Discovery visibility of the skill and companion, distinguishing it from copied files. Neither file presence nor visibility proves Scientific Researcher dispatch. You may acquire approved source, install user-local dependencies, copy the selected customizations and build the local image. Do not publish, deploy, copy credentials/private evidence, disable limits, change concurrency or approve scientific assumptions. Finish with source revision, versions, CLI location, image identity, application visibility, completed checks and blockers. Do not run a thermal simulation yet.
```

</details>

### Prompt 2 — Test the Scientific Researcher workflow

After Prompt 1 reports a ready runtime and visible customizations, select the
phy-thermal agent in the chat drop down and submit a thermal prompt. If you do
not have one ready, ask Discovery for suggestions or try one of the thermal
examples earlier in this document. Start with its proposal and approve the
concrete contract and finite budget before freezing or solving.


## Configuration

The host installer defaults to a user-local virtual environment outside the
source checkout and initially builds `localhost/phy-thermal:0.1.0`. Image/runtime
selection is local operator configuration; preserve existing safety settings.
Source changes do not update a non-editable installed runtime or image.

| Identity | Value |
|---|---|
| Agent / skill | `phy-thermal` |
| Distribution / import namespace | `discovery-physics-thermal` / `discovery_thermal` |
| Local CLI | `discovery-thermal` |
| Default local image | `localhost/phy-thermal:0.1.0` |
| Private application data / environment prefix | DiscoveryThermal / `DISCOVERY_THERMAL_*` |

The [operator example](config/operator.example.json) is a local worksheet, not
an installed configuration. Default thermal app data is the current user's local
application data under DiscoveryThermal.
`DISCOVERY_THERMAL_HOME`, `DISCOVERY_THERMAL_CONFIG`, and
`DISCOVERY_THERMAL_CLI` select thermal data, operator configuration, and the CLI.
`DISCOVERY_THERMAL_RUNS` is a **child-only results-routing override** for approved
commands; do not persist a global run-store override or move signing keys.
Runtime/image selection and launch-environment behavior are explained in
[installation](docs/installation.md).

Local scientific execution requires observed CPU/memory/PID limits, nonroot,
no network, read-only root/input, and approved writable outputs. **No host-solve
fallback or unenforced-limit exception is allowed.** `wall_seconds` covers the
launcher wait including container/worker startup and the worker process. Prelaunch
metadata/queueing are separate; timeout cleanup has no exact deadline.
`max_output_mb` is post-run assessment, **not a live quota or a peak-disk guarantee**.

## Usage

Start with [installation](docs/installation.md), then the two thermal examples
above or their [copyable prompts](examples/prompts). Operational details are in
[supported physics](docs/supported-physics.md),
[architecture and trust boundaries](docs/architecture.md), and
[runtime qualification](docs/validation.md).

The setup prompts handle installation when explicitly requested. If you prefer
the equivalent manual route, run these commands from this entry directory in a
downloaded, approved source checkout. Replace the target with your **existing
absolute user project**, not the acquired source. These commands illustrate
installation and editable-input lint only; they do not authorize a heat solve.

```powershell
$project = 'C:\work\thermal-project'

# Host runtime and workspace instructions are separate installations.
.\scripts\install-runtime.ps1
.\scripts\install-workspace.ps1 -ProjectPath $project -IncludeAgent

$dt = "$env:LOCALAPPDATA\DiscoveryThermal\venv\Scripts\discovery-thermal.exe"
& $dt schema bundle

# Generate editable input only inside fresh, marked project results.
$paths = Join-Path $project '.github/skills/phy-thermal/scripts/project_results.py'
$layout = python $paths init --project-root $project --slug thermal-example | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Results initialization failed; stop before authoring/freezing.' }
$results = $layout.results_root
python $paths run --project-root $project --results-dir $results --cli $dt -- example slab inputs/slab.json
python $paths run --project-root $project --results-dir $results --cli $dt -- lint inputs/slab.json
```

The example and lint commands perform **no thermal solve or native run
preparation**. Inspect the JSON `ok`, `errors` and warnings, not only the process
exit code. For a custom runtime location or existing installation, follow the
[installation guide](docs/installation.md) rather than assuming this default
executable path or overwriting approved runtime/image choices. Do not repair or
reconfigure a container engine, enable unenforced limits or install missing
components during a scientific request.

For new work, select the existing absolute user project root explicitly; neither
the command's CWD, a Git root nor source staging identifies it. Ask which project
only if ambiguous. Before authoring/freezing, initialize its unique marked
results container with the installed
[results helper](skills/phy-thermal/scripts/project_results.py). The
[results-routing guide](docs/installation.md) explains child-only
`DISCOVERY_THERMAL_RUNS`: runs stay inside the selected results folder, studies
beside them, and CLI logs within results. All generated inputs, scripts,
analyses, exports and HTML belong there too. No results go under any `agents`
directory or anywhere inside acquired source. Keep HOME, operator policy,
signing keys, resource caps and shared slots unchanged; curated examples and
test fixtures remain source assets. Installation is not campaign authorization.

Open the target project in Discovery and use **Scientific Researcher**, or select
the optional `phy-thermal` companion. For example:

> Set up a solid-conduction verification. Ask for missing geometry, material
> properties, boundary and initial conditions, accuracy requirements and budget
> before solving. Register measurable temperature and signed heat-rate objectives
> with both separate energy checks. Present the concrete contract for approval
> and report only what its frozen checks support.

The workflow is `lint` → `prepare` → user confirmation when required → `execute`
→ `status` → `verify` → `propose` → `finalize` → `verify`. Agree the concrete
physics, checks and finite budget before freezing or solving; never confirm on
the user's behalf. Only report live acceptance when finalization returns
`final_verdict: ACCEPT`, `live_acceptance: true` and native integrity verification
succeeds. Refusal or an inconclusive result is a valid outcome; solver exit
success is not acceptance. Corrections preserve frozen criteria, diagnostics
and the complete budget. Changed contracts or budgets require a disclosed new
lineage and fresh authorization, retaining earlier failures.

**Every completed investigation ends with a professional, self-contained HTML
report**, including rejected, inconclusive, unsupported, blocked and unexecuted
outcomes. Its opening section combines a concise conclusion with labeled native
temperature images, or an explicitly labeled input schematic if no solution
exists. Both energy closures, reference agreement, cross-run uncertainty,
derivative analysis and physical-validation limits remain distinct. Never invent
a native verdict or field for work that did not run.

The bundled [report helper](skills/phy-thermal/scripts/render_report.py) reads
existing evidence and requires `--project-root` plus exactly one of
`--results-dir <existingmarkedresults>` or `--slug <newslug>`. Fresh
report/snapshot/receipt files default to that marked root; optional `--out`
stays within the same results container and outside signed stores. Never
overwrite report files; rerender into a fresh `reports/v2` subdirectory.
`--runs-root` is read-only input for the original store, not permission to move
historical runs or signing keys. The helper does not solve, reassess, rule,
finalize, install or change acceptance. See
[final HTML delivery](docs/installation.md).

For long campaigns, ask **"status"**, **"progress"** or **"is it still running?"**
in chat. The agent takes one fresh read-only snapshot and reports completed runs,
the current case, actual progress and output freshness; it does not change or
restart the campaign. It uses the original recorded native path directly,
including older stores: no results initialization, logging wrapper, new report,
reassessment, retry or finalization. Corroborate liveness with an exact executor
and bounded fresh logs, not saved running labels. On-demand manual status is the
default; periodic monitoring is opt-in. No timer or supervision change is needed
for a manual update, and terminal output is not proactive chat.

For manual installation, **download/save the complete skill folder**, including
the [instructions](skills/phy-thermal/SKILL.md), report helper, results helper
and supplied resources, into the target project's plural **skills** directory.
The instructions belong at:

```text
.github/skills/phy-thermal/SKILL.md
```

The [installation guide](docs/installation.md) covers the optional prepared
companion and non-overwriting installer behavior. Use only a complete approved
source revision; do not assume an unmerged candidate is on upstream main. Do not
copy or update unrelated project-wide Copilot instructions. Copied files and
application visibility do not prove native Scientific Researcher dispatch;
report a route blocker rather than silently substitute a direct CLI job when
that native route is requested.

### Generic numerical error control

The source measures cell source/storage residuals, internal normal-flux jumps
and natural-boundary mismatches with bounded localization and all-attempt maxima.
These advisory indicators are not certified error bounds and replace neither
energy gate. The read-only `recommend-refinement <run_id>` command validates
pinned diagnostics and proposes nested tensor midpoints within necessary frozen
size caps; it executes nothing and leaves memory/runtime feasibility unknown.
There is no scenario routing, flux recovery or automatic retry. Historical
records without indicators remain unavailable for advice. A non-editable
installation/image needs a separately authorized update. See
[generic error control](docs/error-control.md).

## Tools

| Interface | Scope |
|---|---|
| Local CLI | `capabilities`, `schema`, `example`, `lint`, `prepare`, `confirm`, `execute` (optional `--detach`), `status`, `verify`, `propose`, `finalize`, `study-prepare`, `study-assess`, `study-status`, `export`, read-only `recommend-refinement` |
| Catalog service | `lint`, `evaluate`, `study` only; [action manifest](tools/thermal/tool.yaml) |
| Workflow / companion | [Skill](skills/phy-thermal/SKILL.md), [prepared companion](skills/phy-thermal/phy-thermal.agent.md) |
| Installation | [Workspace](scripts/install-workspace.ps1) and [runtime](scripts/install-runtime.ps1), separately requested |

The CLI is JSON-in/JSON-out. No tutorial, geometry conversion, continuation,
cancel, arbitrary user code, or solver aliases are promised. A catalog action
is not a local shell command; neither route silently substitutes for the other.

## Known Limitations

- No resolved CFD/CHT, phase change, finite-contact jumps, moving meshes, or
  enclosure/view-factor radiation. No off-diagonal conductivity or coded BCs.
- Fitted conforming material interfaces only; temperature is continuous across
  them. Material ranges, mesh/time errors, and boundary-model suitability need
  explicit review. Numerical completion is not validation.
- Assembled reaction/storage energy closure and independent constitutive-gradient
  boundary-flux closure are separate diagnostics. Neither alone establishes
  mesh independence, physical validity, or a design winner.
- A single accepted run cannot establish GCI. Pre-registered studies need
  suitable live members, common units, and uncertainty-aware ranking criteria.
- HMAC-authenticated hash journals provide conditional local tamper evidence,
  not public signatures, human authentication, or protection against a key holder.
- Local image/non-scientific child controls do not qualify a heat solve. Host
  installation, scientific sandbox smoke, native Scientific Researcher dispatch,
  cloud execution/key custody and scientific validation remain separate
  [pending gates](docs/validation.md). Only measured same-route evidence can qualify them.

## Contributing

See [contribution rules](CONTRIBUTING.md), [security](SECURITY.md),
[license](LICENSE), [third-party notices](THIRD_PARTY_NOTICES.md), and
[change history](CHANGELOG.md). Keep this entry self-contained and preserve
existing agents, project-wide instructions, and operator state.
The MIT source license does not relicense dependencies; the catalog's
MIT AND BSD-3-Clause summary is not an exhaustive image-license inventory.

## Test case

The runnable case in `test-case.json` sends this prompt:

```text
Call your thermal tool's lint action once on this case bundle exactly as written: {"name":"plate-note"}. Report whether it can be used as supplied. Do not fill in omitted data, prepare a run, confirm assumptions or solve anything.
```
