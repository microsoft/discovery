---
name: phy-thermal
description: "Use when: setting up, running, or assessing solid heat-transfer problems with phy-thermal, or answering status, progress, and 'is it still running?' questions. Data-only P1 conduction, steady/backward-Euler transient, fitted materials, Robin convection and nonlinear gray reservoir radiation. Frozen contracts, human confirmation and native evidence gate acceptance; no resolved CFD/CHT, arbitrary code, or silent solver aliases."
license: MIT
compatibility: "Discovery with shell access; Python 3.11+ host CLI and separately installed Linux/AMD64 Podman or Docker worker. Initial installer target Windows x64 / PowerShell 7; qualification pending execution."
metadata:
  version: "0.1.0"
---

# phy-thermal — evidence-gated solid heat transfer

Interpret the request, author **data-only inputs and a scientific contract**,
diagnose evidence, and propose a bounded action. **Never decide acceptance.**
Only report live acceptance after native `finalize` returns
`final_verdict: ACCEPT`, `live_acceptance: true`, and integrity verification
succeeds. Solver exit, an attractive image, a reference value, or prose is not
scientific authority. Qualification requires evidence for this implementation.
Installation, numerical tests, child enforcement and native Discovery
dispatch are separate qualification gates, not assumed facts.

## Runtime and interface

Use the installed **`discovery-thermal`** CLI from the shell, JSON in/out. No
physics MCP server or second model controller is needed. Resolve
`DISCOVERY_THERMAL_CLI`, then the executable on PATH, then the operator's
DiscoveryThermal installation. Namespace `discovery_thermal`, distribution
`discovery-physics-thermal`, image default `localhost/phy-thermal:0.1.0`;
never substitute another runtime's CLI, image, package or private data.

Install the **complete supplied skill folder**, including its project-results
helper, offline report helper, and supplied resources. Both helpers must be
present in the supplied scripts resource directory; a Markdown-only copy is
incomplete. Workspace integration does not install the runtime. If CLI/image
is missing, stop for the operator to deliberately install
from an approved complete entry using its separate runtime installer. Do not
assume an unmerged source is on upstream main, install automatically, copy a
venv/private keys/evidence, or repair/start a container engine. A blocked/no-run
HTML report can still be produced without a runtime.

Core CLI vocabulary is exactly `capabilities`, `schema`, `example`, `lint`,
`prepare`, `confirm`, `execute` (optional `--detach`), `status`, `verify`,
`propose`, `finalize`, `study-prepare`, `study-assess`, `study-status`, `export`.
The read-only command `recommend-refinement` returns advisory mesh planning only.
Schemas: `schema bundle|study|proposal|confirmation`. Examples generate editable
data: `slab`, `generated_slab`, `multilayer`, `convection`, `radiation`,
`transient`. They are not a closed scenario router or an analytic solve.
The separate `design-sample <spec>` command supplies advisory parameter points
only, not a solve, uncertainty evidence or a winning design.
No tutorial, geometry conversion, continuation, cancel, or solver aliases are
promised. Consult actual installed help; do not invent commands or flags.

Catalog `lint`/`evaluate`/`study` is a **different route**, not this local shell
interface. Never silently reroute a requested native Scientific Researcher or
catalog test to direct CLI and claim the original route passed. The catalog
study transport has no member confirmation and must refuse pending assumptions
before staging; a new action job is not permission to loosen old criteria.

## Project-owned results

- Explicitly select the current user's **existing absolute project root**.
  Never infer it from CWD, Git, source acquisition or app data. Ask only if the
  intended project is ambiguous. Source staging is never an output destination.
- Before authoring/freezing, initialize with the results helper:
  `init --project-root <absoluteuserproject> --slug <lowercase-slug>`.
  It creates unique `results-<slug>-<utc>-<suffix>` directly under the project,
  a manifest, and inputs/analysis/logs/exports/runs/studies directories. Optional
  `--exact` refuses collisions rather than overwriting/reusing unmarked folders.
- Keep **all newly generated inputs, scripts, preregistrations, logs, analyses,
  exports, native records and HTML** inside it. Never write results under any
  project agents directory or anywhere inside acquired source. Curated examples
  and reviewed test fixtures are source assets, not campaign destinations.
- `check --project-root <absoluteproject> --results-dir <markedresults>
  [--destination <path>]` is read-only. For an explicitly authorized native
  command, use `run --project-root <absoluteproject> --results-dir <markedresults>
  [--cli <installedCLI>] -- <nativecommand> <args>`. It selects the installed
  CLI, sets **child-only** `DISCOVERY_THERMAL_RUNS=<results>/runs`, uses results
  CWD, and retains logs under results. Relative inputs resolve there; example/
  export destinations must stay there outside signed stores. This is not solve,
  proposal, confirmation or lifecycle authorization.
- Preserve HOME, configuration, signing keys, image, resource caps and shared
  slots. No global run-store override or new results configuration property.
  Record source revision, original native paths and run/study IDs in the unsigned
  manifest without rewriting signed records or moving historical stores/keys.
- Existing campaign status reads its **original store directly**: no initializer,
  logging wrapper, new report or timer. Read-only reporting can inspect original
  records, but every new delivery belongs inside marked project results.

The following illustrates lookup and new-results routing, not authority to
install, author, freeze or execute. Replace the project explicitly.

```powershell
$dt = $env:DISCOVERY_THERMAL_CLI
if (-not $dt) {
    $command = Get-Command discovery-thermal -ErrorAction SilentlyContinue
    if ($command) { $dt = $command.Source }
    else {
        $data = if ($env:DISCOVERY_THERMAL_HOME) { $env:DISCOVERY_THERMAL_HOME } else { Join-Path $env:LOCALAPPDATA 'DiscoveryThermal' }
        $dt = Join-Path $data 'venv/Scripts/discovery-thermal.exe'
    }
}
if (-not (Test-Path -LiteralPath $dt -PathType Leaf)) { throw 'Operator action required: install the thermal runtime separately.' }
& $dt capabilities
& $dt schema bundle
$project = 'C:\work\thermal-project' # Explicit existing user project, not source staging.
$paths = Join-Path $project '.github/skills/phy-thermal/scripts/project_results.py'
$layout = python $paths init --project-root $project --slug thermal-investigation | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Results initialization failed; stop before authoring/freezing.' }
$results = $layout.results_root
# Each next call requires its own scientific workflow authorization.
python $paths run --project-root $project --results-dir $results --cli $dt -- example slab inputs/slab.json
python $paths run --project-root $project --results-dir $results --cli $dt -- lint inputs/slab.json
```

Subsequent lifecycle shapes, only as authorized, are `prepare inputs/bundle.json`,
`confirm <run_id> inputs/confirmation.json`, `execute <run_id> [--detach]`,
`verify <run_id>`, `propose <run_id> inputs/proposal.json`, `finalize <run_id>`,
`study-prepare inputs/study.json`, `study-assess <study_id>`, and
`export <run_id> exports/run.zip`, using the same required results wrapper.
`status <run_id>` and `study-status <study_id>` during a lifecycle may use that
route; a later status-only question reads the original store directly instead.

## Supported physics and data

Use **`adapter: scikit-fem12`, `solver: heat`**, with no aliases:

- P1 line/triangle/tetrahedron finite elements from tensor axes or an explicit
  conforming simplex mesh. Explicit exterior tags and fitted material interfaces
  are required. A one-dimensional model supplies `cross_section_m2`; a
  two-dimensional model supplies `thickness_m`; three-dimensional models neither.
- Steady conduction or backward-Euler transient integration, with explicit
  initial temperature, step, horizon and step budget. Temperature uses
  $\mathrm{K}$ and coordinates $\mathrm{m}$; no implicit Celsius conversion.
- Positive scalar or global-diagonal conductivity, constant density/heat capacity,
  uniform-per-material heat source. Linear conductivity
  $k_i(T)=k_{i,0}[1+\alpha(T-T_{\mathrm{ref}})]$ requires a declared positive valid
  range. Only the steady free-node initial guess is clipped to the intersection
  of node-adjacent material validity intervals; actual temperatures, coefficients
  and transient initial data are not clipped. Endpoint comparisons allow only
  $64\,\epsilon_{\mathrm{mach}}$ numerical roundoff, not physical extrapolation.
  Otherwise leaving the declared range is a failure.
- Prescribed temperature, outward heat flux, insulation, Robin convection and
  nonlinear gray radiation to fixed reservoirs, including combined convection/
  radiation. Positive $q_n=-\mathbf{n}\cdot\mathbf{K}\nabla T$ removes heat.
  Convection coefficients are inputs, not computed fluid dynamics. Use absolute
  temperatures for reservoir radiation. Perfect contact means continuous
  temperature across fitted material interfaces.
- Native quantities: mean/min/max temperature, boundary temperature, outward heat
  rate, point probe, thermal energy; derived quantities use typed unit-checked
  operations, never an expression evaluator. Read exact installed schema/metric
  names before declaring checks.

**Reject** resolved CFD/CHT, phase change, finite-contact jumps, moving meshes,
enclosure/view-factor radiation, off-diagonal anisotropy and arbitrary model code
or coded BCs. No external scripts, executable input, analytic substitution or
silent method change. A proposed supported alternative requires explicit human
confirmation; never silently answer a different scientific question.

## Workflow

1. **Scope.** Restate measurable objectives/units and every material assumption
   with source `user`, `derived`, `documented_default`, or `needs_confirmation`.
   Ask about missing facts materially affecting physics. Initialize results
   before authoring/freezing, not during a status question.
2. **Discover and author.** Read `capabilities`/`schema`; adapt editable data from
   an example if useful. Keep mesh, material assignment, boundaries, time,
   diagnostics and budget explicit. Write the contract **before seeing results**:
   every objective maps to appropriate checks; every threshold has a rationale.
   Health/physics criteria are `hard`; genuinely incomplete development/horizon
   criteria are `incomplete`. Preserve mandatory baseline semantics. A requested
   mesh-independence or physical-validation claim needs its own measured evidence.
3. **Lint, freeze and confirm.** `lint`, inspect actual errors/warnings, then
   `prepare`. Freeze contract, input, budget and code identity. If assumptions
   need confirmation, ask the user and record only their answer through `confirm`.
   Never approve for them or use `confirmed_by` as authenticated identity.
   A method/fidelity substitution must be a `needs_confirmation` assumption.
4. **Execute once as approved.** The actual child must be nonroot, no-network,
   read-only root/input, with observed CPU/memory/PID controls. No host fallback,
   unenforced exception, socket/credential/key mounts or policy edits. Detach
   long authorized work when appropriate, but do not launch it twice. Image
   build/capabilities/labels do not prove enforcement. If actual route controls
   have not been qualified, say pending and stop rather than claim they passed.
5. **Diagnose from native evidence.** Verify, read status and actual metric keys.
   Distinguish nonlinear/algebraic failure, invalid material range, insufficient
   horizon and under-resolution. Separately report **assembled reaction/storage
  energy closure** and **independent constitutive-gradient boundary-flux closure**.
  The mandatory `energy.algebraic_balance_ok` gate compares
  `energy.max_algebraic_imbalance_relative` with frozen `algebraic_energy_tolerance`
  (default $10^{-8}$, maximum $10^{-3}$). The separate mandatory `energy.balance_ok`
  gate compares `energy.max_imbalance_relative` with frozen `energy_tolerance`.
  Use each maximum across **all attempted steps**, not final-only or decimated
  history samples. Neither gate proves physical validity or space/time independence.
   Solver completion or a residual alone is not a correct result.
6. **Propose one action.** Exactly `ACCEPT`, `REFINE_MESH`, `REDUCE_TIME_STEP`,
   `REBUILD_CASE`, `FAIL_SAFELY`, `REQUEST_CLARIFICATION`, or `REJECT_UNSUPPORTED`.
  A refusal is binding; do not reword it. Proposals authorize no automatic extra
  executions. Corrections retain the frozen contract, diagnostics and complete
  budget. `REBUILD_CASE` changes numerical settings only, never increasing
  `relative_tolerance` or `absolute_tolerance_W`. **Changed physics, contract,
  diagnostics or budget requires a disclosed new lineage**, fresh authorization
  and retention of earlier failures. Never edit frozen artifacts.
7. **Finalize, verify, deliver HTML.** Follow the next section even for rejected,
   inconclusive, unsupported, blocked/refused or no-run outcomes. Do not finalize
   unexecuted work or invent a native ID/verdict. A successful renderer cannot
   upgrade scientific evidence.

Studies pre-register member bundles and cross-run criteria before execution.
Each member retains ordinary gates and actual human confirmations. Suitable
distinct refinements, live members and matching metric units are required for
three-grid GCI. Spatial tensor-grid `h` is the actual maximum simplex edge in
$\mathrm{m}$; the identical old P1 nodal initial field may be reprojected.
Temporal `h` equals `time.step_s` in $\mathrm{s}$ with the same mesh, physics,
initial data and horizon. Temperature GCI needs a derived offset-cancelling
difference. GCI handles general unequal refinement ratios; identical responses
or unavailable order/GCI do not prove zero error (`UNKNOWN`, not zero uncertainty).
Separate spatial and time-step uncertainty, and give each design its own study;
do not inherit a global fine-grid percentage or imply separate studies are
automatically composed. Ranking needs preregistered uncertainty margins.
A surrogate or image is advisory; no unexecuted optimum or implicit campaign
winner. `study-assess` is an explicit lifecycle action, not status.

## Generic error-control review

New numerical evidence includes advisory cell source/storage/conductivity
residuals, internal normal-flux jumps and natural-boundary mismatches. Their
`error.max_*` metrics cover all attempted steps; the pinned native indicator
artifact retains bounded localization. Missing/incomplete indicators are not
zero error. These are residual measurements, not certified error bounds or GCI.
Do not replace either energy gate or invent an automatic accuracy threshold.

Use read-only `recommend-refinement <run_id>` for an explicitly requested
diagnostic review, not as a hidden follow-up to a status question. It verifies
native pins and units, classifies nonconvergence/provenance failures, and can
suggest nested tensor midpoint data from measured localization within necessary
frozen size caps. It does not write, rule on an action, prepare a case or solve.
Memory/runtime/full-output feasibility remain unknown. Exact frozen mesh checks,
hard/finalized results, used children and exhausted budgets remain binding;
fresh approval/new lineage may be required. Never release an unlisted grid or
repeat an exhausted attempt because a recommendation exists. Historical
records without this artifact are not backfilled. Local adaptive simplex
refinement and recovered/mixed flux methods are not currently implemented.

## Final report

Always create and link a professional **offline self-contained HTML** final
delivery. Open with a concise conclusion and existing labeled native thermal
visuals, or an explicitly labeled **input schematic, not simulated temperature**.
If neither is available, say so. Never fabricate fields or add runs/late
diagnostics to obtain images. Include actual verdict/verification, failed and
unknown checks, measured units, assumptions, limits, IDs and recorded cost scope.
Separate health, both energy closures, spatial/time evidence, reference agreement,
physical validation and ranking. Images are illustrative, not acceptance authority.

Use the supplied report helper with required `--project-root <absoluteproject>`
and exactly one of `--results-dir <existingmarkedresults>` or `--slug <newslug>`.
Select evidence with original `--runs-root`, repeatable `--run`/`--study`; studies
include current leaves. Optional `--title` and `--cli` use actual
installed/recorded inputs. Fresh report/snapshot/receipt files default to results.
Optional `--out` is inside existing results and outside signed stores; never
overwrite individual report files. Rerender into a fresh reports/v2 subdirectory.

The helper calls only native `status`, `verify`, `study-status`: **no solve,
reassessment, ruling, recovery, installation or image update**. No-run delivery
uses the required project/results selection plus `--blocked-reason` and optional
existing `--bundle`, without a CLI or invented verdict. Original stores/keys
remain in place. A separate recorded analysis is an attributed **derivative,
not a native-verified verdict**, and cannot conceal failure. Leaf wall time is
not total lineage cost, CPU time or human effort.

If helper packaging is unavailable, obtain the complete folder before a new
campaign. A report-only fallback must still write equivalent escaped offline
HTML inside validated marked results, with actual evidence/provenance and the
same authority limits; otherwise disclose a **report-packaging blocker**. No
JavaScript, CDN, remote assets, signed-store edits, or completely-reported claim
without an accessible HTML link. For catalog output, materialize artifacts into
host results through actual platform publication or disclose a location blocker.

## Completion-focused budgets

Budget for meaningful completion, not a short demo, unless the user specifically
requests a quick smoke test or tight limit. Propose generous approved headroom;
hours are acceptable within actual schema/operator caps. Distinguish the runtime
estimate, **whole-worker** `wall_seconds`, prelaunch metadata/queueing, numerical
horizon, allowed attempts and total allocation. The launcher wait starts at
`Popen` launch of the runtime `run` command, including container/worker startup,
imports, assembly, solve, extraction and writes; only prelaunch metadata/queueing
is outside it. A cooperative worker deadline spans numerical imports through
solve/output, not a fresh solve-only allowance. Timeout cleanup can add time or
fail; do not promise exact cleanup or total-host timing.
`max_output_mb` is **post-run assessment, not live quota or peak storage bound**.
Never promise stricter semantics than the route implements.

Use comparable measured costs or a separately approved pilot for an unfamiliar
setup. Do not silently add pilots/retries or extrapolate fine-grid nonlinear
costs from cheap coarse runs. No finite cap guarantees convergence; more time
does not repair hard failures. Default thermal execution is one attempt and
serial (`mpi_ranks: 1`); extra CPU allocation is not MPI support. Do not edit
frozen budgets, raise operator caps/concurrency, disable timeouts, install a
runtime, or promise continuation. A changed allocation needs a new lineage.

## On-demand manual status

- “Status”, “progress”, and “is it still running?” mean **one fresh read-only
  snapshot** of original recorded thermal paths and IDs. Ask which campaign only
  if ambiguous. Do not initialize results, invoke the logging results wrapper,
  write reports, or change stores. Read `status`/`study-status` directly.
- Before asserting running, correlate the exact run ID to a live container or
  executor and inspect a bounded log tail for observed progress/freshness. A saved
  running label or old heartbeat alone is insufficient. Missing logs can be
  startup; unchanged logs alone do not prove a hang.
- Reply briefly in chat: checked time, completed/total, current stage, observed
  step/solver time, freshness, verified failures and remaining decision. Report
  status unavailable/liveness uncertain if access fails. No invented ETA,
  acceptance or convergence, and no confusion between iteration and physical time.
- Stop after that snapshot. No start, retry, cancellation/recovery, reassessment,
  finalize, budget edit, supervision/scheduler change, timer, polling loop or
  forced active turn. Periodic monitoring is explicit opt-in only, with actual
  host support; terminal stdout is not proactive chat.

## Integrity and safety

Verify hash-chained HMAC journals and recompute from pinned native evidence;
editable state/assessment/result JSON is not authority. HMAC is local symmetric
authentication, not a public signature, authenticated human identity or proof
no journal suffix was removed. Never replace keys or edit records to make a run
verify. Keep keys, operator state, sessions, capability URLs and private geometry
out of source/public exports. A verification failure stops further scientific
decisions; preserve it for operator investigation.

Do not modify host/VM/runtime settings, install privileged services, alter
connections/shared slots, or bypass sandbox enforcement. Shared solve slots must
honor every participating workload's operator capacity; conflicting caps require
operator alignment, not agent reconfiguration. Unsupported physics or unavailable
controls require a truthful refusal/blocker, not a new secret route.