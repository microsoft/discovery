# Architecture and trust boundaries

phy-thermal uses an **evidence-gated architecture** with a scikit-fem 12.0.2
thermal adapter. This document states design contracts; implementation and
qualification evidence are tracked separately in [validation](validation.md).

## Components

| Component | Responsibility | Authority limit |
|---|---|---|
| Scientific Researcher / companion | Scope, author data and contract, diagnose, propose | Cannot confirm for a human or decide acceptance |
| `discovery-thermal` host CLI | Freeze, confirmation gate, bounded execution, verified assessment | No model calls; no host scientific-solve fallback |
| `discovery_thermal.core` | Typed records, unit/check binding, hashing, journals, GCI/ranking | Generic logic is not evidence that the thermal adapter is validated |
| `discovery_thermal.thermal` | Strict data inputs, mesh/material/BC assembly, native evidence | No arbitrary expressions or executable case content |
| Linux worker | P1 numerical solution and measured artifacts | Nonroot, no-network, read-only root/input, bounded writable work/output |
| `discovery_thermal.service` | Catalog `lint`, `evaluate`, and `study` transport | Separate route requiring actual child-enforcement and platform qualification |
| Results/report helpers | Destination guards and offline evidence presentation | Cannot solve, reassess, rule, install, or upgrade a verdict |

```mermaid
flowchart TB
    U["User: physics, objectives, budget, confirmations"] --> A
    A["Reasoning: data + contract + proposal"] --> H
    H["Trusted host: freeze, execute, verify, decide"] --> W
    W["Isolated worker: native thermal solve"] --> N
    N["Pinned native evidence + resource observations"] --> H
    H --> J["Host-owned hash/HMAC journal"]
    H --> R["Results + offline HTML<br/>Interpretation explicitly non-authoritative"]
```

Identity boundaries are strict: agent/skill `phy-thermal`, distribution
`discovery-physics-thermal`, namespace `discovery_thermal`, CLI
`discovery-thermal`, image `localhost/phy-thermal:0.1.0`, private app data
DiscoveryThermal, environment prefix `DISCOVERY_THERMAL_*`. No other agent's
checkout, installed package, or private state is a dependency.

## Data-only thermal boundary

Inputs declare mesh, materials, fitted assignments, exterior boundaries,
optional time integration, solver controls, diagnostics, contract and budget.
`adapter` is `scikit-fem12`; `solver` is `heat`; aliases are not accepted. The
[thermal input model](../tools/thermal/src/discovery_thermal/thermal/models.py)
defines the public records. The [physics guide](supported-physics.md) gives
sign conventions, units, parameter validity and explicit unsupported physics.

The worker assembles and solves the numerical problem. Examples generate
editable data, not a family router, a source of inferred physics, or an analytic
surrogate for solver output. Reject arbitrary Python, expression strings,
shell commands, external model loading and coded BCs. A harmless-looking name
is not permission to load another backend or substitute a simpler problem.

CLI file inputs use the same path guard as output paths **before** file metadata
or contents are read. The guard checks existing components from root to leaf
without resolving them, refusing traversal, control characters, symlinks,
junctions and reparse points. Study `bundle_file` entries must be relative to
the study directory and remain beneath it; normal nested files and inline
member bundles remain supported. The caller's results wrapper still owns the
complete selected-project/results boundary: a valid explicit absolute CLI input
is not, by itself, proof that a project authorized that file.

## Scientific lifecycle

1. **Scope and author.** Define objectives with units, sources of assumptions,
   applicable references, diagnostics, rationale-based thresholds, mesh/time
   design, allowed actions, and a concrete resource allocation before results.
2. **Lint and freeze.** Validate schema, supported physics, mesh/material
   consistency, baseline semantics, check/objective coverage, units and budget.
   `prepare` freezes input/contract hashes, budget, and code identity. Mandatory
   baseline checks cannot be removed or replaced with lookalike weak checks.
3. **Confirm.** `needs_confirmation` assumptions block execution. Record only
   actual user decisions with `confirm`. A model/fidelity substitution remains
   pending until the user decides. `confirmed_by` is an audit field, not a
   production authentication system.
4. **Execute and measure.** Only an approved bounded worker produces native
   evidence. Synthetic tests, analytic predictions, and copied historical data
   cannot create a live execution receipt. A detached host executor is not a
   budget extension or permission for duplicate launches.
5. **Assess and propose.** Evaluate required checks from measured evidence.
   Missing, nonfinite, invalid, wrong-type or wrong-unit data cannot pass by
   default. Hard failures outrank merely incomplete development/horizon checks.
   The reasoning agent proposes one action; deterministic policy rules on it.
6. **Finalize, verify, deliver.** Recompute from journal-pinned native artifacts.
   Live acceptance requires `final_verdict: ACCEPT`, `live_acceptance: true`,
   and successful integrity verification. Deliver the actual verdict and scope,
   not an upgrade based on prose or a renderer's exit status.

Final verdicts are `ACCEPT`, `REJECT`, `INCONCLUSIVE`, and
`CORRECT_AND_RERUN`. Proposal actions are exactly `ACCEPT`, `REFINE_MESH`,
`REDUCE_TIME_STEP`, `REBUILD_CASE`, `FAIL_SAFELY`, `REQUEST_CLARIFICATION`, and
`REJECT_UNSUPPORTED`. These are policy proposals, not automatic commands to
change or run the case. A refused proposal is binding; do not reword and retry.
Any permitted correction preserves the frozen contract, diagnostics **and complete
budget**. `REBUILD_CASE` changes numerical solver settings only and cannot increase
either `relative_tolerance` or `absolute_tolerance_W`. Changed physics, criteria,
diagnostics or allocation require a disclosed **new lineage** and approval; keep
earlier failures intact. No continuation/cancel/recovery interface is promised.

`ACCEPT` means the frozen, adequately covered contract passed. It is not a
claim of universal physical validity, experimental validation, mesh independence,
or optimality beyond that contract.

## Evidence and conservation scope

The numerical evidence includes temperatures, requested quantities, execution
health, material admissibility, horizon and energy diagnostics. Keep these
two energy measurements separate:

- **Assembled reaction/storage closure:** consistency of finite-element reactions,
   sources and discrete storage. Mandatory `energy.algebraic_balance_ok` binds
   `energy.max_algebraic_imbalance_relative` to frozen
   `Diagnostics.algebraic_energy_tolerance` (default $10^{-8}$, maximum $10^{-3}$).
- **Independent constitutive-gradient boundary-flux closure:** exterior
  integration of $-\mathbf{K}\nabla T$, combined with source/storage, not a
   relabeling of assembled reactions. Separate mandatory `energy.balance_ok` binds
   `energy.max_imbalance_relative` to frozen `Diagnostics.energy_tolerance`.

For outward cooling flux $q_n=-\mathbf{n}\cdot\mathbf{K}\nabla T$, report

$$
R_E=\frac{d}{dt}\int_\Omega\rho c_pT\,dV
+\int_{\partial\Omega}q_n\,dA-\int_\Omega q_v\,dV.
$$

State the frozen nonzero normalization scale. Both gates use their respective
maximum across **all attempted steps**, not final-only values or the decimated
history selected by `save_history_every`. A small assembled residual does not
make the independent gradient closure small. A small energy residual does not
establish discretization convergence or validate a boundary model. Do not select
acceptance tolerances after observing either residual. Cite metric keys only
after reading actual native evidence.

### Generic error-control diagnostics

The [residual/jump layer](error-control.md) measures cell source/storage residuals,
internal normal heat-flux jumps and nonlinear natural-boundary mismatches.
Typed advisory metrics retain complete all-attempt maxima; a separate native
artifact carries bounded localization. Raw flux and both energy gates remain
unchanged. Indicators are not certified error bounds or a new tolerance.

The local `recommend-refinement` command inspects pinned evidence and proposes
only nested tensor midpoint data within necessary size caps. It writes no
journal, rules on no action, stages no case and executes no solver. Memory,
runtime and full-output feasibility remain unknown; hard/finalized/exhausted
outcomes still require a disclosed new lineage and approval. Historical
packets without indicators are not backfilled. No flux recovery or new element
formulation is provided by this development stage.

Derived quantities use fixed typed operations with unit validation, explicit
scale-factor units, and no implicit unit conversion. In particular, absolute
temperature and temperature rise are not interchangeable convergence quantities.
Dimensionless labels still need a consistent physical normalization.

## Local sandbox and budget semantics

The trusted host must launch the actual scientific worker as a nonroot Linux
process with no network, read-only root/input, dropped capabilities,
`no-new-privileges`, and only approved writable work/output mounts. No container
socket, signing key, provider credential, host home, or unrelated project tree
belongs in the worker. The agent's host shell remains outside this sandbox.

CPU, memory and PID limits must be **observed in the actual solving child**,
not inferred from launch arguments, an outer service, engine labels, or a
`platform-enforced` string. Local execution fails closed when limits cannot be
established. There is **no native-host solve fallback and no unenforced-limit
exception**. Development solver tests in a host interpreter are not production
execution or sandbox qualification. Only an operator may independently repair
their runtime; this entry does not change hosts/VMs, connections, shared slots,
controller delegation, or runtime policy to make a run proceed.
Solve slots may share a namespace with other workloads, not scientific
state or keys. Honor every participant's configured capacity; a shared directory
alone does not reconcile different caps. Report conflicting capacities for
operator alignment rather than reconfiguring any runtime.

The slot allocator checks the selected directory before creation, then checks
each persistent `slot-i.lock` pathname before opening it. Symlinks, junctions,
reparse points and nonregular sidecars refuse rather than redirect capacity.
Descriptor/path identity is checked before nonblocking lock acquisition and
again before yielding a slot. The existing OS lock protocol, names, capacity,
wait callbacks, queue deadline and release-on-close/process-exit behavior are
preserved; this is not a switch to an independent concurrency namespace.

| Budget item | Meaning | Not a claim of |
|---|---|---|
| `wall_seconds` | Launcher wait on the runtime `run` command from `Popen` launch, including container/worker startup, imports, assembly, solve, extraction and writes | Total host elapsed time, prelaunch metadata inspection/queueing, or exact cleanup completion at the cap |
| CPU / memory / PID limits | Requested and observed child controls | Effective enforcement inferred from a configuration field |
| `max_cells` | Frozen simplex-element cap, not axis-interval count in every dimension | A complete memory-cost bound |
| Time horizon / nonlinear iterations | Frozen numerical limits | Convergence merely because the limit is reached |
| `max_output_mb` | Assessment of output size after execution | Live filesystem quota or maximum peak storage |
| Attempt allowance | An upper bound, not an instruction to retry | Hidden pilots or automatic continuation |

For detached execution, the host records the queue request while holding the
run's mutation lock. If log opening or process creation raises `OSError` before
a child object is returned, a matching `execution_queue_failed` journal event
clears only that queue request. Read-only replay reports `queue_failed`, no
worker execution, no assessment and no scientific verdict. A separate explicit
caller request may try again with the same frozen plan/budget; no automatic
retry or extra worker attempt is introduced. Every later queue request uses a
fresh log filename and preserves earlier logs. Unknown launch exceptions,
errors after a child is returned, owner loss and an unrecorded failure are not
silently treated as proof that no executor exists: the active queue remains
blocked pending separate inspection. This rollback does not repair historical
or ambiguous queue records by editing their journals.

The worker's cooperative monotonic deadline spans numerical imports, assembly,
solve, extraction and output, not a fresh solve-only allowance. The launcher
also bounds startup and writes; cooperative checks cannot interrupt every native
operation or write. Timeout kill/removal can add elapsed time or fail, so cleanup
has no exact hard deadline.

Timeout cleanup independently attempts launcher process-tree termination,
runtime kill, reaping and container removal, in that order. The launcher tree
is handled before runtime kill because a runtime-first kill can asynchronously
end the client while Windows `taskkill /T` is looking up its parent PID.
On Windows, the owned process handle is checked before targeting that PID.
An already-exited parent may leave surviving helpers; its exit neither confirms
the tree nor permits targeting a potentially reused PID. `taskkill` exit 128
is not treated as success. Genuine uncertainty still blocks assessment.
POSIX launchers own a new session;
cleanup targets that process group, not just its leader. Cleanup errors retain
their stage, and an unknown exit remains `null`, not an invented exit code.
A failed removal can be followed by one exact-name container inventory; an
unavailable inventory does not establish that the container stopped.

Only an explicit `execution_stopped: true` host receipt permits artifact
assessment. Otherwise the host journals `execution_unconfirmed` without reading
or pinning potentially mutable outputs. Integrity may verify the recorded
execution history, but there is no assessment or native final verdict. Fresh
status may corroborate a live container; it cannot clear this condition or
authorize another execution. The service preserves the unconfirmed outcome
and stops a study before another member, without proposing or finalizing it.

Before releasing its cooperative slot after an unconfirmed stop, the host
creates a persistent thermal launch barrier in the selected slot namespace.
Later thermal workers using that namespace refuse, including workers with a
different results store. An operator must independently inspect all relevant
executors/containers, establish termination and review the barrier before
clearing it; the agent must not remove it or switch slot directories to proceed.
This is not a new resource-cap setting or an automated recovery interface. It
does not govern unrelated applications, hostile daemonization, or an owner
killed before it can record the failure. Production owner-loss supervision and
cross-platform termination behavior remain separate qualification requirements.

The default thermal wall cap is $3600\,\mathrm{s}$, and the input model permits
at most $14400\,\mathrm{s}$ per execution. These are schema bounds, not timing
predictions or an approved allocation. Thermal execution is serial (`mpi_ranks`
is exactly one); a CPU allocation does not establish MPI scaling. Separately
plan total worst-case allocation, output reserve, startup and uncertainty.
If the user's hard requirements need a live disk quota or total host wall bound,
disclose the unsupported requirement before freezing rather than misstate semantics.

## Journal, key and native-artifact boundary

The host retains sequenced hash-chained, HMAC-SHA-256-authenticated records with
keys outside run/study directories. Verify sequence/hash/HMAC integrity,
artifact hashes and recomputed checks before trusting a decision. Serialized
state, assessment, report, and service result JSON are convenience views, not
authority to mint a passing result. Keep raw worker evidence distinct from a
host-enriched view; do not rewrite raw packets during assessment or reporting.

Pinned bundles, plans and artifacts must be existing regular files on checked
unlinked paths before hashing. Missing, symbolic, reparse and nonregular
metadata produces an integrity failure, not a successful comparison of bytes
read from a redirected location. The raw-byte hasher opens with no-follow and
nonblocking flags where available, compares the descriptor to pre-open and
current path identity before reading, and rechecks identity/size/modification
time after hashing. Digests do not normalize or rewrite evidence bytes. These
checks do not replace trusted directory ownership or external key custody.

Lock and signing-key paths are made absolute without resolving away their
selected parent spelling. Every existing component is checked for links/reparse
points, and parents must be directories. Key-directory creation is preceded by
that guard. Lock acquisition rechecks after the thread wait and file open;
key reads also recheck before content is read. Final-file no-follow flags where
available and opened-file identity checks remain in force. Persistent lock
names, shared/exclusive semantics, key permissions and missing-key refusal are
unchanged. This cooperative preflight requires trusted directory ownership; it
does not provide an atomic directory-handle walk against hostile same-user
replacement of ancestor directories between checks.

HMAC is a **symmetric local authentication mechanism**, not a public digital
signature. A process using the same OS identity may read the key; a retained
valid prefix does not prove that no suffix was removed. Production needs
separate key custody, authenticated human authorization, externally retained
chain heads and append-only retention. Packaging supplies none of those by
assertion. Never replace a missing historical key to make a journal verify.

Shutdown attestations are part of the current deterministic host evidence.
Older packets without the required attestation cannot be retroactively upgraded
by adding a field or rewriting a journal. Preserve historical receipts and use
a new approved lineage when the executed source or evidence protocol changes.

Do not edit signed artifacts, frozen inputs, journals, or evidence after a
failure. Export requires successful verification and a fresh destination;
an archive is not automatically complete public lineage or a safe key-transfer
mechanism. The component inventory and development source hashes identify the
implementation; they do not establish benchmark or scientific qualification.

## Studies and design authority

Pre-register member bundles and cross-run criteria before execution. Each
member passes through the ordinary confirmation, sandbox, integrity and check
gates. GCI needs a dedicated three-member refinement sequence for each design;
two grids do not establish three-grid GCI. Spatial tensor-grid refinement keeps
the physical problem fixed, supports reprojection of the identical old P1 nodal
initial field, and binds `h` to the actual maximum simplex edge in $\mathrm{m}$.
Temporal `h` is `time.step_s` in $\mathrm{s}$ with the same mesh, physics, initial
data and horizon. A time-step study does not establish spatial convergence.

Cross-run metrics need consistent declared and recorded units. GCI and its
prerequisites must pass with finite uncertainty before dependent best-candidate
ranking can use them. Missing/failed uncertainty is not zero uncertainty.
The GCI calculation handles general unequal refinement ratios; identical
responses do not identify an order or prove zero error, and unavailable GCI is
`UNKNOWN`. Temperature GCI requires a derived offset-cancelling difference.
Each candidate needs its own uncertainty study; no fine-grid percentage becomes
global design uncertainty, and this interface does not compose separate studies.
Candidate separation must exceed registered combined uncertainty; an advisory
surrogate, visual field plot, or one accepted member cannot establish a winner.

## Results, service and status boundaries

For new work, the stdlib results helper requires an explicit absolute existing
user project. It initializes a marked direct-child results container before
authoring/freezing. All generated inputs, scripts, logs, analyses, runs/studies,
exports and HTML stay there, never inside acquired source or project agents.
The native CLI wrapper requires `--project-root` and `--results-dir`, sets only
child `DISCOVERY_THERMAL_RUNS`, and retains logs. HOME, keys, operator policy,
image and shared slots stay unchanged. Static reviewed examples are source
assets, not campaign-output destinations.

The catalog service exposes only `lint`, `evaluate`, and `study`; no nested
local-engine fallback is implied. Inputs use bounded base64 transport (gzip
for bundles/studies). Encoded length is capped at $65536$ characters; finite
decoded-size, compression/member/trailing-data and strict-schema checks must
also be qualified. Service `study` has no member-confirmation transport and
must reject pending member assumptions before staging. Platform-managed
`/output` is not a host project path. Actual publication must materialize host
deliveries, or the agent discloses a location blocker.

After authorized finalization/verification, reporting creates fresh escaped,
offline HTML plus snapshot and receipt inside marked results, outside signed
stores. Existing native figures are illustrative; otherwise show a labeled
input schematic, never fabricated temperatures. The helper reads only native
`status`, `verify`, and `study-status`. It cannot execute, reassess, rule,
install, or change an image. Failure, blocked and no-run outcomes still need
truthful HTML delivery, without invented native verdicts.

Status questions are different: one fresh read-only snapshot of original
recorded paths/IDs, with live process/log corroboration before saying running.
No initializer, wrapper logs, report, reassessment, finalize, retry, timer,
polling loop, or scheduler change. Inaccessible liveness is uncertainty, not
proof of completion or a reason to launch another job.