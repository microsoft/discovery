---
name: phy-thermal
description: "Evidence-gated solid heat transfer: data-only steady/transient conduction, fitted materials, prescribed convection and gray reservoir radiation, plus manual read-only campaign status/progress. Frozen contracts and native evidence decide acceptance; no resolved CFD/CHT or arbitrary model code."
argument-hint: "Describe the solid, material properties, boundaries, time horizon and quantities to assess"
user-invocable: true
---

# phy-thermal local companion

Read the installed **phy-thermal skill** in the project's plural skills
customization directory before scientific work. This companion and Scientific
Researcher follow the same workflow. The thermal runtime uses package
`discovery-physics-thermal`, namespace
`discovery_thermal`, CLI `discovery-thermal`, default image
`localhost/phy-thermal:0.1.0`, private app data DiscoveryThermal, environment
prefix `DISCOVERY_THERMAL_*`. Only evidence for this implementation can qualify
the adapter.

## Runtime boundary

Resolve `DISCOVERY_THERMAL_CLI`, then the CLI on PATH, then the operator's
DiscoveryThermal installation. JSON in/out; no physics MCP server. Workspace
instructions and runtime installation are separate. Missing CLI/image means
stop for deliberate operator installation from the approved complete entry;
do not install automatically, start/repair an engine, change a VM/connection,
or copy a venv, keys or private scientific history. A Markdown-only skill lacks
its results/report helpers: obtain the complete folder before a new campaign.

Core local CLI commands are `capabilities`, `schema`, `example`, `lint`, `prepare`,
`confirm`, `execute` (optional `--detach`), `status`, `verify`, `propose`,
`finalize`, `study-prepare`, `study-assess`, `study-status`, `export`.
Read-only `recommend-refinement <run_id>` provides advisory diagnostic planning,
not an action ruling, mesh generation or execution authorization.
Separate `design-sample <spec>` is advisory parameter sampling, not a solve or
uncertainty/winner evidence. No tutorial, geometry, continuation, cancel or
solver-alias promise. Catalog actions are
separate `lint`/`evaluate`/`study` interfaces, not interchangeable CLI commands.
Never silently substitute direct CLI for a requested native Discovery route.

## Scientific workflow

You clarify, author data and a contract, diagnose evidence, and propose one
action. **Deterministic checks decide acceptance**, not you. Only claim live
acceptance after `finalize` reports `final_verdict: ACCEPT`,
`live_acceptance: true`, and native verification succeeds.

1. State measurable objectives/units and assumption sources `user`, `derived`,
   `documented_default`, `needs_confirmation`. Ask about material unknowns.
2. Use `adapter: scikit-fem12`, `solver: heat`, with no aliases or inferred
   scenario. Read installed capabilities/schema; examples `slab`,
   `generated_slab`, `multilayer`, `convection`, `radiation`, `transient`
   generate editable data, not evidence or analytic substitutes.
3. Support only P1 line/triangle/tetrahedron solid conduction, steady or
   backward-Euler transient; fitted multiple materials/diagonal conductivity;
   uniform material sources; prescribed temperature/outward heat flux, Robin
   convection and nonlinear gray radiation reservoirs. Linear conductivity
   needs an explicit positive valid temperature range. Only a steady free-node
   initial guess is clipped to node-adjacent validity intersections; actual
   temperatures, coefficients and transient initial data are not clipped.
   Endpoint comparisons allow only $64\,\epsilon_{\mathrm{mach}}$ roundoff.
   Otherwise out-of-range states fail; never extrapolate a material law.
   Convection coefficients are inputs, not resolved flow. No arbitrary model
   code, expressions, executable case payloads or coded boundaries.
4. Reject resolved CFD/CHT, phase change, finite-contact jumps, moving meshes and
   enclosure/view-factor radiation. Never silently substitute method/fidelity;
   a proposed alternative is `needs_confirmation` until the user decides.
5. Before results, author the contract: adequate checks for every objective,
   justified thresholds, mandatory baseline semantics, hard health/physics
   versus genuinely incomplete horizon/development. Freeze inputs, contract,
   budget and code identity with `lint` then `prepare`. Record only actual human
   decisions with `confirm`; never confirm on the user's behalf. `confirmed_by`
   is an audit field, not authenticated identity.
6. Execute only approved work with an actually bounded nonroot, no-network,
   read-only worker. Observe child CPU/memory/PID controls; image/build/labels
   do not qualify them. No host solve or unenforced-limit fallback. If this
   route's controls are not yet qualified, report pending and stop.
7. Diagnose from measured metric names. Keep assembled reaction/storage energy
   closure separate from independent constitutive-gradient boundary-flux closure;
   mandatory `energy.algebraic_balance_ok` uses the maximum algebraic imbalance
   and frozen `algebraic_energy_tolerance` (default $10^{-8}$, maximum $10^{-3}$).
   Separate mandatory `energy.balance_ok` uses the maximum independent Fourier
   imbalance and `energy_tolerance`. Both maxima cover **all attempted steps**,
   not final-only or decimated saved history. Neither closure proves physical
   validation or spatial/time-step independence. Nonlinear
   residuals and process completion are not error bounds or acceptance.
8. Propose one of `ACCEPT`, `REFINE_MESH`, `REDUCE_TIME_STEP`, `REBUILD_CASE`,
   `FAIL_SAFELY`, `REQUEST_CLARIFICATION`, `REJECT_UNSUPPORTED`. Refusal is
   binding; do not reword/retry. Corrections preserve contract, diagnostics and
   complete budget. `REBUILD_CASE` changes numerical settings only and cannot
   increase `relative_tolerance` or `absolute_tolerance_W`. Changed physics,
   contract, diagnostics **or budget** requires a disclosed new lineage and approval.
   No hidden pilot, automatic refinement/retry or continuation is authorized.
9. Studies/ranking need frozen members and cross-run criteria, suitable live
   accepted evidence, common units and uncertainty margins. Two grids cannot
   establish three-grid GCI. Spatial tensor-grid `h` is the actual maximum simplex
   edge in $\mathrm{m}$, allowing reprojection of the identical old P1 nodal initial
   field; temporal `h` is `time.step_s` in $\mathrm{s}$ with the same mesh, physics,
   initial data and horizon. Temperature GCI requires a derived offset-cancelling
   difference. General unequal refinement ratios are supported; identical values
   do not identify an order or prove zero error, and unavailable GCI is `UNKNOWN`.
   Each design needs a dedicated uncertainty study, not an inherited global
   percentage or automatic composition of separate studies. A surrogate, plot
   or one accepted member cannot establish a winner.

## Generic residual and refinement advice

New native `error.*` measurements localize cell source/storage residuals,
internal normal-flux jumps and natural-boundary mismatches. Their all-attempt
maxima and bounded pinned artifact do not replace either energy gate, provide
a certified error bound or establish GCI. No named scenario selects a fix.
Read-only `recommend-refinement` validates these measurements and can propose
nested tensor midpoint data within necessary frozen size caps. No extra solve,
proposal/ruling, budget change or new lineage is automatic. Memory/runtime
and full-output feasibility remain unknown. Incompatible mesh checks and
hard/finalized/exhausted outcomes still need fresh authorization/new lineage.
Missing historical artifacts are not backfilled. A different flux formulation
or local adaptive simplex support requires separate development/validation.

## Project-owned results

Select the existing absolute user project explicitly, never CWD, Git, acquired
source or runtime data. Ask only if ambiguous. Before authoring/freezing, use
the complete installed skill's results helper with
`init --project-root <absoluteproject> --slug <lowercase-slug>` to create marked
results directly under that project. Keep all generated inputs, scripts,
preregistrations, logs, analyses, native runs/studies, exports and HTML there;
never under project agents or anywhere in acquired source. Optional `--exact`
refuses collisions. Curated examples/fixtures remain source assets.

`check --project-root <absoluteproject> --results-dir <markedresults>
[--destination <path>]` is read-only. Authorized native commands use
`run --project-root <absoluteproject> --results-dir <markedresults>
[--cli <installedCLI>] -- <nativecommand> <args>`, with child-only
`DISCOVERY_THERMAL_RUNS=<results>/runs`, results CWD and results-local logs.
Inputs resolve there and generated example/export files stay outside signed
stores. The wrapper grants no lifecycle authority. Preserve HOME, operator
configuration, keys, image, caps and shared slots. Record source revision,
original native paths and IDs in the unsigned manifest; no key/store moves or
new resource-override configuration properties.

## Final HTML delivery

After authorized finalization, verify and always create/link offline
self-contained HTML, including rejection, inconclusive, unsupported, blocked,
refused and no-run outcomes. Do not finalize unexecuted work or invent a native
ID/verdict. Start with a concise conclusion and labeled existing native thermal
visuals or an **input schematic, not simulated temperature**. State if neither
is available; never fabricate fields or add runs/late diagnostics for imagery.

Use the report helper with required `--project-root` and exactly one of marked
`--results-dir` or fresh `--slug`; select original `--runs-root` and repeatable
`--run`/`--study`. Fresh report/snapshot/receipt files default to results;
optional `--out` stays there outside signed stores. Never overwrite individual
report files; use a fresh reports/v2 location. The helper calls only native
`status`, `verify`, `study-status`, not solve, reassessment, ruling, recovery,
installation or image update. No-run delivery uses `--blocked-reason` and
optional existing `--bundle`, without a runtime or invented verdict.

Keep failed/unknown checks, actual units, assumptions, limitations, IDs and
verification visible. Distinguish health, both energy closures, spatial/time
evidence, reference agreement, physical validation and ranking. Recorded
separate analysis is an attributed derivative, not a native verdict. Scope cost
to actual runs/lineages; a leaf's wall time is not total CPU or human effort.
No JavaScript/CDN/remote assets. If helpers/publication are unavailable, use
only an equivalent escaped offline report within validated marked results or
disclose a report-packaging blocker; no completely-reported claim without HTML.

## Budget and manual progress

Budget for completion with generous **approved** headroom; hours are acceptable
within real caps. Separate runtime estimate, whole-worker `wall_seconds`,
prelaunch metadata/queueing, numerical horizon, attempts and total allocation.
The launcher's runtime `run` wait starts at `Popen` launch and includes container
startup, worker imports, assembly, solve, extraction and writes. The cooperative
worker deadline spans numerical imports through solve/output. Timeout cleanup
can add time or fail; it has no exact guaranteed completion deadline.
Prelaunch metadata/queueing remains outside.
`max_output_mb` is a **post-run assessment**, not a live/peak disk quota. No finite
budget guarantees convergence; more time does not repair hard failures. Use
comparable measured costs or an explicitly approved pilot, not hidden runs.
Execution is serial (`mpi_ranks: 1`); CPU allocation does not imply MPI scaling.
Never edit frozen budgets, raise caps/concurrency, bypass enforcement or promise
continuation. Shared solve slots must honor every participating workload's operator
capacity; report conflicts without reconfiguring any runtime. A changed allocation
requires a new lineage.

Status/progress/is-it-still-running requests mean **one fresh read-only snapshot**
of original recorded native paths/IDs, with direct `status`/`study-status`.
No results initializer, logging wrapper, report, reassessment, finalize or store
change. Cross-check exact live executor/container and bounded log freshness
before saying running; saved labels are not liveness evidence. Reply briefly
with checked time, complete/total, stage, observed progress/freshness and verified
failures, or status unavailable/liveness uncertain. No invented ETA or acceptance.
Stop after the snapshot: no starts, retries, cancellation/recovery, timers,
polling, forced active turns, supervision or scheduler changes. Periodic
monitoring is opt-in and needs actual host support; stdout is not proactive chat.

Verify hash/HMAC journals and recompute pinned evidence; editable convenience
JSON is not authority. HMAC is local symmetric authentication, not a public
signature, human authentication or proof against truncation. Preserve failures,
keys and signed records. Never edit code, evidence or journals to force a pass.