# Security policy

## Report privately

Report suspected vulnerabilities through the official
[Microsoft Security Response Center portal](https://msrc.microsoft.com/create-report),
not a public issue or pull request. Include affected revision, component, route,
impact and a safe minimal reproduction. Do not publish private geometry, HMAC
keys, registry/provider credentials, native sessions or capability URLs. This
source candidate does not establish a separate support SLA or public tracker.

## Boundaries and limitations

| Boundary | Required design | Not guaranteed by packaging |
|---|---|---|
| Input | Strict data-only thermal schemas; no arbitrary code/expressions/coded BCs or backend aliases | Scientific suitability or safety of arbitrary host code |
| Worker | Nonroot, no-network, read-only root/input, dropped capabilities, approved writable mounts | Certified hostile multi-tenant isolation or isolation of the reasoning agent's host shell |
| Resources | Actual child CPU/memory/PID observations; whole-worker deadline; fail closed | Enforcement inferred from strings/outer labels; a live output-disk quota |
| Human gate | Pending assumptions block execution; only actual human decisions recorded | Authenticated identity from `confirmed_by` text |
| Journal | Hash chain, local HMAC, pinned-artifact and recomputed assessment verification | Public signatures, isolation from a key holder, proof no suffix was removed |
| Results/HTML | Explicit project-owned destinations, escaped offline presentation and preserved failures | Acceptance upgraded by a report or automatic complete public lineage |

**Local non-scientific child isolation/resource and launcher-timeout controls
have been exercised; a numerical solving-child smoke remains pending.**
Do not treat an image recipe, successful build/import, `capabilities` output,
configuration value or `platform-enforced` label as that evidence. The actual
scientific child and route must be observed and qualified. No native-host solve
fallback or unenforced-limit exception is allowed. Unit tests using a developer
interpreter are not production execution or sandbox qualification.

The reasoning agent may have a host shell outside the solver sandbox. For
untrusted or multi-user workloads, use a dedicated VM and separately privileged
trusted executor, with container sockets, administrator credentials and signing
keys outside the agent's authority. Do not mount a home directory, operator
configuration, unrelated project, container socket, or private key into workers.

## Operator-only actions

Runtime installation, engine initialization/startup/authentication, VM settings,
controller delegation, connection selection, image trust and concurrency policy
belong to an operator. A scientific request or status question does not authorize
these changes. Report blockers rather than install automatically, repair/reset
an engine, change shared slots, disable timeouts, or edit safety policy. The
supplied installers do not make those changes and must be inspected before use.

`wall_seconds` bounds the launcher wait including container/worker startup and
the worker process; prelaunch metadata and queueing are separate, and timeout
cleanup can add elapsed time. `max_output_mb` is post-run output-size assessment, **not** a live
quota, peak-disk guarantee or host-storage isolation. Disclose unsupported strict
requirements before approval; do not relabel weaker semantics. Changed budgets
or contracts need a new lineage, not edits to frozen records.

An unconfirmed shutdown has no stable worker-output assessment or native final
verdict. The host records the uncertainty and leaves a persistent thermal launch
barrier in the selected slot namespace. Do not delete the barrier, change slot
directories, retry, or finalize to bypass it. Operator inspection must establish
termination before the barrier can be reviewed and cleared. This cooperative
barrier does not supervise unrelated applications or recover from an owner
killed before it records the failure; see [architecture](docs/architecture.md).

## Integrity, keys and private data

Verify journal sequence/hash/HMAC and pinned artifacts by recomputation before
scientific decisions. State, assessment, report and service result JSON are
convenience views. A verification failure stops further decisions; preserve
the failure and investigate privately. Never replace a missing historical key,
modify raw evidence or rewrite a journal so verification passes.

HMAC is symmetric local authentication, not an externally verifiable public
signature. The same OS identity may read the key, and a valid retained prefix
does not prove no suffix was deleted. Production needs separate key custody,
authenticated authorization, externally retained chain heads and append-only
retention. Neither a zip export nor this source entry supplies those guarantees.

Keep private Discovery state, native transcripts, operator paths, configuration,
credential files, virtual environments, run stores and generated outputs out of
the source distribution. Capability URLs may themselves carry authority. All
new user artifacts belong in marked results under the explicit existing user
project, never under acquired source/agents. Do not copy another runtime's
private state or keys into DiscoveryThermal.

Public sanitized derivatives must be **new artifacts** with documented source
hashes and transformations, not rewritten originals or private receipt dumps.
A hash is not public authentication of unavailable source evidence. Preserve
failed/unknown checks and do not claim a report has native authority of its own.

## Dependencies and deployment

The Python 3.12 slim base tag and transitive dependency ranges are mutable.
Version declarations/import tests do not establish reproducibility, vulnerability
clearance or license compliance. Inventory and scan actual wheels and images,
record base/image identities and retain applicable notices before redistribution.
See [third-party notices](THIRD_PARTY_NOTICES.md).

Cloud action manifests do not prove deployment, child resource enforcement,
network isolation, durable authorization/key custody or artifact retention.
Temporary per-job HMAC keys are not durable verification. Local service tests,
native Scientific Researcher dispatch and platform execution are separate gates;
see [validation](docs/validation.md) for all pending qualification scopes.